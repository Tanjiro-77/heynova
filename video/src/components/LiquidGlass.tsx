import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

export const FONT_DISPLAY =
  "'Plus Jakarta Sans', 'SF Pro Display', 'Segoe UI Variable', 'Inter', system-ui, sans-serif";
export const FONT_BODY =
  "'Inter', 'SF Pro Text', 'Segoe UI Variable', system-ui, sans-serif";
export const FONT_MONO =
  "'JetBrains Mono', 'Cascadia Code', Consolas, monospace";

interface SceneWrapperProps {
  durationInFrames: number;
  fadeInFrames?: number;
  fadeOutFrames?: number;
  children: React.ReactNode;
}

export const LiquidScene: React.FC<SceneWrapperProps> = ({
  durationInFrames,
  fadeInFrames = 24,
  fadeOutFrames = 24,
  children,
}) => {
  const frame = useCurrentFrame();

  const enterOpacity = interpolate(frame, [0, fadeInFrames], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const exitOpacity = interpolate(
    frame,
    [durationInFrames - fadeOutFrames, durationInFrames],
    [1, 0],
    {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }
  );
  const enterScale = interpolate(frame, [0, fadeInFrames], [0.96, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const exitScale = interpolate(
    frame,
    [durationInFrames - fadeOutFrames, durationInFrames],
    [1, 1.03],
    {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }
  );
  const enterBlur = interpolate(frame, [0, fadeInFrames * 0.8], [10, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill
      style={{
        opacity: Math.min(enterOpacity, exitOpacity),
        transform: `scale(${enterScale * exitScale})`,
        filter: enterBlur > 0.2 ? `blur(${enterBlur}px)` : undefined,
        justifyContent: "center",
        alignItems: "center",
        fontFamily: FONT_BODY,
        color: "#F8FAFC",
      }}
    >
      {children}
    </AbsoluteFill>
  );
};

interface LiquidGlassCardProps {
  children: React.ReactNode;
  style?: React.CSSProperties;
  accent?: string;
  radius?: number;
  delay?: number;
  sheenSpeed?: number;
  tiltX?: number;
  tiltY?: number;
}

export const LiquidGlassCard: React.FC<LiquidGlassCardProps> = ({
  children,
  style,
  accent = "#22E8FF",
  radius = 32,
  delay = 0,
  sheenSpeed = 0.65,
  tiltX = 0,
  tiltY = 0,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const prog = spring({
    frame: Math.max(0, frame - delay),
    fps,
    config: { damping: 16, stiffness: 120, mass: 0.75 },
  });

  const translateY = interpolate(prog, [0, 1], [44, 0]);
  const scale = interpolate(prog, [0, 1], [0.92, 1]);
  const sheenPos = (((frame - delay) * sheenSpeed) % 240) - 70;

  return (
    <div
      style={{
        position: "relative",
        borderRadius: radius,
        background:
          "linear-gradient(140deg, rgba(255, 255, 255, 0.14) 0%, rgba(255, 255, 255, 0.04) 48%, rgba(255, 255, 255, 0.09) 100%)",
        backdropFilter: "blur(32px) saturate(185%)",
        WebkitBackdropFilter: "blur(32px) saturate(185%)",
        border: "1.5px solid rgba(255, 255, 255, 0.24)",
        boxShadow: `
          0 32px 84px -18px rgba(0, 0, 0, 0.72),
          0 0 48px -18px ${accent}55,
          inset 0 1.5px 1px rgba(255, 255, 255, 0.48),
          inset 0 -1.5px 1px ${accent}38
        `,
        overflow: "hidden",
        opacity: prog,
        transform: `perspective(1200px) rotateX(${tiltX}deg) rotateY(${tiltY}deg) translateY(${translateY}px) scale(${scale})`,
        ...style,
      }}
    >
      {/* Sweeping Liquid Specular Reflection */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: `linear-gradient(112deg, transparent ${sheenPos - 28}%, rgba(255,255,255,0.16) ${sheenPos}%, transparent ${sheenPos + 28}%)`,
          pointerEvents: "none",
        }}
      />
      {/* Subtle Top Chromatic Caustic Edge */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: "8%",
          right: "8%",
          height: 2,
          background: `linear-gradient(90deg, transparent, ${accent}CC, rgba(255,255,255,0.9), ${accent}CC, transparent)`,
          opacity: 0.75,
          pointerEvents: "none",
        }}
      />
      <div style={{ position: "relative", zIndex: 1 }}>{children}</div>
    </div>
  );
};

interface LiquidPillProps {
  text: string;
  accent?: string;
  delay?: number;
  style?: React.CSSProperties;
}

export const LiquidPill: React.FC<LiquidPillProps> = ({
  text,
  accent = "#22E8FF",
  delay = 0,
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const prog = spring({
    frame: Math.max(0, frame - delay),
    fps,
    config: { damping: 15, stiffness: 140, mass: 0.6 },
  });

  return (
    <div
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 10,
        padding: "10px 22px",
        borderRadius: 999,
        background:
          "linear-gradient(135deg, rgba(255,255,255,0.16) 0%, rgba(255,255,255,0.05) 100%)",
        backdropFilter: "blur(20px) saturate(180%)",
        border: `1.2px solid ${accent}66`,
        boxShadow: `0 12px 32px -8px ${accent}44, inset 0 1px 0 rgba(255,255,255,0.45)`,
        fontFamily: FONT_MONO,
        fontSize: 18,
        fontWeight: 700,
        letterSpacing: "0.08em",
        color: "#F8FAFC",
        opacity: prog,
        transform: `translateY(${interpolate(prog, [0, 1], [18, 0])}px) scale(${interpolate(prog, [0, 1], [0.9, 1])})`,
        ...style,
      }}
    >
      <span
        style={{
          width: 10,
          height: 10,
          borderRadius: "50%",
          background: accent,
          boxShadow: `0 0 14px ${accent}`,
        }}
      />
      <span>{text}</span>
    </div>
  );
};

interface KineticWordsProps {
  words: string[];
  startFrame?: number;
  stagger?: number;
  fontSize?: number;
  gradientFromIndex?: number;
  style?: React.CSSProperties;
}

export const KineticWords: React.FC<KineticWordsProps> = ({
  words,
  startFrame = 0,
  stagger = 4,
  fontSize = 86,
  gradientFromIndex = 999,
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  return (
    <div
      style={{
        display: "flex",
        flexWrap: "wrap",
        justifyContent: "center",
        gap: "0px 20px",
        fontFamily: FONT_DISPLAY,
        fontSize,
        fontWeight: 800,
        lineHeight: 1.08,
        letterSpacing: "-0.035em",
        ...style,
      }}
    >
      {words.map((word, idx) => {
        const prog = spring({
          frame: Math.max(0, frame - (startFrame + idx * stagger)),
          fps,
          config: { damping: 16, stiffness: 135, mass: 0.65 },
        });
        const y = interpolate(prog, [0, 1], [46, 0]);
        const blur = interpolate(prog, [0, 1], [10, 0]);
        const isGrad = idx >= gradientFromIndex;
        return (
          <span
            key={`${word}-${idx}`}
            style={{
              display: "inline-block",
              opacity: prog,
              transform: `translateY(${y}px)`,
              filter: blur > 0.2 ? `blur(${blur}px)` : undefined,
              ...(isGrad
                ? {
                    background:
                      "linear-gradient(120deg, #22E8FF 0%, #38BDF8 42%, #818CF8 74%, #F472B6 100%)",
                    WebkitBackgroundClip: "text",
                    backgroundClip: "text",
                    color: "transparent",
                  }
                : { color: "#FFFFFF" }),
            }}
          >
            {word}
          </span>
        );
      })}
    </div>
  );
};
