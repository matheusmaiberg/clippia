# PRD — B-roll: seleção de momentos, teto de 2 s, entrada suave e trava a cada 15 s

Status: proposta (elicitação, nada implementado). Campanha de teste: `david-benavidez` (Reach Double Coverage x David Benavidez), receita `podcasts/simple/plus`.
Artefato analisado: `app/factories/edit/graph.py::_broll_layer`, `render.py::resolve_extras`, `preflight.py::broll_findings`, `helpers.py` (pré-voo), `schemas/clip-1.schema.json` e `recipe-1.schema.json`, receita `podcasts/simple/plus`, specs de C01 (`_fontes/simple-plus-n.clip.json`) e C02 (`_fontes/simple-plus-a.clip.json`), `people.py` + `content/assets/imagens/pessoas/_pessoas.json`, `transcricao/benavidez.json`.

Objetivo, em ordem: (1) achar onde cabe B-roll (pessoa citada, evento citado) de forma determinística; (2) teto de 2 s; (3) entrada mais suave sem encurtar; (4) trava de 1 B-roll a cada 15 s que bloqueia e ensina a IA a resolver; (5) riscos.

Métodos aplicados: **Red Team vs Blue Team** (sobre a trava atual e o render), **Pre-mortem / Hindsight** ("a trava entrou e os clipes saíram piores"), **Tree of Thoughts** (algoritmo de seleção e combinação de easing), **Stakeholder Round Table** (clipper, espectador frio, Reach, agente IA) e **Challenge / YAGNI** (corte de escopo). Protótipo do algoritmo e testes de ffmpeg rodados no scratchpad; nada escrito em `app/`, `bruto/` ou `Cortes/`.

---

## 1. Problemas

