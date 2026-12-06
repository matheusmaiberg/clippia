// Auto-generated - stamp
import { Stamp } from "@remocn/logo-stings/stamp";
import { useCurrentFrame, interpolate } from "remotion";

export interface StampElementProps {
  text: string;
  inkColor?: string;
  backgroundColor?: string;
  rotation?: number;
  scale?: number;
  borderStyle?: "single" | "double";
  shakeOnLand?: boolean;
  flashOnLand?: boolean;
  enterDelay?: number;
  enterEase?: string;
}

export const StampElement = ({
  text,
  inkColor = "#1a1610",
  backgroundColor = "rgba(255, 214, 0, 0.9)",
  rotation = -7,
  scale = 1,
  borderStyle = "double",
  shakeOnLand = true,
  flashOnLand = true,
  enterDelay = 0,
  enterEase = "power4.in",
}: StampElementProps) => {
  const frame = useCurrentFrame();
  const progress = interpolate(frame, [enterDelay, enterDelay + 20], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return (
    <Stamp
      text="APPROVED"
      inkColor={inkColor}
      backgroundColor="rgba(255, 214, 0, 0.9)"
      rotation=-7.0
      scale={interpolate(progress, [0, 1], [2.2, scale])}
      borderStyle={borderStyle}
      shakeOnLand={shakeOnLand}
      flashOnLand={flashOnLand}
      enterDelay={enterDelay}
      enterEase="power4.in"
    />
  );
};

export default StampElement;
