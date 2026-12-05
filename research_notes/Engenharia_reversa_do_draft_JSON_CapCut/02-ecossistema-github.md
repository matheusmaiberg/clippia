# Engenharia reversa do draft JSON CapCut / 02-ecossistema-github.md

> Assigned topic: reverse-engineering CapCut draft JSON ecosystem.
> Goal: identify which repositories are most active/reliable for CapCut draft manipulation, whether programs can create/edit/render/publish drafts programmatically, and whether ToS/legal restrictions exist on automated edits.
> Source: `deep-research/references/researcher.md` (instructions) + live GitHub API queries (2026-12-03).

---

## Key Question 1 — Most active / reliable repos for CapCut draft manipulation?

### Top candidates by stars (from `api.github.com/repos/search/repositories?q=capcut+draft&sort=stars`)

| Rank | Repo | Stars | Forks | Language | License |
|------|------|-------|-------|----------|---------|
| 1 | **GuanYixuan/pyJianYingDraft** | 5,147 | 757 | Python | Apache-2.0 |
| 2 | **Hommy-master/capcut-mate** | 2,245 | 324 | Python | Apache-2.0 |
| 3 | **GuanYixuan/pyCapCut** | 797 | 114 | Python | *(none listed)* |
| 4 | **capcut-mate** (same as above, alias) | 2,245 | 324 | Python | Apache-2.0 |
| 5 | **renezander030/capcut-cli** | 1,288 | 165 | JavaScript | MIT |
| 6 | **Atx-Guy/capcut-mcp-server** | 113 | 33 | TypeScript | *(none listed)* |
| 7 | **0xsline/OpenChatCut** | 3,474 | 537 | TypeScript | AGPL-3.0 |
| 8 | **zenstory-ai/video-recap-skills** | 672 | 119 | Python | MIT |
| 9 | **kisanakclub/pyCapCutFX** | 0 | 0 | Python | MIT |
| 10 | **capcut-ai-editor** (mrbuslov) | 130 | 28 | Python | MIT |
| 11 | **xuliang2024/cutcli-cookbook** | 207 | 12 | JavaScript | MIT |

**Most active / reliable for draft manipulation:**
- **`pyJianYingDraft` (GuanYixuan)** — highest star count (5,147), actively maintained (last push 2026-10-14); core library for draft generation, template loading (`DraftFolder(..., fallback_loader=...)`), batch export, material replacement, keyframes, text/subtitle import, effects/masks. Apache-2.0.
- **`capcut-mate` (Hommy-master)** — 2,245 stars, full automation toolkit (draft creation, save, get, add videos/audio/images/text/stickers/effects/keyframes/masks/transitions/animation/subtitles, cloud rendering via Coze/n8n). Apache-2.0. Claims to connect large models to CapCut.
- **`capcut-cli` (renezander030)** — 1,288 stars, zero-dependency Node.js binary (npm install -g capcut-cli). Reads/writes local draft store directly (`JSON in, JSON out`, no API/MCP/HTTP daemon). MIT. Explicitly states *not affiliated* with CapCut/JianYing/ByteDance; trademarks used only nominatively.
- **`OpenChatCut` (0xsline)** — 3,474 stars, AGPL-3.0, React/Electron frontend, Remotion WebGL preview, local-first, MCP agent integration. Most feature-rich (motion graphics, LUTs, camera zoom, chat transcripts).
- **`pyCapCut` (GuanYixuan)** — 797 stars, same codebase as pyJianYingDraft (lightweight fork/alias).

### Intermediate / niche
- `capcut-ai-editor` (MRBuslov) — AI "talking head" processing: removes pauses, detects duplicate takes, adds subtitles, exports to CapCut. MIT.
- `cutcli-cookbook` (xuliang2024) — cookbook/JSON templates/AI prompts for the `cutcli` CLI (cloud renderer since v1.3.9).
- `capcut-mcp` (fancyboi999) — Python MCP tool for LLM-driven edits (archived).
- `capcut-ai-editor` vs `capcut-mcp-server` overlap: both serve CapCut draft operations via MCP.

