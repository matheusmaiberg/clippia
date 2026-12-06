// Auto-generated - handwrite
import { Handwrite } from "@remocn/typography/handwrite";

export interface HandwriteElementProps {
  text: string;
  fontSize?: number;
  color?: string;
  fontFamily?: string;
  progress?: number;
  stagger?: number;
  letterSpacing?: number;
}

export const HandwriteElement = ({
  text,
  fontSize = 48,
  color = "#1a1610",
  fontFamily = "Caveat",
  progress = 1,
  stagger = 0.04,
  letterSpacing = 2,
}: HandwriteElementProps) => {
  return <Handwrite text={text.toUpperCase()} fontSize=48 color="#1a1610" fontFamily="Caveat" progress=1.0 stagger=0.04 letterSpacing=2 />;
};

export default HandwriteElement;
