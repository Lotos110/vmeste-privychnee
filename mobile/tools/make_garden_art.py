"""Рисует SVG для садика на главном экране: холмы, горшки, растения в четырёх стадиях, облако, бабочку.

Запуск:  python tools/make_garden_art.py   (создаёт tools/art/garden_*.svg)
Затем:   python tools/render_art.py        (SVG -> PNG в assets/images/garden)

Цвета и формы собраны здесь, чтобы растения «Тебя» (фиолетовый цветок) и напарника (мятный тюльпан) делались
из одного описания. Хотите другой цветок или оттенок листьев, правьте PALETTES и функции flower_*.
Сцена нарисована на поле 350×232, растение на поле 120×96 (корень в нижней середине), горшок 64×46.
"""

from pathlib import Path

ART = Path(__file__).resolve().parent / "art"

PALETTES = {
    "you": dict(stem="#2FA57A", leaf_a="#3CB878", leaf_b="#5CD39A", petal="#8B7CFF", petal_dark="#6C5CE7"),
    "partner": dict(stem="#1F8F5A", leaf_a="#1F9D61", leaf_b="#3CB878", petal="#8FE8BC", petal_dark="#2FA57A"),
}


def svg(width: int, height: int, body: str, defs: str = "") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">\n'
        f"  <defs>{defs}</defs>\n{body}\n</svg>\n"
    )


def leaf(d: str, fill: str, vein: str | None = None) -> str:
    out = f'<path d="{d}" fill="{fill}"/>'
    if vein:
        out += f'<path d="{vein}" fill="none" stroke="#FFFFFF" stroke-opacity="0.38" stroke-width="1.6" stroke-linecap="round"/>'
    return out


def daisy(cx: float, cy: float, r: float, petal: str, center: str = "#FFD166") -> str:
    """Цветок «Тебя»: шесть лепестков и жёлтая серединка."""
    import math

    parts = []
    for k in range(6):
        a = math.radians(60 * k - 90)
        parts.append(f'<circle cx="{cx + 1.25 * r * math.cos(a):.1f}" cy="{cy + 1.25 * r * math.sin(a):.1f}" r="{r:.1f}" fill="{petal}"/>')
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r * 0.78:.1f}" fill="{center}"/>')
    parts.append(f'<circle cx="{cx - r * 0.22:.1f}" cy="{cy - r * 0.25:.1f}" r="{r * 0.26:.1f}" fill="#FFFFFF" fill-opacity="0.65"/>')
    return "".join(parts)


def tulip(cx: float, cy: float, scale: float, fill: str, stroke: str) -> str:
    """Цветок напарника: тюльпан с тремя зубцами."""
    d = (
        f"M{cx} {cy + 12 * scale} C{cx - 18 * scale} {cy + 9 * scale} {cx - 22 * scale} {cy - 10 * scale} {cx - 19 * scale} {cy - 20 * scale} "
        f"L{cx - 9 * scale} {cy - 10 * scale} L{cx} {cy - 26 * scale} L{cx + 9 * scale} {cy - 10 * scale} L{cx + 19 * scale} {cy - 20 * scale} "
        f"C{cx + 22 * scale} {cy - 10 * scale} {cx + 18 * scale} {cy + 9 * scale} {cx} {cy + 12 * scale}z"
    )
    shine = f"M{cx - 8 * scale} {cy + 2 * scale} C{cx - 11 * scale} {cy - 4 * scale} {cx - 12 * scale} {cy - 9 * scale} {cx - 11 * scale} {cy - 13 * scale}"
    return (
        f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="2.2" stroke-linejoin="round"/>'
        f'<path d="{shine}" fill="none" stroke="#FFFFFF" stroke-opacity="0.6" stroke-width="2" stroke-linecap="round"/>'
    )


