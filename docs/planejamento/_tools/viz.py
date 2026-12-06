#!/usr/bin/env python3
"""
ICM Graph Visualizer — gera viz.html navegável a partir de links.py --graph
Uso: python viz.py [--root PATH] [--out viz.html]
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent

HTML_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>ICM Workspace Graph</title>
<script src="https://unpkg.com/vis-network@9.1.2/dist/vis-network.min.js"></script>
<style>
body { font-family: system-ui, sans-serif; margin: 0; height: 100vh; display: flex; flex-direction: column; }
#controls { padding: 1rem; background: #f5f5f5; border-bottom: 1px solid #ddd; display: flex; gap: 1rem; align-items: center; flex-wrap: wrap; }
#network { flex: 1; }
.node-label { font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 200px; }
h1 { font-size: 1.2rem; margin: 0; }
select, button { padding: 0.4rem 0.8rem; font-size: 0.9rem; }
</style>
</head>
<body>
<div id="controls">
<h1>ICM Workspace Graph — {{NODE_COUNT}} nós, {{EDGE_COUNT}} arestas</h1>
<label>Layout: <select id="layoutSelect">
<option value="hierarchical">Hierárquico</option>
<option value="force">Força</option>
</select></label>
<button onclick="downloadPNG()">Baixar PNG</button>
<button onclick="fitAll()">Ajustar Tudo</button>
</div>
<div id="network"></div>
<script>
const nodes = new vis.DataSet({{NODES_JSON}});
const edges = new vis.DataSet({{EDGES_JSON}});
const container = document.getElementById('network');
const data = { nodes, edges };
const options = {
  nodes: { shape: 'box', font: { size: 11 }, margin: 8, color: { background: '#e3f2fd', border: '#1976d2' } },
  edges: { arrows: 'to', smooth: { type: 'cubicBezier', forceDirection: 'vertical' }, color: '#666' },
  layout: { hierarchical: { direction: 'UD', sortMethod: 'directed' } },
  physics: { hierarchicalRepulsion: { nodeDistance: 120 }, stabilization: { iterations: 200 } },
  interaction: { hover: true, navigationButtons: true, keyboard: true },
  manipulation: { enabled: false }
};
const network = new vis.Network(container, data, options);

network.on('click', (params) => {
  if (params.nodes.length) {
    const nodeId = params.nodes[0];
    const node = nodes.get(nodeId);
    if (node.url) window.open(node.url, '_blank');
  }
});

document.getElementById('layoutSelect').addEventListener('change', (e) => {
  const hierarchical = e.target.value === 'hierarchical';
  network.setOptions({ layout: { hierarchical: { enabled: hierarchical, direction: 'UD' } }, physics: { enabled: !hierarchical } });
});

function fitAll() { network.fit({ animation: { duration: 500 } }); }
function downloadPNG() { network.toCanvas((canvas) => { const a = document.createElement('a'); a.href = canvas.toDataURL('image/png'); a.download = 'icm-graph.png'; a.click(); }); }
</script>
</body>
</html>
"""

def run_links_graph(root: Path):
    result = subprocess.run(
        [sys.executable, str(Path(__file__).parent / "links.py"), "--graph", "--root", str(root)],
        capture_output=True, text=True, cwd=root
    )
    if result.returncode != 0:
        print(f"links.py failed: {result.stderr}", file=sys.stderr)
        return None, None
    return parse_graph_output(result.stdout)

def parse_graph_output(output: str):
    nodes = []
    edges = []
    mode = None
    for line in output.strip().split('\n'):
        line = line.strip()
        if line.startswith("NODES:"):
            mode = "nodes"
            continue
        elif line.startswith("EDGES:"):
            mode = "edges"
            continue
        if mode == "nodes" and line:
            nodes.append({"id": line, "label": line.split('/')[-1].replace('.md', ''), "title": line, "url": f"file:///{line.replace(' ', '%20')}"})
        elif mode == "edges" and line:
            parts = line.split(' -> ')
            if len(parts) == 2:
                src = parts[0].strip()
                tgt_label = parts[1].strip()
                tgt = tgt_label.split(' [')[0].strip()
                label = tgt_label.split('[')[1].rstrip(']') if '[' in tgt_label else ''
                edges.append({"from": src, "to": tgt, "label": label, "title": label})
    return nodes, edges

def main():
    parser = argparse.ArgumentParser(description="ICM Graph Visualizer")
    parser.add_argument("--root", type=Path, default=ROOT, help="Root directory")
    parser.add_argument("--out", type=Path, default=ROOT / "viz.html", help="Output HTML file")
    args = parser.parse_args()
    
    nodes, edges = run_links_graph(args.root)
    if nodes is None:
        sys.exit(1)
    
    html = HTML_TEMPLATE.replace("{{NODES_JSON}}", json.dumps(nodes, ensure_ascii=False))
    html = html.replace("{{EDGES_JSON}}", json.dumps(edges, ensure_ascii=False))
    html = html.replace("{{NODE_COUNT}}", str(len(nodes)))
    html = html.replace("{{EDGE_COUNT}}", str(len(edges)))
    
    args.out.write_text(html, encoding="utf-8")
    print(f"Generated {args.out} ({len(nodes)} nodes, {len(edges)} edges)")

if __name__ == "__main__":
    main()