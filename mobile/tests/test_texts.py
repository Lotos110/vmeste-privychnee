"""Проверки фраз Тишки и подписей загрузки. Flet для них не нужен: pytest запускают из папки mobile/."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import garden_text as gt  # noqa: E402
import splash_text as st  # noqa: E402


def garden(**kw):
    base = dict(partner={"name": "Артём"}, me_done=0, me_total=4, partner_done=0, partner_total=4, together_streak=0)
    base.update(kw)
    return base


def test_plural_forms():
    assert gt.days(1) == "1 день" and gt.days(3) == "3 дня" and gt.days(11) == "11 дней" and gt.days(22) == "22 дня"
    assert gt.habits(1) == "1 привычка" and gt.habits(5) == "5 привычек"


def test_both_bloomed_needs_both_and_a_partner():
    assert gt.both_bloomed(garden(me_done=4, partner_done=4))
    assert not gt.both_bloomed(garden(me_done=4, partner_done=3))
    assert not gt.both_bloomed(garden(me_done=3, partner_done=4))
    assert not gt.both_bloomed(garden(me_done=4, partner_done=4, partner=None))
    assert not gt.both_bloomed(garden(me_total=0, me_done=0, partner_done=4))


def test_celebration_mentions_streak_and_milestones():
    line = gt.celebration_line(garden(me_done=4, partner_done=4, together_streak=7))
    assert "7 дней вместе" in line
    assert "Оба цветка расцвели" in gt.celebration_line(garden(me_done=4, partner_done=4))
    assert "5 дней подряд" in gt.celebration_line(garden(me_done=4, partner_done=4, together_streak=5), seed=2)


def test_every_state_has_a_line_and_no_gendered_words():
    states = [
        garden(),
        garden(me_done=2),
        garden(partner_done=2),
        garden(me_done=2, partner_done=2),
        garden(me_done=4, partner_done=1),
        garden(me_done=1, partner_done=4),
        garden(me_done=4, partner_done=4, together_streak=3),
        garden(me_total=0, partner_total=0),
        garden(partner=None),
        garden(partner=None, me_done=4),
        garden(partner=None, me_done=1),
        garden(together_streak=7),
    ]
    banned = ("молодец", "молодчина", "сделал", "отметил", "закончил")
    for hour in (3, 9, 14, 20):
        for state in states:
            for seed in range(6):
                for missed in (False, True):
                    line = gt.tishka_line(state, hour, seed, missed)
                    assert line and len(line) <= 90, line
                    assert not any(word in line.lower() for word in banned), line


def test_name_is_never_declined():
    """Имя стоит в именительном падеже: никаких «У Артём», «с Артём», «ждём Артём»."""
    for state in (garden(me_done=4, partner_done=1), garden(me_done=1, partner_done=4), garden(me_done=1, partner_done=3),
                  garden(me_done=4, partner_done=4, together_streak=7), garden(me_done=4, partner_done=4)):
        for seed in range(4):
            line = gt.tishka_line(state, 12, seed)
            for bad in ("У Артём", "у Артём", "с Артём", "ждём Артём", "Ждём Артём"):
                assert bad not in line, line


def test_specific_lines():
    assert "Артём" in gt.tishka_line(garden(me_done=4, partner_done=1), 12)
    assert "осталось 3 привычки" in gt.tishka_line(garden(me_done=4, partner_done=1), 12)
    assert "Догоняй" in gt.tishka_line(garden(me_done=1, partner_done=3), 12)
    assert "осталось 2 привычки" in gt.tishka_line(garden(me_done=2, partner_done=4), 12)
    assert gt.tishka_line(garden(me_total=0, partner_total=0), 12) in gt.REST
    assert gt.tishka_line(garden(), 12, missed=True) in gt.MISSED


def test_no_habits_lines_are_short():
    assert all(len(line) <= 90 for line in gt.NO_HABITS)


def test_seed_cycles_variants():
    lines = {gt.tishka_line(garden(), 12, seed) for seed in range(len(gt.NOBODY_YET))}
    assert len(lines) == len(gt.NOBODY_YET)


def test_splash_captions():
    assert st.caption(0, 0, 8) == "Доброе утро!"
    assert st.caption(0, 0, 14) == "Добрый день!" and st.caption(0, 0, 19) == "Добрый вечер!" and st.caption(0, 0, 2) == "Доброй ночи!"
    assert st.caption(1, 3, 8) == st.TIME_LINES["morning"]
    assert st.caption(2, 6, 8) == st.ROTATION[0]
    assert st.caption(3, 9, 8) == st.SLOW_LINE
    assert st.caption(3, 3, 8) != st.SLOW_LINE  # объяснение только когда ждать уже долго
    assert st.caption(6, 45, 8) == st.VERY_SLOW_LINE
    assert len({st.caption(n, 0, 12) for n in range(1, 30)}) == len(st.ROTATION) + 1


def test_tab_loader_never_greets():
    """Приветствие звучит только на заставке при запуске: на загрузке вкладок его нет, сколько бы она ни шла."""
    greetings = set(st.GREETINGS.values())
    for hour in (3, 9, 14, 20):
        for seed in range(8):
            for step in range(60):
                assert st.caption(step, step * 3.0, hour, greet=False, seed=seed) not in greetings


def test_startup_splash_greets_first():
    for hour in range(24):
        assert st.caption(0, 0, hour) == st.greeting(hour)
        assert st.caption(1, 3, hour) not in set(st.GREETINGS.values())
