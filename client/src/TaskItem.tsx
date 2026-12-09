import { useState } from 'react'
import type { FormEvent } from 'react'

import type { Task, TaskChanges } from './api'

type Props = {
  task: Task
  canStart: boolean
  onStart: (id: number) => void
  onSave: (id: number, changes: TaskChanges) => Promise<boolean>
  onDelete: (id: number) => void
}

// One row of the task list. It shows the task, or an edit form while editing.
function TaskItem({ task, canStart, onStart, onSave, onDelete }: Props) {
  const [editing, setEditing] = useState(false)
  const [title, setTitle] = useState(task.title)
  const [estimate, setEstimate] = useState(String(task.estimate_min))

  const done = task.status === 'DONE'

  function startEditing() {
    setTitle(task.title)
    setEstimate(String(task.estimate_min))
    setEditing(true)
  }

  async function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    // Stay in edit mode if the save failed, so nothing typed is lost.
    if (await onSave(task.id, { title, estimate_min: Number(estimate) })) {
      setEditing(false)
    }
  }

  if (editing) {
    return (
      <li className="task">
        <form className="edit-form" onSubmit={handleSave}>
          <input
            aria-label="Task title"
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
          <button type="submit">Save</button>
          <button type="button" className="link" onClick={() => setEditing(false)}>
            Cancel
          </button>
        </form>
      </li>
    )
  }

  return (
    <li className={done ? 'task done' : 'task'}>
      <label className="task-main">
        <input
          type="checkbox"
          aria-label={`Mark "${task.title}" as done`}
          checked={done}
          onChange={() => onSave(task.id, { status: done ? 'TODO' : 'DONE' })}
        />
        <span className="task-title">{task.title}</span>
      </label>
      {task.status === 'IN_PROGRESS' && <span className="badge">In progress</span>}
      <span className="muted">{task.estimate_min} min</span>
      {!done && canStart && (
        <button type="button" className="link" onClick={() => onStart(task.id)}>
          Start
        </button>
      )}
      <button type="button" className="link" onClick={startEditing}>
        Edit
      </button>
      <button type="button" className="link danger" onClick={() => onDelete(task.id)}>
        Delete
      </button>
    </li>
  )
}

export default TaskItem
