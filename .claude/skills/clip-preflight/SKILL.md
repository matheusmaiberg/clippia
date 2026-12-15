---
name: clip-preflight
description: Pré-voo de um clipe ANTES de renderizar. Lê o roteiro como um espectador frio (sem contexto), resolve a quem cada "he/him/she" se refere, acha conhecimento prévio exigido, gancho que não se cumpre e imagem negativa. Use sempre que montar ou mudar um clipe (cold open, jump cuts, novo trecho), antes de `app/run.py clip` renderizar e antes de postar. Nasceu do caso C22 (Foreman x Ali).
---

# clip-preflight

O render só prova que o vídeo **sai**. Esta skill prova que ele **faz sentido** para quem nunca viu o podcast. Não tem relação com o gosto do usuário: é a leitura que um espectador de Shorts faz em 3 s.

## Quando usar
- Todo clipe novo, antes de rodar `clip` sem `--preflight-only`.
- Todo clipe cujo corte mudou (`parts`, `--units`, cold open, `drop`, trecho acrescentado ou removido).
- Antes de entregar ao usuário qualquer versão que ele já criticou: a crítica geralmente é de **compreensão**, não de estética.

## Passo 1 — gerar o roteiro (código, zero tokens)
```
clippia clip --id C## --name "..." (--moment ... --run ... | --units ...) --hook "L1|L2" --title "..." --preflight-only
```
(O `--preflight-only` do `clip` agora também persiste o spec em `_fontes/<v>/clip.json` antes do pré-voo, sem renderizar; `--id 005` normaliza para `C005`.)
Gera `cortes/C##/_fontes/<v>/preflight.md` (durável da versão, ao lado do `clip.json` persistido; clipes antigos podem ter o flat legado `_fontes/preflight.md`): roteiro na ordem de reprodução (tempo final, quem fala, frase), fotos que deslizam e achados determinísticos:
`pronome_sem_referente`, `referente_ambiguo`, `comeca_no_meio`, `tela_cita_quem_ninguem_fala`, `palavrao`, `patrocinio`, `referencia_interna`, `titulo_sem_lastro` (AVISO: nome/número do título nunca falado).
O `preflight.md` traz ainda o `parts_map` (origem/unidades -> faixa na ordem final, para truncar pela faixa final; quando um trecho ainda embute silêncio removível, a linha `silêncio removível: final X-Ys (origem …)` mostra a faixa final — corte seco entre falas se faz por ela, sem converter segundos brutos) e a categoria de cada achado entre colchetes (`estrutural`, `factual`, `material_pendente`) — categoria é só relatório, não rebaixa trava. Pronome resolve também pela ficha do momento (`spec.referents`) quando ninguém foi nomeado antes: candidato único para aquele pronome resolve; continua ERRO sem candidato ou com vários. Nome no hook, primeiro nome único e alias único do registro contam como nomeação.
**Receita split-cards e guardas de texto:** o pré-voo também acusa `gancho_fraco`/`gancho_sem_sujeito` (AVISO), `card_duracao` (AVISO) e, como ERRO, `menciona_ia`, `marca_no_texto`, `japones`, `cta_invalida`, `final_incompleto` (termina em frase incompleta), `fases_invalidas`, `contexto_antes_do_gancho`. Clipe manual deve declarar `phases` no clip.json (hook/setup/tension/[twist]/payoff, em segundos do clipe final; `twist` opcional); sem isso o pré-voo dá AVISO `sem_fases`/`sem_cold_open` (trechos todos em ordem do podcast). **Hook de tela:** frase normal, nunca caixa alta forçada — a caixa vem de `hook.case` na receita (default `asis` = texto como autorado; `upper` só se a receita declarar); e o hook deve prometer o **payoff do final** (fecha hook→setup→tension→payoff), nunca só o setup: sem palavra de conteúdo em comum com a faixa `payoff`, o pré-voo emite AVISO `hook_sem_payoff`. Depois de renderizar rode `app/run.py clip-score --clip C##` e leia o que ficou fora da meta.

**Receita split-video:** audita os trechos da metade de baixo (`video_logo_no_crop`, `imagem_negativa`, `split_sem_video` = ERRO; `video_terceiros`, `video_r9_nao_revisado`, `video_ampliado` = AVISO). Olhe os quadros de cada trecho (contact sheet) antes de marcar `r9: ok`.

