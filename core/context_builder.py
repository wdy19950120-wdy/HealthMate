import json
from typing import Any


def _append_cache_or_hint(
    input_content: list[dict[str, Any]],
    cache_data: dict[str, Any] | None,
    cache_label: str,
    missing_hint: str,
) -> None:
    if cache_data:
        input_content.append(
            {
                "type": "input_text",
                "text": f"{cache_label}：" + json.dumps(cache_data, ensure_ascii=False),
            }
        )
    else:
        input_content.append(
            {
                "type": "input_text",
                "text": missing_hint,
            }
        )


def infer_focus(user_text: str) -> str:
    if any(k in user_text for k in ("睡眠", "睡了", "困", "失眠")):
        return "sleep"
    if any(k in user_text for k in ("吃了", "早餐", "午餐", "晚餐", "营养", "卡路里")):
        return "diet"
    if any(k in user_text for k in ("运动", "锻炼", "训练", "跑步", "健身", "力量", "有氧", "步数")):
        return "exercise"
    if any(k in user_text for k in ("身高", "体重", "年龄", "基础信息", "BMI")):
        return "profile"
    return "general"


def build_input_content(
    user_text: str,
    time_context: str,
    pre_events: list[str],
    cached_profile: dict[str, Any],
    cached_sleep: dict[str, Any],
    cached_exercise: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    input_content: list[dict[str, Any]] = [{"type": "input_text", "text": user_text}]
    input_content.append({"type": "input_text", "text": time_context})

    if pre_events:
        input_content.append(
            {
                "type": "input_text",
                "text": "本轮已完成的本地工具处理结果：\n" + "\n".join(f"- {e}" for e in pre_events),
            }
        )

    focus = infer_focus(user_text)
    if focus in {"profile", "diet", "sleep", "exercise"}:
        _append_cache_or_hint(
            input_content=input_content,
            cache_data=cached_profile,
            cache_label="用户基础信息（缓存）",
            missing_hint="当前暂无用户基础信息缓存。可按需追问年龄、身高、体重和健康目标。",
        )

    if focus == "sleep":
        _append_cache_or_hint(
            input_content=input_content,
            cache_data=cached_sleep,
            cache_label="用户睡眠信息（缓存）",
            missing_hint="当前暂无本地睡眠缓存。请按需追问睡眠时长和主观感受（很好/一般/不好）。",
        )

    if focus == "exercise":
        _append_cache_or_hint(
            input_content=input_content,
            cache_data=cached_exercise,
            cache_label="用户运动信息（缓存）",
            missing_hint="当前暂无本地运动缓存。请基于用户输入进行运动分析，并在需要时追问运动类型、时长和强度。",
        )

    return input_content
