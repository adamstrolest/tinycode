from __future__ import annotations

from datetime import date

FRIDAY_MEME = "Tip : dont push on fridays , do it tomorrow !"


def is_friday(today: date | None = None) -> bool:
    return (today or date.today()).weekday() == 4


def friday_meme() -> str:
    return FRIDAY_MEME
