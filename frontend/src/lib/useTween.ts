import { useEffect, useRef, useState } from 'react'

const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2)

/**
 * Animate a number toward `target` over `duration` ms. Respects reduced motion.
 * When `resetKey` changes (a new pair of states), the value restarts from 0 on that same render.
 */
export function useTween(target: number, duration = 700, resetKey?: unknown): number {
  const [state, setState] = useState({ key: resetKey, value: target })
  const current = useRef(target)
  const lastKey = useRef(resetKey)

  useEffect(() => {
    if (lastKey.current !== resetKey) {
      lastKey.current = resetKey
      current.current = 0
    }
    if (reducedMotion()) return
    const from = current.current
    const start = performance.now()
    let frame = 0
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / duration)
      current.current = from + (target - from) * easeInOut(t)
      setState({ key: resetKey, value: current.current })
      if (t < 1) frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [target, duration, resetKey])

  if (reducedMotion()) return target
  // Until the first frame for a new key, show the start state instead of the old value.
  return state.key === resetKey ? state.value : 0
}

function reducedMotion(): boolean {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}
