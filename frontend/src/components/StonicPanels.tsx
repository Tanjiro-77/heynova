import React, { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import {
  Brain,
  BookOpen,
  Ghost,
  Settings,
  Globe,
  X,
  RefreshCw,
  Save,
  Sparkles,
  Plus,
  Trash2,
  Volume2,
  Search,
  Cpu,
  Palette,
  Languages,
  Mic,
  User,
  Monitor,
  Camera,
} from 'lucide-react'
import type { BridgeSnapshot, GenderId, HairId, ThemeId } from '../types'
import { novaBridge } from '../bridge/novaBridge'
import { sfx } from '../audio/sfx'

export type ActivePanelId = null | 'memory' | 'skills' | 'soul' | 'world' | 'settings'

interface Props {
  activePanel: ActivePanelId
  onClose: () => void
  snapshot: BridgeSnapshot
  onOpenFirstContact: () => void
}

const THEME_PRESETS: { id: ThemeId; name: string; desc: string; swatches: [string, string, string] }[] = [
  { id: 'cyan', name: 'Stonic Default', desc: 'Electric Cyan & Mint Glass', swatches: ['#0b141b', '#00e5ff', '#00ffa3'] },
  { id: 'emerald', name: 'Matrix Terminal', desc: 'Phosphor Green on Obsidian', swatches: ['#061208', '#00ff41', '#7cff4f'] },
  { id: 'cyberpunk', name: 'Cyberpunk Neon', desc: 'Hot Magenta & Ice Cyan', swatches: ['#14091c', '#ff2bd6', '#00f0ff'] },
  { id: 'crimson', name: 'Danger Forge', desc: 'Crimson Alert & Amber', swatches: ['#160a0a', '#ff2e2e', '#ff8a3d'] },
]

const PERSONAS: { id: string; name: string; gender: GenderId; tag: string }[] = [
  { id: 'nova', name: 'Nova', gender: 'female', tag: 'Warm, sharp & playfully attentive' },
  { id: 'girlfriend', name: 'Aria', gender: 'female', tag: 'Affectionate, personal & expressive' },
  { id: 'assistant', name: 'Clara', gender: 'female', tag: 'Crisp, organized & effortlessly calm' },
  { id: 'bestie', name: 'Maya', gender: 'female', tag: 'Energetic, candid & witty' },
  { id: 'jarvis', name: 'Jarvis', gender: 'male', tag: 'Composed AI butler with dry wit' },
  { id: 'mentor', name: 'Atlas', gender: 'male', tag: 'Calm, strategic & grounded' },
  { id: 'bro', name: 'Leo', gender: 'male', tag: 'Direct, loyal & fast-paced' },
]

export const StonicPanels: React.FC<Props> = ({ activePanel, onClose, snapshot, onOpenFirstContact }) => {
  const { config, telemetry } = snapshot
  const [settingsTab, setSettingsTab] = useState<'engine' | 'voice' | 'listening' | 'theme' | 'language' | 'system' | 'profile'>('engine')

  // Memory state
  const [memFiles, setMemFiles] = useState<{ name: string; bytes: number }[]>([])
  const [selectedMemFile, setSelectedMemFile] = useState('MEMORY.md')
  const [memContent, setMemContent] = useState('')
  const [memStatus, setMemStatus] = useState('')

  // Skills + Tools state
  const [skillsList, setSkillsList] = useState<{ name: string; title: string }[]>([])
  const [skillName, setSkillName] = useState('morning-routine')
  const [skillContent, setSkillContent] = useState('# Morning Routine\n\nCheck weather, headlines, and open tasks.')
  const [toolQuery, setToolQuery] = useState('')
  const [toolMatches, setToolMatches] = useState<{ name: string; description: string }[]>([])
  const [totalTools, setTotalTools] = useState(174)

  // World & Routines state
  const [worldTopic, setWorldTopic] = useState('AI & Tech')
  const [worldBrief, setWorldBrief] = useState<string>('')
  const [routines, setRoutines] = useState<{ id: string; name: string; schedule: string; enabled: boolean; text: string }[]>([])
  const [newRoutineName, setNewRoutineName] = useState('')
  const [newRoutineSchedule, setNewRoutineSchedule] = useState('daily 09:00')

  // Settings local draft
  const [numCtx, setNumCtx] = useState<number>(config.num_ctx || 8192)
  const [geminiKey, setGeminiKey] = useState('')
  const [language, setLanguage] = useState(config.language || 'auto')
  const [voiceOn, setVoiceOn] = useState(config.voice_enabled)
  const [wakeOn, setWakeOn] = useState(config.wake_word_enabled)
  const [operatorName, setOperatorName] = useState(config.operator_name || 'Arnav')
  const [assistantName, setAssistantName] = useState(config.assistant_name || 'Nova')
  const [testStatus, setTestStatus] = useState('')

  useEffect(() => {
    setNumCtx(config.num_ctx || 8192)
    setLanguage(config.language || 'auto')
    setVoiceOn(config.voice_enabled)
    setWakeOn(config.wake_word_enabled)
    setOperatorName(config.operator_name || 'Arnav')
    setAssistantName(config.assistant_name || 'Nova')
  }, [config])

  const loadMemoryFiles = async (targetFile = selectedMemFile) => {
    const res = await novaBridge.invoke('memory_list')
    const files = (res.files as { name: string; bytes: number }[]) || []
    setMemFiles(files)
    const r = await novaBridge.invoke('memory_read', { file: targetFile })
    if (typeof r.content === 'string') {
      setMemContent(r.content)
      setSelectedMemFile(targetFile)
    }
  }

  const loadSkillsAndTools = async (q = toolQuery) => {
    const sk = await novaBridge.invoke('skills_list')
    setSkillsList((sk.skills as { name: string; title: string }[]) || [])
    const tr = await novaBridge.invoke('discover_tools', { query: q || 'system', limit: 24 })
    setToolMatches((tr.matches as { name: string; description: string }[]) || [])
    if (typeof tr.total_tools === 'number') setTotalTools(tr.total_tools)
  }

  const loadWorldAndRoutines = async () => {
    const rt = await novaBridge.invoke('routines_action', { action: 'list' })
    setRoutines((rt.routines as typeof routines) || [])
    const wb = await novaBridge.invoke('world_brief', { topic: worldTopic })
    if (wb && typeof wb === 'object') {
      setWorldBrief(JSON.stringify(wb, null, 2))
    }
  }

  useEffect(() => {
    if (!activePanel) return
    sfx.playPanelOpen()
    if (activePanel === 'memory') void loadMemoryFiles('MEMORY.md')
    else if (activePanel === 'skills') void loadSkillsAndTools('')
    else if (activePanel === 'soul') void loadMemoryFiles('SOUL.md')
    else if (activePanel === 'world') void loadWorldAndRoutines()
  }, [activePanel])

  if (!activePanel) return null

  const saveSettingsPatch = async (patch: Record<string, unknown>, msg = 'Saved') => {
    sfx.playStepChime()
    await novaBridge.invoke('save_settings', patch)
    setTestStatus(msg)
  }

  return (
    <AnimatePresence>
      <motion.div
        className="st-modal-backdrop"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        onClick={(e) => e.target === e.currentTarget && onClose()}
      >
        <motion.div
          className="st-modal cyber-apple-glass"
          initial={{ opacity: 0, scale: 0.96, y: 12 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.97, y: 8 }}
          transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
        >
          {/* Modal Header */}
          <div
            style={{
              height: 54,
              padding: '0 20px',
              borderBottom: '1px solid rgb(var(--j-accent-rgb) / 0.16)',
              display: 'flex',
              alignItems: 'center',
              gap: 12,
              background: 'rgb(var(--j-panel-rgb) / 0.55)',
            }}
          >
            <img
              src="./main_logo.png"
              alt="HeyNova"
              style={{ width: 26, height: 26, borderRadius: 6, objectFit: 'cover', border: '1px solid rgb(var(--j-accent-rgb)/0.4)' }}
            />
            {activePanel === 'memory' && <Brain size={16} color="var(--j-accent)" />}
            {activePanel === 'skills' && <BookOpen size={16} color="#ff9a3c" />}
            {activePanel === 'soul' && <Ghost size={16} color="var(--j-green)" />}
            {activePanel === 'world' && <Globe size={16} color="var(--j-accent)" />}
            {activePanel === 'settings' && <Settings size={16} color="var(--j-accent)" />}
            <strong style={{ fontFamily: 'var(--ob-display)', fontSize: 18, letterSpacing: '0.1em', textTransform: 'uppercase' }}>
              {activePanel === 'memory' && 'Soul Memory Vault'}
              {activePanel === 'skills' && `Skills & ${totalTools}+ Unified Tools`}
              {activePanel === 'soul' && 'Soul, Persona & Awareness'}
              {activePanel === 'world' && 'Your World, Visual Hub & Routines'}
              {activePanel === 'settings' && 'Stonic System Settings'}
            </strong>
            <span style={{ fontFamily: 'var(--ob-mono)', fontSize: 10.5, color: 'var(--j-dim)' }}>
              · {config.llm_model || 'llama3.2:3b'} · {telemetry.voice_backend || 'local-piper-stonic'}
            </span>
            <div style={{ flex: 1 }} />
            <button className="ob-win-btn" onClick={() => { sfx.playClick(); onClose() }} aria-label="Close modal">
              <X size={16} />
            </button>
          </div>

          {/* Modal Body */}
          <div style={{ flex: 1, minHeight: 0, overflow: 'hidden', display: 'flex' }}>
            {activePanel === 'memory' && (
              <>
                <div style={{ width: 230, borderRight: '1px solid rgb(var(--j-accent-rgb)/0.14)', padding: 14, display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 10, color: 'var(--j-dim)', letterSpacing: '0.12em' }}>MARKDOWN FILES</div>
                  {memFiles.map((f) => (
                    <button
                      key={f.name}
                      className={`hud-btn ${selectedMemFile === f.name ? 'is-active' : ''}`}
                      style={{ justifyContent: 'space-between', padding: '8px 10px' }}
                      onClick={() => { sfx.playClick(); void loadMemoryFiles(f.name) }}
                    >
                      <span>{f.name}</span>
                      <span style={{ opacity: 0.6, fontSize: 9.5 }}>{f.bytes}B</span>
                    </button>
                  ))}
                  <div style={{ flex: 1 }} />
                  <button
                    className="hud-btn is-active"
                    style={{ justifyContent: 'center', padding: '9px 10px' }}
                    onClick={async () => {
                      sfx.playStepChime()
                      await novaBridge.invoke('memory_consolidate')
                      setMemStatus('Consolidated all soul files into MEMORY.md')
                      void loadMemoryFiles('MEMORY.md')
                    }}
                  >
                    <Sparkles size={13} /> Consolidate Memory
                  </button>
                </div>
                <div style={{ flex: 1, padding: 18, display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <span style={{ fontFamily: 'var(--ob-mono)', fontSize: 11.5, color: 'var(--j-accent)' }}>{selectedMemFile}</span>
                    <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                      {memStatus && <span style={{ fontSize: 11, color: 'var(--j-green)' }}>{memStatus}</span>}
                      <button
                        className="hud-btn is-active"
                        onClick={async () => {
                          sfx.playStepChime()
                          await novaBridge.invoke('memory_save', { file: selectedMemFile, content: memContent })
                          setMemStatus(`Saved ${selectedMemFile}`)
                          void loadMemoryFiles(selectedMemFile)
                        }}
                      >
                        <Save size={12} /> Save Changes
                      </button>
                    </div>
                  </div>
                  <textarea
                    value={memContent}
                    onChange={(e) => setMemContent(e.target.value)}
                    style={{
                      flex: 1,
                      background: '#040a10',
                      color: 'var(--j-ink)',
                      border: '1px solid rgb(var(--j-accent-rgb)/0.2)',
                      borderRadius: 10,
                      padding: 14,
                      fontFamily: 'var(--ob-mono)',
                      fontSize: 12.5,
                      lineHeight: 1.55,
                      resize: 'none',
                      outline: 'none',
                    }}
                  />
                </div>
              </>
            )}

            {activePanel === 'skills' && (
              <div style={{ flex: 1, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16, padding: 18, minHeight: 0 }}>
                {/* Left: Stonic Markdown Skills */}
                <div className="cyber-apple-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10, minHeight: 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <span style={{ fontFamily: 'var(--ob-mono)', fontSize: 11, color: '#ff9a3c' }}>● STONIC WORKFLOW SKILLS</span>
                    <button
                      className="hud-btn"
                      onClick={async () => {
                        sfx.playStepChime()
                        await novaBridge.invoke('skills_save', { name: skillName, content: skillContent })
                        void loadSkillsAndTools()
                      }}
                    >
                      <Save size={12} /> Save Skill
                    </button>
                  </div>
                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    {skillsList.map((s) => (
                      <button
                        key={s.name}
                        className={`hud-btn ${skillName === s.name ? 'is-active' : ''}`}
                        onClick={async () => {
                          sfx.playClick()
                          setSkillName(s.name)
                          const r = await novaBridge.invoke('skills_read', { name: s.name })
                          if (typeof r.content === 'string') setSkillContent(r.content)
                        }}
                      >
                        {s.name}
                      </button>
                    ))}
                  </div>
                  <input
                    value={skillName}
                    onChange={(e) => setSkillName(e.target.value)}
                    placeholder="skill-slug"
                    className="ob-line"
                    style={{ marginTop: 0, fontSize: 12 }}
                  />
                  <textarea
                    value={skillContent}
                    onChange={(e) => setSkillContent(e.target.value)}
                    style={{
                      flex: 1,
                      background: '#040a10',
                      color: 'var(--j-ink)',
                      border: '1px solid rgb(var(--j-accent-rgb)/0.2)',
                      borderRadius: 8,
                      padding: 10,
                      fontFamily: 'var(--ob-mono)',
                      fontSize: 11.5,
                      resize: 'none',
                    }}
                  />
                </div>

                {/* Right: Unified 174+ Tool Explorer */}
                <div className="cyber-apple-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10, minHeight: 0 }}>
                  <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 11, color: 'var(--j-accent)' }}>
                    ● UNIFIED ULTRON + STONIC + HEYNOVA TOOLS ({totalTools})
                  </div>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <input
                      value={toolQuery}
                      onChange={(e) => {
                        setToolQuery(e.target.value)
                        void loadSkillsAndTools(e.target.value)
                      }}
                      placeholder="Search tools (spotify, steam, flight, powershell, memory...)"
                      style={{
                        flex: 1,
                        background: '#040a10',
                        color: 'var(--j-ink)',
                        border: '1px solid rgb(var(--j-accent-rgb)/0.25)',
                        borderRadius: 7,
                        padding: '7px 10px',
                        fontSize: 12,
                      }}
                    />
                    <button className="hud-btn" onClick={() => void loadSkillsAndTools(toolQuery)}>
                      <Search size={13} />
                    </button>
                  </div>
                  <div style={{ flex: 1, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 7 }}>
                    {toolMatches.map((t) => (
                      <div key={t.name} style={{ padding: '8px 10px', borderRadius: 8, background: '#040a10', border: '1px solid rgb(var(--j-accent-rgb)/0.14)' }}>
                        <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 11, color: 'var(--j-green)', fontWeight: 700 }}>{t.name}</div>
                        <div style={{ fontSize: 11.5, color: 'var(--j-text)', marginTop: 2 }}>{t.description}</div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {activePanel === 'soul' && (
              <div style={{ flex: 1, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16, padding: 18, minHeight: 0 }}>
                <div className="cyber-apple-card" style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 12, overflowY: 'auto' }}>
                  <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 11, color: 'var(--j-green)' }}>● PERSONA & AVATAR STYLE</div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                    {PERSONAS.map((p) => (
                      <button
                        key={p.id}
                        className={`ob-choice ${config.avatar_persona === p.id ? 'is-on' : ''}`}
                        style={{ padding: '10px 12px', flexDirection: 'column', alignItems: 'flex-start', gap: 3, borderRadius: 9 }}
                        onClick={() => {
                          sfx.playClick()
                          void saveSettingsPatch({ avatar_persona: p.id, avatar_gender: p.gender, assistant_name: p.name }, `Persona -> ${p.name}`)
                        }}
                      >
                        <strong style={{ fontSize: 13 }}>{p.name} ({p.gender})</strong>
                        <span style={{ fontSize: 10.5, color: 'var(--j-dim)' }}>{p.tag}</span>
                      </button>
                    ))}
                  </div>
                  <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 10.5, color: 'var(--j-dim)', marginTop: 4 }}>FEMALE HAIRSTYLE VIDEO</div>
                  <div style={{ display: 'flex', gap: 8 }}>
                    {(['straight', 'bob', 'wavy'] as HairId[]).map((h) => (
                      <button
                        key={h}
                        className={`hud-btn ${config.avatar_hair === h ? 'is-active' : ''}`}
                        onClick={() => void saveSettingsPatch({ avatar_hair: h })}
                      >
                        {h.toUpperCase()}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="cyber-apple-card" style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <span style={{ fontFamily: 'var(--ob-mono)', fontSize: 11, color: 'var(--j-accent)' }}>● SOUL.MD LIVE DEFINITION</span>
                    <button
                      className="hud-btn is-active"
                      onClick={() => void novaBridge.invoke('memory_save', { file: 'SOUL.md', content: memContent })}
                    >
                      <Save size={12} /> Save SOUL.md
                    </button>
                  </div>
                  <textarea
                    value={memContent}
                    onChange={(e) => setMemContent(e.target.value)}
                    style={{
                      flex: 1,
                      background: '#040a10',
                      color: 'var(--j-ink)',
                      border: '1px solid rgb(var(--j-accent-rgb)/0.2)',
                      borderRadius: 8,
                      padding: 12,
                      fontFamily: 'var(--ob-mono)',
                      fontSize: 12,
                      resize: 'none',
                    }}
                  />
                </div>
              </div>
            )}

            {activePanel === 'world' && (
              <div style={{ flex: 1, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16, padding: 18, minHeight: 0 }}>
                <div className="cyber-apple-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <span style={{ fontFamily: 'var(--ob-mono)', fontSize: 11, color: 'var(--j-accent)' }}>● YOUR WORLD BRIEFING</span>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <input
                        value={worldTopic}
                        onChange={(e) => setWorldTopic(e.target.value)}
                        style={{ background: '#040a10', color: 'var(--j-ink)', border: '1px solid rgb(var(--j-accent-rgb)/0.25)', borderRadius: 6, padding: '4px 8px', fontSize: 11, width: 130 }}
                      />
                      <button className="hud-btn is-active" onClick={() => void loadWorldAndRoutines()}>
                        <RefreshCw size={11} /> Refresh
                      </button>
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <button className="hud-btn" onClick={() => void novaBridge.invoke('open_xray')}><Camera size={12} /> X-Ray Scan</button>
                    <button className="hud-btn" onClick={() => void novaBridge.invoke('open_teach')}><Monitor size={12} /> Teach-Me Coach</button>
                    <button className="hud-btn" onClick={() => void novaBridge.invoke('overlay_demo')}><Sparkles size={12} /> Shell Demo</button>
                  </div>
                  <pre style={{ flex: 1, overflow: 'auto', margin: 0, padding: 12, background: '#040a10', borderRadius: 8, fontFamily: 'var(--ob-mono)', fontSize: 11, color: 'var(--j-text)' }}>
                    {worldBrief || 'Loading world briefing...'}
                  </pre>
                </div>

                <div className="cyber-apple-card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 11, color: 'var(--j-green)' }}>● ULTRON AUTONOMOUS ROUTINES</div>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <input
                      value={newRoutineName}
                      onChange={(e) => setNewRoutineName(e.target.value)}
                      placeholder="Routine instruction (e.g. Morning briefing)"
                      style={{ flex: 1, background: '#040a10', color: 'var(--j-ink)', border: '1px solid rgb(var(--j-accent-rgb)/0.25)', borderRadius: 6, padding: '6px 8px', fontSize: 12 }}
                    />
                    <input
                      value={newRoutineSchedule}
                      onChange={(e) => setNewRoutineSchedule(e.target.value)}
                      style={{ width: 110, background: '#040a10', color: 'var(--j-ink)', border: '1px solid rgb(var(--j-accent-rgb)/0.25)', borderRadius: 6, padding: '6px 8px', fontSize: 11 }}
                    />
                    <button
                      className="hud-btn is-active"
                      onClick={async () => {
                        if (!newRoutineName.trim()) return
                        sfx.playStepChime()
                        await novaBridge.invoke('routines_action', {
                          action: 'add',
                          name: newRoutineName.trim(),
                          text: newRoutineName.trim(),
                          schedule: newRoutineSchedule,
                          kind: 'prompt',
                        })
                        setNewRoutineName('')
                        void loadWorldAndRoutines()
                      }}
                    >
                      <Plus size={12} /> Add
                    </button>
                  </div>
                  <div style={{ flex: 1, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 7 }}>
                    {routines.length === 0 ? (
                      <div style={{ color: 'var(--j-dim)', fontSize: 12, padding: 10 }}>No routines scheduled yet.</div>
                    ) : (
                      routines.map((rt) => (
                        <div key={rt.id} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '8px 10px', borderRadius: 8, background: '#040a10', border: '1px solid rgb(var(--j-accent-rgb)/0.14)' }}>
                          <div style={{ flex: 1 }}>
                            <div style={{ fontSize: 12.5, fontWeight: 600 }}>{rt.name}</div>
                            <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 10, color: 'var(--j-dim)' }}>{rt.schedule}</div>
                          </div>
                          <button
                            className={`hud-btn ${rt.enabled ? 'is-active' : ''}`}
                            onClick={async () => {
                              await novaBridge.invoke('routines_action', { action: rt.enabled ? 'disable' : 'enable', routine_id: rt.id })
                              void loadWorldAndRoutines()
                            }}
                          >
                            {rt.enabled ? 'ON' : 'OFF'}
                          </button>
                          <button
                            className="hud-btn"
                            onClick={async () => {
                              await novaBridge.invoke('routines_action', { action: 'delete', routine_id: rt.id })
                              void loadWorldAndRoutines()
                            }}
                          >
                            <Trash2 size={12} />
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            )}

            {activePanel === 'settings' && (
              <>
                <div style={{ width: 210, borderRight: '1px solid rgb(var(--j-accent-rgb)/0.14)', padding: 12, display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {(
                    [
                      { id: 'engine', label: 'AI Engine & Ollama', Icon: Cpu },
                      { id: 'voice', label: 'Voice & Emotion', Icon: Volume2 },
                      { id: 'listening', label: 'Wake & Listening', Icon: Mic },
                      { id: 'theme', label: 'Stonic Themes', Icon: Palette },
                      { id: 'language', label: 'Language', Icon: Languages },
                      { id: 'system', label: 'System & Startup', Icon: Monitor },
                      { id: 'profile', label: 'Operator Profile', Icon: User },
                    ] as const
                  ).map(({ id, label, Icon }) => (
                    <button
                      key={id}
                      className={`hud-btn ${settingsTab === id ? 'is-active' : ''}`}
                      style={{ justifyContent: 'flex-start', padding: '9px 11px', fontSize: 12 }}
                      onClick={() => { sfx.playClick(); setSettingsTab(id) }}
                    >
                      <Icon size={14} /> {label}
                    </button>
                  ))}
                  <div style={{ flex: 1 }} />
                  {testStatus && (
                    <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 10, color: 'var(--j-green)', padding: '6px 8px', borderRadius: 6, background: 'rgba(0,255,163,0.08)' }}>
                      {testStatus}
                    </div>
                  )}
                </div>

                <div style={{ flex: 1, padding: 20, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 14 }}>
                  {settingsTab === 'engine' && (
                    <>
                      <h3 style={{ margin: 0, fontFamily: 'var(--ob-display)', letterSpacing: '0.08em' }}>LOCAL OLLAMA ENGINE & CONTEXT TUNING</h3>
                      <div className="cyber-apple-card" style={{ padding: 14, display: 'grid', gap: 12 }}>
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                          <span>Active Installed Model ({config.ollama_online ? 'Online' : 'Offline'})</span>
                          <div style={{ display: 'flex', gap: 8 }}>
                            <select
                              value={config.llm_model || 'llama3.2:3b'}
                              onChange={(e) => void novaBridge.invoke('switch_model', { model: e.target.value })}
                              style={{ background: '#040a10', color: 'var(--j-ink)', border: '1px solid rgb(var(--j-accent-rgb)/0.3)', borderRadius: 6, padding: '5px 10px' }}
                            >
                              {Array.from(new Set([config.llm_model || 'llama3.2:3b', ...(config.ollama_models || []).map((m) => m.name)])).map((n) => (
                                <option key={n} value={n}>{n}</option>
                              ))}
                            </select>
                            <button className="hud-btn" onClick={() => void novaBridge.invoke('refresh_models')}>
                              <RefreshCw size={12} /> Refresh
                            </button>
                          </div>
                        </div>

                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                          <span>Context Window (`num_ctx`): {numCtx}</span>
                          <div style={{ display: 'flex', gap: 6 }}>
                            {[2048, 4096, 8192, 16384].map((v) => (
                              <button
                                key={v}
                                className={`hud-btn ${numCtx === v ? 'is-active' : ''}`}
                                onClick={() => {
                                  setNumCtx(v)
                                  void saveSettingsPatch({ num_ctx: v }, `num_ctx set to ${v}`)
                                }}
                              >
                                {v}
                              </button>
                            ))}
                          </div>
                        </div>

                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                          <span>Optional Cloud Fallback (Off = 100% Local Ollama + Voice)</span>
                          <button
                            className={`hud-btn ${config.cloud_fallback_enabled ? 'is-active' : ''}`}
                            onClick={() => void novaBridge.invoke('toggle_cloud_fallback', { enabled: !config.cloud_fallback_enabled })}
                          >
                            {config.cloud_fallback_enabled ? 'ENABLED' : 'LOCAL ONLY (OFF)'}
                          </button>
                        </div>

                        <div style={{ display: 'flex', gap: 8 }}>
                          <input
                            type="password"
                            value={geminiKey}
                            onChange={(e) => setGeminiKey(e.target.value)}
                            placeholder="Optional Gemini API Key (saved DPAPI-encrypted)"
                            style={{ flex: 1, background: '#040a10', color: 'var(--j-ink)', border: '1px solid rgb(var(--j-accent-rgb)/0.25)', borderRadius: 7, padding: '7px 10px' }}
                          />
                          <button
                            className="hud-btn is-active"
                            onClick={() => void saveSettingsPatch({ gemini_api_key: geminiKey }, 'API Key updated')}
                          >
                            Save Key
                          </button>
                        </div>
                      </div>
                    </>
                  )}

                  {settingsTab === 'voice' && (
                    <>
                      <h3 style={{ margin: 0, fontFamily: 'var(--ob-display)', letterSpacing: '0.08em' }}>STONIC EXPRESSIVE LOCAL VOICE ENGINE (PIPER ONNX)</h3>
                      <div className="cyber-apple-card" style={{ padding: 14, display: 'grid', gap: 12 }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <span>Spoken Replies</span>
                          <button
                            className={`hud-btn ${voiceOn ? 'is-active' : ''}`}
                            onClick={() => {
                              const next = !voiceOn
                              setVoiceOn(next)
                              void saveSettingsPatch({ voice_enabled: next }, `Voice ${next ? 'ON' : 'OFF'}`)
                            }}
                          >
                            {voiceOn ? 'ON' : 'MUTED'}
                          </button>
                        </div>
                        <div style={{ fontSize: 12, color: 'var(--j-dim)' }}>
                          Test Stonic local emotion prosody contours (`[warm]`, `[excited]`, `[empathetic]`, `[humorous]`, `[serious]`, `[calm]`):
                        </div>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                          {[
                            { tag: 'warm', sample: '[warm] Hey there! Good to have you right here with me.' },
                            { tag: 'excited', sample: '[excited] Everything compiled cleanly and local Ollama is online!' },
                            { tag: 'empathetic', sample: '[empathetic] I hear you. Take a breath, we will sort this out together.' },
                            { tag: 'humorous', sample: '[humorous] Plot twist, I actually remembered that better than you expected!' },
                            { tag: 'serious', sample: '[serious] Note: Safety firewall blocked an unsafe system path.' },
                            { tag: 'calm', sample: '[calm] Easy and steady. Let us focus on one step at a time.' },
                          ].map((p) => (
                            <button
                              key={p.tag}
                              className="hud-btn"
                              onClick={() => void novaBridge.invoke('test_expressive_voice', { text: p.sample })}
                            >
                              <Volume2 size={12} /> Test [{p.tag}]
                            </button>
                          ))}
                        </div>
                      </div>
                    </>
                  )}

                  {settingsTab === 'listening' && (
                    <div className="cyber-apple-card" style={{ padding: 14, display: 'grid', gap: 12 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span>Always-On Wake Word (&quot;Hey Nova&quot;)</span>
                        <button
                          className={`hud-btn ${wakeOn ? 'is-active' : ''}`}
                          onClick={() => {
                            const next = !wakeOn
                            setWakeOn(next)
                            void saveSettingsPatch({ wake_word_enabled: next }, `Wake word ${next ? 'ON' : 'OFF'}`)
                          }}
                        >
                          {wakeOn ? 'ENABLED' : 'DISABLED'}
                        </button>
                      </div>
                      <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 11.5, color: 'var(--j-text)', lineHeight: 1.7 }}>
                        <div>• Ctrl + Alt + Space — Toggle Voice Command</div>
                        <div>• Ctrl + Alt + D — Smart Dictate anywhere</div>
                        <div>• Ctrl + Alt + W — AI Write / Draft</div>
                        <div>• Physical Esc — Hardware Automation Kill-Switch</div>
                      </div>
                    </div>
                  )}

                  {settingsTab === 'theme' && (
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                      {THEME_PRESETS.map((th) => (
                        <button
                          key={th.id}
                          className={`ob-choice ${config.cockpit_theme === th.id ? 'is-on' : ''}`}
                          style={{ padding: 14, borderRadius: 12, justifyContent: 'space-between' }}
                          onClick={() => {
                            sfx.playClick()
                            void novaBridge.invoke('set_theme', { theme: th.id })
                          }}
                        >
                          <div>
                            <div style={{ fontWeight: 700, fontSize: 14 }}>{th.name}</div>
                            <div style={{ fontSize: 11.5, color: 'var(--j-dim)', marginTop: 3 }}>{th.desc}</div>
                          </div>
                          <div style={{ display: 'flex', gap: 5 }}>
                            {th.swatches.map((hex) => (
                              <span key={hex} style={{ width: 14, height: 14, borderRadius: '50%', background: hex, border: '1px solid rgba(255,255,255,0.28)' }} />
                            ))}
                          </div>
                        </button>
                      ))}
                    </div>
                  )}

                  {settingsTab === 'language' && (
                    <div className="cyber-apple-card" style={{ padding: 16, display: 'grid', gap: 10 }}>
                      <span>Active Recognition & Reply Language</span>
                      <select
                        value={language}
                        onChange={(e) => {
                          setLanguage(e.target.value)
                          void saveSettingsPatch({ language: e.target.value }, `Language -> ${e.target.value}`)
                        }}
                        style={{ background: '#040a10', color: 'var(--j-ink)', border: '1px solid rgb(var(--j-accent-rgb)/0.3)', borderRadius: 7, padding: '8px 10px' }}
                      >
                        <option value="auto">Auto-Detect (Any Language)</option>
                        <option value="en">English</option>
                        <option value="hi">Hindi / Hinglish</option>
                        <option value="es">Spanish</option>
                        <option value="fr">French</option>
                        <option value="de">German</option>
                        <option value="ja">Japanese</option>
                      </select>
                    </div>
                  )}

                  {settingsTab === 'system' && (
                    <div className="cyber-apple-card" style={{ padding: 16, display: 'grid', gap: 10 }}>
                      <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 12, color: 'var(--j-text)' }}>
                        <div>CPU: {telemetry.cpu_label} · RAM: {telemetry.ram_gb} GB</div>
                        <div>Voice Runtime: Local Piper ONNX + Silero VAD + Smart Turn v3.2</div>
                        <div>Primary Brain: Ollama ({config.llm_model}) · Cloud Fallback: {config.cloud_fallback_enabled ? 'ON' : 'OFF'}</div>
                      </div>
                      <button
                        className="hud-btn"
                        style={{ width: 'fit-content' }}
                        onClick={() => {
                          onClose()
                          onOpenFirstContact()
                        }}
                      >
                        Re-run First Contact Onboarding
                      </button>
                    </div>
                  )}

                  {settingsTab === 'profile' && (
                    <div className="cyber-apple-card" style={{ padding: 16, display: 'grid', gap: 12 }}>
                      <label style={{ display: 'grid', gap: 4, fontSize: 12 }}>
                        <span>Operator Name</span>
                        <input value={operatorName} onChange={(e) => setOperatorName(e.target.value)} className="ob-line" style={{ marginTop: 0 }} />
                      </label>
                      <label style={{ display: 'grid', gap: 4, fontSize: 12 }}>
                        <span>Assistant Name</span>
                        <input value={assistantName} onChange={(e) => setAssistantName(e.target.value)} className="ob-line" style={{ marginTop: 0 }} />
                      </label>
                      <button
                        className="hud-btn is-active"
                        style={{ width: 'fit-content' }}
                        onClick={() => void saveSettingsPatch({ operator_name: operatorName, assistant_name: assistantName }, 'Profile saved')}
                      >
                        <Save size={12} /> Save Profile
                      </button>
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  )
}
