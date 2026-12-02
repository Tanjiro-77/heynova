import React from "react";
import { Composition } from "remotion";
import { HeyNovaShowcase } from "./HeyNovaShowcase";

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="HeyNovaShowcase"
      component={HeyNovaShowcase}
      durationInFrames={1800}
      fps={60}
      width={1920}
      height={1080}
    />
  );
};
