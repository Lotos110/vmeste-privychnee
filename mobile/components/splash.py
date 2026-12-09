"""Экран ожидания: логотип-сердце бьётся «тук-тук», под ним подпись, которая меняется.

Сервер на бесплатном Render засыпает и просыпается до минуты, поэтому ожидание должно быть приятным и
честным: сначала приветствие по времени суток («Доброе утро!»), потом тёплые фразы, а когда ждать уже
долго, объяснение, что происходит (тексты в splash_text.py).

Splash(page, full=True) занимает весь экран (запуск приложения) и начинает с приветствия. Splash(page)
стоит на месте данных экрана, если они грузятся дольше мгновения, и приветствия не повторяет. start() запускает биение и смену подписей в потоке, stop() останавливает.
"""

import random
import threading
import time
from datetime import datetime

import flet as ft

import splash_text
import theme
from components import common as ui

CAPTION_EVERY = 3.0  # секунд на одну подпись
BEAT = ft.Animation(170, ft.AnimationCurve.EASE_OUT)
RELAX = ft.Animation(450, ft.AnimationCurve.EASE_IN_OUT)


class Splash:
    def __init__(self, page, full: bool = False):
        self.page = page
        self.full = full
        self.greet = full  # «Доброе утро» только на заставке при запуске, на вкладках его нет
        self.seed = random.randrange(8)
        self._running = False
        self._started = 0.0
        size = 104 if full else 76
        halo = round(size * 1.7)
        self.halo = ft.Container(
            width=halo, height=halo, border_radius=halo / 2, opacity=0.55, scale=1,
            gradient=ft.RadialGradient(colors=["#556C5CE7", "#006C5CE7"], center=ft.alignment.center, radius=0.5),
            animate_scale=BEAT, animate_opacity=ft.Animation(170),
        )
        self.heart = ft.Container(content=ui.logo_mark(size), scale=1, animate_scale=BEAT)
        self.caption = ui.txt(splash_text.caption(0, 0, datetime.now().hour, self.greet, self.seed), 16, ui.W_SEMI,
                              text_align=ft.TextAlign.CENTER)
        self.caption_switch = ft.AnimatedSwitcher(
            content=self.caption, transition=ft.AnimatedSwitcherTransition.FADE, duration=450, reverse_duration=250,
        )
        column = ft.Column(
            [
                ft.Stack([self.halo, ft.Container(content=self.heart, alignment=ft.alignment.center, width=halo, height=halo)],
                         width=halo, height=halo),
                ft.Container(content=self.caption_switch, padding=ft.padding.symmetric(horizontal=32), height=44,
                             alignment=ft.alignment.top_center),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER if full else ft.MainAxisAlignment.START,
            spacing=6,
            tight=not full,
        )
        if full:
            self.control = ft.Container(
                content=column, expand=True, alignment=ft.alignment.center,
                gradient=ft.LinearGradient(begin=ft.alignment.top_center, end=ft.alignment.bottom_center,
                                           colors=[theme.BG, "#ECE9FF"]),
            )
        else:
            self.control = ft.Container(content=column, alignment=ft.alignment.top_center,
                                        padding=ft.padding.only(top=96, bottom=40))

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._started = time.monotonic()
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self) -> None:
        self._running = False

    # ---------- внутри потока ----------

    def _run(self) -> None:
        try:
            step, next_caption = 0, time.monotonic() + CAPTION_EVERY
            while self._running:
                self._beat()
                if time.monotonic() >= next_caption and self._running:
                    step += 1
                    next_caption = time.monotonic() + CAPTION_EVERY
                    self._set_caption(splash_text.caption(step, time.monotonic() - self._started, datetime.now().hour,
                                                          self.greet, self.seed))
        except Exception:
            pass  # экран уже закрыт: останавливаемся тихо
        finally:
            self._running = False

    def _pose(self, heart: float, halo: float, glow: float, animation: ft.Animation = BEAT) -> None:
        self.heart.animate_scale = self.halo.animate_scale = animation
        self.heart.scale, self.halo.scale, self.halo.opacity = heart, halo, glow
        self.control.update()

    def _wait(self, seconds: float) -> bool:
        """Спит небольшими шагами, чтобы stop() сработал быстро. False, если остановили."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if not self._running:
                return False
            time.sleep(0.05)
        return self._running

    def _beat(self) -> None:
        """Два удара и пауза: тук-тук ... тук-тук."""
        steps = [(1.16, 1.3, 1.0, BEAT, 0.17), (1.05, 1.1, 0.8, BEAT, 0.12), (1.22, 1.45, 1.0, BEAT, 0.18),
                 (1.0, 1.0, 0.55, RELAX, 0.9)]
        for heart, halo, glow, animation, pause in steps:
            if not self._running:
                return
            self._pose(heart, halo, glow, animation)
            if not self._wait(pause):
                return

    def _set_caption(self, text: str) -> None:
        self.caption = ui.txt(text, 16, ui.W_SEMI, text_align=ft.TextAlign.CENTER)
        self.caption_switch.content = self.caption
        self.control.update()
