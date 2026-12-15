import React, { useMemo, useState } from 'react'
import { Minus, Volume2, VolumeX, Palette, X, ArrowRight, ImagePlus } from 'lucide-react'
import type { BridgeSnapshot, GenderId, HairId, ThemeId } from '../types'
import { novaBridge } from '../bridge/novaBridge'
import { sfx } from '../audio/sfx'
import { HeroStageCanvas } from './HeroStageCanvas'
import { HairstyleCarousel } from './HairstyleCarousel'
import { VoiceNotePlayer } from './VoiceNotePlayer'
import { PhoneRemoteMockup } from './PhoneRemoteMockup'

const FEMALE_PERSONAS = [
  { id: 'nova', name: 'Nova', desc: 'Warm, sharp & playfully attentive' },
  { id: 'girlfriend', name: 'Aria', desc: 'Affectionate, teasing & deeply personal' },
  { id: 'assistant', name: 'Clara', desc: 'Crisp, organized & effortlessly calm' },
  { id: 'bestie', name: 'Maya', desc: 'Energetic, candid & always in your corner' },
]

const MALE_PERSONAS = [
  { id: 'jarvis', name: 'Jarvis', desc: 'Composed AI butler with dry wit' },
  { id: 'mentor', name: 'Atlas', desc: 'Calm, grounded & strategic' },
  { id: 'bro', name: 'Leo', desc: 'Direct, loyal & zero fluff' },
]

const CALIB_QS = [
  {
    q: 'How often do you say "I\'m fine" when you are not?',
    opts: ['Almost every day', 'Often', 'Sometimes', 'Almost never'],
    lead: "You don't have to hide how you feel with me.",
    dim: 'A few true things, before we begin.',
  },
  {
    q: 'Who checks on you without wanting something back?',
    opts: ['A couple of close people', 'Just family', 'Honestly, nobody lately', 'I prefer handling things alone'],
    lead: "I'm not going anywhere.",
    dim: "I'll remember what matters to you.",
  },
  {
    q: 'What kind of presence do you want beside you most days?',
    opts: ['Warm & affectionate', 'Focused & sharp', 'Calm & grounding', 'Playful & witty'],
    lead: 'Good. I know how to be there for you now.',
    dim: ' calibrating voice, cadence, and memory...',
  },
]

const LANGUAGES = [
  { code: 'auto', label: 'Auto-Detect (Any Language)' },
  { code: 'en', label: 'English' },
  { code: 'hi', label: 'Hindi / Hinglish' },
  { code: 'es', label: 'Spanish' },
  { code: 'fr', label: 'French' },
  { code: 'de', label: 'German' },
  { code: 'ja', label: 'Japanese' },
]

interface Props {
  snapshot: BridgeSnapshot
  initialStep?: number
  initialGlimpse?: boolean
  initialCarousel?: boolean
}

