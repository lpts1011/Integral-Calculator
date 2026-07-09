"""The example integrals offered to every front end."""

EXAMPLES = (
    {"label": "∫₀¹ x² dx", "function": "x^2", "lower": "0", "upper": "1"},
    {"label": "∫ sin(x) dx", "function": "sin(x)", "lower": "", "upper": ""},
    {
        "label": "∫₀^π sin(20x) dx  ·  Adaptive Simpson",
        "function": "sin(20*x)",
        "lower": "0",
        "upper": "pi",
        "method": "Adaptive Simpson",
    },
    {
        "label": "∫₀¹ a·x dx  ·  a=2",
        "function": "a*x",
        "parameters": "a=2",
        "lower": "0",
        "upper": "1",
    },
    {"label": "∫₁^∞ 1/x² dx", "function": "1/x^2", "lower": "1", "upper": "inf"},
)
