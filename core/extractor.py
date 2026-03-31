import json
import os
from typing import Any

from openai import OpenAI

EXTRACTOR_MODEL = os.getenv("EXTRACTOR_MODEL", "gpt-3.5-turbo")


def extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if "\n" in cleaned:
            cleaned = cleaned.split("\n", 1)[1]
        cleaned = cleaned.rsplit("```", 1)[0]
    parsed = json.loads(cleaned)
    return parsed if isinstance(parsed, dict) else {}


def llm_extract_user_facts(
    user_text: str,
) -> dict[str, Any]:
    client = OpenAI()
    schema_hint = {
        "profile_update": {
            "user_name": None,
            "gender": None,
            "age": None,
            "height": None,
            "weight": None,
        },
        "sleep_update": {
            "sleep_hours": None,
            "sleep_feeling": None,
        },
        "meal_type": None,
        "is_meal_description": False,
        "meal_description": None,
    }

    completion = client.chat.completions.create(
        model=EXTRACTOR_MODEL,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "你是信息抽取器，只返回JSON对象，不要输出解释。\n"
                    "从用户文本中提取以下字段：\n"
                    "1) profile_update: user_name/gender/age/height/weight；没有就为 null。\n"
                    "2) sleep_update: sleep_hours/sleep_feeling(只能是 很好/一般/不好)；没有就为 null。\n"
                    "3) meal_type: breakfast/lunch/dinner；无法判断则 null。\n"
                    "4) is_meal_description: 用户是否在描述这顿吃了什么（true/false）。\n"
                    "5) meal_description: 若是餐食描述，提炼成简短文本；否则 null。\n"
                    "数值字段必须输出数字，不要带单位。\n"
                    f"输出JSON结构参考: {json.dumps(schema_hint, ensure_ascii=False)}"
                ),
            },
            {"role": "user", "content": user_text},
        ],
    )

    raw = completion.choices[0].message.content or "{}"
    extracted = extract_json_object(raw)

    profile_raw = extracted.get("profile_update") if isinstance(extracted.get("profile_update"), dict) else {}
    sleep_raw = extracted.get("sleep_update") if isinstance(extracted.get("sleep_update"), dict) else {}

    profile_update: dict[str, Any] = {}
    if profile_raw.get("user_name"):
        profile_update["user_name"] = str(profile_raw["user_name"])
    if profile_raw.get("gender") in {"男", "女"}:
        profile_update["gender"] = profile_raw["gender"]
    if profile_raw.get("age") is not None:
        profile_update["age"] = int(profile_raw["age"])
    if profile_raw.get("height") is not None:
        profile_update["height"] = float(profile_raw["height"])
    if profile_raw.get("weight") is not None:
        profile_update["weight"] = float(profile_raw["weight"])

    sleep_update: dict[str, Any] = {}
    if sleep_raw.get("sleep_hours") is not None:
        sleep_update["sleep_hours"] = float(sleep_raw["sleep_hours"])
    if sleep_raw.get("sleep_feeling") in {"很好", "一般", "不好"}:
        sleep_update["sleep_feeling"] = sleep_raw["sleep_feeling"]

    meal_type = extracted.get("meal_type")
    if meal_type not in {"breakfast", "lunch", "dinner"}:
        meal_type = None

    is_meal_description = bool(extracted.get("is_meal_description"))
    meal_description = extracted.get("meal_description")
    if meal_description is not None:
        meal_description = str(meal_description).strip() or None

    return {
        "profile_update": profile_update,
        "sleep_update": sleep_update,
        "meal_type": meal_type,
        "is_meal_description": is_meal_description,
        "meal_description": meal_description,
    }
