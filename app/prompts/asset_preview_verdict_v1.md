---
id: asset_preview_verdict
version: 1
task: asset_preview_verdict
inputs: CONCEPT, FILE_NAME
output_schema: {concept_visible, text_in_image, logo_visible, sensitive, best_window}
---

# Task: judge ONE contact sheet (file: {FILE_NAME}) for a video-editing B-roll slot

The attached image is a contact sheet: frames sampled at 0%, 25%, 50% and 75% of a short candidate clip, stacked vertically in that order, each tile stamped with its timestamp (hh:mm:ss.mmm). Read the tiles top to bottom and use the burned-in timestamp on each tile as that frame's offset in seconds. Ignore the burned-in tile timestamps themselves — they are not on-screen text of the clip.

The slot needs this concept: "{CONCEPT}"

Reply ONLY with one JSON object — no markdown, no commentary, no extra keys — with EXACTLY these keys:

- "concept_visible": true ONLY if the concept is literally, clearly visible in at least one tile (not merely similar vibes). false otherwise.
- "text_in_image": list of texts burned into the CLIP frames themselves (subtitles, titles, captions, handles, signage that is part of the frame), transcribed exactly. Empty list if none. NEVER include the tile timestamps.
- "logo_visible": true if any logo, watermark or channel branding is visible in any tile.
- "sensitive": empty string if safe; otherwise a short English note on any risk (negative image of a person, humiliation, vulgarity, drugs...).
- "best_window": [start_s, end_s] — a 4-6 second window (in clip seconds, matching the tile timestamps) where the concept is clearest; end_s - start_s between 4 and 6. If concept_visible is false, still give the closest window you can.

Do not invent what is not visible. When in doubt about the concept, say false.
