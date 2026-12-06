// Auto-generated - paper-tear transition
import { PaperTear } from "@remocn/transitions/paper-tear";
import { useCurrentFrame, interpolate } from "remotion";

export interface PaperTearProps {
  direction?: "horizontal" | "vertical";
  color?: string;
  duration?: number;
  progress?: number;
}

export const PaperTearTransition = ({
  direction = "horizontal",
  color = "#c9b896",
  duration = 30,
  progress,
}: PaperTearProps) => {
  const frame = useCurrentFrame();
  const p = progress ?? interpolate(frame, [0, duration], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return <PaperTear direction={direction} color="#c9b896" progress={p} />;
};

export default PaperTearTransition;
