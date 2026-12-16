---
name: clippia
description: Use when any Clippia command in this repo is needed — transcrever podcast/Whisper, achar momentos (swarm/find), montar/renderizar clipes C##/Shorts, pré-voo, clip-score, assets/B-roll, receitas YAML/camadas, postar via Postiz/swarm post, cadastrar no Content Rewards em 30 min, ou reter/promover versões de clipe.
---

# clippia

Referência operacional da ferramenta `clippia` (instalada no PATH, editável apontando para a raiz). Mapa completo de comandos e detalhes de pré-voo/Content Rewards: leia `referencias/comandos.md` neste diretório (divulgação progressiva — esta skill é a rota rápida).

## Regra de ouro

```
Errado: py -3.12 -I -X utf8 app/run.py transcribe --campaign shannon-briggs
Certo:  clippia transcribe --campaign shannon-briggs
```

`app/run.py` é só o arquivo interno do entry point. Se você escreveu `py -3.12` numa chamada, **pare e reescreva com `clippia`** — a forma longa custa tokens e ensina o próximo agente a repetir o erro.

- `clippia --help` (índice) · `clippia <comando> --help` (flags — use antes de chutar, nunca abra o `.py` para adivinhar) · `clippia --version` · `clippia test`
- `--compact`/`--json` valem antes ou depois do comando (ver "Como ler a saída").

## Rota rápida por tarefa

Use `--campaign <sufixo>` (ex.: `shannon-briggs`, `financial-audit`, `puffco`). Com 2+ lives na campanha, `--episode` é obrigatório.

| Objetivo | Comando |
|---|---|
| **Fluxo inteiro (comece aqui)** | `clippia workflow status --campaign <c> [--episode <e>]` → `workflow run [--until FASE]` (para na fase manual) · `workflow phase <nome>` · `workflow make --ids m001,m002 [--render]` |
| Transcrever / unidades | `clippia transcribe --campaign <c>` · `clippia units --campaign <c>` · `clippia words INI FIM --campaign <c>` |
| Achar momentos | `clippia swarm run --campaign <c> [--episode <id>\|all]` · `clippia swarm metrics` (gera `documentos/moments.md`, só nota) · `clippia find --method heuristic --campaign <c> --episode <ep> --top 10` |
| Montar clipe C## | `clippia clip --campaign <c> --id C## --name "..." (--units uA-uB \| --moment m### --run <id> \| --segs a-b,c-d) --hook "L1\|L2" --title "..." --recipe <receita>` — `--id` aceita `005`/`5` e normaliza para `C005` |
| Produção em massa declarativa | `clippia swarm make --campaign <c> --ids m001,m002 [--render] [--no-camera]` (receita `simple-plus` + `broll.md`; falha em qualquer id = exit≠0; ids reutilizam estado já gravado) |
| Pré-voo | mesmo `clip`/`render` com `--preflight-only` **antes** de renderizar — persiste o spec em `_fontes/<v>/clip.json` sem renderizar; leia `cortes/C##/_fontes/<v>/preflight.md` (legado: flat `_fontes/preflight.md`) |
| Render + score | `clippia render --campaign <c> --spec <clip.json> --recipe <receita> [--version a]` → `clippia clip-score --campaign <c> --clip C## [--all]` (conferir frames do MP4 final) |
| Emendas | `clippia seams --campaign <c> --clip C##` |
| Assets / B-roll | `clippia assets-scan/check/find/fetch/describe/migrate-schema` · `assets-catalog build\|check\|export\|migrate` · `clippia download-asset --campaign <c> --clip C## --url <link> --start <s> --dur <s> --note "o que aparece"` → referenciar no spec como `asset:<sha12>` |
| Postar | `clippia swarm post --campaign <c> --clip C##` (grava `_fontes/post.yaml` origem `ia`, contrato `post/1`) → `clippia post-send --campaign <c> --clip C## --confirm\|--draft [--versions youtube=n,tiktok=o] [--when +0m]` (`--when +0m` = imediato; público por padrão, `--private` só YouTube; sem `--confirm` é dry-run) |
| Postagem do clipe (fonte única) | `clippia post-build --campaign <c> [--clip C## \| --all] [--refresh]` → gera/atualiza `cortes/C##/_fontes/post.yaml` (fonte; edite este) + `cortes/C##/post.md` **derivado** (nunca edite o `.md`; `--refresh` só re-semeia origem `render` stale, nunca `ia`/`usuario`) · `clippia post-check --campaign <c> [--clip C## \| --all]` (só leitura: confere `post.yaml` + `post.md` derivado contra política e spec vigente; ERRO ⇒ exit≠0) · `clippia post-seo ...` **DEPRECADO**: alias de `post-build` (imprime o aviso e delega; **não grava mais `seo.md`**). O render também grava o `post.yaml` via `post_io.ensure` (só cria, nunca sobrescreve) |
| Content Rewards pós-envio | ver abaixo |

