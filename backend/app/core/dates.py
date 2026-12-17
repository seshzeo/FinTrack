from datetime import datetime, timezone


def to_utc(value: datetime) -> datetime:
    """Приводит дату к UTC; даты без часового пояса считает UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
