import React, { useEffect, useRef } from 'react'
import type { AgentMember, ThemeId } from '../types'

interface Props {
  theme: ThemeId
  novaName: string
  novaState: string
}

const TEAM_DEFAULT: AgentMember[] = [
  { id: 'alice', name: 'Alice', color: '#38bdf8', deskIndex: 0, state: 'IDLE', bubble: 'Docs' },
  { id: 'bob', name: 'Bob', color: '#f59e0b', deskIndex: 1, state: 'IDLE' },
  { id: 'carol', name: 'Carol', color: '#10b981', deskIndex: 2, state: 'WORKING', bubble: '⏳' },
  { id: 'dave', name: 'Dave', color: '#a78bfa', deskIndex: 3, state: 'IDLE' },
]

export const AgentTownCanvas: React.FC<Props> = ({ theme, novaName, novaState }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const stateRef = useRef({ theme, novaName, novaState })
  stateRef.current = { theme, novaName, novaState }

  useEffect(() => {
    const cv = canvasRef.current
    if (!cv) return
    const ctx = cv.getContext('2d')
    if (!ctx) return

    let raf = 0
    let tick = 0

    const drawChibi = (x: number, y: number, shirt: string, hair: string, label: string, promptTag?: string) => {
      // Soft ambient circle
      ctx.fillStyle = `${shirt}38`
      ctx.beginPath()
      ctx.ellipse(x, y + 10, 13, 6, 0, 0, Math.PI * 2)
      ctx.fill()

      // Legs & pixel shoes
      ctx.fillStyle = '#1e293b'
      ctx.fillRect(x - 4, y + 4, 3, 5)
      ctx.fillRect(x + 1, y + 4, 3, 5)

      // Shirt body
      ctx.fillStyle = shirt
      ctx.fillRect(x - 6, y - 4, 12, 9)

      // Face
      ctx.fillStyle = '#fcd9b6'
      ctx.fillRect(x - 5, y - 14, 10, 10)

      // Hair crown
      ctx.fillStyle = hair
      ctx.fillRect(x - 6, y - 17, 12, 5)
      ctx.fillRect(x - 6, y - 13, 2, 5)
      ctx.fillRect(x + 4, y - 13, 2, 5)

      // Pixel eyes
      ctx.fillStyle = '#090f19'
      ctx.fillRect(x - 3, y - 9, 2, 2)
      ctx.fillRect(x + 1, y - 9, 2, 2)

      // Prompt tag ("Press E" or hourglass)
      if (promptTag) {
        ctx.fillStyle = 'rgba(10, 18, 28, 0.92)'
        ctx.strokeStyle = promptTag === 'Press E' ? '#ffb454' : '#38bdf8'
        ctx.lineWidth = 1
        const bw = promptTag === 'Press E' ? 44 : 20
        ctx.fillRect(x + 9, y - 19, bw, 14)
        ctx.strokeRect(x + 9, y - 19, bw, 14)
        ctx.fillStyle = promptTag === 'Press E' ? '#ffb454' : '#e2e8f0'
        ctx.font = 'bold 9px Consolas, monospace'
        ctx.textAlign = 'center'
        ctx.fillText(promptTag, x + 9 + bw / 2, y - 9)
      }

      ctx.fillStyle = '#cbd5e1'
      ctx.font = 'bold 9px Consolas, monospace'
      ctx.textAlign = 'center'
      ctx.fillText(label, x, y + 20)
    }

    const render = () => {
      raf = requestAnimationFrame(render)
      tick += 0.04
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      const w = cv.clientWidth || 540
      const h = cv.clientHeight || 220
      if (cv.width !== Math.floor(w * dpr) || cv.height !== Math.floor(h * dpr)) {
        cv.width = Math.floor(w * dpr)
        cv.height = Math.floor(h * dpr)
      }
      ctx.save()
      ctx.scale(dpr, dpr)

      const { theme: th, novaName: nName, novaState: nSt } = stateRef.current
      const accent = th === 'emerald' ? '#22e58b' : th === 'crimson' ? '#ff3b4e' : '#00e5ff'

      // 16-bit dark slate floor tile grid
      ctx.fillStyle = '#0a101b'
      ctx.fillRect(0, 0, w, h)
      ctx.strokeStyle = 'rgba(30, 48, 72, 0.42)'
      ctx.lineWidth = 1
      for (let gx = 0; gx < w; gx += 20) {
        ctx.beginPath()
        ctx.moveTo(gx, 0)
        ctx.lineTo(gx, h)
        ctx.stroke()
      }
      for (let gy = 0; gy < h; gy += 20) {
        ctx.beginPath()
        ctx.moveTo(0, gy)
        ctx.lineTo(w, gy)
        ctx.stroke()
      }

      // Room bays (Top open workspace + Bottom lounge + Bottom server lab)
      const pad = 10
      const topBay = { x: pad, y: 28, w: w - pad * 2, h: h * 0.40 }
      const leftBay = { x: pad, y: topBay.y + topBay.h + 10, w: w * 0.49 - pad, h: h - (topBay.y + topBay.h + 16) }
      const rightBay = { x: w * 0.51, y: leftBay.y, w: w * 0.49 - pad, h: leftBay.h }

      ;[topBay, leftBay, rightBay].forEach((b) => {
        ctx.fillStyle = '#101b2c'
        ctx.strokeStyle = '#1e3c56'
        ctx.lineWidth = 2
        ctx.fillRect(b.x, b.y, b.w, b.h)
        ctx.strokeRect(b.x, b.y, b.w, b.h)
        // Neon top trim strip
        ctx.fillStyle = `${accent}66`
        ctx.fillRect(b.x + 2, b.y, b.w - 4, 2)
      })

      // 4 Oak Dual-Monitor Workstations in Top Bay
      const deskFracs = [0.16, 0.36, 0.59, 0.79]
      deskFracs.forEach((df, idx) => {
        const dx = df * w - 28
        const dy = topBay.y + 18
        // Office chair
        ctx.fillStyle = '#253549'
        ctx.fillRect(dx + 18, dy + 18, 20, 12)
        // Oak desk
        ctx.fillStyle = '#3b2821'
        ctx.strokeStyle = '#573c32'
        ctx.lineWidth = 1
        ctx.fillRect(dx, dy, 56, 20)
        ctx.strokeRect(dx, dy, 56, 20)
        // Glowing monitors
        ctx.fillStyle = idx % 2 === 0 ? accent : '#ffb454'
        ctx.fillRect(dx + 7, dy + 4, 18, 7)
        ctx.fillRect(dx + 29, dy + 4, 18, 7)
        // Plants beside desks 0 and 2
        if (idx === 0 || idx === 2) {
          ctx.fillStyle = '#4a2e22'
          ctx.fillRect(dx - 15, dy + 10, 9, 8)
          ctx.fillStyle = '#10b981'
          ctx.fillRect(dx - 17, dy + 3, 13, 8)
        }
      })

      // Left lounge carpet, table & water cooler
      ctx.fillStyle = 'rgba(18, 42, 66, 0.72)'
      ctx.fillRect(leftBay.x + 14, leftBay.y + 12, leftBay.w - 28, leftBay.h - 24)
      ctx.fillStyle = '#2b1e1a'
      ctx.strokeStyle = `${accent}44`
      ctx.fillRect(leftBay.x + 24, leftBay.y + 24, 68, 26)
      ctx.strokeRect(leftBay.x + 24, leftBay.y + 24, 68, 26)
      // Cooler
      ctx.fillStyle = '#38bdf8'
      ctx.fillRect(leftBay.x + leftBay.w - 26, leftBay.y + 14, 12, 14)
      ctx.fillStyle = '#0f172a'
      ctx.fillRect(leftBay.x + leftBay.w - 26, leftBay.y + 28, 12, 12)

      // Right server lab blinking racks
      for (let s = 0; s < 4; s++) {
        const sx = rightBay.x + 18 + s * 32
        const sy = rightBay.y + 16
        ctx.fillStyle = '#08101c'
        ctx.strokeStyle = `${accent}55`
        ctx.fillRect(sx, sy, 22, 36)
        ctx.strokeRect(sx, sy, 22, 36)
        for (let r = 0; r < 3; r++) {
          ctx.fillStyle = Math.floor(tick * 2 + s + r) % 3 === 0 ? '#00ffa3' : accent
          ctx.fillRect(sx + 4, sy + 6 + r * 9, 5, 3)
          ctx.fillRect(sx + 13, sy + 6 + r * 9, 4, 3)
        }
      }

      // Draw pixel team members
      TEAM_DEFAULT.forEach((ag, idx) => {
        const ax = deskFracs[idx] * w
        const ay = topBay.y + 42 + Math.sin(tick + idx * 1.4) * 1.5
        drawChibi(ax, ay, ag.color, idx % 2 === 0 ? '#5c3d2e' : '#1e293b', ag.name, ag.bubble)
      })

      // Draw active Nova sprite in lounge/hallway
      const nx = leftBay.x + leftBay.w - 48 + Math.sin(tick * 0.5) * 6
      const ny = leftBay.y + leftBay.h * 0.52 + Math.cos(tick * 0.8) * 1.5
      drawChibi(nx, ny, accent, '#334155', nName || 'Nova', nSt === 'READY' || nSt === 'IDLE' ? 'Press E' : nSt)

      // Top team badge bar
      const barW = TEAM_DEFAULT.length * 78
      const startX = (w - barW) / 2
      TEAM_DEFAULT.forEach((ag, i) => {
        const bx = startX + i * 78
        ctx.fillStyle = 'rgba(10, 18, 28, 0.92)'
        ctx.strokeStyle = `${accent}44`
        ctx.fillRect(bx, 4, 72, 19)
        ctx.strokeRect(bx, 4, 72, 19)
        ctx.fillStyle = ag.color
        ctx.beginPath()
        ctx.arc(bx + 10, 13.5, 3, 0, Math.PI * 2)
        ctx.fill()
        ctx.fillStyle = '#cbd5e1'
        ctx.font = 'bold 10px Inter, sans-serif'
        ctx.textAlign = 'left'
        ctx.fillText(ag.name, bx + 18, 17)
      })

      ctx.restore()
    }

    render()
    return () => cancelAnimationFrame(raf)
  }, [])

  return <canvas ref={canvasRef} style={{ width: '100%', height: '100%', display: 'block', borderRadius: 4 }} />
}
