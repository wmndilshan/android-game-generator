import json
import sys

from gamefactory.pipeline.graph import NODES, with_reason
from gamefactory.pipeline.llm import reset_usage

MARKER = "@@GAMEFACTORY-UPDATE@@"


def main() -> int:
    request = json.loads(sys.stdin.read())
    state = request["state"]
    reset_usage(state.get("options", {}).get("max_llm_calls", 80))
    update = with_reason(request["node"], NODES[request["node"]])(state)
    sys.stdout.write("\n" + MARKER + json.dumps(update, default=str) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