**Receita split:** o pré-voo também audita as fotos da metade de baixo (`foto_split`, `foto_generica`, `foto_parada_demais`, `split_sem_foto`) e a lista aparece em
"Fotos da metade de baixo". Pergunta extra para o split: **cada foto tem a ver com o que está sendo dito naquele segundo?** (foto genérica de boxe = relevância fraca: diga ao usuário.)
Rode `render --spec cortes/C##/_fontes/clip.json --recipe podcasts/split --preflight-only` para pré-voo de um clipe já existente em outra receita.
**Emenda e sentido (corte dentro da frase):** `emenda_em_fala` (a emenda caiu em cima de fala), `ressalva_cortada` (negação/condição/"but/although/thought" que o corte tirou), `marcador_orfao`,
`corte_em_palavra_incerta`, `emendas_demais` e a tabela "Frases alteradas pelo corte". **Leia a tabela origem -> tocado e responda: o sentido mudou? o convidado ou o podcast ficam piores (regra 9)?**
Se a tabela mostra "I thought I won" virando "I won", é distorção: reponha a ressalva ou corte a frase inteira.
**Gate de logo (regra 12):** `logo_no_quadro` cruza a janela visível de cada tomada com as caixas de `cameras.json` (camiseta do Zach reprova a `standard`, passa no `split`).

**ERRO bloqueia o render** (`--ignore-preflight` só com decisão explícita do usuário).

## Passo 2 — ler como espectador frio (você, ou um subagente Opus sem contexto prévio, que lê SÓ o preflight.md)
Responda por escrito, em 1 frase cada. Qualquer resposta incerta = o corte precisa mudar:
1. **Sobre quem/o quê é?** (Se a resposta mistura duas pessoas, o clipe tem dois assuntos.)
2. **Cada "he/him/she/her/they"**: aponta para quem? Liste. Dois candidatos = ambíguo. (Foi isto que falhou no C22: "I was always an Ali fan… by the time I had fought him" lia-se como Ali, com a tela dizendo Foreman.)
3. **Conhecimento prévio:** que fato de fora o espectador precisa ter (a luta de 1974, quem é fulano, o que significa um apelido)? Se for preciso, ou entra uma frase que explica, ou o trecho sai.
4. **O gancho se cumpre?** O que o hook (falado e de tela) promete, e onde o payoff responde.
5. **Os 3 primeiros segundos** fazem sentido sozinhos, sem a pergunta do host? O que o espectador acha que está vendo?
6. **Imagem negativa** (regra 9): algum trecho faz o convidado, o host ou o podcast parecer mal (admitir derrota, "luta fácil", briga, palavrão)?
7. **Cortes**: alguma emenda deixa a frase mudar de sentido (negação, ressalva cortada, resposta sob outra pergunta)?

Use o método do `elicitacao`: **Red Team** (aja como o espectador que rola o dedo em 3 s e diga por que rolaria) e **Pre-mortem** ("deu errado: o comentário mais votado diz que o vídeo é confuso. Por quê?").

### B-roll (receita com `broll.enabled`)
Se o pré-voo bloquear por `broll_obrigatorio`/`broll_lacuna`/`broll_longo`/`broll_no_gancho`, siga a INSTRUÇÃO PARA A IA da própria mensagem: slots sugeridos (pessoas citadas/eventos) -> `clippia download-asset` -> ler `_manifest/<arquivo>.frames.jpg` e preencher o sidecar (logo de terceiros = trocar o trecho) -> `broll` no clip.json (≤ 2 s) -> repetir o pré-voo.

## Passo 3 — veredito e correção
Escreva `PASSA` ou `AJUSTAR` com a lista de achados, cada um com a unidade (`u####`) e a correção mínima, nesta ordem de preferência:
1. **Cortar** o trecho que cria a ambiguidade (mais barato e quase sempre melhor).
2. **Trazer** a fala que resolve (ex.: "he was the bad guy… Ali was the good guy"), se ela cabe e não vira conhecimento prévio.
3. **Nomear** no texto de tela (o nome também faz a foto deslizar, regra dos famosos).
4. **Reordenar** (cold open diferente).
Nunca "resolver" mudando o que o convidado disse. Refaça o Passo 1 depois da correção e só então renderize.

## Regras
- O pré-voo não substitui o `REGRAS.md`: marca d'água, logo de patrocinador (camiseta do Zach), `#DoubleCoverage`, inglês, sem IA continuam sendo checados no render e na conferência de frames.
- Duvidou se há ambiguidade? Há. Corte.
- Não ouço áudio: a leitura é do texto transcrito pelo Whisper. Se a dúvida for de transcrição (palavra com `p` baixo), diga e peça ao usuário para ouvir aquele trecho.
