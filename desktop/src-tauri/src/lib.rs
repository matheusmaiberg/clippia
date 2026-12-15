// Clippia Studio (F5) — ponte allowlistada Tauri 2/Rust -> CLI Python + leitura local.
//
// Allowlist FINAL da F5:
// - Spawn (args montados SÓ no Rust, nada vem da UI além do gesto/id validado):
//   `clippia scraper tick [--dry-run]`, `clippia scraper decide <id> aprovar|rejeitar`
//   (verbo de enum interno, sem `--destino` nesta fase, sem shell),
//   `clippia scraper credentials check --service contentrewards` (F5: args fixos,
//   só o código mascarado final volta — nunca a saída crua/valor) e
//   `explorer.exe <pasta resolvida no Rust>` p/ Open folder.
// - Leitura (caminhos resolvidos no Rust a partir de settings/*.yaml):
//   prateleira (`index.yaml`, `runs/*.json`, `runs/.tick.lock`,
//   `<id>/.clippia/scraper/atual.json`, `<id>/capa.*`, `<id>/decisao.yaml`,
//   `<id>/brief.txt`), `settings/scraper.yaml` (chips RF20/busca/stale) e
//   `settings/paths.yaml` (raiz da prateleira/saída).
// - Sonda local sem spawn: TCP em 127.0.0.1:<browser.port> p/ o estado da pill.
// - Promote NÃO tem comando: botão desabilitado na UI, zero invoke (RF12/RF17).
//
// Raiz do repo localizada via CARGO_MANIFEST_DIR (dev local v1, documentado no
// PRD): <repo>/desktop/src-tauri -> sobe duas pastas. Caminhos relativos de
// settings/ são resolvidos contra essa raiz, como `core/paths.py` faz.

use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use serde::{Deserialize, Serialize};
use serde_json::Value;

static TICK_EM_EXECUCAO: AtomicBool = AtomicBool::new(false);
static DECIDE_EM_EXECUCAO: AtomicBool = AtomicBool::new(false);
const CAPA_MAX_BYTES: u64 = 2 * 1024 * 1024;
const BRIEF_MAX_BYTES: u64 = 256 * 1024;

// ---------------------------------------------------------------------------
// Estruturas devolvidas à UI
// ---------------------------------------------------------------------------

#[derive(Serialize, Clone, Default)]
pub struct ScraperUiConfig {
    pub search_term: String,
    pub cpm_max_min_cents: i64,
    pub budget_remaining_min_cents: i64,
    pub budget_progress_max_bps: i64,
    pub status_in: Vec<String>,
    pub stale_after_hours: f64,
    pub lock_max_age_hours: f64,
    pub browser_port: u32,
}

#[derive(Serialize, Clone)]
pub struct CampanhaUi {
    pub external_id: String,
    pub title: String,
    pub agency: String,
    pub category: String,
    pub cpm_max_cents: Option<i64>,
    pub budget_remaining_cents: Option<i64>,
    pub budget_progress_bps: Option<i64>,
    pub participants: i64,
    pub status: String,
    pub decision: String,
    pub captured_at: Option<String>,
    pub last_ok_at: Option<String>,
    pub stale: bool,
    pub grouped: bool,
    pub warnings: Vec<String>,
    pub cover_data_uri: Option<String>,
}

#[derive(Serialize, Clone)]
pub struct RunUi {
    pub run_id: String,
    pub status: String,
    pub started_at: Option<String>,
    pub mtime_unix: u64,
    pub dry_run: bool,
    pub counters: serde_json::Map<String, Value>,
    pub warnings: Vec<String>,
}

#[derive(Serialize, Clone)]
pub struct Estado {
    pub shelf_present: bool,
    pub shelf_label: String,
    pub index_present: bool,
    pub campaigns: Vec<CampanhaUi>,
    pub runs: Vec<RunUi>,
    pub promoted: Vec<String>,
    pub config: ScraperUiConfig,
    pub lock_fresh: bool,
    pub cdp_ok: bool,
    /// F5: estado da pill já decidido no Rust (`decidir_pill`, função pura):
    /// `tick_em_execucao` | `vault_travado` | `pareado_cdp` | `sem_sessao`.
    pub pill_estado: String,
    /// F5: código mascarado do `credentials check` (`ok`/`vault_locked`/
    /// `nao_configurado`/outro código nomeado/`indisponivel`); `""` nunca —
    /// sempre um código, nunca valor/saída crua.
    pub vault_code: String,
    /// F5: `vault_locked` apenas INFERIDO dos runs recentes (sinal antigo);
    /// quando o credentials check dá código real, ele manda (ver `decidir_pill`).
    pub vault_inferred_locked: bool,
    /// F5 polish (R2): sinal real inconclusivo (`None`) com a pill em
    /// `pareado_cdp`/`sem_sessao` — a UI rotula "(vault não verificado)"
    /// em vez de ficar silenciosa sobre o vault.
    pub vault_nao_verificado: bool,
    /// F5: nº de `runs/*.json` ilegíveis pulados (warning agregado nomeado).
    pub runs_ilegiveis: usize,
    pub read_warnings: Vec<String>,
}

#[derive(Serialize)]
pub struct TickSaida {
    pub output: String,
    pub exit_code: Option<i32>,
    pub elapsed_ms: u128,
}

/// F4 (RF10): retorno do `ler_brief`. `presente=false` = estado nomeado
/// `brief_ausente` (nunca drawer em branco); `truncado=true` = cortado no
/// teto `BRIEF_MAX_BYTES` com aviso; `bloqueado_ate_entrar` espelha o marcador
/// do backend (`atual.json: locked.materials > 0`), nunca campo inventado.
#[derive(Serialize, Debug)]
pub struct BriefRetorno {
    pub presente: bool,
    pub texto: String,
    pub truncado: bool,
    pub bloqueado_ate_entrar: bool,
    pub codigo: Option<String>,
}

// ---------------------------------------------------------------------------
// Resolução de caminhos (settings/*.yaml é a fonte única — nada hardcoded)
// ---------------------------------------------------------------------------

fn raiz_repo() -> PathBuf {
    // CARGO_MANIFEST_DIR = <repo>/desktop/src-tauri
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .and_then(|p| p.parent())
        .map(|p| p.to_path_buf())
        .unwrap_or_default()
}

fn resolver_relativo(raiz: &Path, valor: &str) -> PathBuf {
    let v = valor.trim();
    let p = PathBuf::from(v);
    if p.is_absolute() {
        p
    } else {
        raiz.join(p)
    }
}

fn yaml_valor(texto: &str) -> Result<Value, String> {
    let v: serde_yaml::Value =
        serde_yaml::from_str(texto).map_err(|e| format!("yaml_invalido: {e}"))?;
    Ok(serde_json::to_value(v).unwrap_or(Value::Null))
}

fn campo<'a>(v: &'a Value, chave: &str) -> Option<&'a Value> {
    v.get(chave)
}

fn texto_de(v: Option<&Value>) -> String {
    match v {
        Some(Value::String(s)) => s.clone(),
        Some(Value::Number(n)) => n.to_string(),
        _ => String::new(),
    }
}

fn int_de(v: Option<&Value>) -> Option<i64> {
    match v {
        Some(Value::Number(n)) => n.as_i64().or_else(|| n.as_f64().map(|f| f as i64)),
        Some(Value::String(s)) => s.trim().parse().ok(),
        _ => None,
    }
}

/// (prateleira, saída) de `settings/paths.yaml`: `roots.prateleira`/
/// `roots.saida` (como o backend); fallback p/ chave top-level homônima e
/// p/ `data/campaigns` relativo à raiz do repo (default do backend).
fn raizes_de_paths(texto: &str, raiz_repo: &Path) -> Result<(PathBuf, PathBuf), String> {
    let doc = yaml_valor(texto)?;
    let roots = doc.get("roots").cloned().unwrap_or(Value::Null);
    let prateleira_txt = {
        let v = texto_de(campo(&roots, "prateleira"));
        if v.trim().is_empty() {
            texto_de(campo(&doc, "prateleira"))
        } else {
            v
        }
    };
    let prateleira = if prateleira_txt.trim().is_empty() {
        raiz_repo.join("data").join("campaigns")
    } else {
        resolver_relativo(raiz_repo, &prateleira_txt)
    };
    let saida_txt = {
        let v = texto_de(campo(&roots, "saida"));
        if v.trim().is_empty() {
            texto_de(campo(&doc, "saida"))
        } else {
            v
        }
    };
    let saida = if saida_txt.trim().is_empty() {
        raiz_repo.join("Cortes")
    } else {
        resolver_relativo(raiz_repo, &saida_txt)
    };
    Ok((prateleira, saida))
}

/// Raízes resolvidas de `settings/paths.yaml` (fonte única); erro nomeado
/// `paths_ilegivel`, como o backend.
fn carregar_raizes() -> Result<(PathBuf, PathBuf), String> {
    let raiz = raiz_repo();
    let paths_texto = ler_texto(&raiz.join("settings").join("paths.yaml"), "paths_ilegivel")?;
    raizes_de_paths(&paths_texto, &raiz).map_err(|e| format!("paths_ilegivel: {e}"))
}

/// Pasta da campanha sob a prateleira: id validado pela mesma regra do
/// backend (`shelf._ID_SEGURO`) + defesa em profundidade (o pai resolvido
/// tem de ser a própria raiz). Traversal = `external_id_invalido`, sem tocar disco.
fn caminho_pasta_campanha(shelf_root: &Path, id: &str) -> Result<PathBuf, String> {
    if !id_valido(id) {
        return Err(format!("external_id_invalido: {id:?} não é nome de pasta válido"));
    }
    let pasta = shelf_root.join(id);
    if pasta.parent() != Some(shelf_root) {
        return Err(format!("external_id_invalido: {id:?} fora da prateleira"));
    }
    Ok(pasta)
}

/// F5 (Surface): seção presente com tipo incompatível ≠ seção ausente.
/// O Python (`app/scraper/config.py`) recusa com `ScraperConfigError`; a UI
/// não derruba a tela — devolve o que deu p/ ler (defaults nos campos ruins)
/// + warning nomeado `config_tipo_invalido:<campo>` por campo. Campo ausente
/// (ou seção `null`) segue default, igual ao Python.
fn secao_mapa<'a>(doc: &'a Value, chave: &str, avisos: &mut Vec<String>) -> Value {
    match doc.get(chave) {
        None | Some(Value::Null) => Value::Null,
        Some(v @ Value::Object(_)) => v.clone(),
        Some(_) => {
            avisos.push(format!("config_tipo_invalido:{chave}"));
            Value::Null
        }
    }
}

/// Inteiro estrito como o Python (`_inteiro`): presente e não-inteiro/fora da
/// faixa = warning nomeado + default (nunca default silencioso).
fn inteiro_campo(
    mapa: &Value,
    chave: &str,
    campo: &str,
    padrao: i64,
    minimo: i64,
    maximo: Option<i64>,
    avisos: &mut Vec<String>,
) -> i64 {
    let v = match mapa.get(chave) {
        None | Some(Value::Null) => return padrao,
        Some(v) => v,
    };
    let ok = match v {
        Value::Number(n) if n.is_i64() || n.is_u64() => n.as_i64(),
        _ => None,
    };
    match ok {
        Some(n) if n >= minimo && maximo.is_none_or(|max| n <= max) => n,
        _ => {
            avisos.push(format!("config_tipo_invalido:{campo}"));
            padrao
        }
    }
}

/// Horas como o Python (`_horas`): presente e não-número/≤0 = warning + default.
fn horas_campo(
    mapa: &Value,
    chave: &str,
    campo: &str,
    padrao: f64,
    avisos: &mut Vec<String>,
) -> f64 {
    let v = match mapa.get(chave) {
        None | Some(Value::Null) => return padrao,
        Some(v) => v,
    };
    match v.as_f64() {
        Some(h) if v.is_number() && h > 0.0 => h,
        _ => {
            avisos.push(format!("config_tipo_invalido:{campo}"));
            padrao
        }
    }
}

/// Chips RF20 + busca + tetos de `settings/scraper.yaml` (nada hardcoded:
/// os defaults abaixo só valem quando a chave está ausente no arquivo).
/// YAML sintaticamente inválido continua `Err` nomeado (`yaml_invalido`);
/// tipo errado em campo presente vira warning em `avisos` (F5).
fn config_de_scraper(texto: &str) -> Result<(ScraperUiConfig, Vec<String>), String> {
    let doc = yaml_valor(texto)?;
    let mut avisos: Vec<String> = Vec::new();
    if !matches!(doc, Value::Object(_)) && !matches!(doc, Value::Null) {
        avisos.push("config_tipo_invalido:raiz".to_string());
        return Ok((ScraperUiConfig::default_cfg(), avisos));
    }
    if let Some(schema) = doc.get("schema") {
        if !matches!(schema, Value::Null) && schema.as_str() != Some("clippia/scraper-config/1") {
            avisos.push("config_tipo_invalido:schema".to_string());
        }
    }
    let discover = secao_mapa(&doc, "discover", &mut avisos);
    let filters = secao_mapa(&doc, "filters", &mut avisos);
    let tick = secao_mapa(&doc, "tick", &mut avisos);
    let browser = secao_mapa(&doc, "browser", &mut avisos);

    let mut termo = String::from("podcast");
    match discover.get("searches") {
        None | Some(Value::Null) => {}
        Some(Value::Array(buscas)) => {
            // F5 polish (R3): como o Python (`config.py` `_searches`), item
            // string-simples ou sem `term` texto não-vazio é inválido —
            // warning nomeado e NUNCA vira termo da UI; varre todos os itens
            // (inválido depois do válido também surface), termo só de item válido.
            let mut termo_ruim = false;
            let mut termo_valido: Option<String> = None;
            for item in buscas {
                let t = match item {
                    Value::Object(_) => match item.get("term") {
                        Some(Value::String(s)) if !s.trim().is_empty() => Some(s.clone()),
                        _ => None,
                    },
                    _ => None,
                };
                match t {
                    Some(t) if termo_valido.is_none() => termo_valido = Some(t),
                    Some(_) => {}
                    None => termo_ruim = true,
                }
            }
            if let Some(t) = termo_valido {
                termo = t;
            }
            if termo_ruim {
                avisos.push("config_tipo_invalido:discover.searches".to_string());
            }
        }
        Some(_) => avisos.push("config_tipo_invalido:discover.searches".to_string()),
    }
    let status_in: Vec<String> = match filters.get("status_in") {
        None | Some(Value::Null) => vec!["active".to_string()],
        Some(Value::Array(arr)) if !arr.is_empty() => {
            let mut out: Vec<String> = Vec::new();
            let mut ruim = false;
            for v in arr {
                match v {
                    Value::String(s) if !s.trim().is_empty() => {
                        if !out.contains(s) {
                            out.push(s.clone());
                        }
                    }
                    _ => ruim = true,
                }
            }
            if ruim || out.is_empty() {
                avisos.push("config_tipo_invalido:filters.status_in".to_string());
                vec!["active".to_string()]
            } else {
                out
            }
        }
        Some(_) => {
            avisos.push("config_tipo_invalido:filters.status_in".to_string());
            vec!["active".to_string()]
        }
    };
    Ok((
        ScraperUiConfig {
            search_term: termo,
            cpm_max_min_cents: inteiro_campo(&filters, "cpm_max_min_cents", "filters.cpm_max_min_cents", 100, 0, None, &mut avisos),
            budget_remaining_min_cents: inteiro_campo(&filters, "budget_remaining_min_cents", "filters.budget_remaining_min_cents", 50_000, 0, None, &mut avisos),
            budget_progress_max_bps: inteiro_campo(&filters, "budget_progress_max_bps", "filters.budget_progress_max_bps", 9_000, 0, Some(10_000), &mut avisos),
            status_in,
            stale_after_hours: horas_campo(&tick, "stale_after_hours", "tick.stale_after_hours", 3.0, &mut avisos),
            lock_max_age_hours: horas_campo(&tick, "lock_max_age_hours", "tick.lock_max_age_hours", 2.0, &mut avisos),
            browser_port: inteiro_campo(&browser, "port", "browser.port", 9222, 1, Some(65_535), &mut avisos) as u32,
        },
        avisos,
    ))
}

impl ScraperUiConfig {
    fn default_cfg() -> Self {
        ScraperUiConfig {
            search_term: "podcast".to_string(),
            cpm_max_min_cents: 100,
            budget_remaining_min_cents: 50_000,
            budget_progress_max_bps: 9_000,
            status_in: vec!["active".to_string()],
            stale_after_hours: 3.0,
            lock_max_age_hours: 2.0,
            browser_port: 9222,
        }
    }
}

// ---------------------------------------------------------------------------
// Tempo: ISO-8601 -> unix, stale e frescor de lock (mesmas regras do backend)
// ---------------------------------------------------------------------------

fn dias_desde_epoch(ano: i64, mes: u32, dia: u32) -> i64 {
    // Algoritmo civil (Howard Hinnant): dias desde 1970-01-01.
    let y = if mes <= 2 { ano - 1 } else { ano };
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = y - era * 400;
    let mp = ((mes + 9) % 12) as i64;
    let doy = (153 * mp + 2) / 5 + dia as i64 - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146_097 + doe - 719_468
}

fn iso_para_unix(texto: &str) -> Option<i128> {
    let s = texto.trim();
    if s.len() < 10 {
        return None;
    }
    let ano: i64 = s.get(0..4)?.parse().ok()?;
    if s.as_bytes().get(4) != Some(&b'-') {
        return None;
    }
    let mes: u32 = s.get(5..7)?.parse().ok()?;
    let dia: u32 = s.get(8..10)?.parse().ok()?;
    if !(1..=12).contains(&mes) || !(1..=31).contains(&dia) {
        return None;
    }
    let (mut hh, mut mm, mut ss) = (0i128, 0i128, 0i128);
    let resto = s.get(10..).unwrap_or("");
    if let Some(hora) = resto.strip_prefix('T').or_else(|| resto.strip_prefix(' ')) {
        hh = hora.get(0..2)?.parse().ok()?;
        mm = hora.get(3..5)?.parse().ok()?;
        ss = hora.get(6..8).and_then(|v| v.parse().ok()).unwrap_or(0);
        if hh > 23 || mm > 59 || ss > 60 {
            return None;
        }
    }
    let mut offset_seg: i128 = 0;
    if let Some(zpos) = s.find(|c| c == 'Z' || c == 'z') {
        let _ = zpos;
    } else if let Some(pos) = s.rfind(['+', '-']) {
        if pos > 10 {
            let sinal: i128 = if s.as_bytes()[pos] == b'-' { -1 } else { 1 };
            let off = &s[pos + 1..];
            let (oh, om) = if let Some((h, m)) = off.split_once(':') {
                (h.parse::<i128>().ok()?, m.get(0..2)?.parse::<i128>().ok()?)
            } else if off.len() >= 4 {
                (off.get(0..2)?.parse::<i128>().ok()?, off.get(2..4)?.parse::<i128>().ok()?)
            } else {
                return None;
            };
            offset_seg = sinal * (oh * 3600 + om * 60);
        }
    }
    let dias = dias_desde_epoch(ano, mes, dia) as i128;
    Some(dias * 86_400 + hh * 3600 + mm * 60 + ss - offset_seg)
}

/// Mesma regra do backend (`writers/index.py`): sem `last_ok_at` parseável =
/// stale; senão idade > `stale_after_hours`.
fn stale_de(last_ok_unix: Option<i128>, agora_unix: i128, stale_after_hours: f64) -> bool {
    match last_ok_unix {
        None => true,
        Some(t) => (agora_unix - t) as f64 > stale_after_hours * 3600.0,
    }
}

/// Mesma janela simétrica do backend (`tick.lock_fresco`).
fn lock_fresco_de(criado_unix: Option<i128>, agora_unix: i128, lock_max_age_hours: f64) -> bool {
    match criado_unix {
        None => false,
        Some(t) => {
            let idade_h = (agora_unix - t) as f64 / 3600.0;
            idade_h.abs() <= lock_max_age_hours
        }
    }
}

fn agora_unix() -> i128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs() as i128)
        .unwrap_or(0)
}

// ---------------------------------------------------------------------------
// Pasta da campanha: id validado, capa (data URI allowlistada), agrupado
// ---------------------------------------------------------------------------

/// Id é nome de pasta, nunca caminho (mesmaregex do backend `shelf.py`).
fn id_valido(id: &str) -> bool {
    if id.is_empty() || id.len() > 200 || id == "." || id == ".." {
        return false;
    }
    let mut chars = id.chars();
    match chars.next() {
        Some(c) if c.is_ascii_alphanumeric() => {}
        _ => return false,
    }
    id.chars().all(|c| c.is_ascii_alphanumeric() || c == '.' || c == '_' || c == '-')
}

fn sniff_capa(dados: &[u8]) -> Option<&'static str> {
    if dados.len() >= 3 && dados[0] == 0xff && dados[1] == 0xd8 && dados[2] == 0xff {
        Some("image/jpeg")
    } else if dados.len() >= 8 && &dados[0..8] == b"\x89PNG\r\n\x1a\n" {
        Some("image/png")
    } else if dados.len() >= 12 && &dados[0..4] == b"RIFF" && &dados[8..12] == b"WEBP" {
        Some("image/webp")
    } else if dados.len() >= 4 && dados[0] == 0 && dados[1] == 0 && dados[2] == 1 && dados[3] == 0 {
        // `folder.ico` da raiz da campanha promovida (Biblioteca).
        Some("image/x-icon")
    } else {
        None
    }
}