| # | Problema | Origem (método) | Status | Evidência | Impacto | Esforço |
|---|---|---|---|---|---|---|
| P1 | Não existe seleção de momento de B-roll: quem escreve o spec chuta `start`. O único B-roll real (C01) entra **0,47 s depois** de "Henry" (3,93 s) e 0,15 s depois de "Cejudo" (4,25 s): `start: 4.4`. | Round Table (espectador) | verificado | `C01/_fontes/simple-plus-n.clip.json` `broll[0].start=4.4`; palavras em tempo final | Alto | M |
| P2 | A trava conta B-rolls, não mede a distribuição. `n >= ceil(dur/15)` passa com 4 B-rolls amontoados nos primeiros 15 s de um clipe de 50 s. | Red Team | verificado | `preflight.py:455` só compara `n < want` | Alto | P |
| P3 | Abaixo da densidade é só AVISO: só `n == 0` bloqueia. C01 (27,1 s, 1 B-roll em 4,4–6,4) tem 20,7 s sem B-roll no fim e passa com aviso. | Red Team | verificado | `preflight.py:457` nível `AVISO`; `27.09 - 6.4 = 20.69` | Alto | P |
| P4 | Sem teto de duração: nada impede um B-roll de 8 s. `resolve_extras` só checa `0 <= start < end <= final_dur` e sobreposição. | Red Team | verificado | `render.py:541-542, 555-557` | Médio | P |
| P5 | Nada impede B-roll em cima do gancho (texto de tela 0,1–3,0 s) nem da emenda. | Red Team | verificado | nenhuma checagem de `start` contra `hook` ou contra o fim de cada trecho | Médio | P |
| P6 | Entrada em 0,12 s a 30 fps = 3 quadros visíveis com saltos de ~500 px por quadro (ease-out quadrático, sem blur, sem alfa): lê como "pulo", não como deslize. | Tree of Thoughts | verificado | teste lavfi: posições x = 563, 213, 30 px nos quadros 1–3 (`old_tile.png`) | Médio | P |
| P7 | O início do B-roll não está no grid de quadros: `s` = 4.4 cai entre quadros, então o 1º quadro do deslize pode ser p≈0,03 (quase invisível) ou p≈0,3 (pula metade). O mesmo `in_s` dá animações diferentes por clipe. | Tree of Thoughts | verificado | expressão `clip((t-s)/T)` com `s` livre; `fps=30` | Baixo | P |
| P8 | A mensagem de ERRO não ensina a resolver: diz "adicione ao menos 1 em `broll`", sem dizer onde, qual vídeo, como achar `src_start`. Não existe `broll-moments` nem `broll-fetch`; `assets-fetch` só baixa imagens do Wikimedia. | Round Table (agente IA) | verificado | `preflight.py:454`; `assets/factory.json` comandos | Alto | M |
| P9 | `--ignore-preflight` pula a trava de B-roll junto com os outros ERROs. Um agente com pressa contorna. | Pre-mortem | verificado | `helpers.py:108` | Médio | P |
| P10 | Registro de pessoas não tem ninguém do C02: nem `Jose Benavidez` (pai), `Jose Benavidez Jr.` (irmão), nem **Canelo** (citado aos 1,2 s do episódio). Seleção só por registro perderia o melhor momento de pessoa do C02. | Round Table (clipper) | verificado | `_pessoas.json` tem 14 ids, nenhum desses | Alto | P |
| P11 | Apelidos de 1 token no registro (`jake`, `logan`, `ali`, `fury`, `joshua`, `rampage`, `tyson`) geram falso positivo ("fury" como palavra comum, outro "Jake"). | Red Team | hipótese (registro verificado; falso positivo não observado em C01/C02) | `_pessoas.json` `nomes` | Médio | P |
| P12 | O swoosh (pico em ~0,18 s do arquivo de 0,57 s, `at_s = start - 0,15`) cai exatamente na palavra que o B-roll ilustra quando o B-roll entra 0,1–0,3 s antes dela: o rabo do som pode mascarar o nome. | Pre-mortem | hipótese (tempos medidos; mascaramento não ouvido) | astats do `dragon-studio-simple-whoosh-382724.mp3`; `render.py:553` | Médio | P |
| P13 | Vídeo de luta de terceiros costuma ter marca do canal/emissora (DAZN, Showtime, PBC). Logo de terceiro é proibido pela campanha (`REGRAS.md`: "Logos proibidos, com exceção do logo da Double Coverage"). O recorte 9:16 central tira cantos (mantém só 34–66 % da largura de um 16:9), mas não tira placar/tarja central. | Round Table (Reach) | verificado (regra e geometria) / hipótese (incidência) | `REGRAS.md:23`; `scale ...increase,crop=1080:1920` | Alto | M |
| P14 | O schema do clip proíbe campos extras no item de B-roll (`additionalProperties: false`): não dá para registrar `termo`/`t_palavra` para o pré-voo checar alinhamento sem mudar o schema. | Analyze Flow | verificado | `clip-1.schema.json:226-253` | Baixo | P |
| P15 | B-roll só existe no layout standard; numa receita `split` o `broll` do spec é ignorado com aviso. Se alguém trocar a receita para `split`, a trava não dispara e o B-roll some calado. | Pre-mortem | verificado | `render.py:536-537`; `broll_findings` retorna `[]` sem `broll.enabled` | Baixo | P |
| P16 | Legenda `limpa-1p` fica por cima do B-roll; filmagem clara de ringue/luzes pode derrubar a leitura da legenda. | Round Table (espectador) | hipótese | ordem de camadas em `_broll_layer` docstring | Baixo | P |

---

## 2. Soluções por problema

