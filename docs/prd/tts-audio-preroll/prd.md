# PRD — TTS pré-roll de áudio no `simple-plus`

**Campanha alvo:** `double-coverage` (david-benavidez, sean-omalley, shannon-briggs) — aplicável a qualquer campanha com receita `podcasts/simple/plus`.

**Status:** implementado (v1).  
**Data:** 2026-12-11.

---

## 1. Contexto

O clipe `026 TYSON FURY` (david-benavidez) já trazia um bloco `preroll` no `clip.json` montado manualmente:

```json
"preroll": {
  "video": "asset:17b42e367cb9",
  "start_s": 0,
  "dur_s": 3.1,
  "voice": "C:/Users/mathe/Music/TTS/en-US-ChristopherNeural.mp3",
  "voice_volume": 1.0,
  "voice_ia": true,
  "says": "Watch what David Benavidez says about Tyson Fury."
}
```

Esse `preroll` já era consumido pelo render (`render.prepend_preroll`) e pelo pré-voo (`preflight.preroll_findings`), mas **não havia forma de gerá-lo automaticamente** nem defaults na receita.

O objetivo deste PRD: transformar o `preroll` num **recurso opcional e configurável** da receita `simple-plus`, com geração automática do áudio TTS quando ligado.

---

## 2. Escopo

### Dentro do escopo

- Bloco `tts_preroll` no `recipe.json` do `simple-plus` (desligado por padrão).
- Leitura dos defaults da receita em `montar_spec`, sobrescritos por flags CLI `--preroll-*`.
- Composição automática da frase `says` a partir de `guest` + `topic`: `"This is what {guest} talked about {topic}."`
- Geração automática do MP3 com `edge_tts` (voz `en-US-ChristopherNeural`) quando `enabled=true` e não há voz declarada, salvando em `<campanha>/transcricao/audio/<ep>_tts_preroll_<sha1>.mp3`.
- Suporte a `asset:<sha12>`, caminho absoluto e placeholders `{assets}`/`{identity}` no `video` e `voice`.
- Schema `clip/1` e `recipe/1` atualizados para aceitar os novos campos.

### Fora do escopo

- Motor de TTS próprio (usa `edge_tts`, biblioteca já instalada).
- Qualquer geração por IA de vídeo/imagem/voz para o conteúdo principal do clipe (regra do AGENTS.md).
- Comando novo de CLI (usa `clippia clip` com flags existentes).
- Integração com `swarm make --ids` (parser congelado por teste de contrato; `--preroll-*` só existem em `clip`).

---

## 3. Regras de negócio

| ID | Regra |
|---|---|
| R1 | `tts_preroll.enabled = false` de fábrica. Sem pré-roll a menos que alguém ligue explicitamente. |
| R2 | Sem `video` → sem pré-roll (mesmo com `enabled=true`). |
| R3 | `voice_ia = true` (default) trava o pré-voo com ERRO `preroll_voz_ia`; renderiza só com `--ignore-preflight` (decisão explícita do usuário). |
| R4 | `says` explícito (receita ou `--preroll-says`) vence sobre composição automática. |
| R5 | Composição automática só ocorre se `guest` **e** `topic` existirem. `topic` cai de volta no `title` do momento quando não informado. |
| R6 | Áudio TTS gerado é salvo em `transcricao/audio/` (ao lado do `.wav` do episódio), nunca em `bruto/`. Nome: `<ep>_tts_preroll_<sha1>.mp3`. |
| R7 | Nome de artefato tem um dono: o arquivo TTS não é versãoado; reutilizado por hash (idem se já existir). |
| R8 | Sem receita padrão obrigatória: cada campanha/clip opta ao ligar `enabled`. |

---

## 4. Interface do usuário

### Flags no `clippia clip`