const B64: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

fn base64_encode(dados: &[u8]) -> String {
    let mut out = String::with_capacity((dados.len() + 2) / 3 * 4);
    for chunk in dados.chunks(3) {
        let b = [chunk[0], *chunk.get(1).unwrap_or(&0), *chunk.get(2).unwrap_or(&0)];
        let n = ((b[0] as u32) << 16) | ((b[1] as u32) << 8) | b[2] as u32;
        out.push(B64[(n >> 18) as usize & 63] as char);
        out.push(B64[(n >> 12) as usize & 63] as char);
        out.push(if chunk.len() > 1 { B64[(n >> 6) as usize & 63] as char } else { '=' });
        out.push(if chunk.len() > 2 { B64[n as usize & 63] as char } else { '=' });
    }
    out
}

/// Capa da pasta (`capa.jpg|png|webp`) -> data URI, só dentro da prateleira.
/// Id inválido (traversal) = advertência nomeada, nunca leitura fora da raiz.
fn capa_data_uri(pasta: &Path, id: &str, avisos: &mut Vec<String>) -> Option<String> {
    if !id_valido(id) {
        avisos.push(format!("external_id_invalido:{id}"));
        return None;
    }
    for ext in ["jpg", "png", "webp"] {
        let caminho = pasta.join(format!("capa.{ext}"));
        if caminho.is_file() {
            let meta = std::fs::metadata(&caminho).ok()?;
            if meta.len() > CAPA_MAX_BYTES {
                avisos.push(format!("capa_grande_ignorada:{id}"));
                return None;
            }
            let dados = std::fs::read(&caminho).ok()?;
            return match sniff_capa(&dados) {
                Some(mime) => Some(format!("data:{mime};base64,{}", base64_encode(&dados))),
                None => {
                    avisos.push(format!("capa_formato_nao_suportado:{id}"));
                    None
                }
            };
        }
    }
    None
}

/// Card agrupado: o backend guarda `group_match_divergente` em
/// `warnings[]` do canônico (`atual.json`); aceita também flag explícita do
/// índice (`grouped`/`group_match`) se uma versão futura passar a gravá-la.
/// Números nunca são inventados — só o selo muda.
fn agrupado_de(entry: &Value, warnings_atual: &[String]) -> bool {
    let flag = entry
        .get("grouped")
        .and_then(|v| v.as_bool())
        .unwrap_or(false)
        || entry
            .get("group_match")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
    flag || warnings_atual.iter().any(|w| w.contains("group_match_divergente"))
}

/// F4 (RF9): selo de decisão vem do `decisao.yaml` da pasta quando existir
/// (o `index.yaml` pode estar velho logo após um `decide`); status fora de
/// `candidata|aprovada|rejeitada` ou arquivo ilegível = `None` + warning
/// nomeado, e o valor do índice é mantido. Leitura só — a UI nunca escreve
/// o arquivo (quem escreve é o backend `decide`).
fn decisao_do_arquivo(pasta: &Path, id: &str, warnings: &mut Vec<String>) -> Option<String> {
    let caminho = pasta.join("decisao.yaml");
    if !caminho.is_file() {
        return None;
    }
    let texto = match std::fs::read_to_string(&caminho) {
        Ok(t) => t,
        Err(_) => {
            warnings.push(format!("decisao_ilegivel:{id}"));
            return None;
        }
    };
    match yaml_valor(&texto) {
        Ok(doc) => {
            let status = texto_de(doc.get("status")).trim().to_lowercase();
            if ["candidata", "aprovada", "rejeitada"].contains(&status.as_str()) {
                Some(status)
            } else {
                warnings.push(format!("decisao_status_invalido:{id}"));
                None
            }
        }
        Err(_) => {
            warnings.push(format!("decisao_ilegivel:{id}"));
            None
        }
    }
}

fn warnings_do_atual(pasta: &Path) -> (Vec<String>, Option<String>) {
    let caminho = pasta.join(".clippia").join("scraper").join("atual.json");
    if !caminho.is_file() {
        return (Vec::new(), None);
    }
    match std::fs::read_to_string(&caminho) {
        Ok(texto) => match serde_json::from_str::<Value>(&texto) {
            Ok(v) => {
                let ws = match v.get("warnings") {
                    Some(Value::Array(arr)) => arr
                        .iter()
                        .filter_map(|x| x.as_str().map(|s| s.to_string()))
                        .collect(),
                    _ => Vec::new(),
                };
                (ws, None)
            }
            Err(_) => (Vec::new(), Some("atual_ilegivel".to_string())),
        },
        Err(_) => (Vec::new(), Some("atual_ilegivel".to_string())),
    }
}

// ---------------------------------------------------------------------------
// Leitura do estado (sem spawn)
// ---------------------------------------------------------------------------

fn ler_texto(caminho: &Path, codigo: &str) -> Result<String, String> {
    std::fs::read_to_string(caminho).map_err(|e| format!("{codigo}:{}: {e}", caminho.display()))
}

fn entradas_do_indice(texto: &str, avisos: &mut Vec<String>) -> Result<Vec<Value>, String> {
    let doc = yaml_valor(texto).map_err(|e| format!("index_ilegivel: {e}"))?;
    match doc {
        Value::Array(arr) => Ok(arr),
        Value::Object(ref obj) => match obj.get("campanhas") {
            Some(Value::Array(arr)) => Ok(arr.clone()),
            Some(_) => Err("index_ilegivel: campanhas não é lista".to_string()),
            None => {
                avisos.push("index_sem_lista_campanhas".to_string());
                Ok(Vec::new())
            }
        },
        _ => Err("index_ilegivel: raiz inesperada".to_string()),
    }
}

fn montar_campanha(
    entry: &Value,
    shelf_root: &Path,
    cfg: &ScraperUiConfig,
    agora: i128,
    avisos_gerais: &mut Vec<String>,
) -> Option<CampanhaUi> {
    let id = texto_de(entry.get("external_id"));
    if id.trim().is_empty() {
        avisos_gerais.push("index_entrada_sem_external_id".to_string());
        return None;
    }
    let mut warnings: Vec<String> = match entry.get("warnings") {
        Some(Value::Array(arr)) => arr
            .iter()
            .filter_map(|x| x.as_str().map(|s| s.to_string()))
            .collect(),
        _ => Vec::new(),
    };
    let mut cover = None;
    let mut grouped = bool_from(entry.get("grouped")) || bool_from(entry.get("group_match"));
    // F4: `decisao.yaml` da pasta sobrepõe o `decision` do índice quando existir.
    let mut decision = texto_de(entry.get("decision")).if_empty("candidata");
    if id_valido(&id) {
        let pasta = shelf_root.join(&id);
        let (ws_atual, erro_atual) = warnings_do_atual(&pasta);
        if let Some(cod) = erro_atual {
            warnings.push(format!("{cod}:{id}"));
        }
        for w in &ws_atual {
            if !warnings.contains(w) {
                warnings.push(w.clone());
            }
        }
        grouped = grouped || agrupado_de(entry, &ws_atual);
        cover = capa_data_uri(&pasta, &id, &mut warnings);
        if let Some(d) = decisao_do_arquivo(&pasta, &id, &mut warnings) {
            decision = d;
        }
    } else {
        warnings.push(format!("external_id_invalido:{id}"));
    }
    let last_ok = entry.get("last_ok_at").and_then(|v| v.as_str());
    let stale = stale_de(last_ok.and_then(iso_para_unix), agora, cfg.stale_after_hours);
    Some(CampanhaUi {
        external_id: id,
        title: texto_de(entry.get("title")),
        agency: texto_de(entry.get("agency")),
        category: texto_de(entry.get("category")),
        cpm_max_cents: int_de(entry.get("cpm_max_cents")).or_else(|| int_de(entry.get("cpm_max_rate_cents"))),
        budget_remaining_cents: int_de(entry.get("budget_remaining_cents")),
        budget_progress_bps: int_de(entry.get("budget_progress_bps")),
        participants: int_de(entry.get("participants")).unwrap_or(0),
        status: texto_de(entry.get("status")),
        decision,
        captured_at: entry.get("captured_at").and_then(|v| v.as_str()).map(|s| s.to_string()),
        last_ok_at: last_ok.map(|s| s.to_string()),
        stale,
        grouped,
        warnings,
        cover_data_uri: cover,
    })
}

trait IfEmpty {
    fn if_empty(self, padrao: &str) -> String;
}
impl IfEmpty for String {
    fn if_empty(self, padrao: &str) -> String {
        if self.trim().is_empty() { padrao.to_string() } else { self }
    }
}

fn bool_from(v: Option<&Value>) -> bool {
    v.and_then(|x| x.as_bool()).unwrap_or(false)
}

/// F5: run ilegível NÃO é pulado em silêncio — volta `(runs, n_ilegíveis)`
/// p/ warning agregado nomeado na TICK HISTORY, sem derrubar a lista.
fn ler_runs(shelf_root: &Path, limite: usize) -> (Vec<RunUi>, usize) {
    let dir = shelf_root.join("runs");
    let mut achados: Vec<(u64, PathBuf)> = Vec::new();
    if let Ok(entries) = std::fs::read_dir(&dir) {
        for e in entries.flatten() {
            let nome = e.file_name().to_string_lossy().to_string();
            if !nome.ends_with(".json") || nome.starts_with('.') {
                continue;
            }
            let caminho = e.path();
            if !caminho.is_file() {
                continue;
            }
            let mtime = e
                .metadata()
                .and_then(|m| m.modified())
                .ok()
                .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
                .map(|d| d.as_secs())
                .unwrap_or(0);
            achados.push((mtime, caminho));
        }
    }
    achados.sort_by(|a, b| b.0.cmp(&a.0).then_with(|| b.1.cmp(&a.1)));
    let mut runs = Vec::new();
    let mut ilegíveis = 0usize;
    // F5 polish (R4): varre TODOS p/ contagem de ilegíveis (só parsear/contar
    // o que passa do limite), devolvendo só os `limite` válidos mais recentes.
    for (mtime, caminho) in achados {
        let texto = match std::fs::read_to_string(&caminho) {
            Ok(t) => t,
            Err(_) => {
                ilegíveis += 1;
                continue;
            }
        };
        let v = match serde_json::from_str::<Value>(&texto) {
            Ok(v) => v,
            Err(_) => {
                ilegíveis += 1;
                continue;
            }
        };
        let counters = match v.get("counters") {
            Some(Value::Object(m)) => m.clone(),
            _ => serde_json::Map::new(),
        };
        let warnings = match v.get("warnings") {
            Some(Value::Array(arr)) => arr
                .iter()
                .filter_map(|x| x.as_str().map(|s| s.to_string()))
                .collect(),
            _ => Vec::new(),
        };
        if runs.len() < limite {
            runs.push(RunUi {
                run_id: texto_de(v.get("run_id")),
                status: texto_de(v.get("status")),
                started_at: v.get("started_at").and_then(|x| x.as_str()).map(|s| s.to_string()),
                mtime_unix: mtime,
                dry_run: bool_from(v.get("dry_run")),
                counters,
                warnings,
            });
        }
    }
    (runs, ilegíveis)
}

fn lock_fresco(shelf_root: &Path, cfg: &ScraperUiConfig, agora: i128) -> bool {
    let caminho = shelf_root.join("runs").join(".tick.lock");
    if !caminho.is_file() {
        return false;
    }
    let criado = std::fs::read_to_string(&caminho)
        .ok()
        .and_then(|t| serde_json::from_str::<Value>(&t).ok())
        .and_then(|v| v.get("created_at").and_then(|x| x.as_str()).and_then(iso_para_unix))
        .or_else(|| {
            std::fs::metadata(&caminho)
                .ok()
                .and_then(|m| m.modified().ok())
                .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
                .map(|d| d.as_secs() as i128)
        });
    // Ilegível e sem idade conhecida: o backend não atropela — espelhamos.
    match criado {
        Some(t) => lock_fresco_de(Some(t), agora, cfg.lock_max_age_hours),
        None => false,
    }
}

fn cdp_respondendo(porta: u32) -> bool {
    let addr: SocketAddr = match format!("127.0.0.1:{porta}").parse() {
        Ok(a) => a,
        Err(_) => return false,
    };
    let mut stream = match TcpStream::connect_timeout(&addr, Duration::from_millis(300)) {
        Ok(s) => s,
        Err(_) => return false,
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(300)));
    // Sonda HTTP mínima: só prova que o endpoint CDP responde (sem spawn).
    let pedido = b"GET /json/version HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n";
    if stream.write_all(pedido).is_err() {
        return false;
    }
    let mut buf = [0u8; 64];
    match stream.read(&mut buf) {
        Ok(n) if n > 0 => {
            let texto = String::from_utf8_lossy(&buf[..n]);
            texto.contains("HTTP/")
        }
        _ => false,
    }
}

// ---------------------------------------------------------------------------
// F5 (RF6, fecha Q2): pill de sessão endurecida — decisão PURA sinais → estado.
// Prioridade (documentada, de cima p/ baixo):
//   1. tick em execução (lock fresco no disco; a UI soma o tick da própria
//      sessão, mesmo sinal) > 2. vault travado > 3. CDP respondendo > 4. sem sessão.
// Vault: sinal REAL (`credentials check` → `ok`/`vault_locked`) manda; só
// quando o código real não decide (`nao_configurado`/outros/indisponível)
// vale a inferência antiga dos runs recentes — e a UI rotula como inferido.
// CDP respondendo ≠ sessão logada garantida (o rótulo honesto é da UI).
// ---------------------------------------------------------------------------

#[derive(Debug, Clone, Copy)]
pub struct SinaisPill {
    pub tick_em_execucao: bool,
    /// `Some(true)` = vault travado real; `Some(false)` = destravado real
    /// (`credentials check` → `ok`); `None` = código real não decide.
    pub vault_real_travado: Option<bool>,
    /// Inferência antiga: `vault_locked` nos runs recentes.
    pub vault_inferido_travado: bool,
    pub cdp_ok: bool,
}

pub fn decidir_pill(s: &SinaisPill) -> &'static str {
    if s.tick_em_execucao {
        return "tick_em_execucao";
    }
    let vault_travado = match s.vault_real_travado {
        Some(t) => t,
        None => s.vault_inferido_travado,
    };
    if vault_travado {
        return "vault_travado";
    }
    if s.cdp_ok {
        return "pareado_cdp";
    }
    "sem_sessao"
}

/// F5 polish (R2): o vault só é rotulado "não verificado" quando o sinal real
/// é inconclusivo (`None`) E a pill caiu p/ `pareado_cdp`/`sem_sessao` (a
/// inferência negativa não pode ficar silenciosa sobre o vault). Nos demais
/// estados o rótulo próprio já fala (`vault_travado` inferido/real, tick).
pub fn vault_nao_verificado(vault_real_travado: Option<bool>, pill_estado: &str) -> bool {
    vault_real_travado.is_none() && matches!(pill_estado, "pareado_cdp" | "sem_sessao")
}

/// Só o código mascarado FINAL da saída do `credentials check` interessa
/// (`... ok item=****` / `... vault_locked` / `... nao_configurado` / códigos
/// `bw_falhou_<rc>` etc.): qualquer outro token — inclusive sufixo mascarado
/// do item — é descartado, nunca devolvido à UI. Sem código conhecido =
/// `indisponivel` (a pill cai p/ a inferência dos runs, rotulada).
fn codigo_do_credentials_check(saida: &str) -> String {
    const CONHECIDOS: [&str; 6] = [
        "ok",
        "vault_locked",
        "nao_configurado",
        "item_id_invalido",
        "segredo_em_config",
        "bw_saida_invalida",
    ];
    // F5 polish (R1): varre de trás p/ frente — vence o ÚLTIMO código
    // conhecido (o "código final" do comentário), não o primeiro.
    for tok in saida.split_whitespace().rev() {
        let t = tok.trim_matches(|c: char| c == ':' || c == ',');
        if CONHECIDOS.contains(&t) || t.starts_with("bw_falhou") {
            return t.to_string();
        }
    }
    "indisponivel".to_string()
}

/// Cache curto do credentials check: `ler_estado` é sob demanda (abertura +
/// polling só durante tick), então 30s é folga sem spawn a cada poll de 1,5s.
static VAULT_CACHE: Mutex<Option<(Instant, String)>> = Mutex::new(None);
const VAULT_CACHE_TTL: Duration = Duration::from_secs(30);
const CREDENTIALS_TIMEOUT: Duration = Duration::from_secs(5);

fn spawn_credentials_check() -> String {
    // Args fixos no Rust (allowlist F5); serviço é chave de config do backend.
    let mut filho = match Command::new("clippia")
        .args(["scraper", "credentials", "check", "--service", "contentrewards"])
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
    {
        Ok(f) => f,
        Err(_) => return "indisponivel".to_string(),
    };
    let inicio = Instant::now();
    let saida = loop {
        match filho.try_wait() {
            Ok(Some(s)) => break s,
            Ok(None) => {
                if inicio.elapsed() > CREDENTIALS_TIMEOUT {
                    let _ = filho.kill();
                    let _ = filho.wait();
                    return "indisponivel".to_string();
                }
                std::thread::sleep(Duration::from_millis(50));
            }
            Err(_) => return "indisponivel".to_string(),
        }
    };
    let mut texto = String::new();
    if let Some(mut so) = filho.stdout.take() {
        let _ = so.read_to_string(&mut texto);
    }
    let _ = saida;
    codigo_do_credentials_check(&texto)
}

fn vault_code_cached() -> String {
    let mut cache = VAULT_CACHE.lock().unwrap_or_else(|p| p.into_inner());
    if let Some((quando, codigo)) = cache.as_ref() {
        if quando.elapsed() < VAULT_CACHE_TTL {
            return codigo.clone();
        }
    }
    let codigo = spawn_credentials_check();
    *cache = Some((Instant::now(), codigo.clone()));
    codigo
}

/// Promovidas sob `roots.saida` (Cortes/): nível <tipo>/<influenciador>/
/// <campanha> com `documentos/campanha.yaml` — detecção barata por nome,
/// sem descer em bruto/ nem abrir vídeos. Teto de 50 nomes.
fn promovidas(saida_root: &Path) -> Vec<String> {
    let mut nomes: Vec<String> = varredura_promovidas(saida_root)
        .iter()
        .filter_map(|(segs, _)| segs.last().cloned())
        .collect();
    nomes.sort();
    nomes.dedup();
    nomes
}

/// Varredura ÚNICA das promovidas (Biblioteca): devolve `(segmentos, pasta)`
/// por campanha com marcador, ordenada pelo `rel`, teto de 50. `promovidas`
/// (nomes p/ `ler_estado`) e `biblioteca_de` (itens ricos) compartilham isto.
fn varredura_promovidas(saida_root: &Path) -> Vec<(Vec<String>, PathBuf)> {
    const TETO: usize = 50;
    let mut achados: Vec<(Vec<String>, PathBuf)> = Vec::new();
    if !saida_root.is_dir() {
        return achados;
    }
    // Raiz canônica uma vez (junction legítima NA raiz resolve aqui); cada
    // nível só desce/entrega campanha cujo canônico fica sob ela. Campanha
    // juncionada p/ fora é PULADA desta varredura compartilhada — some de
    // `ler_biblioteca` e de `promovidas`/`ler_estado` juntos (nunca entra
    // lista de fora como promovida); campanhas legítimas (canônico dentro)
    // não mudam. O detalhe da mesma pasta recusa nomeado via
    // `caminho_campanha_biblioteca` (`caminho_fora_da_prateleira`).
    let Ok(raiz_canonica) = std::fs::canonicalize(saida_root) else {
        return achados;
    };
    let sob_raiz = |p: &Path| canonico_sob_raiz(&raiz_canonica, p).is_some();
    fn eh_campanha(p: &Path) -> bool {
        p.join("documentos").join("campanha.yaml").is_file()
    }
    fn nome_de(p: &Path) -> String {
        p.file_name().unwrap_or_default().to_string_lossy().to_string()
    }
    fn rel_de(segs: &[String]) -> String {
        segs.join("/")
    }
    if let Ok(l1) = std::fs::read_dir(saida_root) {
        for tipo in l1.flatten() {
            let tipo_p = tipo.path();
            if !tipo_p.is_dir() || !sob_raiz(&tipo_p) {
                continue;
            }
            let seg1 = vec![nome_de(&tipo_p)];
            if eh_campanha(&tipo_p) {
                achados.push((seg1, tipo_p));
                continue;
            }
            if let Ok(l2) = std::fs::read_dir(&tipo_p) {
                for inf in l2.flatten() {
                    let inf_p = inf.path();
                    if !inf_p.is_dir() || !sob_raiz(&inf_p) {
                        continue;
                    }
                    let seg2 = vec![seg1[0].clone(), nome_de(&inf_p)];
                    if eh_campanha(&inf_p) {
                        achados.push((seg2, inf_p));
                        continue;
                    }
                    if let Ok(l3) = std::fs::read_dir(&inf_p) {
                        for camp in l3.flatten() {
                            let camp_p = camp.path();
                            if camp_p.is_dir() && sob_raiz(&camp_p) && eh_campanha(&camp_p) {
                                let mut segs = seg2.clone();
                                segs.push(nome_de(&camp_p));
                                achados.push((segs, camp_p));
                            }
                            if achados.len() >= TETO {
                                achados.sort_by_key(|(s, _)| rel_de(s));
                                achados.truncate(TETO);
                                return achados;
                            }
                        }
                    }
                }
            }
        }
    }
    achados.sort_by_key(|(s, _)| rel_de(s));
    achados.dedup_by(|a, b| a.0 == b.0);
    achados
}

