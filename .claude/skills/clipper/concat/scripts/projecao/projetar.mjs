// Núcleo de projeção Concat — fonte única consumida pelos adapters.
// Sem dependências (Node/Bun/browser): só transforma objetos já carregados.
//
// Entradas aceitas:
//   - projetarTimeline(tl, F)  re-exportado de ../projecao_timeline.mjs
//     (payload de timeline_read; F = {lane,kind,janela,refs}).
//   - projetarDocumento(doc, opts)  documento de project_get ou project.concat
//     ({sequences,lanes,items,media,view} ou {project:{...}}).
//     Projeta a timeline ATIVA (view.showing) ou opts.timelineId — completa,
//     sem binário de mídias nem itens das outras timelines.
//     opts: { timelineId, tps=705600000, collapseTextStyles=true, maxTextChars=80 }
//
// Contrato de saída (estável p/ IA): toda lane/clip da timeline alvo 1x,
// tempos em segundos, efeitos com package+params, keyframes de picture,
// fades de sound, estilo de título resumido e shadow normalizado
// (ausente no storage = default true da assinatura).

export { projetarTimeline } from "../projecao_timeline.mjs";

const TPS_DEFAULT = 705600000;
const r3 = (n) => (typeof n === "number" && Number.isFinite(n) ? Math.round(n * 1000) / 1000 : null);
const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);

function textosDe(result) {
  if (!result || typeof result !== "object") return null;
  if (typeof result.content === "string") return result.content;
  const partes = [];
  for (const c of result.content || []) {
    if (typeof c === "string") partes.push(c);
    else if (c && typeof c === "object" && (c.type === "text" || c.type === undefined) && typeof c.text === "string") partes.push(c.text);
  }
  return partes.length ? partes.join("") : null;
}

function escalaDeTempo(items, tps) {
  let maxAbs = 0;
  for (const it of Object.values(items)) {
    for (const k of ["start", "len", "offset"]) {
      const v = it?.[k];
      if (typeof v === "number") maxAbs = Math.max(maxAbs, Math.abs(v));
    }
  }
  // Documento Concat guarda ticks (bilhões); payload já em segundos fica < 1e6.
  return maxAbs > 1e6 ? 1 / tps : 1;
}

function kindDe(item, media) {
  const content = item?.content && typeof item.content === "object" ? item.content : {};
  if ("media" in content) {
    const mid = typeof content.media === "string" ? content.media : content.media?.media;
    return media[mid]?.kind || "media";
  }
  if ("title" in content) return "text";
  if ("shape" in content) return "shape";
  if ("effect" in content || "layer" in content) return "effect";
  return Object.keys(content)[0] || "?";
}

function nomeDe(item, media) {
  if (item?.name) return item.name;
  const content = item?.content || {};
  if (content.title?.content) return content.title.content;
  const mid = typeof content.media === "string" ? content.media : content.media?.media;
  return media[mid]?.name || null;
}

function fxResumido(lista) {
  if (!Array.isArray(lista)) return [];
  return lista.map((f) => {
    if (typeof f === "string") return { package: f };
    const o = { package: f.package || f.id || f.name || "?" };
    if (f.params && typeof f.params === "object") o.params = f.params;
    else if (f.keys && typeof f.keys === "object") o.params = f.keys;
    return o;
  });
}

function pictureResumida(pic, fator, maxTextChars) {
  if (!pic || typeof pic !== "object") return {};
  const o = {};
  const scale = pic.scale;
  if (typeof scale === "number") o.scale = r3(scale);
  else if (scale && typeof scale === "object") {
    o.scale = r3(scale.value ?? null);
    if (Array.isArray(scale.keys)) {
      o.scale_keys = scale.keys.map((k) => ({ at_source_s: r3((num(k.at) ?? 0) * fator), value: r3(k.value) }));
    }
  }
  if (num(pic.offset_x) != null) o.offset_x = r3(pic.offset_x);
  if (num(pic.offset_y) != null) o.offset_y = r3(pic.offset_y);
  if (num(pic.stretch_x) != null) o.stretch_x = r3(pic.stretch_x);
  if (num(pic.opacity) != null) o.opacity = r3(pic.opacity);
  if (pic.blend) o.blend = pic.blend;
  const motion = pic.motion && typeof pic.motion === "object" ? pic.motion : null;
  if (motion) {
    const m = {};
    for (const fase of ["enter", "exit"]) {
      const v = motion[fase];
      if (v && typeof v === "object") m[fase] = { name: v.name ?? null, len_s: r3((num(v.len) ?? 0) * fator) };
    }
    if (Object.keys(m).length) o.motion = m;
  }
  return o;
}

