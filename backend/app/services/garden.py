"""Садик главного экрана: прогресс двоих за сегодня и общая серия.

Правила «общей серии» такие же, как у серий привычек (см. services/streaks.py):
* день считается, если запланирована хотя бы одна общая привычка и ОБА сделали все запланированные;
* день без запланированных общих привычек серию не ломает и не растит;
* прошедший запланированный день, в котором сделали не все, обнуляет серию;
* сегодняшний день без отметок серию ещё не ломает, а срыв («missed») обнуляет её сразу.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import CheckIn, HabitMember, User
from app.schemas.garden import GardenDayOut, GardenOut, GardenPartnerOut
from app.services import timeutil
from app.services.habits import _load_check_ins, user_habits
from app.services.people import avatar_url, blocked_ids
from app.services.streaks import activity_streaks, today_status

PARTNER_NOT_FOUND = "Напарник не найден"


@dataclass
class _Track:
    """Одна привычка садика: расписание, с какого дня идёт и отметки обоих."""

    schedule: set[int]
    start: date
    my_done: set[date] = field(default_factory=set)
    my_missed: set[date] = field(default_factory=set)
    partner_done: set[date] = field(default_factory=set)
    partner_missed: set[date] = field(default_factory=set)
    my_today: str = "off"
    partner_today: str = "off"


def _start(member: HabitMember, user_today: date) -> date:
    return min(member.joined_date or user_today, user_today)


def _walk(tracks: list[_Track], has_partner: bool, today: date) -> tuple[dict[date, str], int, int, int]:
    """Идёт по дням от старта до сегодня. Возвращает (состояния дней, серия, рекорд, дней цветения)."""
    states: dict[date, str] = {}
    run = best = bloom = 0
    if not tracks:
        return states, 0, 0, 0
    day = min(t.start for t in tracks)
    while day <= today:
        planned = [t for t in tracks if t.start <= day and day.weekday() in t.schedule]
        if not planned:
            states[day] = "off"
        else:
            me_all = all(day in t.my_done for t in planned)
            partner_all = has_partner and all(day in t.partner_done for t in planned)
            if has_partner and me_all and partner_all:
                states[day] = "both"
                run += 1
                bloom += 1
                best = max(best, run)
            else:
                states[day] = "me" if me_all else ("partner" if partner_all else "none")
                missed = any(day in t.my_missed or day in t.partner_missed for t in planned)
                if day < today or missed:
                    run = 0
        day += timedelta(days=1)
    return states, run, best, bloom


def build_garden(
    db: Session, viewer: User, partner_id: int | None = None, now: datetime | None = None
) -> GardenOut:
    now = now or timeutil.utcnow()
    today = timeutil.local_today(viewer.timezone, now)

    habits = user_habits(db, viewer)
    habit_ids = [h.id for h in habits]
    if not habits:
        if partner_id is not None:
            raise HTTPException(status_code=404, detail=PARTNER_NOT_FOUND)
        return GardenOut(week=_week({}, today))

    members = db.scalars(
        select(HabitMember)
        .where(HabitMember.habit_id.in_(habit_ids), HabitMember.status == "active")
        .options(selectinload(HabitMember.user))
    ).all()
    by_habit: dict[int, dict[int, HabitMember]] = defaultdict(dict)
    for member in members:
        by_habit[member.habit_id][member.user_id] = member

    # с кем у человека есть общие привычки (заблокированные друг другом не в счёт)
    hidden = blocked_ids(db, viewer.id)
    shared: dict[int, list[int]] = defaultdict(list)  # partner_id -> номера общих привычек
    for habit in habits:
        for user_id in by_habit[habit.id]:
            if user_id != viewer.id and user_id not in hidden:
                shared[user_id].append(habit.id)
    partner_users = {m.user_id: m.user for ms in by_habit.values() for m in ms.values()}
    ordered = sorted(shared, key=lambda uid: (-len(shared[uid]), uid))

    if partner_id is not None and partner_id not in shared:
        raise HTTPException(status_code=404, detail=PARTNER_NOT_FOUND)
    chosen = partner_id if partner_id is not None else (ordered[0] if ordered else None)
    if chosen is not None:
        ordered.remove(chosen)
        ordered.insert(0, chosen)
    partners = [
        GardenPartnerOut(
            user_id=uid,
            name=partner_users[uid].name,
            avatar_url=avatar_url(partner_users[uid]),
            shared_habits=len(shared[uid]),
        )
        for uid in ordered
    ]

    scope_ids = shared[chosen] if chosen is not None else habit_ids
    partner = partner_users[chosen] if chosen is not None else None
    partner_today = timeutil.local_today(partner.timezone, now) if partner else today

    check_ins = _load_check_ins(db, scope_ids)
    tracks: list[_Track] = []
    for habit in habits:
        if habit.id not in scope_ids:
            continue
        schedule = set(habit.schedule)
        mine = by_habit[habit.id][viewer.id]
        start = _start(mine, today)
        track = _Track(schedule=schedule, start=start)
        track.my_done, track.my_missed = check_ins.get((habit.id, viewer.id), (set(), set()))
        track.my_today = today_status(track.my_done, track.my_missed, list(schedule), today)
        if partner is not None:
            theirs = by_habit[habit.id][chosen]
            track.start = max(start, _start(theirs, partner_today))
            track.partner_done, track.partner_missed = check_ins.get((habit.id, chosen), (set(), set()))
            track.partner_today = today_status(
                track.partner_done, track.partner_missed, list(schedule), partner_today
            )
        tracks.append(track)

    states, run, best, bloom = _walk(tracks, partner is not None, today)

    me_total = sum(1 for t in tracks if t.my_today != "off")
    me_done = sum(1 for t in tracks if t.my_today == "done")
    partner_total = sum(1 for t in tracks if t.partner_today != "off")
    partner_done = sum(1 for t in tracks if t.partner_today == "done")
    both_today = sum(1 for t in tracks if t.my_today == "done" and t.partner_today == "done")

    done_days = set(
        db.scalars(
            select(CheckIn.local_date).where(CheckIn.user_id == viewer.id, CheckIn.status == "done")
        )
    )
    my_streak, _ = activity_streaks(done_days, today)

    return GardenOut(
        partner=partners[0] if partners else None,
        partners=partners,
        me_done=me_done,
        me_total=me_total,
        partner_done=partner_done,
        partner_total=partner_total,
        both_today=both_today,
        together_streak=run if partner is not None else 0,
        best_together_streak=best if partner is not None else 0,
        bloom_days=bloom if partner is not None else 0,
        my_streak=my_streak,
        week=_week(states, today),
    )


def _week(states: dict[date, str], today: date) -> list[GardenDayOut]:
    days = []
    for back in range(6, -1, -1):
        day = today - timedelta(days=back)
        days.append(GardenDayOut(date=day, weekday=day.weekday(), state=states.get(day, "off")))
    return days
