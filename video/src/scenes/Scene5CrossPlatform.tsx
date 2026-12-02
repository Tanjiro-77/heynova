import React from "react";
import { useCurrentFrame } from "remotion";
import {
  FONT_DISPLAY,
  FONT_MONO,
  KineticWords,
  LiquidGlassCard,
  LiquidPill,
  LiquidScene,
} from "../components/LiquidGlass";

const PLATFORMS = [
  {
    os: "Windows 10 / 11",
    accent: "#22E8FF",
    pkg: "HeyNova-Setup-2.0.0.exe",
    detail: "Standard, No-Admin User, Lite & Portable ZIP builds + 5-Stage Live Setup",
  },
  {
    os: "macOS Silicon & Intel",
    accent: "#A78BFA",
    pkg: "HeyNova-2.0.0-macOS.dmg",
    detail: "Native arm64 (M1–M4) & x86_64 disk images with notch alignment",
  },
  {
    os: "Linux Desktop",
    accent: "#34D399",
    pkg: ".AppImage & .deb",
    detail: "Universal portable AppImage and Ubuntu/Debian packages with Qt XCB",
  },
];

export const Scene5CrossPlatform: React.FC<{ durationInFrames: number }> = ({
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const hoverOffset = Math.sin((frame / 60) * 2.2) * 6;

  return (
    <LiquidScene durationInFrames={durationInFrames}>
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 32,
          width: "100%",
          maxWidth: 1520,
          padding: "0 56px",
        }}
      >
        <LiquidPill text="ALL 9 EDITIONS • 100% LOCAL PRIVACY" accent="#34D399" delay={4} />

        <KineticWords
          words={["Zero", "cloud", "lock-in.", "Your", "PC,", "your", "data."]}
          startFrame={10}
          stagger={4}
          fontSize={74}
          gradientFromIndex={3}
        />

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(3, 1fr)",
            gap: 24,
            width: "100%",
          }}
        >
          {PLATFORMS.map((p, idx) => (
            <LiquidGlassCard
              key={p.os}
              delay={18 + idx * 10}
              radius={28}
              accent={p.accent}
              tiltY={(idx - 1) * -6}
              style={{
                padding: "32px 28px",
                transform: `translateY(${idx === 1 ? -hoverOffset : hoverOffset}px)`,
              }}
            >
              <div
                style={{
                  fontFamily: FONT_MONO,
                  fontSize: 13,
                  fontWeight: 700,
                  color: p.accent,
                  letterSpacing: "0.1em",
                  marginBottom: 10,
                }}
              >
                EDITION 0{idx + 1}
              </div>
              <div
                style={{
                  fontFamily: FONT_DISPLAY,
                  fontSize: 30,
                  fontWeight: 800,
                  color: "#FFFFFF",
                  marginBottom: 12,
                }}
              >
                {p.os}
              </div>
              <div
                style={{
                  display: "inline-block",
                  fontFamily: FONT_MONO,
                  fontSize: 14,
                  fontWeight: 700,
                  padding: "6px 12px",
                  borderRadius: 10,
                  background: `${p.accent}22`,
                  border: `1px solid ${p.accent}55`,
                  color: p.accent,
                  marginBottom: 14,
                }}
              >
                {p.pkg}
              </div>
              <p style={{ margin: 0, fontSize: 18, lineHeight: 1.5, color: "#CBD5E1" }}>
                {p.detail}
              </p>
            </LiquidGlassCard>
          ))}
        </div>

        <LiquidGlassCard
          delay={52}
          radius={999}
          accent="#34D399"
          style={{ padding: "14px 32px" }}
        >
          <span style={{ fontFamily: FONT_MONO, fontSize: 17, fontWeight: 700, color: "#E2E8F0" }}>
            Memories, Tasks, Habits &amp; RAG stored in{" "}
            <span style={{ color: "#34D399" }}>%LOCALAPPDATA%\HeyNova\</span> &bull; Upgrade-Safe
          </span>
        </LiquidGlassCard>
      </div>
    </LiquidScene>
  );
};
