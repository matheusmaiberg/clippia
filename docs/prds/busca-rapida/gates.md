# Gates — busca rápida

| Gate | Fase | Critério |
|---|---|---|
| G1.1 | F1 | `clippia find Opetaia` sem outras flags retorna hits com campanha/episódio/uid/início-fim |
| G1.2 | F1 | Episódio sem `<ep>.json` usa fallback (cache units ou SRT) sem traceback |
| G2.1 | F2 | `--srt` inclui hits de `transcricao/*.srt` com `fonte: srt` |
| G2.2 | F2 | `--assets` inclui hits do manifesto com `fonte: asset` |
| G3.1 | F3 | `download-asset` em fonte com legenda grava `<asset>.srt` recortado ao trecho |
| G3.2 | F3 | Fonte sem legenda: aviso + download conclui (sem SRT) |
| G3.3 | F3 | Manifesto registra o SRT (`episode-assets/2` + campo novo) |
