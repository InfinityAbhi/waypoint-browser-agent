import argparse
import asyncio
import json
from pathlib import Path

from waypoint.browser import run
from waypoint.fixtures import fixture_site, goals
from waypoint.models import Goal
from waypoint.planner import LexicalPlanner, ModelPlanner


async def demo(output: Path, planner) -> dict:
    with fixture_site() as base:
        results = []
        for index, goal in enumerate(goals(base), 1):
            result = await run(goal, planner, output / f"task-{index}", allow_loopback=True)
            results.append({"task": goal.instruction, **result.model_dump()})
    report = {
        "planner": planner.name,
        "environment": "controlled local fixture",
        "successes": sum(result["status"] == "succeeded" for result in results),
        "tasks": len(results),
        "results": results,
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "evaluation.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(
        description="Navigate a browser toward an independently verified goal"
    )
    parser.add_argument("command", choices=["demo", "run"])
    parser.add_argument("--goal", type=Path)
    parser.add_argument("--planner", choices=["lexical", "model"], default="lexical")
    parser.add_argument("--output", type=Path, default=Path("artifacts/run"))
    args = parser.parse_args()
    planner = LexicalPlanner() if args.planner == "lexical" else ModelPlanner()
    if args.command == "demo":
        print(json.dumps(asyncio.run(demo(args.output, planner)), indent=2))
    else:
        if not args.goal:
            parser.error("run requires --goal with independently verifiable success criteria")
        goal = Goal.model_validate_json(args.goal.read_text())
        print(asyncio.run(run(goal, planner, args.output)).model_dump_json(indent=2))


if __name__ == "__main__":
    main()
