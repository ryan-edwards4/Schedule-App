// Turns milliseconds into a clock face: 25:00, 1:05:09, or +2:30 when over.
export function formatClock(ms: number): string {
  const over = ms < 0
  // Round up while counting down, so 0:00 shows only when time is really up.
  const totalSeconds = over ? Math.floor(-ms / 1000) : Math.ceil(ms / 1000)
  const hours = Math.floor(totalSeconds / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)
  const seconds = totalSeconds % 60

  const ss = String(seconds).padStart(2, '0')
  const clock =
    hours > 0 ? `${hours}:${String(minutes).padStart(2, '0')}:${ss}` : `${minutes}:${ss}`
  return over ? `+${clock}` : clock
}
