"""Generators para 22 elementos motion → remocn Motion Graphics, Effects, Transitions, etc.

Componentes mapeados do remocn_mapping.md:
- paper-tear → @remocn/transitions/paper-tear
- rescue-letters → @remocn/typography/ransom-note
- stamp → @remocn/logo-stings/stamp
- halftone-sun → @remocn/motion-graphics/halftone-shape
- ink-underline → @remocn/typography/ink-underline
- squiggle → @remocn/motion-graphics/squiggle
- ink-arrow → @remocn/effects/ink-arrow
- halftone-shape → @remocn/motion-graphics/halftone-shape
- gravity-pile → @remocn/camera/gravity-pile
- counter → @remocn/numbers/counter
- stat-reveal → @remocn/numbers/stat-reveal
- quote-hero → @remocn/typography/quote-hero
- shards-to-grid → @remocn/media/shards-to-grid
- up-close → @remocn/media/up-close
- headline-stack → @remocn/typography/headline-stack
- ruler-scrub → @remocn/numbers/ruler-scrub
- pitch-over → @remocn/numbers/pitch-over
- headline-reveal → @remocn/typography/headline-reveal
- dot-map → @remocn/numbers/dot-map
- handwrite → @remocn/typography/handwrite
- paper-wobble → @remocn/effects/paper-wobble
- backdrop → @remocn/layout/backdrop
- carry-count → @remocn/numbers/carry-count
- live-ticker → @remocn/numbers/live-ticker
- venn-merge → @remocn/motion-graphics/venn-merge
- card → @remocn/ui-blocks/card
- badge → @remocn/ui-blocks/badge
- ransom-note → @remocn/typography/ransom-note
- torn-paper → custom (paper-tear é transition)
- tape → custom (não existe no remocn)
"""
from __future__ import annotations

from typing import Any
from pathlib import Path

from ..generator import RemocnGenerator, DEFAULT_GENERATOR


# ============================================================
# paper-tear → @remocn/transitions/paper-tear
# ============================================================
PAPER_TEAR_TEMPLATE = '''// Auto-generated - paper-tear transition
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
  return <PaperTear direction={direction} color=$color progress={p} />;
};

export default PaperTearTransition;
'''

