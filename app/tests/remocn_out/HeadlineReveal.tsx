// Auto-generated - headline-reveal
import { HeadlineReveal } from "@remocn/typography/headline-reveal";

export interface HeadlineRevealElementProps {
  text: string;
  splitBy?: "word" | "char";
  fontFamily?: string;
  color?: string;
  prismFringe?: boolean;
  prismRed?: string;
  prismBlue?: string;
  subhead?: string;
  enterDuration?: number;
  enterEase?: string;
  exitAnimation?: string;
}

export const HeadlineRevealElement = ({
  text,
  splitBy = "word",
  fontFamily = "ArialBlack",
  color = "#fff",
  prismFringe = true,
  prismRed = "#ff0000",
  prismBlue = "#0066ff",
  subhead,
  enterDuration = 60,
  enterEase = "back.out(1.6)",
  exitAnimation = "slide_left",
}: HeadlineRevealElementProps) => {
  return (
    <HeadlineReveal
      text="Breaking News"
      splitBy="word"
      fontFamily="ArialBlack"
      color="#fff"
      prismFringe=true
      prismRed="#ff0000"
      prismBlue="#0066ff"
      subhead={subhead?.toUpperCase()}
      enterDuration=60
      enterEase="back.out(1.6)"
      exitAnimation="slide_left"
    />
  );
};

export default HeadlineRevealElement;
