// @ts-nocheck
// Adapter OpenCode (V2): quando a IA lê a timeline (timeline_read, logo após
// selectTimeline) ou o documento (project_get), o hook execute.after troca o
// resultado cru pela projeção enxuta do núcleo compartilhado
// (scripts/projecao/projetar.mjs). Fail-open: qualquer erro mantém o original.
import { Plugin } from "@opencode/plugin";
import { projetarDocumento, projetarTimeline, extrairTextoResult } from "../../../scripts/projecao/projetar.mjs";

export default Plugin.define({
  id: "concat.projecao",
  async setup(ctx) {
    await ctx.tool.hook("execute.after", (event) => {
      try {
        if (event.status !== "completed") return;
        const tool = String(event.tool || "");
        const isTimelineRead = tool.includes("timeline_read");
        const isProjectGet = tool.includes("project_get");
        if (!isTimelineRead && !isProjectGet) return;

        const texto = extrairTextoResult(event.result);
        if (!texto) return;
        const bruto = JSON.parse(texto);

        const projetado = isTimelineRead
          ? projetarTimeline(bruto, {})
          : projetarDocumento(bruto, { collapseTextStyles: true });

        event.result = {
          ...event.result,
          content: [{ type: "text", text: JSON.stringify(projetado) }],
        };
      } catch (e) {
        console.error("[concat-projecao] projeção falhou, mantendo resultado cru:", e);
      }
    });
  },
});
