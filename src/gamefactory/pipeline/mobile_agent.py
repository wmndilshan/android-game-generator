import base64
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Literal, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from gamefactory.pipeline.llm import structured
from gamefactory.android.actions import Action, execute
from gamefactory.android.device import AndroidDevice
from gamefactory.core.config import BUILD_DIR
from gamefactory.core.events import emit

DEVICE_AGENT_PROMPT = """You operate a real Android phone to reach a goal, step by step, like a careful human tester.
Each turn you get the current screenshot, the foreground app, labelled UI elements with tap coordinates, and your last few steps.
First reflect on whether your previous action worked, keep a short plan, name the sub-goal, then choose ONE action.
Coordinates are in the screenshot's pixel space. Never repeat an action that did nothing: change approach.
Set status to finished when the goal is complete (put what you found in `answer`) or failed when it cannot be done.
Use `issue` for any visible defect you notice (blank or frozen screen, overlapping UI, controls that do not respond, error text)."""

PLAYTEST_GOAL = (
    "The game '{title}' is running. Play it like a first-time player: dismiss any start screen, move with the on-screen joystick, press the action buttons, "
    "and look at the HUD. Report every visible problem in `issue`. Finish after you have exercised movement, an action button and the HUD."
)


class AgentStep(BaseModel):
    reflection: str = Field(description="Did the previous action work? What changed on screen?")
    plan: str = Field(description="Short plan for the remaining work")
    sub_goal: str
    thought: str
    action: Literal["tap", "long_press", "swipe", "type", "key", "home", "back", "wait", "launch", "none"]
    x: int = 0
    y: int = 0
    x2: int = 0
    y2: int = 0
    text: str = ""
    key: str = ""
    package: str = ""
    seconds: float = 1.0
    issue: Optional[str] = None
    status: Literal["continue", "finished", "failed"] = "continue"
    answer: str = ""


@dataclass
class StepRecord:
    index: int
    reflection: str
    plan: str
    sub_goal: str
    thought: str
    action: str
    status: str
    issue: Optional[str] = None
    screenshot: str = ""
    answer: str = ""
    error: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)


def to_action(step: AgentStep, scale: float) -> Optional[Action]:
    point = lambda x, y: (int(x * scale), int(y * scale))  # noqa: E731
    match step.action:
        case "tap":
            return Action("tap", {"coordinate": point(step.x, step.y)})
        case "long_press":
            return Action("long_press", {"coordinate": point(step.x, step.y)})
        case "swipe":
            return Action("swipe", {"start": point(step.x, step.y), "end": point(step.x2, step.y2), "duration_ms": 500})
        case "type":
            return Action("type", {"text": step.text})
        case "key":
            return Action("key", {"key": step.key})
        case "home" | "back":
            return Action(step.action)
        case "launch":
            return Action("launch", {"package": step.package})
        case "wait":
            return Action("wait", {"seconds": step.seconds})
    return None


class MobileAgent:
    """Observe-reflect-act loop in the style of mobile-use's ReActAgent, driven by a LangChain chat model."""

    def __init__(self, device: AndroidDevice, model: Any, max_steps: int = 15, system_prompt: str = DEVICE_AGENT_PROMPT, shots_dir: Optional[Path] = None):
        self.device, self.max_steps, self.system_prompt = device, max_steps, system_prompt
        self.planner = structured(model, AgentStep)
        self.shots_dir = shots_dir or BUILD_DIR / "screenshots"
        self.history: List[StepRecord] = []

    def _observe(self, index: int) -> tuple:
        jpeg, scale = self.device.screenshot_scaled()
        package, activity = self.device.current_app()
        elements = [f"{e.text or e.content_desc!r} at {tuple(int(c / scale) for c in e.center)}" for e in self.device.ui_elements() if e.text or e.content_desc][:25]
        name = f"agent_{int(time.time() * 1000)}_{index}.jpg"
        self.shots_dir.mkdir(parents=True, exist_ok=True)
        (self.shots_dir / name).write_bytes(jpeg)
        return jpeg, scale, package, activity, elements, name

    def iter_run(self, goal: str) -> Iterator[StepRecord]:
        for index in range(1, self.max_steps + 1):
            jpeg, scale, package, activity, elements, name = self._observe(index)
            recent = "\n".join(f"{r.index}. {r.action} - {r.reflection or r.thought}" for r in self.history[-6:]) or "none yet"
            text = f"Goal: {goal}\nForeground: {package}/{activity}\nUI elements: {'; '.join(elements) or 'none readable'}\nRecent steps:\n{recent}"
            step: AgentStep = self.planner.invoke(
                [
                    SystemMessage(content=self.system_prompt),
                    HumanMessage(content=[{"type": "text", "text": text}, {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()}}]),
                ]
            )
            record = StepRecord(index, step.reflection, step.plan, step.sub_goal, step.thought, step.action, step.status, step.issue, name, step.answer)
            action = to_action(step, scale)
            if action and step.status == "continue":
                try:
                    execute(self.device, action)
                except Exception as error:
                    record.error = str(error)[:200]
                time.sleep(1.0)
            self.history.append(record)
            emit("device.step", asdict(record) | {"goal": goal})
            emit("screenshot", {"name": name, "kind": "screenshots"})
            yield record
            if step.status != "continue":
                return

    def run(self, goal: str) -> List[StepRecord]:
        return list(self.iter_run(goal))
