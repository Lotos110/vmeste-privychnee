"""Рейтинг: «Серия» и «Неделя», списки «Друзья», «Все» и «По привычке».

Сервер сам считает места (GET /ratings). Общий список и список по привычке видят только те, кто сам
включил участие, и только свою возрастную группу; друзья видны друг другу всегда.
"""

import flet as ft

import theme
from components import common as ui
from core import TAB_PROFILE, TAB_RATING, Screen

METRICS = [("streak", "Серия"), ("week", "Неделя")]
SCOPES = [("friends", "Друзья"), ("global", "Все"), ("habit", "По привычке")]
SUBTITLES = {
    "friends": "Растём вместе с друзьями",
    "global": "Участники твоей возрастной группы",
    "habit": "Те, кто растёт в той же привычке",
}

MEDALS = {1: "#F2B93B", 2: "#A9B1C6", 3: "#D98B55"}  # золото, серебро, бронза
# ступени пьедестала: светлый верх и насыщенный низ
PEDESTALS = {1: ["#FFDD83", "#F2B93B"], 2: ["#E3E7F2", "#A9B1C6"], 3: ["#F7C7A6", "#D98B55"]}
ROW_SHADOW = ft.BoxShadow(blur_radius=10, color=theme.SHADOW, offset=ft.Offset(0, 3))


def value_text(metric: str, value: int) -> str:
    if metric == "streak":
        return ui.days_text(value)
    return f"{value} {ui.plural(value, ('отметка', 'отметки', 'отметок'))}"


def rank_badge(rank: int, size: int = 30) -> ft.Container:
    """Номер места: у первых трёх цветная медаль, у остальных мягкая плашка."""
    color = MEDALS.get(rank)
    return ft.Container(
        width=size,
        height=size,
        border_radius=size / 2,
        bgcolor=color or "#F1EFFB",
        alignment=ft.alignment.center,
        content=ui.txt(str(rank), size * 0.45, ui.W_BOLD, theme.WHITE if color else theme.MUTED),
    )


