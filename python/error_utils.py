import re
from functools import lru_cache

COMMON_FUNCTIONS = ("sin", "cos", "tan", "log", "ln", "sqrt", "exp")


@lru_cache(maxsize=8)
def _compiled(table_items):
    """(pattern, translation) pairs; longer templates are tried first."""
    compiled = []
    for english, translated in sorted(table_items, key=lambda item: -len(item[0])):
        pattern = "^" + re.escape(english).replace(r"\{\}", "(.+?)") + "$"
        compiled.append((re.compile(pattern, re.DOTALL), translated))
    return tuple(compiled)


def translate_message(message, table=None):
    """Translate an English message with a language's MESSAGE_TEXT table.

    Templates use {} for any text; that text is translated too, so
    "Invalid input: Only variable x is allowed." is translated in two parts.
    A line no template matches stays as it is.
    """
    message = str(message)
    if not table:
        return message
    patterns = _compiled(tuple(table.items()))

    def line(text):
        stripped = text.strip()
        if not stripped:
            return text
        indent = text[: len(text) - len(text.lstrip())]
        for pattern, translated in patterns:
            match = pattern.match(stripped)
            if match:
                parts = iter(line(group) for group in match.groups())
                return indent + re.sub(r"\{\}", lambda _m, parts=parts: next(parts), translated)
        return text

    return "\n".join(line(part) for part in message.split("\n"))


def is_cancellation(error):
    """True for a calculation the user cancelled, which needs no error message."""
    from integration_engine import CalculationCancelled

    return isinstance(error, CalculationCancelled)


def friendly_error_message(error, func_str="", lower_text="", upper_text="", table=None):
    """The error in the interface language, with suggestions for common mistakes."""
    message = str(error)
    hints = []
    expression = (func_str or "").strip()
    lower = (lower_text or "").strip()
    upper = (upper_text or "").strip()

    if "integer string conversion" in message:
        # 2024^2025 has 6700 digits; Python refuses to write out more than 4300.
        message = "The exact value has thousands of digits, too many to show."
    if "Empty input" in message and not expression:
        hints.append("Enter a function first, for example x^2 or sin(x).")
    if "Only variable x is allowed" in message:
        hints.append("Use x as the only variable. For example, write sin(x), not sin(t).")
    if "This field does not allow variables" in message:
        hints.append("Limits must be constants such as 0, 1, pi, -inf, or inf.")
    if "both lower and upper limits" in message:
        hints.append(
            "Fill both limits for a definite integral, or leave both blank for an indefinite integral."
        )
    if "Step size" in message or "delta" in message:
        hints.append("Use a positive step size, such as 0.01 or 0.1.")
    if "singularity" in message:
        hints.append("Try splitting the interval around the singular point.")
    if "non-finite" in message or "not finite" in message:
        hints.append("Check the function domain and avoid points where the function is undefined.")
    if "exceeded" in message or "timeout" in message.lower():
        hints.append("Try numerical integration, simplify the expression, or split the interval.")

    if expression:
        lower_expr = expression.lower().replace(" ", "")
        for name in COMMON_FUNCTIONS:
            if re.search(rf"\b{name}x\b", lower_expr):
                hints.append(f"Did you mean {name}(x)?")
                break
        if "^" not in expression and re.search(r"\d+x", expression):
            hints.append("Implicit multiplication is allowed, but 2*x can be clearer than 2x.")

    if lower and upper and lower == upper:
        hints.append("The lower and upper limits are the same, so the definite integral is 0.")

    translated = translate_message(message, table)
    if not hints:
        return translated

    unique_hints = []
    for hint in hints:
        if hint not in unique_hints:
            unique_hints.append(hint)
    return (
        translated
        + "\n\n"
        + translate_message("Suggestions:", table)
        + "\n- "
        + "\n- ".join(translate_message(hint, table) for hint in unique_hints)
    )