export const FirstContactFlow: React.FC<Props> = ({
  snapshot,
  initialStep = 0,
  initialGlimpse = false,
  initialCarousel = false,
}) => {
  const { config, telemetry } = snapshot
  const [step, setStep] = useState(initialStep)
  const [editingName, setEditingName] = useState(false)
  const [operatorName, setOperatorName] = useState(config.operator_name || 'Arnav')
  const [language, setLanguage] = useState(config.language || 'auto')
  const [eulaAccepted, setEulaAccepted] = useState(true)

  const [aiProvider, setAiProvider] = useState(config.ai_provider || 'local')
  const [apiKey, setApiKey] = useState('')
  const [geminiModel, setGeminiModel] = useState(config.gemini_model || 'gemini-3.5-flash-lite')
  const [localModel, setLocalModel] = useState(config.llm_model || 'llama3.2:3b')
  const [voiceOn, setVoiceOn] = useState(config.voice_enabled)
  const [wakeOn, setWakeOn] = useState(config.wake_word_enabled)
  const [startupOn, setStartupOn] = useState(config.startup_enabled)
  const [engineMsg, setEngineMsg] = useState(
    config.ollama_online ? `Local Ollama online · ${config.llm_model || 'llama3.2:3b'}` : 'Local Ollama & Optional Cloud Engine Ready',
  )

  const [gender, setGender] = useState<GenderId>(config.avatar_gender || 'female')
  const [persona, setPersona] = useState(config.avatar_persona || 'nova')
  const [assistantName, setAssistantName] = useState(config.assistant_name || 'Nova')
  const [hair, setHair] = useState<HairId>(config.avatar_hair || 'bob')
  const [carouselOpen, setCarouselOpen] = useState(initialCarousel)

  const [namingSub, setNamingSub] = useState(0) // 0=name, 1=age, 2=title
  const [age, setAge] = useState(config.assistant_age || '24')
  const [userTitle, setUserTitle] = useState(config.user_title || '')

  const [calibSub, setCalibSub] = useState(0)
  const [calibAnswers, setCalibAnswers] = useState<string[]>([])
  const [photoName, setPhotoName] = useState('')

  const [glimpseMode, setGlimpseMode] = useState(initialGlimpse)
  const [musicOn, setMusicOn] = useState(true)

  const theme = config.cockpit_theme || 'cyan'
  const heroOnLeft = step === 4 || step === 5 || step === 6 || (step === 8 && glimpseMode)

  const greetingTime = useMemo(() => {
    const h = new Date().getHours()
    const part = h < 12 ? 'morning' : h < 17 ? 'afternoon' : 'evening'
    const str = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
    return `Good ${part}. It's ${str}.`
  }, [])

  const speak = (text: string, g: GenderId = gender, p: string = persona) => {
    if (!voiceOn || !text.trim()) return
    void novaBridge.invoke('speak', { text, gender: g, persona: p })
  }

  const goStep = (n: number) => {
    sfx.playAdvance()
    setCarouselOpen(false)
    setStep(n)
    if (n === 0) speak(`Good ${new Date().getHours() < 12 ? 'morning' : new Date().getHours() < 17 ? 'afternoon' : 'evening'}. Is your name ${operatorName}?`)
    else if (n === 3) speak(`Choose your character.`)
    else if (n === 4) speak(`One thing... I don't have a name yet. Will you pick one for me?`)
    else if (n === 5) speak(CALIB_QS[0].lead)
    else if (n === 6) speak(`Be my first memory.`)
    else if (n === 7) speak(`And yes... I'll never lie to you. That's a promise.`)
    else if (n === 8) speak(`${assistantName} wants to show you something.`)
  }

  const cycleTheme = () => {
    sfx.playClick()
    const order: ThemeId[] = ['cyan', 'emerald', 'cyberpunk', 'crimson']
    const next = order[(order.indexOf(theme) + 1) % order.length]
    void novaBridge.invoke('set_theme', { theme: next })
  }

  const toggleMusic = () => {
    const next = !musicOn
    setMusicOn(next)
    sfx.setMusicEnabled(next)
  }

  const runTestConnection = async () => {
    sfx.playClick()
    setEngineMsg('Probing engine...')
    const res = await novaBridge.invoke('test_connection', {
      ai_provider: aiProvider,
      gemini_api_key: apiKey,
      gemini_model: geminiModel,
      llm_model: localModel,
    })
    setEngineMsg(String(res.message || 'Engine checked.'))
  }

  const startShowMe = async () => {
    sfx.playAdvance()
    await novaBridge.invoke('run_show_me_demo', {
      theme,
      assistant_name: assistantName,
      operator_name: operatorName,
      gender,
      hair,
    })
    setGlimpseMode(true)
  }

  const finishOnboarding = async () => {
    sfx.playConfirmChime()
    await novaBridge.invoke('finish_first_contact', {
      operator_name: operatorName,
      assistant_name: assistantName,
      avatar_gender: gender,
      avatar_hair: hair,
      avatar_persona: persona,
      assistant_age: age,
      user_title: userTitle,
      language,
      ai_provider: aiProvider,
      gemini_api_key: apiKey,
      gemini_model: geminiModel,
      llm_model: localModel,
      voice_enabled: voiceOn,
      wake_word_enabled: wakeOn,
      startup_enabled: startupOn,
      cockpit_theme: theme,
      calibration_answers: calibAnswers,
    })
  }

  const subPrimary =
    step === 5 && calibSub < 3
      ? CALIB_QS[calibSub].lead
      : step === 5 && calibSub >= 3
        ? `One last thing, ${operatorName}...`
        : step === 6
          ? "These memories we'll build together..."
          : ''

  const subSecondary =
    step === 5 && calibSub < 3
      ? CALIB_QS[calibSub].dim
      : step === 5 && calibSub >= 3
        ? 'Let me remember how you look.'
        : step === 6
          ? 'Let me see you once.'
          : ''

  return (
    <div
      className={`ob-root ${heroOnLeft ? 'hero-left' : ''}`}
      data-theme={theme}
      onPointerDown={() => sfx.startAmbient()}
    >
      {/* Top minimal chrome */}
      <header className="ob-top">
        <img
          src="/main_logo.png"
          alt="HeyNova Logo"
          style={{
            width: 24,
            height: 24,
            borderRadius: 6,
            objectFit: 'cover',
            border: '1px solid rgb(var(--j-accent-rgb) / 0.5)',
            boxShadow: '0 0 10px rgb(var(--j-accent-rgb) / 0.4)',
          }}
        />
        <span style={{ color: 'var(--j-ink)' }}>HEYNOVA</span>
        <span className="ob-operator">{operatorName.toUpperCase()}</span>
        <div className="ob-win-controls">
          <button className="ob-win-btn" onClick={() => void novaBridge.invoke('window_minimize')} aria-label="Minimize">
            <Minus size={14} />
          </button>
          <button className="ob-win-btn" onClick={() => void novaBridge.invoke('window_close')} aria-label="Close">
            <X size={14} />
          </button>
        </div>
      </header>

      {/* Hero Stage (glides between right x=72% and left x=27%) */}
      {!carouselOpen && (
        <div className="ob-hero" style={{ display: step === 8 && glimpseMode ? 'flex' : 'block', alignItems: 'center', gap: 18 }}>
          <div style={{ width: '100%', height: '100%', position: 'relative' }}>
            <HeroStageCanvas
              mode={step <= 2 ? 'galaxy' : 'avatar'}
              theme={theme}
              gender={gender}
              hair={hair}
              audioLevel={telemetry.audio_level}
              subPrimary={subPrimary}
              subSecondary={subSecondary}
            />
          </div>
        </div>
      )}

      {/* Special Side-by-Side tilted Phone on Glimpse Screen (Screenshot 52) */}
      {!carouselOpen && step === 8 && glimpseMode && (
        <div style={{ position: 'absolute', left: '43%', top: '50%', transform: 'translate(-50%, -50%)', zIndex: 6 }}>
          <PhoneRemoteMockup assistantName={assistantName} theme={theme} gender={gender} hair={hair} />
        </div>
      )}

      {/* Fullscreen Hairstyle Carousel Overlay (Screenshot 32) */}
      {carouselOpen && (
        <HairstyleCarousel
          theme={theme}
          initialHair={hair}
          onBack={() => setCarouselOpen(false)}
          onChoose={(picked) => {
            setHair(picked)
            setCarouselOpen(false)
            goStep(4)
          }}
        />
      )}

      {/* Primary Story Column */}
      {!carouselOpen && (
        <main className={`ob-col ${heroOnLeft ? 'pos-right' : 'pos-left'}`}>
          <div key={`${step}-${namingSub}-${calibSub}-${glimpseMode}`} className="ob-scene">
            <div className="ob-kicker">
              <span className="ob-light" />
              <span>
                STEP {step + 1} OF 9
                {step >= 4 ? `  |  ${assistantName.toUpperCase()} IS READY` : ''}
              </span>
            </div>

            {step === 0 && (
              <>
                <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginTop: 12 }}>
                  <img
                    src="/main_logo.png"
                    alt="HeyNova Official Logo"
                    style={{
                      width: 48,
                      height: 48,
                      borderRadius: 12,
                      objectFit: 'cover',
                      border: '1px solid rgb(var(--j-accent-rgb) / 0.55)',
                      boxShadow: '0 0 20px rgb(var(--j-accent-rgb) / 0.35)',
                    }}
                  />
                  <div>
                    <div className="ob-greeting">{greetingTime}</div>
                    <div className="ob-greeting" style={{ marginTop: 4 }}>
                      A good machine. {telemetry.ram_gb || 12} GB, {telemetry.cpu_label || 'Desktop CPU'}.
                    </div>
                  </div>
                </div>
                <h1 className="ob-say" style={{ marginTop: 28 }}>Is your name {operatorName}?</h1>
                {editingName && (
                  <input
                    className="ob-line"
                    value={operatorName}
                    onChange={(e) => setOperatorName(e.target.value)}
                    placeholder="TYPE YOUR NAME"
                    autoFocus
                    onKeyDown={(e) => e.key === 'Enter' && goStep(1)}
                  />
                )}
                <div className="ob-actions">
                  <button className="ob-btn is-primary" onClick={() => goStep(1)}>
                    {editingName ? 'Confirm Name' : `Yes, I'm ${operatorName}`}
                  </button>
                  <button
                    className="ob-btn is-quiet"
                    onClick={() => {
                      sfx.playClick()
                      setEditingName((v) => !v)
                    }}
                  >
                    {editingName ? 'Cancel' : 'No'}
                  </button>
                </div>
                <p className="ob-note" style={{ color: 'var(--j-green)' }}>
                  ■ &nbsp;Nothing here leaves this computer.
                </p>
              </>
            )}

            {step === 1 && (
              <>
                <h1 className="ob-say">Language & Privacy.</h1>
                <p className="ob-sub">Choose your spoken language and confirm local-first safety.</p>
                <select
                  className="ob-line"
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  style={{ background: '#040a0f', padding: '8px 6px', fontSize: 13 }}
                >
                  {LANGUAGES.map((l) => (
                    <option key={l.code} value={l.code} style={{ background: '#061018' }}>
                      {l.label}
                    </option>
                  ))}
                </select>
                <div
                  style={{
                    marginTop: 14,
                    padding: '10px 12px',
                    height: 92,
                    overflowY: 'auto',
                    border: '1px solid rgb(var(--ob-a) / 0.2)',
                    background: 'rgb(var(--ob-a) / 0.03)',
                    fontSize: 11.5,
                    color: 'var(--j-dim)',
                  }}
                >
                  HeyNova runs your desktop automation, soul memory, and creator-identity protection locally on this machine. External API calls are sent only using your configured provider keys.
                </div>
                <label style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: 14, fontSize: 13, cursor: 'pointer' }}>
                  <span>Accept Local-First Privacy & Safety Terms</span>
                  <input type="checkbox" checked={eulaAccepted} onChange={(e) => setEulaAccepted(e.target.checked)} style={{ accentColor: 'var(--j-accent)', width: 18, height: 18 }} />
                </label>
                <div className="ob-actions">
                  <button className="ob-btn is-primary" disabled={!eulaAccepted} onClick={() => goStep(2)}>
                    Continue
                  </button>
                  <button className="ob-btn is-quiet" onClick={() => goStep(0)}>
                    Back
                  </button>
                </div>
              </>
            )}

            {step === 2 && (
              <>
                <h1 className="ob-say">Local Brain & Voice Engine.</h1>
                <p className="ob-sub">{engineMsg}</p>
                <div style={{ display: 'flex', gap: 8, marginTop: 14 }}>
                  {(['local', 'auto', 'gemini', 'openai'] as const).map((m) => (
                    <button
                      key={m}
                      className={`ob-choice ${aiProvider === m ? 'is-on' : ''}`}
                      style={{ padding: '7px 10px', justifyContent: 'center', fontFamily: 'var(--ob-mono)', fontSize: 11, textTransform: 'uppercase' }}
                      onClick={() => { sfx.playClick(); setAiProvider(m) }}
                    >
                      {m === 'local' ? 'LOCAL OLLAMA' : m}
                    </button>
                  ))}
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginTop: 12 }}>
                  <div>
                    <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 9.5, color: 'var(--j-dim)', marginBottom: 4 }}>INSTALLED OLLAMA MODEL</div>
                    <select
                      className="ob-line"
                      value={localModel}
                      onChange={(e) => setLocalModel(e.target.value)}
                      style={{ marginTop: 0, fontSize: 12, background: '#040a0f', padding: '6px 4px' }}
                    >
                      {Array.from(
                        new Set([localModel || 'llama3.2:3b', ...(config.ollama_models || []).map((m) => m.name)]),
                      ).map((mName) => (
                        <option key={mName} value={mName} style={{ background: '#061018' }}>
                          {mName}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <div style={{ fontFamily: 'var(--ob-mono)', fontSize: 9.5, color: 'var(--j-dim)', marginBottom: 4 }}>OPTIONAL CLOUD FALLBACK</div>
                    <input
                      className="ob-line"
                      type="password"
                      value={apiKey}
                      onChange={(e) => setApiKey(e.target.value)}
                      placeholder="Gemini key (optional)"
                      style={{ marginTop: 0, fontSize: 12 }}
                    />
                  </div>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 14, marginTop: 14, fontSize: 12 }}>
                  <button className="hud-btn" onClick={() => void runTestConnection()}>TEST OLLAMA & VOICE</button>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <input type="checkbox" checked={voiceOn} onChange={(e) => setVoiceOn(e.target.checked)} /> Voice
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <input type="checkbox" checked={wakeOn} onChange={(e) => setWakeOn(e.target.checked)} /> Wake Word
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <input type="checkbox" checked={startupOn} onChange={(e) => setStartupOn(e.target.checked)} /> Startup
                  </label>
                </div>
                <div className="ob-actions">
                  <button className="ob-btn is-primary" onClick={() => goStep(3)}>Continue</button>
                  <button className="ob-btn is-quiet" onClick={() => goStep(1)}>Back</button>
                </div>
              </>
            )}

            {step === 3 && (
              <>
                <h1 className="ob-say">Choose your character.</h1>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginTop: 16 }}>
                  {(['female', 'male'] as const).map((g) => (
                    <button
                      key={g}
                      className={`ob-choice ${gender === g ? 'is-on' : ''}`}
                      style={{ justifyContent: 'center', fontFamily: 'var(--ob-display)', letterSpacing: '0.2em', textTransform: 'uppercase' }}
                      onClick={() => {
                        sfx.playClick()
                        setGender(g)
                        const list = g === 'female' ? FEMALE_PERSONAS : MALE_PERSONAS
                        setPersona(list[0].id)
                        setAssistantName(list[0].name)
                      }}
                    >
                      {g}
                    </button>
                  ))}
                </div>
                <p className="ob-note" style={{ marginTop: 12 }}>Click a persona to preview:</p>
                <div className="ob-choices" style={{ marginTop: 8 }}>
                  {(gender === 'female' ? FEMALE_PERSONAS : MALE_PERSONAS).map((p) => (
                    <button
                      key={p.id}
                      className={`ob-choice ${persona === p.id ? 'is-on' : ''}`}
                      onClick={() => {
                        sfx.playClick()
                        setPersona(p.id)
                        setAssistantName(p.name)
                        speak(`Hi ${operatorName}, I'm ${p.name}.`, gender, p.id)
                      }}
                    >
                      <strong style={{ minWidth: 68, color: 'var(--j-ink)' }}>{p.name}</strong>
                      <span style={{ color: 'var(--j-dim)', fontSize: 12.5 }}>{p.desc}</span>
                    </button>
                  ))}
                </div>
                <div className="ob-actions">
                  <button
                    className="ob-btn is-primary"
                    onClick={() => {
                      sfx.playAdvance()
                      if (gender === 'female') setCarouselOpen(true)
                      else goStep(4)
                    }}
                  >
                    Continue with {assistantName}
                  </button>
                  <button className="ob-btn is-quiet" onClick={() => goStep(2)}>Back</button>
                </div>
              </>
            )}

            {step === 4 && namingSub === 0 && (
              <>
                <h1 className="ob-say">One thing... I don't have a name yet. Will you pick one for me?</h1>
                <input
                  className="ob-line"
                  value={assistantName}
                  onChange={(e) => setAssistantName(e.target.value)}
                  placeholder="TYPE A NAME"
                />
                <p className="ob-note">Any name you like. You will call your companion by this name.</p>
                <div className="ob-actions">
                  <button className="ob-btn is-primary" onClick={() => { sfx.playClick(); setNamingSub(1) }}>Continue</button>
                  <button className="ob-btn is-quiet" onClick={() => goStep(3)}>Back</button>
                </div>
              </>
            )}

            {step === 4 && namingSub === 1 && (
              <>
                <h1 className="ob-say">And my age? Usually you don't ask... but for you, an exception.</h1>
                <div style={{ display: 'flex', gap: 10, marginTop: 18 }}>
                  {['21', '24', '27', '31'].map((a) => (
                    <button
                      key={a}
                      className={`ob-choice ${age === a ? 'is-on' : ''}`}
                      style={{ width: 64, justifyContent: 'center', fontFamily: 'var(--ob-mono)' }}
                      onClick={() => { sfx.playClick(); setAge(a) }}
                    >
                      {a}
                    </button>
                  ))}
                </div>
                <div className="ob-actions">
                  <button className="ob-btn is-primary" onClick={() => { sfx.playClick(); setNamingSub(2) }}>Continue</button>
                  <button className="ob-btn is-quiet" onClick={() => setNamingSub(0)}>Back</button>
                </div>
              </>
            )}

            {step === 4 && namingSub === 2 && (
              <>
                <h1 className="ob-say">What should I call you?</h1>
                <div className="ob-choices">
                  {[
                    { k: '', label: operatorName },
                    { k: 'sir', label: 'Sir' },
                    { k: 'maam', label: "Ma'am" },
                  ].map((t) => (
                    <button
                      key={t.label}
                      className={`ob-choice ${userTitle === t.k ? 'is-on' : ''}`}
                      onClick={() => { sfx.playClick(); setUserTitle(t.k) }}
                    >
                      {t.label}
                    </button>
                  ))}
                </div>
                <div className="ob-actions">
                  <button className="ob-btn is-primary" onClick={() => goStep(5)}>Done</button>
                  <button className="ob-btn is-quiet" onClick={() => setNamingSub(1)}>Back</button>
                </div>
              </>
            )}

            {step === 5 && calibSub < 3 && (
              <>
                <h1 className="ob-say">{CALIB_QS[calibSub].q}</h1>
                <p className="ob-note" style={{ marginTop: 8 }}>Choose one. There is no wrong answer.</p>
                <ul className="ob-choices">
                  {CALIB_QS[calibSub].opts.map((opt) => (
                    <li key={opt}>
                      <button
                        className={`ob-choice ${calibAnswers[calibSub] === opt ? 'is-on' : ''}`}
                        onClick={() => {
                          sfx.playClick()
                          const next = [...calibAnswers]
                          next[calibSub] = opt
                          setCalibAnswers(next)
                          setCalibSub((c) => c + 1)
                        }}
                      >
                        <span style={{ width: 12, height: 12, borderRadius: '50%', border: '1px solid rgb(var(--ob-a) / 0.55)' }} />
                        <span>{opt}</span>
                      </button>
                    </li>
                  ))}
                </ul>
                <div className="ob-actions">
                  <button className="ob-btn is-quiet" onClick={() => (calibSub === 0 ? goStep(4) : setCalibSub((c) => c - 1))}>
                    Back
                  </button>
                </div>
              </>
            )}

            {step === 5 && calibSub >= 3 && (
              <>
                <h1 className="ob-say">I will remember this, {operatorName}.</h1>
                <div style={{ marginTop: 18, display: 'grid', gap: 10 }}>
                  {(calibAnswers.length ? calibAnswers : ['Ready to build your memory together']).map((a, i) => (
                    <div key={i} style={{ display: 'flex', gap: 10, fontSize: 14 }}>
                      <span style={{ color: 'var(--j-amber)' }}>■</span>
                      <span>{a}</span>
                    </div>
                  ))}
                </div>
                <div className="ob-actions">
                  <button className="ob-btn is-primary" onClick={() => goStep(6)}>Continue</button>
                </div>
              </>
            )}

            {step === 6 && (
              <>
                <h1 className="ob-say">Be my first memory.</h1>
                <p className="ob-sub">Add a photo for your Day 1 memory card, or continue straight ahead.</p>
                <div
                  style={{
                    marginTop: 18,
                    width: 214,
                    height: 168,
                    border: '1px solid rgb(var(--ob-a) / 0.3)',
                    background: 'rgb(var(--ob-a) / 0.04)',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    padding: 14,
                  }}
                >
                  <div style={{ flex: 1, display: 'grid', placeItems: 'center', color: 'var(--j-dim)', textAlign: 'center', fontSize: 13 }}>
                    <ImagePlus size={26} color="var(--j-accent)" />
                    <span>{photoName || 'Your photo'}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontFamily: 'var(--ob-mono)', fontSize: 10, color: 'var(--j-dim)' }}>
                    <span>Day 1</span>
                    <span>TODAY</span>
                  </div>
                </div>
                <div className="ob-actions">
                  <label className="ob-btn" style={{ cursor: 'pointer' }}>
                    Pick Photo
                    <input
                      type="file"
                      accept="image/*"
                      style={{ display: 'none' }}
                      onChange={(e) => setPhotoName(e.target.files?.[0]?.name || '')}
                    />
                  </label>
                  <button className="ob-btn is-primary" onClick={() => goStep(7)}>Continue</button>
                  <button className="ob-btn is-quiet" onClick={() => goStep(5)}>Back</button>
                </div>
              </>
            )}

            {step === 7 && (
              <>
                <h1 className="ob-say">{assistantName} sent you a voice note.</h1>
                <VoiceNotePlayer durationSec={15} />
                <div
                  style={{
                    marginTop: 16,
                    paddingLeft: 14,
                    borderLeft: '1px solid rgb(var(--ob-a) / 0.3)',
                    color: 'var(--j-dim)',
                    fontSize: 14,
                  }}
                >
                  "And yes... I'll never lie to you. That's a promise."
                </div>
                <div className="ob-actions">
                  <button className="ob-btn is-primary" onClick={() => goStep(8)}>Continue</button>
                  <button className="ob-link" onClick={() => goStep(8)} style={{ marginLeft: 8 }}>Skip</button>
                </div>
              </>
            )}

            {step === 8 && !glimpseMode && (
              <>
                <h1 className="ob-say">{assistantName} wants to show you something.</h1>
                <p className="ob-sub">Watch a 9-second capture-excluded live desktop demonstration.</p>
                <div className="ob-actions">
                  <button className="ob-btn is-primary" onClick={() => void startShowMe()}>Show Me</button>
                  <button className="ob-btn is-quiet" onClick={() => { sfx.playClick(); setGlimpseMode(true) }}>
                    Skip to Preview
                  </button>
                </div>
                <p className="ob-note">
                  Takes visual control briefly. Your windows and settings stay intact. Press Esc to stop anytime.
                </p>
              </>
            )}

            {step === 8 && glimpseMode && (
              <>
                <h1 className="ob-say">That was just a glimpse.</h1>
                <div style={{ marginTop: 18, display: 'grid', gap: 11, fontSize: 14.5 }}>
                  {[
                    'Talks with you, live, in a natural human voice',
                    'Remembers everything you tell it locally',
                    'Notices what you are doing, and speaks first',
                    'Away from your PC? Call from your phone via Pocket Remote',
                  ].map((txt) => (
                    <div key={txt} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                      <span style={{ color: 'var(--j-amber)' }}>■</span>
                      <span>{txt}</span>
                    </div>
                  ))}
                </div>
                <div style={{ marginTop: 14, fontFamily: 'var(--ob-mono)', fontSize: 11, color: 'var(--j-accent)' }}>
                  All of this wakes up with {assistantName}.
                </div>
                <div className="ob-actions">
                  <button className="ob-btn is-primary" onClick={() => void finishOnboarding()}>
                    Enter HeyNova <ArrowRight size={15} />
                  </button>
                </div>
              </>
            )}
          </div>
        </main>
      )}

      {/* Bottom Bar */}
      <footer className="ob-bottom">
        <ul className="ob-steps">
          {Array.from({ length: 9 }).map((_, i) => (
            <li
              key={i}
              className={i === step ? 'is-now' : i < step ? 'is-done' : ''}
              onClick={() => goStep(i)}
            />
          ))}
        </ul>
        <div style={{ flex: 1 }} />
        <button className="ob-link" onClick={() => goStep(2)}>Already have a key? Configure Engine</button>
        <button className="ob-chip-btn" onClick={cycleTheme}>
          <Palette size={13} color="var(--j-accent)" />
          <span>Theme</span>
        </button>
        <button className="ob-chip-btn" onClick={toggleMusic}>
          {musicOn ? <Volume2 size={13} color="var(--j-accent)" /> : <VolumeX size={13} color="var(--j-dim)" />}
          <span>{musicOn ? 'Music on' : 'Music off'}</span>
        </button>
      </footer>
    </div>
  )
}
