import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

USER_PROFILE_FILE = Path(__file__).resolve().parent.parent / "storage" / "user_profile.json"


class UserModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_name: str | None = Field(default=None, description="用户姓名")
    gender: str | None = Field(default=None, description="性别")
    age: int | None = Field(default=None, description="年龄")
    height: float | None = Field(default=None, description="身高，单位cm")
    weight: float | None = Field(default=None, description="体重，单位kg")


def get_user_profile() -> dict[str, Any]:
    if not USER_PROFILE_FILE.exists():
        return {}
    try:
        raw = json.loads(USER_PROFILE_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    try:
        profile = UserModel.model_validate(raw)
    except Exception:  # noqa: BLE001
        return {}
    return profile.model_dump(exclude_none=True)


def upsert_user_profile(profile_data: dict[str, Any]) -> dict[str, Any]:
    current = get_user_profile()
    merged = {**current, **profile_data}
    validated = UserModel.model_validate(merged)

    USER_PROFILE_FILE.parent.mkdir(parents=True, exist_ok=True)
    USER_PROFILE_FILE.write_text(
        json.dumps(validated.model_dump(exclude_none=True), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return validated.model_dump(exclude_none=True)
