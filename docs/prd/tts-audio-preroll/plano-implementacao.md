# Plano de implementação — TTS pré-roll de áudio no `simple-plus`

**PRD:** `docs/prd/tts-audio-preroll/prd.md`  
**Status:** implementado (v1).  
**Data:** 2026-12-11.

---

## 1. Ordem de implementação (já feita)

| Passo | O que | Arquivo | Status |
|---|---|---|---|
| 1 | Schema `clip/1`: adicionar propriedade `preroll` | `app/factories/edit/schemas/clip-1.schema.json` | ✅ |
| 2 | Schema `recipe/1`: adicionar propriedade `tts_preroll` | `app/factories/edit/schemas/recipe-1.schema.json` | ✅ |
| 3 | Receita `simple-plus`: bloco `tts_preroll` com `enabled: false` | `app/factories/edit/recipes/podcasts/simple/plus/recipe.json` | ✅ |
| 4 | Flags CLI `--preroll-*` no comando `clip` | `app/factories/edit/cli.py` | ✅ |
| 5 | Helper `_preroll_bloco` lê defaults da receita + flags; grava `spec.preroll` | `app/factories/edit/montar.py` | ✅ |
| 6 | Módulo de geração TTS com `edge_tts`, salva em `transcricao/audio/` | `app/factories/edit/tts_preroll.py` | ✅ |
| 7 | `montar_spec` dispara geração TTS quando `enabled` e sem voz | `app/factories/edit/montar.py` | ✅ |
| 8 | Testes de schema/receita passam (41 testes) | `app/tests/` | ✅ |

---

## 2. Como o outro agente recria o C01

### Passo A — Ligar o pré-roll

**Opção 1 (receita, afeta todos os clipes `simple-plus`):**

Edite `app/factories/edit/recipes/podcasts/simple/plus/recipe.json`:

```json
"tts_preroll": {
  "enabled": true,
  "video": "asset:17b42e367cb9",
  "voice": "C:/Users/mathe/Music/TTS/en-US-ChristopherNeural.mp3",
  "dur_s": 3.0,
  "start_s": 0.0,
  "volume": 1.0,
  "voice_ia": true
}
```

**Opção 2 (por clipe, via flags CLI):**

```bash
clippia clip --campaign double-coverage --episode benavidez --id C01 --name "TYSON FURY" \
  --recipe podcasts/simple/plus \
  --preroll-video asset:17b42e367cb9 \
  --preroll-voice "C:/Users/mathe/Music/TTS/en-US-ChristopherNeural.mp3" \
  --preroll-guest "David Benavidez" --preroll-topic "Tyson Fury" \
  --preroll-dur 3.0 --render --ignore-preflight
```

### Passo B — Confirmar geração do áudio

Se `voice` não for informado e `enabled=true`, o módulo `tts_preroll.py` gera automaticamente:

```
cortes/podcast/double-coverage/david-benavidez/transcricao/audio/
  └── benavidez_tts_preroll_<sha1>.mp3
```

O nome é derivado de `sha1(ep | voz | says)` → idempotente (não re-gera se já existir).

### Passo C — Verificar o `clip.json`

Deve conter:

```json
"preroll": {
  "video": "...",
  "start_s": 0,
  "dur_s": 3.0,
  "voice": ".../transcricao/audio/benavidez_tts_preroll_<sha1>.mp3",
  "voice_volume": 1.0,
  "voice_ia": true,
  "says": "This is what David Benavidez talked about Tyson Fury.",
  "guest": "David Benavidez",
  "topic": "Tyson Fury"
}
```

### Passo D — Render

```
clippia clip --campaign ... --id C01 --render --ignore-preflight
```

O `--ignore-preflight` é obrigatório porque `voice_ia=true` dispara ERRO `preroll_voz_ia` no pré-voo.

---

## 3. Arquivos criados/modificados (referência rápida)

### Criados

- `app/factories/edit/tts_preroll.py` — geração de MP3 com edge-tts
- `docs/prd/tts-audio-preroll/prd.md` — este PRD
- `docs/prd/tts-audio-preroll/plano-implementacao.md` — este plano
- `docs/prd/tts-audio-preroll/gates.md` — gates de entrega

### Modificados

- `app/factories/edit/schemas/clip-1.schema.json`
- `app/factories/edit/schemas/recipe-1.schema.json`
- `app/factories/edit/recipes/podcasts/simple/plus/recipe.json`
- `app/factories/edit/montar.py`
- `app/factories/edit/cli.py`

---

## 4. Pontos de atenção para o outro agente

1. **`voice_ia=true` trava o pré-voo.** Não remova essa trava; use `--ignore-preflight` por decisão explícita do usuário.
2. **O áudio TTS não é IA de conteúdo do clipe** — é apenas narração introdutória. Ainda assim, confira `documentos/REGRAS.md` da campanha antes de ligar.
3. **`swarm make --ids` não recebe flags `--preroll-*`** (parser congelado por teste de contrato `test_swarm_contrato_comandos.py`). Se quiser pré-roll no swarm, edite o `clip.json` manualmente após o `make` ou use `clippia clip` diretamente.
4. **Não toque em `bruto/`.** O MP3 gerado vai para `transcricao/audio/`, que é regravável pelo estágio `units`.
5. **Nome de artefato tem um dono:** o arquivo TTS não leva versão nem parâmetros no nome; só o hash de conteúdo.
