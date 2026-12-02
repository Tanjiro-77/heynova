import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import {
  FONT_DISPLAY,
  FONT_MONO,
  KineticWords,
  LiquidGlassCard,
  LiquidPill,
  LiquidScene,
} from "../components/LiquidGlass";

const PILLARS = [
  {
    badge: "OFFICE STUDIO",
    accent: "#F97316",
    title: "PowerPoint, Excel & Word",
    desc: "Builds styled 16:9 .pptx presentations, formula-driven .xlsx workbooks, PDFs & live Word docs.",
    tags: ["16:9 PPTX", "=SUM() XLSX", "Images → PDF"],
  },
  {
    badge: "COMPUTER USE & CDP",
    accent: "#A78BFA",
    title: "Ghost Cursor & Browser DOM",
    desc: "Autonomous Observe → Plan → Act → Verify engine operates Chrome/Edge & Windows UIA safely.",
    tags: ["Browser CDP", "Ghost Cursor", "Guardrails"],
  },
  {
    badge: "MEETING COPILOT + RAG",
    accent: "#34D399",
    title: "Rolling Notes & Second Brain",
    desc: "Real-time meeting transcription + action items, paired with semantic search across local files.",
    tags: ["Loopback Audio", "Semantic RAG", "SQLite WAL"],
  },
  {
    badge: "POCKET REMOTE & VAULT",
    accent: "#F472B6",
    title: "Phone QR Control & Undo",
    desc: "Pair your phone over Wi-Fi to beam commands & control slides, with atomic file rollbacks.",
    tags: ["QR / PIN Pair", "MCP + Outlook", "Undo Vault"],
  },
];

export const Scene4Superpowers: React.FC<{ durationInFrames: number }> = ({
  durationInFrames,
}) => {
  const frame = useCurrentFrame();

  const toolCount = Math.round(
    interpolate(frame, [10, 95], [0, 152], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    })
  );

  return (
    <LiquidScene durationInFrames={durationInFrames}>
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 28,
          width: "100%",
          maxWidth: 1580,
          padding: "0 56px",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
          <LiquidPill text="HYBRID OLLAMA + MULTI-KEY GEMINI" accent="#22E8FF" delay={4} />
          <LiquidPill text={`${toolCount}+ DESKTOP TOOLS`} accent="#F472B6" delay={8} />
        </div>

        <KineticWords
          words={["One", "notch.", "152+", "desktop", "superpowers."]}
          startFrame={10}
          stagger={4}
          fontSize={74}
          gradientFromIndex={2}
        />

        {/* 2x2 3D-Tilted Liquid Glass Bento Grid */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "1fr 1fr",
            gap: 24,
            width: "100%",
            marginTop: 6,
          }}
        >
          {PILLARS.map((item, idx) => {
            const colTilt = idx % 2 === 0 ? 4 : -4;
            const rowTilt = idx < 2 ? 2 : -2;
            return (
              <LiquidGlassCard
                key={item.badge}
                delay={18 + idx * 10}
                radius={28}
                accent={item.accent}
                tiltX={rowTilt}
                tiltY={colTilt}
                style={{ padding: "28px 32px" }}
              >
                <div
                  style={{
                    display: "inline-block",
                    fontFamily: FONT_MONO,
                    fontSize: 13,
                    fontWeight: 800,
                    letterSpacing: "0.09em",
                    padding: "5px 12px",
                    borderRadius: 999,
                    background: `${item.accent}24`,
                    color: item.accent,
                    marginBottom: 12,
                  }}
                >
                  {item.badge}
                </div>
                <div
                  style={{
                    fontFamily: FONT_DISPLAY,
                    fontSize: 30,
                    fontWeight: 800,
                    letterSpacing: "-0.02em",
                    color: "#FFFFFF",
                    marginBottom: 8,
                  }}
                >
                  {item.title}
                </div>
                <p
                  style={{
                    margin: "0 0 18px",
                    fontSize: 19,
                    lineHeight: 1.48,
                    color: "#CBD5E1",
                  }}
                >
                  {item.desc}
                </p>
                <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                  {item.tags.map((t) => (
                    <span
                      key={t}
                      style={{
                        fontFamily: FONT_MONO,
                        fontSize: 13,
                        fontWeight: 600,
                        padding: "5px 12px",
                        borderRadius: 999,
                        border: "1px solid rgba(255,255,255,0.18)",
                        color: "#E2E8F0",
                        background: "rgba(255,255,255,0.05)",
                      }}
                    >
                      {t}
                    </span>
                  ))}
                </div>
              </LiquidGlassCard>
            );
          })}
        </div>
      </div>
    </LiquidScene>
  );
};
