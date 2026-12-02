import React from "react";
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import {
  FONT_BODY,
  KineticWords,
  LiquidGlassCard,
  LiquidPill,
  LiquidScene,
} from "../components/LiquidGlass";

export const Scene1Awakening: React.FC<{ durationInFrames: number }> = ({
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const logoSpring = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 115, mass: 0.75 },
  });
  const logoY = interpolate(logoSpring, [0, 1], [-40, 0]);
  const logoScale = interpolate(logoSpring, [0, 1], [0.78, 1]);
  const floatY = Math.sin((frame / 60) * 1.8) * 7;

  const subOpacity = interpolate(frame, [52, 82], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const subY = interpolate(frame, [52, 82], [22, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const ringRadius = interpolate(frame, [0, 90], [180, 760], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const ringOpacity = interpolate(frame, [0, 20, 90], [0, 0.55, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <LiquidScene durationInFrames={durationInFrames} fadeInFrames={18} fadeOutFrames={24}>
      {/* Expanding Liquid Refraction Ring */}
      <div
        style={{
          position: "absolute",
          width: ringRadius,
          height: ringRadius,
          borderRadius: "50%",
          border: "2px solid rgba(34, 232, 255, 0.55)",
          boxShadow: "0 0 40px rgba(34, 232, 255, 0.35)",
          opacity: ringOpacity,
          pointerEvents: "none",
        }}
      />

      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          textAlign: "center",
          gap: 28,
          maxWidth: 1460,
          padding: "0 48px",
        }}
      >
        <LiquidPill text="HEYNOVA • EDITION v2.0.0" accent="#22E8FF" delay={6} />

        {/* Levitating Liquid Glass Logo Capsule */}
        <div
          style={{
            opacity: logoSpring,
            transform: `translateY(${logoY + floatY}px) scale(${logoScale})`,
          }}
        >
          <LiquidGlassCard
            radius={48}
            accent="#22E8FF"
            delay={4}
            style={{
              padding: "14px 28px",
              display: "flex",
              alignItems: "center",
              gap: 22,
            }}
          >
            <Img
              src={staticFile("logo.png")}
              style={{
                width: 96,
                height: 96,
                borderRadius: 26,
                objectFit: "cover",
                boxShadow: "0 0 36px rgba(34, 232, 255, 0.45)",
              }}
            />
            <div style={{ textAlign: "left" }}>
              <div
                style={{
                  fontSize: 34,
                  fontWeight: 800,
                  letterSpacing: "-0.03em",
                  color: "#FFFFFF",
                }}
              >
                HeyNova
              </div>
              <div
                style={{
                  fontSize: 18,
                  color: "#7DD3FC",
                  fontWeight: 600,
                }}
              >
                Spatial AI Desktop Companion
              </div>
            </div>
          </LiquidGlassCard>
        </div>

        {/* Kinetic Split Headline */}
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <KineticWords
            words={["The", "living", "AI", "that"]}
            startFrame={18}
            stagger={4}
            fontSize={92}
          />
          <KineticWords
            words={["lives", "in", "your", "notch."]}
            startFrame={32}
            stagger={5}
            fontSize={98}
            gradientFromIndex={0}
          />
        </div>

        <p
          style={{
            margin: 0,
            maxWidth: 1020,
            fontFamily: FONT_BODY,
            fontSize: 28,
            lineHeight: 1.5,
            color: "#CBD5E1",
            opacity: subOpacity,
            transform: `translateY(${subY}px)`,
          }}
        >
          Expressive 60 FPS OLED eyes, 16+ spoken languages, live Microsoft Word sync,
          152+ OS &amp; Office tools &mdash; 100% private on your PC.
        </p>

        {/* Bottom Glass Telemetry Strip */}
        <div
          style={{
            display: "flex",
            gap: 18,
            marginTop: 10,
            flexWrap: "wrap",
            justifyContent: "center",
          }}
        >
          <LiquidPill text="16+ LANGUAGES" accent="#22E8FF" delay={68} />
          <LiquidPill text="152+ AI TOOLS" accent="#818CF8" delay={76} />
          <LiquidPill text="58 OLED EMOTIONS" accent="#F472B6" delay={84} />
          <LiquidPill text="9 OS EDITIONS" accent="#34D399" delay={92} />
        </div>
      </div>
    </LiquidScene>
  );
};
