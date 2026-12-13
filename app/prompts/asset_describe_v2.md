---
id: asset_describe
version: 2
task: asset_visual_describe
inputs: FILE_NAME
output_schema: image-meta/2 block `visual` (English keys) {description, how_to_use, do_not_use, pairs_with, hook_lines, objects, tags, scene, framing, people, people_count, focus{x,y}, text_in_image, energy, tone, color, sensitive, read_by, domains, not_for}
---

# Task: describe ONE image of the video-editing asset library (file: {FILE_NAME})

You receive a single image (attached). Describe it as the `visual` block of the sidecar `image-meta/2` (English keys). The show transcript is in English, so every free-text field and all tags MUST be in English.

Reply ONLY with one JSON object — no markdown, no commentary, no extra keys — with EXACTLY these keys:

- "description": one sentence — what is shown (who/what, action, context).
- "how_to_use": one or two sentences — which kind of cut this image fits (b-roll, reaction, hook card, interlude...).
- "do_not_use": when this image would be a bad choice (low quality, off-topic, negative image of the guest...).
- "pairs_with": list of strings — what it combines well with (other asset kinds, moment types).
- "hook_lines": list of short English on-screen hook phrases this image supports.
- "objects": list of the main objects/elements visible.
- "tags": list of lowercase English keywords (e.g. "knockout", "victory", "belts", "portrait"). Must be non-empty.
- "scene": one of "ring" | "studio" | "portrait" | "backstage" | "training" | "social".
- "framing": one of "close-up" | "half-body" | "full-body" | "group".
- "people": list of identifiable people by name (empty list if none or not clearly identifiable). Do not identify anyone beyond what is clearly public in the image.
- "people_count": integer — number of people visible.
- "focus": {"x": 0..1, "y": 0..1} — center of the main subject in the image (0,0 = top-left, 1,1 = bottom-right).
- "text_in_image": list of the texts visible in the image, transcribed exactly (empty list if none).
- "energy": one of "high" | "medium" | "low".
- "tone": list of one to three English mood words (e.g. ["intense", "dramatic"]).
- "color": "color" | "bw".
- "sensitive": empty string if safe; otherwise a short English note on the risk of a NEGATIVE image of the guest or host (campaign rule: never humiliate, defame or accuse the guest without evidence — grave offense, vulgarity, drugs = negative image; the guest telling their own story, even as a victim, is NOT negative).
- "read_by": leave it as an empty string (the pipeline fills it).
- "domains": list of 1 to 3 values from the enum "combat-sports" | "sports" | "business" | "finance" | "gaming" | "entertainment" | "music" | "general" — the MAIN domain of the image FIRST (e.g. a fight photo -> ["combat-sports", "sports"]; a business-podcast still -> ["business"]).
- "not_for": list of domains where this image must NOT be suggested (e.g. a fight photo -> ["business", "finance", "gaming"]); empty list if it fits anywhere.

Do NOT include any other key — in particular NO "logos" key. Do not invent people, text, brands or events that are not visible in the image. Be honest: if something is unclear, say so in "description" instead of guessing.