| # | Solução | Método que originou |
|---|---|---|
| P1 | Algoritmo determinístico de slots (§3) amarrado à palavra: `start = t_palavra - 0,2`, ajustado ao grid de quadros e às zonas proibidas. Novo comando `clippia broll-moments`. | Tree of Thoughts |
| P2, P3 | Trocar contagem por **lacuna máxima**: `max(start₁ - 0, startᵢ₊₁ - endᵢ, dur - end_n) <= 15 s`, senão ERRO `broll_lacuna` com a janela exata sem B-roll. `broll_densidade` deixa de existir (vira caso de `broll_lacuna`). | Red Team |
| P4 | ERRO `broll_longo` no pré-voo quando `end - start > broll.max_s + 0,001` (receita: `max_s: 2.0`). `resolve_extras` repete a checagem com `SystemExit` (defesa para `render` sem pré-voo). Nada de cortar o `end` automaticamente: corte silencioso muda o que o autor pediu. | Red Team + Blue Team |
| P5 | ERRO `broll_no_gancho` se `start < hook_end` (derivado da receita: `hook.start_s + hook.duration_s + hook.fade_out_ms/1000`; em `simple/plus` = 0,1 + 2,6 + 0,3 = 3,0 s). ERRO `broll_na_emenda` se a janela cruza `emenda ± 0,35 s`. | Red Team |
| P6, P7 | Combinação de entrada da §5 (ease-out cúbico + blur horizontal só durante o deslize + alfa + assentamento de escala), `start` arredondado para o quadro. Mesmo `in_s`, mesmo tempo de tela. | Tree of Thoughts |
| P8 | Mensagem da trava com passo a passo (§4) + comandos `broll-moments` (lista slots) e `broll-fetch` (baixa com `yt-dlp`, já instalado, para `cortes/C##/assets/` e gera folha de contato para escolher `src_start`). | Round Table (agente IA) |
| P9 | Códigos `broll_*` só são ignorados com `--ignore-broll` explícito (separado de `--ignore-preflight`). | Pre-mortem |
| P10 | Duas camadas de pessoa: (a) registro; (b) "nome próprio fora do registro" = 2+ tokens Capitalizados seguidos no meio da frase, fora da stoplist e que não sejam só o nome do convidado. O slot sai com `registrado: false` e vira item da "lista de compras" do registro. Adicionar ao registro já: `jose-benavidez`, `jose-benavidez-jr`, `canelo-alvarez`. | Round Table (clipper) |
| P11 | Apelido de 1 token só casa se a palavra veio Capitalizada da transcrição e pesa menos (tier 3 em vez de 4). | Red Team |
| P12 | Medir: com o B-roll entrando 0,2 s antes da palavra, comparar de ouvido `swoosh_volume` 0,7 vs 0,45 em C02. Se mascarar, `swoosh_lead_s` passa a ser relativo à palavra (pico 0,15 s antes de `t_palavra`), não ao `start`. | Pre-mortem |
| P13 | `broll-fetch` grava folha de contato com os 2 s escolhidos (6 quadros); o pré-voo do clipe lista os B-rolls na seção "o que a Reach vai ver" com a pergunta "tem logo/marca/placar de terceiro?". Opcional depois: `crop_y`/`zoom` por B-roll para fugir de tarja. | Round Table (Reach) |
| P14 | Schema do item de B-roll ganha `termo` (string), `t_palavra` (number, tempo final), `tipo` (`pessoa`/`evento`/`generico`), `consulta` (string), `origem` (URL). Todos opcionais. | Analyze Flow |
| P15 | Se `spec.broll` existe e a receita não liga `broll`, ERRO `broll_receita_sem_suporte` em vez de aviso (a não ser que o spec traga `"broll": []`). | Pre-mortem |
| P16 | Fica como item de revisão no pré-voo; nada de código agora (YAGNI). | Challenge |

---

## 3. Algoritmo de slots (`clippia broll-moments`)

Determinístico, sem IA generativa. Entrada: spec (trechos, receita, hook), palavras da transcrição (`transcricao/<ep>.json`), registro de pessoas, léxico de eventos. Saída: lista de slots em tempo FINAL.

### 3.1 Parâmetros (receita `broll.*`, com estes padrões)

| Parâmetro | Valor | Significado |
|---|---|---|
| `max_s` | 2,0 | teto de cada B-roll |
| `min_s` | 1,2 | janela menor que isso é descartada |
| `lead_s` | 0,2 | B-roll entra 0,2 s antes da 1ª palavra do termo (aceita 0,1–0,3) |
| `gap_max_s` | 15,0 | lacuna máxima sem B-roll (trava) |
| `spacing_s` | 4,0 | entre o fim de um e o início do próximo (início a início >= `max_s + spacing_s` = 6 s) |
| `density_cap_s` | 7,0 | teto de quantidade: `floor(dur / 7)` |
| `seam_guard_s` | 0,35 | zona proibida em volta de cada emenda |
| `tail_guard_s` | 1,0 | último 1 s livre (fecho/loop) |
| `repeat_penalty` | 20 | penaliza repetir o mesmo termo/pessoa |
| `context_s` | 8,0 | evento herda como sujeito a última pessoa citada nos 8 s anteriores |

