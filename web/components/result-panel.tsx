"use client"

import { DownloadIcon, PlayIcon } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { artifactUrl } from "@/lib/api"
import type { ResultPayload } from "@/lib/types"

const STATUS_LABEL: Record<string, string> = { success: "Built and verified", partial: "Built with issues", failed: "Build failed" }

export function ResultPanel({ projectId, result, running }: { projectId: string; result: ResultPayload | null; running: boolean }) {
  if (!result) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 p-8 text-center text-sm text-muted-foreground">
        {running && <Spinner className="size-5" />}
        <p>{running ? "The finished game will render here: APK, gameplay video and screenshots." : "No result yet."}</p>
      </div>
    )
  }

  const { report } = result
  const video = result.recordings.at(-1)
  const performance = report.playtest?.performance ?? report.device?.performance ?? {}

  return (
    <div className="flex h-full flex-col gap-6 overflow-y-auto p-6">
      <header className="flex flex-wrap items-center gap-3">
        <h2 className="text-xl font-semibold">{report.title}</h2>
        <Badge variant={result.status === "success" ? "default" : "outline"}>{STATUS_LABEL[result.status] ?? result.status}</Badge>
        {result.apk && (
          <Button
            size="sm"
            className="ml-auto"
            nativeButton={false}
            render={<a href={artifactUrl(projectId, "dist", result.apk)} download />}
          >
            <DownloadIcon /> Download APK
          </Button>
        )}
      </header>

      {result.problems.length > 0 && <p className="text-sm text-destructive">Needs attention: {result.problems.join(", ")}</p>}

      {(report.feature_gaps?.length || report.asset_notes?.length) ? (
        <section className="space-y-2 text-sm">
          {report.feature_gaps && report.feature_gaps.length > 0 && (
            <p className="text-muted-foreground">Feature gaps: {report.feature_gaps.join(", ")}</p>
          )}
          {report.asset_notes && report.asset_notes.length > 0 && (
            <ul className="list-disc pl-5 text-muted-foreground">
              {report.asset_notes.slice(0, 6).map((note, index) => (
                <li key={index}>{note}</li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      {video && /\.(webp|gif)$/.test(video) ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img alt="Gameplay" className="max-h-[60vh] w-auto self-center rounded-xl border bg-black" src={artifactUrl(projectId, "recordings", video)} />
      ) : video ? (
        <video controls playsInline className="max-h-[60vh] w-auto self-center rounded-xl border bg-black" src={artifactUrl(projectId, "recordings", video)} />
      ) : (
        <p className="flex items-center gap-2 text-sm text-muted-foreground"><PlayIcon className="size-4" /> No gameplay recording; run the build with a connected phone to capture one.</p>
      )}

      {result.screenshots.length > 0 && (
        <section>
          <h3 className="mb-2 text-sm font-medium text-muted-foreground">Screenshots</h3>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {result.screenshots.filter((name) => !name.startsWith("agent_")).slice(0, 9).map((name) => (
              // eslint-disable-next-line @next/next/no-img-element
              <img key={name} src={artifactUrl(projectId, "screenshots", name)} alt={name} className="w-full rounded-lg border" />
            ))}
          </div>
        </section>
      )}

      <section className="grid gap-4 text-sm sm:grid-cols-2">
        <div>
          <h3 className="mb-2 text-sm font-medium text-muted-foreground">Build</h3>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
            <dt className="text-muted-foreground">Package</dt><dd className="truncate font-mono text-xs">{report.package ?? "-"}</dd>
            <dt className="text-muted-foreground">Engine</dt><dd className="truncate">{report.godot ?? "-"}</dd>
            <dt className="text-muted-foreground">Repairs</dt><dd>{report.repair_attempts}</dd>
            <dt className="text-muted-foreground">LLM calls</dt><dd>{report.llm_usage.calls} ({(report.llm_usage.input_tokens + report.llm_usage.output_tokens).toLocaleString()} tokens)</dd>
            {Object.entries(performance).map(([key, value]) => (
              <div key={key} className="contents"><dt className="text-muted-foreground">{key.replaceAll("_", " ")}</dt><dd>{value}</dd></div>
            ))}
          </dl>
        </div>
        <div>
          <h3 className="mb-2 text-sm font-medium text-muted-foreground">Free assets used</h3>
          {report.assets.length === 0 ? (
            <p className="text-muted-foreground">Primitive meshes only.</p>
          ) : (
            <ul className="flex flex-col gap-1">
              {report.assets.map((asset) => (
                <li key={asset.id} className="flex items-center justify-between gap-2">
                  <a href={asset.source} target="_blank" rel="noreferrer" className="truncate underline-offset-4 hover:underline">{asset.id}</a>
                  <Badge variant="outline">{asset.license}</Badge>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      {report.playtest && (report.playtest.issues.length > 0 || report.playtest.crashes.length > 0) && (
        <section className="text-sm">
          <h3 className="mb-2 text-sm font-medium text-muted-foreground">Playtest findings</h3>
          <ul className="list-disc pl-5">
            {[...report.playtest.issues, ...report.playtest.crashes].map((issue, index) => <li key={index}>{issue}</li>)}
          </ul>
        </section>
      )}
    </div>
  )
}
