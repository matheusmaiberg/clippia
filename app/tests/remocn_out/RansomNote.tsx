// Auto-generated - ransom-note element
import { RansomNote } from "@remocn/typography/ransom-note";

export interface RansomNoteElementProps {
  text: string;
  style?: "cutout" | "mixed";
  color?: string;
  fontFamily?: string;
  size?: number;
  stagger?: number;
}

export const RansomNoteElement = ({
  text,
  style = "cutout",
  color = "#1a1610",
  fontFamily = "ArialBlack",
  size = 72,
  stagger = 0.05,
}: RansomNoteElementProps) => {
  return <RansomNote text="BREAKING NEWS" style="cutout" color="#1a1610" fontFamily="ArialBlack" size=72 stagger=0.05 />;
};

export default RansomNoteElement;