`hook_end` = `hook.start_s + hook.duration_s + hook.fade_out_ms/1000` (3,0 s em `simple/plus`).

### 3.2 Léxico de eventos (`app/factories/edit/broll_lexico.json`, por campanha sobrescrevível)

Tier 3 (objeto/evento concreto, filmável): `hyperbaric chamber`, `weigh in`, `knockout`/`knocked out`, `sparred`/`sparring`/`spar`, `belt`, `title`, `championship`, `olympic(s)`. Tier 2: `fight`/`fought`, `champion`, `strength conditioning`, `wrestling`, `camp(s)`. Tier 1 (genérico, só tapa lacuna): `ring`, `gym`, `training`/`train`, `boxing`. Cada termo tem o sufixo de busca (`belt` -> "title belt", `camps` -> "training camp").

### 3.3 Pseudocódigo

```
played  = palavras que tocam, em ordem de reprodução, com t_final (mesmo filtro de people.all_mentions)
zones   = [(0, hook_end), (dur - tail_guard, dur)] + [(emenda - seam_guard, emenda + seam_guard) para cada emenda]

# 1. candidatos (varredura gulosa pela frase mais longa)
para k em played:
    hit = frase do registro (pessoa, tier 4; apelido de 1 token só se Capitalizado, tier 3)
       ou frase do léxico (evento, tier do léxico)
       ou 2+ tokens Capitalizados fora da stoplist e != só nome do convidado (pessoa?, tier 3, registrado=false)
    se hit:
        janela = fit(t_palavra)                     # abaixo
        consulta = pessoa:  "<Nome> <papel?> boxing"  (papel = father/brother/coach/trainer até 2 tokens antes)
                   evento:  "<sujeito> <sufixo>"      (sujeito = última pessoa citada há <= context_s, senão o convidado)
        score = 10*tier + 5*(1ª menção do termo) + 5*confiança_whisper(p)
        k += len(frase)

fit(t):
    s = snap_quadro(t - lead_s); e = min(s + max_s, dur)
    para cada zona (a, b) que cruza [s, e]:
        se s >= a:                                   # começa dentro da zona
            se b <= t + 0,15: s = snap_quadro(b); e = min(s + max_s, dur)   # empurra para o fim da zona, a palavra ainda está entrando
            senão: descarta
        senão: e = a                                 # corta o fim antes da zona
    descarta se e - s < min_s

# 2. cobertura (garante a trava)
escolhidos = []
enquanto existe lacuna (fim_anterior, próximo_início) > gap_max_s:
    pool = candidatos com start em [fim_anterior, fim_anterior + gap_max_s], respeitando spacing
    se pool vazio: emite slot "generico" no maior silêncio (>= 0,25 s entre palavras) dessa faixa,
                   consulta "<convidado> highlights"; marca lacuna_sem_candidato
    senão: escolhe max(score - repeat_penalty * já_usado(termo)), desempate pelo mais cedo

# 3. bônus (até floor(dur/density_cap_s)): pessoas registradas na 1ª menção ainda sem B-roll

saída: [{n, t_palavra, janela:[s,e], tipo, termo, registrado, consulta, prioridade, motivo}] ordenada por tempo
       + todos os candidatos descartados com o motivo (zona, spacing, teto), para o humano trocar
```

### 3.4 Teste no C02 (49,7 s, 1 trecho, sem emenda) — protótipo rodado

Zonas: gancho 0–3,0 s, fim 48,7–49,7 s.

| Slot | Palavra (t final) | Janela | Tipo | Termo | Consulta sugerida | Score |
|---|---|---|---|---|---|---|
| 1 | "Jose" 5,31 ("My father, Jose Benavidez") | 5,11–7,11 | pessoa (fora do registro) | Jose Benavidez | Jose Benavidez father boxing | 39,9 |
| 2 | "camps" 15,01 ("I've done camps for three months") | 14,81–16,81 | evento | camps | David Benavidez training camp | 29,9 |
| 3 | "hyperbaric" 28,95 | 28,75–30,75 | evento | hyperbaric chamber | David Benavidez hyperbaric chamber | 39,9 |
| 4 | "belt" 43,35 ("first time when I won a belt, I was 20") | 43,15–45,15 | evento | belt | David Benavidez title belt | 39,7 |

