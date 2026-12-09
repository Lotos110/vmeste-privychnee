"""Карточка привычки на главном экране и кнопка-отметка (стиль «Садик с Тишкой»: просто и крупно)."""

import flet as ft

import theme
from components import common as ui

def category_colors(category: str | None) -> tuple[str, str]:
    return theme.CATEGORY_COLORS.get(category or "", theme.DEFAULT_CATEGORY_COLORS)


def habit_colors(habit: dict) -> tuple[str, str]:
    """Цвета иконки привычки: выбранные пользователем, иначе по категории шаблона."""
    chosen = theme.HABIT_COLORS.get(habit.get("color") or "")
    return chosen or category_colors(habit.get("category"))


def partners_of(habit: dict) -> list[dict]:
    return [m for m in habit["members"] if not m["is_me"] and m["status"] == "active"]


def check_button(status: str, on_click, size=44, pop=False) -> ft.Container:
    """Кружок отметки: выполнено (фиолетовый, цвет «Тебя» в садике) / срыв / ждёт отметки / сегодня отдых.

    pop=True: «выполнено» рисуется уменьшенным и с анимацией; чтобы кружок «выпрыгнул»,
    после показа экрана ему нужно выставить scale = 1 (это делает HomeScreen).
    """
    common = dict(width=size, height=size, border_radius=size / 2, alignment=ft.alignment.center, on_click=on_click, ink=True)
    if status == "done":
        extra = {}
        if pop:
            extra = dict(scale=0.3, animate_scale=ft.Animation(450, ft.AnimationCurve.ELASTIC_OUT))
        return ft.Container(
            gradient=ft.LinearGradient(begin=ft.alignment.top_left, end=ft.alignment.bottom_right, colors=theme.BUTTON_GRADIENT),
            shadow=ft.BoxShadow(blur_radius=12, color=theme.BUTTON_SHADOW, offset=ft.Offset(0, 4)),
            content=ft.Icon(ui.icon("CHECK"), color=theme.WHITE, size=size * 0.55),
            tooltip="Снять отметку",
            **common,
            **extra,
        )
    if status == "missed":
        return ft.Container(bgcolor=theme.RED_SOFT, content=ft.Icon(ui.icon("CLOSE"), color=theme.RED, size=size * 0.52), **common)
    if status == "off":
        return ft.Container(bgcolor=theme.BG, content=ft.Icon(ui.icon("BEDTIME"), color=theme.MUTED, size=size * 0.5), **common)
    return ft.Container(border=ft.border.all(2, theme.CHECK_RING), tooltip="Отметить", **common)


def streak_text(current: int) -> str:
    return f"{ui.days_text(current)} подряд" if current > 0 else "Начните серию"


def partner_badge(partner: dict, size=30) -> ft.Container:
    """Кружок напарника с первой буквой имени: сделал сегодня (зелёный, с галочкой) или ещё нет (бледный)."""
    done = partner.get("today_status") == "done"
    initial = (partner.get("name") or "?")[:1].upper()
    circle = ft.Container(
        width=size, height=size, border_radius=size / 2, alignment=ft.alignment.center,
        bgcolor=theme.GREEN_SOFT if done else theme.WHITE,
        border=ft.border.all(2, theme.GREEN_DARK if done else theme.CHECK_RING),
        content=ui.txt(initial, 13, ui.W_BOLD, theme.GREEN_DARK if done else theme.MUTED),
        tooltip=f"{partner.get('name', '')}: " + ("сделано" if done else "ещё нет"),
    )
    if not done:
        return circle
    tick = ft.Container(
        width=14, height=14, border_radius=7, bgcolor=theme.GREEN_DARK, alignment=ft.alignment.center,
        border=ft.border.all(1.5, theme.WHITE), right=-2, bottom=-2,
        content=ft.Icon(ui.icon("CHECK"), color=theme.WHITE, size=9),
    )
    return ft.Container(content=ft.Stack([circle, tick], width=size, height=size, clip_behavior=ft.ClipBehavior.NONE),
                        width=size, height=size)


def habit_card(app, habit: dict, on_open, on_toggle, pop=False) -> tuple[ft.Container, ft.Container]:
    """Возвращает (карточку, кнопку-отметку): кнопка нужна экрану для анимации «выпрыгивания»."""
    bg, fg = habit_colors(habit)
    partners = partners_of(habit)
    sub = [ui.muted(streak_text(habit["current_streak"]), 12.5, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)]
    if partners and (habit.get("shared_streak") or 0) > 0:
        sub.append(
            ft.Row(
                [ft.Icon(ui.icon("LOCAL_FIRE_DEPARTMENT"), color=theme.ORANGE, size=13),
                 ui.muted(f"вместе {ui.days_text(habit['shared_streak'])}", 12.5, max_lines=1)],
                spacing=3,
            )
        )
    badges: list[ft.Control] = [partner_badge(p) for p in partners[:2]]
    if len(partners) > 2:
        badges.append(ui.muted(f"+{len(partners) - 2}", 12))
    button = check_button(habit["today_status"], on_toggle, pop=pop)
    card = ui.card(
        ft.Row(
            [
                ui.circle_icon(habit.get("icon") or "CHECK_CIRCLE_OUTLINE", bg, fg, 50),
                ft.Column(
                    [ui.txt(habit["title"], 16.5, ui.W_BOLD, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS), *sub],
                    spacing=2, expand=True,
                ),
                *badges,
                button,
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=10,
        ),
        padding=ft.padding.symmetric(horizontal=14, vertical=13),
        on_click=on_open,
    )
    return card, button
