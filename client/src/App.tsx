import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import {
  createTask,
  deleteTask,
  getActiveSession,
  listTasks,
  sessionAction,
  startSession,
  updateTask,
} from './api'
import type { Session, SessionAction, Task, TaskChanges } from './api'
import FocusTimer from './FocusTimer'
import TaskItem from './TaskItem'
import TimeLog from './TimeLog'

// A session snapshot plus the moment it arrived, so the timer can add the
// time that has passed since then.
type SessionSnapshot = { session: Session; receivedAt: number }

function App() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [snapshot, setSnapshot] = useState<SessionSnapshot | null>(null)
  const [busy, setBusy] = useState(false)
  // Bumped after every successful change, so the time log knows to reload.
  const [statsKey, setStatsKey] = useState(0)

  const [title, setTitle] = useState('')
  const [estimate, setEstimate] = useState('30')

  function showSession(session: Session | null) {
    setSnapshot(
      session && session.state !== 'finished'
        ? { session, receivedAt: performance.now() }
        : null,
    )
  }

  // Load the tasks and any running session once, when the page first appears.
  // This is what makes the timer survive a page reload.
  useEffect(() => {
    Promise.all([listTasks(), getActiveSession()])
      .then(([loadedTasks, session]) => {
        setTasks(loadedTasks)
        showSession(session)
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false))
  }, [])

  // When you come back to this tab, ask the server again in case the session
  // changed somewhere else (another tab or device).
  useEffect(() => {
    function refresh() {
      if (document.visibilityState === 'visible') {
        getActiveSession()
          .then(showSession)
          .catch(() => {})
      }
    }
    document.addEventListener('visibilitychange', refresh)
    return () => document.removeEventListener('visibilitychange', refresh)
  }, [])

  // Runs an API call, shows its error message if it fails, and reports success.
  async function run(action: () => Promise<void>): Promise<boolean> {
    setError(null)
    try {
      await action()
      setStatsKey((key) => key + 1)
      return true
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong')
      return false
    }
  }

  function handleAdd(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    run(async () => {
      const task = await createTask({ title, estimate_min: Number(estimate) })
      setTasks((current) => [...current, task])
      setTitle('')
    })
  }

  function handleSave(id: number, changes: TaskChanges) {
    return run(async () => {
      const updated = await updateTask(id, changes)
      setTasks((current) => current.map((task) => (task.id === id ? updated : task)))
      // A new estimate changes the time left, so get a fresh timer snapshot.
      if (snapshot?.session.task_id === id) {
        showSession(await getActiveSession())
      }
    })
  }

  function handleDelete(id: number) {
    run(async () => {
      await deleteTask(id)
      setTasks((current) => current.filter((task) => task.id !== id))
      // Deleting a task also deletes its sessions on the server.
      if (snapshot?.session.task_id === id) {
        setSnapshot(null)
      }
    })
  }

  // Starting or finishing a session changes the task's status, so reload the list.
  async function handleStart(taskId: number) {
    const started = await run(async () => {
      showSession(await startSession(taskId))
      setTasks(await listTasks())
    })
    // If another session was already running (started in another tab, say),
    // show that one instead.
    if (!started) {
      getActiveSession()
        .then(showSession)
        .catch(() => {})
    }
  }

  async function handleSessionAction(action: SessionAction) {
    if (!snapshot) return
    setBusy(true)
    await run(async () => {
      showSession(await sessionAction(snapshot.session.id, action))
      if (action === 'finish') {
        setTasks(await listTasks())
      }
    })
    setBusy(false)
  }

  const totalMinutes = tasks
    .filter((task) => task.status !== 'DONE')
    .reduce((sum, task) => sum + task.estimate_min, 0)

  return (
    <main className="page">
      <h1>Schedule App</h1>

      <form className="add-form" onSubmit={handleAdd}>
        <input
          aria-label="Task title"
          placeholder="What do you need to do?"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          maxLength={200}
          required
        />
        <input
          aria-label="Estimate in minutes"
          type="number"
          min={1}
          max={600}
          value={estimate}
          onChange={(event) => setEstimate(event.target.value)}
          required
        />
        <span className="unit">min</span>
        <button type="submit">Add</button>
      </form>

      {snapshot && (
        <FocusTimer
          session={snapshot.session}
          receivedAt={snapshot.receivedAt}
          busy={busy}
          onAction={handleSessionAction}
        />
      )}

      {error && (
        <p className="error" role="alert">
          {error}
          <button type="button" className="link" onClick={() => setError(null)}>
            Dismiss
          </button>
        </p>
      )}

      {loading ? (
        <p className="muted">Loading tasks…</p>
      ) : tasks.length === 0 ? (
        !error && <p className="muted">No tasks yet. Add one above.</p>
      ) : (
        <>
          <ul className="task-list">
            {tasks.map((task) => (
              <TaskItem
                key={task.id}
                task={task}
                canStart={snapshot === null}
                onStart={handleStart}
                onSave={handleSave}
                onDelete={handleDelete}
              />
            ))}
          </ul>
          <p className="muted">{totalMinutes} min left to do</p>
        </>
      )}

      {!loading && <TimeLog refreshKey={statsKey} live={snapshot !== null} />}
    </main>
  )
}

export default App
