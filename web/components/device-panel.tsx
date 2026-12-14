"use client"

import { CameraIcon, CircleIcon, DownloadIcon, HomeIcon, PlugIcon, SquareIcon, TriangleIcon, VideoIcon, WifiIcon } from "lucide-react"
import { useCallback, useEffect, useRef, useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Spinner } from "@/components/ui/spinner"
import { api, BACKEND, WS_BACKEND } from "@/lib/api"
import type { DeviceInfo } from "@/lib/types"

const FLAG_CONFIG = 1
const FLAG_KEY = 2
const FLAG_JPEG = 0x80

function codecFromSps(config: Uint8Array): string {
  for (let i = 0; i + 4 < config.length; i++) {
    if (config[i] === 0 && config[i + 1] === 0 && (config[i + 2] === 1 || (config[i + 2] === 0 && config[i + 3] === 1))) {
      const offset = i + (config[i + 2] === 1 ? 3 : 4)
      if ((config[offset] & 0x1f) === 7) {
        const hex = (value: number) => value.toString(16).padStart(2, "0")
        return `avc1.${hex(config[offset + 1])}${hex(config[offset + 2])}${hex(config[offset + 3])}`
      }
    }
  }
  return "avc1.42E01E"
}

function concat(a: Uint8Array, b: Uint8Array): Uint8Array {
  const out = new Uint8Array(a.length + b.length)
  out.set(a)
  out.set(b, a.length)
  return out
}

type Status = "idle" | "connecting" | "live" | "error"

