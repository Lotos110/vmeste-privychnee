"""Садик главного экрана: прогресс двоих, общая серия, выбор напарника, доступ."""

from datetime import timedelta

from helpers import ALL_DAYS, D


def new_habit(account, **extra):
    payload = {"title": "Пить воду", "goal": "2 л в день", "schedule": ALL_DAYS}
    payload.update(extra)
    response = account.post("/habits", payload)
    assert response.status_code == 201, response.text
    return response.json()


def _pair_habits(anna, dima, count=1):
    """Создаёт `count` общих привычек: Анна зовёт, Дима принимает."""
    ids = []
    for index in range(count):
        habit = new_habit(anna, title=f"Привычка {index + 1}", invite_friend_ids=[dima.id])
        assert dima.post(f"/habits/{habit['id']}/accept").status_code == 200
        ids.append(habit["id"])
    return ids


def _check(account, habit_id, status="done"):
    assert account.post(f"/habits/{habit_id}/check-ins", {"status": status}).status_code == 200


def test_garden_requires_auth(client):
    assert client.get("/garden").status_code == 401


def test_garden_without_habits_is_empty(register, freeze):
    freeze(D)
    anna = register("anna@example.com")
    garden = anna.get("/garden").json()
    assert garden["partner"] is None and garden["partners"] == []
    assert garden["me_total"] == 0 and garden["together_streak"] == 0
    assert [d["state"] for d in garden["week"]] == ["off"] * 7
    assert garden["week"][-1]["date"] == "2026-10-07"


def test_garden_alone_counts_own_habits(register, freeze):
    freeze(D)
    anna = register("anna@example.com")
    first, second = new_habit(anna, title="Вода"), new_habit(anna, title="Чтение")
    _check(anna, first["id"])

    garden = anna.get("/garden").json()
    assert garden["partner"] is None
    assert (garden["me_done"], garden["me_total"]) == (1, 2)
    assert garden["my_streak"] == 1 and garden["together_streak"] == 0
    assert garden["week"][-1]["state"] == "none"  # сделано не всё

    _check(anna, second["id"])
    garden = anna.get("/garden").json()
    assert (garden["me_done"], garden["me_total"]) == (2, 2)
    assert garden["week"][-1]["state"] == "me"  # без напарника «оба» не бывает
    assert garden["together_streak"] == 0 and garden["bloom_days"] == 0


def test_garden_pair_progress_and_together_streak(make_friends, freeze):
    freeze(D)
    anna, dima = make_friends()
    first, second = _pair_habits(anna, dima, count=2)

    _check(anna, first)
    _check(anna, second)
    _check(dima, first)

    garden = anna.get("/garden").json()
    assert garden["partner"]["name"] == "Дима" and garden["partner"]["shared_habits"] == 2
    assert (garden["me_done"], garden["me_total"]) == (2, 2)
    assert (garden["partner_done"], garden["partner_total"]) == (1, 2)
    assert garden["both_today"] == 1
    assert garden["together_streak"] == 0 and garden["week"][-1]["state"] == "me"

    # то же самое глазами Димы: он и «я», и напарник — Анна
    seen_by_dima = dima.get("/garden").json()
    assert seen_by_dima["partner"]["name"] == "Анна"
    assert (seen_by_dima["me_done"], seen_by_dima["partner_done"]) == (1, 2)
    assert seen_by_dima["week"][-1]["state"] == "partner"

    _check(dima, second)
    garden = anna.get("/garden").json()
    assert garden["both_today"] == 2 and garden["week"][-1]["state"] == "both"
    assert garden["together_streak"] == 1 and garden["best_together_streak"] == 1
    assert garden["bloom_days"] == 1


def test_garden_streak_survives_unfinished_today_and_breaks_next_day(make_friends, freeze):
    freeze(D)
    anna, dima = make_friends()
    (habit,) = _pair_habits(anna, dima)
    _check(anna, habit)
    _check(dima, habit)

    freeze(D + timedelta(days=1))  # новый день, ещё никто не отметился: серия не рвётся
    garden = anna.get("/garden").json()
    assert garden["together_streak"] == 1 and garden["week"][-1]["state"] == "none"
    _check(anna, habit)
    _check(dima, habit)
    garden = anna.get("/garden").json()
    assert garden["together_streak"] == 2 and garden["bloom_days"] == 2

    freeze(D + timedelta(days=2))
    _check(anna, habit)  # Дима не отметился
    freeze(D + timedelta(days=3))  # вчера не сделали оба: серия обнулилась, рекорд остался
    garden = anna.get("/garden").json()
    assert garden["together_streak"] == 0
    assert garden["best_together_streak"] == 2 and garden["bloom_days"] == 2
    assert [d["state"] for d in garden["week"][-4:]] == ["both", "both", "me", "none"]


def test_garden_missed_today_breaks_streak_at_once(make_friends, freeze):
    freeze(D)
    anna, dima = make_friends()
    (habit,) = _pair_habits(anna, dima)
    _check(anna, habit)
    _check(dima, habit)
    freeze(D + timedelta(days=1))
    assert anna.get("/garden").json()["together_streak"] == 1
    _check(dima, habit, "missed")
    assert anna.get("/garden").json()["together_streak"] == 0


def test_garden_picks_partner_with_most_shared_habits(make_friends, register, freeze):
    freeze(D)
    anna, dima = make_friends()
    oleg = register("oleg@example.com", "Олег")
    assert anna.post("/friends/by-code", {"code": oleg.code}).status_code == 200
    assert oleg.post(f"/friends/{anna.id}/accept").status_code == 200

    _pair_habits(anna, oleg, count=2)
    _pair_habits(anna, dima, count=1)

    garden = anna.get("/garden").json()
    assert garden["partner"]["name"] == "Олег"
    assert [p["name"] for p in garden["partners"]] == ["Олег", "Дима"]
    assert (garden["me_total"], garden["partners"][0]["shared_habits"]) == (2, 2)

    switched = anna.get("/garden", params={"partner_id": dima.id}).json()
    assert switched["partner"]["name"] == "Дима" and switched["me_total"] == 1
    assert [p["name"] for p in switched["partners"]] == ["Дима", "Олег"]


def test_garden_partner_choice_is_checked(make_friends, register, freeze):
    freeze(D)
    anna, dima = make_friends()
    stranger = register("stranger@example.com", "Чужой")
    _pair_habits(anna, dima)

    assert anna.get("/garden", params={"partner_id": stranger.id}).status_code == 404
    assert stranger.get("/garden", params={"partner_id": anna.id}).status_code == 404
    assert anna.get("/garden", params={"partner_id": 0}).status_code == 422
    assert anna.get("/garden", params={"partner_id": "abc"}).status_code == 422
    # у чужого человека в садике нет ни Анны, ни Димы
    assert stranger.get("/garden").json()["partner"] is None


def test_garden_ignores_invited_but_not_accepted(make_friends, freeze):
    freeze(D)
    anna, dima = make_friends()
    habit = new_habit(anna, invite_friend_ids=[dima.id])  # Дима ещё не принял
    _check(anna, habit["id"])
    garden = anna.get("/garden").json()
    assert garden["partner"] is None and (garden["me_done"], garden["me_total"]) == (1, 1)
