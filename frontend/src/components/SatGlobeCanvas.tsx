import React, { useEffect, useRef } from 'react'
import * as THREE from 'three'
import type { ThemeId } from '../types'

interface Props {
  theme: ThemeId
  mode3d: boolean
  zoom: number
}

// Detailed continent polygons [lon, lat] for crisp shaded Earth CanvasTexture
const CONTINENTS: [number, number][][] = [
  // North America
  [[-168, 66], [-140, 70], [-125, 70], [-95, 74], [-78, 72], [-62, 66], [-56, 52], [-66, 44], [-75, 35], [-81, 25], [-90, 29], [-97, 26], [-95, 19], [-86, 21], [-83, 14], [-78, 8], [-85, 11], [-94, 15], [-106, 20], [-112, 28], [-118, 33], [-125, 42], [-130, 54], [-148, 60], [-162, 56], [-168, 66]],
  // Greenland
  [[-52, 60], [-42, 61], [-32, 68], [-18, 76], [-26, 82], [-54, 82], [-68, 77], [-56, 68], [-52, 60]],
  // South America
  [[-78, 10], [-68, 12], [-58, 7], [-48, 0], [-35, -6], [-38, -16], [-44, -23], [-52, -32], [-58, -38], [-66, -44], [-68, -55], [-74, -52], [-73, -40], [-71, -24], [-78, -12], [-81, -4], [-78, 10]],
  // Africa
  [[-17, 15], [-13, 28], [-5, 36], [10, 37], [24, 32], [33, 31], [42, 14], [51, 12], [46, 2], [40, -10], [36, -24], [28, -33], [18, -35], [13, -22], [11, -6], [8, 4], [-5, 5], [-16, 11], [-17, 15]],
  // Europe
  [[-9, 36], [-9, 43], [-2, 44], [-5, 49], [4, 53], [9, 55], [6, 61], [16, 69], [28, 71], [44, 68], [58, 68], [56, 54], [42, 46], [30, 46], [26, 41], [22, 37], [15, 38], [12, 43], [5, 43], [0, 39], [-9, 36]],
  // Asia
  [[44, 68], [70, 73], [105, 77], [140, 72], [176, 66], [164, 58], [142, 54], [136, 44], [128, 35], [121, 32], [120, 23], [108, 20], [104, 10], [102, 2], [98, 10], [92, 21], [86, 21], [80, 12], [77, 8], [72, 20], [66, 25], [56, 26], [48, 29], [36, 30], [36, 37], [42, 43], [48, 47], [58, 54], [44, 68]],
  // Australia
  [[114, -22], [124, -15], [132, -12], [138, -15], [143, -11], [150, -21], [154, -28], [149, -37], [138, -36], [128, -32], [115, -34], [113, -26], [114, -22]],
]

const HOTSPOT_ZONES: [number, number][][] = [
  [[22, 22], [36, 21], [35, 10], [24, 11], [22, 22]],
  [[44, 38], [60, 36], [58, 26], [46, 28], [44, 38]],
]

const HOTSPOTS: { lon: number; lat: number; color: number }[] = [
  { lon: 31, lat: 15, color: 0xff4350 },
  { lon: 48, lat: 31, color: 0xff4350 },
  { lon: 14, lat: 49, color: 0xffb454 },
  { lon: 114, lat: 23, color: 0x00ffa3 },
  { lon: -77, lat: 38, color: 0x00e5ff },
]

function buildEarthTexture(theme: ThemeId): THREE.CanvasTexture {
  const w = 1024
  const h = 512
  const cv = document.createElement('canvas')
  cv.width = w
  cv.height = h
  const ctx = cv.getContext('2d')!

  const toXY = (lon: number, lat: number): [number, number] => [
    ((lon + 180) / 360) * w,
    ((90 - lat) / 180) * h,
  ]

  // Ocean base gradient
  const grad = ctx.createLinearGradient(0, 0, 0, h)
  grad.addColorStop(0, '#041222')
  grad.addColorStop(0.5, '#07223a')
  grad.addColorStop(1, '#041222')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, w, h)

  // Subtle graticule grid
  ctx.strokeStyle = theme === 'emerald' ? 'rgba(0, 255, 65, 0.12)' : theme === 'crimson' ? 'rgba(255, 46, 46, 0.12)' : theme === 'cyberpunk' ? 'rgba(255, 43, 214, 0.12)' : 'rgba(0, 229, 255, 0.10)'
  ctx.lineWidth = 1
  for (let lon = -150; lon <= 150; lon += 30) {
    const [x] = toXY(lon, 0)
    ctx.beginPath()
    ctx.moveTo(x, 0)
    ctx.lineTo(x, h)
    ctx.stroke()
  }
  for (let lat = -60; lat <= 60; lat += 30) {
    const [, y] = toXY(0, lat)
    ctx.beginPath()
    ctx.moveTo(0, y)
    ctx.lineTo(w, y)
    ctx.stroke()
  }

  // Shaded landmass fills + illuminated coastline contours
  ctx.fillStyle = theme === 'emerald' ? '#0b3828' : theme === 'crimson' ? '#2c1118' : theme === 'cyberpunk' ? '#240f36' : '#0b3552'
  ctx.strokeStyle = theme === 'emerald' ? '#00ff41' : theme === 'crimson' ? '#ff2e2e' : theme === 'cyberpunk' ? '#ff2bd6' : '#1fa8e0'
  ctx.lineWidth = 1.6
  for (const poly of CONTINENTS) {
    ctx.beginPath()
    poly.forEach(([lo, la], i) => {
      const [x, y] = toXY(lo, la)
      if (i === 0) ctx.moveTo(x, y)
      else ctx.lineTo(x, y)
    })
    ctx.closePath()
    ctx.fill()
    ctx.stroke()
  }

  // Geopolitical alert zones matching stonic-theme-cyan
  ctx.fillStyle = 'rgba(255, 67, 80, 0.25)'
  ctx.strokeStyle = '#ff4350'
  ctx.lineWidth = 1.8
  for (const hz of HOTSPOT_ZONES) {
    ctx.beginPath()
    hz.forEach(([lo, la], i) => {
      const [x, y] = toXY(lo, la)
      if (i === 0) ctx.moveTo(x, y)
      else ctx.lineTo(x, y)
    })
    ctx.closePath()
    ctx.fill()
    ctx.stroke()
  }

  const tex = new THREE.CanvasTexture(cv)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

