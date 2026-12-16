import { useEffect, useMemo, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";

// F4 — primeira tela Campaigns (Refresh dry-run→confirm + ligações).
// Leituras via `ler_estado`/`ler_brief` (sem spawn); spawns allowlistados no
// Rust: `clippia scraper tick [--dry-run]`, `clippia scraper decide …`
// (aprovar_campanha/rejeitar_campanha — a UI nunca monta args nem escreve
// decisao.yaml) e `explorer.exe` p/ pastas. Promote segue sem invoke (RF12).

// Settings: estrutura tipada dos campos expostos de settings/scraper.yaml.
// Espelha `ConfigScraperEdit` no Rust (que valida contra `app/scraper/config.py`).
interface ConfigScraperEdit {
  searches: string[];
  max_new_folders_per_run: number;
  max_detail_fetches_per_run: number;
  max_refresh_fetches_per_run: number;
  cpm_max_min_cents: number;
  budget_remaining_min_cents: number;
  budget_progress_max_bps: number;
  status_in: string[];
  stale_after_hours: number;
  browser_port: number;
  browser_user_data_dir: string;
  browser_edge_exe: string;
  browser_launch: boolean;
  browser_startup_timeout_ms: number;
}

interface ScraperUiConfig {
  search_term: string;
  cpm_max_min_cents: number;
  budget_remaining_min_cents: number;
  budget_progress_max_bps: number;
  status_in: string[];
  stale_after_hours: number;
  lock_max_age_hours: number;
  browser_port: number;
}

interface CampanhaUi {
  external_id: string;
  title: string;
  agency: string;
  category: string;
  cpm_max_cents: number | null;
  budget_remaining_cents: number | null;
  budget_progress_bps: number | null;
  participants: number;
  status: string;
  decision: string;
  captured_at: string | null;
  last_ok_at: string | null;
  stale: boolean;
  grouped: boolean;
  warnings: string[];
  cover_data_uri: string | null;
}

interface RunUi {
  run_id: string;
  status: string;
  started_at: string | null;
  mtime_unix: number;
  dry_run: boolean;
  counters: Record<string, number>;
  warnings: string[];
}

interface Estado {
  shelf_present: boolean;
  shelf_label: string;
  index_present: boolean;
  campaigns: CampanhaUi[];
  runs: RunUi[];
  promoted: string[];
  config: ScraperUiConfig;
  lock_fresh: boolean;
  cdp_ok: boolean;
  // F5: pill decidida no Rust (função pura sinais→estado) + código mascarado
  // do credentials check; `vault_inferred_locked` rotula o sinal antigo.
  pill_estado: string;
  vault_code: string;
  vault_inferred_locked: boolean;
  // F5 polish (R2): sinal real inconclusivo rotulado na pill (sem novo estado).
  vault_nao_verificado: boolean;
  runs_ilegiveis: number;
  read_warnings: string[];
}

interface TickSaida {
  output: string;
  exit_code: number | null;
  elapsed_ms: number;
}

interface BriefRetorno {
  presente: boolean;
  texto: string;
  truncado: boolean;
  bloqueado_ate_entrar: boolean;
  codigo: string | null;
}

// Biblioteca (campanhas promovidas sob roots.saida): `ler_biblioteca` alimenta
// a seção CAMPAIGNS da sidebar; `ler_detalhe_campanha`/`abrir_item_campanha`
// servem a tela de detalhe (só leitura + Explorer, nada escrito).
interface BibliotecaItem {
  rel: string;
  tipo: string;
  influenciador: string;
  campanha: string;
  nome_exibicao: string;
  num_clipes: number;
  capa_data_uri: string | null;
}

interface FonteUi {
  id: string;
  tipo: string;
  arquivo: string;
  url: string;
  offset: number | null;
}

interface ClipeUi {
  relativo: string;
  nome: string;
  tamanho_bytes: number;
  modificado: number;
}

interface ArquivoUi {
  nome: string;
  tamanho_bytes: number;
}

interface DetalheCampanha {
  rel: string;
  tipo: string;
  influenciador: string;
  campanha: string;
  nome_exibicao: string;
  titulo: string;
  agencia: string;
  categoria: string;
  status: string;
  external_id: string;
  capa_data_uri: string | null;
  warnings: string[];
  origem_presente: boolean;
  origem_external_id: string;
  origem_status: string;
  origem_source: string;
  origem_nome: string;
  origem_episodio_url: string;
  fontes_estado: string;
  fontes: FonteUi[];
  clipes: ClipeUi[];
  clipes_truncado: boolean;
  clipes_total: number;
  documentos: ArquivoUi[];
  transcricao: string[];
  transcricao_total: number;
}

type FaseTick =
  | { tipo: "ociosa" }
  | { tipo: "dryrun_rodando" }
  | { tipo: "confirmando"; resumo: TickSaida }
  | { tipo: "rodando" }
  | { tipo: "fim"; resumo: TickSaida; erro: string | null }
  | { tipo: "erro"; mensagem: string };

// Ícones SVG inline (traço 1.8, viewBox 24) — equivalentes aos da cópia de referência.
function Ico({ d, size = 16 }: { d: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden focusable="false">
      <path d={d} />
    </svg>
  );
}
const ICO = {
  busca: "M21 21l-4.3-4.3M11 19a8 8 0 1 1 0-16 8 8 0 0 1 0 16z",
  painel: "M4 4h16a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1zM9 4v16",
  mais: "M12 5v14M5 12h14",
  campanhas: "M12 3l9 5-9 5-9-5 9-5zM3 13l9 5 9-5M3 17.5l9 5 9-5",
  clips: "M4 6h16v12H4zM10 9.5v5l4.5-2.5z",
  sparkles: "M12 3l1.9 5.6L19.5 10l-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.4L12 3zM19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15zM5 16l.6 1.6L7 18l-1.4.5L5 20l-.6-1.5L3 18l1.4-.4L5 16z",
  ajustes: "M4 8h9M17 8h3M4 16h3M11 16h9M15 5.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM9 13.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z",
  lua: "M20 13.5A8.5 8.5 0 1 1 10.5 4a6.8 6.8 0 0 0 9.5 9.5z",
  sol: "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  chevronCima: "M6 15l6-6 6 6",
  pessoas: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8",
  pasta: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
};

function saudacao(hora = new Date().getHours()): string {
  if (hora < 12) return "Bom dia";
  if (hora < 18) return "Boa tarde";
  return "Boa noite";
}

function dinheiro(centavos: number | null): string {
  if (centavos === null) return "—";
  return `$${(centavos / 100).toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
}

/** Monograma do placeholder de capa (agência, senão título): 1–2 iniciais. */
function monogramaDe(c: CampanhaUi): string {
  const fonte = (c.agency || c.title || c.external_id || "?").trim();
  const partes = fonte.split(/\s+/).filter(Boolean);
  if (partes.length >= 2) return `${partes[0][0]}${partes[1][0]}`.toUpperCase();
  return (partes[0]?.[0] ?? "?").toUpperCase();
}

function idadeDe(iso: string | null): string {
  if (!iso) return "sem coleta OK conhecida";
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return "data ilegível";
  const diffMin = Math.max(0, Math.round((Date.now() - t) / 60000));
  if (diffMin < 60) return diffMin <= 1 ? "agora há pouco" : `há ${diffMin}min`;
  const h = Math.floor(diffMin / 60);
  return h < 48 ? `há ${h}h` : `há ${Math.floor(h / 24)}d`;
}

function tamanhoDe(bytes: number): string {
  if (!bytes) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} MB`;
}

function dataDeEpoch(epochS: number): string {
  if (!epochS) return "—";
  const d = new Date(epochS * 1000);
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleDateString("pt-BR");
}

function horaDe(run: RunUi): string {
  const d = run.started_at ? new Date(run.started_at) : new Date(run.mtime_unix * 1000);
  if (Number.isNaN(d.getTime())) return "--:--";
  return d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
}

/** Próxima ação humana por código nomeado (nunca spinner mudo / erro cru). */
function acaoPorErro(texto: string): { codigo: string; acao: string } {
  const t = texto;
  if (t.includes("decide_em_execucao"))
    return { codigo: "decide_em_execucao", acao: "Aguarde a decisão em andamento terminar; só uma por vez." };
  if (t.includes("external_id_invalido"))
    return { codigo: "external_id_invalido", acao: "Id recusado (não é nome de pasta válido); recarregue a lista e tente de novo." };
  if (t.includes("pasta_inexistente"))
    return { codigo: "pasta_inexistente", acao: "A pasta não existe na prateleira; recarregue a lista — ela pode ter saído." };
  if (t.includes("destino_invalido"))
    return { codigo: "destino_invalido", acao: "Destino inválido no backend; nada foi escrito — recarregue e tente de novo." };
  if (t.includes("falha_io"))
    return { codigo: "falha_io", acao: "Falha de leitura/escrita na prateleira; confira o disco/permissões e tente de novo." };
  if (t.includes("brief_ausente"))
    return { codigo: "brief_ausente", acao: "Sem brief.txt nesta pasta; ele nasce na coleta (tick) quando houver brief externo." };
  if (t.includes("brief_truncado"))
    return { codigo: "brief_truncado", acao: "Brief maior que 256KB: mostramos só o começo; o arquivo completo está na pasta da campanha." };
  if (t.includes("decisao_ilegivel") || t.includes("decisao_status_invalido"))
    return { codigo: "decisao_ilegivel", acao: "O `decisao.yaml` da campanha está ilegível ou com status inválido; nada foi escrito pela UI — confira o arquivo na pasta (quem escreve é o backend `decide`) e recarregue." };
  if (t.includes("caminho_fora_da_prateleira"))
    return { codigo: "caminho_fora_da_prateleira", acao: "Um atalho (junction/symlink) aponta para fora da prateleira; o conteúdo foi recusado e não foi lido. Confira o atalho na pasta da campanha." };
  if (t.includes("explorer_falhou"))
    return { codigo: "explorer_falhou", acao: "O Explorer não abriu; confira se a pasta existe e tente de novo." };
  if (t.includes("tick_em_execucao"))
    return { codigo: "tick_em_execucao", acao: "Aguarde o tick em andamento terminar na prateleira." };
  if (t.includes("skipped_locked"))
    return { codigo: "skipped_locked", acao: "Outro tick está em execução (cadeado fresco); aguarde o fim dele." };
  if (t.includes("vault_locked"))
    return { codigo: "vault_locked", acao: "Destrave o Bitwarden e tente de novo." };
  if (t.includes("skipped_browser_unavailable") || t.includes("browser_indisponivel"))
    return { codigo: "skipped_browser_unavailable", acao: "Abra o Edge pareado (CDP na porta da config) e rode de novo; a manutenção local já foi aplicada." };
  if (t.includes("spawn_falhou"))
    return { codigo: "spawn_falhou", acao: "Verifique se `clippia` está no PATH desta sessão e tente de novo." };
  if (t.includes("index_ilegivel"))
    return { codigo: "index_ilegivel", acao: "Confira `index.yaml` na prateleira (ele é regenerado pelo próximo tick)." };
  if (t.includes("scraper_config_ilegivel"))
    return { codigo: "scraper_config_ilegivel", acao: "Confira `settings/scraper.yaml` na raiz do repo." };
  if (t.includes("config_valor_invalido"))
    return { codigo: "config_valor_invalido", acao: "Valor fora da faixa/tipo do loader do scraper (o campo vem nomeado na mensagem). Nada foi escrito — corrija o campo e salve de novo." };
  if (t.includes("config_tipo_invalido"))
    return { codigo: "config_tipo_invalido", acao: "Tipo errado em `settings/scraper.yaml` (o campo vem nomeado). Nada foi escrito — corrija o arquivo ou recarregue a tela." };
  if (t.includes("config_escrita_invalida"))
    return { codigo: "config_escrita_invalida", acao: "A edição não conferiu ao reler o YAML; nada foi gravado. Tente de novo; se repetir, confira o arquivo." };
  if (t.includes("paths_ilegivel"))
    return { codigo: "paths_ilegivel", acao: "Confira `settings/paths.yaml` na raiz do repo." };
  if (t.includes("fontes_ausentes"))
    return { codigo: "fontes_ausentes", acao: "Sem `documentos/fontes.yaml` nesta campanha; as outras seções seguem legíveis." };
  if (t.includes("fontes_ilegivel"))
    return { codigo: "fontes_ilegivel", acao: "O `documentos/fontes.yaml` está ilegível ou fora do schema `clippia/fontes/1`; confira o arquivo na pasta da campanha." };
  if (t.includes("campanha_yaml_ilegivel") || t.includes("campanha_yaml_ausente"))
    return { codigo: "campanha_yaml_ilegivel", acao: "O `documentos/campanha.yaml` está ausente/ilegível; mostramos o que a pasta e os demais arquivos dizem." };
  if (t.includes("alvo_invalido"))
    return { codigo: "alvo_invalido", acao: "Alvo recusado no backend; nada foi aberto — recarregue o detalhe e tente de novo." };
  return { codigo: "erro_nomeado", acao: "Confira a mensagem abaixo e tente de novo." };
}

type PillEstado = "pareado_cdp" | "sem_sessao" | "vault_travado" | "tick_em_execucao";

// F5: a DECISÃO é do Rust (`decidir_pill`: tick/lock > vault > CDP > sem sessão,
// vault real do credentials check > inferido dos runs). Aqui é só apresentação:
// o tick DA SESSÃO (sinal local desta UI, mesma prioridade 1) vence o estado
// lido; "pareado" é honesto — CDP respondendo ≠ sessão logada garantida.
function pillDe(estado: Estado | null, tickRodando: boolean): { estado: PillEstado; rotulo: string; detalhe: string } {
  if (tickRodando)
    return { estado: "tick_em_execucao", rotulo: "Tick em execução", detalhe: "progresso lido de runs/*.json" };
  switch (estado?.pill_estado) {
    case "tick_em_execucao":
      return { estado: "tick_em_execucao", rotulo: "Tick em execução", detalhe: "cadeado fresco na prateleira — progresso lido de runs/*.json" };
    case "vault_travado": {
      const real = estado.vault_code === "vault_locked";
      return {
        estado: "vault_travado",
        rotulo: "Vault travado",
        detalhe: real
          ? "credentials check: vault_locked — destravar o Bitwarden"
          : "inferido dos runs recentes — destravar o Bitwarden",
      };
    }
    case "pareado_cdp":
      return {
        estado: "pareado_cdp",
        rotulo: estado.vault_nao_verificado ? "Edge pareado (CDP) (vault não verificado)" : "Edge pareado (CDP)",
        detalhe: estado.vault_nao_verificado
          ? `CDP 127.0.0.1:${estado.config.browser_port} respondeu — sessão logada não garantida; vault não verificado`
          : `CDP 127.0.0.1:${estado.config.browser_port} respondeu — sessão logada não garantida`,
      };
    default:
      return estado?.vault_nao_verificado
        ? { estado: "sem_sessao", rotulo: "Sem sessão (vault não verificado)", detalhe: "abrir o Edge pareado — vault não verificado" }
        : { estado: "sem_sessao", rotulo: "Sem sessão", detalhe: "abrir o Edge pareado" };
  }
}

function resumoDoTick(saida: TickSaida): { texto: string; nomeado: { codigo: string; acao: string } | null } {
  const t = saida.output;
  const m = t.match(/descobertas=(\d+)\s+criadas=(\d+)\s+atualizadas=(\d+)\s+falhas=(\d+)/);
  const texto = m
    ? `descobertas=${m[1]} · criadas=${m[2]} · atualizadas=${m[3]} · falhas=${m[4]} · exit=${saida.exit_code ?? "?"} · ${saida.elapsed_ms}ms`
    : `exit=${saida.exit_code ?? "?"} · ${saida.elapsed_ms}ms`;
  const nomeado = ["skipped_locked", "skipped_browser_unavailable", "vault_locked", "browser_indisponivel"].some((c) => t.includes(c))
    ? acaoPorErro(t)
    : null;
  return { texto, nomeado };
}

// ---------------------------------------------------------------------------
// Tela Settings: edita só os campos expostos de `settings/scraper.yaml`.
// A escrita é do Rust (`salvar_config_scraper`, edição textual por chave com
// validação das faixas do loader); aqui é só formulário + mensagens nomeadas.
// Fica montada e oculta quando inativa (o estado de Campaigns se preserva).
// ---------------------------------------------------------------------------

interface FormSettings {
  searches: string[];
  max_new_folders_per_run: string;
  max_detail_fetches_per_run: string;
  max_refresh_fetches_per_run: string;
  cpm_max_min_cents: string;
  budget_remaining_min_cents: string;
  budget_progress_max_bps: string;
  status_in: string[];
  stale_after_hours: string;
  browser_port: string;
  browser_user_data_dir: string;
  browser_edge_exe: string;
  browser_launch: boolean;
  browser_startup_timeout_ms: string;
}

function formDe(cfg: ConfigScraperEdit): FormSettings {
  return {
    searches: [...cfg.searches],
    max_new_folders_per_run: String(cfg.max_new_folders_per_run),
    max_detail_fetches_per_run: String(cfg.max_detail_fetches_per_run),
    max_refresh_fetches_per_run: String(cfg.max_refresh_fetches_per_run),
    cpm_max_min_cents: String(cfg.cpm_max_min_cents),
    budget_remaining_min_cents: String(cfg.budget_remaining_min_cents),
    budget_progress_max_bps: String(cfg.budget_progress_max_bps),
    status_in: [...cfg.status_in],
    stale_after_hours: String(cfg.stale_after_hours),
    browser_port: String(cfg.browser_port),
    browser_user_data_dir: cfg.browser_user_data_dir,
    browser_edge_exe: cfg.browser_edge_exe,
    browser_launch: cfg.browser_launch,
    browser_startup_timeout_ms: String(cfg.browser_startup_timeout_ms),
  };
}

const CAMPOS_NUMERICOS: [keyof FormSettings, string][] = [
  ["max_new_folders_per_run", "discover.max_new_folders_per_run"],
  ["max_detail_fetches_per_run", "discover.max_detail_fetches_per_run"],
  ["max_refresh_fetches_per_run", "discover.max_refresh_fetches_per_run"],
  ["cpm_max_min_cents", "filters.cpm_max_min_cents"],
  ["budget_remaining_min_cents", "filters.budget_remaining_min_cents"],
  ["budget_progress_max_bps", "filters.budget_progress_max_bps"],
  ["stale_after_hours", "tick.stale_after_hours"],
  ["browser_port", "browser.port"],
  ["browser_startup_timeout_ms", "browser.startup_timeout_ms"],
];

function ListaEditavel({
  titulo,
  valores,
  aoMudar,
  rotuloAdicionar,
}: {
  titulo: string;
  valores: string[];
  aoMudar: (novos: string[]) => void;
  rotuloAdicionar: string;
}) {
  return (
    <div className="campo">
      <span>{titulo}</span>
      <div className="lista-edit">
        {valores.map((v, i) => (
          <div className="lista-linha" key={i}>
            <input
              value={v}
              aria-label={`${titulo} ${i + 1}`}
              onChange={(e) => aoMudar(valores.map((x, j) => (j === i ? e.target.value : x)))}
            />
            <button
              className="iconbtn"
              title={`Remover ${rotuloAdicionar.toLowerCase()} ${i + 1}`}
              aria-label={`Remover ${rotuloAdicionar.toLowerCase()} ${i + 1}`}
              onClick={() => aoMudar(valores.filter((_, j) => j !== i))}
            >
              ✕
            </button>
          </div>
        ))}
        <button className="btn-ghost lista-add" onClick={() => aoMudar([...valores, ""])}>
          + {rotuloAdicionar}
        </button>
      </div>
    </div>
  );
}

function TelaSettings({ ativo, aoSalvarNaListagem }: { ativo: boolean; aoSalvarNaListagem: () => Promise<unknown> }) {
  const [form, setForm] = useState<FormSettings | null>(null);
  const [carregando, setCarregando] = useState(false);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [salvo, setSalvo] = useState<string | null>(null);

  async function carregar() {
    setCarregando(true);
    setErro(null);
    setSalvo(null);
    try {
      const cfg = await invoke<ConfigScraperEdit>("ler_config_scraper");
      setForm(formDe(cfg));
    } catch (err) {
      setErro(String(err));
      setForm(null);
    } finally {
      setCarregando(false);
    }
  }

  // Relê do arquivo a cada entrada na tela (reflete edição externa no YAML).
  useEffect(() => {
    if (ativo) void carregar();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ativo]);

  function campo<K extends keyof FormSettings>(chave: K, rotulo: string, dica?: string) {
    return (
      <label className="campo" key={chave}>
        <span>{rotulo}</span>
        <input
          value={String(form?.[chave] ?? "")}
          inputMode="decimal"
          aria-label={rotulo}
          onChange={(e) => form && setForm({ ...form, [chave]: e.target.value })}
        />
        {dica && <small>{dica}</small>}
      </label>
    );
  }

  async function salvar() {
    if (!form || salvando) return;
    setErro(null);
    setSalvo(null);
    // Pré-checagem nomeada (o Rust revalida tudo antes de escrever).
    for (const [chave, nome] of CAMPOS_NUMERICOS) {
      const bruto = String(form[chave]).trim();
      if (bruto === "" || !Number.isFinite(Number(bruto))) {
        setErro(`config_valor_invalido:${nome}: valor numérico esperado, veio "${bruto}"`);
        return;
      }
    }
    const payload: ConfigScraperEdit = {
      searches: form.searches,
      max_new_folders_per_run: Number(form.max_new_folders_per_run),
      max_detail_fetches_per_run: Number(form.max_detail_fetches_per_run),
      max_refresh_fetches_per_run: Number(form.max_refresh_fetches_per_run),
      cpm_max_min_cents: Number(form.cpm_max_min_cents),
      budget_remaining_min_cents: Number(form.budget_remaining_min_cents),
      budget_progress_max_bps: Number(form.budget_progress_max_bps),
      status_in: form.status_in,
      stale_after_hours: Number(form.stale_after_hours),
      browser_port: Number(form.browser_port),
      browser_user_data_dir: form.browser_user_data_dir,
      browser_edge_exe: form.browser_edge_exe,
      browser_launch: form.browser_launch,
      browser_startup_timeout_ms: Number(form.browser_startup_timeout_ms),
    };
    setSalvando(true);
    try {
      const gravado = await invoke<ConfigScraperEdit>("salvar_config_scraper", { config: payload });
      setForm(formDe(gravado));
      // Pós-save: a listagem relê o estado (chips RF20/pill do YAML novo).
      await aoSalvarNaListagem();
      setSalvo("settings/scraper.yaml salvo — chips e pill da listagem já refletem o arquivo novo.");
    } catch (err) {
      setErro(String(err));
    } finally {
      setSalvando(false);
    }
  }

  return (
    <section className={`main tela-settings ${ativo ? "" : "oculta"}`} aria-label="Configurações do scraper" aria-hidden={!ativo}>
      <header className="topo hero">
        <div className="hero-txt">
          <div>
            <h1>Settings</h1>
            <p>Configuração do scraper em <code>settings/scraper.yaml</code> — salva com validação no Rust, comentários e campos não expostos preservados.</p>
          </div>
        </div>
      </header>

      {carregando && <p className="dim-texto">Lendo settings/scraper.yaml…</p>}

      {erro && (
        <div className="estado-erro" role="alert">
          <strong>{acaoPorErro(erro).codigo}</strong>
          <span>{acaoPorErro(erro).acao}</span>
          <code>{erro}</code>
          <button className="btn-ghost" onClick={() => setErro(null)}>Entendi</button>
        </div>
      )}

      {salvo && (
        <div className="config-salvo" role="status">
          <strong>salvo</strong>
          <span>{salvo}</span>
        </div>
      )}

      {!carregando && form && (
        <>
          <section className="config-card" aria-label="Descoberta">
            <h2>Descoberta</h2>
            <ListaEditavel
              titulo="Termos de busca (discover.searches)"
              valores={form.searches}
              aoMudar={(searches) => setForm({ ...form, searches })}
              rotuloAdicionar="Termo"
            />
            <div className="config-grid">
              {campo("max_new_folders_per_run", "max_new_folders_per_run", "descoberta/criação por run (≥ 0)")}
              {campo("max_detail_fetches_per_run", "max_detail_fetches_per_run", "detalhes por run (≥ 0)")}
              {campo("max_refresh_fetches_per_run", "max_refresh_fetches_per_run", "refresh por run (≥ 0)")}
            </div>
          </section>

          <section className="config-card" aria-label="Filtros RF20">
            <h2>Filtros RF20</h2>
            <div className="config-grid">
              {campo("cpm_max_min_cents", "cpm_max_min_cents (¢)", "piso de CPM em centavos (≥ 0)")}
              {campo("budget_remaining_min_cents", "budget_remaining_min_cents (¢)", "restante mínimo em centavos (≥ 0)")}
              {campo("budget_progress_max_bps", "budget_progress_max_bps", "progresso máximo em bps (0–10000)")}
            </div>
            <ListaEditavel
              titulo="status_in"
              valores={form.status_in}
              aoMudar={(status_in) => setForm({ ...form, status_in })}
              rotuloAdicionar="Status"
            />
          </section>

          <section className="config-card" aria-label="Tick">
            <h2>Tick</h2>
            <div className="config-grid">
              {campo("stale_after_hours", "stale_after_hours", "horas sem coleta OK até marcar stale (> 0)")}
            </div>
          </section>

          <section className="config-card" aria-label="Browser">
            <h2>Browser (Edge pareado)</h2>
            <div className="config-grid">
              {campo("browser_port", "browser.port", "porta do CDP (1–65535)")}
              <label className="campo">
                <span>browser.user_data_dir</span>
                <input
                  value={form.browser_user_data_dir}
                  aria-label="browser.user_data_dir"
                  placeholder="vazio = só attach"
                  onChange={(e) => setForm({ ...form, browser_user_data_dir: e.target.value })}
                />
              </label>
              <label className="campo">
                <span>browser.edge_exe</span>
                <input
                  value={form.browser_edge_exe}
                  aria-label="browser.edge_exe"
                  placeholder="vazio = procura msedge.exe"
                  onChange={(e) => setForm({ ...form, browser_edge_exe: e.target.value })}
                />
              </label>
              {campo("browser_startup_timeout_ms", "browser.startup_timeout_ms", "timeout de subida do Edge (1–120000)")}
              <label className="campo check-campo">
                <input
                  type="checkbox"
                  checked={form.browser_launch}
                  aria-label="browser.launch"
                  onChange={(e) => setForm({ ...form, browser_launch: e.target.checked })}
                />
                <span>browser.launch (sobe o Edge se o CDP não responder)</span>
              </label>
            </div>
          </section>

          <p className="nota-sessao">
            Não expostos (preservados intactos no arquivo): <code>schema</code>,{" "}
            <code>filters.budget_total_min_cents/max_cents</code>, <code>tick.lock_max_age_hours</code>,{" "}
            <code>browser.profile_dir/channel/headless</code> e qualquer chave desconhecida.
          </p>

          <div className="modal-acoes config-acoes">
            <button className="btn-ghost" onClick={() => void carregar()} disabled={salvando}>
              Recarregar do arquivo
            </button>
            <button className="btn-refresh red-plate" onClick={() => void salvar()} disabled={salvando}>
              {salvando ? "Salvando…" : "Salvar configurações"}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// Tela de detalhe da campanha aprovada (Biblioteca): só leitura/navegação.
// Fontes/clipes/documentos/transcrição vêm de `ler_detalhe_campanha`; os
// botões Abrir/Pasta chamam `abrir_item_campanha` (Explorer no Rust).
// ---------------------------------------------------------------------------

function CapaDetalhe({ uri, nome }: { uri: string | null; nome: string }) {
  const [falhou, setFalhou] = useState(false);
  useEffect(() => setFalhou(false), [uri]);
  const inicial = (nome.trim()[0] ?? "?").toUpperCase();
  return (
    <div className="detalhe-capa" aria-hidden>
      {uri && !falhou ? (
        <img src={uri} alt="" onError={() => setFalhou(true)} />
      ) : (
        <span className="detalhe-capa-vazia">
          <span className="capa-monograma">{inicial}</span>
        </span>
      )}
    </div>
  );
}

function TelaDetalheCampanha({
  detalhe,
  carregando,
  erro,
  erroAcao,
  aoVoltar,
  aoAbrirItem,
}: {
  detalhe: DetalheCampanha | null;
  carregando: boolean;
  erro: string | null;
  erroAcao: string | null;
  aoVoltar: () => void;
  aoAbrirItem: (alvo: string, subRelativo?: string) => void;
}) {
  const chips = detalhe
    ? [
        [detalhe.tipo, detalhe.influenciador, detalhe.status || detalhe.agencia]
          .filter(Boolean)
          .join(" · "),
      ].filter(Boolean)
    : [];
  return (
    <main className="main tela-detalhe" aria-label="Detalhe da campanha promovida">
      <button className="btn-ghost detalhe-voltar" onClick={aoVoltar} title="Voltar para Campaigns (prateleira)">
        ← Voltar para Campaigns
      </button>

      {carregando && !detalhe && (
        <div className="lista" aria-label="Carregando detalhe da campanha">
          {[0, 1, 2].map((i) => (
            <div className="linha skeleton" key={i}>
              <div className="sk sk-capa" />
              <div className="sk-col"><div className="sk" /><div className="sk curta" /></div>
            </div>
          ))}
        </div>
      )}

      {erro && (
        <div className="estado-erro" role="alert">
          <strong>{acaoPorErro(erro).codigo}</strong>
          <span>{acaoPorErro(erro).acao}</span>
          <code>{erro}</code>
          <button className="btn-ghost" onClick={aoVoltar}>Voltar para Campaigns</button>
        </div>
      )}

      {erroAcao && (
        <div className="estado-erro" role="alert">
          <strong>{acaoPorErro(erroAcao).codigo}</strong>
          <span>{acaoPorErro(erroAcao).acao}</span>
          <code>{erroAcao}</code>
        </div>
      )}

      {detalhe && (
        <>
          <header className="detalhe-cabecalho">
            <CapaDetalhe uri={detalhe.capa_data_uri} nome={detalhe.nome_exibicao} />
            <div className="detalhe-titulo">
              <h1>{detalhe.nome_exibicao}</h1>
              <p className="detalhe-rel"><code>{detalhe.rel}</code></p>
              <div className="chips">
                {chips.map((c) => (
                  <span className="chip" key={c}>{c}</span>
                ))}
                {detalhe.categoria && <span className="chip">{detalhe.categoria}</span>}
                {detalhe.agencia && <span className="chip">{detalhe.agencia}</span>}
                <button
                  className="btn-ghost"
                  onClick={() => aoAbrirItem("pasta_campanha")}
                  title="Abre a pasta da campanha promovida no Explorer"
                >
                  <Ico d={ICO.pasta} size={14} /> Abrir pasta
                </button>
              </div>
              {(detalhe.origem_external_id || detalhe.external_id) && (
                <p className="nota-sessao">
                  origem prateleira <code>{detalhe.origem_external_id || detalhe.external_id}</code>
                  {detalhe.origem_status ? ` · status ${detalhe.origem_status}` : ""}
                </p>
              )}
            </div>
          </header>

          {detalhe.warnings.length > 0 && (
            <div className="avisos-leitura" role="alert" title={detalhe.warnings.join("\n")}>
              {detalhe.warnings.map((w, i) => <p key={i}>⚠ {w}</p>)}
            </div>
          )}

          <section className="config-card" aria-label="Fontes da campanha">
            <h2>Fontes <span className="dim-texto">({detalhe.fontes.length})</span></h2>
            {detalhe.fontes_estado === "fontes_ausentes" ? (
              <p className="dim-texto">
                <strong>fontes_ausentes</strong> — sem <code>documentos/fontes.yaml</code> nesta campanha.
              </p>
            ) : detalhe.fontes_estado === "fontes_ilegivel" ? (
              <p className="dim-texto" role="alert">
                <strong>fontes_ilegivel</strong> — <code>documentos/fontes.yaml</code> ilegível ou fora do
                schema <code>clippia/fontes/1</code>; confira o arquivo na pasta.
              </p>
            ) : detalhe.fontes.length === 0 ? (
              <p className="dim-texto">Nenhuma fonte declarada em <code>fontes.yaml</code>.</p>
            ) : (
              <div className="item-lista">
                {detalhe.fontes.map((f) => (
                  <div className="item-linha" key={f.id}>
                    <span className="item-principal">
                      <strong>{f.id}</strong>
                      {f.tipo && <span className="chip chip-mini">{f.tipo}</span>}
                      {f.arquivo && <code>{f.arquivo}</code>}
                      {f.offset !== null && <span className="dim-texto">offset {f.offset}s</span>}
                    </span>
                    {f.url && (
                      <span className="fonte-url dim-texto" title={f.url}>{f.url}</span>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="config-card" aria-label="Clipes produzidos">
            <h2>Clipes <span className="dim-texto">({detalhe.clipes_total})</span></h2>
            {detalhe.clipes_truncado && (
              <p className="estado-erro-inline" role="alert">
                <strong>clipes_truncados</strong> — lista cortada em {detalhe.clipes.length} de{" "}
                {detalhe.clipes_total} clipes (teto defensivo); a pasta tem todos.
              </p>
            )}
            {detalhe.clipes.length === 0 ? (
              <p className="dim-texto">Nenhum clipe ainda</p>
            ) : (
              <div className="item-lista">
                {detalhe.clipes.map((c) => (
                  <div className="item-linha" key={c.relativo}>
                    <span className="item-principal">
                      <span className="item-nome" title={c.nome}>{c.relativo}</span>
                      <span className="dim-texto item-meta">{tamanhoDe(c.tamanho_bytes)} · {dataDeEpoch(c.modificado)}</span>
                    </span>
                    <button
                      className="acao"
                      onClick={() => aoAbrirItem("pasta_clipe", c.relativo)}
                      title="Seleciona o clipe no Explorer (play no app padrão)"
                    >
                      Abrir
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="config-card" aria-label="Documentos da campanha">
            <div className="secao-topo">
              <h2>Documentos <span className="dim-texto">({detalhe.documentos.length})</span></h2>
              <button className="btn-ghost" onClick={() => aoAbrirItem("pasta_documentos")} title="Abre documentos/ no Explorer">
                <Ico d={ICO.pasta} size={14} /> Pasta
              </button>
            </div>
            {detalhe.documentos.length === 0 ? (
              <p className="dim-texto">Nenhum documento em <code>documentos/</code>.</p>
            ) : (
              <div className="item-lista">
                {detalhe.documentos.map((d) => (
                  <div className="item-linha" key={d.nome}>
                    <span className="item-principal">
                      <span className="item-nome">{d.nome}</span>
                      <span className="dim-texto item-meta">{tamanhoDe(d.tamanho_bytes)}</span>
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="config-card" aria-label="Transcrição da campanha">
            <div className="secao-topo">
              <h2>Transcrição <span className="dim-texto">({detalhe.transcricao_total} {detalhe.transcricao_total === 1 ? "arquivo" : "arquivos"})</span></h2>
              <button className="btn-ghost" onClick={() => aoAbrirItem("pasta_transcricao")} title="Abre transcricao/ no Explorer">
                <Ico d={ICO.pasta} size={14} /> Pasta
              </button>
            </div>
            {detalhe.transcricao.length === 0 ? (
              <p className="dim-texto">
                <strong>transcricao_vazia</strong> — nenhum arquivo em <code>transcricao/</code> ainda.
              </p>
            ) : (
              <div className="item-lista">
                {detalhe.transcricao.map((nome) => (
                  <div className="item-linha" key={nome}>
                    <span className="item-principal">
                      <span className="item-nome">{nome}</span>
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </main>
  );
}

export default function App() {
  const [estado, setEstado] = useState<Estado | null>(null);
  const [erroLeitura, setErroLeitura] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [termo, setTermo] = useState("");
  const [termoTocado, setTermoTocado] = useState(false);
  const [recolhida, setRecolhida] = useState(false);
  const [tema, setTema] = useState<"dark" | "light">(
    () => (localStorage.getItem("clippia-studio-tema") === "light" ? "light" : "dark"),
  );
  const [fase, setFase] = useState<FaseTick>({ tipo: "ociosa" });
  // Settings: a tela de campanhas fica montada (oculta) p/ preservar o estado;
  // voltar passa por `recarregar`/`ler_estado` (chips/pill do YAML vigente).
  const [tela, setTela] = useState<"campanhas" | "settings">("campanhas");
  // Biblioteca: promovidas (sidebar) + detalhe aberto (substitui o main).
  const [biblioteca, setBiblioteca] = useState<BibliotecaItem[]>([]);
  const [bibliotecaErro, setBibliotecaErro] = useState<string | null>(null);
  const [detalheRel, setDetalheRel] = useState<string | null>(null);
  const [detalhe, setDetalhe] = useState<DetalheCampanha | null>(null);
  const [detalheCarregando, setDetalheCarregando] = useState(false);
  const [detalheErro, setDetalheErro] = useState<string | null>(null);
  const [detalheAcaoErro, setDetalheAcaoErro] = useState<string | null>(null);
  const tickPromiseRef = useRef<Promise<TickSaida> | null>(null);

  const tickRodando = fase.tipo === "rodando" || fase.tipo === "dryrun_rodando";
  const pill = pillDe(estado, tickRodando);

  async function recarregar() {
    try {
      const e = await invoke<Estado>("ler_estado");
      setEstado(e);
      setErroLeitura(null);
      if (!termoTocado) setTermo(e.config.search_term);
      return e;
    } catch (err) {
      setErroLeitura(String(err));
      return null;
    } finally {
      setCarregando(false);
    }
  }

  useEffect(() => {
    void recarregar();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Biblioteca sob demanda na abertura (a sidebar consome SÓ `ler_biblioteca`;
  // o `promoted` de `ler_estado` segue como nomes baratos do mesmo scan).
  useEffect(() => {
    void (async () => {
      try {
        setBiblioteca(await invoke<BibliotecaItem[]>("ler_biblioteca"));
        setBibliotecaErro(null);
      } catch (err) {
        setBibliotecaErro(String(err));
      }
    })();
  }, []);

  // Polling ≥1s do estado enquanto o tick real roda (RNF6); para ao fim.
  useEffect(() => {
    if (fase.tipo !== "rodando") return;
    const timer = window.setInterval(() => void recarregar(), 1500);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fase.tipo]);

  function alternarTema() {
    const novo = tema === "dark" ? "light" : "dark";
    setTema(novo);
    localStorage.setItem("clippia-studio-tema", novo);
  }

  async function iniciarRefresh() {
    if (tickRodando || fase.tipo === "confirmando") return;
    setFase({ tipo: "dryrun_rodando" });
    try {
      const resumo = await invoke<TickSaida>("run_tick_dry_run");
      setFase({ tipo: "confirmando", resumo });
    } catch (err) {
      setFase({ tipo: "erro", mensagem: String(err) });
    }
  }

  async function confirmarTickReal() {
    setFase({ tipo: "rodando" });
    const promessa = invoke<TickSaida>("run_tick");
    tickPromiseRef.current = promessa;
    try {
      const resumo = await promessa;
      await recarregar();
      setFase({ tipo: "fim", resumo, erro: null });
    } catch (err) {
      await recarregar();
      setFase({ tipo: "fim", resumo: { output: "", exit_code: null, elapsed_ms: 0 }, erro: String(err) });
    } finally {
      tickPromiseRef.current = null;
    }
  }

  // F4: ligações por linha. A UI só manda o external_id; args/verbo/guardas
  // moram no Rust. Reject pede confirmação antes de spawnar.
  const [decidindoId, setDecidindoId] = useState<string | null>(null);
  const [erroAcao, setErroAcao] = useState<string | null>(null);
  const [confirmandoRejeicao, setConfirmandoRejeicao] = useState<CampanhaUi | null>(null);
  const [briefCampanha, setBriefCampanha] = useState<CampanhaUi | null>(null);
  const [briefDados, setBriefDados] = useState<BriefRetorno | null>(null);
  const [briefErro, setBriefErro] = useState<string | null>(null);

  async function decidir(c: CampanhaUi, verbo: "aprovar" | "rejeitar") {
    if (decidindoId) return; // espelho da guarda Rust (decide_em_execucao)
    setDecidindoId(c.external_id);
    setErroAcao(null);
    try {
      // Sucesso = exit 0 do backend; selo relido de decisao.yaml via ler_estado.
      await invoke<TickSaida>(verbo === "aprovar" ? "aprovar_campanha" : "rejeitar_campanha", {
        externalId: c.external_id,
      });
      await recarregar();
    } catch (err) {
      setErroAcao(String(err));
      await recarregar();
    } finally {
      setDecidindoId(null);
      setConfirmandoRejeicao(null);
    }
  }

  async function abrirBrief(c: CampanhaUi) {
    setBriefCampanha(c);
    setBriefDados(null);
    setBriefErro(null);
    try {
      setBriefDados(await invoke<BriefRetorno>("ler_brief", { externalId: c.external_id }));
    } catch (err) {
      setBriefErro(String(err));
    }
  }

  async function abrirPasta(c: CampanhaUi) {
    setErroAcao(null);
    try {
      await invoke("abrir_pasta_campanha", { externalId: c.external_id });
    } catch (err) {
      setErroAcao(String(err));
    }
  }

  async function abrirDetalheCampanha(rel: string) {
    setDetalheRel(rel);
    setDetalhe(null);
    setDetalheErro(null);
    setDetalheAcaoErro(null);
    setDetalheCarregando(true);
    try {
      setDetalhe(await invoke<DetalheCampanha>("ler_detalhe_campanha", { rel }));
    } catch (err) {
      setDetalheErro(String(err));
    } finally {
      setDetalheCarregando(false);
    }
  }

  function voltarParaCampanhas() {
    setDetalheRel(null);
    setDetalhe(null);
    setDetalheErro(null);
    setDetalheAcaoErro(null);
    setTela("campanhas");
  }

  async function abrirItemCampanha(alvo: string, subRelativo?: string) {
    if (!detalheRel) return;
    setDetalheAcaoErro(null);
    try {
      await invoke("abrir_item_campanha", { rel: detalheRel, alvo, subRelativo: subRelativo ?? null });
    } catch (err) {
      setDetalheAcaoErro(String(err));
    }
  }

  async function abrirPastaPrateleira() {
    setErroAcao(null);
    try {
      await invoke("abrir_pasta_prateleira");
    } catch (err) {
      setErroAcao(String(err));
    }
  }

  // Esc fecha drawer/modal de rejeição (overlay/X também fecham).
  useEffect(() => {
    function aoTeclar(e: KeyboardEvent) {
      if (e.key !== "Escape") return;
      setBriefCampanha(null);
      setConfirmandoRejeicao(null);
      setDetalheRel(null);
    }
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  }, []);

  const candidatas = useMemo(
    () => estado?.campaigns.filter((c) => c.decision === "candidata").length ?? 0,
    [estado],
  );

  const visiveis = useMemo(() => {
    if (!estado) return [];
    const q = termo.trim().toLowerCase();
    if (!q) return estado.campaigns;
    return estado.campaigns.filter((c) =>
      [c.title, c.agency, c.category, c.external_id, c.status].join(" ").toLowerCase().includes(q),
    );
  }, [estado, termo]);

  // Faixa-resumo: só da lista JÁ carregada/filtrada (`visiveis`), sem invoke novo.
  // Números de campanha agrupada não entram nas médias/somas (o card agrupado
  // não os apresenta como da campanha — mesmo princípio do selo "grupo");
  // nulos ficam fora e o divisor do CPM médio é só o nº de CPMs não-nulos.
  const resumoLista = useMemo(() => {
    const validas = visiveis.filter((c) => !c.grouped);
    const cpms = validas
      .map((c) => c.cpm_max_cents)
      .filter((v): v is number => v !== null);
    const restantes = validas
      .map((c) => c.budget_remaining_cents)
      .filter((v): v is number => v !== null);
    return {
      total: visiveis.length,
      candidatas: visiveis.filter((c) => c.decision === "candidata").length,
      cpmMedioCents: cpms.length ? Math.round(cpms.reduce((s, v) => s + v, 0) / cpms.length) : null,
      restanteTotalCents: restantes.length ? restantes.reduce((s, v) => s + v, 0) : null,
      participantes: validas.reduce((s, c) => s + c.participants, 0),
      stale: visiveis.filter((c) => c.stale).length,
    };
  }, [visiveis]);

  const cfg = estado?.config;
  const ultimoRun = estado?.runs[0] ?? null;
  const resumoModal = fase.tipo === "confirmando" ? resumoDoTick(fase.resumo) : null;
  const erroFase = fase.tipo === "erro" ? acaoPorErro(fase.mensagem) : null;
  const erroFim =
    fase.tipo === "fim"
      ? fase.erro
        ? acaoPorErro(fase.erro)
        : resumoDoTick(fase.resumo).nomeado
      : null;

  const inerte = { title: "Disponível na F4 nesta tela" } as const;

  return (
    <div className={`shell ${recolhida ? "recolhida" : ""}`} data-tema={tema}>
      <aside className="sidebar" aria-label="Barra lateral">
        <div className="marca">
          <span className="logo" aria-hidden>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" focusable="false">
              <rect x="3" y="3" width="18" height="18" rx="5" fill="var(--red)" transform="rotate(45 12 12)" />
              <path d="M12 16.5v-6M9.2 13 12 10.2l2.8 2.8" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
          {!recolhida && <strong>Clippia Studio</strong>}
          <button
            className="iconbtn"
            onClick={() => setRecolhida((v) => !v)}
            title={recolhida ? "Expandir barra lateral" : "Recolher barra lateral"}
            aria-label={recolhida ? "Expandir barra lateral" : "Recolher barra lateral"}
          >
            <Ico d={ICO.painel} />
          </button>
        </div>

        <button className="cta red-plate" onClick={() => void iniciarRefresh()} disabled={tickRodando}>
          <Ico d={ICO.mais} size={15} />
          {!recolhida && "Discover campaigns"}
        </button>

        <nav className="side-secao" aria-label="Workspace">
          {!recolhida && <span className="side-titulo">WORKSPACE</span>}
          <button
            className={`side-item ${tela === "campanhas" ? "ativa" : ""}`}
            aria-current={tela === "campanhas" ? "page" : undefined}
            onClick={() => voltarParaCampanhas()}
            title="Campanhas da prateleira"
          >
            <Ico d={ICO.campanhas} />{!recolhida && <>Campaigns{estado && <span className="badge">{candidatas}</span>}</>}
          </button>
          <button className="side-item inerte" {...inerte}><Ico d={ICO.clips} />{!recolhida && "Clips"}</button>
          <button className="side-item inerte" {...inerte}><Ico d={ICO.sparkles} />{!recolhida && <>Effects <em>(futuro)</em></>}</button>
          <button
            className={`side-item ${tela === "settings" ? "ativa" : ""}`}
            aria-current={tela === "settings" ? "page" : undefined}
            onClick={() => { setDetalheRel(null); setTela("settings"); }}
            title="Configurações do scraper (settings/scraper.yaml)"
          >
            <Ico d={ICO.ajustes} />{!recolhida && "Settings"}
          </button>
        </nav>

        <section className="side-secao" aria-label="Campanhas promovidas">
          {!recolhida && <span className="side-titulo">CAMPAIGNS</span>}
          {bibliotecaErro && (
            <span className="side-item dim" title={bibliotecaErro}>⚠ biblioteca ilegível</span>
          )}
          {!bibliotecaErro && biblioteca.length === 0 && (
            <span className="side-item dim" title="Nenhuma campanha promovida sob a raiz de saída">nenhuma promovida</span>
          )}
          {biblioteca.map((b) => (
            <button
              className={`side-item promovida-botao ${detalheRel === b.rel ? "ativa" : ""}`}
              key={b.rel}
              title={b.rel}
              aria-current={detalheRel === b.rel ? "true" : undefined}
              onClick={() => void abrirDetalheCampanha(b.rel)}
            >
              <span className="promovida-nome">· {recolhida ? b.nome_exibicao.slice(0, 1) : b.nome_exibicao}</span>
              {!recolhida && b.num_clipes > 0 && (
                <span className="badge promovida-num" title={`${b.num_clipes} clipe(s)`}>{b.num_clipes}</span>
              )}
            </button>
          ))}
          <button className="side-item" onClick={() => void abrirPastaPrateleira()} title="Abrir a prateleira no Explorer"><Ico d={ICO.pasta} />{!recolhida && "Open shelf folder"}</button>
        </section>

        <section className="side-secao historico" aria-label="Histórico de ticks">
          {!recolhida && <span className="side-titulo">TICK HISTORY</span>}
          {carregando && <span className="side-item dim">carregando…</span>}
          {!carregando && (estado?.runs.length ?? 0) === 0 && <span className="side-item dim">sem runs ainda</span>}
          {!recolhida && (estado?.runs_ilegiveis ?? 0) > 0 && (
            <span className="side-item run run-ilegivel" title="Arquivos runs/*.json ilegíveis foram pulados (não derrubam a lista)">
              ⚠ {estado?.runs_ilegiveis} run{estado?.runs_ilegiveis === 1 ? "" : "s"} ilegível{estado?.runs_ilegiveis === 1 ? "" : "eis"}
            </span>
          )}
          {estado?.runs.map((run) => (
            <span
              className="side-item run"
              key={`${run.run_id}-${run.mtime_unix}`}
              title={[...run.warnings, `run: ${run.run_id}`, `status: ${run.status}`].join("\n")}
            >
              {recolhida ? (
                <span aria-hidden>●</span>
              ) : (
                <>
                  <span className="run-status" title={`${horaDe(run)} · ${run.status}`}>
                    <b>{horaDe(run)}</b> {run.status}
                  </span>
                  <i title="descobertas · atualizadas · falhas">
                    +{run.counters.discovered ?? 0} ↻{run.counters.refreshed ?? 0}
                    {(run.counters.coleta_falhou ?? 0) + (run.counters.refresh_failed ?? 0) > 0 &&
                      ` ✕${(run.counters.coleta_falhou ?? 0) + (run.counters.refresh_failed ?? 0)}`}
                  </i>
                </>
              )}
            </span>
          ))}
        </section>

        <div className="side-rodape">
          {!recolhida && estado && (
            <div className="card-status" title={`Prateleira: ${estado.shelf_label}`}>
              <div className="cs-topo">
                <span>Status da prateleira</span>
                <b>{estado.campaigns.length}<i> / {candidatas} candidatas</i></b>
              </div>
              <div className="cs-barra" role="img" aria-label={`${candidatas} candidatas de ${estado.campaigns.length} na prateleira`}>
                <i style={{ width: `${estado.campaigns.length ? Math.round((candidatas / estado.campaigns.length) * 100) : 0}%` }} />
              </div>
              <div className="cs-linha">
                <span>{estado.shelf_present ? `${estado.campaigns.length} na prateleira` : "prateleira ausente — estreia vazia"}</span>
                <span title={pill.detalhe}>Sessão: {pill.rotulo}</span>
              </div>
              <div className="cs-linha">
                <span>Último tick</span>
                <span title={ultimoRun ? `${horaDe(ultimoRun)} · ${ultimoRun.status}` : undefined}>
                  {ultimoRun ? `${horaDe(ultimoRun)} · ${ultimoRun.status}` : "—"}
                </span>
              </div>
            </div>
          )}
          <div className="perfil">
            <span className="avatar" aria-hidden>PL</span>
            {!recolhida && (
              <>
                <span>
                  <b>Perfil local</b>
                  <i>mascarado · sem credencial na UI</i>
                </span>
                <span className="perfil-seta" aria-hidden><Ico d={ICO.chevronCima} size={14} /></span>
              </>
            )}
          </div>
        </div>
      </aside>

      <main className={`main ${tela === "campanhas" && !detalheRel ? "" : "oculta"}`} aria-hidden={tela !== "campanhas" || !!detalheRel}>
        <header className="topo hero">
          <div className="hero-txt">
            <span className="hero-marca" aria-hidden>
              <svg width="34" height="34" viewBox="0 0 24 24" fill="none" focusable="false">
                <rect x="3" y="3" width="18" height="18" rx="5" fill="var(--red)" transform="rotate(45 12 12)" />
                <path d="M12 16.5v-6M9.2 13 12 10.2l2.8 2.8" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </span>
            <div>
              <h1>{saudacao()}</h1>
              <p>Revise as candidatas da prateleira de Content Rewards.</p>
            </div>
          </div>
          <div className="topo-acoes">
            <span className="pill-wrap">
              <span className={`pill pill-${pill.estado}`} title={pill.detalhe}>
                <span className="dot" aria-hidden /> {pill.rotulo}
              </span>
              <span className="pill-acao" title={pill.detalhe}>{pill.detalhe}</span>
            </span>
            <button className="btn-ghost tema-toggle" onClick={alternarTema} title="Alternar tema (salvo só nesta UI)" aria-label="Alternar tema (salvo só nesta UI)">
              <Ico d={tema === "dark" ? ICO.lua : ICO.sol} />
            </button>
          </div>
        </header>

        <section className="composer" aria-label="Busca e filtros da prateleira">
          <label className="busca">
            <Ico d={ICO.busca} />
            <input
              value={termo}
              onChange={(e) => { setTermoTocado(true); setTermo(e.target.value); }}
              placeholder="termo de busca"
              aria-label="Termo de busca (só nesta sessão)"
            />
          </label>
          <p className="nota-sessao">
            O termo acima vale só nesta sessão de UI — o tick real usa <code>settings/scraper.yaml</code>.
          </p>
          {cfg && (
            <div className="chips" aria-label="Filtros RF20 somente-leitura">
              <span className="chip">CPM ≥ {cfg.cpm_max_min_cents}¢</span>
              <span className="chip">restante ≥ {dinheiro(cfg.budget_remaining_min_cents)}</span>
              <span className="chip">progresso ≤ {(cfg.budget_progress_max_bps / 100).toLocaleString("pt-BR")}%</span>
              <span className="chip">status: {cfg.status_in.join(", ") || "—"}</span>
              <button className="iconbtn" onClick={() => setTela("settings")} title="Abrir Settings (settings/scraper.yaml)" aria-label="Abrir Settings"><Ico d={ICO.ajustes} /></button>
              <span className="spacer" />
              <button className="btn-refresh red-plate" onClick={() => void iniciarRefresh()} disabled={tickRodando}>
                {tickRodando ? "Tick em execução…" : "Refresh now"}
              </button>
            </div>
          )}
        </section>

        {estado && estado.read_warnings.length > 0 && (
          <div className="avisos-leitura" role="alert" title={estado.read_warnings.join("\n")}>
            {estado.read_warnings.map((w, i) => <p key={i}>⚠ {w}</p>)}
          </div>
        )}

        {erroLeitura && (
          <div className="estado-erro" role="alert">
            <strong>{acaoPorErro(erroLeitura).codigo}</strong>
            <span>{acaoPorErro(erroLeitura).acao}</span>
            <code>{erroLeitura}</code>
            <button className="btn-ghost" onClick={() => void recarregar()}>Tentar ler de novo</button>
          </div>
        )}

        {erroAcao && (
          <div className="estado-erro" role="alert">
            <strong>{acaoPorErro(erroAcao).codigo}</strong>
            <span>{acaoPorErro(erroAcao).acao}</span>
            <code>{erroAcao}</code>
            <button className="btn-ghost" onClick={() => setErroAcao(null)}>Entendi</button>
          </div>
        )}

        {carregando && !estado && (
          <div className="lista" aria-label="Carregando campanhas">
            {[0, 1, 2].map((i) => (
              <div className="linha skeleton" key={i}><div className="sk sk-capa" /><div className="sk-col"><div className="sk" /><div className="sk curta" /></div></div>
            ))}
          </div>
        )}

        {estado && !carregando && estado.campaigns.length === 0 && (
          <section className="vazio" aria-label="Prateleira vazia">
            <h2>Nenhuma campanha na prateleira ainda</h2>
            <p>
              A prateleira ({estado.shelf_present ? "index.yaml vazio" : "ainda não existe neste repo"}) é
              criada pelo primeiro tick. Rode a descoberta em dry-run para ver o resumo sem escrever nada.
            </p>
            <button className="btn-refresh red-plate" onClick={() => void iniciarRefresh()} disabled={tickRodando}>
              Run discovery dry-run
            </button>
          </section>
        )}

        {estado && estado.campaigns.length > 0 && visiveis.length === 0 && (
          <p className="dim-texto">Nenhuma campanha para “{termo}” nesta prateleira. Limpe o termo para ver todas.</p>
        )}

        {resumoLista.total > 0 && (
          <section className="faixa-resumo" aria-label="Resumo da lista visível">
            <span>
              <b>{resumoLista.total}</b> visíveis · <b>{resumoLista.candidatas}</b> candidatas
            </span>
            <span>CPM médio <b>{resumoLista.cpmMedioCents === null ? "—" : `${resumoLista.cpmMedioCents}¢`}</b></span>
            <span>Restante total <b>{dinheiro(resumoLista.restanteTotalCents)}</b></span>
            <span>Participantes <b>{resumoLista.participantes.toLocaleString("en-US")}</b></span>
            <span className={resumoLista.stale > 0 ? "faixa-stale" : undefined}>
              <b>{resumoLista.stale}</b> stale
            </span>
          </section>
        )}

        <div className="lista" aria-label="Campanhas na prateleira">
          {visiveis.map((c) => (
            <article className="linha" key={c.external_id}>
              <div className="capa-box">
                {c.cover_data_uri ? (
                  <img className="capa" src={c.cover_data_uri} alt="" />
                ) : (
                  <span className="capa-vazia" aria-hidden>
                    <span className="capa-monograma">{monogramaDe(c)}</span>
                    <span className="capa-nome">{c.agency || c.title || c.external_id}</span>
                  </span>
                )}
              </div>
              <div className="linha-meio">
                <div className="linha-titulo">
                  <strong>{c.title || c.external_id}</strong>
                  <span className="selo selo-status">{c.status || "—"}</span>
                  <span className={`selo selo-dec ${c.decision}`}>{c.decision}</span>
                  {c.stale && (
                    <span className="selo selo-stale" title={`stale: sem coleta OK há ${idadeDe(c.last_ok_at)} (limite stale_after_hours=${estado?.config.stale_after_hours}h)`}>
                      ⚠ stale · {idadeDe(c.last_ok_at)}
                    </span>
                  )}
                  {c.grouped && (
                    <span className="selo selo-grupo" title="números do grupo — ver detalhe">grupo</span>
                  )}
                </div>
                <div className="meta dim-texto">
                  {[c.agency, c.category].filter(Boolean).join(" · ") || "—"}
                  {" · "}{idadeDe(c.last_ok_at)}
                </div>
                {c.grouped ? (
                  <p className="grupo">números do grupo — ver detalhe</p>
                ) : (
                  <div className="progresso-row">
                    <span className="barra" role="img" aria-label={`progresso ${c.budget_progress_bps === null ? "desconhecido" : `${(c.budget_progress_bps / 100).toFixed(1)}%`}`}>
                      <i style={{ width: `${Math.min(100, Math.max(0, (c.budget_progress_bps ?? 0) / 100))}%` }} />
                    </span>
                    <span className="progresso-pct">
                      {c.budget_progress_bps === null ? "—" : `${(c.budget_progress_bps / 100).toLocaleString("pt-BR")}%`}
                    </span>
                    <span className="progresso-restante">
                      restante <b>{dinheiro(c.budget_remaining_cents)}</b>
                    </span>
                    <span className="participantes"><Ico d={ICO.pessoas} size={14} /> {c.participants}</span>
                  </div>
                )}
                <div className="acoes">
                  <button
                    className="acao"
                    disabled={decidindoId !== null}
                    onClick={() => void decidir(c, "aprovar")}
                    title="Grava aprovada via clippia scraper decide (idempotente)"
                  >
                    {decidindoId === c.external_id ? "Aprovando…" : "Approve campaign"}
                  </button>
                  <button
                    className="acao"
                    disabled={decidindoId !== null}
                    onClick={() => setConfirmandoRejeicao(c)}
                    title="Pede confirmação e grava rejeitada via clippia scraper decide"
                  >
                    Reject campaign
                  </button>
                  <button className="acao" onClick={() => void abrirBrief(c)} title="Lê brief.txt da pasta da campanha">Brief</button>
                  <button className="acao" onClick={() => void abrirPasta(c)} title="Abre a pasta da campanha no Explorer">Open folder</button>
                  <button className="acao" disabled title="F11 pendente">Promote 🔒</button>
                </div>
              </div>
              <aside className="trilho-stats" aria-label="Estatísticas da campanha">
                <div className="stat">
                  <span className="stat-label">CPM máx</span>
                  <strong className="stat-valor">
                    {c.grouped || c.cpm_max_cents === null ? "—" : `${c.cpm_max_cents}¢`}
                  </strong>
                </div>
                <div className="stat">
                  <span className="stat-label">Restante</span>
                  <b>{c.grouped ? "—" : dinheiro(c.budget_remaining_cents)}</b>
                </div>
                <div className="stat">
                  <span className="stat-label">
                    <Ico d={ICO.pessoas} size={13} /> Participantes
                  </span>
                  <b>{c.grouped ? "—" : c.participants.toLocaleString("en-US")}</b>
                </div>
              </aside>
            </article>
          ))}
        </div>

      </main>

      {detalheRel && (
        <TelaDetalheCampanha
          detalhe={detalhe}
          carregando={detalheCarregando}
          erro={detalheErro}
          erroAcao={detalheAcaoErro}
          aoVoltar={voltarParaCampanhas}
          aoAbrirItem={(alvo, sub) => void abrirItemCampanha(alvo, sub)}
        />
      )}

      <TelaSettings ativo={tela === "settings"} aoSalvarNaListagem={recarregar} />

      {fase.tipo === "confirmando" && resumoModal && (
        <div className="overlay" role="dialog" aria-modal="true" aria-label="Confirmar tick">
          <div className="modal">
            <h2>Resumo do dry-run</h2>
            <p>Contadores do <code>tick --dry-run</code> (zero escrita):</p>
            <p className="modal-resumo">{resumoModal.texto}</p>
            {resumoModal.nomeado && (
              <p className="estado-erro-inline">
                <strong>{resumoModal.nomeado.codigo}</strong> — {resumoModal.nomeado.acao}
              </p>
            )}
            <pre className="modal-saida">{fase.resumo.output}</pre>
            <div className="modal-acoes">
              <button className="btn-ghost" onClick={() => setFase({ tipo: "ociosa" })}>Cancelar</button>
              <button className="btn-refresh red-plate" onClick={() => void confirmarTickReal()}>Confirmar tick real</button>
            </div>
          </div>
        </div>
      )}

      {fase.tipo === "erro" && erroFase && (
        <div className="overlay" role="alertdialog" aria-label="Erro no dry-run">
          <div className="modal">
            <h2>{erroFase.codigo}</h2>
            <p>{erroFase.acao}</p>
            <pre className="modal-saida">{fase.mensagem}</pre>
            <div className="modal-acoes">
              <button className="btn-refresh red-plate" onClick={() => setFase({ tipo: "ociosa" })}>Entendi</button>
            </div>
          </div>
        </div>
      )}

      {fase.tipo === "fim" && (
        <div className="overlay" role="dialog" aria-label="Resultado do tick">
          <div className="modal">
            <h2>{erroFim ? erroFim.codigo : "Tick concluído"}</h2>
            <p>{erroFim ? erroFim.acao : `Resumo: ${resumoDoTick(fase.resumo).texto}`}</p>
            {fase.resumo.output && <pre className="modal-saida">{fase.resumo.output}</pre>}
            <div className="modal-acoes">
              <button className="btn-refresh red-plate" onClick={() => setFase({ tipo: "ociosa" })}>Fechar</button>
            </div>
          </div>
        </div>
      )}

      {confirmandoRejeicao && (
        <div className="overlay" role="alertdialog" aria-modal="true" aria-label="Confirmar rejeição">
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h2>Reject campaign</h2>
            <p>
              Rejeitar <strong>{confirmandoRejeicao.title || confirmandoRejeicao.external_id}</strong>{" "}
              (<code>{confirmandoRejeicao.external_id}</code>)? Isto grava <code>rejeitada</code> em{" "}
              <code>decisao.yaml</code> via <code>clippia scraper decide</code>.
            </p>
            <div className="modal-acoes">
              <button className="btn-ghost" disabled={decidindoId !== null} onClick={() => setConfirmandoRejeicao(null)}>Cancelar</button>
              <button
                className="btn-refresh red-plate"
                disabled={decidindoId !== null}
                onClick={() => void decidir(confirmandoRejeicao, "rejeitar")}
              >
                {decidindoId === confirmandoRejeicao.external_id ? "Rejeitando…" : "Confirmar rejeição"}
              </button>
            </div>
          </div>
        </div>
      )}

      {briefCampanha && (
        <div className="overlay overlay-direita" role="dialog" aria-modal="true" aria-label="Brief da campanha" onClick={() => setBriefCampanha(null)}>
          <aside className="drawer" onClick={(e) => e.stopPropagation()}>
            <div className="drawer-topo">
              <div>
                <h2>Brief</h2>
                <p className="drawer-sub">
                  {briefCampanha.title || briefCampanha.external_id} · <code>{briefCampanha.external_id}</code>
                </p>
              </div>
              <button className="iconbtn" onClick={() => setBriefCampanha(null)} title="Fechar (Esc)" aria-label="Fechar drawer do brief">✕</button>
            </div>
            {briefErro ? (
              <p className="drawer-vazio" role="alert">
                <strong>{acaoPorErro(briefErro).codigo}</strong>
                <br />
                {acaoPorErro(briefErro).acao}
                <br />
                <code>{briefErro}</code>
              </p>
            ) : !briefDados ? (
              <p className="drawer-vazio">Lendo brief.txt…</p>
            ) : (
              <>
                {briefDados.bloqueado_ate_entrar && (
                  <p className="drawer-bloqueado">bloqueado até entrar</p>
                )}
                {briefDados.truncado && (
                  <p className="estado-erro-inline">
                    <strong>brief_truncado</strong> — {acaoPorErro("brief_truncado").acao}
                  </p>
                )}
                {briefDados.presente ? (
                  <pre className="drawer-pre">{briefDados.texto}</pre>
                ) : (
                  <p className="drawer-vazio">
                    <strong>{briefDados.codigo ?? "brief_ausente"}</strong>
                    <br />
                    {acaoPorErro("brief_ausente").acao}
                  </p>
                )}
              </>
            )}
          </aside>
        </div>
      )}

      {decidindoId && <div className="toast" role="status">Gravando decisão via clippia scraper decide…</div>}
      {fase.tipo === "dryrun_rodando" && <div className="toast" role="status">Rodando dry-run…</div>}
      {fase.tipo === "rodando" && <div className="toast" role="status">Tick em execução — atualizando de runs/*.json…</div>}
    </div>
  );
}