function tituloResumido(t, maxTextChars) {
  if (!t || typeof t !== "object") return null;
  const wl = t.word_looks && typeof t.word_looks === "object" ? t.word_looks : {};
  const estados = {};
  for (const nome of ["spoken", "said", "keyword", "upcoming", "otherLine"]) {
    const s = wl[nome];
    if (!s || typeof s !== "object") continue;
    estados[nome] = {
      ...(s.color ? { color: s.color } : {}),
      ...(num(s.opacity) != null ? { opacity: r3(s.opacity) } : {}),
      ...(s.plate ? { plate: s.plate } : {}),
      ...(s.stroke_color ? { stroke_color: s.stroke_color } : {}),
    };
  }
  return {
    texto: t.content != null ? String(t.content).replace(/\s+/g, " ").slice(0, maxTextChars) : null,
    ...(t.font_family ? { font: t.font_family } : {}),
    ...(num(t.font_size) != null ? { size: r3(t.font_size) } : {}),
    ...(num(t.font_weight) != null ? { weight: t.font_weight } : {}),
    ...(t.case ? { case: t.case } : {}),
    ...(t.color ? { color: t.color } : {}),
    ...(t.background || t.plate ? { background: t.background || t.plate } : {}),
    ...(num(t.stroke_width) != null ? { stroke_width: t.stroke_width } : {}),
    ...(t.stroke_color ? { stroke_color: t.stroke_color } : {}),
    shadow: t.shadow ?? true, // ausente no storage = default true (assinatura)
    ...(num(t.max_width) != null ? { max_width: r3(t.max_width) } : {}),
    palavras: Array.isArray(t.words) ? t.words.length : 0,
    ...(Object.keys(estados).length ? { word_looks: estados } : {}),
    ...(wl.motion ? { motion: wl.motion } : {}),
  };
}

function clipDetalhado(id, item, media, fator, maxTextChars) {
  const content = item?.content && typeof item.content === "object" ? item.content : {};
  const mid = typeof content.media === "string" ? content.media : content.media?.media;
  const start = (num(item?.start) ?? 0) * fator;
  const dur = (num(item?.len) ?? 0) * fator;
  const sound = item?.sound && typeof item.sound === "object" ? item.sound : {};
  const clip = {
    id,
    kind: kindDe(item, media),
    start: r3(start),
    end: r3(start + dur),
    dur: r3(dur),
    media: mid ? media[mid]?.name || null : null,
    sourceStart: r3((num(item?.offset) ?? 0) * fator),
  };
  const nome = nomeDe(item, media);
  if (nome && !content.title) clip.nome = String(nome).replace(/\s+/g, " ").slice(0, maxTextChars);
  const pic = pictureResumida(item?.picture, fator, maxTextChars);
  if (Object.keys(pic).length) clip.picture = pic;
  const effects = fxResumido(item?.effects);
  if (effects.length) clip.effects = effects;
  const filters = fxResumido(item?.filters);
  if (filters.length) clip.filters = filters;
  const snd = {};
  if (num(sound.volume) != null) snd.volume = r3(sound.volume);
  if (sound.muted) snd.muted = true;
  if (num(sound.fade_in) != null) snd.fade_in_s = r3(sound.fade_in * fator);
  if (num(sound.fade_out) != null) snd.fade_out_s = r3(sound.fade_out * fator);
  if (Object.keys(snd).length) clip.sound = snd;
  if (item?.link) clip.link = item.link;
  const titulo = tituloResumido(content.title, maxTextChars);
  if (titulo) clip.titulo = titulo;
  if (content.shape && typeof content.shape === "object") clip.shape = content.shape;
  return clip;
}

function assinaturaEstilo(clip) {
  const { titulo, picture } = clip;
  if (!titulo) return null;
  return JSON.stringify({
    texto: undefined,
    font: titulo.font, size: titulo.size, weight: titulo.weight, case: titulo.case,
    color: titulo.color, background: titulo.background ?? "", stroke_width: titulo.stroke_width,
    stroke_color: titulo.stroke_color, shadow: titulo.shadow, max_width: titulo.max_width,
    word_looks: titulo.word_looks || null, motion: titulo.motion || null,
    offset_y: picture?.offset_y ?? null,
  });
}

