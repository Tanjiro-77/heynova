import React, { useEffect, useState } from 'react'
import { novaBridge } from './bridge/novaBridge'
import type { BridgeSnapshot } from './types'
import { FirstContactFlow } from './components/FirstContactFlow'
import { CockpitShell } from './components/CockpitShell'

export const App: React.FC = () => {
  const [snap, setSnap] = useState<BridgeSnapshot>(() => novaBridge.getSnapshot())
  const params = new URLSearchParams(window.location.search)
  const initialStep = Number(params.get('step') || '0')
  const initialGlimpse = params.get('glimpse') === '1'
  const initialCarousel = params.get('carousel') === '1'

  useEffect(() => {
    const unsub = novaBridge.subscribe(setSnap)
    return unsub
  }, [])

  if (snap.view === 'first_contact') {
    return (
      <FirstContactFlow
        snapshot={snap}
        initialStep={Number.isFinite(initialStep) ? initialStep : 0}
        initialGlimpse={initialGlimpse}
        initialCarousel={initialCarousel}
      />
    )
  }

  return (
    <CockpitShell
      snapshot={snap}
      onOpenFirstContact={() => {
        void novaBridge.invoke('open_first_contact')
        setSnap((prev) => ({ ...prev, view: 'first_contact' }))
      }}
    />
  )
}

export default App
