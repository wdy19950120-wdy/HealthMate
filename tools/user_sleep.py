import json
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

USER_SLEEP_FILE = Path(__file__).resolve().parent.parent / "storage" / "user_sleep"


class SleepRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sleep_hours: float = Field(description="睡眠时长，单位小时")
    sleep_feeling: Literal["很好", "一般", "不好"] = Field(description="睡眠感受")


def _today_key() -> str:
    now = datetime.now()
    return f"{now.year}-{now.month}-{now.day}"


def _load_sleep_cache() -> dict[str, Any]:
    if not USER_SLEEP_FILE.exists():
        return {}
    try:
        data = json.loads(USER_SLEEP_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def get_user_sleep(target_date: str | None = None) -> dict[str, Any]:
    date_key = target_date or _today_key()
    data = _load_sleep_cache()
    if date_key not in data:
        return {}
    return {date_key: data[date_key]}


def upsert_user_sleep(
    sleep_hours: float,
    sleep_feeling: str,
    target_date: str | None = None,
) -> dict[str, Any]:
    date_key = target_date or _today_key()
    record = SleepRecord(sleep_hours=sleep_hours, sleep_feeling=sleep_feeling)

    data = _load_sleep_cache()
    data[date_key] = record.model_dump()

    USER_SLEEP_FILE.parent.mkdir(parents=True, exist_ok=True)
    USER_SLEEP_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {date_key: record.model_dump()}
