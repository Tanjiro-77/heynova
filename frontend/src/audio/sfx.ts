/**
 * Web Audio API procedural sci-fi ambient pad + tactile UI SFX synthesizer.
 * Zero external audio files required; respects First Contact's Music on/off toggle.
 */
class SciFiSoundEngine {
  private ctx: AudioContext | null = null
  private masterGain: GainNode | null = null
  private droneOscs: OscillatorNode[] = []
  private musicEnabled = true
  private started = false

  private ensureContext(): AudioContext | null {
    try {
      if (!this.ctx) {
        const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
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

  public startAmbient(): void {
    if (!this.musicEnabled || this.started) return
    const ctx = this.ensureContext()
    if (!ctx || !this.masterGain) return
    try {
      this.started = true
      const padGain = ctx.createGain()
      padGain.gain.setValueAtTime(0.001, ctx.currentTime)
      padGain.gain.exponentialRampToValueAtTime(0.11, ctx.currentTime + 1.8)

      const filter = ctx.createBiquadFilter()
      filter.type = 'lowpass'
      filter.frequency.value = 340
      filter.Q.value = 1.6

      padGain.connect(filter)
      filter.connect(this.masterGain)

      // Ethereal C-minor/sus2 warm sci-fi pad harmonic stack
      const freqs = [65.41, 98.0, 146.83, 196.0]
      for (let i = 0; i < freqs.length; i++) {
        const osc = ctx.createOscillator()
        osc.type = i % 2 === 0 ? 'sine' : 'triangle'
        osc.frequency.value = freqs[i]
        osc.detune.value = (i - 1.5) * 4.5
        osc.connect(padGain)
        osc.start()
        this.droneOscs.push(osc)
      }
    } catch {
      this.started = false
    }
  }

  public stopAmbient(): void {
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
    const ctx = this.ensureContext()
    if (!ctx || !this.masterGain) return
    const now = ctx.currentTime
    const osc = ctx.createOscillator()
    const g = ctx.createGain()
    osc.type = 'sine'
    osc.frequency.setValueAtTime(780, now)
    osc.frequency.exponentialRampToValueAtTime(320, now + 0.055)
    g.gain.setValueAtTime(0.14, now)
    g.gain.exponentialRampToValueAtTime(0.001, now + 0.06)
    osc.connect(g)
    g.connect(this.masterGain)
    osc.start(now)
    osc.stop(now + 0.065)
  }

  public playAdvance(): void {
    const ctx = this.ensureContext()
    if (!ctx || !this.masterGain) return
    const now = ctx.currentTime
    const notes = [440, 659.25]
    notes.forEach((f, idx) => {
      const osc = ctx.createOscillator()
      const g = ctx.createGain()
      osc.type = 'triangle'
      osc.frequency.setValueAtTime(f, now + idx * 0.055)
      g.gain.setValueAtTime(0.001, now + idx * 0.055)
      g.gain.linearRampToValueAtTime(0.12, now + idx * 0.055 + 0.015)
      g.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.055 + 0.22)
      osc.connect(g)
      g.connect(this.masterGain!)
      osc.start(now + idx * 0.055)
      osc.stop(now + idx * 0.055 + 0.24)
    })
  }

  public playConfirmChime(): void {
    const ctx = this.ensureContext()
    if (!ctx || !this.masterGain) return
    const now = ctx.currentTime
    ;[523.25, 659.25, 783.99, 1046.5].forEach((freq, idx) => {
      const osc = ctx.createOscillator()
      const g = ctx.createGain()
      osc.type = 'sine'
      const t = now + idx * 0.065
      osc.frequency.setValueAtTime(freq, t)
      g.gain.setValueAtTime(0.001, t)
      g.gain.linearRampToValueAtTime(0.13, t + 0.02)
      g.gain.exponentialRampToValueAtTime(0.001, t + 0.45)
      osc.connect(g)
      g.connect(this.masterGain!)
      osc.start(t)
      osc.stop(t + 0.48)
    })
  }
}

export const sfx = new SciFiSoundEngine()
