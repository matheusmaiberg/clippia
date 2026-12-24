// Projeção filtrada de timeline_read. Uso dentro do execute do Concat:
//   const proj = await import("./projecao_timeline.mjs"); // ou cole a função
//   return proj.projetarTimeline(tl, F);
// F = { lane: null, kind: null, janela: null, refs: null }  (filtros combinam com AND)
// Nunca retorne `tl` cru nem `tl.media` inteiro: só o objeto projetado.

export function projetarTimeline(tl, F = {}) {
  const r3 = (n) => (typeof n === "number" ? Math.round(n * 1000) / 1000 : null);
  const T = tl.timeline || {};
  const tracks = T.tracks || tl.tracks || [];
  const allClips = T.clips || tl.clips || [];
  const refs = F.refs ? new Set(F.refs) : null;
  const passa = (c) =>
    (!F.lane || c.track === F.lane) &&
    (!F.kind || c.kind === F.kind) &&
    (!F.janela || (c.start < F.janela[1] && c.end > F.janela[0])) &&
    (!refs || refs.has(c.id));
  const included = allClips.filter(passa);
  const mediaName = (id) => (tl.media || []).find((m) => m.id === id)?.name ?? null;
  const efeitosDe = (c) =>
    [...(c.effects || c.videoEffects || []), ...(c.audioFilters || [])]
      .map((e) => (typeof e === "string" ? e : e.package || e.id || e.name))
      .filter(Boolean);
  const projClip = (c) => {
    const mid = typeof c.media === "string" ? c.media : c.media?.id;
    const textoBruto =
      typeof c.text === "string"
        ? c.text
        : (c.text?.content ?? c.content?.title?.content ?? null);
    return {
      id: c.id,
      kind: c.kind,
      start: r3(c.start),
      end: r3(c.end),
      dur: r3(c.duration ?? c.dur),
      media: (typeof c.media === "object" ? c.media?.name : null) || (mid ? mediaName(mid) : null) || c.name || null,
      ...(c.sourceStart != null ? { sourceStart: r3(c.sourceStart) } : {}),
      ...(c.speed != null ? { speed: r3(c.speed) } : {}),
      ...((c.scale ?? c.transform?.scale ?? c.picture?.scale) != null
        ? { scale: r3(c.scale ?? c.transform?.scale ?? c.picture?.scale) }
        : {}),
      ...(c.volume != null ? { volume: r3(c.volume) } : {}),
      ...(textoBruto ? { texto: String(textoBruto).replace(/\s+/g, " ").slice(0, 80) } : {}),
      effects: efeitosDe(c),
    };
  };
  const laneIds = [...new Set(included.map((c) => c.track))].sort(
    (a, b) => ((tracks.find((t) => t.id === a)?.index ?? 999) - (tracks.find((t) => t.id === b)?.index ?? 999)),
  );
  const lanes = laneIds.map((id) => {
    const clips = included.filter((c) => c.track === id).sort((a, b) => a.start - b.start).map(projClip);
    const tr = tracks.find((t) => t.id === id) || {};
    const kinds = [...new Set(clips.map((c) => c.kind))];
    return { id, kind: tr.kind || tr.type || (kinds.length === 1 ? kinds[0] : null), clips };
  });
  const avisos = [];
  if (refs) for (const id of refs) if (!allClips.some((c) => c.id === id)) avisos.push(`ref não encontrada na ativa: ${id}`);
  if (included.length < allClips.length) avisos.push(`${allClips.length - included.length} clips omitidos pelos filtros`);
  return {
    timeline: { id: T.id, nome: T.name, dur: r3(T.duration) },
    lanes,
    contagens: {
      clipsNaAtiva: allClips.length,
      clipsRetornados: included.length,
      lanesRetornadas: lanes.length,
      midiasResolvidas: new Set(included.map((c) => (typeof c.media === "string" ? c.media : c.media?.id)).filter(Boolean)).size,
      midiasForaDosClips: 0,
    },
    avisos,
  };
}