export function projetarDocumento(docInput, opts = {}) {
  const doc = docInput?.project && typeof docInput.project === "object" ? docInput.project : docInput || {};
  const sequences = doc.sequences && typeof doc.sequences === "object" ? doc.sequences : {};
  const lanesDoc = doc.lanes && typeof doc.lanes === "object" ? doc.lanes : {};
  const items = doc.items && typeof doc.items === "object" ? doc.items : {};
  const media = doc.media && typeof doc.media === "object" ? doc.media : {};
  const tps = num(opts.tps) ?? TPS_DEFAULT;
  const maxTextChars = num(opts.maxTextChars) ?? 80;
  const collapse = opts.collapseTextStyles !== false;

  let ativa = opts.timelineId || doc.view?.showing || null;
  if (ativa && !sequences[ativa]) {
    const achada = Object.keys(sequences).find(
      (id) => id.toLowerCase() === String(ativa).toLowerCase() || (sequences[id]?.name || "").toLowerCase().includes(String(ativa).toLowerCase()),
    );
    ativa = achada || ativa;
  }
  if (!ativa || !sequences[ativa]) ativa = Object.keys(sequences)[0] || null;

  const avisos = [];
  if (!ativa) avisos.push("documento sem sequences; projeção vazia");
  const fator = escalaDeTempo(items, tps);
  const seqLanes = Object.entries(lanesDoc)
    .filter(([, l]) => l && l.sequence === ativa)
    .sort((a, b) => String(a[1].order || "").localeCompare(String(b[1].order || "")));

  const laneIds = new Set(seqLanes.map(([id]) => id));
  const porLane = new Map(seqLanes.map(([id, l]) => [id, { id, order: l.order ?? null, kindsComClips: l.captions ? "captions" : null, clips: [], styleGroups: [] }]));
  for (const [id, item] of Object.entries(items)) {
    const laneId = item?.lane;
    if (!laneIds.has(laneId)) continue;
    porLane.get(laneId).clips.push(clipDetalhado(id, item, media, fator, maxTextChars));
  }

  let total = 0;
  let maxEnd = 0;
  const contagens = {};
  for (const lane of porLane.values()) {
    lane.clips.sort((a, b) => a.start - b.start);
    total += lane.clips.length;
    for (const c of lane.clips) maxEnd = Math.max(maxEnd, c.end ?? 0);
    if (collapse) {
      const grupos = new Map();
      const slim = [];
      for (const c of lane.clips) {
        const sig = c.kind === "text" && (c.titulo?.palavras ?? 0) >= 1 ? assinaturaEstilo(c) : null;
        if (!sig) { slim.push(c); continue; }
        if (!grupos.has(sig)) grupos.set(sig, { assinatura: JSON.parse(sig), ids: [] });
        grupos.get(sig).ids.push(c.id);
        const { titulo, ...resto } = c;
        slim.push({ ...resto, texto: titulo.texto, keyword: titulo.palavras > 0 && undefined });
      }
      lane.clips = slim.map((c) => {
        const { keyword, ...semKeyword } = c;
        return semKeyword;
      });
      lane.styleGroups = [...grupos.values()];
      if (!lane.styleGroups.length) delete lane.styleGroups;
    }
    const chave = `${lane.id}`;
    contagens[chave] = lane.clips.length;
  }

  const outras = Object.entries(sequences)
    .filter(([id]) => id !== ativa)
    .map(([id, s]) => {
      const lanesDaSeq = new Set(Object.entries(lanesDoc).filter(([, l]) => l && l.sequence === id).map(([lid]) => lid));
      const n = Object.values(items).filter((it) => lanesDaSeq.has(it?.lane)).length;
      return { id, nome: s?.name ?? null, clips: n };
    });

  return {
    timeline: { id: ativa, nome: sequences[ativa]?.name ?? null, duration_s: r3(maxEnd) },
    total_clips: total,
    lanes: [...porLane.values()],
    outras_timelines: outras,
    contagens: { porLane: contagens, midiasNoDoc: Object.keys(media).length },
    avisos,
  };
}

// Utilitário p/ adapters: extrai o texto JSON de um result de tool nos formatos usuais.
export function extrairTextoResult(result) {
  return textosDe(result);
}