function lonLatToVec3(lon: number, lat: number, r = 1.0): THREE.Vector3 {
  const phi = (90 - lat) * (Math.PI / 180)
  const theta = (lon + 180) * (Math.PI / 180)
  return new THREE.Vector3(
    -r * Math.sin(phi) * Math.cos(theta),
    r * Math.cos(phi),
    r * Math.sin(phi) * Math.sin(theta)
  )
}

export const SatGlobeCanvas: React.FC<Props> = ({ theme, mode3d, zoom }) => {
  const hostRef = useRef<HTMLDivElement>(null)
  const zoomRef = useRef(zoom)
  zoomRef.current = zoom

  useEffect(() => {
    const el = hostRef.current
    if (!el || !mode3d) return

    const w = Math.max(180, el.clientWidth || 250)
    const h = Math.max(160, el.clientHeight || 200)
    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(36, w / h, 0.1, 50)
    camera.position.z = 3.7

    const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true })
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    renderer.setSize(w, h)
    el.innerHTML = ''
    el.appendChild(renderer.domElement)

    const accent = theme === 'emerald' ? 0x00ff41 : theme === 'crimson' ? 0xff2e2e : theme === 'cyberpunk' ? 0xff2bd6 : 0x00e5ff
    const root = new THREE.Group()
    scene.add(root)

    const earthTex = buildEarthTexture(theme)
    const sphereGeo = new THREE.SphereGeometry(1, 48, 32)
    const sphereMat = new THREE.MeshBasicMaterial({ map: earthTex })
    root.add(new THREE.Mesh(sphereGeo, sphereMat))

    // Glowing hotspot beacons
    const dotGeo = new THREE.SphereGeometry(0.032, 10, 10)
    HOTSPOTS.forEach((hs) => {
      const dm = new THREE.MeshBasicMaterial({ color: hs.color })
      const mesh = new THREE.Mesh(dotGeo, dm)
      mesh.position.copy(lonLatToVec3(hs.lon, hs.lat, 1.022))
      root.add(mesh)
    })

    // Crisp outer atmosphere halo ring
    const ringGeo = new THREE.RingGeometry(1.015, 1.045, 72)
    const ringMat = new THREE.MeshBasicMaterial({ color: accent, transparent: true, opacity: 0.34, side: THREE.DoubleSide })
    scene.add(new THREE.Mesh(ringGeo, ringMat))

    // Frame Europe/Africa/Middle-East initially like stonic-theme-cyan
    root.rotation.y = -1.95
    root.rotation.x = 0.28

    let raf = 0
    const tick = () => {
      raf = requestAnimationFrame(tick)
      root.rotation.y += 0.0045
      camera.position.z += (3.7 / Math.max(0.7, Math.min(1.6, zoomRef.current)) - camera.position.z) * 0.12
      renderer.render(scene, camera)
    }
    tick()

    const ro = new ResizeObserver(() => {
      if (!el) return
      const nw = Math.max(180, el.clientWidth || 250)
      const nh = Math.max(160, el.clientHeight || 200)
      camera.aspect = nw / nh
      camera.updateProjectionMatrix()
      renderer.setSize(nw, nh)
    })
    ro.observe(el)

    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
      earthTex.dispose()
      sphereGeo.dispose()
      sphereMat.dispose()
      dotGeo.dispose()
      ringGeo.dispose()
      ringMat.dispose()
      renderer.dispose()
    }
  }, [theme, mode3d])

  if (!mode3d) {
    return (
      <svg viewBox="0 0 360 180" style={{ width: '100%', height: '100%', background: '#04101c' }}>
        <g stroke="rgb(var(--j-accent-rgb) / 0.14)" strokeWidth="0.7">
          {[36, 72, 108, 144].map((y) => (
            <line key={y} x1="0" y1={y} x2="360" y2={y} />
          ))}
          {[60, 120, 180, 240, 300].map((x) => (
            <line key={x} x1={x} y1="0" x2={x} y2="180" />
          ))}
        </g>
        {CONTINENTS.map((poly, idx) => (
          <polygon
            key={idx}
            points={poly.map(([lo, la]) => `${180 + lo},${90 - la}`).join(' ')}
            fill="#0b3552"
            stroke="rgb(var(--j-accent-rgb) / 0.72)"
            strokeWidth="1"
          />
        ))}
        {HOTSPOTS.map((h, i) => (
          <circle key={i} cx={180 + h.lon} cy={90 - h.lat} r="3.4" fill={`#${h.color.toString(16).padStart(6, '0')}`} />
        ))}
      </svg>
    )
  }

  return <div ref={hostRef} style={{ width: '100%', height: '100%' }} />
}
