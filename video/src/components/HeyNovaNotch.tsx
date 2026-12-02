import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { FONT_DISPLAY, FONT_MONO } from "./LiquidGlass";

export type NovaState =
  | "idle"
  | "listening"
  | "thinking"
  | "speaking"
  | "music"
  | "love";

interface HeyNovaNotchProps {
  mode: NovaState;
  shape?: "notch" | "island";
  eyeColor?: string;
  scale?: number;
  label?: string;
  subLabel?: string;
}

export const HeyNovaNotch: React.FC<HeyNovaNotchProps> = ({
  mode,
  shape = "notch",
  eyeColor = "#22E8FF",
  scale = 1,
  label = "HeyNova",
  subLabel,
}) => {
  const frame = useCurrentFrame();
  const t = frame / 60;

  const accentMap: Record<NovaState, string> = {
    idle: eyeColor,
    listening: "#F97316",
    thinking: "#A78BFA",
    speaking: "#22E8FF",
    music: "#FB7185",
    love: "#FB7185",
  };
  const activeAccent = accentMap[mode] || eyeColor;

  // Natural blinking in idle state
  const blinkCycle = frame % 165;
  const blinkScale =
    mode === "idle" && blinkCycle > 150
      ? Math.max(0.14, Math.abs(Math.cos(((blinkCycle - 150) / 15) * Math.PI)))
      : 1;

  // Eye gaze sweep
  const lookX =
    mode === "idle"
      ? Math.sin(t * 1.8) * 14
      : mode === "thinking"
        ? Math.sin(t * 2.5) * 16
        : 0;
  const lookY =
    mode === "listening" || mode === "speaking"
      ? -8
      : mode === "thinking"
        ? -10
        : Math.cos(t * 1.4) * 5;

  const width = mode === "music" ? 640 : 540;
  const height = mode === "music" ? 210 : 176;
  const borderRadius = shape === "island" ? 88 : 44;

  return (
    <div
      style={{
        position: "relative",
        width,
        height,
        borderRadius,
        borderTopLeftRadius: shape === "notch" ? 22 : borderRadius,
        borderTopRightRadius: shape === "notch" ? 22 : borderRadius,
        background:
          "linear-gradient(160deg, rgba(14, 18, 30, 0.94) 0%, rgba(3, 5, 11, 0.98) 100%)",
        backdropFilter: "blur(28px) saturate(180%)",
        border: `2px solid ${activeAccent}88`,
        boxShadow: `
          0 36px 90px -16px rgba(0, 0, 0, 0.85),
          0 0 64px -10px ${activeAccent}66,
          inset 0 2px 1px rgba(255, 255, 255, 0.38)
        `,
        transform: `scale(${scale})`,
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        padding: "20px 30px",
        overflow: "hidden",
      }}
    >
      {/* Internal OLED Glow Aura */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: `radial-gradient(circle at 30% 55%, ${activeAccent}2E, transparent 62%)`,
          pointerEvents: "none",
        }}
      />

      {/* Top Status Strip */}
      <div
        style={{
          position: "relative",
          zIndex: 1,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 8,
            padding: "4px 12px",
            borderRadius: 999,
            background: "rgba(255, 255, 255, 0.08)",
            fontFamily: FONT_MONO,
            fontSize: 13,
            fontWeight: 700,
            color: "#E2E8F0",
          }}
        >
          <span
            style={{
              width: 8,
              height: 8,
              borderRadius: "50%",
              background: activeAccent,
              boxShadow: `0 0 10px ${activeAccent}`,
            }}
          />
          <span>{mode.toUpperCase()}</span>
        </div>
        <span
          style={{
            fontFamily: FONT_MONO,
            fontSize: 12,
            fontWeight: 600,
            color: "rgba(148, 163, 184, 0.85)",
            letterSpacing: "0.08em",
          }}
        >
          60 FPS OLED
        </span>
      </div>

      {/* Main Face + Label Row */}
      <div
        style={{
          position: "relative",
          zIndex: 1,
          display: "flex",
          alignItems: "center",
          gap: 28,
        }}
      >
        {/* Cozmo OLED Face Box */}
        <div
          style={{
            position: "relative",
            width: 168,
            height: 92,
            borderRadius: 28,
            background: "#04060c",
            border: "1px solid rgba(255,255,255,0.14)",
            boxShadow: `inset 0 0 28px ${activeAccent}26`,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            flexShrink: 0,
            overflow: "hidden",
          }}
        >
          {mode === "love" ? (
            <div style={{ display: "flex", gap: 24, alignItems: "center" }}>
              {[0, 1].map((idx) => {
                const beat = 1 + Math.sin(t * 7) * 0.1;
                return (
                  <div
                    key={idx}
                    style={{
                      width: 24,
                      height: 24,
                      background: "#FB7185",
                      borderRadius: "50% 50% 4px 50%",
                      transform: `rotate(-45deg) scale(${beat})`,
                      boxShadow: "0 0 18px #FB7185",
                    }}
                  />
                );
              })}
            </div>
          ) : (
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 24,
                transform: `translate(${lookX}px, ${lookY}px)`,
              }}
            >
              {[0, 1].map((idx) => {
                const rightSquint = mode === "thinking" && idx === 1 ? 0.65 : 1;
                return (
                  <div
                    key={idx}
                    style={{
                      width: 24,
                      height: Math.max(6, 40 * blinkScale * rightSquint),
                      borderRadius: 11,
                      background: activeAccent,
                      boxShadow: `0 0 22px ${activeAccent}, 0 0 6px #FFFFFF`,
                      position: "relative",
                      overflow: "hidden",
                    }}
                  >
                    <div
                      style={{
                        position: "absolute",
                        top: 3,
                        left: 3,
                        right: 3,
                        height: "24%",
                        borderRadius: 6,
                        background: "rgba(255,255,255,0.38)",
                      }}
                    />
                  </div>
                );
              })}
            </div>
          )}

          {/* Mode-Specific Mouth / Spectrum */}
          {mode === "listening" && (
            <div style={{ display: "flex", gap: 4, alignItems: "center", marginTop: 8, height: 18 }}>
              {Array.from({ length: 9 }, (_, i) => {
                const bh = 5 + Math.abs(Math.sin(t * 9 + i * 0.65)) * 14;
                return (
                  <div
                    key={i}
                    style={{
                      width: 4,
                      height: bh,
                      borderRadius: 99,
                      background: i >= 3 && i <= 5 ? "#FB923C" : "#F97316",
                    }}
                  />
                );
              })}
            </div>
          )}

          {mode === "thinking" && (
            <svg width="56" height="16" viewBox="0 0 56 16" style={{ marginTop: 6 }}>
              <path
                d={`M 8 12 Q 28 ${2 + Math.sin(t * 4) * 5} 48 12`}
                fill="none"
                stroke="#E2E8F0"
                strokeWidth="4"
                strokeLinecap="round"
              />
            </svg>
          )}

          {(mode === "speaking" || mode === "music") && (
            <div
              style={{
                width: 34,
                height: 8 + Math.abs(Math.sin(t * 13)) * 14,
                marginTop: 7,
                borderRadius: "6px 6px 14px 14px",
                background: "#FFFFFF",
                display: "flex",
                justifyContent: "center",
                alignItems: "flex-end",
                overflow: "hidden",
              }}
            >
              <div
                style={{
                  width: "58%",
                  height: "45%",
                  borderRadius: 99,
                  background: "#FB7185",
                }}
              />
            </div>
          )}

          {/* Floating Thinking Orbs */}
          {mode === "thinking" &&
            [0, 1, 2].map((o) => {
              const p = (t * 0.9 + o * 0.33) % 1;
              return (
                <div
                  key={o}
                  style={{
                    position: "absolute",
                    right: 12 + o * 10,
                    bottom: 12 + p * 54,
                    width: 6 + o,
                    height: 6 + o,
                    borderRadius: "50%",
                    background: o % 2 === 0 ? "#C4B5FD" : "#22E8FF",
                    opacity: interpolate(p, [0, 0.3, 1], [0, 1, 0]),
                  }}
                />
              );
            })}
        </div>

        {/* Notch Title & Live Subtitle */}
        <div style={{ flex: 1, minWidth: 0 }}>
          <div
            style={{
              fontFamily: FONT_DISPLAY,
              fontSize: 30,
              fontWeight: 800,
              letterSpacing: "-0.025em",
              color: "#FFFFFF",
              marginBottom: 4,
            }}
          >
            {label}
          </div>
          <div
            style={{
              fontSize: 18,
              color: "#CBD5E1",
              lineHeight: 1.35,
            }}
          >
            {subLabel || "Cozmo OLED • Expressive Desktop AI"}
          </div>

          {mode === "music" && (
            <div
              style={{
                marginTop: 10,
                display: "flex",
                alignItems: "center",
                gap: 12,
              }}
            >
              <span
                style={{
                  fontFamily: FONT_MONO,
                  fontSize: 13,
                  color: "#FB7185",
                  fontWeight: 700,
                }}
              >
                ♪ Golden Hour — Synced Lyrics
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
