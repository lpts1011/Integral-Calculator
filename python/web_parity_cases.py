"""The integrals the desktop app and the web page must answer the same way.

Each case is a request dict for ``web_api.start``: ``label``, ``function``,
``parameters``, ``lower``, ``upper`` and ``method``, all as plain calculator
text. ``web/parity_expected.py`` runs them on the desktop engine, and
``web/tests/parity.spec.js`` runs them in the browser.
"""

from examples import EXAMPLES

EXTRA_CASES = (
    {
        "label": "oscillatory Gaussian",
        "function": "exp(-100000000*x^2)*cos(100*x)",
        "lower": "-1",
        "upper": "2",
        "method": "Oscillatory Quadrature",
    },
    {
        "label": "finite special function",
        "function": "exp(-x)/(1+x^3)",
        "lower": "0",
        "upper": "inf",
    },
    {"label": "divergent endpoint", "function": "sqrt(1+1/x^4)", "lower": "0", "upper": "1"},
    {"label": "cubic on -1..2", "function": "x^3-2*x", "lower": "-1", "upper": "2"},
    {"label": "sin squared on 0..pi", "function": "sin(x)^2", "lower": "0", "upper": "pi"},
    {"label": "exp times sin", "function": "exp(x)*sin(x)", "lower": "0", "upper": "2*pi"},
    {"label": "1/x^2 on 1..inf", "function": "1/x^2", "lower": "1", "upper": "inf"},
    {"label": "exp(-x) on 0..inf", "function": "exp(-x)", "lower": "0", "upper": "inf"},
    {"label": "1/x divergent", "function": "1/x", "lower": "1", "upper": "inf"},
    {"label": "sin(x)/x removable", "function": "sin(x)/x", "lower": "0", "upper": "1"},
    {"label": "sqrt on 0..4", "function": "sqrt(x)", "lower": "0", "upper": "4"},
    {"label": "arctan kernel", "function": "1/(1+x^2)", "lower": "-inf", "upper": "inf"},
    {"label": "abs(x-1) on 0..3", "function": "abs(x-1)", "lower": "0", "upper": "3"},
    {
        "label": "parameters a and b",
        "function": "a*x^2+b",
        "parameters": "a=3, b=1",
        "lower": "0",
        "upper": "2",
    },
    {"label": "ln on 1..e", "function": "ln(x)", "lower": "1", "upper": "e"},
    # SymPy leaves this unevaluated, so both show the numerical value.
    {"label": "1/(1+x^3+x^5) on 0..inf", "function": "1/(1+x^3+x^5)", "lower": "0", "upper": "inf"},
)

CASES = [
    {"parameters": "", "method": "Auto", **item}
    for item in (
        *({key: value for key, value in example.items()} for example in EXAMPLES),
        *EXTRA_CASES,
    )
]
