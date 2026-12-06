"""Catppuccin palettes shared by Qt and Rich."""

_KEYS = "base mantle surface border text muted overlay blue green yellow peach red mauve teal".split()
_COLORS = {
    "Mocha": "1e1e2e 181825 313244 38394c cdd6f4 a6adc8 6c7086 89b4fa a6e3a1 f9e2af fab387 f38ba8 cba6f7 94e2d5",
    "Macchiato": "24273a 1e2030 363a4f 494d64 cad3f5 a5adcb 6e738d 8aadf4 a6da95 eed49f f5a97f ed8796 c6a0f6 8bd5ca",
    "Frappé": "303446 292c3c 414559 51576d c6d0f5 a5adce 737994 8caaee a6d189 e5c890 ef9f76 e78284 ca9ee6 81c8be",
    "Latte": "eff1f5 e6e9ef ccd0da bcc0cc 4c4f69 5c5f77 7c7f93 1e66f5 39710c 8d570a a7460b b31a48 8839ef 087568",
}
PALETTES = {name: dict(zip(_KEYS, ("#" + color for color in row.split()))) for name, row in _COLORS.items()}


def palette(settings):
    theme = settings.get("theme")
    return PALETTES.get(theme if isinstance(theme, str) else "Mocha", PALETTES["Mocha"])


def meter_tone(value):
    if value is None:
        return "overlay"
    if value >= 95:
        return "red"
    if value >= 80:
        return "peach"
    if value >= 65:
        return "yellow"
    return "green"
