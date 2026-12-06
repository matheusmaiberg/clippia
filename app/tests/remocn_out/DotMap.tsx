// Auto-generated - dot-map
import { DotMap } from "@remocn/numbers/dot-map";

export interface DotMapElementProps {
  from: string;
  to: string;
  places?: Record<string, { lat: number; lon: number; label: string }>;
  counter?: { label: string; to: number };
  mapColor?: string;
  dotColor?: string;
  cameraPan?: boolean;
  landingRing?: boolean;
  counterFontSize?: number;
  duration?: number;
}

export const DotMapElement = ({
  from,
  to,
  places = {},
  counter,
  mapColor = "#1a1610",
  dotColor = "#ffd600",
  cameraPan = true,
  landingRing = true,
  counterFontSize = 48,
  duration = 150,
}: DotMapElementProps) => {
  return (
    <DotMap
      from="NYC"
      to="LAX"
      places={}
      counter=undefined
      mapColor="#1a1610"
      dotColor="#ffd600"
      cameraPan=true
      landingRing=true
      counterFontSize=48
      duration=150
    />
  );
};

export default DotMapElement;
