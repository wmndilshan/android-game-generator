"use client"

import { CheckIcon, ChevronDownIcon, CircleAlertIcon, CircleDashedIcon, MinusIcon } from "lucide-react"
import { useState } from "react"

import { Progress } from "@/components/ui/progress"
import { Spinner } from "@/components/ui/spinner"
import { progressOf } from "@/lib/project-state"
import type { Todo } from "@/lib/types"
import { cn } from "@/lib/utils"

function StatusIcon({ status }: { status: Todo["status"] }) {
  switch (status) {
    case "running":
      return <Spinner className="size-4 text-primary" />
    case "done":
      return <CheckIcon className="size-4 text-emerald-600" />
    case "failed":
      return <CircleAlertIcon className="size-4 text-destructive" />
    case "skipped":
      return <MinusIcon className="size-4 text-muted-foreground" />
    default:
      return <CircleDashedIcon className="size-4 text-muted-foreground" />
  }
}

export function PlanCard({ plan, node, waitingOnAnswers = false }: { plan: Todo[]; node: string | null; waitingOnAnswers?: boolean }) {
  const [manual, setManual] = useState<boolean | null>(null)
  const { done, total, percent } = progressOf(plan)
  const open = manual ?? !(total > 0 && done === total)
  if (plan.length === 0 && !waitingOnAnswers && !node) return null
  const active = plan.find((todo) => todo.status === "running")
  const subtitle = waitingOnAnswers
    ? "Answer the questions below to continue"
    : active
      ? active.title
      : done === total && total > 0
        ? "All steps finished"
        : node
          ? `Working on ${node.replace(/_/g, " ")}`
          : "Waiting"

  return (
    <div className="rounded-xl border bg-card text-sm shadow-xs">
      <button type="button" onClick={() => setManual(!open)} className="flex w-full items-center gap-3 px-4 py-3 text-left">
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <span className="font-medium">Plan</span>
            <span className="text-xs text-muted-foreground">{total ? `${done}/${total}` : waitingOnAnswers ? "clarify" : "…"}</span>
          </div>
          <p className="truncate text-xs text-muted-foreground">{subtitle}</p>
        </div>
        <ChevronDownIcon className={cn("size-4 text-muted-foreground transition-transform", open && "rotate-180")} />
      </button>
      <Progress value={percent} className="px-4 pb-3" />
      {open && (
        <ol className="flex flex-col gap-1 border-t px-2 py-2">
          {plan.map((todo) => (
            <li key={todo.id} className={cn("flex items-start gap-3 rounded-lg px-2 py-1.5", todo.status === "running" && "bg-accent")}>
              <span className="mt-0.5"><StatusIcon status={todo.status} /></span>
              <div className="min-w-0">
                <p className={cn(todo.status === "done" && "text-muted-foreground line-through decoration-muted-foreground/40", todo.status === "skipped" && "text-muted-foreground")}>{todo.title}</p>
                {todo.detail && (todo.status === "failed" || todo.status === "skipped" || todo.status === "running") && (
                  <p className="text-xs text-muted-foreground">{todo.detail}</p>
                )}
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
