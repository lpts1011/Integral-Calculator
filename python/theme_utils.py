import matplotlib

CLASSIC = "Classic"

THEMES = {
    CLASSIC: {
        "bg": "#ece9d8",
        "panel": "#ece9d8",
        "fg": "#000000",
        "muted": "#6d6d6d",
        "entry_bg": "#ffffff",
        "entry_fg": "#000000",
        "button_bg": "#f4f3ee",
        "button_fg": "#000000",
        "accent": "#316ac5",
        "accent_fg": "#ffffff",
        "accent_hover": "#003c74",
        "accent_soft": "#c1d2ee",
        "danger": "#cc0000",
        "success": "#008000",
        "plot_bg": "#ffffff",
        "grid": "#d4d0c8",
        "border_strong": "#aca899",
        "surface_muted": "#f5f4ea",
        "font": "Courier New",
        "bevel_dark": "#808080",
        "bevel_light": "#ffffff",
        "field_border": "#7f9db9",
        "tab_highlight": "#e68b2c",
        "menu_bg": "#ffffff",
        "progress": "#31c135",
    },
}


def apply_plot_theme(fig, ax, theme):
    fig.patch.set_facecolor(theme["plot_bg"])
    ax.set_facecolor(theme["plot_bg"])
    ax.title.set_color(theme["fg"])
    ax.xaxis.label.set_color(theme["fg"])
    ax.yaxis.label.set_color(theme["fg"])
    ax.tick_params(colors=theme["fg"])
    font = theme.get("font")
    if font:
        # Text made after ax.clear() reads rcParams; DejaVu Sans Mono is the fallback
        # where the font is missing (Linux CI).
        matplotlib.rcParams["font.family"] = [font, "DejaVu Sans Mono"]
        ax.title.set_fontfamily(font)
        ax.xaxis.label.set_fontfamily(font)
        ax.yaxis.label.set_fontfamily(font)
        ax.tick_params(labelfontfamily=font)
    for spine in ax.spines.values():
        spine.set_color(theme["muted"])
