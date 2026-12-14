from dataclasses import dataclass, field
from typing import Any, Dict

from gamefactory.android.device import AndroidDevice

ACTION_SPACE = ("tap", "long_press", "swipe", "type", "key", "home", "back", "wait", "launch", "stop")


@dataclass
class Action:
    name: str
    parameters: Dict[str, Any] = field(default_factory=dict)


def execute(device: AndroidDevice, action: Action) -> str:
    p = action.parameters
    match action.name:
        case "tap":
            device.tap(*p["coordinate"])
        case "long_press":
            device.long_press(*p["coordinate"], int(p.get("duration_ms", 1500)))
        case "swipe":
            device.swipe(*p["start"], *p["end"], int(p.get("duration_ms", 300)))
        case "type":
            device.type_text(p["text"])
        case "key":
            device.key(p["key"])
        case "home":
            device.home()
        case "back":
            device.back()
        case "wait":
            device.wait(float(p.get("seconds", 1)))
        case "launch":
            device.launch(p["package"])
        case "stop":
            device.stop(p["package"])
        case _:
            raise ValueError(f"unknown action {action.name!r}; expected one of {ACTION_SPACE}")
    return f"{action.name} ok"
