"use client"

import { CheckIcon, CircleAlertIcon, CircleDashedIcon } from "lucide-react"

import { Spinner } from "@/components/ui/spinner"
import type { BuildProgress, FinishedNode } from "@/lib/project-state"
import type { ThreadItem, Todo } from "@/lib/types"

export function BuildPanel({
  plan,
  items,
  buildProgress,
  finishedNodes,
  node,
}: {
  plan: Todo[]
  items: ThreadItem[]
  buildProgress?: BuildProgress | null
  finishedNodes?: FinishedNode[]
  node?: string | null
}) {
  const tools = items.filter((item): item is Extract<ThreadItem, { kind: "tool" }> => item.kind === "tool")
  const stages = plan.filter((todo) => todo.kind !== "feature")
  const recent = (finishedNodes ?? []).slice(-8).reverse()
  return (
    <div className="flex h-full flex-col gap-6 overflow-y-auto p-6 text-sm">
      <section>
        <h3 className="mb-2 font-medium text-muted-foreground">Pipeline</h3>
        <ol className="flex flex-col gap-1.5">
          {stages.map((todo) => (
            <li key={todo.id} className="flex items-center gap-3">
              {todo.status === "running" ? <Spinner /> : todo.status === "done" ? <CheckIcon className="size-4 text-emerald-600" /> : todo.status === "failed" ? <CircleAlertIcon className="size-4 text-destructive" /> : <CircleDashedIcon className="size-4 text-muted-foreground" />}
              <span>{todo.title}</span>
              {todo.detail && <span className="truncate text-xs text-muted-foreground">{todo.detail}</span>}
            </li>
          ))}
        </ol>
      </section>
      {(buildProgress || node) && (
        <section>
          <h3 className="mb-2 font-medium text-muted-foreground">Build progress</h3>
          <div className="rounded-md border px-3 py-2 text-xs">
            {node && (
              <p className="text-muted-foreground">
                Current node: <span className="font-mono text-foreground">{node}</span>
              </p>
            )}
            {buildProgress && (
              <p className="mt-1">
                <span className="font-medium">{buildProgress.stage}</span>
                {buildProgress.detail ? ` — ${buildProgress.detail}` : ""}
                {typeof buildProgress.size_mb === "number" ? ` (${buildProgress.size_mb} MB)` : ""}
              </p>
            )}
          </div>
        </section>
      )}
      {recent.length > 0 && (
        <section>
          <h3 className="mb-2 font-medium text-muted-foreground">Recent nodes</h3>
          <ul className="flex flex-col gap-2 font-mono text-xs">
            {recent.map((entry, index) => (
              <li key={`${entry.node}-${index}`} className="rounded-md border px-3 py-2">
                <div className="font-sans text-sm font-medium">{entry.node}</div>
                {entry.log.map((line) => (
                  <div key={line} className="truncate text-muted-foreground">
                    {line}
                  </div>
                ))}
              </li>
            ))}
          </ul>
        </section>
      )}
      <section>
        <h3 className="mb-2 font-medium text-muted-foreground">Agent activity ({tools.length} tool calls)</h3>
        <ul className="flex flex-col gap-1 font-mono text-xs">
          {tools.slice(-40).reverse().map((tool) => (
            <li key={tool.id} className="flex gap-2">
              <span className={tool.status === "failed" ? "text-destructive" : "text-muted-foreground"}>{tool.status === "running" ? "…" : tool.status === "failed" ? "✗" : "✓"}</span>
              <span>{tool.name}</span>
              <span className="truncate text-muted-foreground">{tool.target}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
