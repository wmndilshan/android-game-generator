import { CarIcon, CrosshairIcon, FootprintsIcon, Gamepad2Icon, MountainSnowIcon, SwordsIcon } from "lucide-react"

export const suggestions = [
  {
    label: "Zombie survival",
    icon: CrosshairIcon,
    prompt:
      "A low-poly 3D third-person zombie survival game in a dead forest. I move with a left-thumb joystick and shoot with a button on the right. " +
      "Zombies shamble toward me in waves, drop coins when they die, and a huge boss arrives at the end. Health and coin count sit in the HUD. " +
      "Defeating the boss wins; losing all health ends the run.",
  },
  {
    label: "Endless runner",
    icon: FootprintsIcon,
    prompt:
      "A 3D endless runner through a neon canyon. I swipe left and right to change lanes, up to jump and down to slide. Obstacles and coins appear in patterns, " +
      "speed slowly increases, and the score is distance plus coins. One hit ends the run with a restart button.",
  },
  {
    label: "Kart racer",
    icon: CarIcon,
    prompt:
      "A 3D arcade kart racer on a short looping track with a sunny seaside setting. Tilt-free touch controls: a left and right steering pad and an accelerator button. " +
      "Three laps against two AI karts, a lap counter and position in the HUD, and a podium screen at the end.",
  },
  {
    label: "Top-down dungeon",
    icon: SwordsIcon,
    prompt:
      "A top-down 3D dungeon crawler with chunky low-poly rooms. A joystick moves my knight and an attack button swings a sword. Skeletons patrol each room, " +
      "doors unlock when the room is clear, and the last room holds a boss. Show health hearts and a room counter.",
  },
  {
    label: "Mountain climber",
    icon: MountainSnowIcon,
    prompt:
      "A calm 3D mountain-climbing platformer in a snowy alpine setting. Joystick to move and a jump button; ledges, moving platforms and ice patches. " +
      "Checkpoints flags, falling resets to the last flag, and reaching the summit shows a short victory scene.",
  },
  { label: "Surprise me", icon: Gamepad2Icon, prompt: "Invent a short, polished mobile game with a clever twist on a classic genre, and build it." },
]
