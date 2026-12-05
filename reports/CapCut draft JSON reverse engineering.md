# CapCut draft JSON reverse engineering

**Title:** CapCut draft JSON reverse engineering
**Date:** 2026-12-03
**Working directory:** C:\Users\mathe\Videos\clipping

---

## 1. What is "draftjson" for CapCut?

CapCut stores its unpublished edits in **local draft files** (`draft_content.json`, `draft_info.json`, `draft_meta_info.json`, `materials/`) organized in a directory‑based structure. Starting with **CapCut v11**, the `draft_info.json` payload is **encrypted** (the file is serialized, then wrapped by an emulated RSA‑SHA256 VM produced by `libmetasec_ov.so`). A malformed draft (e.g., array/string/null/object instead of a valid JSON object) is refused *before* any read – saving such a draft would simply overwrite the user’s file with nothing. The draft therefore consists of a strict structural schema (see §2) and is validated against a fixed set of rules.

> Both aspects were covered: CapCut's own draft JSON format **and** external GitHub projects/tooling that manipulate these drafts.

---

## 2. Draft JSON format & validation (from `03-engenharia-reversa.md`)

### 2.1 Core components
| Layer | Technology | Role |
|-------|-----------|------|
| Native core | C++/Qt6, launcher `CapCut.exe`, DLLs (`cccreator.dll`, `videoeditor.dll`, `VECreator.dll`, `lens.dll`, `lynx.dll`) | Media processing, signing, VIP draft subsystem |
| JavaScript / Lynx UI | `lynx_core.js`, CEF webview, ffmpeg libs (`avcodec-61`, `avformat-61`, `svt_av1`, `jxl`, `dav1d`) | Render UI, timeline, high‑level effects |
| Node / Bun AI agent runtime | `bun.exe`, `runtime/app-server.mjs`, `common-agent-tool-worker.mjs` | Three Node‑API addons: `videoeditor_addon.node` (timeline/canvas mutation, ~850 method names), `agent_runtime_addon.node`, `ttnet_frontier_addon.node` (TTNet networking) |
| Java DEX side | `SignChecker` (SHA256withRSA), `SecModuleInit` (`com.vega.launcher.sec`), app id 3006, client‑version 503, Base64 license | Resource signing, RSA key management |

### 2.2 Encryption (v11+)
- From CapCut v11 onward, **`draft_info.json` is encrypted**. The JSON is serialized and passed through `libmetasec_ov.so`, which runs an **emulated VM** to produce well‑formed RSA‑SHA256 signatures.
- Signature shape per frame: `{ "frametype": ..., "lid": ..., "signinfo": "<hex>", "signvalue": "<SHA‑256>", "signversion": "1.0" }`.
- Offline verification is done with the **unidbg harness**: `init → true`, session handle `304791552`, `frameSign` returns the above tuple.
- Keys: four hardcoded public RSA keys embedded in both Java DEX and `libres_pool.so`:
  - `NETWORK` – 1024‑bit
  - `COMMERCE_INFO` – 2048‑bit
  - `VIP_MATERIAL` – 1024‑bit
  - `AI_CREATOR_MATERIAL` – 1024‑bit
- Draft generation itself does **not** sign the JSON; it merely creates the structured object that is later signed for anti‑tamper purposes.

### 2.3 Structural validation (DRAFT_FORMAT.md contract)
- **45 material buckets** (video, audio, image, sticker, mask, chroma, text, fade, etc.).
- Timeline rules: no overlapping segments, source ranges bounded by media duration, audio/video material type constraints, `speeds` required per video/audio segment, separate `audio_fades` bucket, `check_flag` bitmask for text styles, `render_index` per track type.
- Rejection examples: video‑as‑audio / audio‑as‑video mismatches, still image classified as `photo` with 3‑hour duration, missing `speeds`, null tracks.
- Malformed input (array, string, null, non‑object) is refused outright before reading.