def plant(owner: str, stage: int) -> str:
    """Растение: стадия 0 росток, 1 тянется, 2 бутон, 3 цветёт. Корень в (60, 96)."""
    p = PALETTES[owner]
    out = []
    if stage == 0:
        out.append(f'<path d="M60 96 C60 91 60 86 60 80" fill="none" stroke="{p["stem"]}" stroke-width="4.5" stroke-linecap="round"/>')
        out.append(leaf("M60 88 C50 88 44 82 44 74 C54 74 60 80 60 88z", p["leaf_a"]))
        out.append(leaf("M60 83 C70 83 76 77 76 69 C66 69 60 75 60 83z", p["leaf_b"]))
    elif stage == 1:
        out.append(f'<path d="M60 96 C60 84 58 72 60 62" fill="none" stroke="{p["stem"]}" stroke-width="5" stroke-linecap="round"/>')
        out.append(leaf("M60 86 C46 86 38 78 38 67 C52 67 60 74 60 86z", p["leaf_a"], "M58 82 C52 76 46 72 42 70"))
        out.append(leaf("M60 72 C74 72 83 64 83 53 C68 53 60 60 60 72z", p["leaf_b"], "M62 68 C68 62 74 58 79 56"))
    else:
        top = 44 if stage == 2 else 40
        out.append(f'<path d="M60 96 C60 80 57 60 60 {top}" fill="none" stroke="{p["stem"]}" stroke-width="5.2" stroke-linecap="round"/>')
        out.append(leaf("M60 86 C42 86 31 76 31 63 C50 63 60 72 60 86z", p["leaf_a"], "M58 82 C50 74 42 69 35 66"))
        out.append(leaf("M60 70 C78 70 89 60 89 47 C70 47 60 56 60 70z", p["leaf_b"], "M62 66 C70 58 78 53 85 50"))
        if stage == 2:
            if owner == "you":
                out.append(f'<circle cx="60" cy="38" r="9" fill="{p["petal"]}"/>')
                out.append(f'<path d="M52 42 C52 33 56 28 60 28 C58 33 58 38 60 47 C55 47 52 45 52 42z" fill="{p["petal_dark"]}" fill-opacity="0.55"/>')
                out.append('<circle cx="56.5" cy="34.5" r="2.4" fill="#FFFFFF" fill-opacity="0.7"/>')
            else:
                out.append(f'<ellipse cx="60" cy="36" rx="8" ry="12" fill="{p["petal"]}" stroke="{p["petal_dark"]}" stroke-width="2.2"/>')
                out.append('<path d="M55 40 C54 34 55 30 57 27" fill="none" stroke="#FFFFFF" stroke-opacity="0.65" stroke-width="2" stroke-linecap="round"/>')
            out.append(leaf("M60 46 C54 46 50 43 49 39 C55 39 59 41 60 46z", p["leaf_a"]))
            out.append(leaf("M60 46 C66 46 70 43 71 39 C65 39 61 41 60 46z", p["leaf_b"]))
        else:
            # боковой бутончик на веточке: цветок не одинок
            out.append(f'<path d="M60 66 C68 64 76 60 80 54" fill="none" stroke="{p["stem"]}" stroke-width="3" stroke-linecap="round"/>')
            if owner == "you":
                out.append(f'<circle cx="81" cy="51" r="5.2" fill="{p["petal"]}"/>')
                out.append(daisy(60, 33, 8.4, p["petal"]))
            else:
                out.append(f'<ellipse cx="81" cy="50" rx="3.8" ry="6" fill="{p["petal"]}" stroke="{p["petal_dark"]}" stroke-width="1.6"/>')
                out.append(tulip(60, 33, 1.0, p["petal"], p["petal_dark"]))
    return svg(120, 96, "".join(out))


def pot(owner: str) -> str:
    c1, c2, rim = ("#8B7CFF", "#5B4BE0", "#5547D0") if owner == "you" else ("#5CD39A", "#2FA57A", "#1F8F5A")
    defs = f'<linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>'
    body = (
        f'<rect x="2" y="1" width="60" height="11" rx="5.5" fill="{rim}"/>'
        '<rect x="5" y="2.5" width="54" height="3" rx="1.5" fill="#FFFFFF" fill-opacity="0.28"/>'
        '<path d="M7 12 H57 L51.5 42 Q50.8 45.5 47.5 45.5 H16.5 Q13.2 45.5 12.5 42 Z" fill="url(#g)"/>'
        '<path d="M12 14 H20 L25 43 H17 Q14 43 13.2 40z" fill="#FFFFFF" fill-opacity="0.16"/>'
        # сердечко на горшке: отсылка к логотипу
        '<path d="M32 36.5 C26.5 32.5 24.5 29.6 24.5 27.2 C24.5 25.2 26 23.8 27.9 23.8 C29.6 23.8 31.1 24.8 32 26.4 '
        'C32.9 24.8 34.4 23.8 36.1 23.8 C38 23.8 39.5 25.2 39.5 27.2 C39.5 29.6 37.5 32.5 32 36.5z" fill="#FFFFFF" fill-opacity="0.78"/>'
    )
    return svg(64, 46, body, defs)


