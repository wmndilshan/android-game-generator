import type { ArtRound, Finding, ResultPayload, ServerEvent, ThreadItem, Todo } from "@/lib/types"

export interface BuildProgress {
  stage: string
  detail?: string
  size_mb?: number
  package?: string
  serial?: string
}

export interface FinishedNode {
  node: string
  log: string[]
}

export interface ProjectState {
  items: ThreadItem[]
  plan: Todo[]
  status: string
  node: string | null
  title: string
  result: ResultPayload | null
  screenshots: { name: string; kind: string }[]
  rounds: ArtRound[]
  findings: Finding[]
  buildProgress: BuildProgress | null
  finishedNodes: FinishedNode[]
  lastSeq: number
}

export const initialState: ProjectState = {
  items: [],
  plan: [],
  status: "queued",
  node: null,
  title: "",
  result: null,
  screenshots: [],
  rounds: [],
  findings: [],
  buildProgress: null,
  finishedNodes: [],
  lastSeq: 0,
}

export function progressOf(plan: Todo[]): { done: number; total: number; percent: number } {
  const done = plan.filter((todo) => ["done", "failed", "skipped"].includes(todo.status)).length
  return { done, total: plan.length, percent: plan.length ? Math.round((done / plan.length) * 100) : 0 }
}

export function reduce(state: ProjectState, event: ServerEvent): ProjectState {
  if (event.seq <= state.lastSeq) return state
  const next: ProjectState = { ...state, lastSeq: event.seq }
  const p = event.payload

  switch (event.type) {
    case "message":
      next.items = [...state.items, { kind: "message", seq: event.seq, role: p.role === "user" ? "user" : "assistant", text: p.text }]
      break
    case "status":
      next.status = p.status
      break
    case "project.updated":
      if (typeof p.title === "string" && p.title.trim()) next.title = p.title.trim()
      break
    case "plan.created":
      next.plan = p.todos
      break
    case "todo.updated":
      next.plan = state.plan.map((todo) => (todo.id === p.id ? { ...todo, status: p.status, detail: p.detail ?? todo.detail } : todo))
      break
    case "node.started":
      next.node = p.node
      break
    case "node.finished": {
      const log = Array.isArray(p.log) ? p.log.map(String) : []
      next.finishedNodes = [...state.finishedNodes, { node: String(p.node ?? ""), log }].slice(-24)
      if (state.node === p.node) next.node = null
      break
    }
    case "build.progress":
      next.buildProgress = {
        stage: String(p.stage ?? "working"),
        detail: typeof p.detail === "string" ? p.detail : undefined,
        size_mb: typeof p.size_mb === "number" ? p.size_mb : undefined,
        package: typeof p.package === "string" ? p.package : undefined,
        serial: typeof p.serial === "string" ? p.serial : undefined,
      }
      break
    case "tool.started":
      next.items = [...state.items, { kind: "tool", seq: event.seq, id: p.id, name: p.name, target: p.target ?? "", status: "running" }]
      break
    case "tool.finished":
      next.items = state.items.map((item) =>
        item.kind === "tool" && item.id === p.id ? { ...item, status: p.ok ? "done" : "failed", summary: p.summary } : item
      )
      break
    case "question.asked":
      next.items = [...state.items, { kind: "question", seq: event.seq, question: p as never }]
      break
    case "question.answered": {
      const index = [...state.items].reverse().findIndex((item) => item.kind === "question" && item.answer === undefined)
      if (index >= 0) {
        const at = state.items.length - 1 - index
        next.items = state.items.map((item, i) => (i === at && item.kind === "question" ? { ...item, answer: p.answer } : item))
      }
      break
    }
    case "device.step":
      next.items = [...state.items, { kind: "device", seq: event.seq, step: p as never }]
      break
    case "screenshot":
      if (!state.screenshots.some((shot) => shot.name === p.name)) next.screenshots = [...state.screenshots, { name: p.name, kind: p.kind }]
      break
    case "art.round":
      if (!state.rounds.some((r) => r.round === p.round)) next.rounds = [...state.rounds, p as ArtRound]
      break
    case "finding.created":
      next.findings = [...state.findings.filter((f) => f.id !== p.id), p as Finding]
      break
    case "finding.updated":
      next.findings = state.findings.map((f) => (f.id === p.id ? { ...f, ...(p as Finding) } : f))
      break
    case "result.ready":
      next.result = p as ResultPayload
      break
    case "error":
      next.items = [...state.items, { kind: "error", seq: event.seq, message: p.message }]
      break
  }
  return next
}

export const TOOL_VERBS: Record<string, [string, string]> = {
  list_files: ["Listing", "Listed"],
  read_file: ["Reading", "Read"],
  write_file: ["Writing", "Wrote"],
  replace_text: ["Editing", "Edited"],
  delete_file: ["Deleting", "Deleted"],
  validate_project: ["Validating project", "Validated project"],
  search_assets: ["Searching assets", "Searched assets"],
  install_asset: ["Installing asset", "Installed asset"],
  download_url_asset: ["Downloading asset", "Downloaded asset"],
  web_search: ["Searching the web", "Searched the web"],
  fetch_page: ["Reading page", "Read page"],
  generate_sfx: ["Synthesizing sound", "Synthesized sound"],
  generate_texture: ["Generating texture", "Generated texture"],
  update_todo: ["Updating plan", "Updated plan"],
}
