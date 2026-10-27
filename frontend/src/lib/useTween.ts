import { useEffect, useRef, useState } from 'react'

const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2)

/** Animate a number toward `target` over `duration` ms. Respects reduced motion. */
export function useTween(target: number, duration = 700, resetKey?: unknown): number {
  const [value, setValue] = useState(target)
  const from = useRef(target)
  const current = useRef(target)
  const lastKey = useRef(resetKey)

  useEffect(() => {
    if (lastKey.current !== resetKey) {
      // A new pair of states: start from the beginning.
      lastKey.current = resetKey
      current.current = 0
    }
    if (reducedMotion()) return
    from.current = current.current
    const start = performance.now()
    let frame = 0
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / duration)
      current.current = from.current + (target - from.current) * easeInOut(t)
      setValue(current.current)
      if (t < 1) frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [target, duration, resetKey])

  return reducedMotion() ? target : value
}

function reducedMotion(): boolean {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}
