"""Простое ограничение частоты запросов в памяти процесса.

Достаточно для MVP с одним процессом uvicorn. При нескольких воркерах счётчики не
общие: тогда переносим их в Redis (план v2).
"""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_ALL: list["RateLimiter"] = []


class RateLimiter:
    # Ключами служат IP и email, которые подставляет клиент: без чистки словарь рос бы бесконечно.
    MAX_KEYS = 10_000

    def __init__(self, calls: int, period_seconds: int, message: str = "Слишком много попыток"):
        self.calls = calls
        self.period = period_seconds
        self.message = message
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        _ALL.append(self)

    def _recent(self, key: str, now: float) -> deque[float]:
        hits = self._hits[key]
        while hits and now - hits[0] > self.period:
            hits.popleft()
        return hits

    def _forget_old_keys(self, now: float) -> None:
        for key in [k for k, hits in self._hits.items() if not hits or now - hits[-1] > self.period]:
            del self._hits[key]

    def _refuse(self, hits: deque[float], now: float) -> HTTPException:
        retry_after = max(1, int(self.period - (now - hits[0])))
        return HTTPException(
            status_code=429,
            detail=f"{self.message}. Попробуйте через {retry_after} сек.",
            headers={"Retry-After": str(retry_after)},
        )

    def check(self, key: str) -> None:
        """Только проверяет, не исчерпан ли лимит, и ничего не записывает."""
        now = time.monotonic()
        hits = self._recent(key, now)
        if len(hits) >= self.calls:
            raise self._refuse(hits, now)

    def hit(self, key: str) -> None:
        now = time.monotonic()
        if len(self._hits) > self.MAX_KEYS:
            self._forget_old_keys(now)
        hits = self._recent(key, now)
        if len(hits) >= self.calls:
            raise self._refuse(hits, now)
        hits.append(now)

    def record(self, key: str) -> None:
        """Записывает обращение без проверки (для счётчика неудачных попыток после проверки через check)."""
        now = time.monotonic()
        if len(self._hits) > self.MAX_KEYS:
            self._forget_old_keys(now)
        self._recent(key, now).append(now)

    def by_ip(self, scope: str):
        """Зависимость FastAPI: ограничение по IP-адресу клиента."""

        def dependency(request: Request) -> None:
            ip = request.client.host if request.client else "unknown"
            self.hit(f"{scope}:{ip}")

        return dependency

    def reset(self) -> None:
        self._hits.clear()


def reset_all() -> None:
    for limiter in _ALL:
        limiter.reset()


login_limiter = RateLimiter(10, 300, "Слишком много попыток входа")
# Неудачные входы по адресу почты: перебирать пароль чужого аккаунта с разных IP тоже нельзя.
login_email_limiter = RateLimiter(8, 900, "Слишком много неудачных попыток входа в этот аккаунт")
admin_login_limiter = RateLimiter(10, 900, "Слишком много попыток входа в админку")
register_limiter = RateLimiter(10, 3600, "Слишком много регистраций")
code_limiter = RateLimiter(20, 600, "Слишком много запросов по коду")
reset_limiter = RateLimiter(10, 900, "Слишком много попыток восстановления")
reset_email_limiter = RateLimiter(8, 3600, "Слишком много попыток восстановления для этого адреса")
recovery_code_limiter = RateLimiter(10, 900, "Слишком много запросов нового кода")