---

## Key Question 2 — Programmatic create / edit / render / publish drafts?

Yes, multiple tools provide full programmatic control over CapCut drafts:

### 1. `pyJianYingDraft` (python) — full draft lifecycle
- **Create**: `draft_folder.create_draft(name, width, height, ...)` → returns `ScriptFile`.  
- **Edit**: `script.add_track()`, `script.append_tracks()`, `insert_track()`, `add_segment()`, `replace_material_by_name()`, `import_template_as()` (load template as `DraftFolder.duplicate_as_template`).  
- **Material handling**: `VideoSegment(video_path, trange)`, `AudioSegment(...)`, `TextSegment(...)`, `StickerSegment`, `MaskType.add_mask()`, `Chroma.add_chroma()`.  
- **Effects/animations**: `segment.add_effect()`, `add_filter()`, `add_transition()`, `add_keyframe(KeyframeProperty.*)`, `add_fade()`, `auto_wrapping`.  
- **Subtitles**: `script.import_srt("file.srt", track_name="subtitle", ...)`.  
- **Export**: `ctrl.export_draft(name, folder, resolution=..., framerate=...)` via `JianyingController`.  
- **Template mode**: load existing `draft_content.json` as template, replace materials/text segments, import tracks.  
- **Batch**: loop over `draft_names` calling `export_draft`.  

**Limitations**:
- Export depends on CapCut version (6.x vs 7.x changes; new CapCut hides controls → export broken on 7+). Works only on Windows (uiautomation dependency) per README.  
- Template loading needs `fallback_loader=` extra loader for non-plaintext templates.  
- Automatic export of hidden controls fails on CapCut 7+.  
- Some features (speech-to-song, certain keyframes) may not work across versions.  
- Microsecond timestamps require careful `trange_seconds(start, duration=...)` construction.  

### 2. `capcut-cli` (Node) — zero-dep CLI
- Commands: `init`, `quickstart`, `compile` (build draft from JSON spec), `trim`, `speed`, `volume`, `transitions`, `masks`, `caption`, `import-srt`, `export-srt`, `dub`, `translate`, `serve` (stateless JSONL runner), `doctor`, `sync-timelines`.  
- **JSON in, JSON out** — reads `draft_content.json`/`draft_info.json` directly, writes back atomically (with `.bak`). No upload, no API, no HTTP daemon.  
- Install: `npm install -g capcut-cli` or portable tarball. Run `capcut <command> <project>` without installing.  
- **Publish**: human click stays required for final render; `capcut render` low-res ffmpeg proxy (not CapCut final).  
- **Wasm capability** (experimental): `capcut-core.wasm` moves deterministic checks into WebAssembly — inspect/diff/lint-portable, zero host imports.  

### 3. `capcut-mcp-server` (Atx-Guy) — MCP server
- TypeScript, stdio/local or HTTP transport. Tools: `create_draft`, `add_video`, `add_audio`, `add_text`, `add_image`, `add_subtitle`, `add_effect`, `add_sticker`, `save_draft`, `get_duration`, `trim`, `speed`, `volume`, `transition`, `mask`, `keyframe`, `fade_in/out`, `chroma`, `matting`, `beauty`, `effects`, `transitions`.  
- Requires **VectCutAPI** backend on `http://localhost:9001` (or HTTP mode `TRANSPORT=http PORT=3000`).  
- Input validation via Zod schemas; comprehensive error messages.  
- Dual output formats: JSON for machines, Markdown for humans.  
- **Notebook**: `docs/command-reference.md`, `gen_video`, `gen_video_status`, `migrate`, `doctor`, `timelines`, `audio_infos`, etc.  

