import React, { useEffect, useMemo, useRef, useState } from 'react'
import {
  Brain,
  BookOpen,
  Ghost,
  Settings,
  Mic,
  Paperclip,
  Send,
  RefreshCw,
  Minus,
  Square,
  X,
  Plus,
  History,
  Terminal,
  Play,
  Camera,
  Monitor,
  MessageSquare,
  Globe,
  Search,
  AlertTriangle,
  MoreHorizontal,
} from 'lucide-react'
import type { BridgeSnapshot, ThemeId } from '../types'
import { novaBridge } from '../bridge/novaBridge'
import { sfx } from '../audio/sfx'
import { HeroStageCanvas } from './HeroStageCanvas'
import { SatGlobeCanvas } from './SatGlobeCanvas'
import { AgentTownCanvas } from './AgentTownCanvas'
import { StonicPanels, type ActivePanelId } from './StonicPanels'

interface Props {
  snapshot: BridgeSnapshot
  onOpenFirstContact: () => void
}

const RAIL_MODULES = [
  { id: 'memory', label: 'MEMORY', action: 'open_memory', dot: '#00e5ff', wash: 'rgba(0, 229, 255, 0.20)', icon: Brain },
  { id: 'skills', label: 'SKILLS', action: 'open_skills', dot: '#ff9a3c', wash: 'rgba(255, 140, 42, 0.22)', icon: BookOpen },
  { id: 'soul', label: 'SOUL', action: 'open_soul', dot: '#00ffa3', wash: 'rgba(0, 255, 163, 0.18)', icon: Ghost },
  { id: 'setting', label: 'SETTING', action: 'open_settings', dot: '#94a3b8', wash: 'rgba(100, 116, 139, 0.16)', icon: Settings },
]

