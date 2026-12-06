// Auto-generated - counter
import { Counter } from "@remocn/numbers/counter";

export interface CounterElementProps {
  from: number;
  to: number;
  unit?: string;
  fontSize?: number;
  color?: string;
  backgroundColor?: string;
  borderColor?: string;
  borderWidth?: number;
  shadow?: boolean;
  duration?: number;
  sound?: "tick" | "pop" | "none";
}

export const CounterElement = ({
  from,
  to,
  unit,
  fontSize = 48,
  color = "#fff",
  backgroundColor = "#ffd600",
  borderColor = "#1a1610",
  borderWidth = 10,
  shadow = true,
  duration = 90,
  sound = "tick",
}: CounterElementProps) => {
  return <Counter from=0 to=100 unit="%" fontSize=48 color="#fff" backgroundColor="#ffd600" borderColor="#1a1610" borderWidth=10 shadow=true duration=90 sound={sound} />;
};

export default CounterElement;
