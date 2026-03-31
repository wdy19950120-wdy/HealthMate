from typing import Any

from tools.date_info import get_date_info
from tools.food_image_analyzer import analyze_food_image
from tools.get_meals import get_meals
from tools.user_profile import get_user_profile, upsert_user_profile
from tools.user_sleep import get_user_sleep, upsert_user_sleep

DEFAULT_MODEL = "gpt-4.1"


def tool_get_meals(arguments: dict[str, Any]) -> dict[str, Any]:
    target_date = arguments.get("date")
    return get_meals(target_date=target_date)


def tool_food_image_analyzer(arguments: dict[str, Any]) -> dict[str, Any]:
    image = arguments.get("image")
    meal_description = arguments.get("meal_description")
    meal_type = arguments.get("meal_type")
    if not image and not meal_description:
        raise ValueError("food_image_analyzer requires 'image' or 'meal_description'.")
    model = arguments.get("model", DEFAULT_MODEL)
    result = analyze_food_image(
        image_source=image,
        meal_description=meal_description,
        meal_type=meal_type,
        model=model,
        auto_cache=True,
    )
    return result.model_dump()


def tool_get_date_info(_: dict[str, Any]) -> dict[str, Any]:
    return get_date_info()


def tool_user_profile(arguments: dict[str, Any]) -> dict[str, Any]:
    action = arguments.get("action", "get")
    if action == "get":
        return {"user_profile": get_user_profile()}
    if action == "upsert":
        profile_data = arguments.get("profile")
        if not isinstance(profile_data, dict):
            raise ValueError("user_profile with action='upsert' requires a profile object.")
        saved = upsert_user_profile(profile_data)
        return {"user_profile": saved}
    raise ValueError("user_profile action must be 'get' or 'upsert'.")


def tool_user_sleep(arguments: dict[str, Any]) -> dict[str, Any]:
    action = arguments.get("action", "get")
    if action == "get":
        target_date = arguments.get("date")
        return {"user_sleep": get_user_sleep(target_date=target_date)}
    if action == "upsert":
        sleep_hours = arguments.get("sleep_hours")
        sleep_feeling = arguments.get("sleep_feeling")
        if sleep_hours is None or sleep_feeling is None:
            raise ValueError("user_sleep with action='upsert' requires sleep_hours and sleep_feeling.")
        saved = upsert_user_sleep(
            sleep_hours=float(sleep_hours),
            sleep_feeling=str(sleep_feeling),
            target_date=None,
        )
        return {"user_sleep": saved}
    raise ValueError("user_sleep action must be 'get' or 'upsert'.")


def get_tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "name": "get_date_info",
            "description": "获取当前日期和过去7天日期列表。",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
        {
            "type": "function",
            "name": "get_meals",
            "description": "获取用户某一天的饮食数据。返回结构为 {日期: {breakfast/lunch/dinner}}，无数据返回空对象。",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {
                        "type": "string",
                        "description": "可选，日期格式 YYYY-M-D，例如 2026-3-30。不传默认当天。",
                    }
                },
                "additionalProperties": False,
            },
        },
        {
            "type": "function",
            "name": "food_image_analyzer",
            "description": "分析用户上传的食物图片，或根据用户提供的餐食文字描述估算营养，并写入当餐缓存。",
            "parameters": {
                "type": "object",
                "properties": {
                    "image": {
                        "type": "string",
                        "description": "本地图片路径或网络图片URL。",
                    },
                    "meal_description": {
                        "type": "string",
                        "description": "可选：当用户未提供图片时，输入其餐食文字描述。",
                    },
                    "meal_type": {
                        "type": "string",
                        "enum": ["breakfast", "lunch", "dinner"],
                        "description": "可选：餐次。优先从用户表达提取，提取不到时可按时间推断。",
                    },
                    "model": {
                        "type": "string",
                        "description": "可选，OpenAI视觉模型名。默认 gpt-4.1。",
                    },
                },
                "additionalProperties": False,
            },
        },
        {
            "type": "function",
            "name": "user_profile",
            "description": (
                "读取或更新用户基础信息。"
                "当用户在对话中提供姓名、性别、年龄、身高、体重时，"
                "应调用 action=upsert 写入缓存。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["get", "upsert"],
                        "description": "get=读取资料，upsert=更新资料",
                    },
                    "profile": {
                        "type": "object",
                        "properties": {
                            "user_name": {"type": "string"},
                            "gender": {"type": "string"},
                            "age": {"type": "integer"},
                            "height": {"type": "number"},
                            "weight": {"type": "number"},
                        },
                        "additionalProperties": False,
                    },
                },
                "required": ["action"],
                "additionalProperties": False,
            },
        },
        {
            "type": "function",
            "name": "user_sleep",
            "description": (
                "读取或更新用户睡眠信息。"
                "用户描述睡了多久、睡眠感受(很好/一般/不好)时，"
                "应调用 action=upsert 写入缓存。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["get", "upsert"],
                        "description": "get=读取睡眠信息，upsert=更新睡眠信息",
                    },
                    "date": {
                        "type": "string",
                        "description": "仅用于 action=get。日期格式 YYYY-M-D；不传默认当天。",
                    },
                    "sleep_hours": {
                        "type": "number",
                        "description": "睡眠时长，单位小时。",
                    },
                    "sleep_feeling": {
                        "type": "string",
                        "enum": ["很好", "一般", "不好"],
                        "description": "睡眠感受枚举。",
                    },
                },
                "required": ["action"],
                "additionalProperties": False,
            },
        },
    ]


def execute_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "get_date_info":
        return tool_get_date_info(arguments)
    if name == "get_meals":
        return tool_get_meals(arguments)
    if name == "food_image_analyzer":
        return tool_food_image_analyzer(arguments)
    if name == "user_profile":
        return tool_user_profile(arguments)
    if name == "user_sleep":
        return tool_user_sleep(arguments)
    raise ValueError(f"Unsupported tool: {name}")