def generate_paper_tear(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    props = {
        "direction": str(params.get("direction", "horizontal")),
        "color": str(params.get("color", "#c9b896")),
        "duration": int(params.get("duration", 30)),
    }
    gen.render_string_to_file(PAPER_TEAR_TEMPLATE, props, output_path)


# ============================================================
# rescue-letters → @remocn/typography/ransom-note
# ============================================================
RANSOM_NOTE_TEMPLATE = '''// Auto-generated - rescue-letters → ransom-note
import { RansomNote } from "@remocn/typography/ransom-note";

export interface RansomNoteProps {
  text: string;
  style?: "cutout" | "mixed";
  color?: string;
  fontFamily?: string;
  size?: number;
  stagger?: number;
}

export const RescueLetters = ({
  text,
  style = "cutout",
  color = "#1a1610",
  fontFamily = "ArialBlack",
  size = 72,
  stagger = 0.05,
}: RansomNoteProps) => {
  return <RansomNote text=$text style=$style color=$color fontFamily=$fontFamily size=$size stagger=$stagger />;
};

export default RescueLetters;
'''

def generate_rescue_letters(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "text" not in params:
        raise ValueError("rescue-letters requer parâmetro 'text'")
    props = {
        "text": str(params["text"]),
        "style": str(params.get("style", "cutout")),
        "color": str(params.get("color", "#1a1610")),
        "fontFamily": str(params.get("fontFamily", "ArialBlack")),
        "size": int(params.get("size", 72)),
        "stagger": float(params.get("stagger", 0.05)),
    }
    gen.render_string_to_file(RANSOM_NOTE_TEMPLATE, props, output_path)


# ============================================================
# stamp → @remocn/logo-stings/stamp
# ============================================================
STAMP_TEMPLATE = '''// Auto-generated - stamp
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
      text=$text
      inkColor={inkColor}
      backgroundColor=$backgroundColor
      rotation=$rotation
      scale={interpolate(progress, [0, 1], [2.2, scale])}
      borderStyle={borderStyle}
      shakeOnLand={shakeOnLand}
      flashOnLand={flashOnLand}
      enterDelay={enterDelay}
      enterEase=$enterEase
    />
  );
};

export default StampElement;
'''

def generate_stamp(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "text" not in params:
        raise ValueError("stamp requer parâmetro 'text'")
    props = {
        "text": str(params["text"]).upper(),
        "inkColor": str(params.get("inkColor", "#1a1610")),
        "backgroundColor": str(params.get("backgroundColor", "rgba(255, 214, 0, 0.9)")),
        "rotation": float(params.get("rotation", -7)),
        "scale": float(params.get("scale", 1)),
        "borderStyle": str(params.get("borderStyle", "double")),
        "shakeOnLand": bool(params.get("shakeOnLand", True)),
        "flashOnLand": bool(params.get("flashOnLand", True)),
        "enterDelay": int(params.get("enterDelay", 0)),
        "enterEase": str(params.get("enterEase", "power4.in")),
    }
    gen.render_string_to_file(STAMP_TEMPLATE, props, output_path)


# ============================================================
# halftone-sun → @remocn/motion-graphics/halftone-shape
# ============================================================
HALFTONE_SUN_TEMPLATE = '''// Auto-generated - halftone-sun → halftone-shape
import { HalftoneShape } from "@remocn/motion-graphics/halftone-shape";

export interface HalftoneSunProps {
  shape?: "circle" | "square" | "triangle";
  dotsSize?: number;
  dotsColor?: string;
  fadeDirection?: "bottom" | "top" | "left" | "right";
  innerShadow?: boolean;
  size?: number;
}

export const HalftoneSun = ({
  shape = "circle",
  dotsSize = 16,
  dotsColor = "#1a1610",
  fadeDirection = "bottom",
  innerShadow = true,
  size = 400,
}: HalftoneSunProps) => {
  return (
    <HalftoneShape
      shape={shape}
      size=$size
      dotsSize={dotsSize}
      dotsColor={dotsColor}
      fadeDirection=$fadeDirection
      innerShadow=$innerShadow
      backgroundColor="#ffd600"
    />
  );
};

export default HalftoneSun;
'''

def generate_halftone_sun(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    props = {
        "shape": str(params.get("shape", "circle")),
        "dotsSize": int(params.get("dotsSize", 16)),
        "dotsColor": str(params.get("dotsColor", "#1a1610")),
        "fadeDirection": str(params.get("fadeDirection", "bottom")),
        "innerShadow": bool(params.get("innerShadow", True)),
        "size": int(params.get("size", 400)),
    }
    gen.render_string_to_file(HALFTONE_SUN_TEMPLATE, props, output_path)


# ============================================================
# ink-underline → @remocn/typography/ink-underline
# ============================================================
INK_UNDERLINE_TEMPLATE = '''// Auto-generated - ink-underline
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
  return <InkUnderline text=$text color=$color duration=$duration strokeWidth=$strokeWidth handDrawn=$handDrawn />;
};

export default InkUnderlineElement;
'''

def generate_ink_underline(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "text" not in params:
        raise ValueError("ink-underline requer parâmetro 'text'")
    props = {
        "text": str(params["text"]),
        "color": str(params.get("color", "#1a1610")),
        "duration": int(params.get("duration", 60)),
        "strokeWidth": int(params.get("strokeWidth", 4)),
        "handDrawn": bool(params.get("handDrawn", True)),
    }
    gen.render_string_to_file(INK_UNDERLINE_TEMPLATE, props, output_path)


# ============================================================
# squiggle → @remocn/motion-graphics/squiggle
# ============================================================
SQUIGGLE_TEMPLATE = '''// Auto-generated - squiggle
import { Squiggle } from "@remocn/motion-graphics/squiggle";

export interface SquiggleProps {
  color?: string;
  duration?: number;
  amplitude?: number;
  frequency?: number;
}

export const SquiggleElement = ({
  color = "#1a1610",
  duration = 60,
  amplitude = 20,
  frequency = 3,
}: SquiggleProps) => {
  return <Squiggle color=$color duration=$duration amplitude=$amplitude frequency=$frequency />;
};

export default SquiggleElement;
'''

def generate_squiggle(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    props = {
        "color": str(params.get("color", "#1a1610")),
        "duration": int(params.get("duration", 60)),
        "amplitude": int(params.get("amplitude", 20)),
        "frequency": int(params.get("frequency", 3)),
    }
    gen.render_string_to_file(SQUIGGLE_TEMPLATE, props, output_path)


# ============================================================
# ink-arrow → @remocn/effects/ink-arrow
# ============================================================
INK_ARROW_TEMPLATE = '''// Auto-generated - ink-arrow
import { InkArrow } from "@remocn/effects/ink-arrow";

export interface InkArrowProps {
  from: { x: number; y: number };
  to: { x: number; y: number };
  color?: string;
  strokeWidth?: number;
  handDrawn?: boolean;
  arrowhead?: boolean;
}

export const InkArrowElement = ({
  from,
  to,
  color = "#ffd600",
  strokeWidth = 6,
  handDrawn = true,
  arrowhead = true,
}: InkArrowProps) => {
  return <InkArrow from=$from to=$to color=$color strokeWidth=$strokeWidth handDrawn=$handDrawn arrowhead=$arrowhead />;
};

export default InkArrowElement;
'''

def generate_ink_arrow(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "from" not in params or "to" not in params:
        raise ValueError("ink-arrow requer parâmetros 'from' e 'to'")
    props = {
        "from": params["from"],
        "to": params["to"],
        "color": str(params.get("color", "#ffd600")),
        "strokeWidth": int(params.get("strokeWidth", 6)),
        "handDrawn": bool(params.get("handDrawn", True)),
        "arrowhead": bool(params.get("arrowhead", True)),
    }
    gen.render_string_to_file(INK_ARROW_TEMPLATE, props, output_path)


# ============================================================
# halftone-shape → @remocn/motion-graphics/halftone-shape
# ============================================================
HALFTONE_SHAPE_TEMPLATE = '''// Auto-generated - halftone-shape
import { HalftoneShape } from "@remocn/motion-graphics/halftone-shape";

export interface HalftoneShapeElementProps {
  shape: "circle" | "square" | "triangle" | "custom";
  size?: number;
  dotsSize?: number;
  dotsColor?: string;
  fadeDirection?: "bottom" | "top" | "left" | "right" | "none";
  backgroundColor?: string;
}

export const HalftoneShapeElement = ({
  shape,
  size = 300,
  dotsSize = 12,
  dotsColor = "#1a1610",
  fadeDirection = "none",
  backgroundColor = "#ffd600",
}: HalftoneShapeElementProps) => {
  return <HalftoneShape shape={shape} size=$size dotsSize={dotsSize} dotsColor={dotsColor} fadeDirection=$fadeDirection backgroundColor=$backgroundColor />;
};

export default HalftoneShapeElement;
'''

def generate_halftone_shape(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "shape" not in params:
        raise ValueError("halftone-shape requer parâmetro 'shape'")
    props = {
        "shape": str(params["shape"]),
        "size": int(params.get("size", 300)),
        "dotsSize": int(params.get("dotsSize", 12)),
        "dotsColor": str(params.get("dotsColor", "#1a1610")),
        "fadeDirection": str(params.get("fadeDirection", "none")),
        "backgroundColor": str(params.get("backgroundColor", "#ffd600")),
    }
    gen.render_string_to_file(HALFTONE_SHAPE_TEMPLATE, props, output_path)


# ============================================================
# gravity-pile → @remocn/camera/gravity-pile
# ============================================================
GRAVITY_PILE_TEMPLATE = '''// Auto-generated - gravity-pile
import { GravityPile } from "@remocn/camera/gravity-pile";

export interface GravityPileProps {
  items: string[];
  gravity?: number;
  itemSize?: number;
  itemColor?: string;
  stagger?: number;
}

export const GravityPileElement = ({
  items,
  gravity = 1,
  itemSize = 60,
  itemColor = "#fff",
  stagger = 0.1,
}: GravityPileProps) => {
  return <GravityPile items=$items gravity=$gravity itemSize=$itemSize itemColor=$itemColor stagger=$stagger />;
};

export default GravityPileElement;
'''

def generate_gravity_pile(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "items" not in params:
        raise ValueError("gravity-pile requer parâmetro 'items'")
    props = {
        "items": params["items"],
        "gravity": float(params.get("gravity", 1)),
        "itemSize": int(params.get("itemSize", 60)),
        "itemColor": str(params.get("itemColor", "#fff")),
        "stagger": float(params.get("stagger", 0.1)),
    }
    gen.render_string_to_file(GRAVITY_PILE_TEMPLATE, props, output_path)


# ============================================================
# counter → @remocn/numbers/counter
# ============================================================
COUNTER_TEMPLATE = '''// Auto-generated - counter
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
  return <Counter from=$from to=$to unit=$unit fontSize=$fontSize color=$color backgroundColor=$backgroundColor borderColor=$borderColor borderWidth=$borderWidth shadow=$shadow duration=$duration sound={sound} />;
};

export default CounterElement;
'''

def generate_counter(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "from" not in params or "to" not in params:
        raise ValueError("counter requer parâmetros 'from' e 'to'")
    props = {
        "from": int(params["from"]),
        "to": int(params["to"]),
        "unit": str(params.get("unit", "")) or None,
        "fontSize": int(params.get("fontSize", 48)),
        "color": str(params.get("color", "#fff")),
        "backgroundColor": str(params.get("backgroundColor", "#ffd600")),
        "borderColor": str(params.get("borderColor", "#1a1610")),
        "borderWidth": int(params.get("borderWidth", 10)),
        "shadow": bool(params.get("shadow", True)),
        "duration": int(params.get("duration", 90)),
        "sound": str(params.get("sound", "tick")),
    }
    props = {k: v for k, v in props.items() if v is not None}
    gen.render_string_to_file(COUNTER_TEMPLATE, props, output_path)


# ============================================================
# stat-reveal → @remocn/numbers/stat-reveal
# ============================================================
STAT_REVEAL_TEMPLATE = '''// Auto-generated - stat-reveal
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
  return <StatReveal value=$value label=$label unit=$unit stamp=$stamp fontSize=$fontSize color=$color backgroundColor=$backgroundColor borderColor=$borderColor />;
};

export default StatRevealElement;
'''

def generate_stat_reveal(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "value" not in params or "label" not in params:
        raise ValueError("stat-reveal requer parâmetros 'value' e 'label'")
    props = {
        "value": int(params["value"]),
        "label": str(params["label"]).upper(),
        "unit": str(params.get("unit", "")).upper() or None,
        "stamp": str(params.get("stamp", "")).upper() or None,
        "fontSize": int(params.get("fontSize", 48)),
        "color": str(params.get("color", "#fff")),
        "backgroundColor": str(params.get("backgroundColor", "#ffd600")),
        "borderColor": str(params.get("borderColor", "#1a1610")),
    }
    props = {k: v for k, v in props.items() if v is not None}
    gen.render_string_to_file(STAT_REVEAL_TEMPLATE, props, output_path)


# ============================================================
# quote-hero → @remocn/typography/quote-hero
# ============================================================
QUOTE_HERO_TEMPLATE = '''// Auto-generated - quote-hero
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
      quote=$quote
      quoteSay={quoteSay}
      attribution=$attribution
      eyebrow=$eyebrow
      highlight=$highlight
      highlightColor=$highlightColor
      fontSize=$fontSize
      color=$color
      staggerWords=$staggerWords
      staggerDuration=$staggerDuration
      paperTexture=$paperTexture
      paperColor=$paperColor
      tapes={tapes}
      quoteMarks=$quoteMarks
      quoteMarkColor=$quoteMarkColor
      enterAnimation=$enterAnimation
      exitAnimation=$exitAnimation
    />
  );
};

export default QuoteHeroElement;
'''

def generate_quote_hero(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "quote" not in params:
        raise ValueError("quote-hero requer parâmetro 'quote'")
    props = {
        "quote": str(params["quote"]),
        "quoteSay": str(params.get("quoteSay", "")) or None,
        "attribution": params.get("attribution"),
        "eyebrow": str(params.get("eyebrow", "")).upper() or None,
        "highlight": params.get("highlight", []),
        "highlightColor": str(params.get("highlightColor", "#ffd600")),
        "fontSize": int(params.get("fontSize", 64)),
        "color": str(params.get("color", "#fff")),
        "staggerWords": bool(params.get("staggerWords", True)),
        "staggerDuration": float(params.get("staggerDuration", 0.08)),
        "paperTexture": bool(params.get("paperTexture", True)),
        "paperColor": str(params.get("paperColor", "#e9dcbc")),
        "tapes": params.get("tapes", []),
        "quoteMarks": bool(params.get("quoteMarks", True)),
        "quoteMarkColor": str(params.get("quoteMarkColor", "#ffd600")),
        "enterAnimation": str(params.get("enterAnimation", "slap")),
        "exitAnimation": str(params.get("exitAnimation", "slide_left")),
    }
    props = {k: v for k, v in props.items() if v is not None}
    gen.render_string_to_file(QUOTE_HERO_TEMPLATE, props, output_path)


# ============================================================
# shards-to-grid → @remocn/media/shards-to-grid
# ============================================================
SHARDS_TO_GRID_TEMPLATE = '''// Auto-generated - shards-to-grid
import { ShardsToGrid } from "@remocn/media/shards-to-grid";

export interface ShardsToGridElementProps {
  images: string[];
  crops?: number[][];
  captions?: string[][];
  layout?: "grid" | "single";
  halftone?: boolean;
  faceDetection?: boolean;
  captionFontSize?: number;
  captionColor?: string;
  paperColor?: string;
  tapeColors?: string[];
  rotation?: number;
  entranceDirection?: "left" | "right";
  overshoot?: number;
  animation?: "slide_only" | "full";
  duration?: number;
}

export const ShardsToGridElement = ({
  images,
  crops = [],
  captions = [],
  layout = "grid",
  halftone = true,
  faceDetection = true,
  captionFontSize = 32,
  captionColor = "#fff",
  paperColor = "#e9dcbc",
  tapeColors = ["#c9b896", "#ffd600"],
  rotation = 0,
  entranceDirection = "left",
  overshoot = 0.34,
  animation = "slide_only",
  duration = 90,
}: ShardsToGridElementProps) => {
  return (
    <ShardsToGrid
      images=$images
      crops={crops.length > 0 ? crops : undefined}
      captions={captions.length > 0 ? captions : undefined}
      layout=$layout
      halftone=$halftone
      faceDetection=$faceDetection
      captionFontSize=$captionFontSize
      captionColor=$captionColor
      paperColor=$paperColor
      tapeColors=$tapeColors
      rotation=$rotation
      entranceDirection=$entranceDirection
      overshoot=$overshoot
      animation=$animation
      duration=$duration
    />
  );
};

export default ShardsToGridElement;
'''

def generate_shards_to_grid(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "images" not in params:
        raise ValueError("shards-to-grid requer parâmetro 'images'")
    props = {
        "images": params["images"],
        "crops": params.get("crops", []),
        "captions": params.get("captions", []),
        "layout": str(params.get("layout", "grid")),
        "halftone": bool(params.get("halftone", True)),
        "faceDetection": bool(params.get("faceDetection", True)),
        "captionFontSize": int(params.get("captionFontSize", 32)),
        "captionColor": str(params.get("captionColor", "#fff")),
        "paperColor": str(params.get("paperColor", "#e9dcbc")),
        "tapeColors": params.get("tapeColors", ["#c9b896", "#ffd600"]),
        "rotation": float(params.get("rotation", 0)),
        "entranceDirection": str(params.get("entranceDirection", "left")),
        "overshoot": float(params.get("overshoot", 0.34)),
        "animation": str(params.get("animation", "slide_only")),
        "duration": int(params.get("duration", 90)),
    }
    gen.render_string_to_file(SHARDS_TO_GRID_TEMPLATE, props, output_path)


# ============================================================
# up-close → @remocn/media/up-close
# ============================================================
UP_CLOSE_TEMPLATE = '''// Auto-generated - up-close
import { UpClose } from "@remocn/media/up-close";

export interface UpCloseElementProps {
  image: string;
  crop?: number[];
  halftone?: boolean;
  faceDetection?: boolean;
  label?: string;
  subLabel?: string;
  captionFontSize?: number;
  captionColor?: string;
  paperColor?: string;
  tapeColors?: string[];
  rotation?: number;
  entranceDirection?: "left" | "right";
  overshoot?: number;
  animation?: "slide_only" | "full";
  duration?: number;
}

export const UpCloseElement = ({
  image,
  crop = [0, 0, 1080, 1920],
  halftone = true,
  faceDetection = true,
  label = "",
  subLabel = "",
  captionFontSize = 32,
  captionColor = "#fff",
  paperColor = "#e9dcbc",
  tapeColors = ["#c9b896", "#ffd600"],
  rotation = 0,
  entranceDirection = "left",
  overshoot = 0.34,
  animation = "slide_only",
  duration = 90,
}: UpCloseElementProps) => {
  return (
    <UpClose
      image={image}
      crop={crop}
      halftone=$halftone
      faceDetection=$faceDetection
      label=$label
      subLabel=$subLabel
      captionFontSize=$captionFontSize
      captionColor=$captionColor
      paperColor=$paperColor
      tapeColors=$tapeColors
      rotation=$rotation
      entranceDirection=$entranceDirection
      overshoot=$overshoot
      animation=$animation
      duration=$duration
    />
  );
};

export default UpCloseElement;
'''

def generate_up_close(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "image" not in params:
        raise ValueError("up-close requer parâmetro 'image'")
    props = {
        "image": str(params["image"]),
        "crop": params.get("crop", [0, 0, 1080, 1920]),
        "halftone": bool(params.get("halftone", True)),
        "faceDetection": bool(params.get("faceDetection", True)),
        "label": str(params.get("label", "")).upper(),
        "subLabel": str(params.get("subLabel", "")).upper(),
        "captionFontSize": int(params.get("captionFontSize", 32)),
        "captionColor": str(params.get("captionColor", "#fff")),
        "paperColor": str(params.get("paperColor", "#e9dcbc")),
        "tapeColors": params.get("tapeColors", ["#c9b896", "#ffd600"]),
        "rotation": float(params.get("rotation", 0)),
        "entranceDirection": str(params.get("entranceDirection", "left")),
        "overshoot": float(params.get("overshoot", 0.34)),
        "animation": str(params.get("animation", "slide_only")),
        "duration": int(params.get("duration", 90)),
    }
    gen.render_string_to_file(UP_CLOSE_TEMPLATE, props, output_path)


# ============================================================
# headline-stack → @remocn/typography/headline-stack
# ============================================================
HEADLINE_STACK_REMOCN_TEMPLATE = '''// Auto-generated - headline-stack (remocn)
import { HeadlineStack } from "@remocn/typography/headline-stack";

export interface HeadlineStackRemocnElementProps {
  lines: Array<{ text: string; anchor?: string }>;
  kicker?: string;
  stagger?: number;
  duration?: number;
  alternateColors?: string[];
  rotations?: number[];
  paperTexture?: boolean;
  lastLineImpact?: boolean;
  fontSize?: number;
  color?: string;
}

export const HeadlineStackRemocnElement = ({
  lines,
  kicker,
  stagger = 12,
  duration = 75,
  alternateColors = ["#ffd600", "#fff", "#ffd600", "#fff"],
  rotations = [-2.5, 1.8, -1.4, 2.4],
  paperTexture = true,
  lastLineImpact = true,
  fontSize = 108,
  color = "#1a1610",
}: HeadlineStackRemocnElementProps) => {
  const remocnLines = lines.map((line, i) => ({
    text: line.text.toUpperCase(),
    anchor: line.anchor,
    stagger: i * stagger,
    color: alternateColors[i % alternateColors.length],
    rotation: rotations[i % rotations.length],
    isLast: i === lines.length - 1 && lastLineImpact,
  }));
  return (
    <HeadlineStack
      lines={remocnLines}
      kicker={kicker?.toUpperCase()}
      stagger=$stagger
      duration=$duration
      paperTexture=$paperTexture
      fontSize=$fontSize
      color=$color
      alternateColors=$alternateColors
      rotations=$rotations
      lastLineImpact=$lastLineImpact
    />
  );
};

export default HeadlineStackRemocnElement;
'''

def generate_headline_stack_remocn(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "lines" not in params:
        raise ValueError("headline-stack requer parâmetro 'lines'")
    props = {
        "lines": params["lines"],
        "kicker": str(params.get("kicker", "")).upper() or None,
        "stagger": int(params.get("stagger", 12)),
        "duration": int(params.get("duration", 75)),
        "alternateColors": params.get("alternateColors", ["#ffd600", "#fff", "#ffd600", "#fff"]),
        "rotations": params.get("rotations", [-2.5, 1.8, -1.4, 2.4]),
        "paperTexture": bool(params.get("paperTexture", True)),
        "lastLineImpact": bool(params.get("lastLineImpact", True)),
        "fontSize": int(params.get("fontSize", 108)),
        "color": str(params.get("color", "#1a1610")),
    }
    props = {k: v for k, v in props.items() if v is not None}
    gen.render_string_to_file(HEADLINE_STACK_REMOCN_TEMPLATE, props, output_path)


# ============================================================
# ruler-scrub → @remocn/numbers/ruler-scrub
# ============================================================
RULER_SCRUB_REMOCN_TEMPLATE = '''// Auto-generated - ruler-scrub (remocn)
import { RulerScrub } from "@remocn/numbers/ruler-scrub";

export interface RulerScrubRemocnElementProps {
  from: number;
  to: number;
  majorStep?: number;
  minorStep?: number;
  autoStep?: boolean;
  labels?: Array<{ at: number; label: string }>;
  title?: string;
  fontSize?: number;
  color?: string;
  highlightRange?: { from: number; to: number };
  highlightColor?: string;
  paperTexture?: boolean;
  paperColor?: string;
  duration?: number;
}

export const RulerScrubRemocnElement = ({
  from,
  to,
  majorStep = 10,
  minorStep = 1,
  autoStep = true,
  labels = [],
  title,
  fontSize = 32,
  color = "#1a1610",
  highlightRange,
  highlightColor = "#ffd600",
  paperTexture = true,
  paperColor = "#e9dcbc",
  duration = 120,
}: RulerScrubRemocnElementProps) => {
  return (
    <RulerScrub
      from=$from
      to=$to
      majorStep=$majorStep
      minorStep=$minorStep
      autoStep=$autoStep
      labels=$labels
      title={title?.toUpperCase()}
      fontSize=$fontSize
      color=$color
      highlightRange={highlightRange}
      highlightColor=$highlightColor
      paperTexture=$paperTexture
      paperColor=$paperColor
      duration=$duration
    />
  );
};

export default RulerScrubRemocnElement;
'''

def generate_ruler_scrub_remocn(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "from" not in params or "to" not in params:
        raise ValueError("ruler-scrub requer parâmetros 'from' e 'to'")
    props = {
        "from": int(params["from"]),
        "to": int(params["to"]),
        "majorStep": int(params.get("majorStep", 10)),
        "minorStep": int(params.get("minorStep", 1)),
        "autoStep": bool(params.get("autoStep", True)),
        "labels": params.get("labels", []),
        "title": str(params.get("title", "")).upper() or None,
        "fontSize": int(params.get("fontSize", 32)),
        "color": str(params.get("color", "#1a1610")),
        "highlightRange": params.get("highlightRange"),
        "highlightColor": str(params.get("highlightColor", "#ffd600")),
        "paperTexture": bool(params.get("paperTexture", True)),
        "paperColor": str(params.get("paperColor", "#e9dcbc")),
        "duration": int(params.get("duration", 120)),
    }
    props = {k: v for k, v in props.items() if v is not None}
    gen.render_string_to_file(RULER_SCRUB_REMOCN_TEMPLATE, props, output_path)


# ============================================================
# pitch-over → @remocn/numbers/pitch-over
# ============================================================
PITCH_OVER_TEMPLATE = '''// Auto-generated - pitch-over
import { PitchOver } from "@remocn/numbers/pitch-over";

export interface PitchOverElementProps {
  rulerFrom: number;
  rulerTo: number;
  markerStart: number;
  markerEnd: number;
  markerLabel: string;
  countUp?: boolean;
  markerColor?: string;
  fontSize?: number;
  color?: string;
  duration?: number;
}

export const PitchOverElement = ({
  rulerFrom,
  rulerTo,
  markerStart,
  markerEnd,
  markerLabel,
  countUp = true,
  markerColor = "#ffd600",
  fontSize = 32,
  color = "#1a1610",
  duration = 120,
}: PitchOverElementProps) => {
  return (
    <PitchOver
      rulerFrom=$rulerFrom
      rulerTo=$rulerTo
      markerStart=$markerStart
      markerEnd=$markerEnd
      markerLabel=$markerLabel
      countUp=$countUp
      markerColor=$markerColor
      fontSize=$fontSize
      color=$color
      duration=$duration
    />
  );
};

export default PitchOverElement;
'''

def generate_pitch_over(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    required = ["rulerFrom", "rulerTo", "markerStart", "markerEnd", "markerLabel"]
    for r in required:
        if r not in params:
            raise ValueError(f"pitch-over requer parâmetro '{r}'")
    props = {
        "rulerFrom": int(params["rulerFrom"]),
        "rulerTo": int(params["rulerTo"]),
        "markerStart": int(params["markerStart"]),
        "markerEnd": int(params["markerEnd"]),
        "markerLabel": str(params["markerLabel"]),
        "countUp": bool(params.get("countUp", True)),
        "markerColor": str(params.get("markerColor", "#ffd600")),
        "fontSize": int(params.get("fontSize", 32)),
        "color": str(params.get("color", "#1a1610")),
        "duration": int(params.get("duration", 120)),
    }
    gen.render_string_to_file(PITCH_OVER_TEMPLATE, props, output_path)


# ============================================================
# headline-reveal → @remocn/typography/headline-reveal
# ============================================================
HEADLINE_REVEAL_TEMPLATE = '''// Auto-generated - headline-reveal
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
      text=$text
      splitBy=$splitBy
      fontFamily=$fontFamily
      color=$color
      prismFringe=$prismFringe
      prismRed=$prismRed
      prismBlue=$prismBlue
      subhead={subhead?.toUpperCase()}
      enterDuration=$enterDuration
      enterEase=$enterEase
      exitAnimation=$exitAnimation
    />
  );
};

export default HeadlineRevealElement;
'''

def generate_headline_reveal(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "text" not in params:
        raise ValueError("headline-reveal requer parâmetro 'text'")
    props = {
        "text": str(params["text"]),
        "splitBy": str(params.get("splitBy", "word")),
        "fontFamily": str(params.get("fontFamily", "ArialBlack")),
        "color": str(params.get("color", "#fff")),
        "prismFringe": bool(params.get("prismFringe", True)),
        "prismRed": str(params.get("prismRed", "#ff0000")),
        "prismBlue": str(params.get("prismBlue", "#0066ff")),
        "subhead": str(params.get("subhead", "")).upper() or None,
        "enterDuration": int(params.get("enterDuration", 60)),
        "enterEase": str(params.get("enterEase", "back.out(1.6)")),
        "exitAnimation": str(params.get("exitAnimation", "slide_left")),
    }
    props = {k: v for k, v in props.items() if v is not None}
    gen.render_string_to_file(HEADLINE_REVEAL_TEMPLATE, props, output_path)


# ============================================================
# dot-map → @remocn/numbers/dot-map
# ============================================================
DOT_MAP_TEMPLATE = '''// Auto-generated - dot-map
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
      from=$from
      to=$to
      places=$places
      counter=$counter
      mapColor=$mapColor
      dotColor=$dotColor
      cameraPan=$cameraPan
      landingRing=$landingRing
      counterFontSize=$counterFontSize
      duration=$duration
    />
  );
};

export default DotMapElement;
'''

def generate_dot_map(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "from" not in params or "to" not in params:
        raise ValueError("dot-map requer parâmetros 'from' e 'to'")
    props = {
        "from": str(params["from"]).upper(),
        "to": str(params["to"]).upper(),
        "places": params.get("places", {}),
        "counter": params.get("counter"),
        "mapColor": str(params.get("mapColor", "#1a1610")),
        "dotColor": str(params.get("dotColor", "#ffd600")),
        "cameraPan": bool(params.get("cameraPan", True)),
        "landingRing": bool(params.get("landingRing", True)),
        "counterFontSize": int(params.get("counterFontSize", 48)),
        "duration": int(params.get("duration", 150)),
    }
    gen.render_string_to_file(DOT_MAP_TEMPLATE, props, output_path)


# ============================================================
# handwrite → @remocn/typography/handwrite
# ============================================================
HANDWRITE_TEMPLATE = '''// Auto-generated - handwrite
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
  return <Handwrite text={text.toUpperCase()} fontSize=$fontSize color=$color fontFamily=$fontFamily progress=$progress stagger=$stagger letterSpacing=$letterSpacing />;
};

export default HandwriteElement;
'''

def generate_handwrite(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "text" not in params:
        raise ValueError("handwrite requer parâmetro 'text'")
    props = {
        "text": str(params["text"]),
        "fontSize": int(params.get("fontSize", 48)),
        "color": str(params.get("color", "#1a1610")),
        "fontFamily": str(params.get("fontFamily", "Caveat")),
        "progress": float(params.get("progress", 1)),
        "stagger": float(params.get("stagger", 0.04)),
        "letterSpacing": int(params.get("letterSpacing", 2)),
    }
    gen.render_string_to_file(HANDWRITE_TEMPLATE, props, output_path)


# ============================================================
# paper-wobble → @remocn/effects/paper-wobble
# ============================================================
PAPER_WOBBLE_TEMPLATE = '''// Auto-generated - paper-wobble
import { PaperWobble } from "@remocn/effects/paper-wobble";

export interface PaperWobbleElementProps {
  children: React.ReactNode;
  seed?: number;
  intensity?: number;
}

export const PaperWobbleElement = ({
  children,
  seed = 42,
  intensity = 1,
}: PaperWobbleElementProps) => {
  return <PaperWobble seed=$seed intensity=$intensity>$children</PaperWobble>;
};

export default PaperWobbleElement;
'''

def generate_paper_wobble(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    props = {
        "seed": int(params.get("seed", 42)),
        "intensity": float(params.get("intensity", 1)),
    }
    gen.render_string_to_file(PAPER_WOBBLE_TEMPLATE, props, output_path)


# ============================================================
# backdrop → @remocn/layout/backdrop
# ============================================================
BACKDROP_TEMPLATE = '''// Auto-generated - backdrop
import { Backdrop } from "@remocn/layout/backdrop";

export interface BackdropElementProps {
  ground?: string;
  theme?: string;
  grain?: boolean;
  className?: string;
  children?: React.ReactNode;
}

export const BackdropElement = ({
  ground = "paper",
  theme = "light",
  grain = true,
  className,
  children,
}: BackdropElementProps) => {
  return <Backdrop ground=$ground theme=$theme grain=$grain className=$className>$children</Backdrop>;
};

export default BackdropElement;
'''

def generate_backdrop(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    props = {
        "ground": str(params.get("ground", "paper")),
        "theme": str(params.get("theme", "light")),
        "grain": bool(params.get("grain", True)),
        "className": str(params.get("className", "")) or None,
    }
    props = {k: v for k, v in props.items() if v is not None}
    gen.render_string_to_file(BACKDROP_TEMPLATE, props, output_path)


# ============================================================
# carry-count → @remocn/numbers/carry-count
# ============================================================
CARRY_COUNT_TEMPLATE = '''// Auto-generated - carry-count
import { CarryCount } from "@remocn/numbers/carry-count";

export interface CarryCountElementProps {
  from: number;
  to: number;
  stepDuration?: number;
  fontSize?: number;
  blockStyle?: boolean;
  rotation?: number;
  soundTick?: boolean;
  soundPop?: boolean;
}

export const CarryCountElement = ({
  from,
  to,
  stepDuration = 0.07,
  fontSize = 48,
  blockStyle = true,
  rotation = 0,
  soundTick = true,
  soundPop = true,
}: CarryCountElementProps) => {
  return <CarryCount from=$from to=$to stepDuration=$stepDuration fontSize=$fontSize blockStyle=$blockStyle rotation=$rotation soundTick=$soundTick soundPop=$soundPop />;
};

export default CarryCountElement;
'''

def generate_carry_count(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "from" not in params or "to" not in params:
        raise ValueError("carry-count requer parâmetros 'from' e 'to'")
    props = {
        "from": int(params["from"]),
        "to": int(params["to"]),
        "stepDuration": float(params.get("stepDuration", 0.07)),
        "fontSize": int(params.get("fontSize", 48)),
        "blockStyle": bool(params.get("blockStyle", True)),
        "rotation": float(params.get("rotation", 0)),
        "soundTick": bool(params.get("soundTick", True)),
        "soundPop": bool(params.get("soundPop", True)),
    }
    gen.render_string_to_file(CARRY_COUNT_TEMPLATE, props, output_path)


# ============================================================
# live-ticker → @remocn/numbers/live-ticker
# ============================================================
LIVE_TICKER_TEMPLATE = '''// Auto-generated - live-ticker
import { LiveTicker } from "@remocn/numbers/live-ticker";

export interface LiveTickerElementProps {
  from: number;
  to: number;
  fontSize?: number;
  color?: string;
  backgroundColor?: string;
  duration?: number;
}

export const LiveTickerElement = ({
  from,
  to,
  fontSize = 48,
  color = "#fff",
  backgroundColor = "#1a1610",
  duration = 90,
}: LiveTickerElementProps) => {
  return <LiveTicker from=$from to=$to fontSize=$fontSize color=$color backgroundColor=$backgroundColor duration=$duration />;
};

export default LiveTickerElement;
'''

def generate_live_ticker(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "from" not in params or "to" not in params:
        raise ValueError("live-ticker requer parâmetros 'from' e 'to'")
    props = {
        "from": int(params["from"]),
        "to": int(params["to"]),
        "fontSize": int(params.get("fontSize", 48)),
        "color": str(params.get("color", "#fff")),
        "backgroundColor": str(params.get("backgroundColor", "#1a1610")),
        "duration": int(params.get("duration", 90)),
    }
    gen.render_string_to_file(LIVE_TICKER_TEMPLATE, props, output_path)


# ============================================================
# venn-merge → @remocn/motion-graphics/venn-merge
# ============================================================
VENN_MERGE_TEMPLATE = '''// Auto-generated - venn-merge
import { VennMerge } from "@remocn/motion-graphics/venn-merge";

export interface VennMergeElementProps {
  rings: Array<{ color: string; label?: string }>;
  lensColor?: string;
  lensLabel?: string;
}

export const VennMergeElement = ({
  rings,
  lensColor = "#ffd600",
  lensLabel = "",
}: VennMergeElementProps) => {
  return <VennMerge rings=$rings lensColor=$lensColor lensLabel=$lensLabel />;
};

export default VennMergeElement;
'''

def generate_venn_merge(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "rings" not in params:
        raise ValueError("venn-merge requer parâmetro 'rings'")
    props = {
        "rings": params["rings"],
        "lensColor": str(params.get("lensColor", "#ffd600")),
        "lensLabel": str(params.get("lensLabel", "")),
    }
    gen.render_string_to_file(VENN_MERGE_TEMPLATE, props, output_path)


# ============================================================
# card → @remocn/ui-blocks/card
# ============================================================
CARD_TEMPLATE = '''// Auto-generated - card
import { Card } from "@remocn/ui-blocks/card";

export interface CardElementProps {
  title: string;
  subtitle?: string;
  borderColor?: string;
  borderWidth?: number;
  background?: string;
  shadow?: boolean;
  rotation?: number;
}

export const CardElement = ({
  title,
  subtitle,
  borderColor = "#1a1610",
  borderWidth = 8,
  background = "#fff",
  shadow = true,
  rotation = 0,
}: CardElementProps) => {
  return <Card title={title.toUpperCase()} subtitle={subtitle?.toUpperCase()} borderColor=$borderColor borderWidth=$borderWidth background=$background shadow=$shadow rotation=$rotation />;
};

export default CardElement;
'''

def generate_card(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "title" not in params:
        raise ValueError("card requer parâmetro 'title'")
    props = {
        "title": str(params["title"]),
        "subtitle": str(params.get("subtitle", "")).upper() or None,
        "borderColor": str(params.get("borderColor", "#1a1610")),
        "borderWidth": int(params.get("borderWidth", 8)),
        "background": str(params.get("background", "#fff")),
        "shadow": bool(params.get("shadow", True)),
        "rotation": float(params.get("rotation", 0)),
    }
    props = {k: v for k, v in props.items() if v is not None}
    gen.render_string_to_file(CARD_TEMPLATE, props, output_path)


# ============================================================
# badge → @remocn/ui-blocks/badge
# ============================================================
BADGE_TEMPLATE = '''// Auto-generated - badge
import { Badge } from "@remocn/ui-blocks/badge";

export interface BadgeElementProps {
  text: string;
  color?: string;
  backgroundColor?: string;
  rotation?: number;
  vertical?: boolean;
}

export const BadgeElement = ({
  text,
  color = "#1a1610",
  backgroundColor = "#ffd600",
  rotation = 0,
  vertical = false,
}: BadgeElementProps) => {
  return <Badge text={text.toUpperCase()} color=$color backgroundColor=$backgroundColor rotation=$rotation vertical=$vertical />;
};

export default BadgeElement;
'''

def generate_badge(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "text" not in params:
        raise ValueError("badge requer parâmetro 'text'")
    props = {
        "text": str(params["text"]),
        "color": str(params.get("color", "#1a1610")),
        "backgroundColor": str(params.get("backgroundColor", "#ffd600")),
        "rotation": float(params.get("rotation", 0)),
        "vertical": bool(params.get("vertical", False)),
    }
    gen.render_string_to_file(BADGE_TEMPLATE, props, output_path)


# ============================================================
# ransom-note → @remocn/typography/ransom-note
# ============================================================
RANSOM_NOTE_ELEMENT_TEMPLATE = '''// Auto-generated - ransom-note element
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
  return <RansomNote text=$text style=$style color=$color fontFamily=$fontFamily size=$size stagger=$stagger />;
};

export default RansomNoteElement;
'''

def generate_ransom_note(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "text" not in params:
        raise ValueError("ransom-note requer parâmetro 'text'")
    props = {
        "text": str(params["text"]),
        "style": str(params.get("style", "cutout")),
        "color": str(params.get("color", "#1a1610")),
        "fontFamily": str(params.get("fontFamily", "ArialBlack")),
        "size": int(params.get("size", 72)),
        "stagger": float(params.get("stagger", 0.05)),
    }
    gen.render_string_to_file(RANSOM_NOTE_ELEMENT_TEMPLATE, props, output_path)


# ============================================================
# torn-paper → custom (paper-tear é transition)
# ============================================================
TORN_PAPER_TEMPLATE = '''// Auto-generated - torn-paper (custom shape)
import { useCurrentFrame, interpolate } from "remotion";

export interface TornPaperElementProps {
  box: [number, number, number, number]; // x, y, w, h
  color?: string;
  rotation?: number;
  seed?: number;
}

export const TornPaper = ({
  box,
  color = "#e9dcbc",
  rotation = 0,
  seed = 42,
}: TornPaperElementProps) => {
  const frame = useCurrentFrame();
  // Torn paper shape using clip-path with seeded random
  const points = generateTornPoints(box[2], box[3], seed);
  const clipPath = `polygon(${points.map(p => `${p.x}px ${p.y}px`).join(", ")})`;
  
  return (
    <div
      style={{
        position: "absolute",
        left: box[0],
        top: box[1],
        width: box[2],
        height: box[3],
        background: color,
        clipPath,
        transform: `rotate($$rotationdeg)`,
        filter: "drop-shadow(0 4px 8px rgba(0,0,0,0.3))",
      }}
    />
  );
};

function generateTornPoints(w: number, h: number, seed: number): Array<{ x: number; y: number }> {
  // Deterministic torn edge using seeded random
  const random = mulberry32(seed);
  const points = [];
  const step = 20;
  
  // Top edge (left to right)
  for (let x = 0; x <= w; x += step) {
    const y = random() * 15;
    points.push({ x, y });
  }
  // Right edge (top to bottom)
  for (let y = 0; y <= h; y += step) {
    const x = w - random() * 15;
    points.push({ x, y });
  }
  // Bottom edge (right to left)
  for (let x = w; x >= 0; x -= step) {
    const y = h + random() * 15;
    points.push({ x, y });
  }
  // Left edge (bottom to top)
  for (let y = h; y >= 0; y -= step) {
    const x = random() * 15;
    points.push({ x, y });
  }
  
  return points;
}

function mulberry32(a: number) {
  return function() {
    var t = a += 0x6D2B79F5;
    t = Math.imul(t ^ t >>> 15, t | 1);
    t ^= t + Math.imul(t ^ t >>> 7, t | 61);
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  }
}

export default TornPaper;
'''

def generate_torn_paper(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    if "box" not in params:
        raise ValueError("torn-paper requer parâmetro 'box'")
    props = {
        "box": params["box"],
        "color": str(params.get("color", "#e9dcbc")),
        "rotation": float(params.get("rotation", 0)),
        "seed": int(params.get("seed", 42)),
    }
    gen.render_string_to_file(TORN_PAPER_TEMPLATE, props, output_path)


# ============================================================
# tape → custom (não existe no remocn)
# ============================================================
TAPE_TEMPLATE = '''// Auto-generated - tape (custom zigzag)
import { useCurrentFrame } from "remotion";

export interface TapeElementProps {
  text?: string;
  color?: string;
  rotation?: number;
  zigzag?: boolean;
  width?: number;
  height?: number;
}

export const Tape = ({
  text,
  color = "#ffd600",
  rotation = 0,
  zigzag = true,
  width = 200,
  height = 40,
}: TapeElementProps) => {
  const frame = useCurrentFrame();
  
  const points = zigzag ? generateZigzagPoints(width, height) : [
    { x: 0, y: 0 },
    { x: width, y: 0 },
    { x: width, y: height },
    { x: 0, y: height },
  ];
  
  const clipPath = `polygon(${points.map(p => `${p.x}px ${p.y}px`).join(", ")})`;
  
  return (
    <div
      style={{
        position: "absolute",
        width,
        height,
        background: color,
        clipPath,
        transform: `rotate($$rotationdeg)`,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        fontFamily: "CourierB",
        fontSize: 18,
        fontWeight: 700,
        color: "#1a1610",
      }}
    >
      {text && text.toUpperCase()}
    </div>
  );
};

function generateZigzagPoints(w: number, h: number): Array<{ x: number; y: number }> {
  const points = [];
  const amplitude = h * 0.4;
  const frequency = 4;
  const step = w / 20;
  
  // Top zigzag
  for (let x = 0; x <= w; x += step) {
    const y = (h / 2) + amplitude * Math.sin((x / w) * frequency * Math.PI * 2);
    points.push({ x, y });
  }
  // Bottom zigzag (reverse)
  for (let x = w; x >= 0; x -= step) {
    const y = (h / 2) - amplitude * Math.sin((x / w) * frequency * Math.PI * 2);
    points.push({ x, y });
  }
  
  return points;
}

export default Tape;
'''

def generate_tape(params: dict[str, Any], output_path: Path, generator: RemocnGenerator | None = None) -> None:
    gen = generator or DEFAULT_GENERATOR
    props = {
        "text": str(params.get("text", "")).upper() or None,
        "color": str(params.get("color", "#ffd600")),
        "rotation": float(params.get("rotation", 0)),
        "zigzag": bool(params.get("zigzag", True)),
        "width": int(params.get("width", 200)),
        "height": int(params.get("height", 40)),
    }
    props = {k: v for k, v in props.items() if v is not None}
    gen.render_string_to_file(TAPE_TEMPLATE, props, output_path)