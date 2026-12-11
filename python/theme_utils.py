THEMES = {
    "Light": {
        "bg": "#f1f5f9",
        "panel": "#ffffff",
        "fg": "#0f172a",
        "muted": "#64748b",
        "entry_bg": "#ffffff",
        "entry_fg": "#0f172a",
        "button_bg": "#ffffff",
        "button_fg": "#0f172a",
        "accent": "#2563eb",
        "accent_fg": "#ffffff",
        "accent_hover": "#1d4ed8",
        "accent_soft": "#eff6ff",
        "danger": "#dc2626",
        "success": "#166534",
        "plot_bg": "#ffffff",
        "grid": "#e2e8f0",
        "border_strong": "#cbd5e1",
        "surface_muted": "#f8fafc",
    },
    "Dark": {
        "bg": "#0f172a",
        "panel": "#1e293b",
        "fg": "#e2e8f0",
        "muted": "#94a3b8",
        "entry_bg": "#0f172a",
        "entry_fg": "#f8fafc",
        "button_bg": "#1e293b",
        "button_fg": "#f8fafc",
        "accent": "#3b82f6",
        "accent_fg": "#ffffff",
        "accent_hover": "#2563eb",
        "accent_soft": "#1e3a5f",
        "danger": "#f87171",
        "success": "#86efac",
        "plot_bg": "#1e293b",
        "grid": "#334155",
        "border_strong": "#475569",
        "surface_muted": "#172033",
    },
}


def apply_plot_theme(fig, ax, theme):
    fig.patch.set_facecolor(theme["plot_bg"])
    ax.set_facecolor(theme["plot_bg"])
    ax.title.set_color(theme["fg"])
    ax.xaxis.label.set_color(theme["fg"])
    ax.yaxis.label.set_color(theme["fg"])
    ax.tick_params(colors=theme["fg"])
    for spine in ax.spines.values():
        spine.set_color(theme["muted"])