### Content Rewards — dentro da janela de 30 min do envio

Deadline = envio gravado + 30 min (`dados.deadline`/`deadline_local` no `--json`). É parte do envio, não um "depois eu cadastro":

1. `clippia --json contentrewards-links --campaign <c> --clip C## [--wait 180\|0] [--tiktok-url <url>] [--dry-run]` (somente leitura; alias `contentrewards`; exit≠0 = pendente, links parciais em `dados.links`).
2. Submeter: mesmo comando com `--submit` (API dentro da página logada, perfil Edge `.clippia/edge-cr-profile`; comprovantes em `dados.submissoes`). Sem login: `--login` uma única vez (usuário entra no navegador; código/2FA é dele) — sem login o `--submit` sai ≠0 com `login_necessario` e não tenta POST. `--dry-run` só imprime os POSTs.
3. Fallback: entregue os `dados.links` prontos + `deadline_local` exato para o usuário colar em <1 min, e reporte como pendente — nunca diga que cadastrou sem comprovante.

Detalhe completo (dedupe, TikTok manual, UUID da campanha): `referencias/comandos.md`.

### Receitas YAML e camadas

Receitas vivem em `app/factories/edit/recipes/<categoria>/<nome>/recipe.yaml`; nomes antigos continuam valendo via alias de leitura com aviso de deprecação (`podcasts/simple-plus`→`podcasts/cheio/limpa`, `podcasts/dark-motivation`→`podcasts/janela-escura`, `podcasts/elegant`→`podcasts/janela-elegante`, `podcasts/split`→`podcasts/dividido`, `gaming/split-uefn`→`gaming/gameplay`, etc. — lista em `app/core/naming.py:RECIPE_ALIASES`; prefira o nome novo). Sem receita padrão obrigatória: a receita vem da campanha/decisão do usuário.

Pilha ordenada do grafo (não é plugin livre):