fn ler_estado_interno() -> Result<Estado, String> {
    let raiz = raiz_repo();
    let settings = raiz.join("settings");
    let (shelf_root, saida_root) = carregar_raizes()?;
    let scraper_texto = ler_texto(&settings.join("scraper.yaml"), "scraper_config_ilegivel")?;
    let (cfg, avisos_cfg) = config_de_scraper(&scraper_texto)
        .map_err(|e| format!("scraper_config_ilegivel: {e}"))?;

    let agora = agora_unix();
    // F5: config com tipo errado surface como warning nomeado (não quebra a tela).
    let mut avisos: Vec<String> = avisos_cfg;
    let shelf_present = shelf_root.is_dir();
    let index_path = shelf_root.join("index.yaml");
    let index_present = index_path.is_file();
    let mut campaigns: Vec<CampanhaUi> = Vec::new();
    if index_present {
        let texto = ler_texto(&index_path, "index_ilegivel")?;
        let entradas = entradas_do_indice(&texto, &mut avisos)?;
        for entry in &entradas {
            if let Some(c) = montar_campanha(entry, &shelf_root, &cfg, agora, &mut avisos) {
                campaigns.push(c);
            }
        }
    }

    let (runs, runs_ilegiveis) = if shelf_present {
        ler_runs(&shelf_root, 5)
    } else {
        (Vec::new(), 0)
    };
    if runs_ilegiveis > 0 {
        avisos.push(format!("runs_ilegíveis:{runs_ilegiveis}"));
    }
    let vault_inferred_locked = runs.iter().any(|r| {
        r.status.contains("vault_locked")
            || r.warnings.iter().any(|w| w.contains("vault_locked"))
    });
    // F5: sinal real do vault via credentials check (cache 30s, args fixos) —
    // só o código mascarado volta; `nao_configurado`/outros não decidem e a
    // pill cai p/ a inferência dos runs (rotulada "inferido" na UI).
    let vault_code = vault_code_cached();
    let vault_real_travado = match vault_code.as_str() {
        "ok" => Some(false),
        "vault_locked" => Some(true),
        _ => None,
    };
    let lock_fresh = shelf_present && lock_fresco(&shelf_root, &cfg, agora);
    let cdp_ok = cdp_respondendo(cfg.browser_port);
    let pill_estado = decidir_pill(&SinaisPill {
        tick_em_execucao: lock_fresh,
        vault_real_travado,
        vault_inferido_travado: vault_inferred_locked,
        cdp_ok,
    })
    .to_string();
    let vault_nao_verificado = vault_nao_verificado(vault_real_travado, &pill_estado);

    Ok(Estado {
        shelf_present,
        shelf_label: shelf_root.display().to_string(),
        index_present,
        campaigns,
        runs,
        promoted: promovidas(&saida_root),
        config: cfg.clone(),
        lock_fresh,
        cdp_ok,
        pill_estado,
        vault_code,
        vault_inferred_locked,
        vault_nao_verificado,
        runs_ilegiveis,
        read_warnings: avisos,
    })
}

#[tauri::command]
fn ler_estado() -> Result<Estado, String> {
    ler_estado_interno()
}

// ---------------------------------------------------------------------------
// Spawn allowlistado: só `clippia scraper tick [--dry-run]` (args fixos)
// ---------------------------------------------------------------------------

fn spawn_tick(dry_run: bool) -> Result<TickSaida, String> {
    let rotulo = if dry_run {
        "`clippia scraper tick --dry-run`"
    } else {
        "`clippia scraper tick`"
    };
    let inicio = Instant::now();
    let mut cmd = Command::new("clippia");
    cmd.args(["scraper", "tick"]);
    if dry_run {
        cmd.arg("--dry-run");
    }
    let saida = cmd
        .output()
        .map_err(|e| format!("spawn_falhou: spawn de {rotulo} falhou ({e}); verifique se `clippia` está no PATH"))?;
    let mut texto = String::from_utf8_lossy(&saida.stdout).into_owned();
    if !saida.stderr.is_empty() {
        texto.push_str("\n--- stderr ---\n");
        texto.push_str(&String::from_utf8_lossy(&saida.stderr));
    }
    Ok(TickSaida {
        output: texto,
        exit_code: saida.status.code(),
        elapsed_ms: inicio.elapsed().as_millis(),
    })
}

async fn tick_async(dry_run: bool) -> Result<TickSaida, String> {
    if TICK_EM_EXECUCAO.swap(true, Ordering::SeqCst) {
        return Err("tick_em_execucao: já há um tick em andamento nesta sessão; aguarde o fim".to_string());
    }
    let resultado = tauri::async_runtime::spawn_blocking(move || spawn_tick(dry_run)).await;
    TICK_EM_EXECUCAO.store(false, Ordering::SeqCst);
    match resultado {
        Ok(r) => r,
        Err(e) => Err(format!("spawn_falhou: tarefa do tick falhou: {e}")),
    }
}

#[tauri::command]
async fn run_tick_dry_run() -> Result<TickSaida, String> {
    tick_async(true).await
}

#[tauri::command]
async fn run_tick() -> Result<TickSaida, String> {
    tick_async(false).await
}

// ---------------------------------------------------------------------------
// F4 (RF9/RF10/RF11): decide allowlistado, brief e Explorer.
// Args montados SÓ aqui: id validado pela mesma regex do backend, verbo de
// enum interno (dois comandos separados — a UI nunca manda texto livre),
// sem `--destino` nesta fase, sem shell/concatenação.
// ---------------------------------------------------------------------------

#[derive(Clone, Copy)]
enum VerboDecide {
    Aprovar,
    Rejeitar,
}

impl VerboDecide {
    fn do_backend(self) -> &'static str {
        match self {
            VerboDecide::Aprovar => "aprovar",
            VerboDecide::Rejeitar => "rejeitar",
        }
    }
}

/// Args exatos do spawn do `decide`; id inválido/traversal = erro nomeado
/// ANTES de qualquer spawn (zero `Command` construído).
fn montar_args_decide(id: &str, verbo: VerboDecide) -> Result<Vec<String>, String> {
    if !id_valido(id) {
        return Err(format!(
            "external_id_invalido: {id:?} recusado sem spawn (id é nome de pasta, nunca caminho)"
        ));
    }
    Ok(vec![
        "scraper".to_string(),
        "decide".to_string(),
        id.to_string(),
        verbo.do_backend().to_string(),
    ])
}

/// Guarda atômica reutilizável (swap): `true` = adquiriu; `false` = já em voo.
fn adquirir_guarda(guarda: &AtomicBool) -> bool {
    !guarda.swap(true, Ordering::SeqCst)
}

fn spawn_decide(args: &[String]) -> Result<TickSaida, String> {
    let inicio = Instant::now();
    let saida = Command::new("clippia")
        .args(args)
        .output()
        .map_err(|e| format!("spawn_falhou: spawn de `clippia {}` falhou ({e}); verifique se `clippia` está no PATH", args.join(" ")))?;
    let mut texto = String::from_utf8_lossy(&saida.stdout).into_owned();
    if !saida.stderr.is_empty() {
        texto.push_str("\n--- stderr ---\n");
        texto.push_str(&String::from_utf8_lossy(&saida.stderr));
    }
    Ok(TickSaida {
        output: texto,
        exit_code: saida.status.code(),
        elapsed_ms: inicio.elapsed().as_millis(),
    })
}

/// Serializa decides na UI (swap atômico no Rust): o segundo clique em voo
/// falha nomeado `decide_em_execucao` com ZERO spawn — cumpre a condição
/// "UI serializa até adquirir o lock de verdade" do risco check-then-write
/// do `decide`; o backend segue só consultando o cadeado do tick
/// (`tick_em_execucao` fresco volta nomeado na saída do spawn).
/// Exit ≠ 0 do backend vira `Err` preservando o código nomeado na saída
/// (`tick_em_execucao`, `pasta_inexistente`, `destino_invalido`, `falha_io`…).
async fn decide_async(id: String, verbo: VerboDecide) -> Result<TickSaida, String> {
    let args = montar_args_decide(&id, verbo)?;
    if !adquirir_guarda(&DECIDE_EM_EXECUCAO) {
        return Err(
            "decide_em_execucao: já há uma decisão em andamento nesta sessão; aguarde o fim"
                .to_string(),
        );
    }
    let resultado = tauri::async_runtime::spawn_blocking(move || spawn_decide(&args)).await;
    DECIDE_EM_EXECUCAO.store(false, Ordering::SeqCst);
    match resultado {
        Ok(Ok(saida)) => {
            if saida.exit_code == Some(0) {
                Ok(saida)
            } else {
                let detalhe = saida.output.trim().to_string();
                if detalhe.is_empty() {
                    Err("decide_falhou: o backend saiu sem saída nem código; tente de novo".to_string())
                } else {
                    // Códigos nomeados do backend ficam legíveis p/ a UI mapear a ação.
                    Err(detalhe)
                }
            }
        }
        Ok(Err(e)) => Err(e),
        Err(e) => Err(format!("spawn_falhou: tarefa do decide falhou: {e}")),
    }
}

#[tauri::command]
async fn aprovar_campanha(external_id: String) -> Result<TickSaida, String> {
    decide_async(external_id, VerboDecide::Aprovar).await
}

#[tauri::command]
async fn rejeitar_campanha(external_id: String) -> Result<TickSaida, String> {
    decide_async(external_id, VerboDecide::Rejeitar).await
}

/// Marcador pré-join do backend: `atual.json.locked.materials > 0` =
/// materiais bloqueados até entrar (mesmo sinal de `writers/regras_md.py`).
/// Sem `atual.json` legível = sem marcador (não inventamos campo).
fn bloqueado_do_atual(pasta: &Path) -> bool {
    let caminho = pasta.join(".clippia").join("scraper").join("atual.json");
    let Ok(texto) = std::fs::read_to_string(&caminho) else { return false };
    let Ok(v) = serde_json::from_str::<Value>(&texto) else { return false };
    int_de(v.get("locked").and_then(|l| l.get("materials"))).unwrap_or(0) > 0
}

/// F5 (hardening barato): canonicaliza `caminho` e exige prefixo sob a raiz
/// canônica da prateleira — junction/symlink apontando p/ fora = recusado
/// nomeado, conteúdo NÃO servido. Raiz ilegível = recusado também (fail-closed).
fn caminho_sob_a_raiz(shelf_root: &Path, caminho: &Path) -> Result<PathBuf, String> {
    let raiz = std::fs::canonicalize(shelf_root)
        .map_err(|e| format!("caminho_fora_da_prateleira: raiz ilegível ({e})"))?;
    let alvo = std::fs::canonicalize(caminho)
        .map_err(|e| format!("caminho_fora_da_prateleira: alvo ilegível ({e})"))?;
    if !alvo.starts_with(&raiz) {
        return Err(format!(
            "caminho_fora_da_prateleira: {} está fora da prateleira",
            caminho.display()
        ));
    }
    Ok(alvo)
}

/// Canônico de `caminho` só se ele ficar sob `raiz_canonica` (já
/// canonicalizada); ausente/ilegível/fora = `None`. Base das varreduras da
/// Biblioteca: a raiz passada é a pasta da campanha CANÔNICA (resolvida sob
/// `roots.saida`), então junction/symlink de sub-raiz ou arquivo p/ fora da
/// campanha não passa — mesmo quando o alvo está dentro de `roots.saida` mas
/// fora desta campanha. Junction legítima na própria raiz não quebra: quem
/// chama canonicaliza a raiz antes (como `caminho_sob_a_raiz`).
fn canonico_sob_raiz(raiz_canonica: &Path, caminho: &Path) -> Option<PathBuf> {
    let alvo = std::fs::canonicalize(caminho).ok()?;
    alvo.starts_with(raiz_canonica).then_some(alvo)
}

/// Sub-raiz (`cortes`/`documentos`/`transcricao`) canônica sob a pasta
/// canônica da campanha; ausente ou juncionada p/ fora = `None` (vazia).
fn sub_raiz_canonica(pasta_canonica: &Path, nome: &str) -> Option<PathBuf> {
    canonico_sob_raiz(pasta_canonica, &pasta_canonica.join(nome))
}

/// `true` quando a sub-raiz existe lexicalmente mas o canônico não fica sob
/// a campanha (junction p/ fora): o detalhe trata como vazia + warning
/// nomeado, em vez de sumir em silêncio.
fn sub_raiz_existe_fora(pasta_canonica: &Path, nome: &str) -> bool {
    let p = pasta_canonica.join(nome);
    (p.is_dir() || p.is_symlink()) && sub_raiz_canonica(pasta_canonica, nome).is_none()
}

/// Leitura do brief resolvida SOB a pasta da campanha (id validado, teto de
/// tamanho com corte nomeado). Ausente/vazio = presente=false + código
/// `brief_ausente`; pasta inexistente e id inválido = erro nomeado.
fn ler_brief_de(shelf_root: &Path, id: &str) -> Result<BriefRetorno, String> {
    let pasta = caminho_pasta_campanha(shelf_root, id)?;
    if !pasta.is_dir() {
        return Err(format!("pasta_inexistente: {id} não existe na prateleira"));
    }
    // F5: pasta (junction) fora da raiz canônica = recusado antes de ler.
    caminho_sob_a_raiz(shelf_root, &pasta)?;
    let bloqueado = bloqueado_do_atual(&pasta);
    let caminho = pasta.join("brief.txt");
    // F5: brief.txt (junction/symlink) fora da raiz = conteúdo não servido.
    if caminho.exists() || caminho.is_symlink() {
        caminho_sob_a_raiz(shelf_root, &caminho)?;
    }
    if !caminho.is_file() {
        return Ok(BriefRetorno {
            presente: false,
            texto: String::new(),
            truncado: false,
            bloqueado_ate_entrar: bloqueado,
            codigo: Some("brief_ausente".to_string()),
        });
    }
    let meta = std::fs::metadata(&caminho)
        .map_err(|e| format!("brief_ilegivel: {e}"))?;
    if meta.len() > BRIEF_MAX_BYTES {
        // Teto nomeado: lê só o começo (nunca o arquivo inteiro p/ a UI).
        let mut arquivo = std::fs::File::open(&caminho)
            .map_err(|e| format!("brief_ilegivel: {e}"))?;
        let mut buf = Vec::new();
        Read::take(&mut arquivo, BRIEF_MAX_BYTES)
            .read_to_end(&mut buf)
            .map_err(|e| format!("brief_ilegivel: {e}"))?;
        return Ok(BriefRetorno {
            presente: true,
            texto: String::from_utf8_lossy(&buf).into_owned(),
            truncado: true,
            bloqueado_ate_entrar: bloqueado,
            codigo: Some("brief_truncado".to_string()),
        });
    }
    let texto = std::fs::read_to_string(&caminho)
        .map_err(|e| format!("brief_ilegivel: {e}"))?;
    if texto.trim().is_empty() {
        return Ok(BriefRetorno {
            presente: false,
            texto: String::new(),
            truncado: false,
            bloqueado_ate_entrar: bloqueado,
            codigo: Some("brief_ausente".to_string()),
        });
    }
    Ok(BriefRetorno {
        presente: true,
        texto,
        truncado: false,
        bloqueado_ate_entrar: bloqueado,
        codigo: None,
    })
}

#[tauri::command]
fn ler_brief(external_id: String) -> Result<BriefRetorno, String> {
    let (shelf_root, _) = carregar_raizes()?;
    ler_brief_de(&shelf_root, &external_id)
}

/// `explorer.exe` com o caminho resolvido no Rust como argumento único
/// (a UI nunca manda caminho). Windows-only aceito (app é Windows);
/// falha de spawn = `explorer_falhou` nomeado. Não esperamos o exit do
/// Explorer (ele devolve 1/elege a janela existente até no sucesso).
fn spawn_explorer(caminho: &Path) -> Result<(), String> {
    Command::new("explorer.exe")
        .arg(caminho)
        .spawn()
        .map(|_| ())
        .map_err(|e| format!("explorer_falhou: não consegui abrir {} no Explorer ({e})", caminho.display()))
}

/// Existência checada ANTES de qualquer spawn: id válido com pasta apagada
/// (índice velho) = `pasta_inexistente` nomeado, zero `explorer.exe`.
fn validar_pasta_existente(caminho: &Path) -> Result<(), String> {
    if !caminho.is_dir() {
        return Err(format!(
            "pasta_inexistente: {} não é um diretório existente",
            caminho.display()
        ));
    }
    Ok(())
}

fn abrir_pasta_com<F>(caminho: &Path, lancar: F) -> Result<(), String>
where
    F: FnOnce(&Path) -> Result<(), String>,
{
    validar_pasta_existente(caminho)?;
    lancar(caminho)
}

fn abrir_pasta_campanha_com<F>(
    shelf_root: &Path,
    id: &str,
    lancar: F,
) -> Result<(), String>
where
    F: FnOnce(&Path) -> Result<(), String>,
{
    let pasta = caminho_pasta_campanha(shelf_root, id)?;
    abrir_pasta_com(&pasta, lancar)
}

fn abrir_pasta_prateleira_com<F>(shelf_root: &Path, lancar: F) -> Result<(), String>
where
    F: FnOnce(&Path) -> Result<(), String>,
{
    abrir_pasta_com(shelf_root, lancar)
}

#[tauri::command]
fn abrir_pasta_campanha(external_id: String) -> Result<(), String> {
    let (shelf_root, _) = carregar_raizes()?;
    abrir_pasta_campanha_com(&shelf_root, &external_id, spawn_explorer)
}

#[tauri::command]
fn abrir_pasta_prateleira() -> Result<(), String> {
    let (shelf_root, _) = carregar_raizes()?;
    abrir_pasta_prateleira_com(&shelf_root, spawn_explorer)
}

// ---------------------------------------------------------------------------
// Biblioteca: campanhas promovidas sob `roots.saida` (Cortes/) — SÓ LEITURA.
// `ler_biblioteca` (sidebar), `ler_detalhe_campanha` (tela de detalhe) e
// `abrir_item_campanha` (Explorer). Nenhum arquivo de campanha é escrito,
// apagado ou renomeado por aqui; `rel` é validado segmento a segmento no
// Rust. Garantia real (pós-fix junction): a pasta da campanha é
// canonicalizada e exigida sob a raiz canônica `roots.saida`
// (`caminho_sob_a_raiz`/`varredura_promovidas` — campanha juncionada p/ fora
// é pulada da lista e recusada no detalhe), e cada sub-raiz
// (`cortes`/`documentos`/`transcricao`) e arquivo lido (capa, YAMLs) só é
// aberto se o canônico ficar sob a pasta CANÔNICA da campanha
// (`canonico_sob_raiz`/`sub_raiz_canonica`); sub-raiz juncionada p/ fora
// conta como vazia + warning nomeado, capa symlink p/ fora = sem capa.
// Junction legítima na própria raiz `roots.saida` não quebra: a checagem é
// sempre contra a raiz canonicalizada.
// ---------------------------------------------------------------------------

const CLIPES_TETO: usize = 500;
const LISTA_TOPO_TETO: usize = 100;

#[derive(Serialize, Clone, Debug)]
pub struct BibliotecaItem {
    pub rel: String,
    pub tipo: String,
    pub influenciador: String,
    pub campanha: String,
    pub nome_exibicao: String,
    pub num_clipes: usize,
    pub capa_data_uri: Option<String>,
}

#[derive(Serialize, Clone, Debug, Default)]
pub struct FonteUi {
    pub id: String,
    pub tipo: String,
    pub arquivo: String,
    pub url: String,
    pub offset: Option<f64>,
}

#[derive(Serialize, Clone, Debug)]
pub struct ClipeUi {
    /// Relativo à raiz da campanha, com `/` (ex.: `cortes/C01/clipe.mp4`).
    pub relativo: String,
    pub nome: String,
    pub tamanho_bytes: u64,
    /// mtime epoch (s); 0 = indisponível.
    pub modificado: u64,
}

#[derive(Serialize, Clone, Debug)]
pub struct ArquivoUi {
    pub nome: String,
    pub tamanho_bytes: u64,
}

#[derive(Serialize, Clone, Debug)]
pub struct DetalheCampanha {
    pub rel: String,
    pub tipo: String,
    pub influenciador: String,
    pub campanha: String,
    pub nome_exibicao: String,
    pub titulo: String,
    pub agencia: String,
    pub categoria: String,
    pub status: String,
    pub external_id: String,
    pub capa_data_uri: Option<String>,
    pub warnings: Vec<String>,
    // Origem na prateleira (`.clippia/campanha.json`); ausente = presente=false.
    pub origem_presente: bool,
    pub origem_external_id: String,
    pub origem_status: String,
    pub origem_source: String,
    pub origem_nome: String,
    pub origem_episodio_url: String,
    // Fontes (`documentos/fontes.yaml`): `ok` | `fontes_ausentes` | `fontes_ilegivel`.
    pub fontes_estado: String,
    pub fontes: Vec<FonteUi>,
    pub clipes: Vec<ClipeUi>,
    pub clipes_truncado: bool,
    pub clipes_total: usize,
    pub documentos: Vec<ArquivoUi>,
    pub transcricao: Vec<String>,
    pub transcricao_total: usize,
}

