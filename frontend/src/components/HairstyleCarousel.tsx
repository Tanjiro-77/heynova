import React, { useState } from 'react'
import { ChevronLeft, ChevronRight, Check } from 'lucide-react'
import type { HairId, ThemeId } from '../types'
import { sfx } from '../audio/sfx'

const STYLES: { id: HairId; title: string; desc: string }[] = [
  { id: 'straight', title: 'Straight hair', desc: 'Long, silky flowing straight silhouette' },
  { id: 'bob', title: 'Short bob', desc: 'Short, soft chin-length bob' },
  { id: 'wavy', title: 'Wavy hair', desc: 'Soft natural shoulder-length waves' },
]

interface Props {
  theme: ThemeId
  initialHair: HairId
  onBack: () => void
  onChoose: (hair: HairId) => void
}

export const HairstyleCarousel: React.FC<Props> = ({ theme, initialHair, onBack, onChoose }) => {
  const startIdx = Math.max(0, STYLES.findIndex((s) => s.id === initialHair))
  const [idx, setIdx] = useState(startIdx)

  const leftIdx = (idx + 2) % 3
  const rightIdx = (idx + 1) % 3
  const current = STYLES[idx]

  const step = (delta: number) => {
    sfx.playClick()
    setIdx((prev) => (prev + delta + 3) % 3)
  }

  const hueFilter =
    theme === 'emerald'
      ? 'hue-rotate(-40deg) saturate(1.15)'
      : theme === 'cyberpunk'
        ? 'hue-rotate(115deg) saturate(1.35)'
        : theme === 'crimson'
          ? 'hue-rotate(155deg) saturate(1.28)'
          : 'none'

  const renderPedestal = (style: (typeof STYLES)[number], isCenter: boolean, onClick?: () => void) => (
    <div
      key={style.id}
      onClick={onClick}
      style={{
        position: 'relative',
        width: isCenter ? 290 : 185,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        opacity: isCenter ? 1 : 0.36,
        cursor: isCenter ? 'default' : 'pointer',
        transition: 'all 0.55s cubic-bezier(0.16, 1, 0.3, 1)',
        transform: isCenter ? 'translateY(-10px) scale(1.03)' : 'translateY(14px) scale(0.92)',
      }}
    >
      {isCenter && (
        <div
          style={{
            position: 'absolute',
            inset: '-25px -10px 40px',
            background: 'radial-gradient(ellipse at 50% 42%, rgb(var(--ob-a) / 0.16) 0%, transparent 66%)',
            pointerEvents: 'none',
          }}
        />
      )}
      <div
        className="ob-hero-light"
        style={{
          position: 'relative',
          inset: 'auto',
          width: isCenter ? 245 : 158,
          height: isCenter ? 245 : 158,
        }}
      >
        <video
          src={
            style.id === 'straight'
              ? './videos/light-female-1.mp4'
              : style.id === 'wavy'
                ? './videos/light-female-silk-1.mp4'
                : './videos/light-female-bob-1.mp4'
          }
          poster={
            style.id === 'straight'
              ? './avatar/female-light.jpg'
              : style.id === 'wavy'
                ? './avatar/female-light-silk.jpg'
                : './avatar/female-light-bob.jpg'
          }
          autoPlay
          loop
          muted
          playsInline
          className="ob-hero-media"
          style={{ filter: hueFilter }}
        />
      </div>
      {/* Triple concentric glowing pedestal */}
      <div
        style={{
          marginTop: -26,
          width: isCenter ? 210 : 136,
          height: isCenter ? 42 : 28,
          borderRadius: '50%',
          border: `1px solid rgb(var(--ob-a) / ${isCenter ? 0.48 : 0.22})`,
          boxShadow: isCenter ? '0 0 28px rgb(var(--ob-a) / 0.36), inset 0 0 22px rgb(var(--ob-a) / 0.22)' : 'none',
          display: 'grid',
          placeItems: 'center',
        }}
      >
        <div
          style={{
            width: '72%',
            height: '66%',
            borderRadius: '50%',
            border: `1px solid rgb(var(--ob-a) / ${isCenter ? 0.3 : 0.14})`,
          }}
        />
      </div>
      {!isCenter && (
        <span style={{ marginTop: 10, fontSize: 12, fontWeight: 500, color: 'var(--j-dim)' }}>{style.title}</span>
      )}
    </div>
  )

  return (
    <div
      className="ob-scene"
      style={{
        position: 'absolute',
        inset: '62px 44px 66px',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'space-between',
        zIndex: 8,
      }}
    >
      <div style={{ textAlign: 'center' }}>
        <div className="ob-kicker" style={{ justifyContent: 'center' }}>
          <span className="ob-light" />
          <span>STEP 4 OF 9</span>
        </div>
        <p className="ob-sub" style={{ marginTop: 10, textAlign: 'center', color: 'var(--j-ink)' }}>
          Same voice, same personality. Only her hair changes.
        </p>
      </div>

      {/* 3-Pedestal Carousel + perspective floor lines */}
      <div
        style={{
          position: 'relative',
          width: '100%',
          flex: 1,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          gap: 36,
        }}
      >
        {/* Left/Right Floor Perspective Grid */}
        <svg
          viewBox="0 0 1000 180"
          preserveAspectRatio="none"
          style={{
            position: 'absolute',
            left: '6%',
            right: '6%',
            bottom: 0,
            height: 150,
            pointerEvents: 'none',
            opacity: 0.45,
          }}
        >
          {[0, 28, 62, 102, 148].map((y, k) => (
            <line key={k} x1="40" y1={y} x2="960" y2={y} stroke="rgb(var(--ob-a) / 0.14)" strokeWidth="1" />
          ))}
          {[-5, -3, -1, 1, 3, 5].map((n) => (
            <line key={n} x1={500 + n * 58} y1="0" x2={500 + n * 118} y2="180" stroke="rgb(var(--ob-a) / 0.11)" strokeWidth="1" />
          ))}
        </svg>

        <button
          onClick={() => step(-1)}
          className="ob-chip-btn"
          style={{ width: 38, height: 38, borderRadius: '50%', padding: 0, justifyContent: 'center', border: '1px solid rgb(var(--ob-a) / 0.25)' }}
          aria-label="Previous hairstyle"
        >
          <ChevronLeft size={18} />
        </button>

        {renderPedestal(STYLES[leftIdx], false, () => step(-1))}
        {renderPedestal(current, true)}
        {renderPedestal(STYLES[rightIdx], false, () => step(1))}

        <button
          onClick={() => step(1)}
          className="ob-chip-btn"
          style={{ width: 38, height: 38, borderRadius: '50%', padding: 0, justifyContent: 'center', border: '1px solid rgb(var(--ob-a) / 0.25)' }}
          aria-label="Next hairstyle"
        >
          <ChevronRight size={18} />
        </button>
      </div>

      {/* Caption & Bracket CTA Buttons */}
      <div style={{ textAlign: 'center' }}>
        <div style={{ width: 22, height: 2, background: 'var(--j-accent)', margin: '0 auto 10px' }} />
        <div style={{ fontSize: 21, fontWeight: 600, fontFamily: 'var(--ob-display)', letterSpacing: '0.02em', color: 'var(--j-ink)' }}>
          {current.title}
        </div>
        <div style={{ fontSize: 12, color: 'var(--j-dim)', marginTop: 3 }}>{current.desc}</div>
        <div className="ob-actions" style={{ justifyContent: 'center', marginTop: 18 }}>
          <button className="ob-btn is-quiet" onClick={() => { sfx.playClick(); onBack() }}>
            ← Back
          </button>
          <button className="ob-btn is-primary" onClick={() => { sfx.playConfirmChime(); onChoose(current.id) }}>
            <Check size={14} /> Choose this hairstyle
          </button>
        </div>
      </div>
    </div>
  )
}
