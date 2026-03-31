import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

MEAL_CACHE_FILE = Path(__file__).resolve().parent.parent / "storage" / "meals_cache.json"
VALID_MEALS = ("breakfast", "lunch", "dinner")


def _date_prefix(target_date: str | None = None) -> str:
    if target_date:
        return target_date
    now = datetime.now()
    return f"{now.year}-{now.month}-{now.day}"


def _load_meal_cache() -> dict[str, Any]:
    if not MEAL_CACHE_FILE.exists():
        return {}
    try:
        data = json.loads(MEAL_CACHE_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}

    # Backward compatibility for old flat keys: YYYY-M-D-meal.
    migrated: dict[str, Any] = {}
    for key, value in data.items():
        if isinstance(key, str) and key.count("-") >= 3:
            date_part, suffix = key.rsplit("-", 1)
            if suffix in VALID_MEALS:
                bucket = migrated.setdefault(date_part, {})
                if isinstance(bucket, dict):
                    bucket[suffix] = value
                continue
        migrated[key] = value

    normalized: dict[str, Any] = {}
    for date_str, day_data in migrated.items():
        if not isinstance(day_data, dict):
            continue
        normalized[date_str] = {k: day_data[k] for k in VALID_MEALS if k in day_data}
    return normalized


def get_meals(target_date: str | None = None) -> dict[str, Any]:
    date_key = _date_prefix(target_date)
    cache = _load_meal_cache()
    if date_key not in cache:
        return {}
    return {date_key: cache[date_key]}


def main() -> None:
    parser = argparse.ArgumentParser(description="读取某一天的饮食缓存数据")
    parser.add_argument(
        "--date",
        default=None,
        help="目标日期，格式 YYYY-M-D，例如 2026-3-30；不传默认今天",
    )
    args = parser.parse_args()
    print(json.dumps(get_meals(args.date), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
