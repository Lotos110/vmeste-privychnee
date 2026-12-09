"""Подписи под пульсирующим сердцем на экране загрузки. Чистая логика без Flet.

Сервер на бесплатном Render «засыпает» и просыпается до минуты, поэтому подписи меняются, пока человек
ждёт: сначала приветствие по времени суток, потом короткие тёплые фразы, а когда ждать уже долго,
честное объяснение, что происходит. Все фразы лежат здесь, чтобы их было легко менять.
"""

GREETINGS = {
    "morning": "Доброе утро!",
    "day": "Добрый день!",
    "evening": "Добрый вечер!",
    "night": "Доброй ночи!",
}

# фразы, которые ходят по кругу после приветствия
ROTATION = [
    "Поливаем ваш садик",
    "Собираем привычки вместе",
    "Маленькие шаги, большой путь",
    "Тишка уже бежит к вам",
    "Раскладываем цветы по горшкам",
    "Вместе привычнее",
    "Ещё чуть-чуть, почти готово",
]
TIME_LINES = {
    "morning": "Новый день, новые привычки",
    "day": "Самое время для маленьких шагов",
    "evening": "Как прошёл день? Скоро отметим",
    "night": "Тихо, ночь. Сейчас всё будет готово",
}

SLOW_AFTER = 8  # секунд ожидания, после которых объясняем, почему так долго
VERY_SLOW_AFTER = 40
SLOW_LINE = "Сервер просыпается после отдыха. Это занимает до минуты"
VERY_SLOW_LINE = "Всё ещё просыпаемся. Проверьте интернет, мы продолжаем пробовать"


def period(hour: int) -> str:
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 18:
        return "day"
    if 18 <= hour < 23:
        return "evening"
    return "night"


def greeting(hour: int) -> str:
    return GREETINGS[period(hour)]


def caption(step: int, elapsed: float, hour: int) -> str:
    """Подпись для шага step (0, 1, 2 ...), когда ожидание длится elapsed секунд."""
    if step <= 0:
        return greeting(hour)
    if elapsed >= VERY_SLOW_AFTER and step % 3 == 0:
        return VERY_SLOW_LINE
    if elapsed >= SLOW_AFTER and step % 3 == 0:
        return SLOW_LINE
    cycle = [TIME_LINES[period(hour)]] + ROTATION
    return cycle[(step - 1) % len(cycle)]
