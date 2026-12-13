import { useEffect, useState } from 'react'

import { getDailyStats } from './api'
import type { DayStats } from './api'
import { formatDuration, parseLocalDate } from './time'

type Props = {
  // Changes whenever something happened that could change the totals
  // (a task edited, a session paused or finished), so the log reloads.
  refreshKey: number
  // True while a focus session is running: today's focus time keeps growing,
  // so the log also reloads once a minute.
  live: boolean
}

const MINUTE = 60_000

// "Where did my time go?": today's summary plus a 7-day planned-vs-focused chart.
function TimeLog({ refreshKey, live }: Props) {
  const [days, setDays] = useState<DayStats[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    function load() {
      getDailyStats(7)
        .then((loaded) => {
          if (!cancelled) {
            setDays(loaded)
            setError(null)
          }
        })
        .catch((err: Error) => {
          if (!cancelled) setError(err.message)
        })
    }
    load()
    const id = live ? setInterval(load, MINUTE) : undefined
    // `cancelled` stops an old, slow request from overwriting a newer answer.
    return () => {
      cancelled = true
      clearInterval(id)
    }
  }, [refreshKey, live])

  if (error) {
    return (
      <section className="time-log" aria-label="Where did my time go?">
        <h2>Where did my time go?</h2>
        <p className="error" role="alert">
          {error}
        </p>
      </section>
    )
  }
  if (!days) {
    return (
      <section className="time-log" aria-label="Where did my time go?">
        <h2>Where did my time go?</h2>
        <p className="muted">Loading your time log…</p>
      </section>
    )
  }

  const today = days[days.length - 1]
  return (
    <section className="time-log" aria-label="Where did my time go?">
      <h2>Where did my time go?</h2>
      <TodaySummary today={today} />
      <WeekChart days={days} />
    </section>
  )
}

function TodaySummary({ today }: { today: DayStats }) {
  const planned = today.estimated_min * MINUTE
  const focused = today.focused_ms

  let sentence: string
  if (focused === 0 && planned === 0) {
    sentence = 'Nothing tracked yet today. Start a timer on a task to see it here.'
  } else if (planned === 0) {
    sentence = `You've focused ${formatDuration(focused)} today. Finish a task to compare it with your plan.`
  } else {
    sentence = `You focused ${formatDuration(focused)} against ${formatDuration(planned)} planned.`
  }

  return (
    <div className="today">
      <p className="today-sentence">{sentence}</p>
      <dl className="today-stats">
        <div>
          <dt>Focused</dt>
          <dd>{formatDuration(focused)}</dd>
        </div>
        <div>
          <dt>Planned</dt>
          <dd>{formatDuration(planned)}</dd>
        </div>
        <div>
          <dt>Breaks</dt>
          <dd>{formatDuration(today.break_ms)}</dd>
        </div>
        <div>
          <dt>Tasks done</dt>
          <dd>{today.tasks_finished}</dd>
        </div>
      </dl>
      <p className="muted small">Planned = the estimates of the tasks you finished that day.</p>
    </div>
  )
}

// Chart size in SVG units. The SVG scales to the page width (viewBox), so
// these are proportions, not pixels.
const WIDTH = 560
const HEIGHT = 180
const LABEL_SPACE = 24
const BAR_WIDTH = 22
const BAR_GAP = 4

function dayLabel(isoDate: string, isToday: boolean): string {
  if (isToday) return 'Today'
  return parseLocalDate(isoDate).toLocaleDateString(undefined, { weekday: 'short' })
}

function WeekChart({ days }: { days: DayStats[] }) {
  // The tallest bar fills the chart; at least 1 hour, so a 5-minute day
  // doesn't look like a full day.
  const largest = Math.max(
    60 * MINUTE,
    ...days.map((d) => Math.max(d.focused_ms, d.estimated_min * MINUTE)),
  )
  const plotHeight = HEIGHT - LABEL_SPACE
  const slot = WIDTH / days.length
  const barHeight = (ms: number) => (ms / largest) * plotHeight

  return (
    <div className="week">
      <div className="legend" aria-hidden="true">
        <span className="swatch planned" /> Planned
        <span className="swatch focused" /> Focused
      </div>

      <svg
        className="chart"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label="Planned versus focused time for the last 7 days"
      >
        <line x1={0} x2={WIDTH} y1={plotHeight} y2={plotHeight} className="axis" />
        {days.map((day, index) => {
          const isToday = index === days.length - 1
          const center = slot * index + slot / 2
          const planned = day.estimated_min * MINUTE
          const plannedHeight = barHeight(planned)
          const focusedHeight = barHeight(day.focused_ms)
          const label = dayLabel(day.date, isToday)
          return (
            <g key={day.date}>
              <title>
                {`${label}: planned ${formatDuration(planned)}, focused ${formatDuration(day.focused_ms)}`}
              </title>
              <rect
                className="bar planned"
                x={center - BAR_WIDTH - BAR_GAP / 2}
                y={plotHeight - plannedHeight}
                width={BAR_WIDTH}
                height={plannedHeight}
                rx={3}
              />
              <rect
                className="bar focused"
                x={center + BAR_GAP / 2}
                y={plotHeight - focusedHeight}
                width={BAR_WIDTH}
                height={focusedHeight}
                rx={3}
              />
              <text
                x={center}
                y={HEIGHT - 6}
                textAnchor="middle"
                className={isToday ? 'day-label today-label' : 'day-label'}
              >
                {label}
              </text>
            </g>
          )
        })}
      </svg>

      <details className="numbers">
        <summary>Show the numbers</summary>
        <table>
          <thead>
            <tr>
              <th scope="col">Day</th>
              <th scope="col">Planned</th>
              <th scope="col">Focused</th>
              <th scope="col">Breaks</th>
              <th scope="col">Tasks done</th>
            </tr>
          </thead>
          <tbody>
            {days.map((day, index) => (
              <tr key={day.date}>
                <th scope="row">
                  {dayLabel(day.date, index === days.length - 1)}{' '}
                  <span className="muted">
                    {parseLocalDate(day.date).toLocaleDateString(undefined, {
                      month: 'short',
                      day: 'numeric',
                    })}
                  </span>
                </th>
                <td>{formatDuration(day.estimated_min * MINUTE)}</td>
                <td>{formatDuration(day.focused_ms)}</td>
                <td>{formatDuration(day.break_ms)}</td>
                <td>{day.tasks_finished}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}

export default TimeLog
