// Auto-generated - ink-underline
import { InkUnderline } from "@remocn/typography/ink-underline";

export interface InkUnderlineProps {
  text: string;
  color?: string;
  duration?: number;
  strokeWidth?: number;
  handDrawn?: boolean;
}

export const InkUnderlineElement = ({
  text,
  color = "#1a1610",
  duration = 60,
  strokeWidth = 4,
  handDrawn = true,
}: InkUnderlineProps) => {
  return <InkUnderline text="Important" color="#1a1610" duration=60 strokeWidth=4 handDrawn=true />;
};

export default InkUnderlineElement;
