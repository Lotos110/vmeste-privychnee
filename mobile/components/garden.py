"""Садик с Тишкой: главная «сцена» приложения.

Две грядки: твоё растение (фиолетовый горшок) и растение напарника (зелёный). Чем больше привычек
сделано за сегодня, тем выше растёт цветок; когда сделано всё, он расцветает. Тишка парит над садом,
говорит, что происходит, и поливает цветок, когда ты отмечаешь привычку. Если расцвели оба цветка,
показывается праздничная сцена с конфетти. Под сценой лежит панель статистики: общая серия, дни
цветения, неделя вдвоём.

Как устроено:
* GardenCard живёт столько же, сколько главный экран, и переживает перерисовки: так анимации
  (рост, полив, цветение) идут от прежнего состояния к новому, а не начинаются с нуля.
* apply(данные) только расставляет свойства; всё, что должно «играть» после показа экрана
  (рост растения, праздник), складывается в очередь и запускается через run_pending().
* Постоянное оживление (качание растений, парение Тишки, облака, бабочка) крутит start() в потоке,
  пока главный экран открыт.
Рисунки лежат в assets/images/garden (делает tools/make_garden_art.py + tools/render_art.py).
"""

import math
import random
import threading
import time
from collections.abc import Callable
from datetime import date, datetime

import flet as ft

import garden_text
import theme
from components import common as ui

IMG = "images/garden/"
SCENE_H = 232
POT_W, POT_H, POT_TOP = 64, 46, 182
PLANT_W, PLANT_H, PLANT_BOTTOM = 120, 96, 188  # корень растения чуть ниже верхней кромки горшка
TISHKA_W = 84
TISHKA_H = round(TISHKA_W * 420 / 510)
TISHKA_TOP = 54
# точки парения бабочки: сдвиг от её места в долях размера (22×19 px), то есть всего несколько пикселей
BUTTERFLY_PATH = [ft.Offset(0, 0), ft.Offset(0.55, -0.45), ft.Offset(1.1, 0.1), ft.Offset(0.5, 0.55)]
YOU_X, PARTNER_X = 0.257, 0.749  # где стоят горшки: доли ширины сцены
CELEBRATED_KEY = "vmeste.garden.celebrated"
WEEK_LETTERS = ["П", "В", "С", "Ч", "П", "С", "В"]
CONFETTI = [theme.PRIMARY, theme.GREEN, theme.ORANGE, "#FFD166", "#FF9EC4", theme.BLUE, "#8B7CFF"]
BOTTOM_CENTER = ft.alignment.bottom_center

# небо по времени суток: три цвета сверху вниз, цвет солнца (или луны) и его высота
SKIES = {
    "morning": dict(colors=["#FFE3D6", "#EFE9FF", "#E3F6EB"], body="#FFB36B", top=78, night=False),
    "day": dict(colors=["#E9E6FD", "#EFF3FB", "#E3F6EB"], body="#FFD166", top=62, night=False),
    "evening": dict(colors=["#FFD2BA", "#E9DAFF", "#D9EFE3"], body="#FF9A5C", top=92, night=False),
    "night": dict(colors=["#2B2F63", "#4B4F94", "#6A74B5"], body="#FFF6D8", top=62, night=True),
}


def sky_period(hour: int) -> str:
    if 5 <= hour < 10:
        return "morning"
    if 10 <= hour < 17:
        return "day"
    if 17 <= hour < 21:
        return "evening"
    return "night"


def stage_for(done: int, total: int) -> int:
    """Стадия растения: 0 росток, 1 тянется, 2 бутон, 3 цветёт. В выходной день растение просто бодрое."""
    if total <= 0:
        return 1
    if done >= total:
        return 3
    if done == 0:
        return 0
    return 1 if done / total < 0.5 else 2


def card_width(page) -> int:
    """Ширина карточки садика: экран минус поля. Если размер окна ещё неизвестен, берём типичный телефон."""
    try:
        width = int(page.width or 0)
    except Exception:
        width = 0
    return max(280, min((width or 390) - 32, 520))


