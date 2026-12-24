# Prompt — template limpo vertical (thumb 9:16)

Transform this horizontal 16:9 YouTube thumbnail into a vertical 9:16 YouTube Shorts clean background template. Keep the exact same people, facial expressions, clothing, and studio/background aesthetic from the original image. Completely remove all large headline text and titles from the image, keeping only the small podcast logo in the bottom-left corner intact. Reposition the subjects lower in the bottom half of the vertical 9:16 frame (occupying roughly the bottom 45% to 90% height) so their faces remain clearly visible above the bottom YouTube UI bar, while extending the background upward to create a clean, unobstructed upper-middle safe zone (from 12% to 45% from the top edge) specifically reserved as blank negative space to later add 3 large bold headline words and 1 small subtitle line. Do not add any new text, watermarks, or extra elements.

## Uso

1. Cole este prompt num gerador de imagem (ex.: Gemini) junto da thumb horizontal 16:9 original do episódio.
2. Salve a saída (template limpo, sem texto) como `<modelo>.jpg`.
3. Gere a thumb final com o safe zone da spec usando `../scripts/gerar_thumb.py`:

```text
python scripts/gerar_thumb.py --modelo <template.jpg> --linhas "LINHA 1|LINHA 2" --subtitle "FRASE CURTA" --out thumb.jpg
```

Safe zone aplicado pelo script: headline Y 15%–35%, subtitle topo em 37% (nunca abaixo de 45%), laterais X 10%–90% (108–972px em canvas 1080×1920), sem texto no topo 13%.
