"use client"

import { ArrowUpIcon, SquareIcon } from "lucide-react"

import { Button } from "@/components/ui/button"
import { InputGroup, InputGroupAddon, InputGroupTextarea } from "@/components/ui/input-group"

export function ChatComposer({
  value,
  onValueChange,
  onSubmit,
  onStop,
  streaming = false,
  disabled = false,
  placeholder = "Describe the game you want to build…",
  addon,
}: {
  value: string
  onValueChange: (value: string) => void
  onSubmit: (value: string) => void
  onStop?: () => void
  streaming?: boolean
  disabled?: boolean
  placeholder?: string
  addon?: React.ReactNode
}) {
  const prompt = value.trim()
  const canSubmit = prompt.length > 0 && !disabled
  const canStop = streaming && Boolean(onStop)

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (canSubmit) onSubmit(prompt)
  }

  function handleKeyDown(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }

  return (
    <form onSubmit={handleSubmit} className="w-full">
      <InputGroup className="bg-popover">
        <InputGroupTextarea
          name="prompt"
          value={value}
          onChange={(event) => onValueChange(event.target.value)}
          onKeyDown={handleKeyDown}
          disabled={disabled}
          placeholder={placeholder}
          rows={1}
          className="field-sizing-content max-h-48 min-h-10"
        />
        <InputGroupAddon align="block-end">
          {addon}
          {canStop ? (
            <Button size="icon-lg" onClick={onStop} aria-label="Stop" className="ml-auto rounded-full">
              <SquareIcon className="fill-current" />
            </Button>
          ) : (
            <Button type="submit" size="icon-lg" disabled={!canSubmit} aria-label="Send" className="ml-auto rounded-full">
              <ArrowUpIcon />
            </Button>
          )}
        </InputGroupAddon>
      </InputGroup>
    </form>
  )
}
