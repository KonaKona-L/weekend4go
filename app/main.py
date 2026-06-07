from __future__ import annotations

import argparse
import json
from typing import Iterable

from app.agent.graph import LocalActivityAgent
from app.tools.schemas import ExecutionResult, Itinerary, PlanStep, to_dict


DEFAULT_MESSAGE = "今天下午想和老婆孩子出去玩几个小时，别离家太远，孩子5岁，老婆最近在减肥。"


def _format_step(step: PlanStep, index: int) -> str:
    route = f"｜路程：{step.route_from_previous.summary}" if step.route_from_previous else ""
    actions = f"｜动作：{', '.join(step.actions)}" if step.actions else ""
    return (
        f"{index}. [{step.start_time}-{step.end_time}] {step.title}：{step.place_name}\n"
        f"   {step.description}\n"
        f"   预计费用：{step.cost} 元{route}{actions}"
    )


def print_plan(itinerary: Itinerary) -> None:
    print(f"\n{itinerary.title}")
    print(f"Plan ID: {itinerary.plan_id}")
    print(f"时间：{itinerary.start_time}-{itinerary.end_time}")
    print(f"预算：{itinerary.budget_note}")
    print("\n行程：")
    for index, step in enumerate(itinerary.steps, start=1):
        print(_format_step(step, index))
    print("\n风险与确认：")
    for warning in itinerary.warnings:
        print(f"- {warning}")
    print(f"- {itinerary.backup_plan}")
    print("\n可发送消息：")
    print(itinerary.share_message)
    print("\n工具轨迹：")
    for call in itinerary.tool_trace:
        print(f"- {call['tool']} -> {call['status']}")


def print_execution(result: ExecutionResult) -> None:
    print("\n执行结果：")
    for action in result.actions:
        print(f"- {action.tool}: {action.status} {action.reference_id}｜{action.summary}")
    print(f"幂等键：{result.idempotency_key}")


def main(argv: Iterable[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Weekend local activity planning agent demo")
    parser.add_argument("--message", "-m", default=DEFAULT_MESSAGE, help="用户自然语言目标")
    parser.add_argument("--user-id", default="user_ming", help="Mock 用户 ID")
    parser.add_argument("--execute", action="store_true", help="确认并执行预约/下单/发送")
    parser.add_argument("--recipient", default=None, help="计划接收人，默认家庭发老婆、朋友发小张")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(list(argv) if argv is not None else None)

    agent = LocalActivityAgent()
    itinerary = agent.plan(args.message, user_id=args.user_id)

    if args.execute:
        execution = agent.execute(itinerary, recipient=args.recipient)
        if args.json:
            print(json.dumps({"plan": to_dict(itinerary), "execution": to_dict(execution)}, ensure_ascii=False, indent=2))
        else:
            print_plan(itinerary)
            print_execution(execution)
        return

    if args.json:
        print(json.dumps(to_dict(itinerary), ensure_ascii=False, indent=2))
    else:
        print_plan(itinerary)
        print("\n确认执行：重新运行同一命令并加上 --execute。")


if __name__ == "__main__":
    main()