/// Um segmento de `rel` é nome de pasta, nunca caminho: sem separador,
/// absoluto, drive, `.`/`..` ou controle. Espaços internos (pasta de clipe
/// com título) são aceitos — só traversal é recusado.
fn segmento_campanha_valido(seg: &str) -> bool {
    if seg.is_empty() || seg.len() > 200 || seg == "." || seg == ".." {
        return false;
    }
    if seg.trim() != seg {
        return false;
    }
    !seg.chars().any(|c| matches!(c, '/' | '\\' | ':' | '\0') || (c as u32) < 0x20 || (c as u32) == 0x7f)
}

/// `rel` da Biblioteca: 1–3 segmentos (tipo/influenciador/campanha; níveis
/// superiores só pela tolerância histórica da varredura). Qualquer outra
/// forma = `caminho_fora_da_prateleira` nomeado, antes de tocar o disco.
fn validar_rel_biblioteca(rel: &str) -> Result<Vec<String>, String> {
    let erro = || {
        format!(
            "caminho_fora_da_prateleira: rel {rel:?} recusado (esperados 1–3 segmentos tipo/influenciador/campanha, sem .. nem absoluto)"
        )
    };
    if rel.is_empty() || rel.starts_with('/') || rel.starts_with('\\') {
        return Err(erro());
    }
    let normalizado = rel.replace('\\', "/");
    let segs: Vec<String> = normalizado.split('/').map(|s| s.to_string()).collect();
    if segs.is_empty() || segs.len() > 3 || !segs.iter().all(|s| segmento_campanha_valido(s)) {
        return Err(erro());
    }
    Ok(segs)
}

fn mtime_epoch(meta: &std::fs::Metadata) -> u64 {
    meta.modified()
        .ok()
        .and_then(|t| t.duration_since(UNIX_EPOCH).ok())
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

/// YAML lido sob a raiz: ausente = `None` sem warning; presente mas
/// fora da raiz/ilegível = `None` + warning nomeado (nunca derruba a tela).
fn ler_yaml_sob_raiz(
    raiz: &Path,
    caminho: &Path,
    codigo_ilegivel: &str,
    warnings: &mut Vec<String>,
) -> Option<Value> {
    if !caminho.is_file() && !caminho.is_symlink() {
        return None;
    }
    if caminho_sob_a_raiz(raiz, caminho).is_err() {
        warnings.push(codigo_ilegivel.to_string());
        return None;
    }
    match std::fs::read_to_string(caminho).ok().and_then(|t| yaml_valor(&t).ok()) {
        Some(v) => Some(v),
        None => {
            warnings.push(codigo_ilegivel.to_string());
            None
        }
    }
}

fn texto_primeiro(doc: &Value, chaves: &[&str]) -> String {
    for k in chaves {
        let t = texto_de(doc.get(*k));
        if !t.trim().is_empty() {
            return t;
        }
    }
    String::new()
}

/// Agência no `campanha.yaml` real é mapa (`agency: {name, slug, ...}`);
/// tolera também string simples.
fn agencia_de(doc: &Value) -> String {
    for k in ["agency", "agencia"] {
        match doc.get(k) {
            Some(Value::String(s)) if !s.trim().is_empty() => return s.clone(),
            Some(Value::Object(_)) => {
                let t = texto_primeiro(
                    doc.get(k).unwrap_or(&Value::Null),
                    &["name", "nome", "title", "titulo"],
                );
                if !t.trim().is_empty() {
                    return t;
                }
            }
            _ => {}
        }
    }
    String::new()
}

/// Capa da campanha promovida: `folder.ico` ou `capa.jpg|png|webp` na raiz
/// da campanha, mesmo teto/sniff das capas da prateleira. Ico vai como
/// `image/x-icon` (a UI trata `<img>` que não renderizar como placeholder).
fn capa_biblioteca(pasta: &Path) -> Option<String> {
    // Pasta canonicalizada; candidato só é lido se o canônico ficar sob ela
    // — `folder.ico`/`capa.*` symlink p/ fora da campanha = sem capa
    // (placeholder), conteúdo externo nunca é lido.
    let pasta_canonica = std::fs::canonicalize(pasta).ok()?;
    for nome in ["folder.ico", "capa.jpg", "capa.png", "capa.webp"] {
        let caminho = pasta_canonica.join(nome);
        if caminho.is_file() {
            let Some(canonico) = canonico_sob_raiz(&pasta_canonica, &caminho) else {
                continue;
            };
            let meta = std::fs::metadata(&canonico).ok()?;
            if meta.len() > CAPA_MAX_BYTES {
                return None;
            }
            let dados = std::fs::read(&canonico).ok()?;
            return sniff_capa(&dados)
                .map(|mime| format!("data:{mime};base64,{}", base64_encode(&dados)));
        }
    }
    None
}

/// Contagem barata de clipes: `.mp4` sob `cortes/` fora de qualquer
/// `_fontes`, recursiva, parando ao passar do teto (nunca abre vídeo).
fn contar_clipes_campanha(pasta: &Path) -> usize {
    // `cortes/` só é percorrido se o canônico ficar sob a pasta canônica da
    // campanha — junction p/ fora = 0 sem abrir nada de fora. Subpastas
    // juncionadas idem (canônico conferido antes de descer; visitados evita
    // ciclo de junction interna apontando p/ ancestral dentro da campanha).
    let Ok(pasta_canonica) = std::fs::canonicalize(pasta) else {
        return 0;
    };
    let Some(cortes) = sub_raiz_canonica(&pasta_canonica, "cortes") else {
        return 0;
    };
    let mut total = 0usize;
    let mut pilha = vec![cortes];
    let mut visitados = std::collections::HashSet::new();
    while let Some(dir) = pilha.pop() {
        if !visitados.insert(dir.clone()) {
            continue;
        }
        let Ok(entries) = std::fs::read_dir(&dir) else { continue };
        for e in entries.flatten() {
            let nome = e.file_name().to_string_lossy().to_string();
            let ft = match e.file_type() {
                Ok(f) => f,
                Err(_) => continue,
            };
            if ft.is_dir() || ft.is_symlink() {
                if nome != "_fontes" {
                    if let Some(canonico) = canonico_sob_raiz(&pasta_canonica, &e.path()) {
                        if canonico.is_dir() {
                            pilha.push(canonico);
                        }
                    }
                }
            } else if ft.is_file() && nome.to_lowercase().ends_with(".mp4") {
                if canonico_sob_raiz(&pasta_canonica, &e.path()).is_some() {
                    total += 1;
                    if total > CLIPES_TETO {
                        return total;
                    }
                }
            }
        }
    }
    total
}

/// Varredura de clipes do detalhe: recursiva fora de `_fontes`, teto
/// defensivo (coleta até `teto`; a contagem total segue até o fim da árvore).
fn varrer_clipes(pasta: &Path, teto: usize) -> (Vec<ClipeUi>, bool, usize) {
    // Mesma disciplina de `contar_clipes_campanha`: `cortes/` e subpastas só
    // descem se o canônico ficar sob a pasta canônica da campanha; junction
    // p/ fora = lista vazia/total 0 (o warning nomeado fica no chamador).
    let Ok(pasta_canonica) = std::fs::canonicalize(pasta) else {
        return (Vec::new(), false, 0);
    };
    let Some(cortes) = sub_raiz_canonica(&pasta_canonica, "cortes") else {
        return (Vec::new(), false, 0);
    };
    let mut coletados: Vec<ClipeUi> = Vec::new();
    let mut total = 0usize;
    let mut pilha = vec![cortes];
    let mut visitados = std::collections::HashSet::new();
    while let Some(dir) = pilha.pop() {
        if !visitados.insert(dir.clone()) {
            continue;
        }
        let Ok(entries) = std::fs::read_dir(&dir) else { continue };
        for e in entries.flatten() {
            let nome = e.file_name().to_string_lossy().to_string();
            let ft = match e.file_type() {
                Ok(f) => f,
                Err(_) => continue,
            };
            if ft.is_dir() || ft.is_symlink() {
                if nome != "_fontes" {
                    if let Some(canonico) = canonico_sob_raiz(&pasta_canonica, &e.path()) {
                        if canonico.is_dir() {
                            pilha.push(canonico);
                        }
                    }
                }
            } else if ft.is_file() && nome.to_lowercase().ends_with(".mp4") {
                if canonico_sob_raiz(&pasta_canonica, &e.path()).is_none() {
                    continue;
                }
                total += 1;
                if coletados.len() < teto {
                    let caminho = e.path();
                    let meta = e.metadata().ok();
                    let relativo = caminho
                        .strip_prefix(&pasta_canonica)
                        .map(|p| {
                            p.components()
                                .map(|c| c.as_os_str().to_string_lossy().to_string())
                                .collect::<Vec<_>>()
                                .join("/")
                        })
                        .unwrap_or_else(|_| nome.clone());
                    coletados.push(ClipeUi {
                        relativo,
                        nome: nome.clone(),
                        tamanho_bytes: meta.as_ref().map(|m| m.len()).unwrap_or(0),
                        modificado: meta.as_ref().map(mtime_epoch).unwrap_or(0),
                    });
                }
            }
        }
    }
    coletados.sort_by(|a, b| a.relativo.cmp(&b.relativo));
    let truncado = total > teto;
    (coletados, truncado, total)
}

/// Topo de UMA sub-raiz da campanha (`documentos`/`transcricao`): só abre a
/// sub-raiz se o canônico ficar sob a pasta canônica da campanha (junction
/// p/ fora = vazia, warning no chamador) e só lista arquivo cujo canônico
/// também fica sob a campanha (symlink de arquivo p/ fora é pulado).
fn listar_arquivos_topo(pasta: &Path, sub_raiz: &str, teto: usize) -> (Vec<ArquivoUi>, usize) {
    let mut achados: Vec<ArquivoUi> = Vec::new();
    let mut total = 0usize;
    let Ok(pasta_canonica) = std::fs::canonicalize(pasta) else {
        return (achados, total);
    };
    let Some(dir) = sub_raiz_canonica(&pasta_canonica, sub_raiz) else {
        return (achados, total);
    };
    if let Ok(entries) = std::fs::read_dir(&dir) {
        for e in entries.flatten() {
            if !e.path().is_file()
                || canonico_sob_raiz(&pasta_canonica, &e.path()).is_none()
            {
                continue;
            }
            total += 1;
            if achados.len() < teto {
                achados.push(ArquivoUi {
                    nome: e.file_name().to_string_lossy().to_string(),
                    tamanho_bytes: e.metadata().map(|m| m.len()).unwrap_or(0),
                });
            }
        }
    }
    achados.sort_by(|a, b| a.nome.cmp(&b.nome));
    (achados, total)
}

fn biblioteca_de(saida_root: &Path) -> Vec<BibliotecaItem> {
    let mut itens = Vec::new();
    for (segs, pasta) in varredura_promovidas(saida_root) {
        // Defesa em profundidade além do filtro da varredura compartilhada:
        // pasta fora da raiz canônica = item PULADO da lista (comportamento
        // escolhido — `BibliotecaItem` não tem campo de warnings e lista não
        // deve levar item cujo conteúdo não pode ser lido; o rastro fica na
        // varredura compartilhada e no erro nomeado do detalhe). Legítimas
        // (canônico sob a raiz, incl. junction na própria raiz) passam iguais.
        let Ok(pasta_canonica) = caminho_sob_a_raiz(saida_root, &pasta) else {
            continue;
        };
        let mut avisos_ign: Vec<String> = Vec::new();
        let titulo = ler_yaml_sob_raiz(
            &pasta_canonica,
            &pasta_canonica.join("documentos").join("campanha.yaml"),
            "campanha_yaml_ilegivel",
            &mut avisos_ign,
        )
        .map(|doc| texto_primeiro(&doc, &["title", "titulo", "nome", "name"]))
        .unwrap_or_default();
        let ultimo = segs.last().cloned().unwrap_or_default();
        itens.push(BibliotecaItem {
            rel: segs.join("/"),
            tipo: segs.first().cloned().unwrap_or_default(),
            influenciador: if segs.len() >= 3 {
                segs.get(1).cloned().unwrap_or_default()
            } else {
                String::new()
            },
            campanha: if segs.len() >= 3 {
                ultimo.clone()
            } else if segs.len() == 2 {
                ultimo.clone()
            } else {
                String::new()
            },
            nome_exibicao: if titulo.trim().is_empty() { ultimo } else { titulo },
            num_clipes: contar_clipes_campanha(&pasta_canonica),
            capa_data_uri: capa_biblioteca(&pasta_canonica),
        });
    }
    itens
}

#[tauri::command]
fn ler_biblioteca() -> Result<Vec<BibliotecaItem>, String> {
    let (_, saida_root) = carregar_raizes()?;
    Ok(biblioteca_de(&saida_root))
}

/// Pasta da campanha sob a raiz de saída: rel validado, existência e
/// canonicalização sob a raiz (`caminho_sob_a_raiz` fail-closed).
fn caminho_campanha_biblioteca(
    saida_root: &Path,
    rel: &str,
) -> Result<(PathBuf, Vec<String>), String> {
    let segs = validar_rel_biblioteca(rel)?;
    let mut pasta = saida_root.to_path_buf();
    for s in &segs {
        pasta.push(s);
    }
    if !pasta.is_dir() {
        return Err(format!("pasta_inexistente: campanha {rel:?} não existe na Biblioteca"));
    }
    caminho_sob_a_raiz(saida_root, &pasta)?;
    Ok((pasta, segs))
}

fn ler_fontes_biblioteca(pasta: &Path, warnings: &mut Vec<String>) -> (Vec<FonteUi>, String) {
    // Sob a pasta CANÔNICA da campanha (não só sob `roots.saida`):
    // `documentos/` juncionado p/ fora (ou `fontes.yaml` symlink p/ fora da
    // campanha) = `fontes_ilegivel` nomeado, conteúdo não lido.
    let Ok(pasta_canonica) = std::fs::canonicalize(pasta) else {
        warnings.push("fontes_ilegivel".to_string());
        return (Vec::new(), "fontes_ilegivel".to_string());
    };
    let caminho = pasta_canonica.join("documentos").join("fontes.yaml");
    if !caminho.is_file() && !caminho.is_symlink() {
        return (Vec::new(), "fontes_ausentes".to_string());
    }
    if caminho_sob_a_raiz(&pasta_canonica, &caminho).is_err() {
        warnings.push("fontes_ilegivel".to_string());
        return (Vec::new(), "fontes_ilegivel".to_string());
    }
    let texto = match std::fs::read_to_string(&caminho) {
        Ok(t) => t,
        Err(_) => {
            warnings.push("fontes_ilegivel".to_string());
            return (Vec::new(), "fontes_ilegivel".to_string());
        }
    };
    let doc = match yaml_valor(&texto) {
        Ok(d) => d,
        Err(_) => {
            warnings.push("fontes_ilegivel".to_string());
            return (Vec::new(), "fontes_ilegivel".to_string());
        }
    };
    // Schema `clippia/fontes/1` (`app/core/sources.py` + writers/fontes.py):
    // `fontes:` id -> {arquivo, offset_s, tipo, video_id?, url/link?}.
    if doc.get("schema").and_then(|v| v.as_str()) != Some("clippia/fontes/1") {
        warnings.push("fontes_ilegivel".to_string());
        return (Vec::new(), "fontes_ilegivel".to_string());
    }
    let mapa = match doc.get("fontes") {
        Some(Value::Object(m)) => m.clone(),
        _ => {
            warnings.push("fontes_ilegivel".to_string());
            return (Vec::new(), "fontes_ilegivel".to_string());
        }
    };
    let mut fontes: Vec<FonteUi> = Vec::new();
    for (id, entrada) in &mapa {
        if !matches!(entrada, Value::Object(_)) {
            warnings.push(format!("fontes_entrada_invalida:{id}"));
            continue;
        }
        let offset = match entrada.get("offset_s") {
            Some(Value::Number(n)) => n.as_f64(),
            Some(Value::String(s)) => s.trim().parse::<f64>().ok(),
            _ => None,
        };
        fontes.push(FonteUi {
            id: id.clone(),
            tipo: texto_de(entrada.get("tipo")),
            arquivo: texto_de(entrada.get("arquivo")),
            url: texto_primeiro(entrada, &["url", "link", "youtube_id", "video_id"]),
            offset,
        });
    }
    fontes.sort_by(|a, b| a.id.cmp(&b.id));
    (fontes, "ok".to_string())
}

fn detalhe_de(saida_root: &Path, rel: &str) -> Result<DetalheCampanha, String> {
    let (pasta, segs) = caminho_campanha_biblioteca(saida_root, rel)?;
    // Pasta canônica sob `roots.saida` (já validada acima): toda leitura
    // abaixo exige canônico sob ELA — sub-raiz/arquivo juncionado p/ fora da
    // campanha é vazio + warning nomeado, nunca conteúdo servido.
    let pasta_canonica = caminho_sob_a_raiz(saida_root, &pasta)?;
    let mut warnings: Vec<String> = Vec::new();

    // Identidade: `documentos/campanha.yaml` tolerante (ausente/ilegível =
    // warning nomeado, nunca tela derrubada).
    let caminho_camp = pasta_canonica.join("documentos").join("campanha.yaml");
    let doc_camp = if caminho_camp.is_file() || caminho_camp.is_symlink() {
        ler_yaml_sob_raiz(&pasta_canonica, &caminho_camp, "campanha_yaml_ilegivel", &mut warnings)
    } else {
        warnings.push("campanha_yaml_ausente".to_string());
        None
    };
    let (titulo, agencia, categoria, status, external_id) = match &doc_camp {
        Some(doc) => (
            texto_primeiro(doc, &["title", "titulo", "nome", "name"]),
            agencia_de(doc),
            texto_primeiro(doc, &["category", "categoria"]),
            texto_primeiro(doc, &["status_text", "status"]),
            texto_primeiro(doc, &["external_id"]),
        ),
        None => (String::new(), String::new(), String::new(), String::new(), String::new()),
    };
    let ultimo = segs.last().cloned().unwrap_or_default();
    let nome_exibicao = if titulo.trim().is_empty() { ultimo.clone() } else { titulo.clone() };

    // Origem na prateleira: `.clippia/campanha.json` (só strings conhecidas).
    let mut origem = (false, String::new(), String::new(), String::new(), String::new(), String::new());
    if let Some(doc) = ler_yaml_sob_raiz(
        &pasta_canonica,
        &pasta_canonica.join(".clippia").join("campanha.json"),
        "origem_ilegivel",
        &mut warnings,
    ) {
        // O arquivo é JSON; `ler_yaml_sob_raiz` parseia YAML, que lê JSON.
        origem = (
            true,
            texto_primeiro(&doc, &["external_id"]),
            texto_primeiro(&doc, &["status"]),
            texto_primeiro(&doc, &["source"]),
            texto_primeiro(&doc, &["nome"]),
            texto_primeiro(&doc, &["episodio_url", "url"]),
        );
    }

    let (fontes, fontes_estado) = ler_fontes_biblioteca(&pasta_canonica, &mut warnings);
    // Sub-raiz juncionada p/ fora da campanha: vazia + warning nomeado
    // (`<sub>_fora_da_campanha`), nada de fora contado/listado.
    for sub in ["cortes", "documentos", "transcricao"] {
        if sub_raiz_existe_fora(&pasta_canonica, sub) {
            warnings.push(format!("{sub}_fora_da_campanha"));
        }
    }
    let (clipes, clipes_truncado, clipes_total) = varrer_clipes(&pasta_canonica, CLIPES_TETO);
    let (documentos, _doc_total) =
        listar_arquivos_topo(&pasta_canonica, "documentos", LISTA_TOPO_TETO);
    let (transcricao_arqs, transcricao_total) =
        listar_arquivos_topo(&pasta_canonica, "transcricao", LISTA_TOPO_TETO);

    Ok(DetalheCampanha {
        rel: segs.join("/"),
        tipo: if segs.len() >= 3 { segs[0].clone() } else { segs[0].clone() },
        influenciador: if segs.len() >= 3 { segs[1].clone() } else { String::new() },
        campanha: if segs.len() >= 2 { ultimo.clone() } else { String::new() },
        nome_exibicao,
        titulo,
        agencia,
        categoria,
        status,
        external_id,
        capa_data_uri: capa_biblioteca(&pasta_canonica),
        warnings,
        origem_presente: origem.0,
        origem_external_id: origem.1,
        origem_status: origem.2,
        origem_source: origem.3,
        origem_nome: origem.4,
        origem_episodio_url: origem.5,
        fontes_estado,
        fontes,
        clipes,
        clipes_truncado,
        clipes_total,
        documentos,
        transcricao: transcricao_arqs.iter().map(|a| a.nome.clone()).collect(),
        transcricao_total,
    })
}

#[tauri::command]
fn ler_detalhe_campanha(rel: String) -> Result<DetalheCampanha, String> {
    let (_, saida_root) = carregar_raizes()?;
    detalhe_de(&saida_root, &rel)
}

/// Sub-relativo de um clipe dentro da campanha (`cortes/C01/x.mp4`):
/// segmentos validados como no `rel`, sem absoluto/drive/`..`.
fn validar_sub_relativo(sub: &str) -> Result<Vec<String>, String> {
    let erro = || format!("caminho_fora_da_prateleira: sub-relativo {sub:?} recusado");
    if sub.is_empty() || sub.starts_with('/') || sub.starts_with('\\') {
        return Err(erro());
    }
    let normalizado = sub.replace('\\', "/");
    let segs: Vec<String> = normalizado.split('/').map(|s| s.to_string()).collect();
    if segs.is_empty() || !segs.iter().all(|s| segmento_campanha_valido(s)) {
        return Err(erro());
    }
    Ok(segs)
}

/// Resolve o alvo do Explorer ANTES de qualquer spawn (padrão F4):
/// inexistente = `pasta_inexistente` nomeado, zero `explorer.exe`.
/// Devolve `(caminho canônico, selecionar)` — `selecionar=true` só p/ clipe
/// (`explorer.exe /select,<arquivo>`, o usuário dá play no app padrão).
fn resolver_alvo_item(
    saida_root: &Path,
    rel: &str,
    alvo: &str,
    sub_relativo: Option<&str>,
) -> Result<(PathBuf, bool), String> {
    let (pasta, _segs) = caminho_campanha_biblioteca(saida_root, rel)?;
    match alvo {
        "pasta_campanha" => Ok((caminho_sob_a_raiz(saida_root, &pasta)?, false)),
        "pasta_documentos" | "pasta_transcricao" => {
            let nome = if alvo == "pasta_documentos" { "documentos" } else { "transcricao" };
            let alvo_p = pasta.join(nome);
            if !alvo_p.is_dir() {
                return Err(format!("pasta_inexistente: {} não existe nesta campanha", alvo_p.display()));
            }
            Ok((caminho_sob_a_raiz(saida_root, &alvo_p)?, false))
        }
        "pasta_clipe" => {
            let sub = sub_relativo.ok_or_else(|| {
                "alvo_invalido: pasta_clipe exige sub_relativo do clipe".to_string()
            })?;
            let segs = validar_sub_relativo(sub)?;
            if !segs
                .last()
                .is_some_and(|s| s.to_lowercase().ends_with(".mp4"))
            {
                return Err(format!("alvo_invalido: {sub:?} não é clipe .mp4"));
            }
            let mut alvo_p = pasta.clone();
            for s in &segs {
                alvo_p.push(s);
            }
            if !alvo_p.is_file() {
                return Err(format!("pasta_inexistente: clipe {sub:?} não existe nesta campanha"));
            }
            Ok((caminho_sob_a_raiz(saida_root, &alvo_p)?, true))
        }
        outro => Err(format!(
            "alvo_invalido: {outro:?} (esperado pasta_campanha|pasta_documentos|pasta_transcricao|pasta_clipe)"
        )),
    }
}

fn spawn_explorer_select(caminho: &Path) -> Result<(), String> {
    Command::new("explorer.exe")
        .arg(format!("/select,{}", caminho.display()))
        .spawn()
        .map(|_| ())
        .map_err(|e| format!("explorer_falhou: não consegui selecionar {} no Explorer ({e})", caminho.display()))
}

#[tauri::command]
fn abrir_item_campanha(rel: String, alvo: String, sub_relativo: Option<String>) -> Result<(), String> {
    let (_, saida_root) = carregar_raizes()?;
    let (caminho, selecionar) = resolver_alvo_item(&saida_root, &rel, &alvo, sub_relativo.as_deref())?;
    if selecionar {
        spawn_explorer_select(&caminho)
    } else {
        spawn_explorer(&caminho)
    }
}

// ---------------------------------------------------------------------------
// Settings (rodada Settings): ler/salvar `settings/scraper.yaml` com segurança.
// A UI manda SÓ os valores dos campos expostos como estrutura tipada; o Rust
// valida TODOS contra as faixas do loader (`app/scraper/config.py`) ANTES de
// tocar no arquivo e edita o YAML textualmente por chave (preserva comentários
// e chaves não expostas/desconhecidas). Escrita atômica: tmp no mesmo dir +
// rename. Inválido = erro nomeado e arquivo byte-idêntico.
// Campos NÃO expostos (preservados intactos, sem campo na tela):
// `schema`, `filters.budget_total_min_cents`, `filters.budget_total_max_cents`,
// `tick.lock_max_age_hours`, `browser.profile_dir`, `browser.channel`,
// `browser.headless` — e qualquer chave desconhecida presente/futura.
// ---------------------------------------------------------------------------

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
pub struct ConfigScraperEdit {
    pub searches: Vec<String>,
    pub max_new_folders_per_run: i64,
    pub max_detail_fetches_per_run: i64,
    pub max_refresh_fetches_per_run: i64,
    pub cpm_max_min_cents: i64,
    pub budget_remaining_min_cents: i64,
    pub budget_progress_max_bps: i64,
    pub status_in: Vec<String>,
    pub stale_after_hours: f64,
    pub browser_port: i64,
    pub browser_user_data_dir: String,
    pub browser_edge_exe: String,
    pub browser_launch: bool,
    pub browser_startup_timeout_ms: i64,
}

fn config_edit_padrao() -> ConfigScraperEdit {
    // Defaults literais de `app/scraper/config.py` (valem só p/ campo ausente).
    ConfigScraperEdit {
        searches: vec!["podcast".to_string()],
        max_new_folders_per_run: 10,
        max_detail_fetches_per_run: 20,
        max_refresh_fetches_per_run: 30,
        cpm_max_min_cents: 100,
        budget_remaining_min_cents: 50_000,
        budget_progress_max_bps: 9_000,
        status_in: vec!["active".to_string()],
        stale_after_hours: 3.0,
        browser_port: 9222,
        browser_user_data_dir: String::new(),
        browser_edge_exe: String::new(),
        browser_launch: true,
        browser_startup_timeout_ms: 15_000,
    }
}

fn erro_campo(campo: &str, detalhe: &str) -> String {
    format!("config_valor_invalido:{campo}: {detalhe}")
}

fn texto_linha_ok(s: &str, campo: &str) -> Result<String, String> {
    let t = s.trim().to_string();
    if t.chars().any(|c| c == '\n' || c == '\r' || c == '\0' || c == '\t') {
        return Err(erro_campo(campo, "texto não pode conter quebra de linha/tab"));
    }
    Ok(t)
}

fn normalizar_lista(valores: &[String], campo: &str) -> Result<Vec<String>, String> {
    let mut out: Vec<String> = Vec::new();
    for v in valores {
        let t = texto_linha_ok(v, campo)?;
        if t.is_empty() {
            return Err(erro_campo(campo, "item vazio não é permitido"));
        }
        // Loader (`_searches`/`_status_in`): trim + dedupe na ordem.
        if !out.contains(&t) {
            out.push(t);
        }
    }
    Ok(out)
}

/// Validação completa dos campos expostos, espelhando `config.py`
/// (`_inteiro`/`_horas`/`_searches`/`_status_in`/`_texto_opcional`).
/// Qualquer falha = erro nomeado ANTES de ler/escrever o arquivo.
fn validar_e_normalizar_config(mut cfg: ConfigScraperEdit) -> Result<ConfigScraperEdit, String> {
    cfg.searches = normalizar_lista(&cfg.searches, "discover.searches")?;
    if cfg.searches.is_empty() {
        return Err(erro_campo(
            "discover.searches",
            "lista vazia: a descoberta precisa de ao menos um termo",
        ));
    }
    cfg.status_in = normalizar_lista(&cfg.status_in, "filters.status_in")?;
    if cfg.status_in.is_empty() {
        return Err(erro_campo(
            "filters.status_in",
            "esperada lista não vazia de textos",
        ));
    }
    for (valor, campo) in [
        (cfg.max_new_folders_per_run, "discover.max_new_folders_per_run"),
        (cfg.max_detail_fetches_per_run, "discover.max_detail_fetches_per_run"),
        (cfg.max_refresh_fetches_per_run, "discover.max_refresh_fetches_per_run"),
        (cfg.cpm_max_min_cents, "filters.cpm_max_min_cents"),
        (cfg.budget_remaining_min_cents, "filters.budget_remaining_min_cents"),
    ] {
        if valor < 0 {
            return Err(erro_campo(campo, &format!("fora da faixa (>= 0): {valor}")));
        }
    }
    if !(0..=10_000).contains(&cfg.budget_progress_max_bps) {
        return Err(erro_campo(
            "filters.budget_progress_max_bps",
            &format!("fora da faixa (entre 0 e 10000): {}", cfg.budget_progress_max_bps),
        ));
    }
    if !cfg.stale_after_hours.is_finite() || cfg.stale_after_hours <= 0.0 {
        return Err(erro_campo(
            "tick.stale_after_hours",
            &format!("deve ser número > 0: {}", cfg.stale_after_hours),
        ));
    }
    if !(1..=65_535).contains(&cfg.browser_port) {
        return Err(erro_campo(
            "browser.port",
            &format!("fora da faixa (entre 1 e 65535): {}", cfg.browser_port),
        ));
    }
    if !(1..=120_000).contains(&cfg.browser_startup_timeout_ms) {
        return Err(erro_campo(
            "browser.startup_timeout_ms",
            &format!("fora da faixa (entre 1 e 120000): {}", cfg.browser_startup_timeout_ms),
        ));
    }
    cfg.browser_user_data_dir = texto_linha_ok(&cfg.browser_user_data_dir, "browser.user_data_dir")?;
    cfg.browser_edge_exe = texto_linha_ok(&cfg.browser_edge_exe, "browser.edge_exe")?;
    Ok(cfg)
}

// --- Parse estrito dos campos expostos (leitura da tela de Settings) ---

fn secao_estrita<'a>(doc: &'a Value, chave: &str) -> Result<Value, String> {
    match doc.get(chave) {
        None | Some(Value::Null) => Ok(Value::Null),
        Some(v @ Value::Object(_)) => Ok(v.clone()),
        Some(_) => Err(format!("config_tipo_invalido:{chave}: esperado mapa")),
    }
}

