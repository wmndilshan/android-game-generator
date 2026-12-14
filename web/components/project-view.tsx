"use client"

import { ArrowLeftIcon } from "lucide-react"
import Link from "next/link"
import { useEffect, useMemo, useState, useTransition } from "react"

import { BuildPanel } from "@/components/build-panel"
import { ChatComposer } from "@/components/chat-composer"
import { DevicePanel } from "@/components/device-panel"
import { PlanCard } from "@/components/plan-card"
import { QualityPanel } from "@/components/quality-panel"
import { ResultPanel } from "@/components/result-panel"
import { Thread } from "@/components/thread"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useProject } from "@/hooks/use-project"
import { api } from "@/lib/api"

const ACTIVE = ["queued", "running"]
const RESUMABLE = ["failed", "cancelled", "partial"]

export function ProjectView({ projectId }: { projectId: string }) {
  const { state, project, connected } = useProject(projectId)
  const [draft, setDraft] = useState("")
  const [tab, setTab] = useState<string>("device")
  const [resumeError, setResumeError] = useState<string | null>(null)
  const [resuming, startResume] = useTransition()
  const running = ACTIVE.includes(state.status)
  const pendingQuestion = useMemo(() => state.items.some((item) => item.kind === "question" && item.answer === undefined), [state.items])
  const deviceSerial = typeof project?.options?.device_serial === "string" ? project.options.device_serial : undefined
  const title = state.title || project?.title || "Loading…"
  const canResume = Boolean(project && project.mode === "local" && RESUMABLE.includes(state.status) && !running)

  useEffect(() => {
    if (state.result) setTab("result")
  }, [state.result])

  return (
    <div className="flex h-svh flex-col">
      <header className="flex h-12 shrink-0 items-center gap-3 border-b px-4">
        <Link href="/" className="text-muted-foreground hover:text-foreground" aria-label="Back to games">
          <ArrowLeftIcon className="size-4" />
        </Link>
        <h1 className="truncate text-sm font-medium">{title}</h1>
        <Badge variant={state.status === "success" ? "default" : "outline"}>{state.status}</Badge>
        {!connected && <span className="text-xs text-muted-foreground">reconnecting…</span>}
        {canResume && (
          <Button
            size="sm"
            variant="outline"
            className="ml-auto"
            disabled={resuming}
            onClick={() => {
              setResumeError(null)
              startResume(async () => {
                try {
                  await api.resume(projectId)
                } catch (cause) {
                  setResumeError(cause instanceof Error ? cause.message : "Could not resume")
                }
              })
            }}
          >
            {resuming ? "Resuming…" : "Resume"}
          </Button>
        )}
      </header>
      {resumeError && <p className="border-b px-4 py-2 text-sm text-destructive">{resumeError}</p>}

      <ResizablePanelGroup orientation="horizontal" className="min-h-0 flex-1">
        <ResizablePanel defaultSize="40%" minSize="25%">
          <div className="flex h-full flex-col">
            <div className="shrink-0 px-4 pt-4">
              <PlanCard plan={state.plan} node={state.node} waitingOnAnswers={pendingQuestion} />
            </div>
            <Thread
              projectId={projectId}
              items={state.items}
              onAnswer={(value) => void api.answer(projectId, value)}
              footer={
                <div className="mx-auto w-full max-w-3xl shrink-0 px-4 pb-4">
                  <ChatComposer
                    value={draft}
                    onValueChange={setDraft}
                    onSubmit={(text) => {
                      setDraft("")
                      void api.message(projectId, text)
                    }}
                    onStop={() => void api.cancel(projectId)}
                    streaming={running}
                    disabled={(running && !state.result) || pendingQuestion}
                    placeholder={pendingQuestion ? "Pick an answer above…" : running ? "Working…" : "Ask for a change…"}
                  />
                </div>
              }
            />
          </div>
        </ResizablePanel>
        <ResizableHandle withHandle />
        <ResizablePanel defaultSize="60%" minSize="30%">
          <Tabs value={tab} onValueChange={(value) => setTab(String(value))} className="h-full gap-0">
            <div className="flex h-11 shrink-0 items-center border-b px-3">
              <TabsList>
                <TabsTrigger value="device">Device</TabsTrigger>
                <TabsTrigger value="quality">Quality</TabsTrigger>
                <TabsTrigger value="build">Build</TabsTrigger>
                <TabsTrigger value="result">Result</TabsTrigger>
              </TabsList>
            </div>
            <TabsContent value="device" className="min-h-0 flex-1" keepMounted>
              <DevicePanel projectId={projectId} preferredSerial={deviceSerial} />
            </TabsContent>
            <TabsContent value="quality" className="min-h-0 flex-1">
              <QualityPanel projectId={projectId} rounds={state.rounds} findings={state.findings} running={running} />
            </TabsContent>
            <TabsContent value="build" className="min-h-0 flex-1">
              <BuildPanel
                plan={state.plan}
                items={state.items}
                buildProgress={state.buildProgress}
                finishedNodes={state.finishedNodes}
                node={state.node}
              />
            </TabsContent>
            <TabsContent value="result" className="min-h-0 flex-1">
              <ResultPanel projectId={projectId} result={state.result} running={running} />
            </TabsContent>
          </Tabs>
        </ResizablePanel>
      </ResizablePanelGroup>
    </div>
  )
}