def value_pill(text: str, on_dark: bool = False, size: int = 12) -> ft.Container:
    return ft.Container(
        content=ui.txt(text, size, ui.W_SEMI, theme.PRIMARY, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
        padding=ft.padding.symmetric(horizontal=10, vertical=4),
        border_radius=12,
        bgcolor=theme.WHITE if on_dark else theme.PRIMARY_SOFT,
    )


def gap_line(metric: str, items: list[dict], my_rank: int | None) -> str | None:
    """Подсказка «До 2-го места: ещё 3 дня» по списку мест; None, если подсказывать нечего."""
    if my_rank is None:
        return None
    mine = next((i for i, item in enumerate(items) if item["is_me"]), None)
    if mine is None:
        return None
    if mine == 0:
        return "Ты впереди всех. Так держать!" if len(items) > 1 else None
    above = items[mine - 1]
    gap = above["value"] - items[mine]["value"]
    if gap <= 0 or above["rank"] >= my_rank:
        return None
    return f"До {above['rank']}-го места: ещё {value_text(metric, gap)}"


class RatingScreen(Screen):
    tab_index = TAB_RATING
    title = "Рейтинг"

    def __init__(self, app):
        self.metric = "streak"
        self.scope = "friends"
        self.template_id: int | None = None
        super().__init__(app)

    # ---------- данные ----------

    def body(self):
        app, api = self.app, self.app.api
        me = api.get("/me")
        app.me = me
        access = me.get("community", "ok")
        if access == "too_young":  # младше 12: только друзья, общих списков нет
            self.scope = "friends"

        controls: list[ft.Control] = [
            self._header(),
            ui.segmented([label for _, label in METRICS], self._index(METRICS, self.metric), self.set_metric),
        ]
        if access != "too_young":
            controls.append(
                ft.Row(
                    [ui.chip(label, key == self.scope, lambda e, i=n: self.set_scope(i)) for n, (key, label) in enumerate(SCOPES)],
                    spacing=8,
                )
            )

        if self.scope != "friends" and access == "need_birth_date":
            controls += [
                ui.empty_state("Общий рейтинг открыт с 12 лет. Укажите дату рождения в профиле: "
                               "она нужна только для возраста и не видна другим.", art="trophy"),
                ui.primary_button("Указать дату рождения", lambda e: self.edit_profile(me)),
            ]
            return controls

        if self.scope == "habit":
            templates = api.get("/templates")
            if self.template_id is None or all(t["id"] != self.template_id for t in templates):
                self.template_id = templates[0]["id"] if templates else None
            controls.append(
                ft.Row(
                    [ui.chip(t["title"], t["id"] == self.template_id, lambda e, i=t["id"]: self.set_template(i))
                     for t in templates],
                    scroll=ft.ScrollMode.AUTO,
                    spacing=8,
                )
            )

        params = {"metric": self.metric, "scope": self.scope}
        if self.scope == "habit":
            params["template_id"] = self.template_id
        data = api.get("/ratings", params=params)
        items = data["items"]

        if self.scope == "friends" and len(items) <= 1:  # «1-е из 1» ни о чём не говорит: вместо места зовём друзей
            controls.append(self._alone_card())
        else:
            controls.append(self._my_card(data))
            if not items:
                controls.append(ui.empty_state("Пока в списке никого. Отметьте привычку, и вы можете оказаться первым.",
                                               art="trophy"))
        if len(items) >= 3:
            controls.append(self._podium(items[:3]))
            items = items[3:]
        for item in items:
            controls.append(self._row(item))
        controls.append(self._footnote())
        controls.append(ui.spacer(8))
        return controls

    @staticmethod
    def _index(options, key: str) -> int:
        return next(i for i, (k, _) in enumerate(options) if k == key)

    # ---------- переключатели ----------

    def set_metric(self, index: int) -> None:
        self.metric = METRICS[index][0]
        self.refresh()

    def set_scope(self, index: int) -> None:
        self.scope = SCOPES[index][0]
        self.refresh()

    def set_template(self, template_id: int) -> None:
        self.template_id = template_id
        self.refresh()

    def edit_profile(self, me: dict) -> None:
        from screens.profile import EditProfileScreen

        self.app.push(EditProfileScreen(self.app, me))

    def join(self) -> None:
        self.app.me = self.app.api.patch("/me", {"is_public": True})
        self.app.toast("Вы участвуете в общем рейтинге")
        self.refresh()

    # ---------- части экрана ----------

    def _header(self) -> ft.Row:
        return ft.Row(
            [
                ft.Column([ui.title("Рейтинг", 26), ui.muted(SUBTITLES[self.scope], 14)], spacing=2, expand=True),
                ui.illustration("trophy", 72),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _footnote_text(self) -> str:
        if self.metric == "streak":
            base = "Серия: дни подряд, в которые выполнена хотя бы одна привычка."
        else:
            base = "Неделя: сколько отметок «выполнено» за последние 7 дней."
        if self.scope == "friends":
            return base + " Отметки задним числом больше чем на день не считаются."
        return base + (" Общий список обновляется раз в несколько минут. В нём люди вашей возрастной группы, "
                       "которые сами включили участие. Отметки задним числом больше чем на день не считаются.")

    def _footnote(self) -> ft.Control:
        return ft.Container(
            padding=ft.padding.symmetric(horizontal=4),
            content=ft.Row(
                [ft.Icon(ui.icon("INFO_OUTLINE"), color=theme.MUTED, size=16), ui.muted(self._footnote_text(), 11, expand=True)],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
        )

    def _alone_card(self) -> ft.Control:
        return ui.card(
            ft.Column(
                [
                    ft.Row([ui.circle_icon("GROUP_ADD", theme.GREEN_SOFT, theme.GREEN_DARK, 44),
                            ft.Column([ui.txt("Пока вы здесь одни", 15, ui.W_SEMI),
                                       ui.muted("Позовите друзей по коду, и рейтинг оживёт", 12)], spacing=0, expand=True)],
                           spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    ui.small_button("Добавить друга", lambda e: self.app.open_tab(TAB_PROFILE)),
                ],
                spacing=12,
            ),
            padding=16,
            radius=22,
        )

    def _my_card(self, data: dict) -> ft.Control:
        me = data["me"]
        metric = data["metric"]
        if me["rank"] is not None:
            rows: list[ft.Control] = [
                ft.Row(
                    [
                        ft.Container(width=46, height=46, border_radius=23, bgcolor=theme.WHITE, alignment=ft.alignment.center,
                                     content=ft.Icon(ui.icon("EMOJI_EVENTS"), color=MEDALS.get(me["rank"], theme.PRIMARY), size=26)),
                        ft.Column(
                            [ui.txt("Твоё место", 12, color="#D9D4FF"),
                             ui.txt(f"{me['rank']}-е из {data['total']}", 20, ui.W_BOLD, theme.WHITE)],
                            spacing=0,
                            expand=True,
                        ),
                        value_pill(value_text(metric, me["value"]), on_dark=True, size=13),
                    ],
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            ]
            hint = gap_line(metric, data["items"], me["rank"])
            if hint:
                rows.append(ft.Container(
                    padding=ft.padding.symmetric(horizontal=12, vertical=8), border_radius=12, bgcolor="#26FFFFFF",
                    content=ft.Row([ft.Icon(ui.icon("TRENDING_UP"), color=theme.WHITE, size=16),
                                    ui.txt(hint, 12, ui.W_SEMI, theme.WHITE, expand=True)], spacing=8),
                ))
            return ft.Container(
                padding=16,
                border_radius=24,
                gradient=ft.LinearGradient(begin=ft.alignment.top_left, end=ft.alignment.bottom_right,
                                           colors=theme.BUTTON_GRADIENT),
                shadow=ft.BoxShadow(blur_radius=18, color=theme.BUTTON_SHADOW, offset=ft.Offset(0, 6)),
                content=ft.Column(rows, spacing=12),
            )
        if not me["joined"]:  # общий список, а вы в нём не участвуете
            return ui.card(
                ft.Column(
                    [
                        ui.txt("Вас нет в общем списке", 15, ui.W_SEMI),
                        ui.muted("Участие добровольное: другие увидят ваше имя и аватар. "
                                 "Отключить можно в профиле в любой момент.", 12),
                        ui.small_button("Участвовать в рейтинге", self.app.guard(self.join)),
                    ],
                    spacing=8,
                ),
                padding=16,
                bgcolor=theme.PRIMARY_SOFT,
                radius=22,
                flat=True,
            )
        return ui.card(
            ft.Row(
                [
                    ui.circle_icon("LOCAL_FLORIST", theme.WHITE, theme.PRIMARY, 44),
                    ft.Column([ui.txt("Вы пока не в списке", 15, ui.W_SEMI),
                               ui.muted("Отметьте привычку сегодня, и вы появитесь здесь.", 12)], spacing=2, expand=True),
                ],
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=16,
            bgcolor=theme.PRIMARY_SOFT,
            radius=22,
            flat=True,
        )

    def _podium(self, top: list[dict]) -> ft.Control:
        """Три первых места: второе слева, первое в центре и выше, третье справа."""
        metric = self.metric

        def column(item: dict, height: int, radius: int) -> ft.Column:
            person, rank, mine = item["person"], item["rank"], item["is_me"]
            ring = MEDALS.get(rank, theme.PRIMARY_SOFT)
            photo = ft.Container(
                padding=3,
                border_radius=radius + 3,
                bgcolor=theme.WHITE,
                border=ft.border.all(3, theme.PRIMARY if mine else ring),
                content=ui.avatar(self.app, person["name"], person.get("avatar_url"), radius),
            )
            crown = ft.Icon(ui.icon("WORKSPACE_PREMIUM"), color=MEDALS[1], size=26) if rank == 1 else ft.Container(height=0)
            name = "Ты" if mine else person["name"]
            return ft.Column(
                [
                    crown,
                    photo,
                    ui.txt(name, 13, ui.W_BOLD if mine else ui.W_SEMI, theme.PRIMARY if mine else theme.TEXT,
                           max_lines=1, overflow=ft.TextOverflow.ELLIPSIS, text_align=ft.TextAlign.CENTER),
                    value_pill(value_text(metric, item["value"]), size=11),
                    ft.Row(
                        [
                            ft.Container(
                                expand=True,
                                height=height,
                                alignment=ft.alignment.top_center,
                                padding=ft.padding.only(top=8),
                                border_radius=ft.border_radius.only(top_left=16, top_right=16),
                                gradient=ft.LinearGradient(begin=ft.alignment.top_center, end=ft.alignment.bottom_center,
                                                           colors=PEDESTALS[rank]),
                                content=ui.txt(str(rank), 24, ui.W_BOLD, theme.WHITE),
                            )
                        ],
                    ),
                ],
                spacing=4,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.END,
                expand=1,
            )

        first, second, third = top
        return ft.Container(
            padding=ft.padding.only(left=12, right=12, top=14, bottom=0),
            border_radius=24,
            gradient=ft.LinearGradient(begin=ft.alignment.top_center, end=ft.alignment.bottom_center,
                                       colors=["#F1EEFF", theme.WHITE]),
            shadow=ft.BoxShadow(blur_radius=16, color=theme.SHADOW, offset=ft.Offset(0, 4)),
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            content=ft.Row(
                [column(second, 54, 24), column(first, 78, 30), column(third, 38, 24)],
                vertical_alignment=ft.CrossAxisAlignment.END,
                spacing=8,
            ),
        )

    def _row(self, item: dict) -> ft.Control:
        person = item["person"]
        mine = item["is_me"]
        return ft.Container(
            padding=ft.padding.symmetric(horizontal=12, vertical=10),
            border_radius=18,
            bgcolor="#F4F1FF" if mine else theme.CARD,
            border=ft.border.all(1.5, theme.PRIMARY) if mine else None,
            shadow=None if mine else ROW_SHADOW,
            content=ft.Row(
                [
                    rank_badge(item["rank"]),
                    ui.avatar(self.app, person["name"], person.get("avatar_url"), 20),
                    ui.txt("Ты" if mine else person["name"], 14, ui.W_SEMI, theme.PRIMARY if mine else theme.TEXT,
                           expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                    value_pill(value_text(self.metric, item["value"]), size=12),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )
