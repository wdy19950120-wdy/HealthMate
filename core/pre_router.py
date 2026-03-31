import json
import re
from dataclasses import dataclass
from pathlib import Path

from core.extractor import llm_extract_user_facts
from core.logger import get_logger
from tools.food_image_analyzer import analyze_food_image
from tools.user_profile import upsert_user_profile
from tools.user_sleep import upsert_user_sleep

logger = get_logger("healthmate.pre_router")


@dataclass
class PreRouterResult:
    events: list[str]
    pending_meal_text: str | None
    pending_meal_image: str | None
    follow_up_question: str | None


def _extract_image_sources(user_text: str, project_root: Path) -> list[str]:
    image_ext = r"(?:png|jpg|jpeg|webp|gif|bmp)"
    url_pattern = rf"https?://[^\s\"']+"
    path_pattern = rf"(?:(?:/|\.{{1,2}}/)[^\s\"']+\.{image_ext}|[^\s\"']+\.{image_ext})"

    urls = re.findall(url_pattern, user_text, flags=re.IGNORECASE)
    raw_paths = re.findall(path_pattern, user_text, flags=re.IGNORECASE)

    clean_sources: list[str] = []
    seen: set[str] = set()

    for source in urls + raw_paths:
        normalized = source.strip().strip(".,;:!?)(").strip("\"'")
        if not normalized:
            continue
        if normalized.lower().startswith("http://") or normalized.lower().startswith("https://"):
            if normalized not in seen:
                seen.add(normalized)
                clean_sources.append(normalized)
            continue

        path_obj = Path(normalized).expanduser()
        if not path_obj.is_absolute():
            path_obj = (project_root / path_obj).resolve()
        resolved = str(path_obj)
        if resolved not in seen:
            seen.add(resolved)
            clean_sources.append(resolved)

    return clean_sources


def run_pre_router(
    user_text: str,
    pending_meal_text: str | None,
    pending_meal_image: str | None,
    project_root: Path,
) -> PreRouterResult:
    events: list[str] = []
    follow_up_question: str | None = None

    extracted = llm_extract_user_facts(user_text=user_text)
    logger.info("Extractor parsed facts: %s", json.dumps(extracted, ensure_ascii=False))

    profile_update = extracted["profile_update"]
    if profile_update:
        saved_profile = upsert_user_profile(profile_update)
        events.append(f"已更新用户信息: {json.dumps(saved_profile, ensure_ascii=False)}")

    sleep_update = extracted["sleep_update"]
    if "sleep_hours" in sleep_update and "sleep_feeling" in sleep_update:
        saved_sleep = upsert_user_sleep(
            sleep_hours=sleep_update["sleep_hours"],
            sleep_feeling=sleep_update["sleep_feeling"],
        )
        events.append(f"已更新睡眠信息: {json.dumps(saved_sleep, ensure_ascii=False)}")

    explicit_meal_type = extracted["meal_type"]

    if pending_meal_text or pending_meal_image:
        if explicit_meal_type:
            result = analyze_food_image(
                image_source=pending_meal_image,
                meal_description=pending_meal_text,
                meal_type=explicit_meal_type,
                auto_cache=True,
            )
            events.append(
                "已按用户确认餐次写入餐食: "
                f"{json.dumps({'meal_type': explicit_meal_type, 'meal_name': result.meal_name, 'nutrition_totals': result.nutrition_totals.model_dump()}, ensure_ascii=False)}"
            )
            return PreRouterResult(events, None, None, None)

        result = analyze_food_image(
            image_source=pending_meal_image,
            meal_description=pending_meal_text,
            meal_type=None,
            auto_cache=True,
        )
        events.append(
            "用户未明确餐次，已按当前时间兜底写入餐食: "
            f"{json.dumps({'meal_name': result.meal_name, 'nutrition_totals': result.nutrition_totals.model_dump()}, ensure_ascii=False)}"
        )
        return PreRouterResult(events, None, None, None)

    image_sources = _extract_image_sources(user_text, project_root=project_root)
    if image_sources:
        if explicit_meal_type:
            result = analyze_food_image(
                image_source=image_sources[0],
                meal_type=explicit_meal_type,
                auto_cache=True,
            )
            events.append(
                "已分析并写入餐食: "
                f"{json.dumps({'meal_type': explicit_meal_type, 'meal_name': result.meal_name, 'nutrition_totals': result.nutrition_totals.model_dump()}, ensure_ascii=False)}"
            )
            return PreRouterResult(events, None, None, None)

        follow_up_question = "这是哪一餐呢？请告诉我 breakfast、lunch 或 dinner。"
        return PreRouterResult(events, None, image_sources[0], follow_up_question)

    if extracted["is_meal_description"]:
        meal_description = extracted["meal_description"] or user_text
        if explicit_meal_type:
            result = analyze_food_image(
                meal_description=meal_description,
                meal_type=explicit_meal_type,
                auto_cache=True,
            )
            events.append(
                "已按文本分析并写入餐食: "
                f"{json.dumps({'meal_type': explicit_meal_type, 'meal_name': result.meal_name, 'nutrition_totals': result.nutrition_totals.model_dump()}, ensure_ascii=False)}"
            )
            return PreRouterResult(events, None, None, None)

        follow_up_question = "你这顿是早餐、午餐还是晚餐？"
        return PreRouterResult(events, meal_description, None, follow_up_question)

    return PreRouterResult(events, None, None, None)