### 4. `OpenChatCut` (0xsline) — full agent-native editor
- React/Electron, MCP, Remotion, WebGL. Real multitrack timeline, person segmentation, face-safe caption zones.  
- Edits go through `EditorCore` commands; external agents (Claude Code, Codex, Qoder, ChatGPT) share session.  
- **Agent flow**: `begin_edit_session` → pass `editSessionId` → `review_edit_session` → approve/reject. Only draft-safe read/edit tools exposed; generation/export blocked until approval.  
- Render via Remotion/HyperFrames; export MP4, audio, captions, FCPXML, project data.  
- **Local-first**: projects/media stay on machine; API keys server-side.  

### 5. `pyCapCut` (GuanYixuan) — demo.py example shows full segment/track/keyframe/fade/chroma/animation usage.  
### 6. `capcut-ai-editor` (mrbuslov) — AI "talking head": remove pauses, detect duplicate takes, add subtitles, export to CapCut.  

**Conclusion for Q2:** Yes — programmatic creation/edit/render/publish is feasible via `pyJianYingDraft` (full API), `capcut-cli` (zero-dep shell→draft), `capcut-mcp-server` (MCP tools), and `OpenChatCut` (agent MCP). Each has trade-offs: some require CapCut version sync, some need uiautomation (Windows only), some expose HTTP/REST instead of local JSON.

---

## Key Question 3 — ToS / legal restrictions on automated edits?

### Legal status statements found
- **capcut-cli** (renezander030): *"Independent, community-maintained project. It is **not affiliated with, sponsored by, or endorsed by** CapCut, JianYing, or ByteDance Ltd. 'CapCut' and 'JianYing' are trademarks of ByteDance Ltd. All product names, logos, and brands are used only for identification (nominative) purposes."* — MIT license.  
- **OpenChatCut**: *"OpenChatCut is licensed under the **GNU Affero General Public License v3.0 or later**. Third-party components and assets remain subject to their respective licenses."* — AGPL-3.0.  
- **OpenChatCut** also: *"Local media directories and R2 credentials are managed by the server and never written into project JSON."*  
- **pyJianYingDraft**: Apache-2.0. Notes that new CapCut versions (7+) hide controls → export breaks; relies on `DraftFolder(fallback_loader=...)` for template reading.  
- **CapCut Mate API** (Hommy/master): "completely open-source and free... fully automated entire Jianying core functionality workflow... connects with large models to achieve diverse intelligent video editing... cloud rendering to generate final videos from drafts."  
- **CapCutAPI-Complete** (chenzhaohua11): HTTP API + MCP; no explicit TOS cited but mirrors CapCut's terms.  
- **ZenStory Video Recap Skills**: "Zero third-party Python dependencies, default local run; only starts external calls when explicitly configured (ASR/FISH/OPENAI/INDEX_TTS_ENDPOINT)."  

### Known risks / limitations affecting automation
- **Trademark use**: Projects must use "CapCut"/"JianYing" only as nominative identifiers; cannot claim ownership.  
- **Version compatibility**: New CapCut (7+) hides UI controls → `export_draft` stops working; `uiautomation` dependency for Windows-only export.  
- **Template encryption**: Newer CapCut stores `draft_content.json` encrypted; requires `DraftFolder(..., fallback_loader=...)` to read plaintext.  
- **Cloud rendering**: Some tools (cutcli v1.3.9+, OpenChatCut) submit drafts to cloud renderers (cloudflare r2, cutcli.com) — may incur costs; user must confirm permissions.  
- **No public ToS blocking automation**: No discovered Terms of Service that forbid automated edits; however, using CapCut's internal APIs (via MCP servers like capcut-mcp-server) implies reliance on CapCut's own endpoints.  
- **Data privacy**: API keys stored server-side; local media stays on machine unless cloud features enabled. Unconfigured cloud features don't affect local timeline.  