### 2.4 Tooling for creating/editing drafts
- **`pyJianYingDraft`** (GuanYixuan/pyJianYingDraft, Apache‑2.0, 5,147★): full API – `create_draft()`, `add_track()`, `append_tracks()`, `insert_track()`, `add_segment()`, `replace_material_by_name()`, `import_template_as()`, `export_draft()`, batch loop over `draft_names`.
- **`capcut-cli`** (renezander030/capcut-cli, MIT, 1,288★): zero‑dependency Node binary; reads/writes `draft_content.json`/`draft_info.json` directly (JSON in, JSON out), no API/HTTP daemon.
- **`capcut-mcp-server`** (Atx-Guy/capcut-mcp-server, TypeScript, 113★): MCP tools (`create_draft`, `add_video`, …), requires a backing `VectCutAPI` HTTP service.
- **`OpenChatCut`** (0xsline/OpenChatCut, AGPL‑3.0, 3,474★): full agent‑native editor (React/Electron, Remotion WebGL, person segmentation, face‑safe captions), MCP flow, local‑first.

### 2.5 Known bugs / gaps
- Export breaks on CapCut **≥ 7** because new controls are hidden (needs `fallback_loader=` for templates).
- Template decryption (#115 issue), fixture upload (#59), export failures (#12), uiautomation dependency (Windows only), microsecond timestamps handling.
- Wasm security review of `capcut-core.wasm` (no host imports documented but unverified).

---

## 3. GitHub ecosystem overview (from `02-ecossistema-github.md`)

| Rank | Repo | Stars | Forks | Language | License | Notes |
|------|------|-------|-------|----------|---------|-------|
| 1 | **GuanYixuan/pyJianYingDraft** | 5,147 | 757 | Python | Apache‑2.0 | Primary library for draft generation, templates, batch export, material replacement, keyframes, text/SRT import, effects/masks/transitions/animation. Last push 2026‑10‑14. |
| 2 | **Hommy-master/capcut-mate** | 2,245 | 324 | Python | Apache‑2.0 | Full automation toolkit incl. cloud rendering via Coze/n8n; connects large models. |
| 3 | **capcut-mate** (alias) | 2,245 | 324 | Python | Apache‑2.0 | Same as above. |
| 4 | **renezander030/capcut-cli** | 1,288 | 165 | JavaScript | MIT | Zero‑dep Node CLI; JSON in/out; not affiliated with CapCut/JianYing/ByteDance. |
| 5 | **Atx-Guy/capcut-mcp-server** | 113 | 33 | TypeScript | – | MCP server (11 tools), needs VectCutAPI backend. |
| 6 | **0xsline/OpenChatCut** | 3,474 | 537 | TypeScript | AGPL‑3.0 | Most feature‑rich (motion graphics, LUTs, camera zoom, chat transcripts); React/Electron/Remotion. |
| 7 | **zenstory-ai/video-recap-skills** | 672 | 119 | Python | MIT | ASR/FISH/OPENAI/INDEX_TTS_ENDPOINT driven. |
| 8 | **kisanakclub/pyCapCutFX** | 0 | 0 | Python | MIT | None yet. |
| 9 | **capcut-ai-editor** (mrbuslov) | 130 | 28 | Python | MIT | AI “talking head”: removes pauses, detects duplicates, adds subtitles. |
| 10 | **xuliang2024/cutcli-cookbook** | 207 | 12 | JavaScript | MIT | Cookbook/JSON templates/AI prompts for cutcli cloud renderer. |

Other notable mentions: `capcut-ai-editor` (MRBuslov), `juliang8507/cli-anything-capcut`, `chenzhaohua11/CapCutAPI-Complete`, `fancyboi999/capcut-mcp`, `OpenChatCut` (duplicate entry).

### Key findings
- **Most active/reliable for draft manipulation:** `pyJianYingDraft` (5.1k★) and `capcut-mate` (2.2k★) provide full lifecycle APIs.
- **Programmatic create/edit/render/publish:** Yes via `pyJianYingDraft` (ScriptFile API), `capcut-cli` (compile/serve/render), `capcut-mcp-server` (MCP tools), `OpenChatCut` (EditorCore sessions). Trade‑offs: export broken on CapCut ≥ 7; Windows‑only for uiautomation export; template decryption needs `fallback_loader=`.
- **No explicit ToS ban** on automated edits; all major projects state they are independent or nominatively use trademarks. Risk areas: version drift (template encryption, hidden controls), cloud render costs, AGPL copyleft for OpenChatCut.

---

## 4. How to inspect binary code / network calls (from `03-engenharia-reversa.md`)

- **Static analysis:** Ghidra/IDA Pro on `.exe/.dll/.so`; `jadx -d` on Android APK; Python stacks `lief` + `capstone` to parse relocations, handler tables, VM interpreters. Confirmed handler table at **0x1c7930** – 400 slots, 372 unique handlers, 48‑byte direct‑threaded dispatch.
- **Dynamic debugging:** x64dbg (Win) or lldb/gdb (macOS/Linux) stepping the launcher and DLLs; attach to running process; inspect registers, JNI calls.
- **Frida hooking:**
  - Hook `JNI_OnLoad` + `k.a()` dispatcher in `libmetasec_ov.so`.
  - Hook SWIG binding `isVipDraft(String)` → boolean return.
  - Intercept outbound HTTP to dump headers (`X-Argus`, `X-Gorgon`, `X-Ladon`, `X-Khronos`) via Cronet path (`libsscronet.so` → `addSecurityFactor`).
- **Network endpoints observed:**
  - `/commerce/v1`, `/commerce/v3`
  - `/lv/v1` (get_sami_token, voice_clone_condition)
  - `/storyboard_agent/v1` (ai_lab/generate_template)
  - `/benefits/batch_get_user_benefit`
  - `/lv/v1/get_sami_token`
  - `/commerce/v1/benefits/batch_get_user_benefit`
- **Offline signature reproduction:** unidbg harness output `init → true`, session handle `304791552`, `frameSign({frametype, lid, signinfo, signvalue, signversion})` matches the expected struct.
- **Toolchain summary:** Ghidra/IDA/lief/capstone (static) + x64dbg/Frida/jadx/Electron DevTools (dynamic) + Wireshark/mitmproxy (network capture).

---

## 5. End‑to‑end CapCut automation & editing workflow (from `04-automacao-workflow.md`)

Four viable paths:

1. **`pyJianYingDraft`** – full ScriptFile API: create draft, add/append/insert tracks, add segments, replace material by name, import template, export draft, batch export. Works on Windows (uiautomation) and requires `fallback_loader=` for non‑plaintext templates.
2. **`capcut-cli`** – zero‑dependency Node binary: `capcut quickstart my-first --video clip.mp4`, `capcut trim`, `speed`, `volume`, `transitions`, `masks`, `caption`, `import-srt`, `export-srt`, `dub`, `translate`, `serve`. Reads/writes `draft_content.json`/`draft_info.json` atomically (writes `.bak`). Human click still needed for final render; low‑res ffmpeg proxy only.
3. **`capcut-mcp-server`** – MCP tools (`create_draft`, `add_video`, …) exposing JSON for machines; requires a back‑end `VectCutAPI` (HTTP on localhost:9001 or mode `TRANSPORT=http PORT=3000`). Needs Zod schemas.
4. **`OpenChatCut`** – React/Electron full agent editor with MCP, Remotion/HyperFrames render, person segmentation, face‑safe captions; edits go through `begin_edit_session` → `editSessionId` → `review_edit_session` → approve/reject. Local‑first, API keys server‑side.

### Limitations
- New CapCut **7+** hides controls → `export_draft` stops working; relies on `fallback_loader=`.
- Some features (speech‑to‑song, certain keyframes) may not work across versions.
- Microsecond timestamps need careful `trange_seconds(start, duration)`.
- Cloud rendering (cloudflare r2, cutcli.com) incurs cost; user must confirm permissions.

---

## 6. Legal / ToS & reverse‑engineering considerations

- **DISCLAIMER.md** (raw.githubusercontent.com/hoanglongggggggggg/CAPCUT-OVERSEAS-19.2.0_vmp_reverse-engineering/main/DISCLAIMER.md): research/educational only, **does NOT redistribute proprietary binaries**, no validated exploit, no bypass of paid entitlements, explicitly debunks "unlock" claims. Repository is security research documentation.
- **ZapCut** (github.com/DOCKERNOIN-VibeCoding/ZapCut) is an independent project unrelated to CapCut; states it is clean‑room and does not use CapCut assets.
- **Brazil:** "engenharia reversa" may be allowed for interoperability under certain conditions but **not** for circumventing copy protection or commercial exploitation. Keep findings private; do not release tools that facilitate ToS violation or piracy.
- **CapCut API** (via MCP servers) implies reliance on CapCut's own endpoints; no discovered ToS banning automation, but internal contracts and version‑specific behavior (hidden controls in 7+) impose operational limits.
- **Data privacy:** API keys stored server‑side; local media stays on machine unless cloud features enabled.

---

## 7. Recommendations & next steps

1. Clone `pyCapCut` / `pyJianYingDraft` and experiment with `draft_folder.duplicate_as_template()` and `JianyingController().export_draft()`.
2. Try `capcut-cli` (`capcut quickstart my-first --video clip.mp4`) for zero‑setup drafting.
3. If needing MCP agent driving, deploy `capcut-mcp-server` (requires VectCutAPI) or `OpenChatCut` (AGPL, local‑first).
4. Review issue tracker: #115 (auto‑upgrade), #59 (fixture upload), #12 (export), #12 (uiautomation), #54 (template decryption), #59 (fixture upload).
5. Verify CapCut version before relying on `export_draft` (works ≤ 6.8; broken on ≥ 7 due to hidden controls).
6. Always obtain CapCut binaries you legally own; avoid publishing modified APKs or tools that bypass paid features; cite findings responsibly.

---

## 8. Sources

- [GuanYixuan/pyJianYingDraft](https://github.com/GuanYixuan/pyJianYingDraft) — README, 5,147★, Apache‑2.0.
- [GuanYixuan/pyCapCut](https://github.com/GuanYixuan/pyCapCut) — README, 797★.
- [Hommy-master/capcut-mate](https://github.com/Hommy-master/capcut-mate) — README, 2,245★, Apache‑2.0.
- [renezander030/capcut-cli](https://github.com/renezander030/capcut-cli) — README, 1,288★, MIT.
- [Atx-Guy/capcut-mcp-server](https://github.com/Atx-Guy/capcut-mcp-server) — README, 113★, TypeScript.
- [0xsline/OpenChatCut](https://github.com/0xsline/OpenChatCut) — README, 3,474★, AGPL‑3.0.
- [zenstory-ai/video-recap-skills](https://github.com/zenstory-ai/video-recap-skills) — README, 672★, MIT.
- [xuliang2024/cutcli-cookbook](https://github.com/xuliang2024/cutcli-cookbook) — README, 207★, MIT.
- [chenzhaohua11/CapCutAPI-Complete](https://github.com/chenzhaohua11/CapCutAPI-Complete) — README, 98★.
- [mrbuslov/capcut-ai-editor](https://github.com/mrbuslov/capcut-ai-editor) — README, 130★, MIT.
- [jianying-mcp DRAFT_FORMAT.md](https://github.com/Ppppan9/jianying-mcp/blob/main/docs/DRAFT_FORMAT.md).
- Researcher guide: `C:\Users\mathe\.claude\skills\synced\229fe9cf-f688-4620-9a6b-d66a4c091acf_28100cae-5db8-4f34-8164-c765ba2ba8d5\deep-research/references/researcher.md`.
- CAPCUT-OVERSEAS docs: `CAPCUT-OVERSEAS-19.2.0_vmp_reverse-engineering` main/docs/02-offline-signing.md, 03-ondevice-protection.md, 04-commerce-and-cloud.md, DISCLAIMER.md.
- ZapCut CLAUDE.md/LICENSE.

---

*Report saved to:* `C:\Users\mathe\Videos\clipping\reports\CapCut draft JSON reverse engineering.md`
