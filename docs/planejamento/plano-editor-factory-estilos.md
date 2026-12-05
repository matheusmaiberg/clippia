# Editor HyperFrames + elementos em factory pattern — plano em 10 fases

**Data:** 2026-12-01
**Objetivo:** ter o editor web do HyperFrames (Studio) como superfície de edição, com os elementos visuais reutilizáveis em padrão de fábrica, sem pagar duas vezes pelo mesmo desenho e permitindo trocar cor/texto sem mexer no código.

## Premissas (confirmadas no código)

- Já existem elementos puros em `app/factories/motion/elements.py` (`item -> (html, js)`, determinísticos, sem estado).
- Já existe um adapter: `catalog/_papel.py:piece()` converte elemento em peça da placa de interlúdio.
- Já existe um registry/factory: `interludes.CATALOG[t]["build"]` e os tipos declarativos `catalog_ai/*.json` (`interlude-template/1`).
- Já existe stylepack versionado: `styles/papel-meio-tom/style.json` (`stylepack/1`, com paleta, tipografia, movimento, zonas e licenças) — hoje **documentação**, não fonte da verdade do builder.
- O projeto gerado em `.cache/hf/<clipe>-<receita>/` é descartável: `write_project()` reescreve o `index.html` e `cache_key()` invalida o render. Editar ali não persiste.

## Decisão de arquitetura

Três camadas, com fontes da verdade distintas:

| Camada | Onde | Papel | Versionar |
| --- | --- | --- | --- |
| Definições | `app/factories/motion/` — `elements.py`, `catalog/`, `styles/<slug>/style.json`, `catalog_ai/` | O reutilizável; o que não se quer pagar de novo | **Sim** |
| Instância | `content/<tipo>/<marca>/campanhas/<campanha>/...` — spec com `style_id`, `tema`, `params`, `overrides` | Dados do clipe/campanha | Não (local, gitignored) |
| Build | `.cache/hf/<clipe>-<receita>/` — projeto que o Studio abre | Descartável, regenerado pela fábrica | Não |

Regra: **versionar a receita, nunca o render.** O HTML gerado não é fonte da verdade.

## Estado de execução

- **Fase 1 — CONCLUÍDA (2026-12-01).** Paleta lida de `styles/papel-meio-tom/style.json`, cinco variáveis declaradas em `data-composition-variables` e usadas como `var(--cor-*)`. 149 testes passam; `hyperframes check --json` do projeto de prova: `ok=true`, 0 erros de lint/layout/runtime, contraste 8/8. Prova em `.cache/hf/style-proof-fase1`, Studio na porta 3017. Rótulos com fita receberam `data-layout-allow-occlusion` (colagem intencional). A prova também recebeu um `<video>` com 3 s do episódio (`assets/base.mp4`, recortado do bruto) para ver o overlay sobre a mídia; a placa de papel é opaca durante o interlúdio (0,5–2,5 s), então o vídeo aparece fora dessa janela.
- **Fases 2-10 — pendentes.** A Fase 4b (texto atrás da pessoa) foi registrada abaixo, ainda não executada.

## Abrir cortes existentes (2026-12-01)

- Cortes que **já têm projeto HyperFrames** em `.cache/hf/<C##>-<receita>/` (C03, C10, C24, C25, C26...) abrem direto no Studio. Para ver com mídia, basta injetar um `<video>` na camada 0 com o trecho do bruto a partir de `segments[0][0]` do `clip.json` (C03: 2331,405 s, 35 s, vertical 1080×1920).
- Cortes **sem projeto HyperFrames** (ex.: C01, receitas `standard`/`split` puras) não têm camadas editáveis: só abrem como playback (MP4 renderizado como `<video>`), até a Fase 2/7 gerar o projeto da receita com texto/cartões como camadas.
- A placa de papel dos interlúdios é opaca: durante a janela do interlúdio o vídeo fica encoberto por design (receita exige `podcast_visible_min: 0.60`).
- Portas em uso: 3002 (C26), 3017 (prova da Fase 1), 3018 (C03 com mídia), 3019 (C01 playback).

## Fases

### Fase 1 — Paleta como fonte da verdade + CSS vars *(executar agora)*
- **Objetivo:** `style.json.paleta` passa a comandar as cores; o HTML gerado declara `data-composition-variables` e usa `var(--cor-*)`.
- **Entrega:** `motion/styles.py`; `elements.py` e `_papel.py` lendo o stylepack; `interludes.build_html()` declarando variáveis; teste em `app/tests/test_motion_styles.py`.
- **Verificação:** prova no Studio — trocar `--cor-acento` altera o clipe sem editar Python; `check` sem erros; HTML dos tipos antigos inalterado quando não há papel.
- **Risco:** `var()` em atributos SVG de apresentação; mitigado com fallback `var(--cor-x,#hex)` e conversão apenas onde é CSS.

### Fase 2 — Fábrica de projetos
- **Objetivo:** uma API única `motion.factory.create(style_id, tema, params, superficie) -> Projeto`.
- **Entrega:** `app/factories/motion/factory.py` com registry; comando `motion-build` em `app/run.py` (factory existente, sem script solto).
- **Verificação:** mesmo input gera HTML byte-idêntico duas vezes; projeto abre no Studio sem `check` error.

### Fase 3 — Temas/presets
- **Objetivo:** vários temas por stylepack, com herança (`base` + override) e validação.
- **Entrega:** `styles/<slug>/temas/*.json`; validador de contraste, nomes de cor e chaves obrigatórias.
- **Verificação:** trocar só o tema muda a paleta declarada; tema inválido falha antes do render.