fn int_estrito(
    mapa: &Value,
    chave: &str,
    campo: &str,
    padrao: i64,
    minimo: i64,
    maximo: Option<i64>,
) -> Result<i64, String> {
    match mapa.get(chave) {
        None => Ok(padrao),
        Some(Value::Number(n)) if n.is_i64() || n.is_u64() => {
            let v = n.as_i64().unwrap_or(i64::MAX);
            if v < minimo || maximo.is_some_and(|max| v > max) {
                let faixa = match maximo {
                    None => format!(">= {minimo}"),
                    Some(max) => format!("entre {minimo} e {max}"),
                };
                Err(erro_campo(campo, &format!("fora da faixa ({faixa}): {v}")))
            } else {
                Ok(v)
            }
        }
        Some(v) => Err(format!(
            "config_tipo_invalido:{campo}: esperado inteiro, veio {}",
            tipo_nome(v)
        )),
    }
}

fn tipo_nome(v: &Value) -> &'static str {
    match v {
        Value::Null => "null",
        Value::Bool(_) => "bool",
        Value::Number(_) => "número",
        Value::String(_) => "texto",
        Value::Array(_) => "lista",
        Value::Object(_) => "mapa",
    }
}

fn horas_estrito(mapa: &Value, chave: &str, campo: &str, padrao: f64) -> Result<f64, String> {
    match mapa.get(chave) {
        None => Ok(padrao),
        Some(v) if v.is_number() => {
            let h = v.as_f64().unwrap_or(f64::NAN);
            if h.is_finite() && h > 0.0 {
                Ok(h)
            } else {
                Err(erro_campo(campo, &format!("deve ser > 0: {h}")))
            }
        }
        Some(v) => Err(format!(
            "config_tipo_invalido:{campo}: esperado número > 0, veio {}",
            tipo_nome(v)
        )),
    }
}

fn texto_opcional_estrito(mapa: &Value, chave: &str, campo: &str) -> Result<String, String> {
    match mapa.get(chave) {
        None | Some(Value::Null) => Ok(String::new()),
        Some(Value::String(s)) => Ok(s.trim().to_string()),
        Some(v) => Err(format!(
            "config_tipo_invalido:{campo}: esperado texto, veio {}",
            tipo_nome(v)
        )),
    }
}

fn bool_estrito(mapa: &Value, chave: &str, campo: &str, padrao: bool) -> Result<bool, String> {
    match mapa.get(chave) {
        None => Ok(padrao),
        Some(Value::Bool(b)) => Ok(*b),
        Some(v) => Err(format!(
            "config_tipo_invalido:{campo}: esperado booleano, veio {}",
            tipo_nome(v)
        )),
    }
}

fn lista_texto_estrita(
    mapa: &Value,
    chave: &str,
    campo: &str,
    padrao: &[&str],
    exigir_nao_vazia: bool,
) -> Result<Vec<String>, String> {
    match mapa.get(chave) {
        None => Ok(padrao.iter().map(|s| s.to_string()).collect()),
        Some(Value::Array(arr)) => {
            if exigir_nao_vazia && arr.is_empty() {
                return Err(erro_campo(campo, "esperada lista não vazia de textos"));
            }
            let mut brutos: Vec<String> = Vec::new();
            for item in arr {
                match item {
                    Value::String(s) => brutos.push(s.clone()),
                    _ => return Err(format!("config_tipo_invalido:{campo}: item não é texto")),
                }
            }
            normalizar_lista(&brutos, campo)
        }
        Some(v) => Err(format!(
            "config_tipo_invalido:{campo}: esperada lista, veio {}",
            tipo_nome(v)
        )),
    }
}

/// Parse estrito dos campos expostos; ausente = default do loader (`config.py`).
fn config_editavel_de(texto: &str) -> Result<ConfigScraperEdit, String> {
    let doc = yaml_valor(texto).map_err(|e| format!("scraper_config_ilegivel: {e}"))?;
    if !matches!(doc, Value::Object(_)) && !matches!(doc, Value::Null) {
        return Err("scraper_config_ilegivel: raiz deve ser um mapa".to_string());
    }
    if let Some(schema) = doc.get("schema") {
        if !matches!(schema, Value::Null) && schema.as_str() != Some("clippia/scraper-config/1") {
            return Err("config_tipo_invalido:schema: esperado 'clippia/scraper-config/1'".to_string());
        }
    }
    let discover = secao_estrita(&doc, "discover")?;
    let filters = secao_estrita(&doc, "filters")?;
    let tick = secao_estrita(&doc, "tick")?;
    let browser = secao_estrita(&doc, "browser")?;

    let searches = match discover.get("searches") {
        None | Some(Value::Null) => vec!["podcast".to_string()],
        Some(Value::Array(arr)) => {
            let mut brutos: Vec<String> = Vec::new();
            for (i, item) in arr.iter().enumerate() {
                match item.get("term") {
                    Some(Value::String(s)) if !s.trim().is_empty() => brutos.push(s.clone()),
                    _ => {
                        return Err(format!(
                            "config_tipo_invalido:discover.searches[{i}].term: term é obrigatório e deve ser texto não vazio"
                        ))
                    }
                }
            }
            normalizar_lista(&brutos, "discover.searches")?
        }
        Some(v) => {
            return Err(format!(
                "config_tipo_invalido:discover.searches: esperada lista, veio {}",
                tipo_nome(v)
            ))
        }
    };

    let cfg = ConfigScraperEdit {
        searches,
        max_new_folders_per_run: int_estrito(&discover, "max_new_folders_per_run", "discover.max_new_folders_per_run", 10, 0, None)?,
        max_detail_fetches_per_run: int_estrito(&discover, "max_detail_fetches_per_run", "discover.max_detail_fetches_per_run", 20, 0, None)?,
        max_refresh_fetches_per_run: int_estrito(&discover, "max_refresh_fetches_per_run", "discover.max_refresh_fetches_per_run", 30, 0, None)?,
        cpm_max_min_cents: int_estrito(&filters, "cpm_max_min_cents", "filters.cpm_max_min_cents", 100, 0, None)?,
        budget_remaining_min_cents: int_estrito(&filters, "budget_remaining_min_cents", "filters.budget_remaining_min_cents", 50_000, 0, None)?,
        budget_progress_max_bps: int_estrito(&filters, "budget_progress_max_bps", "filters.budget_progress_max_bps", 9_000, 0, Some(10_000))?,
        status_in: lista_texto_estrita(&filters, "status_in", "filters.status_in", &["active"], true)?,
        stale_after_hours: horas_estrito(&tick, "stale_after_hours", "tick.stale_after_hours", 3.0)?,
        browser_port: int_estrito(&browser, "port", "browser.port", 9222, 1, Some(65_535))?,
        browser_user_data_dir: texto_opcional_estrito(&browser, "user_data_dir", "browser.user_data_dir")?,
        browser_edge_exe: texto_opcional_estrito(&browser, "edge_exe", "browser.edge_exe")?,
        browser_launch: bool_estrito(&browser, "launch", "browser.launch", true)?,
        browser_startup_timeout_ms: int_estrito(&browser, "startup_timeout_ms", "browser.startup_timeout_ms", 15_000, 1, Some(120_000))?,
    };
    validar_e_normalizar_config(cfg)
}

fn caminho_scraper_yaml() -> PathBuf {
    raiz_repo().join("settings").join("scraper.yaml")
}

fn ler_config_de(caminho: &Path) -> Result<ConfigScraperEdit, String> {
    if !caminho.is_file() {
        // Loader: arquivo ausente = defaults (nunca erro na leitura).
        return Ok(config_edit_padrao());
    }
    let texto = ler_texto(caminho, "scraper_config_ilegivel")?;
    config_editavel_de(&texto)
}

#[tauri::command]
fn ler_config_scraper() -> Result<ConfigScraperEdit, String> {
    ler_config_de(&caminho_scraper_yaml())
}

// --- Edição textual dirigida por chave (preserva comentários/desconhecidos) ---

fn indent_de(linha: &str) -> usize {
    linha.chars().take_while(|c| *c == ' ').count()
}

fn eh_branca_ou_comentario(linha: &str) -> bool {
    let t = linha.trim_start();
    t.is_empty() || t.starts_with('#')
}

fn chave_topo(linha: &str) -> Option<String> {
    if indent_de(linha) != 0 {
        return None;
    }
    let t = linha.trim_start();
    if t.starts_with('#') || t.starts_with('-') {
        return None;
    }
    let (chave, _) = t.split_once(':')?;
    let chave = chave.trim();
    if chave.is_empty() || chave.chars().any(|c| c.is_whitespace()) {
        None
    } else {
        Some(chave.to_string())
    }
}

/// `(início, fim-exclusivo)` da seção top-level nas linhas.
fn faixa_secao(lines: &[String], secao: &str) -> Option<(usize, usize)> {
    let inicio = lines.iter().position(|l| chave_topo(l).as_deref() == Some(secao))?;
    let fim = (inicio + 1..lines.len())
        .find(|&i| chave_topo(&lines[i]).is_some())
        .unwrap_or(lines.len());
    Some((inicio, fim))
}

fn indent_filho(lines: &[String], faixa: (usize, usize)) -> usize {
    (faixa.0 + 1..faixa.1)
        .filter(|&i| !eh_branca_ou_comentario(&lines[i]))
        .map(|i| indent_de(&lines[i]))
        .filter(|&n| n > 0)
        .min()
        .unwrap_or(2)
}

fn achar_chave(lines: &[String], faixa: (usize, usize), chave: &str) -> Option<usize> {
    let filho = indent_filho(lines, faixa);
    (faixa.0 + 1..faixa.1).find(|&i| {
        let l = &lines[i];
        if indent_de(l) != filho {
            return false;
        }
        match l.trim_start().split_once(':') {
            Some((k, _)) => k.trim() == chave,
            None => false,
        }
    })
}

/// Comentário inline (a partir do `#` fora de aspas, precedido de espaço/início).
fn comentario_de(valor: &str) -> &str {
    let bytes = valor.as_bytes();
    let (mut em_simples, mut em_duplas) = (false, false);
    let mut i = 0;
    while i < bytes.len() {
        match bytes[i] {
            b'\\' if em_duplas => i += 1,
            b'\'' if !em_duplas => em_simples = !em_simples,
            b'"' if !em_simples => em_duplas = !em_duplas,
            b'#' if !em_simples && !em_duplas && (i == 0 || bytes[i - 1] == b' ' || bytes[i - 1] == b'\t') => {
                return &valor[i..];
            }
            _ => {}
        }
        i += 1;
    }
    ""
}

fn sufixo_comentario(valor: &str) -> String {
    let c = comentario_de(valor).trim_end();
    if c.is_empty() {
        String::new()
    } else {
        format!("  {c}")
    }
}

fn yaml_quote(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for c in s.chars() {
        match c {
            '\\' => out.push_str("\\\\"),
            '"' => out.push_str("\\\""),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            _ => out.push(c),
        }
    }
    out.push('"');
    out
}

fn escalar_yaml(s: &str) -> String {
    let especial_ini = "-?:,[]{}#&*!|>'\"%@`";
    let ok = !s.is_empty()
        && s == s.trim()
        && !s.starts_with(|c: char| especial_ini.contains(c))
        && !s.contains(": ")
        && !s.ends_with(':')
        && !s.contains(" #")
        && s.chars().all(|c| !matches!(c, '[' | ']' | '{' | '}' | ',' | '\n' | '\r' | '\t'));
    if ok {
        s.to_string()
    } else {
        yaml_quote(s)
    }
}

