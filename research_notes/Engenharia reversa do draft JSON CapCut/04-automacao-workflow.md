# Automação e edição com CapCut — pipelines de fora para dentro

**Status:** notas de pesquisa de engenharia reversa do draft JSON CapCut (parte 04).  
**Objetivo:** mapear pipelines de automação e edição com CapCut de fora (programática), com foco em edição via script, sem GUI. Baseado em fontes GitHub (repositórios, READMEs, docs) e no plano existente do projeto Clippia (`docs/planejamento/automacoes/02-exportacao-editores.md`). Todas as afirmações de fato citam fonte; invenções são evitadas e faltas são marcadas como lacunas.

---

## 1. Como CapCut armazena drafts

Cada projeto do CapCut (ou JianYing, o "CapCut chinês") é salvo localmente como arquivos JSON. A biblioteca `capcut-cli` inspeciona até quatro arquivos primários na pasta do draft: `draft_content.json`, `draft_info.json`, `draft_meta_info.json` e `template-2.tmp`. O tempo é armazenado internamente em microssegundos (`int`), com conveniência de strings tipo `"1.5s"` em bibliotecas como `pyCapCut`. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/README.md)

O armazenamento varia por versão/OS:
- **Versões antigas (≈6.2.8–8.7):** `draft_content.json` + (opcional) `template-2.tmp` / `draft_meta_info.json` na raiz da pasta do projeto; em 8.7 Windows, timelines aninhadas (`Timelines/<id>/`) podem existir. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
- **CapCut 8.4.0 (International, macOS):** ao abrir um draft copiado na raiz, o app cria `Timelines/project.json` e `Timelines/<id>/` sozinho a partir dos documentos de raiz. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
- **CapCut 9.2.8-beta4 (macOS):** o documento aninhado em `Timelines/<main_timeline_id>/draft_info.json` é o autoritativo; writes apenas na raiz são silent no-op. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
- **JianYing 6.0+:** `draft_content.json` passa a ser um payload binário AES-criptografado em vez de JSON puro. O CapCut internacional **não** criptografa; apenas o JianYing. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/jianying-encryption.md)
- **JianYing 11.4.0 (macOS):** um `draft_info.json` puro escrito por ferramenta é aberto, atualizado para criptografado in-place e completado com `Timelines/` e capa pelo app. Um `draft_content.json` solto na pasta produz erro "草稿内容已损坏". [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/jianying-encryption.md)