### Fase 4 — Adaptadores por superfície
- **Objetivo:** o mesmo elemento virar peça de placa (interlúdio), cena do `advanced-papel` ou cartão, sem duplicar desenho.
- **Entrega:** `motion/adapters/{overlay,advanced,card}.py`; `_papel.py` passa a ser um dos adaptadores.
- **Verificação:** golden dos três adaptadores a partir do mesmo `item`.

### Fase 4b — Texto atrás da pessoa (`text-behind-subject`) *(registrada em 2026-12-01, não executada)*
- **Objetivo:** legenda/card passar atrás da cabeça do falante, com a máscara acompanhando o movimento.
- **Como:** empilhar três camadas no HyperFrames — z=0 vídeo do corte, z=1 legenda como camada HF, z=2 cutout do falante com alfa (`hyperframes remove-background`, `u2net_human_seg` Apache-2.0, local). A alternativa sem modelo é desenhar uma silhueta interpolando o `face_box` de `cameras.json` com `clip-path`/`mask-image` — determinística, estilo papel, mas não reproduz o cabelo.
- **Entrega:** receita nova `podcasts/standard-text-behind` (a legenda da `standard` hoje é ASS queimado no MP4 e precisa virar camada no HyperFrames); adaptável também ao `split`. Cutout fica em `.cache/`, nunca versionado.
- **Verificação:** `hyperframes check --json` sem `text_occluded` (o check mede cobertura por palavra: ≥80% de uma palavra, ou duas vizinhas meio cobertas, é ERRO); alinhamento conferido por `snapshot`; `/clip-preflight` obrigatório antes de renderizar.
- **Regras do padrão (documentadas no HyperFrames):**
  1. Cutout dentro de um `<div>` sem `data-*`; animar a opacidade do wrapper, nunca a do `<video>` (o motor força `opacity:1` em clips ativos).
  2. Base e cutout com `data-start="0"` e `data-media-start="0"` — montar o cutout depois introduz 1 frame de desalinhamento.
  3. Sobre o próprio vídeo-fonte usar `--quality best`; `fast` produz halo de cor.
  4. `--background-output plate.webm` só se algo ficar **entre** fundo e pessoa; para legenda atrás da cabeça, `subject.webm` basta.
- **Custo/ambiente:** `--info` nesta máquina reporta só CPU, ~1,5 GB de pico e pesos ainda não baixados (1ª execução baixa). Medir com trecho de 3-5 s antes de escalar para 35 s.
- **Regra da campanha:** segmentação recorta o quadro real, não gera imagem; a decisão de publicar continua com o usuário/Reach.
- **Risco:** tempo de inferência em CPU; o `speed: 1.15` da receita `standard` precisa ser aplicado ao vídeo e ao cutout **juntos, no mesmo wrapper**, para não dessincronizar.

### Fase 5 — Texto e mídia editáveis
- **Objetivo:** textos e imagens trocáveis pelo painel do Studio (`data-var-text`, `data-var-src`).
- **Entrega:** builders passam a declarar variáveis de texto/src; nomes estáveis por elemento.
- **Verificação:** trocar texto no Studio não muda timing nem posição.

### Fase 6 — Ponte de volta (overrides)
- **Objetivo:** a edição feita no Studio sobreviver à regeneração.
- **Entrega:** leitura de `preview --context --json --context-fields selection` pelo agente **ou** `overrides.json` da instância aplicado pelo factory antes de `build_html`.
- **Verificação:** editar cor no Studio → salvar override → regenerar → cor permanece.

### Fase 7 — Separar projeto-fonte do build
- **Objetivo:** projeto-fonte persistente fora de `.cache/`; `.cache/hf/` vira só saída.
- **Entrega:** comando `motion edit --campanha C --clip C##` que materializa o projeto e abre o preview na porta estável.
- **Verificação:** apagar `.cache/hf/` e regenerar não perde nada do que foi editado na camada de instância.

### Fase 8 — Catálogo declarativo como fonte
- **Objetivo:** tipos do catálogo definidos como dados (`catalog_ai/*.json`), não código escrito à mão, para um tipo novo não custar tokens de implementação.
- **Entrega:** migração gradual dos tipos v2 para templates declarativos; `lint`/`probe_js`/`proof` já existentes continuam valendo.
- **Verificação:** tipo novo = um JSON + validação; nenhuma edição em `elements.py`.

### Fase 9 — Contrato, golden e CI
- **Objetivo:** travar determinismo e impedir regressão visual.
- **Entrega:** testes de diff de HTML, `hyperframes check --json`, `snapshot --review`, `REVIEW.md`; `clip-score` nos clipes gerados.
- **Verificação:** suite passa com `py -3.12 -I -m unittest` e `graphify update .` após mudanças.

### Fase 10 — Pronto para SaaS
- **Objetivo:** servir projetos a terceiros sem reimplementar e sem uso de LLM no caminho comum.
- **Entrega:** API `style+tema+params -> projeto/render`; multitenancy de instâncias; troca das fontes do Windows por fontes OFL (pendência já registrada no `style.json`); política de mídia/licença e medição de custo.
- **Verificação:** novo cliente gera clipe com zero chamadas de modelo; nenhum asset local com licença restrita entra no build.

## Fora de escopo
- Não versionar `.cache/`, mídia de campanha, sprites nem fontes do Windows.
- Não alterar a skill HyperFrames; ela é o contrato de uso do CLI, não a arquitetura do projeto. Documentar nela só se outro agente precisar seguir o fluxo.
- Não gerar imagem/vídeo/voz por IA (regra comum das campanhas).