def flower5(x: float, y: float, petal: str, r: float = 2.4) -> str:
    import math

    parts = [
        f'<circle cx="{x + 1.35 * r * math.cos(math.radians(72 * k - 90)):.1f}" cy="{y + 1.35 * r * math.sin(math.radians(72 * k - 90)):.1f}" r="{r}" fill="{petal}"/>'
        for k in range(5)
    ]
    parts.append(f'<circle cx="{x}" cy="{y}" r="{r * 0.7:.1f}" fill="#FFD166"/>')
    return "".join(parts)


def bush(cx: float, cy: float, s: float) -> str:
    return (
        f'<g transform="translate({cx} {cy}) scale({s})">'
        '<circle cx="-12" cy="2" r="13" fill="#6FC794"/><circle cx="8" cy="0" r="15" fill="#62BD89"/><circle cx="-1" cy="-8" r="13" fill="#78CF9C"/>'
        '<circle cx="-6" cy="-13" r="4" fill="#9BE3B8" fill-opacity="0.8"/>'
        '<circle cx="-14" cy="-1" r="2" fill="#FF9EC4"/><circle cx="6" cy="-6" r="2" fill="#FFFFFF"/><circle cx="12" cy="4" r="2" fill="#FF9EC4"/><circle cx="-3" cy="6" r="2" fill="#FFFFFF"/>'
        "</g>"
    )


def fence(x0: float, y0: float, count: int) -> str:
    parts = []
    for k in range(count):
        x = x0 + k * 10.5
        parts.append(
            f'<path d="M{x} {y0 + 5} L{x + 4} {y0} L{x + 8} {y0 + 5} V{y0 + 28} H{x}z" fill="#FFFFFF" stroke="#DCD7F7" stroke-width="1.2" stroke-linejoin="round"/>'
        )
    width = count * 10.5 - 2.5
    rails = (
        f'<rect x="{x0 - 1}" y="{y0 + 10}" width="{width + 2}" height="4" rx="2" fill="#E9E5FD"/>'
        f'<rect x="{x0 - 1}" y="{y0 + 20}" width="{width + 2}" height="4" rx="2" fill="#E9E5FD"/>'
    )
    return "".join(parts) + rails


def back() -> str:
    defs = (
        '<linearGradient id="ground" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#A8DDBF"/><stop offset="1" stop-color="#8CCFA8"/></linearGradient>'
        '<clipPath id="half"><rect x="0" y="0" width="175" height="232"/></clipPath>'
    )
    body = [
        '<path d="M0 150 C40 132 90 128 140 142 C190 156 240 136 290 130 C320 127 340 134 350 140 V232 H0z" fill="#D3EEDF"/>',
        fence(6, 152, 7),
        fence(284, 146, 6),
        '<path d="M0 172 C60 150 130 156 180 168 C230 180 300 156 350 168 V232 H0z" fill="#BFE6CF"/>',
        bush(24, 170, 1.0),
        bush(326, 174, 0.85),
        '<path d="M0 196 C70 188 140 192 200 196 C260 200 310 190 350 194 V232 H0z" fill="url(#ground)"/>',
        # дорожка из камешков между горшками
        '<ellipse cx="132" cy="210" rx="9" ry="3.2" fill="#EAE6FB"/><ellipse cx="152" cy="218" rx="8" ry="3" fill="#EAE6FB"/>'
        '<ellipse cx="198" cy="218" rx="8" ry="3" fill="#EAE6FB"/><ellipse cx="218" cy="210" rx="9" ry="3.2" fill="#EAE6FB"/>',
        # табличка с сердцем из двух половинок: фиолетовой и зелёной
        '<rect x="173" y="196" width="4" height="22" rx="2" fill="#D9B38C"/>',
        '<rect x="158" y="173" width="34" height="27" rx="9" fill="#FFFFFF" stroke="#E3DDFB" stroke-width="2"/>',
        '<g><path d="M175 194 C167 188.5 164 184.5 164 181.2 C164 178.4 166.2 176.4 168.8 176.4 C171.4 176.4 173.8 177.8 175 180 '
        'C176.2 177.8 178.6 176.4 181.2 176.4 C183.8 176.4 186 178.4 186 181.2 C186 184.5 183 188.5 175 194z" fill="#3CB878"/></g>',
        '<g clip-path="url(#half)"><path d="M175 194 C167 188.5 164 184.5 164 181.2 C164 178.4 166.2 176.4 168.8 176.4 C171.4 176.4 173.8 177.8 175 180 '
        'C176.2 177.8 178.6 176.4 181.2 176.4 C183.8 176.4 186 178.4 186 181.2 C186 184.5 183 188.5 175 194z" fill="#6C5CE7"/></g>',
        flower5(126, 204, "#FFFFFF"),
        flower5(100, 218, "#FF9EC4"),
        flower5(228, 205, "#B7A9FF"),
        flower5(246, 220, "#FFFFFF"),
        flower5(14, 214, "#FF9EC4"),
        flower5(338, 212, "#FFFFFF"),
        flower5(48, 222, "#B7A9FF"),
        flower5(300, 206, "#FF9EC4"),
        flower5(180, 224, "#FFFFFF", 2.0),
    ]
    return svg(350, 232, "\n  ".join(body), defs)


