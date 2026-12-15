import type { BridgeSnapshot, ThemeId } from '../types'

declare global {
  interface Window {
    qt?: {
      webChannelTransport?: unknown
    }
    QWebChannel?: new (
      transport: unknown,
      callback: (channel: { objects: Record<string, Record<string, unknown>> }) => void
    ) => void
    heynovaDesktop?: {
      isElectron?: boolean
      windowControl?: (action: string) => Promise<{ ok: boolean }>
    }
  }
}

const DEFAULT_SNAPSHOT: BridgeSnapshot = {
  view: 'first_contact',
  config: {
    setup_completed: false,
    cockpit_theme: 'cyan',
    operator_name: 'Arnav',
    assistant_name: 'Nova',
    avatar_gender: 'female',
    avatar_hair: 'bob',
    avatar_persona: 'nova',
    assistant_age: '24',
    user_title: '',
    language: 'auto',
    ai_provider: 'local',
    gemini_model: 'gemini-3.5-flash-lite',
    llm_model: 'llama3.2:3b',
    num_ctx: 8192,
    cloud_fallback_enabled: false,
    ollama_online: true,
    ollama_models: [{ name: 'llama3.2:3b' }],
    gemini_api_key_set: false,
    voice_enabled: true,
    wake_word_enabled: true,
    startup_enabled: false,
  },
  telemetry: {
    status: 'idle',
    status_label: 'READY',
    audio_level: 0.0,
    voice_emotion: 'neutral',
    voice_backend: 'local-piper-stonic',
    requested_panel: null,
    thinking: false,
    tasks_count: 2,
    memories_count: 1,
    notes_count: 0,
    headlines: [
      'Local-first memory & creator identity protection active',
      'Win32 capture-excluded DesktopShell (WDA_EXCLUDEFROMCAPTURE) online',
      'Voice engine ready — press START AI or say "Hey Nova"',
    ],
    notes: [],
    media: { active: false, title: '', artist: '', lyric: '', progress: 0 },
    active_window: { category: 'desktop', label: 'HeyNova Cockpit' },
    mic_devices: [{ index: null, name: 'System Default Microphone' }],
    mic_level: 0.0,
    ram_gb: 12,
    cpu_label: 'Core i5-7200U',
  },
  stream: [
    {
      id: 'boot-1',
      role: 'HEYNOVA',
      body: 'Desktop Cockpit online. Press START AI, say "Hey Nova", or type an instruction below.',
      timestamp: 'Now',
    },
  ],
}

type Listener = (snap: BridgeSnapshot) => void

class NovaBridgeClient {
  private snap: BridgeSnapshot = structuredClone(DEFAULT_SNAPSHOT)
  private listeners = new Set<Listener>()
  private pyHost: Record<string, (...args: unknown[]) => unknown> | null = null
  private httpBase = ''
  private token = ''
  private ws: WebSocket | null = null

  constructor() {
    const params = new URLSearchParams(window.location.search)
    const apiPort = params.get('api_port')
    const tok = params.get('token')
    const initialView = params.get('view')
    if (initialView === 'cockpit' || initialView === 'first_contact') {
      this.snap.view = initialView
    }
    if (apiPort && tok) {
      this.httpBase = `http://127.0.0.1:${apiPort}`
      this.token = tok
      void this.fetchSnapshot()
      this.connectWebSocket(apiPort, tok)
    }
    this.initQWebChannel()
  }

  private initQWebChannel(): void {
    try {
      if (window.qt?.webChannelTransport && window.QWebChannel) {
        new window.QWebChannel(window.qt.webChannelTransport, (channel) => {
          const host = channel.objects['novaHost']
          if (host) {
            this.pyHost = host as unknown as Record<string, (...args: unknown[]) => unknown>
            if (typeof host.stateUpdated === 'object' && host.stateUpdated !== null) {
              const sig = host.stateUpdated as { connect: (fn: (payload: string) => void) => void }
              sig.connect((jsonStr: string) => {
                try {
                  const next = JSON.parse(jsonStr) as Partial<BridgeSnapshot>
                  this.mergeSnapshot(next)
                } catch {
                  // ignore malformed frame
                }
              })
            }
          }
        })
      }
    } catch {
      // Standalone Vite browser mode
    }
  }

