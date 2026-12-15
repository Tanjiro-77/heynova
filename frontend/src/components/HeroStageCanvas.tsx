import React, { useEffect, useRef } from 'react'
import * as THREE from 'three'
import type { GenderId, HairId, ThemeId } from '../types'

interface Props {
  mode: 'galaxy' | 'avatar' | 'core_orb' | 'hologram' | 'earth'
  theme: ThemeId
  gender?: GenderId
  hair?: HairId
  audioLevel?: number
  thinking?: boolean
  active?: boolean
  showRings?: boolean
  subPrimary?: string
  subSecondary?: string
}

const THEME_HEX: Record<ThemeId, { accent: number; hot: number; deep: number }> = {
  cyan: { accent: 0x00e5ff, hot: 0xe8fbff, deep: 0x0a58ca },
  emerald: { accent: 0x00ff41, hot: 0xd6ffe2, deep: 0x059669 },
  cyberpunk: { accent: 0xff2bd6, hot: 0x00f0ff, deep: 0x5b189a },
  crimson: { accent: 0xff2e2e, hot: 0xffd6da, deep: 0x991b1b },
}

export const HeroStageCanvas: React.FC<Props> = ({
  mode,
  theme,
  gender = 'female',
  hair = 'bob',
  audioLevel = 0,
  thinking = false,
  active = false,
  showRings = true,
  subPrimary = '',
  subSecondary = '',
}) => {
  const mountRef = useRef<HTMLDivElement>(null)
  const levelRef = useRef(audioLevel)
  const thinkingRef = useRef(thinking)
  const activeRef = useRef(active)

  levelRef.current = audioLevel
  thinkingRef.current = thinking
  activeRef.current = active

  const useWebGLPoints = mode === 'galaxy' || mode === 'core_orb' || mode === 'hologram' || mode === 'earth' || (mode === 'avatar' && gender === 'male')

  useEffect(() => {
    if (!useWebGLPoints) return
    const container = mountRef.current
    if (!container) return

    const w = Math.max(200, container.clientWidth || 420)
    const h = Math.max(200, container.clientHeight || 420)

    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(42, w / h, 0.1, 100)
    camera.position.z = mode === 'core_orb' ? 2.65 : 2.9

    const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: 'high-performance' })
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    renderer.setSize(w, h)
    renderer.setClearColor(0x000000, 0)
    container.innerHTML = ''
    container.appendChild(renderer.domElement)

    const colors = THEME_HEX[theme] || THEME_HEX.cyan
    const count = (mode === 'avatar' && gender === 'male') ? 2800 : mode === 'core_orb' ? 1400 : 2400
    const positions = new Float32Array(count * 3)
    const basePositions = new Float32Array(count * 3)
    const scales = new Float32Array(count)
    const mixFactors = new Float32Array(count)

    const populateSphere = () => {
      for (let i = 0; i < count; i++) {
        const shell = i < count * 0.25 ? 0.05 + Math.random() * 0.34 : i < count * 0.6 ? 0.34 + Math.random() * 0.36 : 0.62 + Math.random() * 0.42
        const theta = Math.random() * Math.PI * 2
        const phi = Math.acos(2 * Math.random() - 1)
        const r = mode === 'core_orb' ? Math.pow(Math.random(), 0.45) * 0.96 : shell
        const x = r * Math.sin(phi) * Math.cos(theta)
        const y = r * Math.cos(phi)
        const z = r * Math.sin(phi) * Math.sin(theta)
        positions[i * 3] = basePositions[i * 3] = x
        positions[i * 3 + 1] = basePositions[i * 3 + 1] = y
        positions[i * 3 + 2] = basePositions[i * 3 + 2] = z
        scales[i] = 0.6 + Math.random() * 1.4
        mixFactors[i] = 1.0 - Math.min(1.0, r)
      }
    }

    populateSphere()

    const geo = new THREE.BufferGeometry()
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    geo.setAttribute('aScale', new THREE.BufferAttribute(scales, 1))
    geo.setAttribute('aHot', new THREE.BufferAttribute(mixFactors, 1))

    const mat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uLevel: { value: 0 },
        uColorAccent: { value: new THREE.Color(colors.accent) },
        uColorHot: { value: new THREE.Color(colors.hot) },
        uColorDeep: { value: new THREE.Color(colors.deep) },
        uPointSize: { value: mode === 'core_orb' ? 6.5 : 7.5 },
      },
      vertexShader: `
        attribute float aScale;
        attribute float aHot;
        uniform float uTime;
        uniform float uLevel;
        uniform float uPointSize;
        varying float vHot;
        varying float vDepth;
        void main() {
          vHot = aHot;
          vec3 p = position;
          float wave = sin(p.x * 4.5 + uTime * 2.2) * cos(p.y * 4.5 + uTime * 1.8) * (0.015 + uLevel * 0.14);
          p += normalize(p + vec3(0.0001)) * wave;
          vec4 mv = modelViewMatrix * vec4(p, 1.0);
          vDepth = clamp((-mv.z - 1.5) / 2.2, 0.2, 1.0);
          gl_Position = projectionMatrix * mv;
          gl_PointSize = clamp(aScale * uPointSize * (2.6 / -mv.z), 1.5, 16.0);
        }
      `,
      fragmentShader: `
        uniform vec3 uColorAccent;
        uniform vec3 uColorHot;
        uniform vec3 uColorDeep;
        varying float vHot;
        varying float vDepth;
        void main() {
          float d = length(gl_PointCoord - vec2(0.5));
          if (d > 0.5) discard;
          float soft = pow(1.0 - d * 2.0, 1.85);
          vec3 col = mix(uColorDeep, uColorAccent, smoothstep(0.0, 0.65, vHot));
          col = mix(col, uColorHot, smoothstep(0.6, 1.0, vHot));
          gl_FragColor = vec4(col, soft * (0.28 + 0.72 * (1.0 - vDepth)));
        }
      `,
    })

    const points = new THREE.Points(geo, mat)
    scene.add(points)

    // Sample nova_male_particle.png luminance cloud when showing male silhouette bust (Screenshot 30)
    if (mode === 'avatar' && gender === 'male') {
      const img = new Image()
      img.crossOrigin = 'anonymous'
      img.src = './avatars/nova_male_particle.png'
      img.onload = () => {
        const cv = document.createElement('canvas')
        cv.width = 128
        cv.height = 128
        const cx = cv.getContext('2d')
        if (!cx) return
        cx.drawImage(img, 0, 0, 128, 128)
        const data = cx.getImageData(0, 0, 128, 128).data
        const candidates: [number, number, number][] = []
        for (let y = 0; y < 128; y++) {
          for (let x = 0; x < 128; x++) {
            const idx = (y * 128 + x) * 4
            const lum = (data[idx] * 0.25 + data[idx + 1] * 0.6 + data[idx + 2] * 0.15) * (data[idx + 3] / 255)
            if (lum > 24) {
              candidates.push([(x / 64 - 1.0) * 0.92, -(y / 64 - 1.0) * 0.95, lum / 255])
            }
          }
        }
        if (candidates.length > 50) {
          const posAttr = geo.getAttribute('position') as THREE.BufferAttribute
          const hotAttr = geo.getAttribute('aHot') as THREE.BufferAttribute
          for (let i = 0; i < count; i++) {
            const pick = candidates[Math.floor(Math.random() * candidates.length)]
            const spread = 0.024
            posAttr.setXYZ(i, pick[0] + (Math.random() - 0.5) * spread, pick[1] + (Math.random() - 0.5) * spread, (Math.random() - 0.5) * 0.28)
            hotAttr.setX(i, Math.min(1.0, pick[2] * 1.15))
          }
          posAttr.needsUpdate = true
          hotAttr.needsUpdate = true
        }
      }
    }

    let raf = 0
    const clock = new THREE.Clock()
    const animate = () => {
      raf = requestAnimationFrame(animate)
      const dt = clock.getElapsedTime()
      mat.uniforms.uTime.value = dt
      mat.uniforms.uLevel.value += ((levelRef.current + (activeRef.current ? 0.15 : 0)) - mat.uniforms.uLevel.value) * 0.18
      if (mode === 'avatar' && gender === 'male') {
        points.rotation.y = Math.sin(dt * 0.45) * 0.16
      } else {
        const spd = thinkingRef.current || activeRef.current ? 0.34 : 0.12
        points.rotation.y = dt * spd
        points.rotation.x = Math.sin(dt * 0.28) * 0.12
      }
      renderer.render(scene, camera)
    }
    animate()

    const onResize = () => {
      if (!container) return
      const nw = Math.max(200, container.clientWidth || 420)
      const nh = Math.max(200, container.clientHeight || 420)
      camera.aspect = nw / nh
      camera.updateProjectionMatrix()
      renderer.setSize(nw, nh)
    }
    const ro = new ResizeObserver(onResize)
    ro.observe(container)

    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
      geo.dispose()
      mat.dispose()
      renderer.dispose()
    }
  }, [useWebGLPoints, mode, gender, theme])

  const femaleVideoSrc =
    hair === 'straight'
      ? './videos/light-female-1.mp4'
      : hair === 'wavy'
        ? './videos/light-female-silk-1.mp4'
        : './videos/light-female-bob-1.mp4'
  const femalePosterSrc =
    hair === 'straight'
      ? './avatar/female-light.jpg'
      : hair === 'wavy'
        ? './avatar/female-light-silk.jpg'
        : './avatar/female-light-bob.jpg'

  return (
    <div style={{ position: 'relative', width: '100%', height: '100%' }}>
      {showRings && (
        <svg viewBox="0 0 1000 1000" style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }}>
          <defs>
            <radialGradient id="obMist" cx="50%" cy="48%" r="48%">
              <stop offset="0%" stopColor="rgb(var(--ob-a) / 0.09)" />
              <stop offset="55%" stopColor="rgb(var(--ob-a) / 0.025)" />
              <stop offset="100%" stopColor="transparent" />
            </radialGradient>
          </defs>
          <circle cx="500" cy="500" r="460" fill="url(#obMist)" />
          <circle cx="500" cy="500" r="445" fill="none" stroke="rgb(var(--ob-a) / 0.18)" strokeWidth="1" />
          <circle cx="500" cy="500" r="385" fill="none" stroke="rgb(var(--ob-a) / 0.07)" strokeWidth="1" />
          <g style={{ transformOrigin: '500px 500px', animation: 'ob-spin 220s linear infinite' }}>
            {Array.from({ length: 72 }).map((_, i) => {
              const ang = (i * Math.PI * 2) / 72
              const major = i % 6 === 0
              const r0 = major ? 406 : 418
              const r1 = 432
              return (
                <line
                  key={i}
                  x1={500 + Math.cos(ang) * r0}
                  y1={500 + Math.sin(ang) * r0}
                  x2={500 + Math.cos(ang) * r1}
                  y2={500 + Math.sin(ang) * r1}
                  stroke={major ? 'rgb(var(--ob-a) / 0.45)' : 'rgb(var(--ob-a) / 0.16)'}
                  strokeWidth={major ? 1.5 : 1}
                />
              )
            })}
          </g>
        </svg>
      )}

      {useWebGLPoints ? (
        <div ref={mountRef} style={{ position: 'absolute', inset: 0 }} />
      ) : (
        <div className="ob-hero-light">
          <video
            key={femaleVideoSrc}
            src={femaleVideoSrc}
            poster={femalePosterSrc}
            autoPlay
            loop
            muted
            playsInline
            className="ob-hero-media"
            style={{
              filter:
                theme === 'emerald'
                  ? 'hue-rotate(-40deg) saturate(1.15)'
                  : theme === 'cyberpunk'
                    ? 'hue-rotate(115deg) saturate(1.35)'
                    : theme === 'crimson'
                      ? 'hue-rotate(155deg) saturate(1.28)'
                      : 'none',
            }}
          />
        </div>
      )}

      {(subPrimary || subSecondary) && (
        <div className="ob-hero-subtitles">
          {subPrimary && <div className="ob-sub-main">{subPrimary}</div>}
          {subSecondary && <div className="ob-sub-dim">{subSecondary}</div>}
        </div>
      )}
    </div>
  )
}
