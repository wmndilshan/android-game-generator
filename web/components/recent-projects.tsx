"use client"

import Link from "next/link"
import { useEffect, useState } from "react"

import { Badge } from "@/components/ui/badge"
import { api } from "@/lib/api"
import type { Project } from "@/lib/types"

export function RecentProjects() {
  const [projects, setProjects] = useState<Project[]>([])

  useEffect(() => {
    api.projects().then(setProjects).catch(() => undefined)
  }, [])

  if (projects.length === 0) return null

  return (
    <section className="mx-auto w-full max-w-2xl px-4 pb-12">
      <h2 className="mb-3 text-sm font-medium text-muted-foreground">Recent games</h2>
      <ul className="flex flex-col gap-2">
        {projects.slice(0, 8).map((project) => (
          <li key={project.id}>
            <Link href={`/projects/${project.id}`} className="flex items-center justify-between gap-3 rounded-xl border bg-card px-4 py-3 text-sm transition-colors hover:bg-accent">
              <span className="truncate">{project.title}</span>
              <Badge variant={project.status === "success" ? "default" : "outline"}>{project.status}</Badge>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}