```
--preroll-video   vídeo de fundo (caminho ou asset:sha12); sem ele não há pré-roll
--preroll-voice   arquivo de voz/TTS (toca antes do episódio)
--preroll-dur     duração do pré-roll em s (padrão 3.0)
--preroll-start   início no vídeo de fundo (s, padrão 0)
--preroll-volume  volume da voz (padrão 1.0)
--preroll-says    frase falada no pré-roll (se omitida e guest+topic dados, compõe automaticamente)
--preroll-guest   convidado do episódio (para compor a frase)
--preroll-topic   assunto do clipe (para compor a frase)
```

### No `recipe.json` (`podcasts/simple/plus`)

```json
"tts_preroll": {
  "enabled": false,
  "video": "asset:17b42e367cb9",
  "voice": "C:/Users/mathe/Music/TTS/en-US-ChristopherNeural.mp3",
  "dur_s": 3.0,
  "start_s": 0.0,
  "volume": 1.0,
  "voice_ia": true
}
```

### Resultado no `clip.json`

```json
"preroll": {
  "video": "asset:17b42e367cb9",
  "start_s": 0,
  "dur_s": 3.0,
  "voice": "C:/.../transcricao/audio/benavidez_tts_preroll_5f3e641fc00b.mp3",
  "voice_volume": 1.0,
  "voice_ia": true,
  "says": "This is what David Benavidez talked about Tyson Fury.",
  "guest": "David Benavidez",
  "topic": "Tyson Fury"
}
```

---

## 5. Arquitetura / código alterado

| Arquivo | Mudança |
|---|---|
| `app/factories/edit/schemas/recipe-1.schema.json` | Adiciona propriedade `tts_preroll` (objeto, `additionalProperties: false`) |
| `app/factories/edit/schemas/clip-1.schema.json` | Adiciona propriedade `preroll` (objeto, `additionalProperties: true`) |
| `app/factories/edit/recipes/podcasts/simple/plus/recipe.json` | Bloco `tts_preroll` com `enabled: false` |
| `app/factories/edit/montar.py` | `_preroll_bloco(a, recipe, momento)` lê defaults da receita, sobrescritos por flags; grava `spec["preroll"]`; dispara geração TTS quando `enabled` e sem voz |
| `app/factories/edit/tts_preroll.py` | **Novo.** Geração de MP3 com `edge_tts`; salva em `transcricao/audio/` |
| `app/factories/edit/cli.py` | Flags `--preroll-*` no comando `clip` |

O render (`render.prepend_preroll`) e o pré-voo (`preflight.preroll_findings`) já existiam e consomem `spec.preroll` — nenhuma mudança neles.

---

## 6. Como o outro agente recria o C01

1. Confirme que `edge_tts` está instalado (`python -c "import edge_tts"`).
2. Ligue o pré-roll no C01:
   - Pela receita: edite `app/factories/edit/recipes/podcasts/simple/plus/recipe.json`, `"tts_preroll": {"enabled": true, ...}`.
   - Ou por clipe: `clippia clip --campaign <camp> --episode <ep> --id C01 --name "..." --preroll-guest "<convidado>" --preroll-topic "<assunto>" --render --ignore-preflight`.
3. Se a campanha proíbe voz gerada por IA, confirme `REGRAS.md` antes de ligar (`voice_ia=true` trava o pré-voo).
4. Rode `clippia clip ... --render --ignore-preflight` (o `--ignore-preflight` é obrigatório por causa de `preroll_voz_ia`).
5. Verifique `cortes/001 .../_fontes/<v>/clip.json` → deve conter `preroll` com `voice` apontando para um MP3 gerado em `transcricao/audio/`.

---

## 7. Gates de entrega

- [ ] `app/run.py test` passa (testes de schema/receita não quebrados).
- [ ] `clip.json` do C01 valida contra `clip/1.schema.json` com o campo `preroll`.
- [ ] O MP3 do TTS existe em `transcricao/audio/` e tem duração compatível com `dur_s` (fade-out corta o fim se passar).
- [ ] Pré-voo emite `preroll_voz_ia` quando `voice_ia=true`; render só com `--ignore-preflight`.
- [ ] Sem `video` configurado → não há `preroll` no `clip.json`.
