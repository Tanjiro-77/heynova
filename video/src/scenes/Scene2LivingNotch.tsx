import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";
import { HeyNovaNotch, NovaState } from "../components/HeyNovaNotch";
import {
  FONT_BODY,
  FONT_MONO,
  KineticWords,
  LiquidGlassCard,
  LiquidPill,
  LiquidScene,
} from "../components/LiquidGlass";

const PHASES: Array<{
  at: number;
  mode: NovaState;
  shape: "notch" | "island";
  title: string;
  sub: string;
}> = [
  {
    at: 0,
    mode: "idle",
    shape: "notch",
    title: "Cursor-Tracking OLED",
    sub: "Living Cozmo-style eyes follow your pointer & blink naturally",
  },
  {
    at: 64,
    mode: "listening",
    shape: "notch",
    title: "Listening Cleanly",
    sub: "Silero VAD + 9-bar spectrum detects speech in 16+ languages",
  },
  {
    at: 128,
    mode: "thinking",
    shape: "island",
    title: "Dynamic Island Morph",
    sub: "Hybrid Ollama + Gemini routing across 152+ tools",
  },
  {
    at: 192,
    mode: "speaking",
    shape: "island",
    title: "Speaking Aloud",
    sub: "Lip-synced animated jaw with Piper & neural voices",
  },
  {
    at: 252,
    mode: "love",
    shape: "notch",
    title: "58 Expressive Emotions",
    sub: "Pet the notch anytime for heart eyes & floating particles",
  },
];

export const Scene2LivingNotch: React.FC<{ durationInFrames: number }> = ({
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const currentPhase =
    [...PHASES].reverse().find((p) => frame >= p.at) || PHASES[0];

  const notchSpring = spring({
    frame: Math.max(0, frame - 8),
    fps,
    config: { damping: 14, stiffness: 110, mass: 0.8 },
  });

  const floatY = Math.sin((frame / 60) * 2.1) * 8;

  return (
    <LiquidScene durationInFrames={durationInFrames}>
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 36,
          width: "100%",
          maxWidth: 1520,
          padding: "0 56px",
        }}
      >
        <LiquidPill
          text="60 FPS DYNAMIC NOTCH & ISLAND HUD"
          accent="#22E8FF"
          delay={4}
        />

        <KineticWords
          words={["A", "notch", "with", "real", "personality."]}
          startFrame={10}
          stagger={4}
          fontSize={78}
          gradientFromIndex={3}
        />

        {/* Centerpiece Oversized Liquid Glass Notch Stage */}
        <div
          style={{
            position: "relative",
            width: "100%",
            display: "flex",
            justifyContent: "center",
            alignItems: "center",
            padding: "28px 0",
          }}
        >
          {/* Floating Left Feature Glass Chips */}
          <div
            style={{
              position: "absolute",
              left: 20,
              display: "flex",
              flexDirection: "column",
              gap: 16,
            }}
          >
            <LiquidGlassCard
              delay={20}
              radius={22}
              accent="#22E8FF"
              tiltY={8}
              style={{ padding: "16px 24px", width: 310 }}
            >
              <div style={{ fontFamily: FONT_MONO, fontSize: 13, color: "#22E8FF", fontWeight: 700 }}>
                LIVE LOOK STUDIO
              </div>
              <div style={{ fontSize: 20, fontWeight: 700, marginTop: 4 }}>
                Notch &harr; Dynamic Island
              </div>
              <div style={{ fontSize: 14, color: "#94A3B8", marginTop: 4 }}>
                9 chassis colors &bull; 8 eye glows
              </div>
            </LiquidGlassCard>

            <LiquidGlassCard
              delay={32}
              radius={22}
              accent="#F472B6"
              tiltY={8}
              style={{ padding: "16px 24px", width: 310 }}
            >
              <div style={{ fontFamily: FONT_MONO, fontSize: 13, color: "#F472B6", fontWeight: 700 }}>
                EXPRESSIONS &amp; OUTFITS
              </div>
              <div style={{ fontSize: 20, fontWeight: 700, marginTop: 4 }}>
                58 OLED Emotions
              </div>
              <div style={{ fontSize: 14, color: "#94A3B8", marginTop: 4 }}>
                Headphones, Shades, Crown, Halo
              </div>
            </LiquidGlassCard>
          </div>

          {/* Center Scaling Notch */}
          <div
            style={{
              transform: `translateY(${floatY}px) scale(${1.18 * notchSpring})`,
            }}
          >
            <HeyNovaNotch
              mode={currentPhase.mode}
              shape={currentPhase.shape}
              label={currentPhase.title}
              subLabel={currentPhase.sub}
            />
          </div>

          {/* Floating Right Feature Glass Chips */}
          <div
            style={{
              position: "absolute",
              right: 20,
              display: "flex",
              flexDirection: "column",
              gap: 16,
            }}
          >
            <LiquidGlassCard
              delay={26}
              radius={22}
              accent="#F97316"
              tiltY={-8}
              style={{ padding: "16px 24px", width: 310 }}
            >
              <div style={{ fontFamily: FONT_MONO, fontSize: 13, color: "#FB923C", fontWeight: 700 }}>
                MUSIC + SOUNDSCAPES
              </div>
              <div style={{ fontSize: 20, fontWeight: 700, marginTop: 4 }}>
                Synced Lyrics + Rain
              </div>
              <div style={{ fontSize: 14, color: "#94A3B8", marginTop: 4 }}>
                6 visualizer bars &bull; Focus ring
              </div>
            </LiquidGlassCard>

            <LiquidGlassCard
              delay={38}
              radius={22}
              accent="#34D399"
              tiltY={-8}
              style={{ padding: "16px 24px", width: 310 }}
            >
              <div style={{ fontFamily: FONT_MONO, fontSize: 13, color: "#34D399", fontWeight: 700 }}>
                STEALTH TELEPROMPTER
              </div>
              <div style={{ fontSize: 20, fontWeight: 700, marginTop: 4 }}>
                Invisible to Recordings
              </div>
              <div style={{ fontSize: 14, color: "#94A3B8", marginTop: 4 }}>
                Standby sleep &bull; &ldquo;Hey Nova&rdquo; wake
              </div>
            </LiquidGlassCard>
          </div>
        </div>

        {/* Interactive State Stepper Pills */}
        <div style={{ display: "flex", gap: 14, marginTop: 14 }}>
          {PHASES.map((p) => {
            const active = p.mode === currentPhase.mode;
            return (
              <div
                key={p.mode}
                style={{
                  padding: "10px 22px",
                  borderRadius: 999,
                  fontFamily: FONT_BODY,
                  fontSize: 17,
                  fontWeight: 700,
                  background: active
                    ? "rgba(34, 232, 255, 0.22)"
                    : "rgba(255, 255, 255, 0.06)",
                  border: active
                    ? "1.5px solid #22E8FF"
                    : "1px solid rgba(255, 255, 255, 0.14)",
                  color: active ? "#FFFFFF" : "#94A3B8",
                  boxShadow: active ? "0 0 24px rgba(34, 232, 255, 0.35)" : "none",
                }}
              >
                {p.mode.toUpperCase()}
              </div>
            );
          })}
        </div>
      </div>
    </LiquidScene>
  );
};
