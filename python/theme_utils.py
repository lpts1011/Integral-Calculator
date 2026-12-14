import matplotlib

CLASSIC = "Classic"

THEMES = {
    CLASSIC: {
        "bg": "#c0c0c0",
        "panel": "#c0c0c0",
        "fg": "#000000",
        "muted": "#404040",
        "entry_bg": "#ffffff",
        "entry_fg": "#000000",
        "button_bg": "#c0c0c0",
        "button_fg": "#000000",
        "accent": "#000080",
        "accent_fg": "#ffffff",
        "accent_hover": "#000040",
        "accent_soft": "#e0e0e0",
        "danger": "#800000",
        "success": "#008000",
        "plot_bg": "#ffffff",
        "grid": "#c8c8c8",
        "border_strong": "#000000",
        "surface_muted": "#e0e0e0",
        "font": "Courier New",
        "bevel_dark": "#808080",
        "bevel_light": "#ffffff",
        "field_border": "#808080",
        "tab_highlight": "#000080",
        "menu_bg": "#c0c0c0",
        "progress": "#000080",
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
