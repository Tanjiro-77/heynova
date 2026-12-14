import React, { useEffect, useState } from 'react'
import { Pause, Play } from 'lucide-react'
import { sfx } from '../audio/sfx'

const BARS = [
  0.34, 0.72, 0.52, 0.92, 0.64, 0.88, 0.44, 0.78, 0.96, 0.58, 0.72, 0.4,
  0.62, 0.34, 0.54, 0.68, 0.42, 0.58, 0.32, 0.5, 0.74, 0.52, 0.38, 0.64,
  0.44, 0.3, 0.56, 0.42, 0.28, 0.4, 0.25, 0.34,
]

interface Props {
  durationSec?: number
}

export const VoiceNotePlayer: React.FC<Props> = ({ durationSec = 15 }) => {
  const [playing, setPlaying] = useState(true)
  const [progress, setProgress] = useState(0.22)

  useEffect(() => {
    if (!playing) return
    const id = window.setInterval(() => {
      setProgress((p) => {
        const next = p + 0.05 / durationSec
        if (next >= 1) {
          setPlaying(false)
          return 1
        }
        return next
      })
    }, 50)
    return () => window.clearInterval(id)
  }, [playing, durationSec])

  const rem = Math.max(0, Math.round(durationSec * (1 - progress)))

  return (
    <div
      style={{
        height: 54,
        padding: '0 16px 0 9px',
        borderRadius: 999,
        border: '1px solid rgb(var(--ob-a) / 0.45)',
        background: 'rgb(var(--ob-a) / 0.07)',
        boxShadow: '0 0 26px rgb(var(--ob-a) / 0.14)',
        display: 'flex',
        alignItems: 'center',
        gap: 14,
        marginTop: 18,
      }}
    >
      <button
        onClick={() => {
          sfx.playClick()
          if (progress >= 1) setProgress(0)
          setPlaying((p) => !p)
        }}
        style={{
          width: 36,
          height: 36,
          borderRadius: '50%',
          border: '1px solid rgb(var(--ob-a) / 0.55)',
          background: 'rgb(var(--ob-a) / 0.14)',
          color: 'var(--j-ink)',
          display: 'grid',
          placeItems: 'center',
          cursor: 'pointer',
          flexShrink: 0,
        }}
        aria-label={playing ? 'Pause voice note' : 'Play voice note'}
      >
        {playing ? <Pause size={14} /> : <Play size={14} />}
      </button>

      <div style={{ flex: 1, display: 'flex', alignItems: 'center', gap: 3, height: 32 }}>
        {BARS.map((val, idx) => {
          const active = idx / (BARS.length - 1) <= progress
          const dance = playing ? Math.sin(Date.now() / 140 + idx) * 2.5 : 0
          const bh = Math.max(4, val * 26 + dance)
          return (
            <div
              key={idx}
              style={{
                flex: 1,
                height: bh,
                borderRadius: 2,
                background: active ? 'var(--j-ink)' : 'rgb(var(--ob-a) / 0.3)',
                transition: 'background 0.15s',
              }}
            />
          )
        })}
      </div>

      <span style={{ fontFamily: 'var(--ob-mono)', fontSize: 12, color: 'var(--j-text)', minWidth: 34, textAlign: 'right' }}>
        0:{rem.toString().padStart(2, '0')}
      </span>
    </div>
  )
}
