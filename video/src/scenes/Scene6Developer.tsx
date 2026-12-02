import React from "react";
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import {
  FONT_BODY,
  FONT_DISPLAY,
  FONT_MONO,
  KineticWords,
  LiquidGlassCard,
  LiquidPill,
  LiquidScene,
} from "../components/LiquidGlass";

const STACK_TAGS = [
  "Python & PySide6",
  "Cozmo 60 FPS OLED",
  "Hybrid Ollama + Gemini",
  "Win32 / COM / Browser CDP",
  "Piper & ONNX ASR",
  "SQLite WAL + Semantic RAG",
];

export const Scene6Developer: React.FC<{ durationInFrames: number }> = ({
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const photoProg = spring({
    frame: Math.max(0, frame - 12),
    fps,
    config: { damping: 14, stiffness: 110, mass: 0.8 },
  });
  const photoScale = interpolate(photoProg, [0, 1], [0.84, 1]);
  const ringRotate = frame * 0.8;

  const quoteOpacity = interpolate(frame, [46, 74], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const quoteY = interpolate(frame, [46, 74], [20, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const lockupProg = spring({
    frame: Math.max(0, frame - 105),
    fps,
    config: { damping: 16, stiffness: 120, mass: 0.7 },
  });

  return (
    <LiquidScene durationInFrames={durationInFrames} fadeInFrames={24} fadeOutFrames={12}>
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 28,
          width: "100%",
          maxWidth: 1460,
          padding: "0 56px",
        }}
      >
        <LiquidPill text="ABOUT THE DEVELOPER" accent="#22E8FF" delay={6} />

        {/* Main Liquid Glass Developer Card */}
        <LiquidGlassCard
          delay={8}
          radius={38}
          accent="#22E8FF"
          style={{
            width: "100%",
            padding: "46px 52px",
          }}
        >
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "360px 1fr",
              gap: 50,
              alignItems: "center",
            }}
          >
            {/* Glowing Liquid Halo Portrait */}
            <div
              style={{
                position: "relative",
                width: 340,
                height: 340,
                margin: "0 auto",
                opacity: photoProg,
                transform: `scale(${photoScale})`,
              }}
            >
              {/* Rotating Iridescent Rim */}
              <div
                style={{
                  position: "absolute",
                  inset: -8,
                  borderRadius: 56,
                  background:
                    "conic-gradient(from 0deg, #22E8FF, #818CF8, #F472B6, #34D399, #22E8FF)",
                  transform: `rotate(${ringRotate * 0.35}deg)`,
                  filter: "blur(10px)",
                  opacity: 0.75,
                }}
              />
              <div
                style={{
                  position: "relative",
                  width: "100%",
                  height: "100%",
                  borderRadius: 48,
                  padding: 5,
                  background:
                    "linear-gradient(135deg, #22E8FF 0%, #818CF8 50%, #F472B6 100%)",
                  boxShadow: "0 24px 60px rgba(34, 232, 255, 0.32)",
                }}
              >
                <div
                  style={{
                    width: "100%",
                    height: "100%",
                    borderRadius: 43,
                    overflow: "hidden",
                    background: "#05070e",
                  }}
                >
                  <Img
                    src={staticFile("developer-photo.png")}
                    style={{
                      width: "100%",
                      height: "100%",
                      objectFit: "cover",
                      objectPosition: "center 14%",
                    }}
                  />
                </div>
              </div>
            </div>

            {/* Bio, Role & Engineering Stack */}
            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              <div
                style={{
                  fontFamily: FONT_MONO,
                  fontSize: 16,
                  fontWeight: 700,
                  letterSpacing: "0.14em",
                  color: "#22E8FF",
                }}
              >
                CREATOR, ARCHITECT &amp; LEAD DEVELOPER
              </div>

              <KineticWords
                words={["Arnav", "Khari"]}
                startFrame={20}
                stagger={6}
                fontSize={76}
                gradientFromIndex={1}
                style={{ justifyContent: "flex-start" }}
              />

              <p
                style={{
                  margin: 0,
                  fontFamily: FONT_BODY,
                  fontSize: 23,
                  lineHeight: 1.55,
                  color: "#E2E8F0",
                  opacity: quoteOpacity,
                  transform: `translateY(${quoteY}px)`,
                }}
              >
                &ldquo;I created HeyNova to give every desktop a fast, multilingual,
                expressive AI companion &mdash; one that lives in your notch, gets real
                Office &amp; coding work done, and keeps your personal memories 100%
                private on your own PC.&rdquo;
              </p>

              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  gap: 10,
                  marginTop: 8,
                }}
              >
                {STACK_TAGS.map((tag, idx) => {
                  const tagProg = spring({
                    frame: Math.max(0, frame - (64 + idx * 6)),
                    fps,
                    config: { damping: 16, stiffness: 140, mass: 0.6 },
                  });
                  return (
                    <span
                      key={tag}
                      style={{
                        fontFamily: FONT_MONO,
                        fontSize: 14,
                        fontWeight: 700,
                        padding: "8px 16px",
                        borderRadius: 999,
                        background: "rgba(255, 255, 255, 0.08)",
                        border: "1px solid rgba(34, 232, 255, 0.34)",
                        color: "#E0F2FE",
                        opacity: tagProg,
                        transform: `translateY(${interpolate(tagProg, [0, 1], [12, 0])}px)`,
                      }}
                    >
                      {tag}
                    </span>
                  );
                })}
              </div>
            </div>
          </div>
        </LiquidGlassCard>

        {/* Closing Finale Lockup */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 18,
            opacity: lockupProg,
            transform: `translateY(${interpolate(lockupProg, [0, 1], [16, 0])}px)`,
          }}
        >
          <Img
            src={staticFile("logo.png")}
            style={{
              width: 54,
              height: 54,
              borderRadius: 16,
              boxShadow: "0 0 24px rgba(34, 232, 255, 0.45)",
            }}
          />
          <span
            style={{
              fontFamily: FONT_DISPLAY,
              fontSize: 28,
              fontWeight: 800,
              letterSpacing: "-0.02em",
              color: "#FFFFFF",
            }}
          >
            HeyNova <span style={{ color: "#22E8FF" }}>v2.0.0</span>
          </span>
          <span style={{ color: "#64748B", fontSize: 24 }}>&bull;</span>
          <span style={{ fontSize: 22, color: "#CBD5E1", fontWeight: 600 }}>
            Built by <strong style={{ color: "#FFFFFF" }}>Arnav Khari</strong>
          </span>
        </div>
      </div>
    </LiquidScene>
  );
};
