from datetime import datetime


def build_time_awareness_context(now: datetime | None = None) -> str:
    now = now or datetime.now()
    date_str = f"{now.year}-{now.month}-{now.day}"
    time_str = now.strftime("%H:%M")
    hour = now.hour

    if 11 <= hour < 14:
        guidance = "当前是中午时段。若在收集当天饮食信息，不要追问晚餐数据。优先关注早餐和午餐。"
    elif 8 <= hour < 11:
        guidance = "当前是早餐时段。若在收集当天饮食信息，不要追问午餐和晚餐数据。"
    elif 14 <= hour < 17:
        guidance = "当前是下午时段。若在收集当天饮食信息，可关注早餐和午餐；晚餐数据可暂不追问。"
    elif 17 <= hour < 21:
        guidance = "当前是晚餐时段，可根据情况收集当天三餐信息。"
    else:
        guidance = "当前不在正餐时段。追问当天饮食时请避免一次性索取过多尚未发生的数据。"

    return f"当前本地时间: {date_str} {time_str}。{guidance}"