fn fim_do_bloco(lines: &[String], fim_secao: usize, idx_chave: usize, indent_chave: usize) -> usize {
    // Primeiro índice (a partir da chave) de linha não-branca/comentário com
    // indent <= indent_chave — ou o fim da seção. Linhas brancas finais do
    // bloco ficam fora (preservadas como separador).
    let mut ultimo_util = idx_chave + 1;
    let mut i = idx_chave + 1;
    while i < fim_secao {
        let l = &lines[i];
        if eh_branca_ou_comentario(l) {
            i += 1;
            continue;
        }
        if indent_de(l) <= indent_chave {
            break;
        }
        ultimo_util = i + 1;
        i += 1;
    }
    ultimo_util
}

fn substituir_escalar(lines: &mut Vec<String>, secao: &str, chave: &str, valor: &str) {
    match faixa_secao(lines, secao) {
        Some(faixa) => match achar_chave(lines, faixa, chave) {
            Some(idx) => {
                let antiga = lines[idx].clone();
                let indent = " ".repeat(indent_de(&antiga));
                let resto = antiga.split_once(':').map(|(_, v)| v).unwrap_or("");
                lines[idx] = format!("{indent}{chave}: {valor}{}", sufixo_comentario(resto));
            }
            None => {
                let mut pos = faixa.1;
                while pos > faixa.0 + 1 && lines[pos - 1].trim().is_empty() {
                    pos -= 1;
                }
                let indent = " ".repeat(indent_filho(lines, faixa));
                lines.insert(pos, format!("{indent}{chave}: {valor}"));
            }
        },
        None => {
            if !lines.is_empty() && !lines.last().is_some_and(|l| l.is_empty()) {
                lines.push(String::new());
            }
            lines.push(format!("{secao}:"));
            lines.push(format!("  {chave}: {valor}"));
        }
    }
}

fn substituir_searches(lines: &mut Vec<String>, novos: &[String]) {
    match faixa_secao(lines, "discover") {
        None => {
            if !lines.is_empty() && !lines.last().is_some_and(|l| l.is_empty()) {
                lines.push(String::new());
            }
            lines.push("discover:".to_string());
            lines.push("  searches:".to_string());
            for t in novos {
                lines.push(format!("    - term: {}", escalar_yaml(t)));
            }
        }
        Some(faixa) => match achar_chave(lines, faixa, "searches") {
            None => {
                let mut pos = faixa.1;
                while pos > faixa.0 + 1 && lines[pos - 1].trim().is_empty() {
                    pos -= 1;
                }
                let filho = indent_filho(lines, faixa);
                let mut bloco = vec![format!("{}searches:", " ".repeat(filho))];
                for t in novos {
                    bloco.push(format!("{}- term: {}", " ".repeat(filho + 2), escalar_yaml(t)));
                }
                lines.splice(pos..pos, bloco);
            }
            Some(idx) => {
                let filho = indent_de(&lines[idx]);
                let fim_bloco = fim_do_bloco(lines, faixa.1, idx, filho);
                // Itens `- ...` do bloco atual.
                let itens: Vec<usize> = (idx + 1..fim_bloco)
                    .filter(|&i| {
                        let t = lines[i].trim_start();
                        t == "-" || t.starts_with("- ")
                    })
                    .collect();
                let tem_term_em_todos = !itens.is_empty()
                    && itens.iter().all(|&i| {
                        let t = lines[i].trim_start().trim_start_matches('-').trim_start();
                        matches!(t.split_once(':'), Some((k, _)) if k.trim() == "term")
                    });
                if itens.len() == novos.len() && tem_term_em_todos {
                    // Mesma contagem: troca só o valor do `term`, preservando
                    // comentário inline e chaves extras do item.
                    for (pos, &i) in itens.iter().enumerate() {
                        let antiga = lines[i].clone();
                        let indent = " ".repeat(indent_de(&antiga));
                        let resto_item = antiga.trim_start().trim_start_matches('-').trim_start();
                        let resto_valor = resto_item.split_once(':').map(|(_, v)| v).unwrap_or("");
                        lines[i] = format!(
                            "{indent}- term: {}{}",
                            escalar_yaml(&novos[pos]),
                            sufixo_comentario(resto_valor)
                        );
                    }
                } else {
                    // Contagem mudou (ou item sem term na linha): reconstrói o
                    // bloco. Chaves extras POR ITEM somem neste ramo — o resto
                    // do arquivo (seções/chaves/comentários) fica intacto.
                    let novos_itens: Vec<String> = novos
                        .iter()
                        .map(|t| format!("{}- term: {}", " ".repeat(filho + 2), escalar_yaml(t)))
                        .collect();
                    lines.splice(idx + 1..fim_bloco, novos_itens);
                }
            }
        },
    }
}

fn substituir_status_in(lines: &mut Vec<String>, novos: &[String]) {
    let fluxo = format!(
        "[{}]",
        novos.iter().map(|s| escalar_yaml(s)).collect::<Vec<_>>().join(", ")
    );
    match faixa_secao(lines, "filters") {
        None => {
            if !lines.is_empty() && !lines.last().is_some_and(|l| l.is_empty()) {
                lines.push(String::new());
            }
            lines.push("filters:".to_string());
            lines.push(format!("  status_in: {fluxo}"));
        }
        Some(faixa) => match achar_chave(lines, faixa, "status_in") {
            None => {
                let mut pos = faixa.1;
                while pos > faixa.0 + 1 && lines[pos - 1].trim().is_empty() {
                    pos -= 1;
                }
                let indent = " ".repeat(indent_filho(lines, faixa));
                lines.insert(pos, format!("{indent}status_in: {fluxo}"));
            }
            Some(idx) => {
                let antiga = lines[idx].clone();
                let resto = antiga.split_once(':').map(|(_, v)| v).unwrap_or("");
                let valor_nucleo = resto.trim_end();
                let valor_nucleo =match comentario_de(resto) {
                    "" => valor_nucleo,
                    c => valor_nucleo[..valor_nucleo.len() - c.len()].trim_end(),
                };
                if !valor_nucleo.trim().is_empty() {
                    // Valor em fluxo na própria linha (`status_in: [active]`).
                    let indent = " ".repeat(indent_de(&antiga));
                    lines[idx] = format!("{indent}status_in: {fluxo}{}", sufixo_comentario(resto));
                } else {
                    // Lista em bloco: troca a linha pela forma em fluxo e
                    // remove os itens abaixo.
                    let filho = indent_de(&antiga);
                    let fim_bloco = fim_do_bloco(lines, faixa.1, idx, filho);
                    let indent = " ".repeat(filho);
                    lines[idx] = format!("{indent}status_in: {fluxo}{}", sufixo_comentario(resto));
                    lines.drain(idx + 1..fim_bloco);
                }
            }
        },
    }
}

fn fmt_horas(v: f64) -> String {
    if v.fract() == 0.0 && v.abs() <= 9_007_199_254_740_992.0 {
        format!("{}", v as i64)
    } else {
        format!("{v}")
    }
}

fn escrever_atomico(caminho: &Path, texto: &str) -> Result<(), String> {
    let pai = caminho.parent().unwrap_or_else(|| Path::new("."));
    let nome = caminho
        .file_name()
        .map(|n| n.to_string_lossy().to_string())
        .unwrap_or_else(|| "scraper.yaml".to_string());
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let tmp = pai.join(format!(".{nome}.tmp-{}-{nanos}", std::process::id()));
    let gravar = (|| -> Result<(), String> {
        let mut arq = std::fs::File::create(&tmp)
            .map_err(|e| format!("falha_io: não consegui criar o temporário da config ({e})"))?;
        arq.write_all(texto.as_bytes())
            .map_err(|e| format!("falha_io: não consegui escrever a config ({e})"))?;
        arq.sync_all()
            .map_err(|e| format!("falha_io: não consegui sincronizar a config ({e})"))?;
        Ok(())
    })();
    if let Err(e) = gravar {
        let _ = std::fs::remove_file(&tmp);
        return Err(e);
    }
    match std::fs::rename(&tmp, caminho) {
        Ok(()) => Ok(()),
        Err(_) => {
            // Windows pode recusar rename sobre destino existente em algumas
            // situações: remove o destino e tenta de novo (mesmo diretório).
            let _ = std::fs::remove_file(caminho);
            match std::fs::rename(&tmp, caminho) {
                Ok(()) => Ok(()),
                Err(e) => {
                    let _ = std::fs::remove_file(&tmp);
                    Err(format!("falha_io: não consegui gravar {} ({e})", caminho.display()))
                }
            }
        }
    }
}

/// Salva os campos expostos em `caminho` (fixture em tmp nos testes; comando
/// real aponta p/ `settings/scraper.yaml`). Valida ANTES de tocar no disco;
/// erro = arquivo byte-idêntico.
fn salvar_config_em(caminho: &Path, cfg_in: &ConfigScraperEdit) -> Result<ConfigScraperEdit, String> {
    let esperado = validar_e_normalizar_config(cfg_in.clone())?;
    let original = if caminho.is_file() {
        ler_texto(caminho, "scraper_config_ilegivel")?
    } else {
        String::new()
    };
    if !original.is_empty() {
        // YAML sintaticamente inválido/raiz estranha: recusa sem tocar.
        let doc = yaml_valor(&original).map_err(|e| format!("scraper_config_ilegivel: {e}"))?;
        if !matches!(doc, Value::Object(_)) && !matches!(doc, Value::Null) {
            return Err("scraper_config_ilegivel: raiz deve ser um mapa".to_string());
        }
    }
    let eol = if original.contains("\r\n") { "\r\n" } else { "\n" };
    let mut lines: Vec<String> = original.lines().map(|l| l.to_string()).collect();

    substituir_searches(&mut lines, &esperado.searches);
    substituir_escalar(&mut lines, "discover", "max_new_folders_per_run", &esperado.max_new_folders_per_run.to_string());
    substituir_escalar(&mut lines, "discover", "max_detail_fetches_per_run", &esperado.max_detail_fetches_per_run.to_string());
    substituir_escalar(&mut lines, "discover", "max_refresh_fetches_per_run", &esperado.max_refresh_fetches_per_run.to_string());
    substituir_escalar(&mut lines, "filters", "cpm_max_min_cents", &esperado.cpm_max_min_cents.to_string());
    substituir_escalar(&mut lines, "filters", "budget_remaining_min_cents", &esperado.budget_remaining_min_cents.to_string());
    substituir_escalar(&mut lines, "filters", "budget_progress_max_bps", &esperado.budget_progress_max_bps.to_string());
    substituir_status_in(&mut lines, &esperado.status_in);
    substituir_escalar(&mut lines, "tick", "stale_after_hours", &fmt_horas(esperado.stale_after_hours));
    substituir_escalar(&mut lines, "browser", "port", &esperado.browser_port.to_string());
    substituir_escalar(&mut lines, "browser", "user_data_dir", &yaml_quote(&esperado.browser_user_data_dir));
    substituir_escalar(&mut lines, "browser", "edge_exe", &yaml_quote(&esperado.browser_edge_exe));
    substituir_escalar(&mut lines, "browser", "launch", if esperado.browser_launch { "true" } else { "false" });
    substituir_escalar(&mut lines, "browser", "startup_timeout_ms", &esperado.browser_startup_timeout_ms.to_string());

    let mut novo_texto = lines.join(eol);
    novo_texto.push_str(eol);

    // Conferência semântica pós-edição textual ANTES de gravar: o parse
    // estrito do resultado tem de bater exatamente com o esperado.
    let conferido = config_editavel_de(&novo_texto)
        .map_err(|e| format!("config_escrita_invalida: o YAML editado não relê como esperado ({e}); arquivo intocado"))?;
    if conferido != esperado {
        return Err("config_escrita_invalida: valores relidos divergem do pedido; arquivo intocado".to_string());
    }
    escrever_atomico(caminho, &novo_texto)?;
    Ok(esperado)
}

#[tauri::command]
fn salvar_config_scraper(config: ConfigScraperEdit) -> Result<ConfigScraperEdit, String> {
    salvar_config_em(&caminho_scraper_yaml(), &config)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            ler_estado,
            run_tick_dry_run,
            run_tick,
            aprovar_campanha,
            rejeitar_campanha,
            ler_brief,
            abrir_pasta_campanha,
            abrir_pasta_prateleira,
            ler_config_scraper,
            salvar_config_scraper,
            ler_biblioteca,
            ler_detalhe_campanha,
            abrir_item_campanha
        ])
        .run(tauri::generate_context!())
        .expect("erro ao rodar o app Clippia Studio");
}

// ---------------------------------------------------------------------------
// Testes (fixtures em memória/tmp; nenhum caminho real é tocado)
// ---------------------------------------------------------------------------

#[cfg(test)]
mod testes {
    use super::*;

    #[test]
    fn paths_relativo_resolve_contra_raiz_do_repo() {
        let (prat, saida) = raizes_de_paths(
            "roots:\n  prateleira: \"data/campaigns\"\n  saida: \"C:/Users/x/Videos/Cortes\"\n",
            Path::new("C:/repo"),
        )
        .unwrap();
        assert_eq!(prat, Path::new("C:/repo/data/campaigns"));
        assert_eq!(saida, Path::new("C:/Users/x/Videos/Cortes"));
    }

    #[test]
    fn paths_top_level_e_default_do_backend() {
        let (prat, _) = raizes_de_paths("prateleira: \"data/mirror\"\n", Path::new("C:/repo")).unwrap();
        assert_eq!(prat, Path::new("C:/repo/data/mirror"));
        let (prat2, _) = raizes_de_paths("schema: x\n", Path::new("C:/repo")).unwrap();
        assert_eq!(prat2, Path::new("C:/repo/data/campaigns"));
    }

    #[test]
    fn chips_vem_do_yaml_nao_hardcoded() {
        let (cfg, avisos_cfg) = config_de_scraper(
            "discover:\n  searches:\n    - term: fortnite\nfilters:\n  cpm_max_min_cents: 250\n  budget_remaining_min_cents: 12345\n  budget_progress_max_bps: 5000\n  status_in: [active, paused]\ntick:\n  stale_after_hours: 7\n  lock_max_age_hours: 1\nbrowser:\n  port: 9333\n",
        )
        .unwrap();
        assert!(avisos_cfg.is_empty(), "{avisos_cfg:?}");
        assert_eq!(cfg.search_term, "fortnite");
        assert_eq!(cfg.cpm_max_min_cents, 250);
        assert_eq!(cfg.budget_remaining_min_cents, 12345);
        assert_eq!(cfg.budget_progress_max_bps, 5000);
        assert_eq!(cfg.status_in, vec!["active".to_string(), "paused".to_string()]);
        assert_eq!(cfg.stale_after_hours, 7.0);
        assert_eq!(cfg.browser_port, 9333);
    }

    #[test]
    fn config_tipo_errado_vira_warning_nomeado_nao_default_silencioso() {
        // `filters: 42` (tipo errado) + campo presente não-inteiro: warning
        // nomeado por campo, defaults nos campos ruins, resto segue lendo.
        let (cfg, avisos) = config_de_scraper(
            "discover:\n  searches:\n    - term: podcast\nfilters: 42\ntick:\n  stale_after_hours: \"cedo\"\nbrowser:\n  port: 99999\n",
        )
        .unwrap();
        assert!(avisos.iter().any(|w| w == "config_tipo_invalido:filters"), "{avisos:?}");
        assert!(avisos.iter().any(|w| w == "config_tipo_invalido:tick.stale_after_hours"), "{avisos:?}");
        assert!(avisos.iter().any(|w| w == "config_tipo_invalido:browser.port"), "{avisos:?}");
        assert_eq!(cfg.cpm_max_min_cents, 100); // default só com warning junto
        assert_eq!(cfg.stale_after_hours, 3.0);
        assert_eq!(cfg.browser_port, 9222);
        assert_eq!(cfg.search_term, "podcast"); // o que deu p/ ler, servido
        // Campo presente com tipo errado (inteiro como texto) também surface,
        // enquanto campo ausente segue default SEM warning (como o Python).
        let (cfg2, avisos2) = config_de_scraper("filters:\n  cpm_max_min_cents: \"250\"\n").unwrap();
        assert!(avisos2.iter().any(|w| w.contains("filters.cpm_max_min_cents")));
        assert_eq!(cfg2.cpm_max_min_cents, 100);
        let (_, avisos3) = config_de_scraper("filters:\n  cpm_max_min_cents: 250\n").unwrap();
        assert!(avisos3.is_empty(), "{avisos3:?}");
        // YAML sintaticamente inválido continua erro nomeado.
        assert!(config_de_scraper("\tfilters: [").is_err());
    }

    #[test]
    fn pill_prioridade_todas_as_combinacoes() {
        let s = |tick: bool, real: Option<bool>, inf: bool, cdp: bool| SinaisPill {
            tick_em_execucao: tick,
            vault_real_travado: real,
            vault_inferido_travado: inf,
            cdp_ok: cdp,
        };
        // 1) tick manda sobre tudo (vault real, inferido e CDP juntos).
        for real in [None, Some(true), Some(false)] {
            for inf in [false, true] {
                for cdp in [false, true] {
                    assert_eq!(decidir_pill(&s(true, real, inf, cdp)), "tick_em_execucao");
                }
            }
        }
        // 2) vault travado REAL manda sobre CDP (e não depende da inferência).
        assert_eq!(decidir_pill(&s(false, Some(true), false, true)), "vault_travado");
        assert_eq!(decidir_pill(&s(false, Some(true), true, false)), "vault_travado");
        // Vault destravado REAL (`ok`) vence a inferência velha dos runs.
        assert_eq!(decidir_pill(&s(false, Some(false), true, true)), "pareado_cdp");
        assert_eq!(decidir_pill(&s(false, Some(false), true, false)), "sem_sessao");
        // Sem sinal real, vale a inferência dos runs.
        assert_eq!(decidir_pill(&s(false, None, true, true)), "vault_travado");
        assert_eq!(decidir_pill(&s(false, None, false, true)), "pareado_cdp");
        // 4) nada: sem sessão.
        assert_eq!(decidir_pill(&s(false, None, false, false)), "sem_sessao");
        assert_eq!(decidir_pill(&s(false, Some(false), false, false)), "sem_sessao");
    }

    #[test]
    fn credentials_check_parse_so_o_codigo_mascarado() {
        // Ok: sufixo mascarado do item NUNCA volta (só o código).
        let c = codigo_do_credentials_check("scraper credentials check: contentrewards ok item=****a1b2\n");
        assert_eq!(c, "ok");
        assert!(!c.contains("a1b2"));
        assert_eq!(
            codigo_do_credentials_check("scraper credentials check: contentrewards vault_locked\n"),
            "vault_locked"
        );
        assert_eq!(
            codigo_do_credentials_check("scraper credentials check: contentrewards nao_configurado\n"),
            "nao_configurado"
        );
        assert_eq!(codigo_do_credentials_check("qualquer lixo sem código"), "indisponivel");
        assert_eq!(codigo_do_credentials_check(""), "indisponivel");
    }

    #[test]
    fn runs_corrompidos_contam_warning_agregado() {
        let shelf = tmp_shelf("runs-corrompidos");
        let runs_dir = shelf.join("runs");
        std::fs::create_dir_all(&runs_dir).unwrap();
        std::fs::write(
            runs_dir.join("20261214T100000-a.json"),
            r#"{"run_id":"a","status":"ok","started_at":"2026-12-14T10:00:00-03:00","dry_run":false,"counters":{"discovered":3},"warnings":["w1"]}"#,
        )
        .unwrap();
        std::fs::write(runs_dir.join("20261214T110000-b.json"), "{json-quebrado").unwrap();
        let (runs, ilegiveis) = ler_runs(&shelf, 5);
        assert_eq!(runs.len(), 1); // lista não derruba
        assert_eq!(runs[0].run_id, "a");
        assert_eq!(ilegiveis, 1);
        let _ = std::fs::remove_dir_all(&shelf);
    }

    #[test]
    fn credentials_check_ultimo_token_conhecido_vence_e_mascarado_nao_vaza() {
        // R1: `vault_locked` no meio, código conhecido depois → vence o último.
        assert_eq!(
            codigo_do_credentials_check("scraper credentials check: vault_locked ok item=****a1b2\n"),
            "ok"
        );
        // Vice-versa: primeiro conhecido é `ok`, `vault_locked` vem depois → vence o último.
        assert_eq!(
            codigo_do_credentials_check("scraper credentials check: ok vault_locked\n"),
            "vault_locked"
        );
        // Sufixo mascarado NUNCA volta (só o enum sai): nem o marcador, nem o resto.
        let c = codigo_do_credentials_check("scraper credentials check: contentrewards ok item=****a1b2\n");
        assert_eq!(c, "ok");
        assert!(!c.contains("****") && !c.contains("a1b2") && !c.contains("item="), "{c}");
    }