class GardenCard:
    def __init__(self, app, on_invite: Callable[[], None], on_switch: Callable[[int], None]):
        self.app = app
        self.page = app.page
        self.on_invite = on_invite
        self.on_switch = on_switch
        self.W = card_width(app.page)
        self.garden: dict | None = None
        self.has_habits = True
        self.missed = False
        self.seed = garden_text.day_seed()
        self._stage: dict[str, int | None] = {"you": None, "partner": None}
        self._bloomed = False
        self._pending: list[Callable[[], None]] = []
        self._fx_lock = threading.Lock()  # праздник ждёт, пока Тишка закончит поливать
        self._gen = 0
        self._busy = False
        self._line_after: str | None = None
        self._running = False
        self._tick = 0
        self._build()

    # ---------- сборка ----------

    def _build(self) -> None:
        W = self.W
        self.cx = {"you": round(W * YOU_X), "partner": round(W * PARTNER_X)}
        self.mid = W / 2

        def circle(size, **kw):
            return ft.Container(width=size, height=size, border_radius=size / 2, **kw)

        # небо, солнце или луна, звёзды, облака
        self.body = circle(34, left=16, top=62, animate_scale=ft.Animation(2600, ft.AnimationCurve.EASE_IN_OUT),
                           animate_position=ft.Animation(600, ft.AnimationCurve.EASE_OUT))
        self.craters = ft.Container(
            left=16, top=62, width=34, height=34, opacity=0, animate_opacity=ft.Animation(400),
            content=ft.Stack([
                circle(8, left=7, top=9, bgcolor="#E8DDB4"), circle(5, left=20, top=19, bgcolor="#E8DDB4"),
                circle(4, left=19, top=6, bgcolor="#E8DDB4"),
            ]),
        )
        self.stars = [
            ft.Container(left=round(W * fx), top=fy, width=sz, height=sz, border_radius=sz / 2, bgcolor="#FFFFFF",
                         opacity=0, animate_opacity=ft.Animation(900, ft.AnimationCurve.EASE_IN_OUT))
            for fx, fy, sz in [(0.08, 66, 3), (0.22, 100, 2), (0.36, 62, 3), (0.62, 96, 2), (0.74, 70, 3), (0.9, 100, 3), (0.5, 128, 2)]
        ]
        self.cloud_a = ft.Image(src=IMG + "cloud.png", left=W - 100, top=66, width=74, height=32, opacity=0.92,
                                animate_position=ft.Animation(6500, ft.AnimationCurve.EASE_IN_OUT))
        self.cloud_b = ft.Image(src=IMG + "cloud.png", left=66, top=100, width=50, height=22, opacity=0.8,
                                animate_position=ft.Animation(7500, ft.AnimationCurve.EASE_IN_OUT))
        back = ft.Image(src=IMG + "back.png", left=0, top=0, width=W, height=SCENE_H, fit=ft.ImageFit.FILL)
        self.dusk = ft.Container(left=0, top=110, width=W, height=SCENE_H - 110, bgcolor="#402B2F63", opacity=0,
                                 animate_opacity=ft.Animation(500))

        # растения: слот качается, внутри переключатель стадий
        self.glows: dict[str, ft.Container] = {}
        self.switchers: dict[str, ft.AnimatedSwitcher] = {}
        self.slots: dict[str, ft.Container] = {}
        layers: list[ft.Control] = [self.body, self.craters, *self.stars, self.cloud_a, self.cloud_b, back, self.dusk]
        for owner in ("you", "partner"):
            cx = self.cx[owner]
            self.glows[owner] = ft.Container(
                left=cx - 55, top=PLANT_BOTTOM - 100, width=110, height=110, border_radius=55, opacity=0, scale=0.5,
                gradient=ft.RadialGradient(colors=["#99FFE08A", "#00FFE08A"], center=ft.alignment.center, radius=0.5),
                animate_opacity=ft.Animation(900, ft.AnimationCurve.EASE_OUT),
                animate_scale=ft.Animation(900, ft.AnimationCurve.EASE_OUT_BACK),
            )
            self.switchers[owner] = ft.AnimatedSwitcher(
                content=self._plant_img(owner, 0, grown=True), transition=ft.AnimatedSwitcherTransition.FADE,
                duration=450, reverse_duration=300,
            )
            self.slots[owner] = ft.Container(
                left=cx - PLANT_W / 2, top=PLANT_BOTTOM - PLANT_H, width=PLANT_W, height=PLANT_H,
                content=self.switchers[owner], rotate=ft.Rotate(0, alignment=BOTTOM_CENTER),
                animate_rotation=ft.Animation(2600, ft.AnimationCurve.EASE_IN_OUT),
            )
            layers += [self.glows[owner], self.slots[owner]]
        for owner in ("you", "partner"):
            layers.append(ft.Image(src=IMG + f"pot_{owner}.png", left=self.cx[owner] - POT_W / 2, top=POT_TOP,
                                   width=POT_W, height=POT_H, fit=ft.ImageFit.CONTAIN))
        layers.append(ft.Image(src=IMG + "front.png", left=0, top=0, width=W, height=SCENE_H, fit=ft.ImageFit.FILL))

        # приглашение вместо растения напарника, пока друга нет
        self.invite_btn = ft.Container(
            left=self.cx["partner"] - 19, top=PLANT_BOTTOM - 66, width=38, height=38, border_radius=19, bgcolor=theme.WHITE,
            border=ft.border.all(2, theme.PRIMARY_SOFT), alignment=ft.alignment.center, visible=False,
            shadow=ft.BoxShadow(blur_radius=10, color=theme.SHADOW, offset=ft.Offset(0, 3)),
            content=ft.Icon(ui.icon("PERSON_ADD"), color=theme.PRIMARY, size=19), tooltip="Позвать друга",
            on_click=lambda e: self.on_invite(), animate_scale=ft.Animation(900, ft.AnimationCurve.EASE_IN_OUT),
        )
        # бабочка не летает по сцене, а лениво парит у цветка (сдвиг в долях её размера), как Тишка
        self.butterfly = ft.Image(src=IMG + "butterfly.png", left=W * 0.34, top=124, width=22, height=19,
                                  offset=ft.Offset(0, 0), animate_offset=ft.Animation(3200, ft.AnimationCurve.EASE_IN_OUT))
        self.sparks = [
            ft.Container(left=x, top=y, opacity=0, scale=0.6, animate_opacity=ft.Animation(700, ft.AnimationCurve.EASE_IN_OUT),
                         animate_scale=ft.Animation(700, ft.AnimationCurve.EASE_OUT_BACK),
                         content=ft.Icon(ui.icon("AUTO_AWESOME"), color="#FFC93C", size=size))
            for x, y, size in [(self.cx["you"] + 20, 104, 16), (self.cx["you"] - 38, 126, 12),
                               (self.cx["partner"] - 38, 100, 14), (self.cx["partner"] + 24, 124, 12)]
        ]
        layers += [self.invite_btn, self.butterfly, *self.sparks]

        # Тишка: снаружи ездит (left/top), внутри парит (offset) и меняет настроение (две картинки)
        self.calm = ft.Container(content=ft.Image(src=f"{ui.ILLUSTRATIONS}tishka_calm.png", width=TISHKA_W, height=TISHKA_H,
                                                  fit=ft.ImageFit.CONTAIN), opacity=1, animate_opacity=ft.Animation(300))
        self.smile = ft.Container(content=ft.Image(src=f"{ui.ILLUSTRATIONS}tishka_smile.png", width=TISHKA_W, height=TISHKA_H,
                                                   fit=ft.ImageFit.CONTAIN), opacity=0, animate_opacity=ft.Animation(300))
        self.tishka_inner = ft.Container(
            content=ft.Stack([self.calm, self.smile], width=TISHKA_W, height=TISHKA_H), offset=ft.Offset(0, 0),
            animate_offset=ft.Animation(1700, ft.AnimationCurve.EASE_IN_OUT), scale=1,
            animate_scale=ft.Animation(600, ft.AnimationCurve.EASE_OUT_BACK),
        )
        self.tishka = ft.Container(
            left=self.mid - TISHKA_W / 2, top=TISHKA_TOP, width=TISHKA_W, height=TISHKA_H, content=self.tishka_inner,
            animate_position=ft.Animation(900, ft.AnimationCurve.EASE_IN_OUT), on_click=self._tap, tooltip="Тишка",
        )
        self.fx_index = len(layers)  # праздничные эффекты вставляются сюда: над садом, под Тишкой
        layers.append(self.tishka)

        # реплика: пузырь с хвостиком к Тишке
        self.say_text = self._say_text("")
        self.say_switch = ft.AnimatedSwitcher(content=self.say_text, transition=ft.AnimatedSwitcherTransition.FADE,
                                              duration=350, reverse_duration=200)
        self.tail = ft.Container(left=self.mid - 6, top=45, width=12, height=12, border_radius=3, bgcolor=theme.WHITE,
                                 rotate=ft.Rotate(math.pi / 4), animate_position=ft.Animation(900, ft.AnimationCurve.EASE_IN_OUT))
        self.bubble = ft.Container(
            left=12, top=8, width=W - 24, height=46, bgcolor=theme.WHITE, border_radius=18,
            padding=ft.padding.symmetric(horizontal=14), alignment=ft.alignment.center, content=self.say_switch,
            shadow=ft.BoxShadow(blur_radius=12, color=theme.SHADOW, offset=ft.Offset(0, 3)), on_click=self._tap,
        )
        layers += [self.tail, self.bubble]

        self.stack = ft.Stack(layers, width=W, height=SCENE_H)
        self.scene = ft.Container(content=self.stack, width=W, height=SCENE_H,
                                  gradient=self._sky_gradient(SKIES["day"]["colors"]))
        self.legend = ft.Container(padding=ft.padding.symmetric(horizontal=18, vertical=12))
        self.stats = ft.Container(padding=ft.padding.only(left=14, right=14, bottom=14))
        self.control = ft.Container(
            content=ft.Column([self.scene, self.legend, self.stats], spacing=0), width=W, bgcolor=theme.CARD,
            border_radius=28, clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            shadow=ft.BoxShadow(blur_radius=30, color="#266C5CE7", offset=ft.Offset(0, 12)),
        )

    @staticmethod
    def _sky_gradient(colors: list[str]) -> ft.LinearGradient:
        return ft.LinearGradient(begin=ft.alignment.top_center, end=ft.alignment.bottom_center, colors=colors,
                                 stops=[0, 0.55, 1])

    @staticmethod
    def _say_text(value: str) -> ft.Text:
        return ui.txt(value, 13, ui.W_SEMI, theme.TEXT, text_align=ft.TextAlign.CENTER, max_lines=2,
                      overflow=ft.TextOverflow.ELLIPSIS)

    def _plant_img(self, owner: str, stage: int, grown: bool) -> ft.Container:
        """Картинка растения. grown=False: рисуется уменьшенной, потом «вырастает» (см. _pop_in)."""
        return ft.Container(
            content=ft.Image(src=IMG + f"plant_{owner}_{stage}.png", width=PLANT_W, height=PLANT_H, fit=ft.ImageFit.CONTAIN),
            scale=ft.Scale(1 if grown else 0.55, alignment=BOTTOM_CENTER),
            animate_scale=ft.Animation(900, ft.AnimationCurve.ELASTIC_OUT),
        )

    # ---------- данные ----------

    def apply(self, garden: dict, has_habits: bool = True, missed: bool = False, hour: int | None = None) -> None:
        """Расставляет состояние садика. Ничего не обновляет на экране: это делает экран и run_pending()."""
        hour = datetime.now().hour if hour is None else hour
        first = self.garden is None
        self.garden, self.has_habits, self.missed = garden, has_habits, missed
        partner = garden.get("partner")

        self._set_sky(hour)
        self._apply_stage("you", stage_for(garden.get("me_done", 0), garden.get("me_total", 0)), first)
        if partner:
            self._apply_stage("partner", stage_for(garden.get("partner_done", 0), garden.get("partner_total", 0)), first)
        self.slots["partner"].visible = bool(partner)
        self.glows["partner"].visible = bool(partner)
        self.invite_btn.visible = not partner

        bloomed = garden_text.both_bloomed(garden)
        newly = bloomed and not self._bloomed
        was_celebrated = self._celebrated_today(garden) if bloomed else False
        self._bloomed = bloomed
        for glow in self.glows.values():  # после праздника цветы тихо светятся
            glow.opacity = 0.55 if bloomed else 0
            glow.scale = 1.1 if bloomed else 0.5

        smiling = bloomed or garden_text.my_bloomed(garden)
        self.calm.opacity, self.smile.opacity = (0, 1) if smiling else (1, 0)
        self.tishka_inner.scale = 1.12 if bloomed else 1
        self._set_line(self._line())
        self.legend.content = self._legend(garden)
        self.stats.content = self._stats(garden) if has_habits else None
        self.stats.visible = has_habits

        # праздник: при открытии приложения один раз в день, а дальше каждый раз, когда садик расцветает на глазах
        if bloomed and ((first and not was_celebrated) or (newly and not first)):
            self._mark_celebrated(garden)
            self._pending.append(lambda: self._start(self._celebrate))

    def _apply_stage(self, owner: str, stage: int, first: bool) -> None:
        old = self._stage[owner]
        if old == stage:
            return
        grown = first or old is None
        img = self._plant_img(owner, stage, grown=grown)
        self.switchers[owner].content = img
        if not grown:
            self._pending.append(lambda img=img: self._start(lambda gen: self._pop_in(img)))
        self._stage[owner] = stage

    def _set_sky(self, hour: int) -> None:
        sky = SKIES[sky_period(hour)]
        self.scene.gradient = self._sky_gradient(sky["colors"])
        self.body.bgcolor = sky["body"]
        self.body.top = self.craters.top = sky["top"]
        glow = "#66FFF6D8" if sky["night"] else "#55" + sky["body"][1:]
        self.body.shadow = ft.BoxShadow(blur_radius=26, spread_radius=6, color=glow)
        self.craters.opacity = 1 if sky["night"] else 0
        self.dusk.opacity = 1 if sky["night"] else 0
        for star in self.stars:
            star.opacity = 0.9 if sky["night"] else 0
        for cloud in (self.cloud_a, self.cloud_b):
            cloud.opacity = 0.35 if sky["night"] else (0.92 if cloud is self.cloud_a else 0.8)

    def _line(self) -> str:
        if not self.has_habits:
            return garden_text.pick(garden_text.NO_HABITS, self.seed)
        return garden_text.tishka_line(self.garden or {}, datetime.now().hour, self.seed, self.missed)

    def _set_line(self, line: str) -> None:
        if self._busy:  # Тишка занята (поливает или празднует): новая реплика прозвучит после
            self._line_after = line
            return
        if getattr(self.say_text, "value", None) != line:
            self.say_text = self._say_text(line)
            self.say_switch.content = self.say_text

    def _celebrated_today(self, garden: dict) -> bool:
        try:
            return self.app.api.storage.get(CELEBRATED_KEY) == self._celebration_key(garden)
        except Exception:
            return False

    def _mark_celebrated(self, garden: dict) -> None:
        try:
            self.app.api.storage.set(CELEBRATED_KEY, self._celebration_key(garden))
        except Exception:
            pass

    @staticmethod
    def _celebration_key(garden: dict) -> str:
        return f"{date.today().isoformat()}:{(garden.get('partner') or {}).get('user_id')}"

    # ---------- подписи под сценой ----------

    @staticmethod
    def _dot(color: str) -> ft.Container:
        return ft.Container(width=10, height=10, border_radius=5, bgcolor=color)

    def _legend(self, garden: dict) -> ft.Row:
        partner = garden.get("partner")
        me_total = garden.get("me_total", 0)
        you_text = f"Ты · {garden.get('me_done', 0)} из {me_total}" if me_total else "Ты · пока без привычек"
        you = ft.Row([self._dot(theme.PRIMARY), ui.txt(you_text, 14, ui.W_SEMI)], spacing=8)
        if partner:
            many = len(garden.get("partners") or []) > 1
            parts: list[ft.Control] = [
                self._dot(theme.GREEN_DARK),
                ui.txt(f"{partner['name']} · {garden.get('partner_done', 0)} из {garden.get('partner_total', 0)}", 14, ui.W_SEMI,
                       max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            ]
            if many:
                parts.append(ft.Icon(ui.icon("UNFOLD_MORE"), color=theme.MUTED, size=18))
            right = ft.Container(content=ft.Row(parts, spacing=8, alignment=ft.MainAxisAlignment.END), expand=True,
                                 on_click=self._switch if many else None, tooltip="Сменить напарника" if many else None)
        else:
            right = ft.Row([ui.link("Позвать друга ›", lambda e: self.on_invite(), size=14)], expand=True,
                           alignment=ft.MainAxisAlignment.END)
        return ft.Row([you, right], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=12)

    def _switch(self, e=None) -> None:
        partners = (self.garden or {}).get("partners") or []
        if len(partners) > 1:
            self.on_switch(partners[1]["user_id"])  # следующий по списку; выбранный всегда первый

    # ---------- статистика ----------

    def _tile(self, icon_name: str, fg: str, bg: str, value: str, caption: str, note: str | None = None) -> ft.Container:
        """Плитка статистики: значком, крупным числом и подписью (число отдельно от единицы, чтобы не обрезалось)."""
        lines: list[ft.Control] = [ui.muted(caption, 11, max_lines=2)]
        if note:
            lines.append(ui.txt(note, 11, ui.W_SEMI, fg, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS))
        return ft.Container(
            expand=1,
            content=ft.Column(
                [
                    ft.Row([ui.circle_icon(icon_name, bg, fg, 26), ui.txt(value, 18, ui.W_BOLD, max_lines=1)], spacing=6,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    *lines,
                ],
                spacing=2,
            ),
        )

    def _week(self, days: list[dict], solo: bool) -> ft.Control:
        today = days[-1]["date"] if days else None
        cells = []
        for day in days:
            state = day["state"]
            tip = {"both": "Вдвоём", "me": "Только ты", "partner": "Только напарник", "none": "Не всё сделано", "off": "Отдых"}[state]
            if state == "both":
                shape = ft.Container(width=28, height=28, border_radius=14, alignment=ft.alignment.center,
                                     gradient=ft.LinearGradient(begin=ft.alignment.top_left, end=ft.alignment.bottom_right,
                                                                colors=[theme.PRIMARY, theme.GREEN]),
                                     content=ft.Icon(ui.icon("LOCAL_FLORIST"), color=theme.WHITE, size=15))
            elif state == "me" or (state == "partner" and not solo):
                bg, fg = (theme.PRIMARY_SOFT, theme.PRIMARY) if state == "me" else (theme.GREEN_SOFT, theme.GREEN_DARK)
                shape = ft.Container(width=28, height=28, border_radius=14, bgcolor=bg, alignment=ft.alignment.center,
                                     content=ft.Container(width=8, height=8, border_radius=4, bgcolor=fg))
            elif state == "none":
                shape = ft.Container(width=28, height=28, border_radius=14, border=ft.border.all(1.5, theme.BORDER))
            else:
                shape = ft.Container(width=28, height=28, alignment=ft.alignment.center,
                                     content=ft.Container(width=4, height=4, border_radius=2, bgcolor=theme.BORDER))
            if day["date"] == today:  # сегодняшний день в кольце
                shape = ft.Container(content=shape, padding=2, border_radius=18, border=ft.border.all(1.5, theme.PRIMARY))
            else:
                shape = ft.Container(content=shape, padding=3.5)
            letter = WEEK_LETTERS[day["weekday"] % 7]
            cells.append(ft.Container(
                content=ft.Column([shape, ui.muted(letter, 10)], spacing=1, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                tooltip=tip,
            ))
        return ft.Row(cells, alignment=ft.MainAxisAlignment.SPACE_BETWEEN)

    def _stats(self, garden: dict) -> ft.Container:
        partner = garden.get("partner")
        days = garden.get("week") or []  # на старом сервере недели нет: тогда и подписи «Эта неделя» не нужно
        if partner:
            streak = garden.get("together_streak", 0)
            best = garden.get("best_together_streak", 0)
            bloom = garden.get("bloom_days", 0)
            total = max(garden.get("me_total", 0), garden.get("partner_total", 0))
            word = garden_text.plural(streak, ("день", "дня", "дней"))
            tiles = [
                self._tile("LOCAL_FIRE_DEPARTMENT", theme.ORANGE, theme.ORANGE_SOFT, str(streak), f"{word} общей серии",
                           note=f"рекорд {best}" if best > streak else ("это рекорд!" if streak >= 3 else None)),
                self._tile("LOCAL_FLORIST", theme.PRIMARY, theme.PRIMARY_SOFT, str(bloom),
                           f"{garden_text.plural(bloom, ('день', 'дня', 'дней'))} цвели вместе"),
                self._tile("FAVORITE", theme.GREEN_DARK, theme.GREEN_SOFT, f"{garden.get('both_today', 0)} из {total}",
                           "сделали вместе сегодня"),
            ]
            caption = "Эта неделя вдвоём"
        else:
            streak = garden.get("my_streak", 0)
            tiles = [
                self._tile("LOCAL_FIRE_DEPARTMENT", theme.ORANGE, theme.ORANGE_SOFT, str(streak),
                           f"{garden_text.plural(streak, ('день', 'дня', 'дней'))} подряд, твоя серия"),
                self._tile("LOCAL_FLORIST", theme.PRIMARY, theme.PRIMARY_SOFT,
                           f"{garden.get('me_done', 0)} из {garden.get('me_total', 0)}", "сделано сегодня"),
                self._tile("PERSON_ADD", theme.GREEN_DARK, theme.GREEN_SOFT, "Друг", "вдвоём привычнее"),
            ]
            caption = "Эта неделя"
        rows: list[ft.Control] = [ft.Row(tiles, spacing=8, vertical_alignment=ft.CrossAxisAlignment.START)]
        if days:
            rows += [ft.Divider(height=1, color=theme.BORDER), ui.muted(caption, 11), self._week(days, solo=not partner)]
        return ft.Container(
            bgcolor="#F6F5FF", border_radius=20, padding=ft.padding.symmetric(horizontal=14, vertical=12),
            content=ft.Column(rows, spacing=8),
        )

    # ---------- что играет после показа ----------

    def run_pending(self) -> None:
        """Запускает накопленные эффекты (рост, праздник). Вызывать, когда экран уже на странице."""
        todo, self._pending = self._pending, []
        for effect in todo:
            effect()

    def _start(self, target: Callable[[int], None]) -> None:
        self._gen += 1
        gen = self._gen
        threading.Thread(target=self._guard, args=(target, gen), daemon=True).start()

    def _guard(self, target: Callable[[int], None], gen: int) -> None:
        try:
            target(gen)
        except Exception:
            pass  # анимация не должна ронять приложение: экран мог закрыться посреди эффекта

    def _update(self) -> None:
        self.stack.update()

    def _tap(self, e=None) -> None:
        """Нажатие на Тишку: она говорит следующую фразу."""
        if self._busy:
            return
        self.seed += 1
        self._set_line(self._line())
        self._update()

    def _pop_in(self, img: ft.Container) -> None:
        time.sleep(0.12)
        img.scale = ft.Scale(1, alignment=BOTTOM_CENTER)
        img.update()

    def water(self) -> None:
        """Тишка летит к твоему растению и поливает его. Вызывать в момент, когда отмечаешь привычку."""
        if self._busy or not self.has_habits:
            return
        threading.Thread(target=self._guard, args=(self._water, self._gen), daemon=True).start()

    def _drop(self, x: float, y: float) -> ft.Container:
        return ft.Container(left=x, top=y, opacity=0, animate_opacity=ft.Animation(250),
                            animate_position=ft.Animation(650, ft.AnimationCurve.EASE_IN),
                            content=ft.Icon(ui.icon("WATER_DROP"), color="#4FB6F5", size=13))

    def _water(self, gen: int) -> None:
        with self._fx_lock:
            self._busy = True
            try:
                target = min(max(self.cx["you"] - TISHKA_W / 2, 4), self.W - TISHKA_W - 4)
                self._swap_line(garden_text.watering_line(self.seed + int(time.time()) % 7))
                self.calm.opacity, self.smile.opacity = 0, 1
                self.tishka.left, self.tishka.top = target, TISHKA_TOP + 12
                self.tail.left = target + TISHKA_W / 2 - 6
                self._update()
                time.sleep(1.0)
                for _ in range(2):
                    drops = [self._drop(self.cx["you"] - 26 + i * 13, TISHKA_TOP + TISHKA_H - 4) for i in range(5)]
                    self._insert(drops)
                    time.sleep(0.06)
                    for i, drop in enumerate(drops):
                        drop.opacity, drop.top = 1, PLANT_BOTTOM - 74 + (i % 2) * 6
                    self._update()
                    time.sleep(0.55)
                    for drop in drops:
                        drop.opacity = 0
                    self._update()
                    time.sleep(0.35)
                    self._remove(drops)
                self.tishka.left, self.tishka.top = self.mid - TISHKA_W / 2, TISHKA_TOP
                self.tail.left = self.mid - 6
                self._update()
                time.sleep(0.9)
            finally:
                self._busy = False
                self._finish_line()

    def _celebrate(self, gen: int) -> None:
        """Оба цветка расцвели: свечение, Тишка в центре, конфетти, сердечки, искры, поздравление."""
        with self._fx_lock:
            self._busy = True
            try:
                time.sleep(0.5)  # дать цветам раскрыться
                self.tishka.left, self.tishka.top = self.mid - TISHKA_W / 2, TISHKA_TOP
                self.tail.left = self.mid - 6
                self.calm.opacity, self.smile.opacity = 0, 1
                self.tishka_inner.scale = 1.2
                for glow in self.glows.values():
                    glow.opacity, glow.scale = 0.95, 1.3
                self._swap_line(garden_text.celebration_line(self.garden or {}, self.seed))
                self._update()

                y0 = TISHKA_TOP + TISHKA_H * 0.55
                pieces = []
                for _ in range(22):
                    pieces.append(ft.Container(
                        left=self.mid - 3, top=y0, width=random.choice((6, 7, 8)), height=random.choice((10, 12)), border_radius=2,
                        bgcolor=random.choice(CONFETTI), rotate=random.uniform(0, 3), opacity=1,
                        animate_position=ft.Animation(800, ft.AnimationCurve.EASE_OUT),
                        animate_rotation=ft.Animation(1400, ft.AnimationCurve.EASE_OUT),
                        animate_opacity=ft.Animation(900, ft.AnimationCurve.EASE_IN),
                    ))
                hearts = [
                    ft.Container(left=self.mid - 9 + dx, top=PLANT_BOTTOM - 40, opacity=0,
                                 animate_position=ft.Animation(1100, ft.AnimationCurve.EASE_OUT),
                                 animate_opacity=ft.Animation(500),
                                 content=ft.Icon(ui.icon("FAVORITE"), color=color, size=size))
                    for dx, color, size in [(-26, theme.PRIMARY, 18), (0, theme.RED, 22), (26, theme.GREEN, 18)]
                ]
                self._insert(pieces + hearts)
                time.sleep(0.08)
                for piece in pieces:
                    angle = random.uniform(math.pi * 1.08, math.pi * 1.92)
                    reach = random.uniform(60, min(150, self.W / 2 - 16))
                    piece.left = self.mid + reach * math.cos(angle) * 1.15
                    piece.top = y0 + reach * math.sin(angle) * 0.85
                    piece.rotate = piece.rotate + random.uniform(2, 6)
                for heart in hearts:
                    heart.opacity, heart.top = 1, PLANT_BOTTOM - 100
                for spark in self.sparks:
                    spark.opacity, spark.scale = 1, 1.25
                self._update()
                time.sleep(0.9)
                for piece in pieces:  # конфетти опадает
                    piece.animate_position = ft.Animation(1100, ft.AnimationCurve.EASE_IN)
                    piece.top = piece.top + random.uniform(70, 120)
                    piece.opacity = 0
                for heart in hearts:
                    heart.top, heart.opacity = PLANT_BOTTOM - 150, 0
                self._update()
                time.sleep(1.3)
                self._remove(pieces + hearts)
                self.tishka_inner.scale = 1.12
                for glow in self.glows.values():  # праздник стихает: цветы тихо светятся
                    glow.opacity, glow.scale = 0.55, 1.1
                for spark in self.sparks:
                    spark.opacity, spark.scale = 0, 0.6
                self._update()
                time.sleep(1.2)
            finally:
                self._busy = False
                self._finish_line()

    def _insert(self, controls: list[ft.Control]) -> None:
        index = self.stack.controls.index(self.tishka)
        self.stack.controls[index:index] = controls
        self._update()

    def _remove(self, controls: list[ft.Control]) -> None:
        for control in controls:
            if control in self.stack.controls:
                self.stack.controls.remove(control)
        self._update()

    def _swap_line(self, line: str) -> None:
        self.say_text = self._say_text(line)
        self.say_switch.content = self.say_text

    def _finish_line(self) -> None:
        line, self._line_after = self._line_after, None
        self._swap_line(line if line is not None else self._line())
        smiling = bool(self.garden) and (garden_text.both_bloomed(self.garden) or garden_text.my_bloomed(self.garden))
        self.calm.opacity, self.smile.opacity = (0, 1) if smiling else (1, 0)
        self.tishka.left, self.tishka.top = self.mid - TISHKA_W / 2, TISHKA_TOP
        self.tail.left = self.mid - 6
        try:
            self._update()
        except Exception:
            pass

    # ---------- постоянное оживление ----------

    def start(self, is_alive: Callable[[], bool]) -> None:
        if self._running:
            return
        self._running = True
        threading.Thread(target=self._loop, args=(is_alive,), daemon=True).start()

    def stop(self) -> None:
        self._running = False

    def _loop(self, is_alive: Callable[[], bool]) -> None:
        try:
            while self._running:
                time.sleep(0.8)
                if not self._running or not is_alive():
                    return
                self._tick += 1
                try:
                    if self._ambient(self._tick):
                        self._update()
                except Exception:
                    return
        finally:
            self._running = False

    def _ambient(self, n: int) -> bool:
        """Один шаг оживления. Возвращает True, если что-то изменилось и нужно обновить экран."""
        changed = False
        W = self.W
        if not self._busy and n % 2 == 0:  # Тишка парит
            self.tishka_inner.offset = ft.Offset(0, -0.07 if (n // 2) % 2 else 0.04)
            changed = True
        if n % 3 == 0:  # растения качаются, у второго качание в противофазе
            swing = 0.035 if (n // 3) % 2 else -0.035
            self.slots["you"].rotate = ft.Rotate(swing, alignment=BOTTOM_CENTER)
            self.slots["partner"].rotate = ft.Rotate(-swing, alignment=BOTTOM_CENTER)
            self.body.scale = 1.1 if (n // 3) % 2 else 1
            self.invite_btn.scale = 1.1 if (n // 3) % 2 else 1
            changed = True
        if n % 8 == 0:  # облака плывут туда и обратно
            right = (n // 8) % 2 == 0
            self.cloud_a.left = W - 100 if right else W - 130
            self.cloud_b.left = 66 if right else 96
            changed = True
        if n % 4 == 0:  # бабочка плавно перепархивает между четырьмя точками рядом с цветком
            self.butterfly.offset = BUTTERFLY_PATH[(n // 4) % len(BUTTERFLY_PATH)]
            changed = True
        if self.stars and self.stars[0].opacity:  # звёзды мерцают
            for i, star in enumerate(self.stars):
                star.opacity = 0.45 if (n + i) % 3 == 0 else 0.95
            changed = True
        if self._bloomed and not self._busy:  # цветущий садик искрится
            for i, spark in enumerate(self.sparks):
                on = (n + i) % 3 != 0
                spark.opacity, spark.scale = (0.95, 1.0) if on else (0, 0.5)
            changed = True
        elif not self._bloomed:
            for spark in self.sparks:
                spark.opacity = 0
        return True or changed
