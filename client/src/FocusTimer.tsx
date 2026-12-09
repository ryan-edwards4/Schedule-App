import type { Session, SessionAction } from './api'
import { formatClock } from './time'
import { useTicker } from './useTicker'

type Props = {
  session: Session
  // performance.now() at the moment this session snapshot arrived.
  receivedAt: number
  busy: boolean
  onAction: (action: SessionAction) => void
}

// The live timer. The server sends a snapshot ("12:00 left, as of now"); this
// component only adds how much time has passed since that snapshot arrived.
// Nothing is counted down and stored, so a reload just fetches a new snapshot.
function FocusTimer({ session, receivedAt, busy, onAction }: Props) {
  const ticking = session.state === 'running' || session.state === 'on_break'
  const now = useTicker(ticking)
  // The ticker can be a moment older than a brand-new snapshot, so never go below 0.
  const sinceSnapshot = ticking ? Math.max(0, now - receivedAt) : 0

  // Only the clock for the current state moves: focus time while running,
  // break time while on a break. Paused means both stand still.
  const focusLeft =
    session.state === 'running' ? session.remaining_ms - sinceSnapshot : session.remaining_ms
  const breakLeft =
    session.state === 'on_break' && session.break_remaining_ms !== null
      ? session.break_remaining_ms - sinceSnapshot
      : null

  const over = focusLeft < 0
  const breakOver = breakLeft !== null && breakLeft < 0

  return (
    <section className="timer" aria-label="Focus timer">
      <p className="timer-task">{session.task_title}</p>

      {breakLeft !== null ? (
        <>
          <p className={breakOver ? 'timer-clock over' : 'timer-clock'}>
            {formatClock(breakLeft)}
          </p>
          <p className="muted">
            {breakOver ? 'Break is over. Time to get back to it.' : 'On a break'} · focus left{' '}
            {formatClock(focusLeft)}
          </p>
        </>
      ) : (
        <>
          <p className={over ? 'timer-clock over' : 'timer-clock'}>{formatClock(focusLeft)}</p>
          <p className="muted">
            {session.state === 'paused' ? 'Paused' : over ? 'Over your estimate' : 'Focusing'}
          </p>
        </>
      )}

      <div className="timer-actions">
        {session.state === 'running' && (
          <>
            <button type="button" disabled={busy} onClick={() => onAction('pause')}>
              Pause
            </button>
            <button
              type="button"
              disabled={busy || session.breaks_left === 0}
              onClick={() => onAction('breaks')}
            >
              Take a break ({session.breaks_left} left)
            </button>
          </>
        )}
        {session.state === 'paused' && (
          <button type="button" disabled={busy} onClick={() => onAction('resume')}>
            Resume
          </button>
        )}
        {session.state === 'on_break' && (
          <button type="button" disabled={busy} onClick={() => onAction('breaks/end')}>
            End break
          </button>
        )}
        <button
          type="button"
          className="secondary"
          disabled={busy}
          onClick={() => onAction('finish')}
        >
          Finish
        </button>
      </div>

      <p className="muted small">
        Breaks: {session.breaks_used} of {session.breaks_total} used · 5 min each
      </p>
    </section>
  )
}

export default FocusTimer