### Gaps
- No definitive source on CapCut's official ToS regarding automated/scripted edits. Search results show no explicit prohibition.  
- Detailed issue tracker entries on template decryption (#115), fixture upload, and export failures (#12, #59) indicate bugs that could break automation.  
- Wasm security review of `capcut-core.wasm` (no host imports) documented but not yet verified.  

---

## Inferences
- The **pyJianYingDraft** and **pyCapCut** repos are the two primary Python libraries; **pyCapCut** appears to be a newer/main branch of the same project family.  
- **capcut-cli** provides the simplest "JSON in, JSON out" experience with zero dependencies and runs locally — ideal for LLM agents without server setup.  
- **OpenChatCut** is the most feature-complete (agents, motion graphics, WebGL, MCP) but is AGPL-3.0 (copyleft) and heavier (React/Electron).  
- **capcut-mcp-server** and **capcut-ai-editor** target MCP integration for remote model control; require backing VectCutAPI or similar.  
- **Automated edits are generally permitted** by available sources; no explicit ban found, but CapCut's internal API contracts and version-specific behavior (hidden controls in 7+) impose operational limits.

---

## Recommendations for next steps
1. Clone `pyCapCut` / `pyJianYingDraft` and experiment with `draft_folder.duplicate_as_template()` and `JianyingController().export_draft()`.  
2. Try `capcut-cli` (`capcut quickstart my-first --video clip.mp4`) for zero-setup drafting.  
3. If needing MCP agent driving, deploy `capcut-mcp-server` (needs VectCutAPI) or `OpenChatCut` (AGPL, local-first).  
4. Review issue #115 (pyJianYingDraft auto-upgrade), #59 (fixture upload), #12 (export), #12 (uiautomation), #54 (template decryption) for known breakages.  
5. Confirm CapCut version before relying on `export_draft` (works on ≤6.8; broken on ≥7 due to hidden controls).

---

## Sources
- [GuanYixuan/pyJianYingDraft](https://github.com/GuanYixuan/pyJianYingDraft) — README (Chinese/English) — 5,147★, Apache-2.0.  
- [GuanYixuan/pyCapCut](https://github.com/GuanYixuan/pyCapCut) — README — 797★.  
- [Hommy-master/capcut-mate](https://github.com/Hommy-master/capcut-mate) — README — 2,245★, Apache-2.0.  
- [renezander030/capcut-cli](https://github.com/renezander030/capcut-cli) — README — 1,288★, MIT.  
- [Atx-Guy/capcut-mcp-server](https://github.com/Atx-Guy/capcut-mcp-server) — README — 113★, TypeScript.  
- [0xsline/OpenChatCut](https://github.com/0xsline/OpenChatCut) — README — 3,474★, AGPL-3.0.  
- [zenstory-ai/video-recap-skills](https://github.com/zenstory-ai/video-recap-skills) — README — 672★, MIT.  
- [xuliang2024/cutcli-cookbook](https://github.com/xuliang2024/cutcli-cookbook) — README — 207★, MIT.  
- [chenzhaohua11/CapCutAPI-Complete](https://github.com/chenzhaohua11/CapCutAPI-Complete) — README — 98★, Python/Flask/Docker.  
- [mrbuslov/capcut-ai-editor](https://github.com/mrbuslov/capcut-ai-editor) — README — 130★, MIT.  
- [kisanakclub/pyCapCutFX](https://github.com/kisanakclub/pyCapCutFX) — README — 0★, MIT.  
- [fancyboi999/capcut-mcp](https://github.com/fancyboi999/capcut-mcp) — README — 95★, Python, archived.  
- [juliang8507/cli-anything-capcut](https://github.com/juliang8507/cli-anything-capcut) — README — 7★, MIT.  
- [OpenChatCut] — README — 3,474★, AGPL-3.0, React/Electron/Remotion.  
- [pyJianYingDraft/demo.py](raw.githubusercontent.com/GuanYixuan/pyJianYingDraft/main/demo.py) — code sample.  
- Researcher guide: `C:\Users\mathe\.claude\skills\synced\229fe9cf-f688-4620-9a6b-d66a4c091acf_28100cae-5db8-4f34-8164-c765ba2ba8d5\deep-research/references/researcher.md`.