Lacunas: 5,1 / 7,7 / 11,9 / 12,4 / 4,6 s — máximo 12,4 <= 15 (passa). 4 B-rolls = `ceil(49,7/15)`.
Descartados: "train" 1,75 (gancho), "Jose Benavidez Jr" 6,61 (spacing com o slot 1), "training" 3,49 e "boxing" 36,45/39,51 (tier 1, perdem para tier 3 na mesma faixa), "train" 23,01/24,87 (repetição).
Refino manual possível (não determinístico): slot 4 -> "Benavidez Gavril 2016 WBC belt" (1º cinturão aos 20 anos — conhecimento externo, hipótese a conferir).

### 3.5 Teste no C01 (27,1 s, 4 trechos)

Zonas: gancho 0–3,0; emendas 3,48 / 11,63 / 24,23 (±0,35); fim 26,1–27,1.

| Slot | Palavra (t final) | Janela | Tipo | Termo | Consulta sugerida | Score |
|---|---|---|---|---|---|---|
| 1 | "Henry" 3,93 | 3,83–5,83 | pessoa (registro) | henry cejudo | Henry Cejudo boxing | 49,8 |
| 2 | "wrestling" 15,71 ("He doesn't just do boxing or wrestling") | 15,51–17,51 | evento | wrestling | Henry Cejudo wrestling (sujeito herdado) | 30,0 |

Lacunas: 3,8 / 9,7 / 9,6 s (passa). O slot 1 caiu na guarda da emenda 3,48 (3,13–3,83) e foi empurrado para 3,83: entra 0,10 s antes de "Henry" em vez dos 0,2 s padrão, ainda dentro da faixa 0,1–0,3.
Comparação com o C01 atual (`start 4.4`): o atual entra depois do nome e deixa 20,7 s sem B-roll no fim — viraria ERRO `broll_lacuna`.
Descartados: "sparred" 5,71 (spacing com slot 1), "Henry Cejudo" 10,03 (repetição; janela também cortada pela emenda 11,63 para 1,45 s), "strength conditioning" 16,25 (spacing com slot 2; empate técnico com "wrestling", vale mostrar como alternativa).

Protótipo: `scratchpad/slots.py` (só leitura sobre o projeto). Bugs que o teste revelou e já estão no pseudocódigo: palavra logo depois de emenda era descartada (C01 perdia o Cejudo); consulta de pessoa fora do registro saía "Jose Benavidez Benavidez"; evento usava sempre o convidado como sujeito ("David Benavidez sparring" quando quem lutou foi o Cejudo).

---

## 4. Trava: códigos e mensagem exata

Novos códigos em `preflight.broll_findings(spec, recipe, tl, words)` (passa a receber `tl` e `words`; `helpers.py:55` já tem os dois):

| Código | Nível | Regra |
|---|---|---|
| `broll_obrigatorio` | ERRO | receita liga `broll` e spec sem nenhum |
| `broll_lacuna` | ERRO | alguma lacuna > `gap_max_s` (inclui 0 -> 1º início e último fim -> fim do clipe) |
| `broll_longo` | ERRO | `end - start > max_s + 0,001` |
| `broll_no_gancho` | ERRO | `start < hook_end` |
| `broll_na_emenda` | ERRO | janela cruza `emenda ± seam_guard_s` |
| `broll_receita_sem_suporte` | ERRO | `spec.broll` não vazio e receita sem `broll.enabled` (ex.: `split`) |
| `broll_desalinhado` | AVISO | spec traz `t_palavra` e `start` fora de `[t_palavra - 0,35, t_palavra - 0,05]` |
| `broll_proximo` | AVISO | início a início < `max_s + spacing_s` |

Os `broll_*` de nível ERRO só são liberados com `--ignore-broll` (não com `--ignore-preflight`).

Mensagem exata impressa no terminal e gravada no `preflight.md` quando houver `broll_obrigatorio` ou `broll_lacuna` (valores do C02 como exemplo; `{...}` preenchido pelo código):