Notas do plano existente do Clippia: não há importação de XML/FCPXML no CapCut desktop; o caminho real é gerar `draft_content.json` (+ `draft_info.json`), que é frágil e o alvo de maior risco. As fontes se contradizem sobre se o CapCut 10.x rejeita drafts de ferramenta como corrompidos. [Source](file://C:\Users\mathe\Videos\clipping\docs\planejamento\automacoes\02-exportacao-editores.md)

---

## 2. Ferramentas encontradas para automação

### pyCapCut (GuanYixuan/pyCapCut)
Biblioteca Python para gerar e editar drafts CapCut. Verificado no CapCut 8.2.0–9.5.0.4050, estável 0.0.4. [Source](https://github.com/GuanYixuan/pyCapCut)

Funcionalidades:
- Cria/edita `draft_content.json` (vídeo, imagem, áudio, texto, stickers, efeitos, filtros, transições, animações, keyframes, chroma key, mixagem, máscaras, SRT).
- **Template mode:** carrega um draft existente como template e substitui material por nome, por segmento ou texto de segmento; importa tracks de template.
- Tempo em microssegundos, com helpers `trange_seconds`, `SEC`, `tim`.
- **Exportação final exige abrir o CapCut e exportar manualmente** ("目前CapCut版暂不支持自动导出").
- Windows/Linux/macOS geram drafts, mas abrir e exportar precisa da versão Windows do CapCut.

[Source](https://raw.githubusercontent.com/GuanYixuan/pyCapCut/main/README.md)

### pyJianYingDraft (GuanYixuan/pyJianYingDraft)
Mesmo autor, para JianYing (versão chinesa do CapCut). 5147 stars. [Source](https://github.com/GuanYixuan/pyJianYingDraft)

- 5.9: Windows faz tudo (geração, template, exportação automática via UI automation `JianyingController`); Linux/macOS só gera edita.
- JianYing 7+ esconde controles de exportação; exportação automática só em JianYing 6 e abaixo (Windows).
- Export automático depende de `uiautomation` (Windows apenas, Python 3.8/3.10/3.11 recomendado), coloca a janela do CapCut em primeiro plano e exige cliques no cursor — rodar em horário ocioso.
- Novo draft precisa ser aberto no CapCut para o usuário conferir (poderia ser preciso entrar/sair de outro draft ou reiniciar o CapCut para a lista atualizar).

[Source](https://raw.githubusercontent.com/GuanYixuan/pyJianYingDraft/main/README.md)

### capcut-cli (renezander030/capcut-cli)
CLI Node.js independente, não afiliado à ByteDance. 1288 stars, ativo (último push 29/11/2026, v0.38.0). [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/README.md)

Comandos principais:
- Inspecionar: `info`, `tracks`, `materials`, `version`, `lint`, `segments`, `texts`
- Criar: `init`, `quickstart`, `compile` (constrói draft a partir de JSON spec)
- Editar: `trim`, `speed`, `volume`, `transitions`, `masks`, `sfx`, `chroma`, `matting`, animações de texto/imagem, easing
- Legendas/idiomas: `caption` (transcrição com Whisper; `--cloud` envia áudio para ByteDance), `import-srt`, `export-srt`, `dub`, `translate`
- Longa para curta: `cut`, `detect-scenes`, `detect-silence`, `detect-retakes`
- Automação: `serve` (runner JSONL stateless de stdin — adequado para n8n/Make/Coze), `migrate`, `doctor`, `sync-timelines` (reparo de espelho 8.7)
- Render: `render` (proxy FFmpeg de baixa resolução — não é o render final do CapCut)
- Suporte a bibliotecas Python via `pip install capcut` (`capcut.run(...)`) e skill `capcut-edit` para Claude Code/Codex/Cursor/OpenCode.

Modo de operação: lê e grava o draft store local diretamente, JSON in/JSON out, sem upload, sem servidor MCP, sem HTTP daemon (exceção opt-in `caption --cloud`). Gravações atômicas com `.bak`; write guard por versão (recusa escrever se a versão do draft estiver além da faixa suportada, exceto com `--force-write`).

[Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/README.md)

### cli-anything-capcut (juliang8507/cli-anything-capcut)
CLI de script para drafts CapCut/JianYing construído sobre `pyCapCut`. Inclui skill do Claude Code. Topics: capcut, cli, ffmpeg, jianying, python, video-automation. [Source](https://github.com/juliang8507/cli-anything-capcut)

### Outras ferramentas relacionadas
- **capcut-cli → OpenChatCut (0xsline/OpenChatCut):** editor conversacional local-first que exporta timeline real em draft CapCut/JianYing para revisão e render. 3474 stars. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/README.md)
- **OpenCut (OpenCut-app/OpenCut):** alternativa open-source ao CapCut, 99 831 stars. [Source](https://api.github.com/search/repositories?q=capcut)
- **Concat (jub0t/Concat):** editor de vídeo open-source "CapCut alternativo", Rust, tópicos incluem `video-editing-automation`, `ffmpeg`. 24 403 stars.
- **video-shotcraft (Vincentwei1021/video-shotcraft):** skill para Claude Code/Codex com Remotion e export JianYing/CapCut CN. 24 601 stars.
- **openmotion (nexu-io/openmotion):** alternativa "CapCut e Claude Motion" full-stack, 18 562 stars.
- **ArcReel (ArcReel/ArcReel):** workspace de vídeo auto-hospedado, gera drafts剪映. 7 038 stars.
- **LosslessCut (mifi/lossless-cut):** 46 678 stars. GUI para cortes lossless com FFmpeg. CLI + HTTP API. Exporta/importa CSV, TSV, JSON5 `.llc`, EDL, FCPXML, OTIO, SRT. [Source](https://raw.githubusercontent.com/mifi/lossless-cut/master/README.md)
- **losslesscut-mcp (bariswha/losslesscut-mcp):** MCP server que deixa Claude ver vídeos com FFmpeg e cortar com LosslessCut. Criado 11/2026, pouca adoção (13 stars). [Source](https://github.com/bariswha/losslesscut-mcp)
- **capcut-video-automation (godyjooce/capcut-video-automation):** script Python que automatiza criação de Reels no CapCut substituindo texto/áudio/imagem num template pré-definido (`auto.capcut`) via `pyautogui` (GUI automation), Pexels API, batch a partir de arquivo de texto. Último push 2025-05-14 (aparentemente parado). [Source](https://github.com/godyjooce/capcut-video-automation)

---

## 3. Pode-se editar drafts inteiramente via API/scripts, sem interação do usuário?

**Sim, com restrições importantes:**

| Escopo | Suportado | Detalhes |
|---|---|---|
| Criar draft do zero (JSON) | Sim | `pycapcut.create_draft`, `capcut-cli init/quickstart/compile`. |
| Adicionar vídeo/áudio/texto com tempo | Sim | Ambas bibliotecas suportam segmento, `target_timerange`, `source_timerange`, `speed`. |
| Substituir material em template | Sim | `replace_material_by_name`, `replace_material_by_seg`, `replace_text` (pyCapCut); `capcut-cli apply-template`. |
| Efeitos, filtros, transições, animações, keyframes, chroma key, máscaras, mixagem | Sim | pyCapCut cobre praticamente tudo do editor visual. |
| Importar SRT como legendas | Sim | `import_srt`. |
| Abrir draft automaticamente no CapCut | Parcial | pyJianYingDraft 5.9 (Windows) abre o draft via `JianyingController`; CapCut versão atual não tem isso documentado — o usuário precisa abrir manualmente. |
| Exportar/renderizar automaticamente | Não / Muito limitado | pyJianYingDraft: só JianYing 6 e abaixo, Windows, UI automation com `uiautomation`. pyCapCut: "暂不支持自动导出". capcut-cli: só proxy FFmpeg (`render`), não o render final do CapCut. |
| Batch de vários drafts | Sim | Loop sobre `DraftFolder`/`compile`; capcut-cli `serve` para fila JSONL. |

**Fontes:** [pyCapCut README](https://raw.githubusercontent.com/GuanYixuan/pyCapCut/main/README.md); [pyJianYingDraft README](https://raw.githubusercontent.com/GuanYixuan/pyJianYingDraft/main/README.md); [capcut-cli README](https://raw.githubusercontent.com/renezander030/capcut-cli/master/README.md).

**Conclusão:** edição completa do draft (timeline, efeitos, legendas) é viável via script, mas a etapa final de abrir no app e exportar é manual, exceto em JianYing 6/Windows com UI automation frágil. Não existe API oficial da CapCut para isso — tudo é engenharia reversa do formato de arquivo local.

---

## 4. Falhas principais (ToS, permissões, quebras por atualização)

### a) Quebra por atualização do app (falha mais provável e severa)
- CapCut/JianYing atualizam sozinhos e reescrevem o schema do draft. `capcut-cli` tem um "app version drift" que só **avisa** (não recusa), enquanto o "write-time version guard" recusa gravações em versões além da faixa suportada. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
- **CapCut 10.x** é relatado como rejeitando drafts escritos por ferramenta como corrompidos ("内容已损坏"); pyJianYingDraft 10.8 diz que o arquivo não é JSON puro. Fontes se contradizem; não confirmado. [Source](file://C:\Users\mathe\Videos\clipping\docs\planejamento\automacoes\02-exportacao-editores.md); [version-support.md](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
- **Mitigação:** congelar versão do CapCut (sem auto-update), fazer backup da pasta de drafts antes de qualquer atualização, testar import de um draft mínimo antes de investir, rodar pipelines contra cópia do store.

### b) Criptografia (JianYing 6.0+)
- JianYing 6.0+ criptografa `draft_content.json` (AES). CapCut internacional não. `capcut-cli` apenas detecta e explica; não descriptografa. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/jianying-encryption.md)
- pyJianYingDraft "novo template" em 10.8 precisa de `fallback_loader` para ler drafts não-plaintext. [Source](https://raw.githubusercontent.com/GuanYixuan/pyJianYingDraft/main/README.md)

### c) Permissões
- macOS 11.4+: mídia sob `~/Desktop`, `~/Documents`, `~/Downloads` dispara prompt TCC de "sem permissão de acesso"; `lint` nomeia e `lint --fix` move o arquivo para dentro do draft. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/jianying-encryption.md)
- pyJianYingDraft exportação automática: exige que o usuário já tenha o CapCut/JianYing aberto na tela inicial; janela fica em primeiro plano com controle de cursor — não é headless.

### d) Termos de serviço / legal
- Nenhuma das ferramentas (capcut-cli, pyCapCut, pyJianYingDraft) é afiliada à ByteDance; são projetos comunitários de engenharia reversa. Usar deles expõe a risco de ToS indefinido. capcut-cli declara isso explicitamente no README. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/README.md)
- O Clippia já adota como regra dura: sem vídeo/imagem/voz gerados por IA. Isso independe do CapCut, mas reforça que qualquer automação deve respeitar as regras da campanha e os direitos de monetização.

### e) Fragilidade do `draft_content.json`
- O plano do Clippia classifica `draft_content.json` como frágil e alvo de maior risco; não há importação XML/FCPXML no CapCut desktop. [Source](file://C:\Users\mathe\Videos\clipping\docs\planejamento\automacoes\02-exportacao-editores.md)
- Template mode do pyCapCut requer `draft_content.json` legível (plaintext); drafts criptografados ou ilegíveis impedem carregar templates. [Source](https://raw.githubusercontent.com/GuanYixuan/pyCapCut/main/README.md)

### f) Perda de edits externos
- Em CapCut 8.7 Windows, edits em `draft_content.json` podem ser ignorados em favor de `template-2.tmp` / `draft_meta_info.json`. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
- Em JianYing 11.4 macOS, drafts criados por ferramenta são criptografados in-place ao salvar no app; depois não podem mais ser lidos por ferramentas sem descriptografia. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/jianying-encryption.md)

---

## 5. Como o CapCut lida com drafts atualizados externamente

Com base nos reports do `capcut-cli` e na documentação de versão:

1. **Versões antigas (≈6.2.8–8.7, 9.5.0):** leem o draft escrito por ferramenta na reabertura; em 9.5.0 Windows, um write-only-na-raiz em projeto criado pelo app é lido na reabertura; em 9.5.0 macOS, um projeto info-primary round-trips. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
2. **CapCut 8.4.0 (macOS):** ao abrir, o app cria `Timelines/` a partir dos arquivos de raiz. Um template bundled 6.5.0 foi recusado na mesma build (estaleiros de marcador). [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
3. **CapCut 8.7 Windows:** ponteiro ativo seleciona documento aninhado; writes comuns sincronizam só aquela timeline e o espelho de raiz. Outros timelines são preservados. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
4. **CapCut 9.2.8-beta4 (macOS):** documento aninhado em `Timelines/<id>/draft_info.json` é autoritativo; writes só na raiz são silent no-op. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
5. **CapCut 9.3.0 (macOS):** abre drafts construídos por ferramenta semeados de um projeto real do app; requer `sync-timelines --nested --apply` e `register --materials --apply`. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
6. **JianYing 9.0.0 (Windows):** draft plaintext escrito por ferramenta foi aberto, o segmento de texto adicionado estava presente e editável; ao fechar, o app criptografa os espelhos legados in-place. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
7. **JianYing 11.4+ (macOS):** plaintext escrito por ferramenta é aberto, atualizado para criptografado e completado com `Timelines/`; depois não é mais legível por ferramentas. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/jianying-encryption.md)
8. **CapCut 10.x:** drafts escritos por ferramenta relatados como corrompidos ("内容已损坏"); nenhum fixture confirmado. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)

Padrão geral: o app lê o draft na abertura; se o formato/chave estiver fora do que espera, mostra "草稿内容已损坏" ou ignora mudanças. Alguns builds migram/criptografam in-place ao salvar, tornando o draft ilegível por ferramentas externas depois.

---

## 6. Mobile vs Desktop

- **CapCut desktop (Windows/macOS):** alvo de `pyCapCut`, `pyJianYingDraft`, `capcut-cli`. Drafts locais JSON. Exportação manual (ou UI automation só em JianYing 6/Windows).
- **CapCut mobile (iOS/Android):** não encontrado suporte a edição programática de drafts via script nas fontes pesquisadas. Não há menção a draft JSON acessível ou automação móvel nos READMEs de `capcut-cli`/`pyCapCut`/`pyJianYingDraft`. A perda de cobertura móvel é uma lacuna das fontes.
- **Alternativas open-source com automação:** `Concat` (Rust, vídeo-editing-automation, ffmpeg), `OpenCut` (TS), `DoubleClips` (Java/Android, C/iOS), `CapRust` (Rust, Windows, LUT/OTIO plugins), `kadro` (TS/Windows, CapCut-style templates). São alternativas, não integração com o CapCut oficial. [Source](https://api.github.com/search/repositories?q=capcut+template)

---

## 7. Integração com FFmpeg / LosslessCut / CapCut — fluxo proposto (do plano do Clippia)

```
transcricao/*.json  -->  candidatos.json (pivô: id, start, end, score, motivo, palavras)
                               |--> CSV / .llc        -> LosslessCut (revisão + corte sem recodificar, prévia)
                               |--> OTIO / FCPXML     -> DaVinci Resolve, Kdenlive
                               |--> SRT / ASS         -> legendas
                               '--> draft_content.json -> CapCut (versão congelada, por último)
```

- LosslessCut: GUI com CLI e HTTP API; importa/exporta segmentos CSV (start, end, label em segundos), TSV, `.llc` (JSON5), EDL, FCPXML/XMEML, OTIO, SRT, CUE, capítulos. Em 3.70.x a API HTTP recusa requisições de navegador. Não confirmado: direção de cada formato (quais só importam/exportam). [Source](https://losslesscut.app/docs.html); [lossless-cut README](https://raw.githubusercontent.com/mifi/lossless-cut/master/README.md)
- `smart-cut-llc` (anissajed/smart-cut-llc): smart cut emulação para LosslessCut (pouca adoção, 6 stars). [Source](https://github.com/anissajed/smart-cut-llc)
- FFmpeg: usado pelo `capcut-cli` para `render` (proxy de baixa resolução), `detect-scenes`, `detect-silence`; pela LosslessCut para cortes lossless e remux; pelo projeto Clippia para recodificação final do corte.

[Source](file://C:\Users\mathe\Videos\clipping\docs\planejamento\automacoes\02-exportacao-editores.md)

---

## 8. Workflows e automação (GitHub Actions, batch, templates)

- **capcut-cli `serve`:** runner JSONL de stdin para n8n / Make / Coze — permite fila automatizada de jobs (inspecionar, criar, editar, legendas). [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/README.md)
- **Skill `capcut-edit`:** `npx skills add renezander030/capcut-cli` integra o CLI como skill de Claude Code/Codex/Cursor/OpenCode. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/README.md)
- **WasM `capcut-core`:** ferramentas de apenas-leitura para agentes (inspect, diff, lint-portable) com zero imports de sistema — útil para revisão antes de gravação. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/README.md)
- **cutcli-cookbook (xuliang2024/cutcli-cookbook):** cookbook, JSON templates, prompts e docs para gerar drafts editáveis a partir de código/Cursor/Claude Code/agente MCP. 207 stars. [Source](https://github.com/xuliang2024/cutcli-cookbook)
- **short-drama-clipper (Skylinekimi/short-drama-clipper):** clipper de drama curto baseado em FunASR + pyCapCut; scoring de ponto de corte + classificação de papéis + geração de projeto CapCut. 2026-08. [Source](https://github.com/Skylinekimi/short-drama-clipper)
- **cli-anything-capcut:** CLI + skill Claude Code em cima de pyCapCut. [Source](https://github.com/juliang8507/cli-anything-capcut)
- **GitHub Actions / CI:** não encontrado workflow público dedicado a automação de edição CapCut. `capcut-cli` tem CI próprio (GitHub Actions `ci.yml`) para testar o CLI, não para editar vídeos. A versão `0.38.0` é publicada como binário portável (Linux x64/arm64, macOS, Windows x64) com checksum SHA256. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/README.md)
- **Template-based generation:** `capcut-cli` suporta `apply` e `extract` de layouts reutilizáveis + `make-preset` (presets portáveis de estilo de texto). pyCapCut suporta `duplicate_as_template`, `replace_material_by_name/seg`, `replace_text`, `import_track`. `capcut-video-automation` usava template `auto.capcut` com pyautogui (aparentemente parado desde 2025). [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/README.md); [https://raw.githubusercontent.com/GuanYixuan/pyCapCut/main/README.md](https://raw.githubusercontent.com/GuanYixuan/pyCapCut/main/README.md); [https://github.com/godyjooce/capcut-video-automation](https://github.com/godyjooce/capcut-video-automation)

---

## 9. Comparação de viabilidade: edição 100% scriptada sem GUI

| Abordagem | 100% sem GUI? | Limite principal | Maturidade |
|---|---|---|---|
| `pyCapCut` (draft JSON) | Sim para edição, não para export | Export final exige abrir CapCut manualmente; versão deve ser congelada; CapCut 10.x pode rejeitar drafts | Estável 0.0.4, ativo até 2026-10 |
| `capcut-cli` | Sim para edição/render proxy, não para export final CapCut | `render` é proxy FFmpeg, não render do CapCut; write guard por versão | Ativo, v0.38.0 (2026-11) |
| `pyJianYingDraft` 5.9 + UI automation | Sim (export via `uiautomation`) | Só Windows; JianYing 6 e abaixo; janela em primeiro plano com cliques de cursor; Python 3.8/3.10/3.11 | Ativo, 5147 stars |
| `capcut-video-automation` (pyautogui) | Sim (GUI automation) | Parado desde 2025; depende de template `auto.capcut` | Baixa |
| Alternativas (OpenCut, Concat, DoubleClips, etc.) | Sim (são editores próprios) | Não é CapCut; gera MP4 independente | Variável |

**Veredito:** edição 100% scriptada do *draft* é viável hoje via `pyCapCut` ou `capcut-cli`, mas o pipeline só fica completo sem GUI se aceitar render proxy via FFmpeg ou se usar JianYing 6/Windows com UI automation. O render final nativo do CapCut exige interação humana (clique de exportar).

---

## 10. Recomendações para o Clippia

1. Manter CapCut como **último alvo** (fase 4 do plano 02), com versão congelada e draft mínimo testado antes de investir. [Source](file://C:\Users\mathe\Videos\clipping\docs\planejamento\automacoes\02-exportacao-editores.md)
2. Usar o pivô JSON próprio (id, start, end, score, motivo, palavras) como fonte da verdade; dele gerar CSV/.llc para LosslessCut e `draft_content.json` para CapCut. EDL/CSV não servem de pivô (não carregam palavras/legendas/múltiplas faixas). [Source](file://C:\Users\mathe\Videos\clipping\docs\planejamento\automacoes\02-exportacao-editores.md)
3. Se decidir por CapCut: avaliar `pyCapCut` (Python, alinhado com o stack do Clippia) e `capcut-cli` (Node, mais comandos de automação e version guard). Testar com CapCut 8.2.0–9.5.0.4050 (faixa verificada do pyCapCut) e evitar 10.x.
4. Fazer backup da pasta de drafts (`%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft` no Windows; `~/Movies/CapCut/User Data/Projects/com.lveditor.draft` no macOS) antes de qualquer atualização do app. [Source](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
5. Não confiar em exportação automática do CapCut; planejar export manual ou render via FFmpeg/LosslessCut.

---

## 11. Lacunas (não respondidas pelas fontes)

- Não há informação sobre edição programática de drafts no **CapCut mobile** (iOS/Android).
- Não foi confirmado se o CapCut 10.x rejeita drafts de ferramenta (fontes contraditórias).
- Não há workflows públicos de GitHub Actions para automação de edição CapCut (apenas CI do próprio `capcut-cli`).
- Não confirmado: direção de import/export de cada formato no LosslessCut (quais só importam, quais exportam).
- Não confirmado: se o DaVinci Resolve grátis decodifica VP9 em MP4.
- Não confirmado: estado atual do OTIO no Kdenlive após a promessa da 25.04.
- Não há fontes sobre ToS específico da CapCut para automação de terceiros (apenas a disclaimer dos projetos comunitários).

---

## Fontes principais

1. `docs/planejamento/automacoes/02-exportacao-editores.md` (projeto Clippia, local)
2. [pyCapCut README](https://raw.githubusercontent.com/GuanYixuan/pyCapCut/main/README.md)
3. [pyJianYingDraft README](https://raw.githubusercontent.com/GuanYixuan/pyJianYingDraft/main/README.md)
4. [capcut-cli README](https://raw.githubusercontent.com/renezander030/capcut-cli/master/README.md)
5. [capcut-cli — version-support.md](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/version-support.md)
6. [capcut-cli — jianying-encryption.md](https://raw.githubusercontent.com/renezander030/capcut-cli/master/docs/jianying-encryption.md)
7. [LosslessCut README](https://raw.githubusercontent.com/mifi/lossless-cut/master/README.md)
8. [LosslessCut docs](https://losslesscut.app/docs.html)
9. [GitHub search — capcut repositories](https://api.github.com/search/repositories?q=capcut)
10. [GitHub search — capcut template repositories](https://api.github.com/search/repositories?q=capcut+template)
