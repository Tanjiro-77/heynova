export type ThemeId = 'cyan' | 'emerald' | 'cyberpunk' | 'crimson'
export type GenderId = 'female' | 'male'
export type HairId = 'straight' | 'bob' | 'wavy'
export type ViewMode = 'first_contact' | 'cockpit'

export interface StreamCard {
  id: string
  role: 'HEYNOVA' | 'OPERATOR' | 'ACTION' | 'VOICE' | 'NOTE'
  title?: string
  body?: string
  toolName?: string
  inputJson?: string
  outputJson?: string
  timestamp: string
  elapsed?: string
}

export interface AgentMember {
  id: string
  name: string
  color: string
  deskIndex: number
  state: 'IDLE' | 'READY' | 'LISTENING' | 'THINKING' | 'SPEAKING' | 'WORKING'
  bubble?: string
}

export interface HeyNovaConfigState {
  setup_completed: boolean
  cockpit_theme: ThemeId
  operator_name: string
  assistant_name: string
  avatar_gender: GenderId
  avatar_hair: HairId
  avatar_persona: string
  assistant_age: string
  user_title: string
  language: string
  ai_provider: string
  gemini_model: string
  llm_model: string
  num_ctx?: number
  cloud_fallback_enabled?: boolean
  ollama_online?: boolean
  ollama_models?: {
    name: string
    size_gb?: number
    parameter_size?: string
    quantization?: string
  }[]
  gemini_api_key_set: boolean
  voice_enabled: boolean
  wake_word_enabled: boolean
  startup_enabled: boolean
  mic_device?: string
}

export interface RuntimeTelemetry {
  status: 'idle' | 'listening' | 'thinking' | 'speaking' | 'acting'
  status_label: string
  audio_level: number
  voice_emotion?: string
  voice_backend?: string
  requested_panel?: string | null
  thinking: boolean
  tasks_count: number
  memories_count: number
  notes_count: number
  headlines: string[]
  notes: { id: number; text: string; created_at?: string }[]
  media: {
    active: boolean
    title: string
    artist: string
    lyric: string
    progress: number
  }
  active_window: {
    category: string
    label: string
  }
  mic_devices: { index: number | null; name: string }[]
  mic_level: number
  ram_gb: number
  cpu_label: string
}

export interface BridgeSnapshot {
  view: ViewMode
  config: HeyNovaConfigState
  telemetry: RuntimeTelemetry
  stream: StreamCard[]
}
