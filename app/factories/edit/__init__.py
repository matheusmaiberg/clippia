"""Factory `edit` (edição): receita (formato) + clip.json (conteúdo) -> mp4 e .md do post, de forma determinística.

Motor (módulos desta pasta) + comandos (`cli.py`: clip, render, seams, clip-score) + dados do formato:
recipes/<tipo>/<nome>/recipe.json   o formato (zoom, hook, legenda, riser, velocidade...). Mudar aqui muda todos os clipes novos.
styles/<estilo>/ e styles/_vendor/  estilos visuais (HyperFrames) e o GSAP embutido (vendor).
clip.json (por clipe)               o conteúdo (trechos, câmeras, hook, título, pops). Reproduz o clipe exato.
"""
