import type { AppConfig, DeviceInfo, Project } from "@/lib/types"

export const BACKEND = process.env.NEXT_PUBLIC_BACKEND_URL ?? "http://127.0.0.1:8000"
export const WS_BACKEND = BACKEND.replace(/^http/, "ws")

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BACKEND}${path}`, {
    ...init,
    headers: { "content-type": "application/json", ...init?.headers },
  })
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}))
    throw new Error(detail.detail ?? `${response.status} ${response.statusText}`)
  }
  return response.json() as Promise<T>
}

export const api = {
  config: () => request<AppConfig>("/api/config"),
  devices: () => request<DeviceInfo[]>("/api/devices"),
  wifi: (body: { serial?: string; host?: string; port?: number } = {}) =>
    request<{ serial: string; host?: string; warning?: string | null; transport?: string }>("/api/devices/wifi", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  projects: () => request<Project[]>("/api/projects"),
  project: (id: string) => request<Project>(`/api/projects/${id}`),
  createProject: (prompt: string, options: Record<string, unknown>, durable = false) =>
    request<Project>("/api/projects", { method: "POST", body: JSON.stringify({ prompt, options, durable }) }),
  answer: (id: string, answer: string) =>
    request(`/api/projects/${id}/answers`, { method: "POST", body: JSON.stringify({ answer }) }),
  message: (id: string, text: string) =>
    request(`/api/projects/${id}/messages`, { method: "POST", body: JSON.stringify({ text }) }),
  cancel: (id: string) => request(`/api/projects/${id}/cancel`, { method: "POST" }),
  resume: (id: string) => request<Project>(`/api/projects/${id}/resume`, { method: "POST" }),
  install: (serial: string, projectId: string) =>
    request<{ package: string }>(`/api/devices/${encodeURIComponent(serial)}/install`, { method: "POST", body: JSON.stringify({ project_id: projectId }) }),
  record: (serial: string, projectId: string, seconds = 15) =>
    request<{ name: string }>(`/api/devices/${encodeURIComponent(serial)}/record`, { method: "POST", body: JSON.stringify({ project_id: projectId, seconds }) }),
  artifacts: (id: string, kind: string) => request<string[]>(`/api/projects/${id}/artifacts/${kind}`),
}

export function artifactUrl(projectId: string, kind: string, name: string): string {
  return `${BACKEND}/api/projects/${projectId}/artifacts/${kind}/${encodeURIComponent(name)}`
}

export function eventsUrl(projectId: string): string {
  return `${BACKEND}/api/projects/${projectId}/events`
}
