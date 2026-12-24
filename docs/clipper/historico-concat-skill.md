# Histórico — skill Concat (arquivo, fora do caminho vivo)

> Diário e conflitos legados removidos dos `references/` em 22/12/2026 para reduzir tokens. O caminho vivo mantém só ponteiros e guardrails; detalhe datado fica aqui.

## Endereços — conflitos legados detalhado

- `referencias/<slug>/` declarado sem dono confirmado na raiz do repo (não existe lá; provável dentro da campanha/`.clippia/`). Não crie caminho novo — pergunte/mapeie antes de usar.
- Resíduo legado citado no caminho vivo: `<campanha>/runs/` antigo e `.clippia/` na raiz do repo existem, mas o dono declarado é `<campanha>/.clippia/`. Não edite à mão; não grave estado no lugar velho.
- Leia com ceticismo: `04_edicao/CONTEXT.md` tem trechos pré-2026-12-04 (`Campanhas/.../raw/`, sidecar) superados por `paths.yaml` + skill `clippia` atual.
- `jake-paul` sem manifesto (VERIFICADO): os B-rolls centrais do DC 002 (`metal-jaw-*`, `tyson-in-hell-*`, `broll-joshua.mp4`) vivem soltos em `assets/001 Frank Sanchez…\` — sem `broll/`, sem `_manifest/`, sem `asset:<sha12>`; procedência `download-asset` não verificável. Arquivo longo exige trim ≤2 s na edição, não no arquivo.
- Sidecar × skill (VERIFICADO × DECLARADO): a skill `clippia:48` diz "não existe sidecar `.meta.json`", mas `benavidez` mantém `.meta.json` por arquivo; episódios novos seguem a skill/manifesto.
- Órfãos legados (VERIFICADO): `cortes/assets/_manifest/` e `cortes/001…/_fontes/_nao-classificados/assets/_manifest/` com `.frames.jpg`/`.meta.json` sem mídia irmã; duplicata `broll-sanchez.mp4` == `broll-sanchez-2.mp4`.
- Música/SFX fora do sistema de assets (VERIFICADO): músicas são paths absolutos externos sem manifesto/licença; SFX moram só em `audio/` do projeto, invisíveis ao `assets-scan`. Nada disso aparece em `assets/<ep>/` da campanha.
- Projeto fechado limita o mapa (VERIFICADO): com o DC 002 fechado, `timeline_read` dá `notOpen`; efeitos por timeline/tempo do Titanium seguem DECLARADO (`estilo-edicao.md:16`), não re-verificados ao vivo.

## Histórico de endereços

- 20/12/2026 — Criado a partir do mapa de endereços do repo (settings + docs donas). B-roll registrado como conflito aberto (manifesto por episódio prevalece para uso).
- 20/12/2026 — Seção Assets/Efeitos expandida do mapa de assets/efeitos (manifesto `episode-assets/2`, `asset:<sha12>`, onde mora cada tipo no DC 002). Conflitos novos: `jake-paul` sem manifesto, sidecar do benavidez × skill, órfãos legados, música/SFX fora do manifesto, DC 002 fechado sem leitura ao vivo.
- 20/12/2026 — Elicitação (Red Team/Critique/Riscos/Pre-mortem/YAGNI): contagens datadas, `concat.adjust` nos favoritos, correção `videoEffects`×`filters` (áudio). Catálogo completo continua só no runtime/`efeitos.md`.

## Armadilhas — ciclo C13/C14 (narrativa 22/12/2026)

As regras vivas do ciclo foram promovidas aos donos únicos (`export.md`, `musica.md`, `preferencias.md` podcast-split, `armadilhas.md` §Controle de lanes). Este bloco guarda só a narrativa de origem para não inflar o caminho vivo:

- Export serializado: job anterior precisa terminar antes de reexportar/consolidar.
- `clipAdd`/move em destino ocupado pode cair em lane nova; consolidar 1 a 1 com folga.
- TP pode estourar com mix em −14 LUFS; gate final é LUFS ≈ −14 e TP ≤ −1 no MP4.
- B-roll: arquivo distinto por slot; reuso só com janela diversa; slot sem cobertura fecha com mesmo universo, nunca pessoa errada.
- Música: conferir primeiros 0,5s (buraco de offset).
- Diarização ausente é questão de pré-voo, não de edição.
- `assets-find` casa por nome, não por conteúdo; fonte do slot é o bin `media/` do projeto.
