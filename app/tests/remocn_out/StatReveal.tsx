// Auto-generated - stat-reveal
import { StatReveal } from "@remocn/numbers/stat-reveal";

export interface StatRevealElementProps {
  value: number;
  label: string;
  unit?: string;
  stamp?: string;
  fontSize?: number;
  color?: string;
  backgroundColor?: string;
  borderColor?: string;
}

export const StatRevealElement = ({
  value,
  label,
  unit,
  stamp,
  fontSize = 48,
  color = "#fff",
  backgroundColor = "#ffd600",
  borderColor = "#1a1610",
}: StatRevealElementProps) => {
  return <StatReveal value=42 label="THE ANSWER" unit=$unit stamp=$stamp fontSize=48 color="#fff" backgroundColor="#ffd600" borderColor="#1a1610" />;
};

export default StatRevealElement;