```
  pré-voo ERRO [broll_lacuna] 0.0s: sem B-roll entre 16.8s e 43.2s (26.4s; máximo 15s). Esta receita exige 1 B-roll a cada 15s, cada um com no máximo 2.0s.
  COMO RESOLVER (agente: siga na ordem, não pule passos):
    1. Liste os momentos:   clippia broll-moments --campaign david-benavidez --clip C02 --compact
       Mostra slots numerados {n, t_palavra, janela, tipo, termo, consulta}. Os slots marcados [COBRE] fecham esta lacuna.
    2. Escolha 1 slot [COBRE] por lacuna. Prefira pessoa > evento concreto > genérico. Não edite a janela: ela já respeita gancho, emendas, teto de 2s e espaçamento.
    3. Baixe o vídeo:       clippia broll-fetch --campaign david-benavidez --clip C02 --slot 3
       (use --query "..." para trocar a consulta sugerida, ou --url <link> se já tiver o vídeo). Salva em cortes/C02/assets/ e gera
       cortes/C02/_fontes/broll/slot3-folha.jpg com 1 quadro por segundo.
    4. Abra a folha de contato e escolha o segundo do arquivo em que a imagem mostra o termo ("hyperbaric chamber"). REJEITE trecho com logo,
       marca d'água, placar ou nome de emissora/canal (regra da campanha). Sem trecho limpo: volte ao passo 3 com outra consulta.
    5. Acrescente em "broll" do spec (o mesmo arquivo que vai em --spec):
       {"file": "<caminho que o broll-fetch imprimiu>", "src_start": <segundo escolhido>, "start": 28.75, "end": 30.75,
        "tipo": "evento", "termo": "hyperbaric chamber", "t_palavra": 28.95}
    6. Rode de novo o pré-voo:  clippia render --campaign david-benavidez --spec <spec> --recipe podcasts/simple/plus --preflight-only
       Repita até não sobrar ERRO broll_*. Depois mostre a folha de contato ao usuário antes de renderizar.
  Não use --ignore-preflight para passar desta trava; só --ignore-broll com decisão explícita do usuário.
```

Para `broll_longo`: `B-roll 2 (28.75-31.50s) tem 2.75s; máximo 2.0s. Mude "end" para 30.75 (start + 2.0). Não aumente o B-roll para cobrir lacuna: adicione outro slot (clippia broll-moments ...).`

Para `broll_no_gancho` / `broll_na_emenda`: `B-roll 1 começa em 2.40s, dentro do gancho (0-3.0s). Use a janela do slot de broll-moments, que já pula o gancho e as emendas.`

---

## 5. Teto de 2 s — tratamento no spec e na resolução

- O spec continua com `start`/`end` (tempo FINAL). Não criar `dur` (dois jeitos de dizer a mesma coisa = divergência). `end - start <= broll.max_s`.
- Pré-voo: ERRO `broll_longo` (texto acima). `resolve_extras`: mesma checagem com `SystemExit` para quem chama `render` direto.
- `_broll_layer` já faz `trim=duration=e-s` e lê `-t e-s+0,3` do arquivo: nada muda ali. O `+0,3` cobre o arredondamento ao quadro.
- `broll-moments` nunca devolve janela > `max_s`; quando o fim seria cortado por zona, a janela encolhe (mínimo `min_s` = 1,2 s) em vez de passar por cima.
- Arredondar `start` ao quadro do vídeo final (`round(start*fps)/fps`) na resolução, não no spec (o spec fica legível).

---

## 6. Entrada suave: combinação recomendada

Árvore avaliada (Tree of Thoughts):

| Ramo | Resultado | Veredito |
|---|---|---|
| Só trocar a curva (cúbica/expo) | a 30 fps e 0,12 s ainda são 3 quadros visíveis; a curva muda pouco o que se vê (x = 407/92/5 vs 563/213/30) | insuficiente sozinho |
| Overshoot (easeOutBack) | x negativo descobre uma faixa do podcast na direita; exige B-roll mais largo que a tela | descartado |
| Motion blur real (renderizar a 120 fps + `tmix`/`minterpolate`) | custa o grafo inteiro em fps alto ou interpolação lenta | descartado (custo) |
| **Blur horizontal só no deslize** (`gblur ... sigmaV=0` com `enable`) | lê como rastro de movimento; custo só em ~2 quadros | **escolhido** |
| Fade de alfa curto | some com a "lasca" do 1º quadro | **escolhido** |
| Assentamento de escala 1,04 -> 1,0 em 0,4 s | dá peso de câmera; funciona com `scale eval=frame` + `crop` (testado: difere da versão sem zoom nos quadros 8–12, converge depois) | **escolhido** (custo só nos 2 s do B-roll) |

