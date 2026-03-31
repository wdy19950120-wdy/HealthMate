import argparse
import base64
import json
import mimetypes
import os
from datetime import datetime
from pathlib import Path
from typing import Any, List

from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field, ValidationError

MEAL_CACHE_FILE = Path(__file__).resolve().parent.parent / "storage" / "meals_cache.json"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class FoodItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    food_name: str = Field(description="食品名称")
    food_weight: int = Field(description="食品重量，单位克")
    food_cal: int = Field(description="食品包含的卡路里，单位kcal")
    food_nutriment: List[str] = Field(
        description="食品主要营养物质，例如蛋白质、脂肪、维生素、碳水、糖等"
    )


class FoodRecognitionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    meal_name: str = Field(description="这一餐的概括名称，例如牛奶咖啡、咖喱鸡排饭、炒面")
    items: List[FoodItem] = Field(description="图片中识别出的食物列表")
    nutrition_totals: "NutritionTotals" = Field(description="整餐营养总和估算")


class NutritionTotals(BaseModel):
    model_config = ConfigDict(extra="forbid")

    protein_g: float = Field(description="整餐蛋白质总含量，单位g")
    fat_g: float = Field(description="整餐脂肪总含量，单位g")
    carbohydrate_g: float = Field(description="整餐碳水总含量，单位g")
    dietary_fiber_g: float = Field(description="整餐膳食纤维总含量，单位g")
    vitamin_mg: float = Field(description="整餐维生素总含量估算，单位mg")


def _sanitize_schema_for_openai(schema: Any) -> Any:
    if isinstance(schema, dict):
        if "$ref" in schema:
            # OpenAI response_format expects $ref nodes without sibling keywords.
            return {"$ref": schema["$ref"]}
        return {k: _sanitize_schema_for_openai(v) for k, v in schema.items()}
    if isinstance(schema, list):
        return [_sanitize_schema_for_openai(item) for item in schema]
    return schema


def _get_meal_type_by_time(now: datetime) -> str:
    hour = now.hour
    if 8 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 14:
        return "lunch"
    if 17 <= hour < 20:
        return "dinner"
    # Force all other times into nearest meal bucket.
    if hour < 11:
        return "breakfast"
    if hour < 17:
        return "lunch"
    return "dinner"


def _date_key(now: datetime) -> str:
    return f"{now.year}-{now.month}-{now.day}"