    #[test]
    fn pill_vault_nao_verificado_so_quando_real_inconclusivo_e_pill_aberta() {
        // R2: real inconclusivo (None) + pill aberta → rotula, inferido sim/não não muda.
        for pill in ["pareado_cdp", "sem_sessao"] {
            assert!(vault_nao_verificado(None, pill), "{pill}");
        }
        // Sinal real decide (ok/vault_locked) → verificado, sem sufixo.
        assert!(!vault_nao_verificado(Some(false), "pareado_cdp"));
        assert!(!vault_nao_verificado(Some(false), "sem_sessao"));
        assert!(!vault_nao_verificado(Some(true), "vault_travado"));
        // Estados com rótulo próprio (tick/vault) não ganham o sufixo.
        assert!(!vault_nao_verificado(None, "vault_travado"));
        assert!(!vault_nao_verificado(None, "tick_em_execucao"));
    }

    #[test]
    fn searches_string_simples_rejeitado_com_warning() {
        // R3: item string-simples (Python exige mapa com `term` texto) → warning
        // nomeado e o termo inválido NUNCA vira o termo da UI (fica o default).
        let (cfg, avisos) = config_de_scraper("discover:\n  searches:\n    - termo-invalido-string\n").unwrap();
        assert!(
            avisos.iter().any(|w| w == "config_tipo_invalido:discover.searches"),
            "{avisos:?}"
        );
        assert_eq!(cfg.search_term, "podcast");
        assert_ne!(cfg.search_term, "termo-invalido-string");
        // Item sem `term` texto idem; item válido na lista ainda serve de termo,
        // com warning pelo inválido (varredura completa, como o Python recusa).
        let (cfg2, avisos2) = config_de_scraper(
            "discover:\n  searches:\n    - outra-string\n    - term: fortnite\n    - sem_term: x\n",
        )
        .unwrap();
        assert!(
            avisos2.iter().any(|w| w == "config_tipo_invalido:discover.searches"),
            "{avisos2:?}"
        );
        assert_eq!(cfg2.search_term, "fortnite");
    }

    #[test]
    fn runs_corrompido_mais_antigo_que_os_cinco_ok_conta_no_agregado() {
        // R4: corrompido é o MAIS ANTIGO dos 7 — antes, a varredura parava nos
        // 5 válidos e ele sumia do agregado; agora conta, sem mudar a lista.
        let shelf = tmp_shelf("runs-corrompido-antigo");
        let runs_dir = shelf.join("runs");
        std::fs::create_dir_all(&runs_dir).unwrap();
        for i in 1..=6u32 {
            std::fs::write(
                runs_dir.join(format!("20261214T1{i}0000-r{i}.json")),
                format!(
                    r#"{{"run_id":"r{i}","status":"ok","started_at":"2026-12-14T10:00:00-03:00","dry_run":false,"counters":{{}},"warnings":[]}}"#
                ),
            )
            .unwrap();
        }
        std::fs::write(runs_dir.join("20260101T000000-aaa.json"), "{json-quebrado").unwrap();
        let (runs, ilegiveis) = ler_runs(&shelf, 5);
        assert_eq!(runs.len(), 5); // só os 5 válidos mais recentes, ordenação preservada
        assert_eq!(ilegiveis, 1); // o corrompido mais antigo entra no agregado
        let _ = std::fs::remove_dir_all(&shelf);
    }

    #[cfg(windows)]
    #[test]
    fn brief_junction_fora_da_prateleira_recusado() {
        let shelf = tmp_shelf("junction");
        let fora = tmp_shelf("junction-fora");
        std::fs::write(fora.join("brief.txt"), "conteudo fora da prateleira").unwrap();
        // Pasta da campanha = junction p/ fora da raiz canônica.
        let link = shelf.join("camp-1");
        let st = Command::new("cmd")
            .args(["/C", "mklink", "/J"])
            .arg(&link)
            .arg(&fora)
            .status()
            .unwrap();
        assert!(st.success(), "mklink /J falhou nesta máquina");
        let e = ler_brief_de(&shelf, "camp-1").unwrap_err();
        assert!(e.contains("caminho_fora_da_prateleira"), "{e}");
        // Limpa removendo a junction primeiro (nunca o alvo por ela).
        let _ = Command::new("cmd").args(["/C", "rmdir"]).arg(&link).status();
        let _ = std::fs::remove_dir_all(&shelf);
        let _ = std::fs::remove_dir_all(&fora);
    }

    #[test]
    fn iso_e_stale() {
        let t0 = iso_para_unix("2026-12-14T10:00:00-03:00").unwrap();
        // 13:00Z == 10:00-03:00
        assert_eq!(t0, iso_para_unix("2026-12-14T13:00:00Z").unwrap());
        assert!(stale_de(None, t0, 3.0));
        assert!(!stale_de(Some(t0), t0 + 2 * 3600, 3.0));
        assert!(stale_de(Some(t0), t0 + 3 * 3600 + 1, 3.0));
        assert_eq!(iso_para_unix("lixo"), None);
        assert_eq!(iso_para_unix("2026-13-40T99:00:00Z"), None);
    }

    #[test]
    fn lock_fresco_janela_simetrica() {
        let agora = 1_000_000i128;
        assert!(lock_fresco_de(Some(agora - 3600), agora, 2.0));
        assert!(!lock_fresco_de(Some(agora - 3 * 3600), agora, 2.0));
        assert!(lock_fresco_de(Some(agora + 3600), agora, 2.0));
        assert!(!lock_fresco_de(None, agora, 2.0));
    }

    #[test]
    fn id_traversal_rejeitado() {
        assert!(id_valido("00000001-0000-4000-8000-000000000001"));
        assert!(!id_valido("../fora"));
        assert!(!id_valido("a/b"));
        assert!(!id_valido(".."));
        assert!(!id_valido(""));
        assert!(!id_valido(".oculto"));
    }

    #[test]
    fn base64_e_sniff() {
        assert_eq!(base64_encode(b"hello"), "aGVsbG8=");
        assert_eq!(base64_encode(b""), "");
        assert_eq!(sniff_capa(&[0xff, 0xd8, 0xff, 0x00]), Some("image/jpeg"));
        assert_eq!(sniff_capa(b"\x89PNG\r\n\x1a\nrest"), Some("image/png"));
        assert_eq!(sniff_capa(b"RIFFxxxxWEBP"), Some("image/webp"));
        assert_eq!(sniff_capa(b"nao-e-imagem"), None);
    }

    #[test]
    fn agrupado_so_por_sinal_real() {
        let entry: Value = serde_json::json!({"external_id": "x"});
        assert!(!agrupado_de(&entry, &[]));
        assert!(agrupado_de(&entry, &["group_match_divergente".to_string()]));
        let entry2: Value = serde_json::json!({"external_id": "x", "grouped": true});
        assert!(agrupado_de(&entry2, &[]));
    }

    #[test]
    fn indice_parse_lista_e_objeto() {
        let mut avisos = Vec::new();
        let entradas = entradas_do_indice(
            "campanhas:\n- external_id: aaa\n  title: T\n",
            &mut avisos,
        )
        .unwrap();
        assert_eq!(entradas.len(), 1);
        assert_eq!(texto_de(entradas[0].get("external_id")), "aaa");
        assert!(entradas_do_indice("campanhas: 42\n", &mut avisos).is_err());
    }

    #[test]
    fn capa_em_tmp_e_traversal_sem_leitura_fora() {
        let dir = std::env::temp_dir().join(format!(
            "clippia-studio-teste-{}",
            std::process::id()
        ));
        let pasta = dir.join("campanha-teste");
        std::fs::create_dir_all(&pasta).unwrap();
        std::fs::write(pasta.join("capa.png"), b"\x89PNG\r\n\x1a\nabc").unwrap();
        let mut avisos = Vec::new();
        let uri = capa_data_uri(&pasta, "campanha-teste", &mut avisos).unwrap();
        assert!(uri.starts_with("data:image/png;base64,"));
        // Id com traversal: nada lido, aviso nomeado.
        let uri2 = capa_data_uri(&dir, "../campanha-teste", &mut avisos);
        assert_eq!(uri2, None);
        assert!(avisos.iter().any(|w| w.starts_with("external_id_invalido")));
        let _ = std::fs::remove_dir_all(&dir);
    }

    fn tmp_shelf(nome: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!(
            "clippia-studio-f4-{}-{}",
            nome,
            std::process::id()
        ));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn decide_args_montados_no_rust_sem_destino() {
        let args = montar_args_decide("campanha-1", VerboDecide::Aprovar).unwrap();
        assert_eq!(args, vec!["scraper", "decide", "campanha-1", "aprovar"]);
        let args2 = montar_args_decide("campanha-1", VerboDecide::Rejeitar).unwrap();
        assert_eq!(args2[3], "rejeitar");
        assert!(!args.iter().any(|a| a == "--destino"));
    }

    #[test]
    fn decide_id_invalido_recusado_sem_spawn() {
        // montar_args_* é a única porta p/ o spawn: recusou aqui, nada spawna.
        for id in ["../fora", "a/b", "..", "", ".oculto", "a\\b", "a b"] {
            let e = montar_args_decide(id, VerboDecide::Aprovar);
            assert!(e.is_err(), "id {id:?} devia ser recusado");
            assert!(e.unwrap_err().contains("external_id_invalido"));
        }
    }

    #[test]
    fn guarda_decide_segundo_em_voo_falha() {
        let guarda = AtomicBool::new(false);
        assert!(adquirir_guarda(&guarda));
        assert!(!adquirir_guarda(&guarda)); // segundo clique em voo: zero acquire
        guarda.store(false, Ordering::SeqCst);
        assert!(adquirir_guarda(&guarda));
    }

    #[test]
    fn caminho_pasta_nunca_fora_da_prateleira() {
        let shelf = Path::new("C:/repo/data/campaigns");
        assert_eq!(
            caminho_pasta_campanha(shelf, "abc-1").unwrap(),
            Path::new("C:/repo/data/campaigns/abc-1")
        );
        assert!(caminho_pasta_campanha(shelf, "../fora").is_err());
        assert!(caminho_pasta_campanha(shelf, "..").is_err());
    }