- **Vídeo:** concat → layout → broll fit → grade → moldura → cortina → marca → texto/captions (separados: hook/cartões são camada de texto própria, marca d'água/legenda ficam limpas por último).
- **Áudio (pilha separada):** sfx → música com ducking → **loudnorm por último** (entrega; sem `audio.loudnorm` na receita a cadeia pula o filtro e o clipe sai ~-24 LUFS).

Regras de camada que já custaram retrabalho (detalhe em `referencias/comandos.md`):

- `hook.case` (ponto único `captions.build_ass`): default `asis` = texto do spec como autorado; `upper` só se a receita declarar. Autore o hook em sentence case **prometendo o payoff do final** (hook→setup→tension→payoff) — retenção morre nos 2 primeiros segundos; sem palavra em comum com o `payoff`, o pré-voo avisa `hook_sem_payoff`.
- Dark (`podcasts/janela-escura`, ex-`dark-motivation`): monte com o mesmo `clippia clip ... --recipe podcasts/janela-escura` (B-roll via `download-asset` acima, referenciado como `asset:<sha12>`); `broll.cada_s=17`, broll em modo `fit` dentro da janela 4:5 (sem crop lateral), grade por cima do conteúdo, moldura e cortina por cima do compósito; `dead_air` encolhe silêncios >0,45 s para 0,25 s quando a receita liga a chave.
- Câmera/tracking: bloco wide com 2+ rostos usa `spec.cameras` (`[de, ate, cx]` da origem, cx medido no frame) ou o `default_cx` central; `tracking_sem_rosto_ok` só libera o crop central — conferir os frames. Sem refs de câmera, `swarm make --no-camera` grava a decisão no spec em vez de explodir no render.

### Retenção de versões

- Só a versão **promovida** fica visível na raiz do clipe; ao promover outra, a anterior sai da raiz para `.clippia/cache/mp4/<sha1>.mp4` (dedupe por sha1, registrado como `previous_mp4_cache` no `saida.json` da promovente).
- Efêmeros de render (track, filtro, loudnorm) em `.clippia/cache/render/<clipe>/<v>/` com TTL de 14 dias (`settings/paths.yaml: retencao.cache_render_dias`); duráveis (`saida.json`, `clip.json`, `preflight.md`, MP4 da versão) em `_fontes/<v>/`.
- Nada de apagar/mover legado em `cortes/` automaticamente: promoção move por sha para o cache; exclusão só com confirmação do usuário.

## Como ler a saída

1. Comece com `clippia --compact ...` ou `clippia --json ...`. Só abra o log completo se o resumo for insuficiente.
2. Em `--json`, leia `dados` antes de `resumo` (campos reais: `mp4`, `dur_s`, `momentos`, `unidades`, `fases`...). O objeto traz `comando`, `status`, `linhas`, `resumo`, `log`, `log_jsonl`.
3. **Exit code não é veredito de pré-voo:** `--preflight-only` sai 0 mesmo com ERROs — o veredito está em `_fontes/<v>/preflight.md` (ou no `resumo` do `--json`). Exceção: `swarm make` sai ≠0 quando um id falha (`reprovado_no_preflight` continua exit 0).
4. Logger: único log rolante `.cache/clippia/ultimas-1000.log` (UTF-8 com BOM, últimas 1000 linhas) + `.jsonl` por comando (`.cache/clippia/<comando>-<timestamp>.jsonl`, eventos `STEP/INFO/WARN/ERROR/ARQUIVO/METRICA/FIM`, segredos mascarados). Leia o `.jsonl` para saber **o que** o comando fez.
5. Para inspecionar um clipe: `clippia words`/`clip-score`, não despejar a transcrição inteira. Nunca ecoar `.env`/chaves.

6. Frame/conferência visual e limites do pré-voo: manual 23 §§3–4 e Apêndice B.
## Erros comuns (sintoma → correção)

| Sintoma | Correção |
|---|---|
| Escrevi `py -3.12 ... app/run.py` | Pare e reescreva com `clippia <comando>` (regra de ouro acima). |
| "Exit 0 / `status: ok`, então funcionou" — mas a pasta está vazia ou o pré-voo reprovou | `--preflight-only` sai 0 com ERRO: leia `_fontes/<v>/preflight.md` e os `dados`. Em `swarm make`, confira exit≠0 por id e se o spec/MP4 existe antes de confiar. |
| Editei o JSON do spec na mão (copiei entre receitas, montei `fases` no script) | Use o comando declarativo: `clippia clip ... --segs/--units/--moment` ou `swarm make --ids` — eles montam o spec e persistem via `--preflight-only`. `--id 005` já normaliza sozinho. |
| "Posto agora, cadastro no Content Rewards depois" | Os 30 min são parte do envio: rode `contentrewards-links --submit` (ou entregue os links prontos) antes do deadline — ver seção acima. |
| Refs de câmera ausentes explodindo no meio do render | Declare em vez de improvisar: `swarm make --no-camera` grava a decisão, ou ponha `spec.cameras` com cx medido no frame. |
| "Apago as versões antigas para limpar" | Promoção já move a rebaixada para `.clippia/cache/mp4/<sha>`; legado em `cortes/` nunca é apagado/movido automaticamente — peça confirmação. |
| Hook todo em caixa alta por hábito, sem payoff | `hook.case` default é `asis`: autore em sentence case prometendo o payoff do final (sem palavra comum → AVISO `hook_sem_payoff`). |

## Regras duras

Valem `AGENTS.md` (raiz do repo) e `documentos/REGRAS.md` + `documentos/fontes.yaml` da campanha em foco — esta skill não duplica o que eles mandam. Essencial:

- Saídas travadas em `settings/*.yaml` (`C:\Users\mathe\Videos\Cortes\<tipo>\<influenciador>\<campanha>\`): nenhuma flag de CLI muda output; caminho absoluto/`..` em `--campaign` é erro.
- `bruto/` (e legado `raw/`) e `.llc`: somente leitura. `.clippia/` é estado interno: não editar à mão; apagar só com confirmação.
- Sem vídeo/imagem/voz gerados por IA, sem imagem negativa/enganosa do convidado, texto de tela em inglês. Regras de marca/hashtags/logo/câmera são por campanha — não herdar de outra.
- Nunca sobrescrever versão entregue: crie `-a`, `-b`, ... A IA nunca roda `clip-review` nem `gatilhos-approve` — só o usuário.
- ERRO de pré-voo bloqueia render/postagem; `--ignore-preflight` só com decisão explícita registrada. Rascunho de IA exige pré-voo (`/clip-preflight`) e OK do usuário antes de renderizar.

## Resposta esperada

Reporte: comando `clippia ...` usado, caminhos gerados, o que falhou e o que ficou pendente. Se uma sugestão sua envolver `py -3.12 ... app/run.py`, converta antes de enviar.