export const CockpitShell: React.FC<Props> = ({ snapshot, onOpenFirstContact }) => {
  const { config, telemetry, stream } = snapshot
  const theme = config.cockpit_theme || 'cyan'
  const [hoverRail, setHoverRail] = useState<number | null>(null)
  const [townTab, setTownTab] = useState<'agents' | 'visual hub' | 'gesture'>('agents')
  const [rightTab, setRightTab] = useState<'VOICE' | 'AGENT' | 'NOTES'>('AGENT')
  const [satTab, setSatTab] = useState(0)
  const [mode3d, setMode3d] = useState(true)
  const [hideMap, setHideMap] = useState(false)
  const [globeZoom, setGlobeZoom] = useState(1.0)
  const [composer, setComposer] = useState('')
  const [activePanel, setActivePanel] = useState<ActivePanelId>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const req = telemetry.requested_panel
    if (req === 'memory' || req === 'skills' || req === 'soul' || req === 'world' || req === 'settings') {
      setActivePanel(req)
      void novaBridge.invoke('clear_requested_panel')
    }
  }, [telemetry.requested_panel])

  const openRailModule = (modId: string) => {
    sfx.playClick()
    if (modId === 'memory' || modId === 'skills' || modId === 'soul' || modId === 'world') {
      setActivePanel(modId)
    } else if (modId === 'setting') {
      setActivePanel('settings')
    }
  }

  const submitCommand = async () => {
    const text = composer.trim()
    if (!text) return
    sfx.playClick()
    setComposer('')
    await novaBridge.invoke('submit_command', { text })
  }

  const startBtnLabel = useMemo(() => {
    const st = telemetry.status
    if (st === 'listening') return 'LISTENING...'
    if (st === 'thinking') return 'THINKING...'
    if (st === 'speaking') return 'SPEAKING...'
    if (st === 'acting') return 'ACTING...'
    return 'START AI'
  }, [telemetry.status])

  return (
    <div className="hud-shell" data-theme={theme}>
      {/* ── Top Titlebar ── */}
      <header className="hud-titlebar">
        <img
          src="/main_logo.png"
          alt="HeyNova"
          style={{
            width: 24,
            height: 24,
            borderRadius: 6,
            objectFit: 'cover',
            border: '1px solid rgb(var(--j-accent-rgb) / 0.5)',
            boxShadow: '0 0 12px rgb(var(--j-accent-rgb) / 0.45)',
          }}
        />
        <strong style={{ fontSize: 13.5, letterSpacing: '0.03em', color: 'var(--j-ink)' }}>
          {config.assistant_name && config.assistant_name !== 'Nova' ? `HeyNova · ${config.assistant_name}` : 'HeyNova'}
        </strong>

        {/* Ollama Model Indicator & Switcher */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 5,
            padding: '2px 8px',
            borderRadius: 6,
            border: '1px solid rgb(var(--j-accent-rgb) / 0.3)',
            background: '#040a10',
            fontFamily: 'var(--ob-mono)',
            fontSize: 10.5,
          }}
        >
          <span style={{ color: config.ollama_online !== false ? 'var(--j-green)' : 'var(--j-amber)' }}>●</span>
          <span style={{ color: 'var(--j-dim)' }}>OLLAMA</span>
          <select
            aria-label="Active Ollama Model"
            value={config.llm_model || 'llama3.2:3b'}
            onChange={(e) => {
              sfx.playClick()
              void novaBridge.invoke('switch_model', { model: e.target.value })
            }}
            style={{
              background: '#040a10',
              color: 'var(--j-ink)',
              border: 0,
              outline: 0,
              fontFamily: 'var(--ob-mono)',
              fontSize: 10.5,
              fontWeight: 700,
              cursor: 'pointer',
            }}
          >
            {Array.from(
              new Set([
                config.llm_model || 'llama3.2:3b',
                ...(config.ollama_models || []).map((m) => m.name),
              ]),
            ).map((name) => (
              <option key={name} value={name} style={{ background: '#050b12', color: '#e6f6ff' }}>
                {name}
              </option>
            ))}
          </select>
          <button
            className="hud-btn"
            style={{ padding: '1px 4px', border: 0 }}
            title="Refresh installed Ollama models"
            onClick={() => void novaBridge.invoke('refresh_models')}
          >
            <RefreshCw size={10} />
          </button>
        </div>

        <button
          className={`hud-btn ${config.cloud_fallback_enabled ? 'is-active' : ''}`}
          title="Optional Cloud Fallback"
          onClick={() => {
            sfx.playClick()
            void novaBridge.invoke('toggle_cloud_fallback', { enabled: !config.cloud_fallback_enabled })
          }}
        >
          Cloud {config.cloud_fallback_enabled ? 'ON' : 'OFF'}
        </button>

        <button className="hud-btn" onClick={() => { sfx.playClick(); setActivePanel('world') }}>
          <Globe size={11} /> Your World
        </button>
        <button className="hud-btn" onClick={() => { sfx.playClick(); onOpenFirstContact() }}>
          <Play size={11} /> First Contact
        </button>

        <div style={{ flex: 1 }} />

        {(
          [
            { id: 'cyan', label: 'Cyan' },
            { id: 'emerald', label: 'Matrix' },
            { id: 'cyberpunk', label: 'Cyber' },
            { id: 'crimson', label: 'Red' },
          ] as { id: ThemeId; label: string }[]
        ).map((t) => (
          <button
            key={t.id}
            className={`hud-btn ${theme === t.id ? 'is-active' : ''}`}
            onClick={() => { sfx.playClick(); void novaBridge.invoke('set_theme', { theme: t.id }) }}
          >
            {t.label}
          </button>
        ))}

        <span style={{ fontFamily: 'var(--ob-mono)', fontSize: 11, color: 'var(--j-green)', margin: '0 6px' }}>
          ● v2.0.0
        </span>

        <button className="ob-win-btn" onClick={() => void novaBridge.invoke('window_minimize')} aria-label="Minimize">
          <Minus size={13} />
        </button>
        <button className="ob-win-btn" onClick={() => void novaBridge.invoke('window_maximize')} aria-label="Maximize">
          <Square size={11} />
        </button>
        <button className="ob-win-btn" onClick={() => void novaBridge.invoke('window_close')} aria-label="Close">
          <X size={13} />
        </button>
      </header>

      {/* ── Main 3-Column HUD ── */}
      <div className="hud-grid">
        {/* LEFT COLUMN */}
        <section style={{ display: 'flex', flexDirection: 'column', gap: 10, minHeight: 0 }}>
          {/* 1. MEDIA LINK */}
          <div className="hud-clip" style={{ height: 150 }}>
            <div className="hud-inner" style={{ padding: '10px 14px', display: 'flex', flexDirection: 'column' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontFamily: 'var(--ob-mono)', fontSize: 10.5, letterSpacing: '0.1em', color: 'var(--j-accent)' }}>
              <span>● MEDIA LINK</span>
              <MoreHorizontal size={14} color="var(--j-dim)" />
            </div>
            <div
              style={{
                flex: 1,
                marginTop: 8,
                borderRadius: 6,
                border: '1px solid rgb(var(--j-accent-rgb) / 0.14)',
                background: '#03080e',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                position: 'relative',
              }}
            >
              <span
                style={{
                  fontFamily: 'var(--ob-mono)',
                  fontSize: 10,
                  padding: '4px 12px',
                  borderRadius: 999,
                  border: '1px solid rgb(var(--j-accent-rgb) / 0.25)',
                  color: telemetry.media.active ? 'var(--j-green)' : 'var(--j-dim)',
                }}
              >
                {telemetry.media.active ? telemetry.media.title : 'SYSTEM OFFLINE'}
              </span>
              {telemetry.media.active && (
                <span style={{ fontSize: 10, color: 'var(--j-dim)', marginTop: 4 }}>{telemetry.media.artist}</span>
              )}
              <div style={{ position: 'absolute', right: 8, bottom: 7, display: 'flex', gap: 6 }}>
                <button className="hud-btn" style={{ padding: '3px 6px' }} onClick={() => void novaBridge.invoke('open_xray')}><Camera size={12} /></button>
                <button className="hud-btn" style={{ padding: '3px 6px' }} onClick={() => void novaBridge.invoke('run_show_me_demo', { theme })}><Monitor size={12} /></button>
              </div>
            </div>
            </div>
          </div>

          {/* 2. SAT-LINK FEED */}
          <div className="hud-clip" style={{ flex: 1, minHeight: 0 }}>
            <div className="hud-inner" style={{ padding: '10px 14px', display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 10.5, letterSpacing: '0.1em', color: 'var(--j-accent)' }}>
              ● SAT-LINK FEED
            </div>
            <div style={{ flex: 1, minHeight: 0, borderRadius: 6, border: '1px solid rgb(var(--j-accent-rgb) / 0.14)', background: '#03080d', display: 'flex', flexDirection: 'column', overflow: 'hidden', position: 'relative' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '6px 8px', borderBottom: '1px solid rgb(var(--j-accent-rgb) / 0.1)' }}>
                <span style={{ fontFamily: 'var(--ob-mono)', fontSize: 9, color: 'var(--j-green)' }}>● SATELLITE STREAM</span>
                <div style={{ flex: 1 }} />
                <button className="hud-btn" style={{ padding: '2px 6px', fontSize: 9 }} onClick={() => setHideMap((v) => !v)}>
                  {hideMap ? 'Show' : 'Hide Map'}
                </button>
                <button className={`hud-btn ${!mode3d ? 'is-active' : ''}`} style={{ padding: '2px 6px', fontSize: 9 }} onClick={() => setMode3d(false)}>2D</button>
                <button className={`hud-btn ${mode3d ? 'is-active' : ''}`} style={{ padding: '2px 6px', fontSize: 9 }} onClick={() => setMode3d(true)}>3D</button>
              </div>

              <div style={{ flex: 1, minHeight: 0, position: 'relative' }}>
                {!hideMap && (satTab === 0 || satTab === 1) ? (
                  <>
                    <SatGlobeCanvas theme={theme} mode3d={mode3d} zoom={globeZoom} />
                    <span style={{ position: 'absolute', top: 6, right: 8, padding: '2px 6px', fontSize: 8.5, fontFamily: 'var(--ob-mono)', color: 'var(--j-green)', background: 'rgba(4, 38, 28, 0.9)', border: '1px solid rgba(0,255,163,0.4)', borderRadius: 3 }}>
                      BETA
                    </span>
                    <div style={{ position: 'absolute', right: 8, top: '50%', transform: 'translateY(-50%)', display: 'flex', flexDirection: 'column', gap: 3 }}>
                      <button className="hud-btn" style={{ padding: '1px 6px' }} onClick={() => setGlobeZoom((z) => Math.min(1.6, z + 0.15))}>+</button>
                      <button className="hud-btn" style={{ padding: '1px 6px' }} onClick={() => setGlobeZoom((z) => Math.max(0.7, z - 0.15))}>-</button>
                      <button className="hud-btn" style={{ padding: '1px 6px' }} onClick={() => setGlobeZoom(1.0)}>⌂</button>
                    </div>
                  </>
                ) : (
                  <div style={{ padding: 12, fontFamily: 'var(--ob-mono)', fontSize: 10.5, color: 'var(--j-text)', lineHeight: 1.55 }}>
                    <div style={{ color: 'var(--j-accent)', marginBottom: 4 }}>ACTIVE CONTEXT</div>
                    <div>Category: {telemetry.active_window.category.toUpperCase()}</div>
                    <div>Focus: {telemetry.active_window.label}</div>
                    <div>Tasks: {telemetry.tasks_count} · Memory: {telemetry.memories_count}</div>
                  </div>
                )}
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', borderTop: '1px solid rgb(var(--j-accent-rgb) / 0.12)', background: '#040a10' }}>
                {[
                  { label: 'Today', Icon: Globe },
                  { label: 'Map', Icon: Monitor },
                  { label: 'Search', Icon: Search },
                  { label: 'Alerts', Icon: AlertTriangle },
                  { label: 'More', Icon: MoreHorizontal },
                ].map(({ label, Icon }, i) => (
                  <button
                    key={label}
                    onClick={() => setSatTab(i)}
                    style={{
                      background: 'transparent',
                      border: 0,
                      borderBottom: satTab === i ? '2px solid var(--j-accent)' : '2px solid transparent',
                      color: satTab === i ? 'var(--j-accent)' : 'var(--j-dim)',
                      padding: '5px 2px',
                      fontSize: 9,
                      display: 'flex',
                      flexDirection: 'column',
                      alignItems: 'center',
                      gap: 2,
                      cursor: 'pointer',
                    }}
                  >
                    <Icon size={11} />
                    <span>{label}</span>
                  </button>
                ))}
              </div>
            </div>
            </div>
          </div>

          {/* 3. TODAY HEADLINES */}
          <div className="hud-clip" style={{ height: 146 }}>
            <div className="hud-inner" style={{ padding: '10px 14px', display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontFamily: 'var(--ob-mono)', fontSize: 10.5, letterSpacing: '0.1em', color: 'var(--j-accent)' }}>
              <span>● TODAY HEADLINES</span>
              <button className="hud-btn" style={{ padding: '2px 6px' }} onClick={() => void novaBridge.invoke('refresh_state')}>
                <RefreshCw size={10} />
              </button>
            </div>
            <div style={{ display: 'grid', gap: 6, fontSize: 11, color: 'var(--j-text)' }}>
              {(telemetry.headlines.length ? telemetry.headlines : ['Ready for commands']).slice(0, 3).map((hl, i) => (
                <div key={i} style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                  <span style={{ fontFamily: 'var(--ob-mono)', color: 'var(--j-dim)', marginRight: 8 }}>0{i + 1}</span>
                  <span>{hl}</span>
                </div>
              ))}
            </div>
            </div>
          </div>
        </section>

        {/* CENTER COLUMN */}
        <section style={{ display: 'flex', flexDirection: 'column', gap: 10, minHeight: 0 }}>
          {/* Hero Row: 4 Rail Modules + Circuit Traces + WebGL Orb */}
          <div style={{ height: 266, display: 'flex', alignItems: 'stretch' }}>
            <div style={{ width: 176, display: 'flex', flexDirection: 'column', justifyContent: 'space-between', padding: '6px 0' }}>
              {RAIL_MODULES.map((mod, idx) => {
                const Icon = mod.icon
                return (
                  <button
                    key={mod.id}
                    className="hud-clip-rail"
                    onMouseEnter={() => setHoverRail(idx)}
                    onMouseLeave={() => setHoverRail(null)}
                    onClick={() => openRailModule(mod.id)}
                    style={{
                      height: 46,
                      border: `1px solid ${hoverRail === idx ? mod.dot : `${mod.dot}55`}`,
                      background: `linear-gradient(90deg, ${mod.wash} 0%, #060c11 65%, #04080c 100%)`,
                      display: 'flex',
                      alignItems: 'center',
                      gap: 10,
                      padding: '0 12px',
                      cursor: 'pointer',
                      color: 'var(--j-ink)',
                      fontFamily: 'var(--ob-mono)',
                      fontSize: 11,
                      fontWeight: 600,
                      letterSpacing: '0.14em',
                    }}
                  >
                    <span
                      style={{
                        width: 26,
                        height: 26,
                        borderRadius: 5,
                        border: `1px solid ${mod.dot}88`,
                        background: `${mod.dot}22`,
                        display: 'grid',
                        placeItems: 'center',
                      }}
                    >
                      <Icon size={13} color={mod.dot} />
                    </span>
                    <span style={{ flex: 1, textAlign: 'left' }}>{mod.label}</span>
                    <span style={{ width: 4, height: 4, borderRadius: '50%', background: mod.dot, boxShadow: `0 0 6px ${mod.dot}` }} />
                  </button>
                )
              })}
            </div>

            {/* Animated PCB Circuit Traces */}
            <svg width="74" height="266" viewBox="0 0 74 266" style={{ flexShrink: 0 }}>
              {[
                { y0: 29, y1: 116, ex: 30, col: '#00e5ff' },
                { y0: 98, y1: 127, ex: 40, col: '#ff8c2a' },
                { y0: 168, y1: 138, ex: 40, col: '#00ffa3' },
                { y0: 237, y1: 149, ex: 30, col: '#64748b' },
              ].map((t, i) => {
                const bx = Math.min(64, t.ex + Math.abs(t.y1 - t.y0) * 0.34)
                const d = `M 0 ${t.y0} L ${t.ex} ${t.y0} L ${bx} ${t.y1} L 72 ${t.y1}`
                const active = hoverRail === i
                return (
                  <g key={i}>
                    <path d={d} fill="none" stroke={t.col} strokeWidth={active ? 2 : 1.3} opacity={active ? 0.95 : 0.58} />
                    <circle cx="71" cy={t.y1} r="2.2" fill={t.col} />
                  </g>
                )
              })}
            </svg>

            {/* Central Core Orb Chamber */}
            <div className="hud-clip" style={{ flex: 1, position: 'relative' }}>
              <div className="hud-inner" style={{ padding: '12px 16px', display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
              <div style={{ width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                <button
                  className={`hud-btn ${telemetry.thinking ? 'is-active' : ''}`}
                  style={{ fontSize: 10, fontFamily: 'var(--ob-mono)' }}
                  onClick={() => void novaBridge.invoke('toggle_thinking', { enabled: !telemetry.thinking })}
                >
                  ⚛ THINKING {telemetry.thinking ? 'ON' : 'OFF'}
                </button>
                <span
                  style={{
                    fontFamily: 'var(--ob-mono)',
                    fontSize: 9.5,
                    letterSpacing: '0.1em',
                    padding: '2px 8px',
                    borderRadius: 4,
                    border: '1px solid rgb(var(--j-accent-rgb) / 0.35)',
                    background: 'rgb(var(--j-accent-rgb) / 0.08)',
                    color: 'var(--j-accent)',
                  }}
                >
                  VOICE · {(telemetry.voice_emotion || 'neutral').toUpperCase()}
                </span>
              </div>

              <div style={{ flex: 1, width: '100%', minHeight: 0, position: 'relative' }}>
                <HeroStageCanvas
                  mode="core_orb"
                  theme={theme}
                  audioLevel={telemetry.audio_level}
                  thinking={telemetry.thinking}
                  active={telemetry.status !== 'idle'}
                  showRings={false}
                />
              </div>

              {/* Audio-reactive waveform strip synced to live Piper/Stonic RMS */}
              <div style={{ display: 'flex', alignItems: 'center', gap: 3, height: 14, marginBottom: 6 }} aria-hidden="true">
                {[0.38, 0.72, 0.95, 0.58, 1.0, 0.68, 0.9, 0.45, 0.82, 0.52, 0.76, 0.34].map((w, idx) => {
                  const amp = telemetry.status === 'speaking' || telemetry.status === 'listening'
                    ? Math.max(0.18, Math.min(1, (telemetry.audio_level || 0.12) * 1.45 * w))
                    : 0.14
                  return (
                    <span
                      key={idx}
                      style={{
                        width: 3,
                        height: `${Math.round(amp * 14)}px`,
                        borderRadius: 2,
                        background: telemetry.status === 'speaking' ? 'var(--j-green)' : 'var(--j-accent)',
                        opacity: 0.35 + amp * 0.65,
                        transition: 'height 70ms linear',
                      }}
                    />
                  )
                })}
              </div>

              <button
                className="hud-clip-rail"
                onClick={() => { sfx.playClick(); void novaBridge.invoke('toggle_voice') }}
                style={{
                  width: 170,
                  height: 36,
                  border: '1px solid rgb(var(--j-accent-rgb) / 0.72)',
                  background: 'rgb(var(--j-accent-rgb) / 0.14)',
                  color: 'var(--j-hot)',
                  fontFamily: 'var(--ob-mono)',
                  fontSize: 11,
                  fontWeight: 700,
                  letterSpacing: '0.18em',
                  cursor: 'pointer',
                  boxShadow: '0 0 24px rgb(var(--j-accent-rgb) / 0.2)',
                }}
              >
                {startBtnLabel}
              </button>
              </div>
            </div>
          </div>

          {/* AGENT TOWN Bottom Card */}
          <div className="hud-clip" style={{ flex: 1, minHeight: 0 }}>
            <div className="hud-inner" style={{ padding: '10px 14px', display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span style={{ fontFamily: 'var(--ob-mono)', fontSize: 10.5, letterSpacing: '0.1em', color: 'var(--j-accent)' }}>
                ● AGENT TOWN
              </span>
              <span style={{ fontFamily: 'var(--ob-mono)', fontSize: 9.5, color: 'var(--j-green)', background: 'rgba(0,255,163,0.12)', border: '1px solid rgba(0,255,163,0.3)', padding: '2px 7px', borderRadius: 4 }}>
                {telemetry.status_label || 'READY'}
              </span>
              <div style={{ flex: 1 }} />
              {(['agents', 'visual hub', 'gesture'] as const).map((tb) => (
                <button
                  key={tb}
                  onClick={() => setTownTab(tb)}
                  style={{
                    background: 'transparent',
                    border: 0,
                    borderBottom: townTab === tb ? '2px solid var(--j-accent)' : '2px solid transparent',
                    color: townTab === tb ? 'var(--j-ink)' : 'var(--j-dim)',
                    padding: '4px 10px',
                    fontSize: 11,
                    fontWeight: 600,
                    cursor: 'pointer',
                  }}
                >
                  {tb}
                </button>
              ))}
              <div style={{ flex: 1 }} />
              <button className="hud-btn" style={{ padding: '2px 6px' }} onClick={() => void novaBridge.invoke('refresh_state')}>
                <RefreshCw size={10} />
              </button>
            </div>

            <div style={{ flex: 1, minHeight: 0 }}>
              {townTab === 'agents' && (
                <AgentTownCanvas theme={theme} novaName={config.assistant_name || 'Nova'} novaState={telemetry.status_label || 'READY'} />
              )}
              {townTab === 'visual hub' && (
                <div style={{ height: '100%', display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, padding: 6 }}>
                  {[
                    { title: 'X-RAY SCREEN', desc: 'Scan active window & highlight controls', action: 'open_xray' },
                    { title: 'TEACH ME COACH', desc: 'Step-by-step spotlight UI guide', action: 'open_teach' },
                    { title: 'DESKTOP SHELL DEMO', desc: 'Preview Win32 Aura, Comet & capture-excluded HUD', action: 'overlay_demo' },
                    { title: 'CANVAS STUDIO', desc: 'Versioned Markdown & code artifacts', action: 'open_canvas' },
                  ].map((item) => (
                    <button
                      key={item.title}
                      onClick={() => void novaBridge.invoke(item.action)}
                      style={{
                        border: '1px solid rgb(var(--j-accent-rgb) / 0.22)',
                        background: '#050b12',
                        padding: 12,
                        textAlign: 'left',
                        cursor: 'pointer',
                        borderRadius: 6,
                      }}
                    >
                      <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 11, color: 'var(--j-accent)', fontWeight: 700 }}>{item.title}</div>
                      <div style={{ fontSize: 11, color: 'var(--j-dim)', marginTop: 4 }}>{item.desc}</div>
                    </button>
                  ))}
                </div>
              )}
              {townTab === 'gesture' && (
                <div style={{ height: '100%', display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 10, padding: 6 }}>
                  {[
                    { label: 'DICTATE (CTRL+ALT+D)', action: 'toggle_dictate' },
                    { label: 'AI WRITE (CTRL+ALT+W)', action: 'toggle_write' },
                    { label: 'MAGIC PASTE', action: 'magic_paste' },
                    { label: 'MEETING COPILOT', action: 'toggle_meeting' },
                    { label: 'POCKET REMOTE', action: 'toggle_pocket' },
                    { label: 'FULL HUB', action: 'world' },
                  ].map((g) => (
                    <button
                      key={g.label}
                      className="hud-btn"
                      style={{ justifyContent: 'center', fontFamily: 'var(--ob-mono)', fontSize: 10 }}
                      onClick={() => {
                        sfx.playClick()
                        if (g.action === 'world') setActivePanel('world')
                        else void novaBridge.invoke(g.action)
                      }}
                    >
                      {g.label}
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Bottom Telemetry Bar matching stonic-theme-cyan */}
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontFamily: 'var(--ob-mono)', fontSize: 10, color: 'var(--j-dim)' }}>
              <img
                src="/main_logo.png"
                alt="Nova Avatar"
                style={{
                  width: 24,
                  height: 24,
                  borderRadius: '50%',
                  objectFit: 'cover',
                  border: '1.5px solid #22e58b',
                }}
              />
              <span style={{ color: 'var(--j-green)', fontWeight: 700 }}>● Online</span>
              <span>✦ {config.ai_provider === 'local' ? (config.llm_model || 'llama3.2:3b') : config.gemini_model}</span>
              <span>CTX {config.num_ctx || 8192}</span>
              <span>🎙 {(telemetry.voice_emotion || 'neutral').toUpperCase()}</span>
              <span>⚙ {telemetry.tasks_count} tasks</span>
              <div style={{ flex: 1 }} />
              <button
                onClick={() => inputRef.current?.focus()}
                style={{
                  background: 'rgba(255, 168, 76, 0.14)',
                  border: '1px solid rgba(255, 168, 76, 0.45)',
                  color: '#ffd7a3',
                  borderRadius: 4,
                  padding: '4px 10px',
                  fontFamily: 'var(--ob-mono)',
                  fontSize: 10,
                  fontWeight: 700,
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  gap: 5,
                }}
              >
                <MessageSquare size={11} /> CHAT
              </button>
            </div>
            </div>
          </div>
        </section>

        {/* RIGHT COLUMN: VOICE | AGENT | NOTES Console */}
        <aside className="hud-clip" style={{ minHeight: 0 }}>
          <div className="hud-inner" style={{ padding: '12px 14px', display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            {(['VOICE', 'AGENT', 'NOTES'] as const).map((t) => (
              <button
                key={t}
                onClick={() => setRightTab(t)}
                style={{
                  background: 'transparent',
                  border: 0,
                  borderBottom: rightTab === t ? '2px solid var(--j-accent)' : '2px solid transparent',
                  color: rightTab === t ? 'var(--j-accent)' : 'var(--j-dim)',
                  padding: '4px 8px',
                  fontFamily: 'var(--ob-mono)',
                  fontSize: 10.5,
                  fontWeight: 700,
                  letterSpacing: '0.1em',
                  cursor: 'pointer',
                }}
              >
                {t}
              </button>
            ))}
            <div style={{ flex: 1 }} />
            <button className="hud-btn" style={{ padding: '3px 7px' }} onClick={() => void novaBridge.invoke('new_chat')}><Plus size={12} /></button>
            <button className="hud-btn" style={{ padding: '3px 7px' }} onClick={() => { sfx.playClick(); setActivePanel('memory') }}><History size={12} /></button>
            <button className="hud-btn" style={{ padding: '3px 7px' }} onClick={() => { sfx.playClick(); setActivePanel('world') }}><Terminal size={12} /></button>
          </div>

          <div style={{ flex: 1, minHeight: 0, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 8, paddingRight: 4 }}>
            {rightTab === 'NOTES' ? (
              telemetry.notes.length ? (
                telemetry.notes.map((n) => (
                  <div key={n.id} style={{ border: '1px solid rgb(var(--j-accent-rgb)/0.2)', background: '#050a10', borderRadius: 6, padding: '9px 11px', fontSize: 12 }}>
                    <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 9.5, color: 'var(--j-accent)', marginBottom: 4 }}>● MOMENT NOTE</div>
                    <div>{n.text}</div>
                  </div>
                ))
              ) : (
                <div style={{ color: 'var(--j-dim)', fontSize: 12, padding: 12 }}>No moment notes recorded yet.</div>
              )
            ) : (
              stream.map((card) => (
                <div
                  key={card.id}
                  style={{
                    border: '1px solid rgb(var(--j-accent-rgb) / 0.2)',
                    background: '#050a0f',
                    borderRadius: 6,
                    padding: '9px 11px',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 6,
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontFamily: 'var(--ob-mono)', fontSize: 9.5, color: 'var(--j-dim)' }}>
                    <span style={{ color: card.role === 'HEYNOVA' ? 'var(--j-green)' : card.role === 'ACTION' ? 'var(--j-amber)' : 'var(--j-accent)' }}>●</span>
                    <span style={{ fontWeight: 700, letterSpacing: '0.08em' }}>{card.role}</span>
                    {card.toolName && <span style={{ color: 'var(--j-ink)' }}>· {card.toolName}</span>}
                    <span style={{ flex: 1 }} />
                    <span>{card.elapsed || card.timestamp}</span>
                  </div>
                  {card.body && <div style={{ fontSize: 12.5, color: 'var(--j-ink)', lineHeight: 1.45, whiteSpace: 'pre-wrap' }}>{card.body}</div>}
                  {card.inputJson && (
                    <div>
                      <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 8.5, color: 'var(--j-dim)', marginBottom: 2 }}>INPUT</div>
                      <pre style={{ margin: 0, padding: 8, background: '#020508', border: '1px solid rgb(var(--j-accent-rgb)/0.14)', borderRadius: 4, fontFamily: 'var(--ob-mono)', fontSize: 10.5, color: 'var(--j-text)', overflowX: 'auto' }}>
                        {card.inputJson}
                      </pre>
                    </div>
                  )}
                  {card.outputJson && (
                    <div>
                      <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 8.5, color: 'var(--j-dim)', marginBottom: 2 }}>OUTPUT</div>
                      <pre style={{ margin: 0, padding: 8, background: '#020508', border: '1px solid rgb(var(--j-accent-rgb)/0.14)', borderRadius: 4, fontFamily: 'var(--ob-mono)', fontSize: 10.5, color: 'var(--j-text)', overflowX: 'auto' }}>
                        {card.outputJson}
                      </pre>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>

          {/* Composer Bar */}
          <div style={{ border: '1px solid rgb(var(--j-accent-rgb) / 0.28)', background: '#04090e', borderRadius: 8, padding: '6px 8px', display: 'flex', alignItems: 'center', gap: 6 }}>
            <input
              ref={inputRef}
              value={composer}
              onChange={(e) => setComposer(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && void submitCommand()}
              placeholder={`Type instruction or / command for ${config.assistant_name || 'Nova'}...`}
              style={{ flex: 1, border: 0, outline: 0, background: 'transparent', color: 'var(--j-ink)', fontSize: 12.5 }}
            />
            <button className="hud-btn" style={{ padding: '4px 7px' }} onClick={() => void novaBridge.invoke('toggle_voice')}><Mic size={12} /></button>
            <button className="hud-btn" style={{ padding: '4px 7px' }} onClick={() => void novaBridge.invoke('open_canvas')}><Paperclip size={12} /></button>
            <button className="hud-btn is-active" style={{ padding: '4px 7px' }} onClick={() => void submitCommand()}><Send size={12} /></button>
          </div>
          </div>
        </aside>
      </div>

      <StonicPanels
        activePanel={activePanel}
        onClose={() => setActivePanel(null)}
        snapshot={snapshot}
        onOpenFirstContact={onOpenFirstContact}
      />
    </div>
  )
}