Mesmo `in_s` (0,12 s), mesmo `start`, mesmo `end`: o tempo na tela não muda.

Expressão (variáveis já como em `_broll_layer`: `s`, `e`, `T = in_s*speed`, `Z = 0,40*speed`, `W`, `H`; `s` arredondado ao quadro):

Cadeia do B-roll (acrescentar depois do `setpts` atual):
```
...,setpts=PTS-STARTPTS+{s}/TB,
scale=w='trunc({W}*(1+0.04*pow(1-clip((t-{s})/{Z},0,1),3))/2)*2':h=-2:eval=frame:flags=bicubic,crop={W}:{H},
format=yuva420p,
gblur=sigma=28:sigmaV=0:steps=2:enable='between(t,{s},{s}+0.6*{T})',
fade=t=in:st={s}:d={0.5*T}:alpha=1[br{k}]
```
Overlay (troca `pow(...,2)` por `pow(...,3)`):
```
[{last}][br{k}]overlay=x='W*pow(1-clip((t-{s})/{T},0,1),3)':y=0:enable='between(t,{s},{e})':eof_action=pass:format=auto[bo{k}]
```
Validação (scratchpad, ffmpeg 9.1, lavfi `color` + `testsrc2` 1080x1920@30, s = 0,2, T = 0,12): renderiza sem erro, 30 quadros 1080x1920; folhas `old_tile.png` (atual: 3 quadros nítidos com saltos de 350 px) e `new_tile.png`/`zoom_tile.png` (novo: 2 quadros com rastro horizontal e alfa, 3º já assentado); PSNR novo-com-zoom vs novo-sem-zoom = 23–43 dB nos quadros 8–12 e 52 dB do quadro 24 em diante (o zoom acontece e termina). Parâmetros novos na receita: `broll.in_curve: 3`, `broll.blur_sigma: 28`, `broll.settle_scale: 1.04`, `broll.settle_s: 0.40`, `broll.alpha_in_s` (padrão `in_s/2`). `blur_sigma: 0` e `settle_scale: 1.0` desligam (regressão = comportamento antigo com curva cúbica).

Opcional, decisão do usuário: `in_s` 0,12 -> 0,16 dá 1 quadro a mais de deslize sem mexer em `start`/`end` (o deslize acontece dentro dos 2 s).

---

## 7. Plano ordenado (80/20)

