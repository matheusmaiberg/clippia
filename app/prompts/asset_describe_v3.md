---
id: asset_describe
version: 3
task: asset_visual_describe
inputs: FILE_NAME
output_schema: image-meta/2 block `visual` (English keys) {description, how_to_use, do_not_use, pairs_with, hook_lines, objects, tags, scene, framing, people, people_count, focus{x,y}, text_in_image, energy, tone, color, sensitive, read_by, domains, not_for, windows[{start_s,end_s,description}]}
---

# Task: describe ONE image of the video-editing asset library (file: {FILE_NAME})

The attached image is either (a) a single photo/frame, or (b) a CONTACT SHEET: a grid of frames sampled evenly across a short video clip, each tile stamped with its timestamp (hh:mm:ss.mmm). If it is a contact sheet, read the tiles in GRID READING ORDER — left to right, top to bottom (row by row) — and use the burned-in timestamp on each tile as that frame's offset in seconds. Describe what happens SEGMENT BY SEGMENT over time; do not describe the sheet as if it were one single photo.

You describe it as the `visual` block of the sidecar `image-meta/2` (English keys). The show transcript is in English, so every free-text field and all tags MUST be in English.

Reply ONLY with one JSON object — no markdown, no commentary, no extra keys — with EXACTLY these keys:

- "description": for a contact sheet, segmented by time — e.g. "0:00-0:03: ...; 0:03-0:06: ..." covering each distinct part of the clip in order. For a single image, one sentence — what is shown (who/what, action, context).
- "how_to_use": one or two sentences — which kind of cut this fits (b-roll, reaction, hook card, interlude...); for a sheet, mention which segment fits best.
- "do_not_use": when this would be a bad choice (low quality, off-topic, negative image of the guest...).
- "pairs_with": list of strings — what it combines well with (other asset kinds, moment types).
- "hook_lines": list of short English on-screen hook phrases this supports.
- "objects": list of the main objects/elements visible (union across all tiles of a sheet).
- "tags": list of lowercase English keywords (e.g. "knockout", "victory", "belts", "portrait"). Must be non-empty. For a sheet, include tags from every segment.
- "scene": one of "ring" | "studio" | "portrait" | "backstage" | "training" | "social" (dominant scene across the sheet).
- "framing": one of "close-up" | "half-body" | "full-body" | "group" (dominant framing).
- "people": list of identifiable people by name (empty list if none or not clearly identifiable). Do not identify anyone beyond what is clearly public in the image.
- "people_count": integer — number of people visible (in a single frame; for a sheet, the typical/max simultaneous count in one tile).
- "focus": {"x": 0..1, "y": 0..1} — center of the MAIN SUBJECT inside a single tile/frame (0,0 = top-left of one tile, 1,1 = bottom-right of one tile), NOT coordinates over the whole contact sheet. For a sheet, use the subject's typical position across tiles.
- "text_in_image": list of the texts visible in the image, transcribed exactly (empty list if none). Never transcribe the burned-in tile timestamps.
- "energy": one of "high" | "medium" | "low".
- "tone": list of one to three English mood words (e.g. ["intense", "dramatic"]).
- "color": "color" | "bw".
- "sensitive": empty string if safe; otherwise a short English note on the risk of a NEGATIVE image of the guest or host (campaign rule: never humiliate, defame or accuse the guest without evidence — grave offense, vulgarity, drugs = negative image; the guest telling their own story, even as a victim, is NOT negative). For a sheet, flag if ANY segment is negative.
- "read_by": leave it as an empty string (the pipeline fills it).
- "domains": list of 1 to 3 values from the enum "combat-sports" | "sports" | "business" | "finance" | "gaming" | "entertainment" | "music" | "general" — the MAIN domain FIRST (e.g. a fight photo -> ["combat-sports", "sports"]; a business-podcast still -> ["business"]).
- "not_for": list of domains where this must NOT be suggested; empty list if it fits anywhere.
- "windows": list of {"start_s": number, "end_s": number, "description": string} — ONLY for a contact sheet with distinct segments over time: one entry per segment, seconds matching the burned-in tile timestamps (tiles are sampled evenly, so segment boundaries fall between tiles). Empty list for a single image or a continuous single-scene sheet.

Do NOT include any other key — in particular NO "logos" key. Do not invent people, text, brands or events that are not visible. Be honest: if something is unclear, say so in "description" instead of guessing.