  private connectWebSocket(port: string, tok: string): void {
    try {
      const ws = new WebSocket(`ws://127.0.0.1:${port}/ws?token=${encodeURIComponent(tok)}`)
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(String(ev.data)) as Partial<BridgeSnapshot>
          this.mergeSnapshot(msg)
        } catch {
          // ignore
        }
      }
      ws.onclose = () => {
        setTimeout(() => this.connectWebSocket(port, tok), 1500)
      }
      this.ws = ws
    } catch {
      // ignore
    }
  }

  private async fetchSnapshot(): Promise<void> {
    if (!this.httpBase) return
    try {
      const r = await fetch(`${this.httpBase}/api/state`, {
        headers: { Authorization: `Bearer ${this.token}` },
      })
      if (r.ok) {
        const data = (await r.json()) as Partial<BridgeSnapshot>
        this.mergeSnapshot(data)
      }
    } catch {
      // ignore
    }
  }

  private mergeSnapshot(next: Partial<BridgeSnapshot>): void {
    this.snap = {
      ...this.snap,
      ...next,
      config: { ...this.snap.config, ...(next.config || {}) },
      telemetry: { ...this.snap.telemetry, ...(next.telemetry || {}) },
      stream: next.stream ?? this.snap.stream,
    }
    this.emit()
  }

  private emit(): void {
    const copy = this.snap
    for (const fn of this.listeners) fn(copy)
  }

  public getSnapshot(): BridgeSnapshot {
    return this.snap
  }

  public subscribe(fn: Listener): () => void {
    this.listeners.add(fn)
    fn(this.snap)
    return () => this.listeners.delete(fn)
  }

  public async invoke(action: string, payload: Record<string, unknown> = {}): Promise<Record<string, unknown>> {
    if (
      (action === 'window_minimize' || action === 'window_maximize' || action === 'window_close') &&
      window.heynovaDesktop?.windowControl
    ) {
      return window.heynovaDesktop.windowControl(action)
    }
    // Optimistic local state updates so UI reacts instantly even in standalone dev mode
    if (action === 'set_theme' && typeof payload.theme === 'string') {
      this.snap.config = { ...this.snap.config, cockpit_theme: payload.theme as ThemeId }
      this.emit()
    } else if (action === 'update_config') {
      this.snap.config = { ...this.snap.config, ...(payload as Partial<BridgeSnapshot['config']>) }
      this.emit()
    } else if (action === 'toggle_thinking') {
      this.snap.telemetry = { ...this.snap.telemetry, thinking: Boolean(payload.enabled) }
      this.emit()
    } else if (action === 'submit_command' && typeof payload.text === 'string') {
      const txt = payload.text.trim()
      if (txt) {
        this.snap.stream = [
          ...this.snap.stream,
          {
            id: `u-${Date.now()}`,
            role: 'OPERATOR',
            body: txt,
            timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          },
        ]
        this.emit()
      }
    }

    if (this.pyHost && typeof this.pyHost.invokeAction === 'function') {
      try {
        const res = await Promise.resolve(this.pyHost.invokeAction(action, JSON.stringify(payload)))
        if (typeof res === 'string') return JSON.parse(res) as Record<string, unknown>
      } catch {
        // fallback to HTTP
      }
    }

    if (this.httpBase) {
      try {
        const r = await fetch(`${this.httpBase}/api/action`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${this.token}`,
          },
          body: JSON.stringify({ action, payload }),
        })
        if (r.ok) {
          return (await r.json()) as Record<string, unknown>
        }
      } catch {
        // ignore
      }
    }

    if (action === 'test_connection') {
      return { ok: true, message: 'Engine probe ready (local sandbox mode)' }
    }
    if (action === 'finish_first_contact') {
      this.snap.view = 'cockpit'
      this.snap.config.setup_completed = true
      this.emit()
    }
    return { ok: true }
  }
}

export const novaBridge = new NovaBridgeClient()