| Ordem | Entrega | Arquivos | Critério de aceite |
|---|---|---|---|
| 1 | Trava por lacuna + teto + gancho/emenda + `--ignore-broll` | `preflight.py` (`broll_findings(spec, recipe, tl, words)`), `helpers.py:55` e `:108`, `cli.py` (flag), `recipe-1.schema.json` (`max_s`, `gap_max_s`, `spacing_s`, `seam_guard_s`), `simple/plus/recipe.json`, `tests/test_broll_trava.py` | C01 atual dá ERRO `broll_lacuna` (6,4–27,1 s); 4 B-rolls em 0–15 s num clipe de 50 s dá ERRO; B-roll de 2,5 s dá `broll_longo`; B-roll em 2,4 s dá `broll_no_gancho`; `--ignore-preflight` sozinho não libera `broll_*` |
| 2 | Schema do item de B-roll (`termo`, `t_palavra`, `tipo`, `consulta`, `origem`) + `broll_desalinhado` + checagem de teto em `resolve_extras` | `clip-1.schema.json`, `render.py::resolve_extras`, `preflight.py` | spec do C01 com os campos novos valida; `start` 0,5 s depois de `t_palavra` dá AVISO |
| 3 | `clippia broll-moments` (algoritmo §3) | nova factory `app/factories/broll/` (`factory.json`, `cli.py`, `moments.py`), `broll_lexico.json`, `tests/test_broll_moments.py` | C02 devolve exatamente os 4 slots da §3.4 e C01 os 2 da §3.5 (teste com as palavras congeladas em fixture); nenhum slot > 2 s, nenhum no gancho/emenda; lacunas <= 15 s; `--json` e `--compact` |
| 4 | Mensagem da trava (§4) | `preflight.py` (texto), `preflight.to_markdown` | o texto sai com campanha, clipe, lacuna e slot [COBRE] reais; teste de string |
| 5 | Registro de pessoas: `jose-benavidez`, `jose-benavidez-jr`, `canelo-alvarez`; apelido de 1 token só Capitalizado | `content/assets/imagens/pessoas/_pessoas.json` (legado: confirmar com o usuário se esse arquivo ainda é a fonte; o AGENTS.md diz `content/` só leitura), `people.py` | C02 slot 1 sai com `registrado: true` |
| 6 | Entrada suave (§6) | `graph.py::_broll_layer`, `recipe-1.schema.json`, `simple/plus/recipe.json`, `tests/test_graph_broll_music.py` | filtro gerado contém `pow(...,3)`, `gblur ... sigmaV=0 ... enable`, `fade ... alpha=1`, `scale ... eval=frame`; render do C01 com o slot novo e revisão do usuário no quadro a quadro |
| 7 | `clippia broll-fetch` (`yt-dlp` `ytsearch5:` ou `--url`, recorte de no máx. 90 s, folha de contato 1 q/s) | `app/factories/broll/fetch.py` | baixa para `cortes/C##/assets/` com escrita atômica, nada em `bruto/`; folha em `_fontes/broll/`; imprime o caminho e o bloco JSON pronto para colar |
| 8 | Swoosh relativo à palavra (se P12 se confirmar de ouvido) | `render.py:553` | teste A/B no C02 aprovado pelo usuário |

Os itens 1–4 resolvem os objetivos 1, 2 e 4 com esforço P/M e são o 80/20. O 6 é P e independente (pode ir em paralelo). O 7 é o maior esforço e o único com rede.

---

## 8. Riscos

- **Logo de terceiros** (P13): é o risco que mais pode derrubar um post na Reach. O recorte 9:16 central ajuda, mas tarja/placar central passa. Mitigação: folha de contato obrigatória + pergunta no pré-voo; nada automático confiável sem IA de visão.
- **Sem IA generativa**: o algoritmo é léxico + registro + aritmética; `broll-fetch` só baixa vídeo real. Nenhum slot "inventa" imagem.
- **Layout**: B-roll só no standard. Receita `split` com `spec.broll` passa a dar ERRO (P15), em vez de sumir calada.
- **Léxico em inglês da campanha de boxe**: outras campanhas (`puffco`, `financial-audit`) precisam de léxico próprio; sem ele, só pessoas e genérico. Por isso o léxico fica sobrescrevível por campanha.
- **Transcrição**: nome errado no Whisper (ex.: "Cejudo" vira outra grafia) = slot perdido. Hotwords já existem no fluxo de transcrição; o registro deveria alimentar as hotwords.
- **Direitos de vídeo de terceiros**: aceitos pelo usuário; sem aviso.

---

## 9. Fora do escopo (YAGNI) e por quê

- Escolher `src_start` automaticamente (detecção de cena/rosto no vídeo baixado): exige visão; a folha de contato resolve com 1 olhada.
- Ranking de vídeo do YouTube por relevância: `ytsearch5` + humano/agente escolhendo basta para 2–4 B-rolls por clipe.
- B-roll no layout `split`: a metade de baixo já tem as fotos (`plan_photos`); misturar as duas camadas é outra feature.
- Cobrir emenda com B-roll para esconder o jump cut: é o uso clássico de B-roll em edição e reduziria P5 a um aviso. Fica fora porque o usuário pediu explicitamente não cobrir a emenda; vale reabrir se as emendas incomodarem no clip-score.
- Overshoot e motion blur por interpolação: descartados na §6 (artefato e custo).
- Legibilidade da legenda sobre B-roll claro (P16): só observar no pré-voo por enquanto.
