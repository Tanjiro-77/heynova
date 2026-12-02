import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";

const PARTICLES = Array.from({ length: 34 }, (_, i) => ({
  id: i,
  baseX: ((i * 193) % 1840) + 40,
  baseY: ((i * 137) % 1000) + 40,
  size: 4 + (i % 5) * 3.5,
  speedX: (i % 2 === 0 ? 1 : -1) * (0.25 + (i % 4) * 0.14),
  speedY: -0.22 - (i % 3) * 0.16,
  hue: i % 4 === 0 ? "#22E8FF" : i % 4 === 1 ? "#818CF8" : i % 4 === 2 ? "#38BDF8" : "#F472B6",
  alpha: 0.18 + (i % 4) * 0.08,
}));

export const LiquidBackdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const t = frame / 60;

  const orb1X = 18 + Math.sin(t * 0.42) * 14;
  const orb1Y = 20 + Math.cos(t * 0.35) * 12;
  const orb2X = 78 + Math.cos(t * 0.38) * 12;
  const orb2Y = 28 + Math.sin(t * 0.48) * 14;
  const orb3X = 52 + Math.sin(t * 0.31 + 1.4) * 18;
  const orb3Y = 82 + Math.cos(t * 0.41) * 10;
  const orb4X = 24 + Math.cos(t * 0.27 + 2.1) * 15;
  const orb4Y = 76 + Math.sin(t * 0.33) * 12;

  const gridShift = (frame * 1.4) % 90;

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#02040a",
        overflow: "hidden",
      }}
    >
      {/* Deep Obsidian Radial Base */}
      <AbsoluteFill
        style={{
          background:
            "radial-gradient(circle at 50% 45%, #071124 0%, #03060f 58%, #010206 100%)",
        }}
      />

      {/* Drifting Liquid Light Orbs */}
      <div
        style={{
          position: "absolute",
          left: `${orb1X}%`,
          top: `${orb1Y}%`,
          width: 920,
          height: 920,
          transform: "translate(-50%, -50%)",
          borderRadius: "50%",
          background:
            "radial-gradient(circle, rgba(34, 232, 255, 0.32) 0%, rgba(56, 189, 248, 0.10) 45%, transparent 72%)",
          filter: "blur(68px)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: `${orb2X}%`,
          top: `${orb2Y}%`,
          width: 860,
          height: 860,
          transform: "translate(-50%, -50%)",
          borderRadius: "50%",
          background:
            "radial-gradient(circle, rgba(129, 140, 248, 0.30) 0%, rgba(99, 102, 241, 0.10) 45%, transparent 72%)",
          filter: "blur(74px)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: `${orb3X}%`,
          top: `${orb3Y}%`,
          width: 780,
          height: 780,
          transform: "translate(-50%, -50%)",
          borderRadius: "50%",
          background:
            "radial-gradient(circle, rgba(244, 114, 182, 0.22) 0%, rgba(249, 115, 22, 0.08) 48%, transparent 74%)",
          filter: "blur(76px)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: `${orb4X}%`,
          top: `${orb4Y}%`,
          width: 680,
          height: 680,
          transform: "translate(-50%, -50%)",
          borderRadius: "50%",
          background:
            "radial-gradient(circle, rgba(52, 211, 153, 0.16) 0%, transparent 70%)",
          filter: "blur(70px)",
        }}
      />

      {/* Receding 3D Perspective Floor Grid */}
      <div
        style={{
          position: "absolute",
          left: "-20%",
          right: "-20%",
          bottom: "-18%",
          height: "58%",
          backgroundImage:
            "linear-gradient(to right, rgba(34, 232, 255, 0.09) 1px, transparent 1px), linear-gradient(to bottom, rgba(34, 232, 255, 0.09) 1px, transparent 1px)",
          backgroundSize: "90px 90px",
          backgroundPosition: `0px ${gridShift}px`,
          transform: "perspective(850px) rotateX(68deg)",
          transformOrigin: "center bottom",
          maskImage: "linear-gradient(to top, rgba(0,0,0,0.9) 0%, transparent 82%)",
          WebkitMaskImage: "linear-gradient(to top, rgba(0,0,0,0.9) 0%, transparent 82%)",
        }}
      />

      {/* Subtle Caustic Horizon Wave */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "linear-gradient(180deg, rgba(255,255,255,0.03) 0%, transparent 25%, transparent 75%, rgba(34,232,255,0.04) 100%)",
          opacity: interpolate(Math.sin(t * 1.1), [-1, 1], [0.55, 1]),
        }}
      />

      {/* Drifting Luminous Bokeh Dust */}
      {PARTICLES.map((p) => {
        const px = ((p.baseX + frame * p.speedX) % 1920 + 1920) % 1920;
        const py = ((p.baseY + frame * p.speedY) % 1080 + 1080) % 1080;
        const pulse = 0.72 + Math.sin(t * 2 + p.id) * 0.28;
        return (
          <div
            key={p.id}
            style={{
              position: "absolute",
              left: px,
              top: py,
              width: p.size,
              height: p.size,
              borderRadius: "50%",
              background: p.hue,
              opacity: p.alpha * pulse,
              boxShadow: `0 0 ${p.size * 2.4}px ${p.hue}`,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};