export function DevicePanel({ projectId, preferredSerial }: { projectId: string; preferredSerial?: string }) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const socketRef = useRef<WebSocket | null>(null)
  const [devices, setDevices] = useState<DeviceInfo[]>([])
  const [serial, setSerial] = useState(preferredSerial ?? "")
  const [status, setStatus] = useState<Status>("idle")
  const [transport, setTransport] = useState<string>("")
  const [notice, setNotice] = useState<string>("")
  const [busy, setBusy] = useState<string>("")

  useEffect(() => {
    if (preferredSerial) setSerial(preferredSerial)
  }, [preferredSerial])

  useEffect(() => {
    let cancelled = false
    const load = () =>
      api.devices().then((list) => {
        if (cancelled) return
        setDevices(list)
        setSerial((current) => current || preferredSerial || list.find((d) => d.state === "device")?.serial || "")
      }).catch(() => undefined)
    load()
    const timer = setInterval(load, 6000)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [preferredSerial])

  const disconnect = useCallback(() => {
    socketRef.current?.close()
    socketRef.current = null
    setStatus("idle")
  }, [])

  useEffect(() => disconnect, [disconnect])

  const connect = useCallback(
    (forceJpeg = false, nextSerial?: string) => {
      const target = nextSerial || serial
      if (!target) return
      socketRef.current?.close()
      setStatus("connecting")
      setNotice("")
      const useJpeg = forceJpeg || typeof VideoDecoder === "undefined"
      const socket = new WebSocket(`${WS_BACKEND}/api/devices/${encodeURIComponent(target)}/stream${useJpeg ? "?transport=jpeg" : ""}`)
      socket.binaryType = "arraybuffer"
      socketRef.current = socket

      const canvas = canvasRef.current!
      const context = canvas.getContext("2d")!
      let decoder: VideoDecoder | null = null
      let config: Uint8Array | null = null
      let timestamp = 0

      socket.onmessage = async (message) => {
        if (typeof message.data === "string") {
          const info = JSON.parse(message.data)
          if (info.type === "hello") {
            canvas.width = info.width
            canvas.height = info.height
            setTransport(info.transport)
            setStatus("live")
          } else if (info.type === "notice") {
            setNotice(info.message)
          } else if (info.type === "error") {
            setNotice(info.message)
            setStatus("error")
          }
          return
        }
        const bytes = new Uint8Array(message.data as ArrayBuffer)
        const flags = bytes[0]
        const payload = bytes.subarray(1)

        if (flags & FLAG_JPEG) {
          const bitmap = await createImageBitmap(new Blob([payload], { type: "image/jpeg" }))
          if (canvas.width !== bitmap.width) {
            canvas.width = bitmap.width
            canvas.height = bitmap.height
          }
          context.drawImage(bitmap, 0, 0)
          bitmap.close()
          return
        }

        if (flags & FLAG_CONFIG) {
          config = payload.slice()
          decoder?.close()
          decoder = new VideoDecoder({
            output: (frame) => {
              context.drawImage(frame, 0, 0, canvas.width, canvas.height)
              frame.close()
            },
            error: (error) => setNotice(`Decoder error: ${error.message}`),
          })
          decoder.configure({ codec: codecFromSps(config), optimizeForLatency: true })
          return
        }

        if (!decoder || decoder.state !== "configured") return
        const key = Boolean(flags & FLAG_KEY)
        const data = key && config ? concat(config, payload) : payload
        decoder.decode(new EncodedVideoChunk({ type: key ? "key" : "delta", timestamp: (timestamp += 33333), data }))
      }
      socket.onerror = () => setStatus("error")
      socket.onclose = () => setStatus((current) => (current === "error" ? current : "idle"))
    },
    [serial]
  )

  function send(payload: object) {
    if (socketRef.current?.readyState === WebSocket.OPEN) socketRef.current.send(JSON.stringify(payload))
  }

  function touch(action: "down" | "move" | "up", event: React.PointerEvent<HTMLCanvasElement>) {
    const rect = event.currentTarget.getBoundingClientRect()
    send({ t: "touch", a: action, x: (event.clientX - rect.left) / rect.width, y: (event.clientY - rect.top) / rect.height })
  }

  async function run(label: string, action: () => Promise<unknown>) {
    setBusy(label)
    try {
      await action()
    } catch (cause) {
      setNotice(cause instanceof Error ? cause.message : `${label} failed`)
    } finally {
      setBusy("")
    }
  }

  const ready = devices.filter((device) => device.state === "device")
  const blocked = devices.filter((device) => device.state !== "device")

  return (
    <div className="flex h-full flex-col gap-3 overflow-hidden p-4">
      <div className="flex flex-wrap items-center gap-2">
        <NativeSelect value={serial} onChange={(event) => setSerial(event.target.value)} className="w-56" aria-label="Device">
          {ready.length === 0 && <NativeSelectOption value="">No device connected</NativeSelectOption>}
          {ready.map((device) => (
            <NativeSelectOption key={device.serial} value={device.serial}>
              {device.model ?? device.serial}
              {device.transport === "wifi" ? " · Wi-Fi" : device.emulator ? " (emulator)" : " · USB"}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <Button
          variant="outline"
          size="sm"
          disabled={Boolean(busy)}
          onClick={() =>
            run("wifi", async () => {
              const result = await api.wifi(serial && !serial.includes(":") ? { serial } : {})
              setSerial(result.serial)
              connect(false, result.serial)
              setNotice(result.warning || `Phone is on Wi-Fi at ${result.serial}. Preview is starting.`)
            })
          }
        >
          {busy === "wifi" ? <Spinner /> : <WifiIcon />} Wi-Fi
        </Button>
        {status === "live" || status === "connecting" ? (
          <Button variant="outline" size="sm" onClick={disconnect}>
            <SquareIcon /> Disconnect
          </Button>
        ) : (
          <Button size="sm" disabled={!serial} onClick={() => connect()}>
            <PlugIcon /> Connect
          </Button>
        )}
        {status === "connecting" && <Spinner />}
        {status === "live" && <Badge variant="outline">{transport === "scrcpy" ? "live · scrcpy" : "live · screenshots"}</Badge>}
        <div className="ml-auto flex items-center gap-1">
          <Button variant="ghost" size="sm" disabled={!serial || Boolean(busy)} onClick={() => run("install", () => api.install(serial, projectId))}>
            {busy === "install" ? <Spinner /> : <DownloadIcon />} Install & run
          </Button>
          <Button variant="ghost" size="sm" disabled={!serial || Boolean(busy)} onClick={() => window.open(`${BACKEND}/api/devices/${encodeURIComponent(serial)}/screenshot`, "_blank")}>
            <CameraIcon /> Screenshot
          </Button>
          <Button variant="ghost" size="sm" disabled={!serial || Boolean(busy)} onClick={() => run("record", () => api.record(serial, projectId, 15))}>
            {busy === "record" ? <Spinner /> : <VideoIcon />} Record 15s
          </Button>
        </div>
      </div>

      {blocked.length > 0 && (
        <p className="text-xs text-muted-foreground">
          {blocked.map((d) => `${d.serial} is ${d.state}`).join(", ")}. Unlock the phone and accept the USB debugging prompt.
        </p>
      )}
      {notice && <p className="text-xs text-muted-foreground">{notice}</p>}

      <div className="relative flex min-h-0 flex-1 items-center justify-center rounded-xl bg-muted/50">
        <canvas
          ref={canvasRef}
          className="max-h-full max-w-full touch-none rounded-lg bg-black shadow-lg"
          style={{ display: status === "live" ? "block" : "none", aspectRatio: "auto" }}
          onPointerDown={(event) => {
            event.currentTarget.setPointerCapture(event.pointerId)
            touch("down", event)
          }}
          onPointerMove={(event) => event.buttons && touch("move", event)}
          onPointerUp={(event) => touch("up", event)}
          onPointerCancel={(event) => touch("up", event)}
        />
        {status !== "live" && (
          <p className="max-w-xs text-center text-sm text-muted-foreground">
            {status === "connecting" ? "Starting the stream…" : status === "error" ? "Could not stream this device." : "Connect a phone to watch the game run in real time and control it from here."}
          </p>
        )}
      </div>

      <div className="flex items-center justify-center gap-2">
        <Button variant="outline" size="icon" aria-label="Back" onClick={() => send({ t: "key", code: "BACK" })} disabled={status !== "live"}>
          <TriangleIcon className="-rotate-90" />
        </Button>
        <Button variant="outline" size="icon" aria-label="Home" onClick={() => send({ t: "key", code: "HOME" })} disabled={status !== "live"}>
          <CircleIcon />
        </Button>
        <Button variant="outline" size="icon" aria-label="Recents" onClick={() => send({ t: "key", code: "APP_SWITCH" })} disabled={status !== "live"}>
          <SquareIcon />
        </Button>
        <Button variant="outline" size="icon" aria-label="Wake" onClick={() => send({ t: "key", code: "POWER" })} disabled={status !== "live"}>
          <HomeIcon className="hidden" />
          <span className="text-xs">⏻</span>
        </Button>
        {transport === "scrcpy" && status === "live" && (
          <Button variant="ghost" size="sm" onClick={() => connect(true)}>
            Use screenshot stream
          </Button>
        )}
      </div>
    </div>
  )
}
