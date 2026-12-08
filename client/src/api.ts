// Everything the client needs to talk to the FastAPI server lives here,
// so components never build URLs or call fetch() themselves.

const API_URL = import.meta.env.VITE_API_URL

export type TaskStatus = 'TODO' | 'IN_PROGRESS' | 'DONE'

// Matches TaskRead in server/app/schemas.py.
export type Task = {
  id: number
  title: string
  estimate_min: number
  status: TaskStatus
  created_at: string
}

export type NewTask = {
  title: string
  estimate_min: number
}

export type TaskChanges = Partial<NewTask & { status: TaskStatus }>

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: { 'Content-Type': 'application/json', ...options.headers },
    })
  } catch {
    // fetch() only throws when no response arrived at all (server down, offline, CORS).
    throw new Error("Can't reach the server. Check that the API is running.")
  }

  if (!response.ok) {
    throw new Error(await errorMessage(response))
  }

  // 204 No Content has no body to parse.
  if (response.status === 204) {
    return undefined as T
  }
  return (await response.json()) as T
}

// FastAPI sends {"detail": "..."} for 404s and {"detail": [{msg, loc}, ...]} for 422s.
async function errorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json()
    if (typeof body.detail === 'string') {
      return body.detail
    }
    if (Array.isArray(body.detail)) {
      return body.detail
        .map((error: { loc: string[]; msg: string }) => `${error.loc.at(-1)}: ${error.msg}`)
        .join(', ')
    }
  } catch {
    // The body wasn't JSON; fall through to the generic message.
  }
  return `Request failed (${response.status})`
}

export function listTasks(): Promise<Task[]> {
  return request<Task[]>('/tasks')
}

export function createTask(task: NewTask): Promise<Task> {
  return request<Task>('/tasks', { method: 'POST', body: JSON.stringify(task) })
}

export function updateTask(id: number, changes: TaskChanges): Promise<Task> {
  return request<Task>(`/tasks/${id}`, { method: 'PATCH', body: JSON.stringify(changes) })
}

export function deleteTask(id: number): Promise<void> {
  return request<void>(`/tasks/${id}`, { method: 'DELETE' })
}
