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

// Turns milliseconds into a short duration: 0m, 25m, 1h 05m.
export function formatDuration(ms: number): string {
  const totalMinutes = Math.round(Math.max(0, ms) / 60_000)
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  if (hours === 0) return `${minutes}m`
  return `${hours}h ${String(minutes).padStart(2, '0')}m`
}

// "2026-12-11" → a Date at local midnight. new Date("2026-12-11") would mean
// UTC midnight, which is the day before in the Americas.
export function parseLocalDate(isoDate: string): Date {
  const [year, month, day] = isoDate.split('-').map(Number)
  return new Date(year, month - 1, day)
}
