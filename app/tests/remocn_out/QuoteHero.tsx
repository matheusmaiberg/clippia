// Auto-generated - quote-hero
import { QuoteHero } from "@remocn/typography/quote-hero";

export interface QuoteHeroElementProps {
  quote: string;
  quoteSay?: string;
  attribution?: { name: string; role?: string };
  eyebrow?: string;
  highlight?: string[];
  highlightColor?: string;
  fontSize?: number;
  color?: string;
  staggerWords?: boolean;
  staggerDuration?: number;
  paperTexture?: boolean;
  paperColor?: string;
  tapes?: Array<{ color: string; rotation: number; position: string }>;
  quoteMarks?: boolean;
  quoteMarkColor?: string;
  enterAnimation?: string;
  exitAnimation?: string;
}

export const QuoteHeroElement = ({
  quote,
  quoteSay,
  attribution,
  eyebrow,
  highlight = [],
  highlightColor = "#ffd600",
  fontSize = 64,
  color = "#fff",
  staggerWords = true,
  staggerDuration = 0.08,
  paperTexture = true,
  paperColor = "#e9dcbc",
  tapes = [],
  quoteMarks = true,
  quoteMarkColor = "#ffd600",
  enterAnimation = "slap",
  exitAnimation = "slide_left",
}: QuoteHeroElementProps) => {
  return (
    <QuoteHero
      quote="Test quote"
      quoteSay={quoteSay}
      attribution={'name': 'Author'}
      eyebrow=$eyebrow
      highlight=[]
      highlightColor="#ffd600"
      fontSize=64
      color="#fff"
      staggerWords=true
      staggerDuration=0.08
      paperTexture=true
      paperColor="#e9dcbc"
      tapes={tapes}
      quoteMarks=true
      quoteMarkColor="#ffd600"
      enterAnimation="slap"
      exitAnimation="slide_left"
    />
  );
};

export default QuoteHeroElement;
