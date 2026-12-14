"use client"

import { CheckIcon, CircleAlertIcon, RotateCcwIcon, SparklesIcon } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { artifactUrl } from "@/lib/api"
import type { ArtRound, Finding } from "@/lib/types"
import { cn } from "@/lib/utils"

const METRICS: [string, string][] = [
  ["mean_luma", "Brightness"],
  ["contrast", "Contrast"],
  ["flat_ratio", "Flat areas"],
  ["edge_density", "Detail"],
  ["saturation", "Saturation"],
]

function StatusBadge({ status }: { status: Finding["status"] }) {
  if (status === "fixed")
    return (
      <Badge variant="outline" className="gap-1 text-emerald-700">
        <CheckIcon className="size-3" /> fixed
      </Badge>
    )
  if (status === "reverted")
    return (
      <Badge variant="outline" className="gap-1">
        <RotateCcwIcon className="size-3" /> reverted
      </Badge>
    )
  return (
    <Badge variant="outline" className="gap-1">
      <CircleAlertIcon className="size-3" /> {status}
    </Badge>
  )
}

export function QualityPanel({ projectId, rounds, findings, running }: { projectId: string; rounds: ArtRound[]; findings: Finding[]; running: boolean }) {
  if (rounds.length === 0) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 p-8 text-center text-sm text-muted-foreground">
        <SparklesIcon className="size-5" />
        <p>{running ? "The art pass renders the game, measures the frames and improves them. Rounds appear here." : "No art pass was run for this game."}</p>
      </div>
    )
  }
  const first = rounds[0]
  const last = rounds[rounds.length - 1]

  return (
    <div className="flex h-full flex-col gap-6 overflow-y-auto p-6 text-sm">
      <header className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold">Art pass</h2>
        <Badge>quality {first.score.toFixed(2)} → {last.score.toFixed(2)}</Badge>
        <span className="text-muted-foreground">{rounds.length} render{rounds.length > 1 ? "s" : ""}</span>
      </header>

      <section className="flex flex-col gap-5">
        {rounds.map((round) => (
          <div key={round.round} className="rounded-xl border bg-card p-4">
            <div className="mb-3 flex items-center justify-between">
              <span className="font-medium">Round {round.round}</span>
              <span className="text-xs text-muted-foreground">score {round.score.toFixed(2)}</span>
            </div>
            <div className="grid grid-cols-3 gap-2">
              {round.shots.map((name) => (
                // eslint-disable-next-line @next/next/no-img-element
                <img key={name} src={artifactUrl(projectId, "art", name)} alt={name} className="w-full rounded-md border" />
              ))}
            </div>
            <dl className="mt-3 grid grid-cols-5 gap-2 text-xs">
              {METRICS.map(([key, label]) => (
                <div key={key}>
                  <dt className="text-muted-foreground">{label}</dt>
                  <dd className={cn("font-mono", key === "flat_ratio" && round.summary[key] > 0.88 && "text-destructive")}>{round.summary[key]?.toFixed(2)}</dd>
                </div>
              ))}
            </dl>
          </div>
        ))}
      </section>

      <section>
        <h3 className="mb-2 font-medium text-muted-foreground">Findings</h3>
        {findings.length === 0 ? (
          <p className="text-muted-foreground">Nothing to fix.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {findings.map((finding) => (
              <li key={finding.id} className="rounded-lg border p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">{finding.title}</span>
                  <StatusBadge status={finding.status} />
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {finding.category} · {finding.severity} · {Object.entries(finding.evidence).map(([k, v]) => `${k}=${v}`).join(", ")}
                </p>
                <p className="mt-1 text-xs">{finding.fix_hint}</p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