def _load_meal_cache() -> dict[str, Any]:
    if not MEAL_CACHE_FILE.exists():
        return {}
    try:
        raw = json.loads(MEAL_CACHE_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(raw, dict):
        return {}

    normalized: dict[str, Any] = {}
    for date_str, day_data in raw.items():
        if isinstance(day_data, dict):
            normalized[date_str] = day_data
    return normalized


def _save_meal_totals(
    nutrition_totals: "NutritionTotals",
    meal_name: str,
    meal_type: str | None = None,
    now: datetime | None = None,
) -> str:
    now = now or datetime.now()
    resolved_meal_type = meal_type or _get_meal_type_by_time(now)
    if resolved_meal_type not in {"breakfast", "lunch", "dinner"}:
        raise ValueError("meal_type must be one of: breakfast, lunch, dinner.")
    day_key = _date_key(now)

    MEAL_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    cache_data = _load_meal_cache()
    day_data = cache_data.setdefault(day_key, {})
    if not isinstance(day_data, dict):
        day_data = {}
        cache_data[day_key] = day_data
    day_data[resolved_meal_type] = {
        "meal_name": meal_name,
        "nutrition_totals": nutrition_totals.model_dump(),
    }

    MEAL_CACHE_FILE.write_text(
        json.dumps(cache_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return f"{day_key}-{resolved_meal_type}"


def _build_data_url(image_path: str) -> str:
    normalized = (
        image_path.strip()
        .strip("\"'")
        .strip("“”‘’")
        .replace("\\", "/")
    )
    candidate = Path(normalized).expanduser()
    if not candidate.is_absolute():
        candidate = (PROJECT_ROOT / candidate).resolve()
    else:
        candidate = candidate.resolve()

    path = candidate
    if not path.exists():
        raise FileNotFoundError(f"Local image not found: {path}")

    mime_type, _ = mimetypes.guess_type(str(path))
    if not mime_type:
        mime_type = "image/jpeg"

    encoded = base64.b64encode(path.read_bytes()).decode("utf-8")
    return f"data:{mime_type};base64,{encoded}"


def _build_image_input(image_source: str) -> dict:
    if image_source.startswith("http://") or image_source.startswith("https://"):
        image_url = image_source
    else:
        image_url = _build_data_url(image_source)

    return {
        "type": "input_image",
        "image_url": image_url,
    }


def analyze_food_image(
    image_source: str | None = None,
    meal_description: str | None = None,
    meal_type: str | None = None,
    model: str = "gpt-4.1",
    auto_cache: bool = True,
) -> FoodRecognitionResult:
    if not image_source and not meal_description:
        raise ValueError("Either image_source or meal_description must be provided.")

    client = OpenAI()
    output_schema = _sanitize_schema_for_openai(FoodRecognitionResult.model_json_schema())

    user_content: list[dict[str, Any]] = []
    if image_source:
        user_content.extend(
            [
                {"type": "input_text", "text": "请识别这张图中的食物信息。"},
                _build_image_input(image_source),
            ]
        )
    if meal_description:
        user_content.append(
            {
                "type": "input_text",
                "text": (
                    "用户提供了这一餐的文字描述，请基于描述估算营养信息并返回结构化结果："
                    f"{meal_description}"
                ),
            }
        )

    response = client.responses.create(
        model=model,
        input=[
            {
                "role": "system",
                "content": [
                    {
                        "type": "input_text",
                        "text": (
                            "你是食品识别助手。请根据图片或文字描述识别食物并严格返回 JSON。"
                            "请先给这一餐一个简短概括名称，存入 meal_name（例如牛奶咖啡、咖喱鸡排饭、炒面）。"
                            "如果无法确定重量或热量，请结合常见份量做合理估算并给出整数。"
                            "food_nutriment 输出主要营养物质列表，元素为简短中文词语。"
                            "另外请给出整餐 nutrition_totals：蛋白质（单位g）、脂肪（单位g）、碳水化合物（单位g）、"
                            "膳食纤维（单位g）、维生素（单位mg），均为数值。蛋白质/脂肪/碳水/膳食纤维单位为g，"
                            "维生素单位为mg；如果无法精确测量，请依据常见食材营养成分做合理估算。"
                        ),
                    }
                ],
            },
            {
                "role": "user",
                "content": user_content,
            },
        ],
        text={
            "format": {
                "type": "json_schema",
                "name": "food_recognition_result",
                "schema": output_schema,
                "strict": True,
            }
        },
    )

    raw_json = response.output_text
    try:
        parsed_result = FoodRecognitionResult.model_validate_json(raw_json)
    except ValidationError as exc:
        raise ValueError(f"Model output is not valid FoodRecognitionResult JSON: {exc}") from exc

    if auto_cache:
        _save_meal_totals(
            parsed_result.nutrition_totals,
            parsed_result.meal_name,
            meal_type=meal_type,
        )

    return parsed_result


def main() -> None:
    parser = argparse.ArgumentParser(description="识别图片中的食物并输出结构化 JSON")
    parser.add_argument(
        "--image",
        default=None,
        help="本地图片路径或网络图片 URL",
    )
    parser.add_argument(
        "--meal-description",
        default=None,
        help="可选：无图片时使用的餐食文字描述",
    )
    parser.add_argument(
        "--model",
        default="gpt-4.1",
        help="OpenAI 模型名（默认: gpt-4.1）",
    )
    args = parser.parse_args()

    if not os.getenv("OPENAI_API_KEY"):
        raise EnvironmentError("OPENAI_API_KEY is not set.")

    if not args.image and not args.meal_description:
        raise ValueError("Please provide --image or --meal-description.")

    result = analyze_food_image(
        image_source=args.image,
        meal_description=args.meal_description,
        model=args.model,
    )
    print(json.dumps(result.model_dump(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