    #[test]
    fn brief_presente_ausente_grande_e_traversal() {
        let shelf = tmp_shelf("brief");
        let pasta = shelf.join("camp-1");
        std::fs::create_dir_all(&pasta).unwrap();
        // Ausente: estado nomeado, não erro mudo.
        let r = ler_brief_de(&shelf, "camp-1").unwrap();
        assert!(!r.presente);
        assert_eq!(r.codigo.as_deref(), Some("brief_ausente"));
        assert!(!r.bloqueado_ate_entrar);
        // Presente + marcador pré-join do backend (locked.materials=2).
        std::fs::write(pasta.join("brief.txt"), "Brief da campanha").unwrap();
        let atual = pasta.join(".clippia").join("scraper");
        std::fs::create_dir_all(&atual).unwrap();
        std::fs::write(atual.join("atual.json"), r#"{"locked":{"materials":2,"rules":0}}"#).unwrap();
        let r = ler_brief_de(&shelf, "camp-1").unwrap();
        assert!(r.presente);
        assert_eq!(r.texto, "Brief da campanha");
        assert!(r.bloqueado_ate_entrar);
        assert!(!r.truncado);
        // Grande demais: teto com corte nomeado.
        std::fs::write(pasta.join("brief.txt"), "x".repeat((BRIEF_MAX_BYTES as usize) + 10)).unwrap();
        let r = ler_brief_de(&shelf, "camp-1").unwrap();
        assert!(r.presente && r.truncado);
        assert_eq!(r.codigo.as_deref(), Some("brief_truncado"));
        assert!(r.texto.len() as u64 <= BRIEF_MAX_BYTES);
        // Traversal e pasta inexistente: erros nomeados.
        assert!(ler_brief_de(&shelf, "../fora").unwrap_err().contains("external_id_invalido"));
        assert!(ler_brief_de(&shelf, "nao-existe").unwrap_err().contains("pasta_inexistente"));
        let _ = std::fs::remove_dir_all(&shelf);
    }

    #[test]
    fn decisao_overlay_aprovar_muda_selo_e_repetir_e_estavel() {
        // Ciclo simulado SEM tocar a prateleira real: o arquivo em tmp faz o
        // papel do que o backend `decide` grava (idempotente); o selo relê dele.
        let shelf = tmp_shelf("overlay");
        let pasta = shelf.join("camp-1");
        std::fs::create_dir_all(&pasta).unwrap();
        std::fs::write(
            pasta.join("decisao.yaml"),
            "status: aprovada\ndestino: null\ndecided_at: '2026-12-14T10:00:00-03:00'\nreason: null\n",
        )
        .unwrap();
        let entry: Value = serde_json::json!({"external_id": "camp-1", "decision": "candidata"});
        let cfg = config_de_scraper("tick:\n  stale_after_hours: 3\n").unwrap().0;
        let mut avisos = Vec::new();
        let c = montar_campanha(&entry, &shelf, &cfg, 0, &mut avisos).unwrap();
        assert_eq!(c.decision, "aprovada"); // índice velho (candidata) sobreposto
        // Repetir a mesma decisão (backend idempotente = mesmos bytes) → selo estável.
        let antes = std::fs::read(pasta.join("decisao.yaml")).unwrap();
        std::fs::write(&pasta.join("decisao.yaml"), &antes).unwrap();
        let c2 = montar_campanha(&entry, &shelf, &cfg, 0, &mut avisos).unwrap();
        assert_eq!(c2.decision, "aprovada");
        assert_eq!(std::fs::read(pasta.join("decisao.yaml")).unwrap(), antes);
        // Status inválido no arquivo: mantém o índice + warning nomeado.
        std::fs::write(pasta.join("decisao.yaml"), "status: misturada\n").unwrap();
        let c3 = montar_campanha(&entry, &shelf, &cfg, 0, &mut avisos).unwrap();
        assert_eq!(c3.decision, "candidata");
        assert!(c3.warnings.iter().any(|w| w.starts_with("decisao_status_invalido")));
        let _ = std::fs::remove_dir_all(&shelf);
    }

    #[test]
    fn id_unicode_e_gigante_rejeitados() {
        // Vetores da revisão: não-ASCII (em qualquer posição) e >200 recusados.
        for id in ["café-1", "campanha-ç", "éabc", "日本語-1", "naïve-1"] {
            assert!(!id_valido(id), "id unicode {id:?} devia ser recusado");
        }
        assert!(!id_valido(&"a".repeat(201)));
        assert!(id_valido(&"a".repeat(200)));
    }

    #[test]
    fn decisao_yaml_sintaxe_invalida_none_com_warning() {
        // Ramo `yaml_valor` Err de `decisao_do_arquivo`: None + warning nomeado.
        let shelf = tmp_shelf("decisao-yaml-invalido");
        let pasta = shelf.join("camp-1");
        std::fs::create_dir_all(&pasta).unwrap();
        std::fs::write(pasta.join("decisao.yaml"), "\tstatus: aprovada\n").unwrap();
        let mut avisos = Vec::new();
        assert_eq!(decisao_do_arquivo(&pasta, "camp-1", &mut avisos), None);
        assert!(avisos.iter().any(|w| w.starts_with("decisao_ilegivel")));
        // Via `montar_campanha`: índice mantido (candidata) com o warning.
        let entry: Value = serde_json::json!({"external_id": "camp-1", "decision": "candidata"});
        let cfg = config_de_scraper("tick:\n  stale_after_hours: 3\n").unwrap().0;
        let mut avisos2 = Vec::new();
        let c = montar_campanha(&entry, &shelf, &cfg, 0, &mut avisos2).unwrap();
        assert_eq!(c.decision, "candidata");
        assert!(c.warnings.iter().any(|w| w.starts_with("decisao_ilegivel")));
        let _ = std::fs::remove_dir_all(&shelf);
    }

    #[test]
    fn abrir_pasta_inexistente_nunca_spawna_e_existente_chama_uma_vez() {
        use std::cell::RefCell;
        let shelf = tmp_shelf("abrir-pasta");
        let chamadas: RefCell<Vec<PathBuf>> = RefCell::new(Vec::new());
        // (a)+(c) campanha inexistente: `pasta_inexistente`, launcher NUNCA chamado.
        let r = abrir_pasta_campanha_com(&shelf, "nao-existe", |p| {
            chamadas.borrow_mut().push(p.to_path_buf());
            Ok(())
        });
        assert!(r.unwrap_err().contains("pasta_inexistente"));
        assert!(chamadas.borrow().is_empty());
        // Arquivo no lugar da pasta (não é dir): idem, zero spawn.
        std::fs::write(shelf.join("camp-file"), "x").unwrap();
        let r = abrir_pasta_campanha_com(&shelf, "camp-file", |p| {
            chamadas.borrow_mut().push(p.to_path_buf());
            Ok(())
        });
        assert!(r.unwrap_err().contains("pasta_inexistente"));
        assert!(chamadas.borrow().is_empty());
        // (b) pasta existente (tmp): passa e chega ao launcher fake 1× c/ o caminho certo.
        let pasta = shelf.join("camp-1");
        std::fs::create_dir_all(&pasta).unwrap();
        abrir_pasta_campanha_com(&shelf, "camp-1", |p| {
            chamadas.borrow_mut().push(p.to_path_buf());
            Ok(())
        })
        .unwrap();
        assert_eq!(chamadas.borrow().as_slice(), [pasta.as_path()]);
        // (a)+(c) prateleira inexistente: mesmo token, nenhum spawn novo.
        let shelf_fantasma = shelf.join("prateleira-fantasma");
        let r = abrir_pasta_prateleira_com(&shelf_fantasma, |p| {
            chamadas.borrow_mut().push(p.to_path_buf());
            Ok(())
        });
        assert!(r.unwrap_err().contains("pasta_inexistente"));
        assert_eq!(chamadas.borrow().len(), 1);
        // (b) prateleira existente: chega ao launcher fake com a raiz certa.
        abrir_pasta_prateleira_com(&shelf, |p| {
            chamadas.borrow_mut().push(p.to_path_buf());
            Ok(())
        })
        .unwrap();
        assert_eq!(chamadas.borrow().as_slice(), [pasta.as_path(), shelf.as_path()]);
        let _ = std::fs::remove_dir_all(&shelf);
    }

    // --- Settings: fixture YAML completa (comentários + chaves não expostas) ---

    const FIXTURE_SCRAPER: &str = r##"# Comentário do topo que deve sobreviver
schema: clippia/scraper-config/1
chave_desconhecida_raiz: manter-raiz

discover:
  searches:
    - term: podcast            # termo principal comentado
    - term: gaming
  max_new_folders_per_run: 10
  max_detail_fetches_per_run: 20    # comentário do teto detalhe
  max_refresh_fetches_per_run: 30

filters:                            # seção RF20 comentada
  cpm_max_min_cents: 100
  budget_total_min_cents: 500000    # NÃO exposto: deve ficar intacto
  budget_total_max_cents: 10000000
  budget_remaining_min_cents: 50000
  budget_progress_max_bps: 9000
  status_in: [active]               # status em fluxo comentado
  zzz_desconhecido: 42

tick:
  stale_after_hours: 3
  lock_max_age_hours: 2             # NÃO exposto: deve ficar intacto

browser:                            # seção browser comentada
  port: 9222                        # porta comentada
  user_data_dir: ""
  edge_exe: ""
  launch: true
  profile_dir: "data/browser-profile"  # NÃO exposto
  channel: "msedge"                    # NÃO exposto
  headless: true                         # NÃO exposto
"##;

    fn edit_valido_base() -> ConfigScraperEdit {
        ConfigScraperEdit {
            searches: vec!["podcast".to_string(), "business".to_string()],
            max_new_folders_per_run: 12,
            max_detail_fetches_per_run: 25,
            max_refresh_fetches_per_run: 40,
            cpm_max_min_cents: 250,
            budget_remaining_min_cents: 60_000,
            budget_progress_max_bps: 5_000,
            status_in: vec!["active".to_string(), "paused".to_string()],
            stale_after_hours: 7.5,
            browser_port: 9333,
            browser_user_data_dir: "C:\\perfil\\pareado".to_string(),
            browser_edge_exe: String::new(),
            browser_launch: false,
            browser_startup_timeout_ms: 20_000,
        }
    }

    #[test]
    fn settings_salvar_preserva_comentario_e_chaves_desconhecidas() {
        let dir = tmp_shelf("settings-salvar");
        let caminho = dir.join("scraper.yaml");
        std::fs::write(&caminho, FIXTURE_SCRAPER).unwrap();
        let salvo = salvar_config_em(&caminho, &edit_valido_base()).unwrap();
        assert_eq!(salvo.browser_port, 9333);
        let texto = std::fs::read_to_string(&caminho).unwrap();
        // Comentários preservados (inclusive os das linhas editadas).
        for trecho in [
            "# Comentário do topo que deve sobreviver",
            "# termo principal comentado",
            "# comentário do teto detalhe",
            "# seção RF20 comentada",
            "# status em fluxo comentado",
            "# porta comentada",
            "# seção browser comentada",
        ] {
            assert!(texto.contains(trecho), "perdeu {trecho}:\n{texto}");
        }
        // Chave desconhecida + não expostos intactos.
        assert!(texto.contains("chave_desconhecida_raiz: manter-raiz"), "{texto}");
        assert!(texto.contains("zzz_desconhecido: 42"), "{texto}");
        assert!(texto.contains("budget_total_min_cents: 500000"), "{texto}");
        assert!(texto.contains("budget_total_max_cents: 10000000"), "{texto}");
        assert!(texto.contains("lock_max_age_hours: 2"), "{texto}");
        assert!(texto.contains("profile_dir: \"data/browser-profile\""), "{texto}");
        assert!(texto.contains("channel: \"msedge\""), "{texto}");
        assert!(texto.contains("headless: true"), "{texto}");
        // Semântica dos expostos relida do arquivo gravado.
        let relido = ler_config_de(&caminho).unwrap();
        assert_eq!(relido, edit_valido_base());
        // Sem resíduo de tmp no diretório.
        let restos: Vec<_> = std::fs::read_dir(&dir)
            .unwrap()
            .flatten()
            .map(|e| e.file_name().to_string_lossy().to_string())
            .filter(|n| n.contains(".tmp"))
            .collect();
        assert!(restos.is_empty(), "tmp residual: {restos:?}");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn settings_valores_invalidos_erro_nomeado_arquivo_intocado() {
        let dir = tmp_shelf("settings-invalidos");
        let caminho = dir.join("scraper.yaml");
        std::fs::write(&caminho, FIXTURE_SCRAPER).unwrap();
        let antes = std::fs::read(&caminho).unwrap();
        let casos: Vec<(ConfigScraperEdit, &str)> = {
            let mut base = edit_valido_base();
            let mut v = Vec::new();
            let mut c = base.clone();
            c.browser_port = 0;
            v.push((c, "browser.port"));
            c = base.clone();
            c.browser_port = 70_000;
            v.push((c, "browser.port"));
            c = base.clone();
            c.budget_progress_max_bps = 10_001;
            v.push((c, "filters.budget_progress_max_bps"));
            c = base.clone();
            c.cpm_max_min_cents = -1;
            v.push((c, "filters.cpm_max_min_cents"));
            c = base.clone();
            c.searches = vec!["podcast".to_string(), "  ".to_string()];
            v.push((c, "discover.searches"));
            c = base.clone();
            c.searches = vec![];
            v.push((c, "discover.searches"));
            c = base.clone();
            c.status_in = vec![];
            v.push((c, "filters.status_in"));
            c = base.clone();
            c.stale_after_hours = 0.0;
            v.push((c, "tick.stale_after_hours"));
            c = base.clone();
            c.browser_startup_timeout_ms = 120_001;
            v.push((c, "browser.startup_timeout_ms"));
            c = base.clone();
            c.max_new_folders_per_run = -5;
            v.push((c, "discover.max_new_folders_per_run"));
            base.searches = vec!["ok".to_string()];
            v
        };
        for (edit, campo) in casos {
            let e = salvar_config_em(&caminho, &edit).unwrap_err();
            assert!(e.contains("config_valor_invalido"), "{campo}: {e}");
            assert!(e.contains(campo), "{campo}: {e}");
            assert_eq!(std::fs::read(&caminho).unwrap(), antes, "arquivo tocado no caso {campo}");
        }
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn settings_lista_termos_e_status_substituida_nos_dois_estilos() {
        let dir = tmp_shelf("settings-listas");
        let caminho = dir.join("scraper.yaml");
        // status_in em bloco + searches com contagem diferente (rebuild).
        let fixture_bloco = FIXTURE_SCRAPER.replace(
            "status_in: [active]               # status em fluxo comentado",
            "status_in:\n    - active\n    - paused\n    - closed",
        );
        std::fs::write(&caminho, &fixture_bloco).unwrap();
        let mut edit = edit_valido_base();
        edit.searches = vec!["um".to_string(), "dois".to_string(), "três".to_string()];
        edit.status_in = vec!["active".to_string()];
        salvar_config_em(&caminho, &edit).unwrap();
        let relido = ler_config_de(&caminho).unwrap();
        assert_eq!(relido.searches, edit.searches);
        assert_eq!(relido.status_in, edit.status_in);
        // E o caminho inverso: fluxo -> bloco novo via segundo save.
        let mut edit2 = edit.clone();
        edit2.status_in = vec!["active".to_string(), "paused".to_string()];
        edit2.searches = vec!["só".to_string()];
        salvar_config_em(&caminho, &edit2).unwrap();
        let relido2 = ler_config_de(&caminho).unwrap();
        assert_eq!(relido2, edit2);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn settings_ler_defaults_e_tipo_errado_nomeado() {
        // Arquivo ausente = defaults do loader (sem erro).
        let dir = tmp_shelf("settings-ler");
        let relido = ler_config_de(&dir.join("nao-existe.yaml")).unwrap();
        assert_eq!(relido, config_edit_padrao());
        // Campo presente com tipo/faixa inválida = erro nomeado (nunca default mudo).
        let e = config_editavel_de("browser:\n  port: 70000\n").unwrap_err();
        assert!(e.contains("browser.port"), "{e}");
        let e2 = config_editavel_de("discover:\n  searches:\n    - termo-string\n").unwrap_err();
        assert!(e2.contains("discover.searches"), "{e2}");
        // Fixture completa relê os expostos atuais antes do save.
        let atual = config_editavel_de(FIXTURE_SCRAPER).unwrap();
        assert_eq!(atual.searches, vec!["podcast".to_string(), "gaming".to_string()]);
        assert_eq!(atual.browser_port, 9222);
        assert_eq!(atual.browser_startup_timeout_ms, 15_000); // ausente na fixture -> default inserido no save
        let _ = std::fs::remove_dir_all(&dir);
    }

    // --- Biblioteca: árvore tmp espelhando Cortes real (só leitura) ---

    fn montar_campanha_biblioteca(nome: &str) -> (PathBuf, PathBuf) {
        let raiz = tmp_shelf(nome);
        let pasta = raiz.join("podcast").join("inside-deal").join("ryan-serhant");
        std::fs::create_dir_all(pasta.join("documentos")).unwrap();
        std::fs::create_dir_all(pasta.join("transcricao")).unwrap();
        std::fs::create_dir_all(pasta.join(".clippia")).unwrap();
        std::fs::write(
            pasta.join("documentos").join("campanha.yaml"),
            "schema: clippia/scraper/campaign/1\ntitle: Inside Deal X Ryan Clipping\nstatus_text: Participando\nexternal_id: ext-123\ncategory: Business Podcast\nagency:\n  name: ClipUp Official\n",
        )
        .unwrap();
        std::fs::write(
            pasta.join("documentos").join("fontes.yaml"),
            "schema: clippia/fontes/1\nfontes:\n  ep1:\n    arquivo: raw.mp4\n    offset_s: 0\n    tipo: download\n  ep2:\n    arquivo: x.mp4\n    offset_s: 12.5\n    url: https://youtu.be/abc123\n",
        )
        .unwrap();
        std::fs::write(pasta.join("documentos").join("REGRAS.md"), "# regras\n").unwrap();
        std::fs::write(pasta.join("transcricao").join("ep1.txt"), "ola\n").unwrap();
        std::fs::write(
            pasta.join(".clippia").join("campanha.json"),
            r#"{"external_id":"ext-123","status":"active","nome":"ryan-serhant"}"#,
        )
        .unwrap();
        let c01 = pasta.join("cortes").join("C01");
        std::fs::create_dir_all(&c01).unwrap();
        std::fs::write(c01.join("clipe-a.mp4"), b"video-a").unwrap();
        let fontes_dir = c01.join("_fontes");
        std::fs::create_dir_all(&fontes_dir).unwrap();
        std::fs::write(fontes_dir.join("ignorado.mp4"), b"fonte").unwrap();
        (raiz, pasta)
    }

    #[test]
    fn biblioteca_lista_e_detalhe_completo_sem_fontes() {
        let (raiz, _pasta) = montar_campanha_biblioteca("biblioteca-completa");
        let itens = biblioteca_de(&raiz);
        assert_eq!(itens.len(), 1);
        assert_eq!(itens[0].rel, "podcast/inside-deal/ryan-serhant");
        assert_eq!(itens[0].nome_exibicao, "Inside Deal X Ryan Clipping");
        assert_eq!(itens[0].num_clipes, 1); // _fontes fora da contagem

        let d = detalhe_de(&raiz, "podcast/inside-deal/ryan-serhant").unwrap();
        assert_eq!(d.tipo, "podcast");
        assert_eq!(d.influenciador, "inside-deal");
        assert_eq!(d.campanha, "ryan-serhant");
        assert_eq!(d.agencia, "ClipUp Official");
        assert_eq!(d.status, "Participando");
        assert_eq!(d.external_id, "ext-123");
        assert!(d.origem_presente);
        assert_eq!(d.origem_external_id, "ext-123");
        assert_eq!(d.fontes_estado, "ok");
        assert_eq!(d.fontes.len(), 2);
        assert_eq!(d.fontes[0].id, "ep1");
        assert_eq!(d.fontes[0].arquivo, "raw.mp4");
        assert_eq!(d.fontes[1].url, "https://youtu.be/abc123");
        assert_eq!(d.fontes[1].offset, Some(12.5));
        assert_eq!(d.clipes.len(), 1);
        assert_eq!(d.clipes[0].relativo, "cortes/C01/clipe-a.mp4");
        assert!(!d.clipes_truncado);
        assert!(d.documentos.iter().any(|a| a.nome == "REGRAS.md"));
        assert_eq!(d.transcricao, vec!["ep1.txt".to_string()]);
        assert_eq!(d.transcricao_total, 1);
        let _ = std::fs::remove_dir_all(&raiz);
    }

    #[test]
    fn biblioteca_sem_marcador_nao_lista() {
        let raiz = tmp_shelf("biblioteca-sem-marcador");
        std::fs::create_dir_all(raiz.join("podcast").join("inf").join("camp")).unwrap();
        assert!(biblioteca_de(&raiz).is_empty());
        assert!(promovidas(&raiz).is_empty());
        let _ = std::fs::remove_dir_all(&raiz);
    }

    #[test]
    fn detalhe_rel_traversal_recusado() {
        let (raiz, _pasta) = montar_campanha_biblioteca("biblioteca-traversal");
        for rel in ["../fora", "podcast/../../fora", "/absoluto", "a/b/c/d", "podcast//ryan"] {
            let e = detalhe_de(&raiz, rel).unwrap_err();
            assert!(e.contains("caminho_fora_da_prateleira"), "{rel}: {e}");
        }
        let _ = std::fs::remove_dir_all(&raiz);
    }

    #[test]
    fn detalhe_fontes_ausente_e_ilegivel_nomeados() {
        let (raiz, pasta) = montar_campanha_biblioteca("biblioteca-fontes");
        // Ausente: estado nomeado, sem derrubar nem panic.
        std::fs::remove_file(pasta.join("documentos").join("fontes.yaml")).unwrap();
        let d = detalhe_de(&raiz, "podcast/inside-deal/ryan-serhant").unwrap();
        assert_eq!(d.fontes_estado, "fontes_ausentes");
        assert!(d.fontes.is_empty());
        // Ilegível (sintaxe) e schema outro: mesmo estado nomeado.
        std::fs::write(pasta.join("documentos").join("fontes.yaml"), "\tfontes: [").unwrap();
        let d = detalhe_de(&raiz, "podcast/inside-deal/ryan-serhant").unwrap();
        assert_eq!(d.fontes_estado, "fontes_ilegivel");
        std::fs::write(
            pasta.join("documentos").join("fontes.yaml"),
            "schema: outro/9\nfontes:\n  ep1:\n    arquivo: raw.mp4\n",
        )
        .unwrap();
        let d = detalhe_de(&raiz, "podcast/inside-deal/ryan-serhant").unwrap();
        assert_eq!(d.fontes_estado, "fontes_ilegivel");
        let _ = std::fs::remove_dir_all(&raiz);
    }

    #[test]
    fn clipes_teto_trunca_com_contagem_e_ignora_fontes() {
        let (raiz, pasta) = montar_campanha_biblioteca("biblioteca-teto");
        let c02 = pasta.join("cortes").join("C02");
        std::fs::create_dir_all(&c02).unwrap();
        for i in 0..5 {
            std::fs::write(c02.join(format!("c{i}.mp4")), b"x").unwrap();
        }
        // 1 (C01) + 5 (C02) = 6 clipes fora de _fontes; teto 3 coleta 3.
        let (coletados, truncado, total) = varrer_clipes(&pasta, 3);
        assert_eq!(coletados.len(), 3);
        assert!(truncado);
        assert_eq!(total, 6);
        assert_eq!(CLIPES_TETO, 500);
        let _ = std::fs::remove_dir_all(&raiz);
    }

    #[test]
    fn abrir_item_resolve_validado_sem_spawn() {
        let (raiz, _pasta) = montar_campanha_biblioteca("biblioteca-abrir");
        let rel = "podcast/inside-deal/ryan-serhant";
        let (alvo, sel) = resolver_alvo_item(&raiz, rel, "pasta_campanha", None).unwrap();
        assert!(!sel && alvo.ends_with("ryan-serhant"));
        let (alvo, sel) =
            resolver_alvo_item(&raiz, rel, "pasta_clipe", Some("cortes/C01/clipe-a.mp4")).unwrap();
        assert!(sel && alvo.ends_with("clipe-a.mp4"));
        // Traversal no sub-relativo, alvo desconhecido e inexistente: nomeados.
        let e = resolver_alvo_item(&raiz, rel, "pasta_clipe", Some("../fora.mp4")).unwrap_err();
        assert!(e.contains("caminho_fora_da_prateleira"), "{e}");
        let e = resolver_alvo_item(&raiz, rel, "apagar_tudo", None).unwrap_err();
        assert!(e.contains("alvo_invalido"), "{e}");
        let e = resolver_alvo_item(&raiz, rel, "pasta_clipe", Some("cortes/C01/nao-tem.mp4")).unwrap_err();
        assert!(e.contains("pasta_inexistente"), "{e}");
        let _ = std::fs::remove_dir_all(&raiz);
    }

    #[cfg(windows)]
    fn mklink_j(link: &Path, alvo: &Path) {
        let st = Command::new("cmd")
            .args(["/C", "mklink", "/J"])
            .arg(link)
            .arg(alvo)
            .status()
            .unwrap();
        assert!(st.success(), "mklink /J falhou nesta máquina");
    }

    #[cfg(windows)]
    fn remover_junction(link: &Path) {
        let _ = Command::new("cmd").args(["/C", "rmdir"]).arg(link).status();
    }

    #[cfg(windows)]
    #[test]
    fn biblioteca_cortes_junction_fora_nao_conta_nem_lista() {
        let (raiz, pasta) = montar_campanha_biblioteca("biblioteca-cortes-fora");
        let fora = tmp_shelf("biblioteca-cortes-fora-alvo");
        let fora_c01 = fora.join("C01");
        std::fs::create_dir_all(&fora_c01).unwrap();
        std::fs::write(fora_c01.join("externo.mp4"), b"video-fora").unwrap();
        // `cortes/` vira junction p/ fora da raiz (some o clipe legítimo).
        std::fs::remove_dir_all(pasta.join("cortes")).unwrap();
        mklink_j(&pasta.join("cortes"), &fora);

        let itens = biblioteca_de(&raiz);
        assert_eq!(itens.len(), 1);
        assert_eq!(itens[0].num_clipes, 0);
        let d = detalhe_de(&raiz, "podcast/inside-deal/ryan-serhant").unwrap();
        assert!(d.clipes.is_empty());
        assert_eq!(d.clipes_total, 0);
        assert!(d.warnings.iter().any(|w| w == "cortes_fora_da_campanha"), "{:?}", d.warnings);

        remover_junction(&pasta.join("cortes"));
        let _ = std::fs::remove_dir_all(&raiz);
        let _ = std::fs::remove_dir_all(&fora);
    }

    #[cfg(windows)]
    #[test]
    fn biblioteca_documentos_e_transcricao_junction_fora_vazios() {
        let (raiz, pasta) = montar_campanha_biblioteca("biblioteca-docs-fora");
        let fora_docs = tmp_shelf("biblioteca-docs-fora-alvo");
        std::fs::write(fora_docs.join("campanha.yaml"), "title: Fora\n").unwrap();
        std::fs::write(fora_docs.join("segredo.md"), "fora\n").unwrap();
        std::fs::write(
            fora_docs.join("fontes.yaml"),
            "schema: clippia/fontes/1\nfontes:\n  x:\n    arquivo: y.mp4\n",
        )
        .unwrap();
        let fora_tr = tmp_shelf("biblioteca-transc-fora-alvo");
        std::fs::write(fora_tr.join("ep-fora.txt"), "ola\n").unwrap();
        std::fs::remove_dir_all(pasta.join("documentos")).unwrap();
        std::fs::remove_dir_all(pasta.join("transcricao")).unwrap();
        mklink_j(&pasta.join("documentos"), &fora_docs);
        mklink_j(&pasta.join("transcricao"), &fora_tr);

        let d = detalhe_de(&raiz, "podcast/inside-deal/ryan-serhant").unwrap();
        assert!(d.documentos.is_empty(), "{:?}", d.documentos);
        assert!(d.transcricao.is_empty());
        assert_eq!(d.transcricao_total, 0);
        assert_eq!(d.fontes_estado, "fontes_ilegivel");
        assert_eq!(d.titulo, "");
        assert!(d.warnings.iter().any(|w| w == "documentos_fora_da_campanha"), "{:?}", d.warnings);
        assert!(d.warnings.iter().any(|w| w == "transcricao_fora_da_campanha"), "{:?}", d.warnings);

        remover_junction(&pasta.join("documentos"));
        remover_junction(&pasta.join("transcricao"));
        let _ = std::fs::remove_dir_all(&raiz);
        let _ = std::fs::remove_dir_all(&fora_docs);
        let _ = std::fs::remove_dir_all(&fora_tr);
    }

    #[cfg(windows)]
    #[test]
    fn biblioteca_capa_symlink_fora_fica_sem_capa() {
        let (raiz, pasta) = montar_campanha_biblioteca("biblioteca-capa-fora");
        let fora = tmp_shelf("biblioteca-capa-fora-alvo");
        let alvo_capa = fora.join("externa.png");
        std::fs::write(&alvo_capa, b"\x89PNG\r\n\x1a\nrest").unwrap();
        let link = pasta.join("folder.ico");
        std::os::windows::fs::symlink_file(&alvo_capa, &link).unwrap();

        let itens = biblioteca_de(&raiz);
        assert_eq!(itens.len(), 1);
        assert_eq!(itens[0].capa_data_uri, None);
        let d = detalhe_de(&raiz, "podcast/inside-deal/ryan-serhant").unwrap();
        assert_eq!(d.capa_data_uri, None);

        let _ = std::fs::remove_file(&link);
        let _ = std::fs::remove_dir_all(&raiz);
        let _ = std::fs::remove_dir_all(&fora);
    }

    #[cfg(windows)]
    #[test]
    fn biblioteca_campanha_junction_fora_pulada_da_lista_e_promovidas() {
        // Comportamento escolhido: pulada da varredura compartilhada (some de
        // `ler_biblioteca` E de `promovidas`); legítima vizinha segue igual.
        let raiz = tmp_shelf("biblioteca-camp-fora");
        let inf = raiz.join("podcast").join("inf");
        let ok = inf.join("camp-ok");
        std::fs::create_dir_all(ok.join("documentos")).unwrap();
        std::fs::write(ok.join("documentos").join("campanha.yaml"), "title: Ok\n").unwrap();
        let fora = tmp_shelf("biblioteca-camp-fora-alvo");
        std::fs::create_dir_all(fora.join("documentos")).unwrap();
        std::fs::write(fora.join("documentos").join("campanha.yaml"), "title: Fora\n").unwrap();
        std::fs::create_dir_all(fora.join("cortes")).unwrap();
        std::fs::write(fora.join("cortes").join("x.mp4"), b"video-fora").unwrap();
        mklink_j(&inf.join("camp-fora"), &fora);

        let itens = biblioteca_de(&raiz);
        assert_eq!(itens.len(), 1, "{:?}", itens.iter().map(|i| &i.rel).collect::<Vec<_>>());
        assert_eq!(itens[0].rel, "podcast/inf/camp-ok");
        assert_eq!(promovidas(&raiz), vec!["camp-ok".to_string()]);
        let e = detalhe_de(&raiz, "podcast/inf/camp-fora").unwrap_err();
        assert!(e.contains("caminho_fora_da_prateleira"), "{e}");

        remover_junction(&inf.join("camp-fora"));
        let _ = std::fs::remove_dir_all(&raiz);
        let _ = std::fs::remove_dir_all(&fora);
    }

    #[cfg(windows)]
    #[test]
    fn biblioteca_raiz_junction_legitima_segue_listando() {
        // Junction NA raiz `roots.saida` (p/ tmp real): canônico resolve dos
        // dois lados — lista/detalhe iguais ao caso normal.
        let (raiz, _pasta) = montar_campanha_biblioteca("biblioteca-raiz-junction");
        let alias = tmp_shelf("biblioteca-raiz-junction-alias");
        std::fs::remove_dir_all(&alias).unwrap();
        mklink_j(&alias, &raiz);

        let itens = biblioteca_de(&alias);
        assert_eq!(itens.len(), 1);
        assert_eq!(itens[0].num_clipes, 1);
        let d = detalhe_de(&alias, "podcast/inside-deal/ryan-serhant").unwrap();
        assert_eq!(d.clipes.len(), 1);
        assert_eq!(d.clipes[0].relativo, "cortes/C01/clipe-a.mp4");

        remover_junction(&alias);
        let _ = std::fs::remove_dir_all(&raiz);
    }
}
