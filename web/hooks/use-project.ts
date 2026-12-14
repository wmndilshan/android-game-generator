"use client"

import { useEffect, useReducer, useState } from "react"

import { api, eventsUrl } from "@/lib/api"
import { initialState, reduce } from "@/lib/project-state"
import type { Project, ServerEvent } from "@/lib/types"

export function useProject(projectId: string) {
  const [state, dispatch] = useReducer(reduce, initialState)
  const [project, setProject] = useState<Project | null>(null)
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    api.project(projectId).then(setProject).catch(() => setProject(null))
  }, [projectId, state.status])

  useEffect(() => {
    // EventSource reconnects on its own and resends the last seen id, so a
    // dropped connection or a reload replays from the server's event log.
    const source = new EventSource(eventsUrl(projectId))
    source.onopen = () => setConnected(true)
    source.onerror = () => setConnected(false)
    source.onmessage = (message) => dispatch(JSON.parse(message.data) as ServerEvent)
    return () => source.close()
  }, [projectId])

  return { state, project, connected }
}
