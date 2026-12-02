import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { HeyNovaNotch, NovaState } from "../components/HeyNovaNotch";
import {
  FONT_BODY,
  FONT_DISPLAY,
  FONT_MONO,
  KineticWords,
  LiquidGlassCard,
  LiquidPill,
  LiquidScene,
} from "../components/LiquidGlass";

const LANGUAGES = [
  { code: "EN", label: "English" },
  { code: "HI", label: "हिन्दी Hindi" },
  { code: "JA", label: "日本語 Japanese" },
  { code: "ES", label: "Español" },
  { code: "FR", label: "Français" },
  { code: "KO", label: "한국어 Korean" },
];

const STREAM_TEXT =
  "Artificial intelligence transforms spoken ideas into structured documents, live PowerPoint decks, formula-driven Excel sheets, and clean code — synced directly inside Microsoft Word as HeyNova speaks.";

export const Scene3VoiceWord: React.FC<{ durationInFrames: number }> = ({
  durationInFrames,
}) => {
  const frame = useCurrentFrame();

  // Language highlight cycles cleanly across 6 languages
  const activeLangIdx = Math.min(5, Math.floor(frame / 48));

  // Notch mode progression: Listen -> Think -> Speak while typing
  let notchMode: NovaState = "listening";
  let badgeText = "LISTENING...";
  if (frame >= 55 && frame < 100) {
    notchMode = "thinking";
    badgeText = "THINKING...";
  } else if (frame >= 100) {
    notchMode = "speaking";
    badgeText = "SPEAKING + TYPING LIVE";
  }

  // Smooth word-by-word stream into Microsoft Word glass card
  const words = STREAM_TEXT.split(" ");
  const visibleWordCount =
    frame < 100
      ? 0
      : Math.min(
          words.length,
          Math.floor(interpolate(frame, [100, 290], [0, words.length], { extrapolateRight: "clamp" }))
        );
  const typedSoFar = words.slice(0, visibleWordCount).join(" ");
  const showCursor = Math.floor(frame / 18) % 2 === 0;

  return (
    <LiquidScene durationInFrames={durationInFrames}>
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 24,
          width: "100%",
          maxWidth: 1460,
          padding: "0 48px",
        }}
      >
        <LiquidPill
          text="MULTILINGUAL VOICE → MICROSOFT WORD"
          accent="#38BDF8"
          delay={4}
        />

        <KineticWords
          words={["Speak", "16+", "languages.", "Stream", "live", "to", "Word."]}
          startFrame={8}
          stagger={3}
          fontSize={68}
          gradientFromIndex={3}
        />

        {/* Frosted Language Strip */}
        <div style={{ display: "flex", gap: 12, flexWrap: "wrap", justifyContent: "center" }}>
          {LANGUAGES.map((lang, idx) => {
            const active = idx === activeLangIdx;
            return (
              <div
                key={lang.code}
                style={{
                  padding: "10px 22px",
                  borderRadius: 999,
                  fontFamily: FONT_BODY,
                  fontSize: 18,
                  fontWeight: 700,
                  background: active
                    ? "linear-gradient(135deg, #22E8FF, #38BDF8)"
                    : "rgba(255,255,255,0.07)",
                  border: active
                    ? "1.5px solid #FFFFFF"
                    : "1px solid rgba(255,255,255,0.16)",
                  color: active ? "#02040A" : "#CBD5E1",
                  boxShadow: active ? "0 0 26px rgba(34,232,255,0.45)" : "none",
                }}
              >
                {lang.label}
              </div>
            );
          })}
        </div>

        {/* Synced HeyNova Notch + Liquid Glass Word Window */}
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 20,
            width: "100%",
          }}
        >
          <HeyNovaNotch
            mode={notchMode}
            scale={0.92}
            label="Voice → Word Sync"
            subLabel={`"Explain AI & write these lines in Word"`}
          />

          <LiquidGlassCard
            delay={18}
            radius={28}
            accent="#38BDF8"
            style={{ width: 1120 }}
          >
            {/* Glass Word Title Bar */}
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 14,
                padding: "16px 24px",
                background:
                  "linear-gradient(90deg, rgba(29, 78, 216, 0.72), rgba(14, 165, 233, 0.45))",
                borderBottom: "1px solid rgba(255, 255, 255, 0.18)",
              }}
            >
              <div
                style={{
                  width: 34,
                  height: 34,
                  borderRadius: 9,
                  background: "#FFFFFF",
                  color: "#1D4ED8",
                  fontFamily: FONT_DISPLAY,
                  fontWeight: 800,
                  fontSize: 20,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                W
              </div>
              <span style={{ fontSize: 19, fontWeight: 700, color: "#FFFFFF" }}>
                Document1 — Microsoft Word (Live Voice Sync)
              </span>
              <span
                style={{
                  marginLeft: "auto",
                  padding: "5px 14px",
                  borderRadius: 999,
                  background: "rgba(255,255,255,0.22)",
                  fontFamily: FONT_MONO,
                  fontSize: 13,
                  fontWeight: 700,
                  color: "#FFFFFF",
                }}
              >
                {badgeText}
              </span>
            </div>

            {/* Translucent Document Body */}
            <div
              style={{
                padding: "30px 34px",
                minHeight: 195,
                fontSize: 27,
                lineHeight: 1.58,
                color: "#F1F5F9",
                fontFamily: FONT_BODY,
                fontWeight: 500,
              }}
            >
              {frame < 100 ? (
                <span style={{ color: "#94A3B8" }}>
                  {frame < 55
                    ? "Capturing voice via Silero VAD..."
                    : "Generating multilingual response & syncing COM cursor..."}
                </span>
              ) : (
                <>
                  <span>{typedSoFar}</span>
                  <span
                    style={{
                      display: "inline-block",
                      width: 3,
                      height: 32,
                      background: "#22E8FF",
                      marginLeft: 5,
                      verticalAlign: "middle",
                      opacity: showCursor ? 1 : 0,
                      boxShadow: "0 0 12px #22E8FF",
                    }}
                  />
                </>
              )}
            </div>
          </LiquidGlassCard>
        </div>
      </div>
    </LiquidScene>
  );
};
