from datetime import datetime, timedelta


def get_date_info() -> dict[str, object]:
    today = datetime.now().date()
    past_7_days = [
        f"{(today - timedelta(days=delta)).year}-"
        f"{(today - timedelta(days=delta)).month}-"
        f"{(today - timedelta(days=delta)).day}"
        for delta in range(0, 7)
    ]
    past_7_days.reverse()
    return {
        "today": f"{today.year}-{today.month}-{today.day}",
        "past_7_days": past_7_days,
    }
