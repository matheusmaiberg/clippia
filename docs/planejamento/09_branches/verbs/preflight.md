# Preflight — Verbo do System Map

## Gatilho
- `clippia render --preflight-only` (antes de render)
- `clip-preflight` skill (7 perguntas espectador frio)
- Swarm fase `visual_check`

## Pré-condições
- Spec do clipe válido (`cortes/C##/_fontes/clip-*.json`)
- Receita definida (`recipe.json`)
- Guia de estilo disponível (`guia-de-estilo.md`)

## Passos
1. **Pré-voo código** (validações automáticas):
   - `compliance.text_findings`: `rotulo_nao_ingles`, `marca_bloqueada`, `ia_gerada`, `japones`
   - Interlúdio params: `texto_longo`, `interludio_param`, `quote_sem_fala`, `quote_nao_literal`, `pessoa_real_animada`, `foto_logo_no_crop`, `interludio_sem_ancora`
   - Corte estendido: `fases_obrigatorias` se ≥4 trechos e ≥40s sem `phases`
2. **Pré-voo humano** (7 perguntas espectador frio):
   - Gancho cumpre promessa nos primeiros 3s?
   - Sujeito claro (quem fala, quem age)?
   - Imagem negativa do convidado?
   - Conhecimento prévio exigido não explicado?
   - Marca/IA/japonês no texto de tela?
   - Texto de tela em inglês?
   - Duração 25-60 s (`app/core/contracts.py::DUR_MIN/DUR_MAX`)?

## Pós-condições
- `preflight.md` gerado com resultado (ERRO/AVISO/OK)
- ERRO → bloqueia render (exceto `--ignore-preflight` explícito)
- AVISO → permitido (ex: `sem_janela_camera`, `interludio_colado`)

## Rollback
- Se ERRO: corrigir spec/recipe/receita, re-rodar preflight
- Se AVISO excessivo: revisar decisões editoriais