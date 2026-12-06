"""Проверки безопасности и устойчивости: каждая найдена при аудите кода и закрывает конкретную дыру."""

import io
from datetime import timedelta

import jwt
import pytest
from helpers import ALL_DAYS, D, adult_public
from PIL import Image
from sqlalchemy.orm import Session

from app import ratelimit
from app.config import get_settings
from app.db import SessionLocal
from app.models import CheckIn
from app.ratelimit import RateLimiter

# ---------- загрузка аватара ----------


def _png(width: int, height: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def _upload(account, data: bytes, name="a.png", kind="image/png"):
    return account.client.post(
        "/me/avatar", files={"file": (name, data, kind)}, headers=account.headers
    )


def test_avatar_pixel_bomb_is_rejected_before_decoding(register):
    """Крошечный по размеру PNG на десятки мегапикселей раньше раскрывался в сотни МБ памяти."""
    anna = register("anna@example.com", "Анна")
    bomb = _png(7000, 7000)  # 49 Мпикс: немного места в файле, много в памяти
    assert len(bomb) < 1_000_000
    response = _upload(anna, bomb)
    assert response.status_code == 400
    assert "большое" in response.json()["detail"]


def test_avatar_normal_picture_still_works(register):
    anna = register("anna@example.com", "Анна")
    response = _upload(anna, _png(1200, 900))
    assert response.status_code == 200
    assert response.json()["avatar_url"].startswith("/media/avatars/")


def test_huge_request_body_is_refused_early(client):
    body = b"x" * (8 * 1024 * 1024)
    response = client.post("/auth/login", content=body, headers={"Content-Type": "application/json"})
    assert response.status_code == 413


# ---------- токены и секретный ключ ----------


def test_token_without_expiry_is_rejected(register):
    anna = register("anna@example.com", "Анна")
    forged = jwt.encode(
        {"sub": str(anna.id), "type": "access", "tv": 0}, get_settings().secret_key, algorithm="HS256"
    )
    response = anna.client.get("/me", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_published_dev_secret_is_never_used(monkeypatch, tmp_path):
    """Ключ «dev-secret-change-me» лежит в открытом репозитории: подделать по нему токен мог бы любой."""
    from app import config

    monkeypatch.setattr(config, "BASE_DIR", tmp_path)
    monkeypatch.setenv("SECRET_KEY", config.DEV_SECRET)
    monkeypatch.setenv("ENVIRONMENT", "development")
    get_settings.cache_clear()
    try:
        key = get_settings().secret_key
        assert key != config.DEV_SECRET and len(key) >= 32
        get_settings.cache_clear()
        assert get_settings().secret_key == key  # ключ сохранён: после перезапуска входы не слетают
    finally:
        get_settings.cache_clear()


def test_production_refuses_published_dev_secret(monkeypatch):
    from app import config

    monkeypatch.setenv("SECRET_KEY", config.DEV_SECRET)
    monkeypatch.setenv("ENVIRONMENT", "production")
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError):
            get_settings()
    finally:
        get_settings.cache_clear()


def test_api_docs_are_hidden_in_production(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import create_app

    monkeypatch.setenv("ENVIRONMENT", "production")
    get_settings.cache_clear()
    try:
        client = TestClient(create_app())
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/health").status_code == 200
    finally:
        get_settings.cache_clear()


# ---------- перебор паролей ----------


def test_failed_logins_are_limited_per_account_not_only_per_ip(client, register):
    register("anna@example.com", "Анна")
    register("dima@example.com", "Дима")
    ratelimit.reset_all()
    bad = {"email": "anna@example.com", "password": "wrong-password"}
    for _ in range(8):
        assert client.post("/auth/login", json=bad).status_code == 401
    good = {"email": "anna@example.com", "password": "password123"}
    locked = client.post("/auth/login", json=good)
    assert locked.status_code == 429  # правильный пароль в период блокировки тоже не принимается
    assert "Retry-After" in locked.headers
    # чужой аккаунт это не затрагивает
    other = client.post("/auth/login", json={"email": "dima@example.com", "password": "password123"})
    assert other.status_code == 200


def test_successful_logins_do_not_count_as_failures(client, register):
    register("anna@example.com", "Анна")
    ratelimit.reset_all()
    good = {"email": "anna@example.com", "password": "password123"}
    for _ in range(9):  # меньше лимита по адресу (IP-лимит 10), все удачные
        assert client.post("/auth/login", json=good).status_code == 200


def test_rate_limiter_forgets_old_keys(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    limiter = RateLimiter(3, 60)
    for i in range(limiter.MAX_KEYS + 50):
        limiter.hit(f"key-{i}")
    now[0] += 120  # минуты прошли: старые ключи больше не нужны
    limiter.hit("fresh")
    assert len(limiter._hits) < 100


def test_admin_login_attempts_are_limited():
    from app.admin import admin_login_allowed

    ratelimit.reset_all()
    assert all(admin_login_allowed("203.0.113.7") for _ in range(10))
    assert admin_login_allowed("203.0.113.7") is False
    assert admin_login_allowed("203.0.113.8") is True  # другой адрес не затронут


# ---------- блокировки ----------


def test_blocked_person_cannot_send_friend_requests_or_nudges(make_friends):
    anna, dima = make_friends()
    habit = anna.post("/habits", {"title": "Вода", "invite_friend_ids": [dima.id]}).json()
    assert dima.post(f"/habits/{habit['id']}/accept").status_code == 200
    assert dima.post(f"/habits/{habit['id']}/nudges", {"to_user_id": anna.id, "text": "Привет"}).status_code == 201

    assert anna.post(f"/users/{dima.id}/block").status_code == 204

    # старое сообщение от заблокированного больше не показывается
    assert anna.get("/nudges").json() == []
    # новая заявка по коду: как будто такого человека нет
    again = dima.post("/friends/by-code", {"code": anna.code})
    assert again.status_code == 404
    # и сообщения в общей привычке не доходят
    nudge = dima.post(f"/habits/{habit['id']}/nudges", {"to_user_id": anna.id, "text": "Эй"})
    assert nudge.status_code == 404
    assert anna.get("/nudges").json() == []
    # у самого заблокированного друга тоже нет
    assert anna.post("/friends/by-code", {"code": dima.code}).status_code == 404


def test_unblocking_restores_normal_contact(make_friends):
    anna, dima = make_friends()
    anna.post(f"/users/{dima.id}/block")
    assert dima.post("/friends/by-code", {"code": anna.code}).status_code == 404
    anna.delete(f"/users/{dima.id}/block")
    assert dima.post("/friends/by-code", {"code": anna.code}).status_code == 200


# ---------- рейтинг: нельзя «исправить» срыв задним числом ----------


def test_flipping_old_miss_to_done_does_not_count_in_rating(register, freeze):
    freeze(D - timedelta(days=10))
    anna = register("anna@example.com", "Анна")
    habit_id = anna.post("/habits", {"title": "Вода", "schedule": ALL_DAYS}).json()["id"]
    freeze(D - timedelta(days=3))
    day = (D - timedelta(days=3)).date().isoformat()
    assert anna.post(f"/habits/{habit_id}/check-ins", {"status": "missed", "local_date": day}).status_code == 200
    freeze(D)  # через три дня «срыв» превращают в «выполнено»
    assert anna.post(f"/habits/{habit_id}/check-ins", {"status": "done", "local_date": day}).status_code == 200
    assert anna.get("/ratings?metric=week&scope=friends").json()["me"]["value"] == 0
    # а честная отметка сегодняшнего дня по-прежнему считается
    today = D.date().isoformat()
    assert anna.post(f"/habits/{habit_id}/check-ins", {"status": "done", "local_date": today}).status_code == 200
    assert anna.get("/ratings?metric=week&scope=friends").json()["me"]["value"] == 1


def test_same_day_change_of_mind_still_counts(register, freeze):
    freeze(D - timedelta(days=10))
    anna = register("anna@example.com", "Анна")
    habit_id = anna.post("/habits", {"title": "Вода", "schedule": ALL_DAYS}).json()["id"]
    freeze(D)
    today = D.date().isoformat()
    anna.post(f"/habits/{habit_id}/check-ins", {"status": "missed", "local_date": today})
    anna.post(f"/habits/{habit_id}/check-ins", {"status": "done", "local_date": today})
    assert anna.get("/ratings?metric=week&scope=friends").json()["me"]["value"] == 1


# ---------- устойчивость к параллельным запросам и мусору ----------


def _first_matching_scalar_returns_none(monkeypatch, marker: str, nth: int = 1):
    """Имитация гонки: n-й запрос `scalar`, в тексте которого есть marker, «не видит» чужую запись."""
    original = Session.scalar
    seen = {"count": 0}

    def patched(self, statement, *args, **kwargs):
        if marker in str(statement):
            seen["count"] += 1
            if seen["count"] == nth:
                return None
        return original(self, statement, *args, **kwargs)

    monkeypatch.setattr(Session, "scalar", patched)


def test_double_tap_on_check_in_does_not_crash(register, monkeypatch):
    anna = register("anna@example.com", "Анна")
    habit_id = anna.post("/habits", {"title": "Вода"}).json()["id"]
    assert anna.post(f"/habits/{habit_id}/check-ins", {"status": "done"}).status_code == 200
    _first_matching_scalar_returns_none(monkeypatch, "FROM check_ins")  # второй запрос «не заметил» первый
    response = anna.post(f"/habits/{habit_id}/check-ins", {"status": "done"})
    assert response.status_code == 200
    with SessionLocal() as db:
        assert db.query(CheckIn).filter_by(habit_id=habit_id).count() == 1


def test_double_registration_gives_conflict_not_crash(client, register, monkeypatch):
    register("anna@example.com", "Анна")
    ratelimit.reset_all()
    _first_matching_scalar_returns_none(monkeypatch, "users.email")
    response = client.post(
        "/auth/register", json={"email": "anna@example.com", "password": "password123", "name": "Анна"}
    )
    assert response.status_code == 409


def test_double_friend_request_does_not_crash(register, monkeypatch):
    anna = register("anna@example.com", "Анна")
    dima = register("dima@example.com", "Дима")
    assert anna.post("/friends/by-code", {"code": dima.code}).status_code == 200
    _first_matching_scalar_returns_none(monkeypatch, "friendships", nth=1)
    response = anna.post("/friends/by-code", {"code": dima.code})
    assert response.status_code == 200
    assert response.json()["status"] == "pending"


def test_double_response_to_post_gives_conflict_not_crash(register, monkeypatch):
    anna = register("anna@example.com", "Анна")
    dima = register("dima@example.com", "Дима")
    adult_public(anna, join=False)
    adult_public(dima, join=False)
    post = anna.post(
        "/partner-posts",
        {"topic": "Бег по утрам", "text": "Ищу напарника для пробежек", "time_pref": "any"},
    ).json()
    assert dima.post(f"/partner-posts/{post['id']}/respond", {"text": "Давайте вместе"}).status_code == 201
    _first_matching_scalar_returns_none(monkeypatch, "post_responses")
    again = dima.post(f"/partner-posts/{post['id']}/respond", {"text": "Давайте вместе"})
    assert again.status_code == 409


def test_absurd_feed_offset_is_a_validation_error(register):
    anna = register("anna@example.com", "Анна")
    adult_public(anna, join=False)
    assert anna.get("/partner-posts?offset=99999999999999999999999").status_code == 422
    assert anna.get("/partner-posts?offset=-1").status_code == 422
    assert anna.get("/partner-posts?offset=10").status_code == 200


# ---------- спам приглашениями ----------


def test_same_friend_cannot_be_reinvited_over_and_over(make_friends):
    anna, dima = make_friends()
    habit_id = anna.post("/habits", {"title": "Вода"}).json()["id"]
    invite = f"/habits/{habit_id}/invite"
    for _ in range(3):  # позвать снова после отказа можно, но не бесконечно
        assert anna.post(invite, {"friend_id": dima.id}).status_code == 200
        assert dima.post(f"/habits/{habit_id}/decline").status_code == 204
    assert anna.post(invite, {"friend_id": dima.id}).status_code == 429
    assert len(dima.get("/nudges").json()) == 3


def test_message_quota_stops_mass_mailing(make_friends, monkeypatch):
    from app.routers import habits

    monkeypatch.setattr(habits, "MAX_MESSAGES_PER_DAY", 3)
    anna, dima = make_friends()
    habit_id = anna.post("/habits", {"title": "Вода", "invite_friend_ids": [dima.id]}).json()["id"]
    dima.post(f"/habits/{habit_id}/accept")
    assert anna.post(f"/habits/{habit_id}/nudges", {"to_user_id": dima.id, "text": "Раз"}).status_code == 201
    assert anna.post(f"/habits/{habit_id}/nudges", {"to_user_id": dima.id, "text": "Два"}).status_code == 201
    assert anna.post(f"/habits/{habit_id}/nudges", {"to_user_id": dima.id, "text": "Три"}).status_code == 429
