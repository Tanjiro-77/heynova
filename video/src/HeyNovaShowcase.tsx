import React from "react";
import { AbsoluteFill, Sequence } from "remotion";
import { LiquidBackdrop } from "./components/LiquidBackdrop";
import { Scene1Awakening } from "./scenes/Scene1Awakening";
import { Scene2LivingNotch } from "./scenes/Scene2LivingNotch";
import { Scene3VoiceWord } from "./scenes/Scene3VoiceWord";
import { Scene4Superpowers } from "./scenes/Scene4Superpowers";
import { Scene5CrossPlatform } from "./scenes/Scene5CrossPlatform";
import { Scene6Developer } from "./scenes/Scene6Developer";

/**
 * HeyNova v2.0.0 — 30-Second (1800 frames @ 60 FPS) Liquid Glass Showcase
 * Smooth overlapping transitions across 6 scenes ending with Developer Spotlight.
 */
export const HeyNovaShowcase: React.FC = () => {
  return (
    <AbsoluteFill>
      <LiquidBackdrop />

      <Sequence from={0} durationInFrames={275}>
        <Scene1Awakening durationInFrames={275} />
      </Sequence>

      <Sequence from={250} durationInFrames={320}>
        <Scene2LivingNotch durationInFrames={320} />
      </Sequence>

      <Sequence from={545} durationInFrames={355}>
        <Scene3VoiceWord durationInFrames={355} />
      </Sequence>

      <Sequence from={875} durationInFrames={380}>
        <Scene4Superpowers durationInFrames={380} />
      </Sequence>

      <Sequence from={1230} durationInFrames={250}>
        <Scene5CrossPlatform durationInFrames={250} />
      </Sequence>

      <Sequence from={1455} durationInFrames={345}>
        <Scene6Developer durationInFrames={345} />
      </Sequence>
    </AbsoluteFill>
  );
};
