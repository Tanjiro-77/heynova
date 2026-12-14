import React from 'react'
import { Mic, Volume2, X } from 'lucide-react'
import type { GenderId, HairId, ThemeId } from '../types'

interface Props {
  assistantName: string
  theme: ThemeId
  gender: GenderId
  hair: HairId
}

export const PhoneRemoteMockup: React.FC<Props> = ({ assistantName, theme, gender, hair }) => {
  const poster = gender === 'male' ? './avatars/nova_male_particle.png' : `./avatars/nova_female_${hair}.png`
  const hue =
    theme === 'emerald'
      ? 'hue-rotate(-40deg) saturate(1.15)'
      : theme === 'crimson'
        ? 'hue-rotate(140deg) saturate(1.25)'
        : 'none'

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10 }}>
      <div
        style={{
          width: 174,
          height: 330,
          borderRadius: 28,
          border: '1.5px solid rgb(var(--ob-a) / 0.5)',
          background: 'linear-gradient(170deg, #06121b 0%, #020508 100%)',
          boxShadow: '0 22px 48px rgba(0, 0, 0, 0.8), 0 0 32px rgb(var(--ob-a) / 0.18)',
          padding: '10px 12px 16px',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          transform: 'rotate(-5deg)',
        }}
      >
        <div style={{ width: 46, height: 10, borderRadius: 6, background: '#010305', marginBottom: 12 }} />
        <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 8.5, letterSpacing: '0.18em', color: 'var(--j-accent)' }}>
          HEYNOVA REMOTE
        </div>
        <div style={{ fontSize: 16, fontWeight: 600, color: 'var(--j-ink)', marginTop: 2 }}>{assistantName || 'Nova'}</div>
        <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 9, color: 'var(--j-green)', marginTop: 2 }}>
          ● Your PC · 0:06
        </div>

        <div className="ob-hero-light" style={{ position: 'relative', inset: 'auto', width: 112, height: 112, marginTop: 10 }}>
          <img src={poster} alt={assistantName} className="ob-hero-media" style={{ filter: hue }} />
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 4, height: 22, marginTop: 10 }}>
          {[0.4, 0.8, 0.6, 1.0, 0.75, 0.9, 0.5, 0.65, 0.35].map((v, i) => (
            <div key={i} style={{ width: 3.5, height: 6 + v * 14, borderRadius: 2, background: 'var(--j-ink)' }} />
          ))}
        </div>

        <div style={{ marginTop: 'auto', display: 'flex', gap: 14 }}>
          <div style={{ width: 28, height: 28, borderRadius: '50%', background: '#172736', display: 'grid', placeItems: 'center' }}>
            <Mic size={13} color="#e2e8f0" />
          </div>
          <div style={{ width: 28, height: 28, borderRadius: '50%', background: '#172736', display: 'grid', placeItems: 'center' }}>
            <Volume2 size={13} color="#e2e8f0" />
          </div>
          <div style={{ width: 28, height: 28, borderRadius: '50%', background: '#ef4444', display: 'grid', placeItems: 'center' }}>
            <X size={13} color="#ffffff" />
          </div>
        </div>
      </div>
      <div style={{ fontSize: 10, color: 'var(--j-dim)', textAlign: 'center', lineHeight: 1.35 }}>
        Set up in Settings → Pocket Remote
        <br />
        Works while your PC is on
      </div>
    </div>
  )
}
