"""Общий садик на главном экране: прогресс двоих за сегодня и общая серия."""

from datetime import date
from typing import Literal

from pydantic import BaseModel


class GardenPartnerOut(BaseModel):
    user_id: int
    name: str
    avatar_url: str | None = None
    shared_habits: int  # сколько привычек идут у вас вместе


class GardenDayOut(BaseModel):
    date: date
    weekday: int  # 0 — понедельник ... 6 — воскресенье
    # both — оба сделали всё запланированное, me — только я, partner — только напарник,
    # none — не всё сделано, off — в этот день ничего не запланировано
    state: Literal["both", "me", "partner", "none", "off"]


class GardenOut(BaseModel):
    partner: GardenPartnerOut | None = None  # None — совместных привычек нет, в садике один цветок
    partners: list[GardenPartnerOut] = []  # все, с кем есть общие привычки (выбранный первым)
    me_done: int = 0  # сегодня, по привычкам садика
    me_total: int = 0
    partner_done: int = 0
    partner_total: int = 0
    both_today: int = 0  # привычек, которые сегодня уже сделали оба
    together_streak: int = 0  # дней подряд, когда оба сделали всё запланированное
    best_together_streak: int = 0
    bloom_days: int = 0  # сколько всего дней садик цвёл у обоих
    my_streak: int = 0  # дней подряд, когда я сделал хоть что-то (для садика без напарника)
    week: list[GardenDayOut] = []  # последние 7 дней по возрастанию, последний — «сегодня»
