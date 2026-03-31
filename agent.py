import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from openai import OpenAI

from core.context_builder import build_input_content
from core.logger import setup_logging
from core.pre_router import run_pre_router
from core.prompt_loader import load_system_prompt
from core.time_awareness import build_time_awareness_context
from core.tool_registry import execute_tool, get_tool_definitions
from tools.get_meals import get_meals
from tools.user_profile import get_user_profile
from tools.user_sleep import get_user_sleep

DEFAULT_MODEL = "gpt-4.1"

setup_logging()


def _has_exercise_signal(user_text: str) -> bool:
    if not any(k in user_text for k in ("运动", "锻炼", "训练", "跑步", "健身", "有氧", "力量")):
        return False
    has_duration = bool(re.search(r"\d+(\.\d+)?\s*(分钟|小时|min|h)", user_text, re.IGNORECASE))
    return has_duration or "没运动" in user_text


def _get_today_key() -> str:
    now = datetime.now()
    return f"{now.year}-{now.month}-{now.day}"


def _next_missing_data_question(has_exercise_info: bool) -> str | None:
    profile = get_user_profile()
    sleep = get_user_sleep()
    meals = get_meals(_get_today_key())
    has_diet = bool(meals)

    if not profile:
        return "为了更准确分析，请先告诉我你的年龄、身高和体重。"
    if not sleep:
        return "还缺少睡眠数据。请告诉我昨晚睡了多久，以及睡眠感受（很好/一般/不好）。"
    if not has_diet:
        return "还缺少饮食数据。请告诉我今天已发生餐次吃了什么（可文字或图片）。"
    if not has_exercise_info:
        return "还缺少运动数据。请告诉我今天是否运动、运动类型、时长和强度。"
    return None


def _looks_like_follow_up(text: str) -> bool:
    if "?" in text or "？" in text:
        return True
    follow_up_markers = ("请告诉我", "请问", "能否", "方便说下", "还需要", "补充")
    return any(marker in text for marker in follow_up_markers)


def run_agent() -> None:
    client = OpenAI()
    system_prompt = load_system_prompt()
    previous_response_id: str | None = None
    pending_meal_text: str | None = None
    pending_meal_image: str | None = None
    turn_count = 0
    max_turns = 10
    has_exercise_info = False

    print("进入多轮对话模式。输入 /exit 结束。")

    while True:
        if turn_count >= max_turns:
            print(f"HealthMate: 对话已达到最大轮次 {max_turns}，自动结束。")
            break

        user_text = input("User: ").strip()
        if not user_text:
            continue
        if user_text.lower() in {"/exit", "exit", "quit", "/quit"}:
            print("会话结束。")
            break
        turn_count += 1
        if _has_exercise_signal(user_text):
            has_exercise_info = True

        pre_events: list[str] = []
        follow_up_question: str | None = None
        try:
            pre_route_result = run_pre_router(
                user_text=user_text,
                pending_meal_text=pending_meal_text,
                pending_meal_image=pending_meal_image,
                project_root=Path(__file__).resolve().parent,
            )
            pre_events = pre_route_result.events
            pending_meal_text = pre_route_result.pending_meal_text
            pending_meal_image = pre_route_result.pending_meal_image
            follow_up_question = pre_route_result.follow_up_question
        except Exception as exc:  # noqa: BLE001
            pre_events = [f"预处理阶段发生错误: {str(exc)}"]
            pending_meal_text = None
            pending_meal_image = None

        if follow_up_question:
            print(f"HealthMate: {follow_up_question}")
            if pre_events:
                print("HealthMate: 我先记录了你这轮可直接提取的信息。")
            continue

        input_content = build_input_content(
            user_text=user_text,
            time_context=build_time_awareness_context(),
            pre_events=pre_events,
            cached_profile=get_user_profile(),
            cached_sleep=get_user_sleep(),
        )

        response = client.responses.create(
            model=DEFAULT_MODEL,
            instructions=system_prompt,
            tools=get_tool_definitions(),
            previous_response_id=previous_response_id,
            input=[{"role": "user", "content": input_content}],
        )

        should_exit = False
        while True:
            final_text = (response.output_text or "").strip()
            if final_text.endswith("<final>"):
                missing_question = _next_missing_data_question(has_exercise_info=has_exercise_info)
                has_pending_state = bool(pending_meal_text or pending_meal_image)
                if missing_question:
                    print(f"HealthMate: {missing_question}")
                    should_exit = False
                elif has_pending_state or _looks_like_follow_up(final_text):
                    print(f"HealthMate: {final_text}")
                    should_exit = False
                else:
                    print(f"HealthMate: {final_text}")
                    should_exit = True
                    print("HealthMate: 检测到 <final>，会话结束。")
                break

            function_calls = [item for item in response.output if item.type == "function_call"]
            if not function_calls:
                previous_response_id = response.id
                missing_question = _next_missing_data_question(has_exercise_info=has_exercise_info)
                if missing_question:
                    print(f"HealthMate: {missing_question}")
                    should_exit = False
                else:
                    print(f"HealthMate: {final_text}")
                    should_exit = False
                break

            tool_outputs: list[dict[str, Any]] = []
            for call in function_calls:
                args = json.loads(call.arguments) if call.arguments else {}
                try:
                    output = execute_tool(call.name, args)
                except Exception as exc:  # noqa: BLE001
                    output = {"error": str(exc)}

                tool_outputs.append(
                    {
                        "type": "function_call_output",
                        "call_id": call.call_id,
                        "output": json.dumps(output, ensure_ascii=False),
                    }
                )

            response = client.responses.create(
                model=DEFAULT_MODEL,
                instructions=system_prompt,
                tools=get_tool_definitions(),
                previous_response_id=response.id,
                input=tool_outputs,
            )

        if should_exit:
            break


def main() -> None:
    if not os.getenv("OPENAI_API_KEY"):
        raise EnvironmentError("OPENAI_API_KEY is not set.")

    run_agent()


if __name__ == "__main__":
    main()

