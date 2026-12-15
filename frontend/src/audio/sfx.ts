/**
 * Authentic Stonic AI Audio SFX + Onboarding Ambience player
 * backed by Stonic's extracted .wav / .mp3 assets in `/audio/` & `/onboarding/music/`,
 * with automatic Web Audio fallback if playback is unavailable.
 */
class SciFiSoundEngine {
  private ctx: AudioContext | null = null
  private masterGain: GainNode | null = null
  private droneOscs: OscillatorNode[] = []
  private bgmAudio: HTMLAudioElement | null = null
  private musicEnabled = true
  private started = false

  private ensureContext(): AudioContext | null {
    try {
      if (!this.ctx) {
        const AC =
          window.AudioContext ||
          (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
        this.ctx = new AC()
        this.masterGain = this.ctx.createGain()
        this.masterGain.gain.value = 0.24
        this.masterGain.connect(this.ctx.destination)
      }
      if (this.ctx.state === 'suspended') {
        void this.ctx.resume()
      }
      return this.ctx
    } catch {
      return null
    }
  }

  private playWav(path: string, volume = 0.28): boolean {
    try {
      const a = new Audio(path)
      a.volume = volume
      void a.play()
      return true
    } catch {
      return false
    }
  }

  public startAmbient(): void {
    if (!this.musicEnabled || this.started) return
    this.started = true
    try {
      const a = new Audio('./onboarding/music/onboarding-score.mp3')
      a.loop = true
      a.volume = 0.14
      void a.play().catch(() => {
        this.startSynthPad()
      })
      this.bgmAudio = a
    } catch {
      this.startSynthPad()
    }
  }

  private startSynthPad(): void {
    const ctx = this.ensureContext()
    if (!ctx || !this.masterGain) return
    try {
      const padGain = ctx.createGain()
      padGain.gain.setValueAtTime(0.001, ctx.currentTime)
      padGain.gain.exponentialRampToValueAtTime(0.1, ctx.currentTime + 1.8)
      const filter = ctx.createBiquadFilter()
      filter.type = 'lowpass'
      filter.frequency.value = 340
      padGain.connect(filter)
      filter.connect(this.masterGain)
      for (const f of [65.41, 98.0, 146.83, 196.0]) {
        const osc = ctx.createOscillator()
        osc.type = 'sine'
        osc.frequency.value = f
        osc.connect(padGain)
        osc.start()
        this.droneOscs.push(osc)
      }
    } catch {
      // ignore
    }
  }

  public stopAmbient(): void {
    if (this.bgmAudio) {
      try {
        this.bgmAudio.pause()
        this.bgmAudio.currentTime = 0
      } catch {
        // ignore
      }
      this.bgmAudio = null
    }
    for (const o of this.droneOscs) {
      try {
        o.stop()
        o.disconnect()
      } catch {
        // ignore
      }
    }
    this.droneOscs = []
    this.started = false
  }

  public setMusicEnabled(enabled: boolean): void {
    this.musicEnabled = enabled
    if (enabled) {
      this.startAmbient()
    } else {
      this.stopAmbient()
    }
  }

  public isMusicEnabled(): boolean {
    return this.musicEnabled
  }

  public playClick(): void {
    if (this.playWav('./audio/04_ui_click.wav', 0.24)) return
    const ctx = this.ensureContext()
    if (!ctx || !this.masterGain) return
    const now = ctx.currentTime
    const osc = ctx.createOscillator()
    const g = ctx.createGain()
    osc.frequency.setValueAtTime(780, now)
    osc.frequency.exponentialRampToValueAtTime(320, now + 0.05)
    g.gain.setValueAtTime(0.12, now)
    g.gain.exponentialRampToValueAtTime(0.001, now + 0.055)
    osc.connect(g)
    g.connect(this.masterGain)
    osc.start(now)
    osc.stop(now + 0.06)
  }

  public playHover(): void {
    this.playWav('./audio/hover.wav', 0.14)
  }

  public playPanelOpen(): void {
    this.playWav('./audio/02_hologram_panel_open.wav', 0.24)
  }

  public playAdvance(): void {
    this.playPanelOpen()
  }

  public playStepChime(): void {
    if (this.playWav('./audio/05_access_granted.wav', 0.24)) return
    this.playClick()
  }

  public playConfirmChime(): void {
    this.playStepChime()
  }

  public playWake(): void {
    this.playWav('./audio/07_voice_ai_listening.wav', 0.26)
  }

  public playNotification(): void {
    this.playWav('./audio/09_notification.wav', 0.24)
  }
}

export const sfx = new SciFiSoundEngine()
