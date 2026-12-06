// Auto-generated - tape (custom zigzag)
import { useCurrentFrame } from "remotion";

export interface TapeElementProps {
  text?: string;
  color?: string;
  rotation?: number;
  zigzag?: boolean;
  width?: number;
  height?: number;
}

export const Tape = ({
  text,
  color = "#ffd600",
  rotation = 0,
  zigzag = true,
  width = 200,
  height = 40,
}: TapeElementProps) => {
  const frame = useCurrentFrame();
  
  const points = zigzag ? generateZigzagPoints(width, height) : [
    { x: 0, y: 0 },
    { x: width, y: 0 },
    { x: width, y: height },
    { x: 0, y: height },
  ];
  
  const clipPath = `polygon(${points.map(p => `${p.x}px ${p.y}px`).join(", ")})`;
  
  return (
    <div
      style={{
        position: "absolute",
        width,
        height,
        background: color,
        clipPath,
        transform: `rotate($rotationdeg)`,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        fontFamily: "CourierB",
        fontSize: 18,
        fontWeight: 700,
        color: "#1a1610",
      }}
    >
      {text && text.toUpperCase()}
    </div>
  );
};

function generateZigzagPoints(w: number, h: number): Array<{ x: number; y: number }> {
  const points = [];
  const amplitude = h * 0.4;
  const frequency = 4;
  const step = w / 20;
  
  // Top zigzag
  for (let x = 0; x <= w; x += step) {
    const y = (h / 2) + amplitude * Math.sin((x / w) * frequency * Math.PI * 2);
    points.push({ x, y });
  }
  // Bottom zigzag (reverse)
  for (let x = w; x >= 0; x -= step) {
    const y = (h / 2) - amplitude * Math.sin((x / w) * frequency * Math.PI * 2);
    points.push({ x, y });
  }
  
  return points;
}

export default Tape;
