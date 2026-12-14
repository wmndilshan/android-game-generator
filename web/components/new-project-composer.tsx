"use client"

import { useRouter } from "next/navigation"
import { useEffect, useState, useTransition } from "react"

import { ChatComposer } from "@/components/chat-composer"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api } from "@/lib/api"
import { suggestions } from "@/lib/suggestions"
import type { AppConfig, DeviceInfo } from "@/lib/types"

export function NewProjectComposer() {
  const router = useRouter()
  const [prompt, setPrompt] = useState("")
  const [device, setDevice] = useState("")
  const [depth, setDepth] = useState("auto")
  const [devices, setDevices] = useState<DeviceInfo[]>([])
  const [config, setConfig] = useState<AppConfig | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [pending, startTransition] = useTransition()

  useEffect(() => {
    api.config().then(setConfig).catch(() => setError("Cannot reach the backend. Start it with `gamefactory serve`."))
    api.devices().then((list) => {
      const ready = list.filter((d) => d.state === "device")
      setDevices(ready)
      if (ready.length === 1) setDevice(ready[0].serial)
    }).catch(() => undefined)
  }, [])

  function start(text: string) {
    setError(null)
    startTransition(async () => {
      try {
        const offline = config ? config.llm === null : false
        const project = await api.createProject(text, {
          use_device: Boolean(device),
          device_serial: device || undefined,
          offline,
          // Clarify in the thread when an LLM is available; skip when offline/template.
          interactive: !offline,
          playtest_steps: 12,
          depth,
        })
        router.push(`/projects/${project.id}`)
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : "Could not start the project")
      }
    })
  }

  return (
    <>
      <ChatComposer
        value={prompt}
        onValueChange={setPrompt}
        onSubmit={start}
        disabled={pending}
        addon={
          <>
            <NativeSelect value={depth} onChange={(event) => setDepth(event.target.value)} className="w-36" aria-label="Planning depth">
              <NativeSelectOption value="auto">Depth: auto</NativeSelectOption>
              <NativeSelectOption value="standard">Depth: kit</NativeSelectOption>
              <NativeSelectOption value="deep">Depth: systems</NativeSelectOption>
            </NativeSelect>
            <NativeSelect value={device} onChange={(event) => setDevice(event.target.value)} className="w-52" aria-label="Test device">
              <NativeSelectOption value="">Build only, no phone</NativeSelectOption>
              {devices.map((d) => (
                <NativeSelectOption key={d.serial} value={d.serial}>
                  Test on {d.model ?? d.serial}
                </NativeSelectOption>
              ))}
            </NativeSelect>
            {config && config.llm === null && <Badge variant="outline">no LLM key: template game</Badge>}
          </>
        }
      />
      {error && <p className="text-sm text-destructive">{error}</p>}
      <div className="flex flex-wrap justify-center gap-2">
        {suggestions.map((suggestion) => (
          <Button
            key={suggestion.label}
            variant="outline"
            size="sm"
            className="rounded-full font-normal text-muted-foreground"
            disabled={pending}
            onClick={() => {
              setPrompt(suggestion.prompt)
              start(suggestion.prompt)
            }}
          >
            <suggestion.icon />
            {suggestion.label}
          </Button>
        ))}
      </div>
    </>
  )
}
