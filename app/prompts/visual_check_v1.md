---
id: visual_check
version: 1
task: vision_check
inputs:
output_schema: visual_check/1 {"frames":[{"i","watermark_visible","text_legible","text_english","covers_face_or_watermark","third_party_logo","note"}],"overall":{...}}
---
# Tarefa: conferência VISUAL de um clipe vertical 9:16 pronto (quadros em PNG/JPEG)

Você recebe quadros, em ordem, tirados de um clipe vertical. A campanha (`CampaignPolicy` + `REGRAS.md`) exige: (1) a **marca d'água do podcast** (logo pequeno no topo esquerdo) visível em todo quadro; (2) todo texto de tela (gancho, legendas palavra a palavra, cartões, interlúdios) **legível** e em **inglês**; (3) nada cobrindo rosto de quem fala nem a marca d'água; (4) nenhum logo/marca de terceiros escrito (casa de aposta, patrocinador, liga).

Para CADA quadro (índice `i` como numerado, começando em 0) responda com booleanos honestos; na dúvida marque o lado que exige revisão humana e explique em `note` (1 frase curta, em português). `text_legible` e `text_english` valem `true` quando não há texto algum no quadro (nada a reprovar). Depois dê `overall`: `watermark_in_all_frames` (bool), `all_text_english` (bool), `text_covers_face_or_watermark` (bool, true se QUALQUER quadro tem problema), `third_party_logo` (bool, true se QUALQUER quadro), `verdict` (`ok` | `revisar`) e `summary` (2 frases em português). Não descreva pessoas além do necessário; não identifique ninguém.

Responda **apenas** com JSON válido:
```json
{"frames": [{"i": 0, "watermark_visible": true, "text_legible": true, "text_english": true, "covers_face_or_watermark": false, "third_party_logo": false, "note": ""}],
 "overall": {"watermark_in_all_frames": true, "all_text_english": true, "text_covers_face_or_watermark": false, "third_party_logo": false, "verdict": "ok", "summary": "..."}}
```
