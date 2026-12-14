"use client"

import { CheckIcon, CircleAlertIcon, SmartphoneIcon } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Bubble, BubbleContent } from "@/components/ui/bubble"
import { Button } from "@/components/ui/button"
import { Marker, MarkerContent, MarkerIcon } from "@/components/ui/marker"
import { Message, MessageContent } from "@/components/ui/message"
import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from "@/components/ui/message-scroller"
import { Spinner } from "@/components/ui/spinner"
import { artifactUrl } from "@/lib/api"
import { TOOL_VERBS } from "@/lib/project-state"
import type { DeviceStep, Question, ThreadItem } from "@/lib/types"
import { cn } from "@/lib/utils"

function ToolMarker({ item }: { item: Extract<ThreadItem, { kind: "tool" }> }) {
  const [active, done] = TOOL_VERBS[item.name] ?? [`Running ${item.name}`, `Ran ${item.name}`]
  return (
    <Marker>
      <MarkerIcon>
        {item.status === "running" ? <Spinner /> : item.status === "failed" ? <CircleAlertIcon /> : <CheckIcon />}
      </MarkerIcon>
      <MarkerContent>
        {item.status === "running" ? active : done}
        {item.target && <span className="ml-1.5 font-mono text-xs text-muted-foreground">{item.target}</span>}
      </MarkerContent>
    </Marker>
  )
}

function QuestionCard({ question, answer, onAnswer }: { question: Question; answer?: string; onAnswer: (value: string) => void }) {
  return (
    <div className="flex w-full max-w-md flex-col gap-3 rounded-xl border bg-card p-4">
      <div>
        <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{question.dimension}</p>
        <p className="mt-1 text-sm font-medium">{question.question}</p>
      </div>
      <div className="flex flex-col gap-2">
        {question.options.map((option, index) => (
          <Button
            key={option}
            variant={answer === option ? "default" : "outline"}
            className="h-auto justify-start whitespace-normal py-2 text-left"
            disabled={answer !== undefined}
            onClick={() => onAnswer(option)}
          >
            <span className="mr-2 text-muted-foreground">{String.fromCharCode(65 + index)}</span>
            {option}
          </Button>
        ))}
      </div>
    </div>
  )
}

function DeviceStepRow({ projectId, step }: { projectId: string; step: DeviceStep }) {
  return (
    <div className="flex w-full max-w-md items-start gap-3 rounded-xl border bg-card p-3 text-sm">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={artifactUrl(projectId, "screenshots", step.screenshot)} alt="" className="h-24 w-auto rounded-md border" />
      <div className="min-w-0">
        <p className="flex items-center gap-1.5 font-medium">
          <SmartphoneIcon className="size-3.5" /> Step {step.index}: {step.action}
        </p>
        <p className="text-xs text-muted-foreground">{step.reflection || step.thought}</p>
        {step.issue && <p className="mt-1 text-xs text-destructive">{step.issue}</p>}
      </div>
    </div>
  )
}

export function Thread({ projectId, items, onAnswer, footer }: { projectId: string; items: ThreadItem[]; onAnswer: (value: string) => void; footer?: React.ReactNode }) {
  return (
    <MessageScrollerProvider>
      <MessageScroller className="flex-1">
        <MessageScrollerViewport>
          <MessageScrollerContent className="mx-auto flex w-full max-w-3xl flex-col gap-3 px-4 py-6">
            {items.map((item) => (
              <MessageScrollerItem key={`${item.kind}-${item.seq}`} messageId={`${item.kind}-${item.seq}`}>
                {item.kind === "message" ? (
                  <Message align={item.role === "user" ? "end" : "start"}>
                    <MessageContent>
                      <Bubble variant={item.role === "user" ? "secondary" : "ghost"} align={item.role === "user" ? "end" : "start"}>
                        <BubbleContent className={cn("whitespace-pre-wrap", item.role === "assistant" && "text-sm")}>{renderBold(item.text)}</BubbleContent>
                      </Bubble>
                    </MessageContent>
                  </Message>
                ) : item.kind === "tool" ? (
                  <ToolMarker item={item} />
                ) : item.kind === "question" ? (
                  <QuestionCard question={item.question} answer={item.answer} onAnswer={onAnswer} />
                ) : item.kind === "device" ? (
                  <DeviceStepRow projectId={projectId} step={item.step} />
                ) : (
                  <Alert>
                    <CircleAlertIcon />
                    <AlertTitle>Something went wrong</AlertTitle>
                    <AlertDescription>{item.message}</AlertDescription>
                  </Alert>
                )}
              </MessageScrollerItem>
            ))}
          </MessageScrollerContent>
        </MessageScrollerViewport>
        <MessageScrollerButton />
      </MessageScroller>
      {footer}
    </MessageScrollerProvider>
  )
}

function renderBold(text: string): React.ReactNode {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, index) => (part.startsWith("**") ? <strong key={index}>{part.slice(2, -2)}</strong> : part))
}
