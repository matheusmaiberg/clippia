// Auto-generated - torn-paper (custom shape)
import { useCurrentFrame, interpolate } from "remotion";

export interface TornPaperElementProps {
  box: [number, number, number, number]; // x, y, w, h
  color?: string;
  rotation?: number;
  seed?: number;
}

export const TornPaper = ({
  box,
  color = "#e9dcbc",
  rotation = 0,
  seed = 42,
}: TornPaperElementProps) => {
  const frame = useCurrentFrame();
  // Torn paper shape using clip-path with seeded random
  const points = generateTornPoints(box[2], box[3], seed);
  const clipPath = `polygon(${points.map(p => `${p.x}px ${p.y}px`).join(", ")})`;
  
  return (
    <div
      style={{
        position: "absolute",
        left: box[0],
        top: box[1],
        width: box[2],
        height: box[3],
        background: color,
        clipPath,
        transform: `rotate($rotationdeg)`,
        filter: "drop-shadow(0 4px 8px rgba(0,0,0,0.3))",
      }}
    />
  );
};

function generateTornPoints(w: number, h: number, seed: number): Array<{ x: number; y: number }> {
  // Deterministic torn edge using seeded random
  const random = mulberry32(seed);
  const points = [];
  const step = 20;
  
  // Top edge (left to right)
  for (let x = 0; x <= w; x += step) {
    const y = random() * 15;
    points.push({ x, y });
  }
  // Right edge (top to bottom)
  for (let y = 0; y <= h; y += step) {
    const x = w - random() * 15;
    points.push({ x, y });
  }
  // Bottom edge (right to left)
  for (let x = w; x >= 0; x -= step) {
    const y = h + random() * 15;
    points.push({ x, y });
  }
  // Left edge (bottom to top)
  for (let y = h; y >= 0; y -= step) {
    const x = random() * 15;
    points.push({ x, y });
  }
  
  return points;
}

function mulberry32(a: number) {
  return function() {
    var t = a += 0x6D2B79F5;
    t = Math.imul(t ^ t >>> 15, t | 1);
    t ^= t + Math.imul(t ^ t >>> 7, t | 61);
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  }
}

export default TornPaper;