def front() -> str:
    blades = []
    for x, h in [(4, 9), (12, 12), (20, 8), (66, 7), (76, 10), (112, 8), (164, 9), (206, 8), (238, 10), (252, 7), (292, 9), (320, 12), (332, 8), (344, 10)]:
        blades.append(
            f'<path d="M{x} 232 C{x - 1} {232 - h * 0.6} {x - 2} {232 - h * 0.9} {x - 3.5} {232 - h} C{x + 1} {232 - h * 0.8} {x + 2} {232 - h * 0.5} {x + 3} 232z" fill="#6FC08F"/>'
        )
    snail = (
        '<g transform="translate(318 219)">'
        '<path d="M-9 8 C-9 4 -5 3 0 3 H7 C9 3 10 5 8 7 C6 8 -4 9 -9 8z" fill="#F2D7BE"/>'
        '<path d="M6 4 L8 -3" stroke="#F2D7BE" stroke-width="1.4" stroke-linecap="round"/><path d="M9 5 L13 0" stroke="#F2D7BE" stroke-width="1.4" stroke-linecap="round"/>'
        '<circle cx="-2" cy="-1" r="7.5" fill="#FFB26B"/><circle cx="-2" cy="-1" r="4.6" fill="none" stroke="#E58A3A" stroke-width="1.5"/>'
        '<circle cx="-2" cy="-1" r="1.6" fill="#E58A3A"/>'
        "</g>"
    )
    ladybug = (
        '<g transform="translate(30 225)"><ellipse cx="0" cy="0" rx="4.6" ry="3.8" fill="#E5484D"/>'
        '<path d="M0 -3.8 V3.8" stroke="#1F2340" stroke-width="0.9"/><circle cx="-1.8" cy="-0.8" r="0.9" fill="#1F2340"/><circle cx="1.9" cy="1" r="0.9" fill="#1F2340"/>'
        '<circle cx="0" cy="-4.2" r="1.7" fill="#1F2340"/></g>'
    )
    return svg(350, 232, "\n  ".join(blades + [snail, ladybug]))


def cloud() -> str:
    defs = '<linearGradient id="c" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#EEEBFF"/></linearGradient>'
    body = (
        '<path d="M20 38 C8 38 3 30 7 23 C10 17 18 16 22 19 C24 9 34 3 45 6 C53 8 58 14 59 20 C66 15 78 17 80 26 '
        'C90 24 96 33 90 38z" fill="url(#c)"/>'
    )
    return svg(100, 44, body, defs)


def butterfly() -> str:
    body = (
        '<path d="M14 11 C9 3 2 2 1 8 C0 13 6 17 14 13z" fill="#FF9EC4"/><path d="M14 13 C8 16 4 22 8 24 C12 25 15 19 14 13z" fill="#FFC2DB"/>'
        '<path d="M16 11 C21 3 28 2 29 8 C30 13 24 17 16 13z" fill="#B7A9FF"/><path d="M16 13 C22 16 26 22 22 24 C18 25 15 19 16 13z" fill="#D5CCFF"/>'
        '<rect x="14.2" y="7" width="1.8" height="13" rx="0.9" fill="#1F2340"/>'
        '<path d="M14.5 7 C13 4 12 3 11 3 M15.7 7 C17 4 18 3 19 3" fill="none" stroke="#1F2340" stroke-width="0.9" stroke-linecap="round"/>'
    )
    return svg(30, 26, body)


def main() -> None:
    ART.mkdir(exist_ok=True)
    files = {"garden_back": back(), "garden_front": front(), "garden_cloud": cloud(), "garden_butterfly": butterfly()}
    for owner in PALETTES:
        files[f"garden_pot_{owner}"] = pot(owner)
        for stage in range(4):
            files[f"garden_plant_{owner}_{stage}"] = plant(owner, stage)
    for name, text in files.items():
        (ART / f"{name}.svg").write_text(text, encoding="utf-8")
        print("записано:", name)


if __name__ == "__main__":
    main()
