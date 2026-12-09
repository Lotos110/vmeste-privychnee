"""Что говорит Тишка в садике. Чистая логика без Flet: легко править и проверять тестами.

Все фразы собраны здесь. Обращение на «ты» (как в SOS-помощнике), без родов: приложение не знает,
мужчина или женщина напарник, поэтому «молодец/молодчина» и «сделал/сделала» не используются.
Имя напарника всегда в именительном падеже («Артём уже в деле»): склонять произвольные имена нельзя.
"""

from datetime import date

# Серии, на которых Тишка радуется особенно: сколько дней подряд вы вместе
MILESTONES = (3, 7, 14, 21, 30, 50, 100, 200, 365)

REST = [
    "Сегодня у садика выходной. Отдыхайте!",
    "Привычек по расписанию нет: цветы отдыхают, и ты тоже.",
]
NIGHT = [
    "Пора отдыхать. Сон тоже привычка!",
    "Тихо, ночь. Цветы спят, и тебе пора.",
]
NOBODY_YET = [
    "Новый день, новые цветы! Начни с самой лёгкой привычки.",
    "Маленький шаг сегодня, большой цветок завтра.",
    "Поливай понемногу, но каждый день.",
    "Не торопись: цветы растут в своём темпе.",
    "Хорошо, что ты здесь! Садик тебя ждал.",
]
SOLO_PROGRESS = [
    "Один шаг сделан. Растём дальше!",
    "Цветок уже тянется к солнышку.",
    "Так держать! Ещё немного.",
]
SOLO_DONE = [
    "Твой цветок расцвёл! Позови друга, и садик станет ещё красивее.",
    "Ура, всё сделано! Вдвоём привычки получаются легче.",
]
NO_HABITS = [
    "Посадим первый росток? Создай привычку, и садик оживёт!",
    "Здесь пока пусто. Какую привычку посадим первой?",
]
INVITE = [
    "Вдвоём расти веселее. Позови друга в садик!",
    "Второй горшок пока пустой. Кого позовёшь?",
]
SAME_PROGRESS = [
    "Идёте вровень. Так держать!",
    "Вы шагаете в ногу, это здорово.",
]
WATERING = [
    "Поливаю! Расти большой!",
    "Кап-кап! Пей водичку.",
    "Ой, как хорошо растёт!",
]
MISSED = [
    "Бывает. Завтра новый день, а садик подождёт.",
    "Один срыв не отменяет прогресс. Цветок всё ещё твой.",
]


def plural(n: int, forms: tuple[str, str, str]) -> str:
    n = abs(n) % 100
    if 11 <= n <= 19:
        return forms[2]
    last = n % 10
    if last == 1:
        return forms[0]
    if 2 <= last <= 4:
        return forms[1]
    return forms[2]


def days(n: int) -> str:
    return f"{n} {plural(n, ('день', 'дня', 'дней'))}"


def habits(n: int) -> str:
    return f"{n} {plural(n, ('привычка', 'привычки', 'привычек'))}"


def pick(options: list[str], seed: int) -> str:
    return options[seed % len(options)]


def is_night(hour: int) -> bool:
    return hour >= 23 or hour < 5


def day_seed(today: date | None = None) -> int:
    return (today or date.today()).toordinal()


def both_bloomed(garden: dict) -> bool:
    """Оба цветка расцвели: у каждого сделано всё запланированное на сегодня."""
    return bool(
        garden.get("partner")
        and garden.get("me_total", 0) > 0
        and garden.get("me_done", 0) >= garden["me_total"]
        and garden.get("partner_total", 0) > 0
        and garden.get("partner_done", 0) >= garden["partner_total"]
    )


def my_bloomed(garden: dict) -> bool:
    return garden.get("me_total", 0) > 0 and garden.get("me_done", 0) >= garden["me_total"]


def celebration_line(garden: dict, seed: int = 0) -> str:
    """Сообщение, когда расцвели оба цветка."""
    streak = garden.get("together_streak", 0)
    name = (garden.get("partner") or {}).get("name", "")
    if streak in MILESTONES:
        return f"{days(streak)} вместе! Оба цветка расцвели. Вот это команда!"
    options = [
        f"Ура! Оба цветка расцвели! Ты и {name}: отличная команда, садик сияет!" if name else "Ура! Оба цветка расцвели!",
        "Оба цветка расцвели! Вместе привычнее, правда?",
    ]
    if streak >= 2:
        options.append(f"Оба цветка расцвели! Уже {days(streak)} подряд вы делаете всё вместе.")
    return pick(options, seed)


def tishka_line(garden: dict, hour: int, seed: int = 0, missed: bool = False) -> str:
    """Фраза Тишки по состоянию садика. seed меняет вариант (его увеличивают, когда на Тишку нажимают)."""
    partner = garden.get("partner")
    name = partner["name"] if partner else ""
    me_done, me_total = garden.get("me_done", 0), garden.get("me_total", 0)
    pd, pt = garden.get("partner_done", 0), garden.get("partner_total", 0)
    streak = garden.get("together_streak", 0)

    if both_bloomed(garden):
        return celebration_line(garden, seed)
    if me_total == 0 and (not partner or pt == 0):
        return pick(REST, seed)
    if missed:
        return pick(MISSED, seed)

    if not partner:
        if my_bloomed(garden):
            return pick(SOLO_DONE, seed)
        if is_night(hour):
            return pick(NIGHT, seed)
        if me_done == 0:
            return pick(NOBODY_YET + INVITE, seed)
        return pick(SOLO_PROGRESS + INVITE[:1], seed)

    if streak in MILESTONES and me_done == 0 and pd == 0:
        return f"{days(streak)} вместе! Не прерывай общую серию."
    if my_bloomed(garden):
        left = pt - pd
        return f"Твой цветок уже расцвёл! Ждём цветок напарника ({name}): осталось {habits(left)}."
    if pt > 0 and pd >= pt:
        return f"{name}: всё готово, цветок расцвёл! Твоя очередь, осталось {habits(me_total - me_done)}."
    if is_night(hour) and me_done == 0 and pd == 0:
        return pick(NIGHT, seed)
    if me_done == 0 and pd == 0:
        return pick(NOBODY_YET, seed)
    if pd > me_done:
        return f"{name} уже в деле: {pd} из {pt}. Догоняй, у тебя получится!"
    if me_done > pd:
        return f"Ты впереди: {me_done} из {me_total}. {name} скоро подтянется!"
    return pick(SAME_PROGRESS, seed)


def watering_line(seed: int = 0) -> str:
    return pick(WATERING, seed)
