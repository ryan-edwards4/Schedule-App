import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import { createTask, deleteTask, listTasks, updateTask } from './api'
import type { Task, TaskChanges } from './api'
import TaskItem from './TaskItem'

function App() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [title, setTitle] = useState('')
  const [estimate, setEstimate] = useState('30')

  // Load the task list once, when the page first appears.
  useEffect(() => {
    listTasks()
      .then(setTasks)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false))
  }, [])

  // Runs an API call, shows its error message if it fails, and reports success.
  async function run(action: () => Promise<void>): Promise<boolean> {
    setError(null)
    try {
      await action()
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
    })
  }

  function handleDelete(id: number) {
    run(async () => {
      await deleteTask(id)
      setTasks((current) => current.filter((task) => task.id !== id))
    })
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
              <TaskItem key={task.id} task={task} onSave={handleSave} onDelete={handleDelete} />
            ))}
          </ul>
          <p className="muted">{totalMinutes} min left to do</p>
        </>
      )}
    </main>
  )
}

export default App
