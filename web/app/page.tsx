import { Gamepad2Icon } from "lucide-react"

import { NewProjectComposer } from "@/components/new-project-composer"
import { RecentProjects } from "@/components/recent-projects"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"

export default function Page() {
  return (
    <div className="flex min-h-svh flex-col items-center justify-center gap-6 py-12">
      <Empty className="flex-none">
        <EmptyHeader>
          <EmptyMedia>
            <Gamepad2Icon className="size-10 text-primary" />
          </EmptyMedia>
          <EmptyTitle className="text-2xl">What should we build today?</EmptyTitle>
          <EmptyDescription>
            Describe a game. An agent plans it, finds free assets, writes the Godot project, builds the APK and plays it on your phone while you watch.
          </EmptyDescription>
        </EmptyHeader>
        <EmptyContent className="max-w-2xl gap-6">
          <NewProjectComposer />
        </EmptyContent>
      </Empty>
      <RecentProjects />
    </div>
  )
}
