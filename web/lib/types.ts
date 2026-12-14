export type TodoStatus = "pending" | "running" | "done" | "failed" | "skipped"

export interface Todo {
  id: string
  title: string
  kind: string
  status: TodoStatus
  detail?: string
}

export interface ServerEvent {
  seq: number
  type: string
  payload: Record<string, any> // eslint-disable-line @typescript-eslint/no-explicit-any
  ts: number
}

export interface Project {
  id: string
  title: string
  prompt: string
  status: string
  mode: string
  running?: boolean
  options: Record<string, unknown>
}

export interface DeviceInfo {
  serial: string
  state: string
  emulator: boolean
  transport?: "wifi" | "usb"
  model?: string
  android?: string
  width?: number
  height?: number
}

export interface AppConfig {
  llm: string | null
  search: boolean
  devices: Record<string, string>
}

export interface Question {
  dimension: string
  question: string
  options: string[]
}

export interface DeviceStep {
  index: number
  goal?: string
  reflection: string
  plan: string
  sub_goal: string
  thought: string
  action: string
  status: string
  issue?: string | null
  screenshot: string
  answer?: string
  error?: string
}

export interface ResultPayload {
  status: string
  problems: string[]
  apk: string | null
  screenshots: string[]
  recordings: string[]
  report: {
    title: string
    package?: string
    godot?: string
    template?: string
    assets: { id: string; license: string; source: string }[]
    feature_gaps?: string[]
    asset_notes?: string[]
    playtest?: { mode: string; issues: string[]; crashes: string[]; performance?: Record<string, number>; actions?: string[] }
    device?: { model?: string; performance?: Record<string, number> }
    repair_attempts: number
    llm_usage: { calls: number; input_tokens: number; output_tokens: number }
  }
}

export type ThreadItem =
  | { kind: "message"; seq: number; role: "user" | "assistant"; text: string }
  | { kind: "tool"; seq: number; id: string; name: string; target: string; status: "running" | "done" | "failed"; summary?: string }
  | { kind: "device"; seq: number; step: DeviceStep }
  | { kind: "question"; seq: number; question: Question; answer?: string }
  | { kind: "error"; seq: number; message: string }

export interface ArtRound {
  round: number
  score: number
  shots: string[]
  summary: Record<string, number>
}

export interface Finding {
  id: string
  category: string
  severity: "high" | "medium" | "low"
  title: string
  fix_hint: string
  status: "open" | "fixed" | "reverted" | "wontfix"
  evidence: Record<string, number>
  round: number
}
