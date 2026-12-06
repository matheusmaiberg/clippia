// Auto-generated - shards-to-grid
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
      images=['img1.png', 'img2.png']
      crops={crops.length > 0 ? crops : undefined}
      captions={captions.length > 0 ? captions : undefined}
      layout="grid"
      halftone=true
      faceDetection=true
      captionFontSize=32
      captionColor="#fff"
      paperColor="#e9dcbc"
      tapeColors=['#c9b896', '#ffd600']
      rotation=0.0
      entranceDirection="left"
      overshoot=0.34
      animation="slide_only"
      duration=90
    />
  );
};

export default ShardsToGridElement;
