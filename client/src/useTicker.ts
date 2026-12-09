import { useEffect, useState } from 'react'

// Re-renders the component a few times a second while `active` is true, and
// returns a steady clock reading (performance.now(), which never jumps when
// the computer's clock is changed). The number itself is only used to measure
// how much time passed since the last server update.
export function useTicker(active: boolean, intervalMs = 250): number {
  const [now, setNow] = useState(() => performance.now())

  useEffect(() => {
    if (!active) return
    const id = setInterval(() => setNow(performance.now()), intervalMs)
    // Stop the interval when the timer stops or the component goes away.
    return () => clearInterval(id)
  }, [active, intervalMs])

  return now
}
