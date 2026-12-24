"""Integrating over another letter: the t in ∫ x·t² dt.

Every engine, step and graph here works in x. So the chosen letter and x change
places on the way in, and change back in everything that is shown. In ∫ x·t² dt
the engines see ∫ t·x² dx, with t as a parameter. Changing places, and not only
renaming, keeps the letters of a substitution apart from the variable: u = x²
is shown as x = u² when the integral is over u.
"""

from __future__ import annotations

import re

from parser_utils import SAFE_LOCALS, normalize_input_text

# Greek names the editor writes and the parser reads as one symbol.
GREEK = {
    "alpha": "α", "beta": "β", "delta": "δ", "epsilon": "ε", "eta": "η", "theta": "θ",
    "kappa": "κ", "mu": "μ", "nu": "ν", "xi": "ξ", "rho": "ρ", "sigma": "σ", "tau": "τ",
    "phi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
}  # fmt: skip
# d would read as another differential, and e and i are constants.
_TAKEN = set("deiEI")
# Letters the steps use in their own substitutions.
_STEP_LETTERS = set("stuvwz")
_FUNCTIONS = tuple(name for name, value in SAFE_LOCALS.items() if callable(value) and len(name) > 1)


def variable_from(text: str) -> str:
    """The letter written after d; x when the box is empty."""
    name = normalize_input_text(str(text or "")).strip() or "x"
    name = next((word for word, sign in GREEK.items() if sign == name), name)
    letter = name in GREEK or (len(name) == 1 and name.isascii() and name.isalpha())
    if letter and name not in _TAKEN:
        return name
    raise ValueError("Write one letter after d, such as x or t. The letters d, e and i are taken.")


def swap_math(text: str, variable: str, names=()) -> str:
    """Calculator text with x and ``variable`` exchanged; ``names`` are longer parameter names."""
    if variable == "x" or not text:
        return text
    places = {"x": variable, variable: "x"}

    def word(match: re.Match) -> str:
        found = match.group()
        if found in places:
            return places[found]
        if found in SAFE_LOCALS or found in GREEK or found in names:
            return found
        if any(found.startswith(name) for name in _FUNCTIONS):
            return found  # sint: a function without its brackets, which gets its own message.
        letters = [places.get(letter, letter) for letter in found]
        # xt is x*t; a Greek name must not run into its neighbours.
        return "*".join(letters) if variable in GREEK and "x" in found else "".join(letters)

    return re.sub(r"[A-Za-z]+", word, text)


_LATEX_TOKEN = re.compile(
    r"\\(?:text|operatorname\*?|mathrm|mathit|begin|end)\{[^{}]*\}|\\[A-Za-z]+|[A-Za-z]"
)


def swap_latex(latex: str, variable: str) -> str:
    if variable == "x" or not latex:
        return latex
    own = f"\\{variable}" if variable in GREEK else variable
    shown = f"{own} " if variable in GREEK else own

    def token(match: re.Match) -> str:
        found = match.group()
        return shown if found == "x" else "x" if found == own else found

    return _LATEX_TOKEN.sub(token, latex)


def swap_prose(text: str, variable: str) -> str:
    """A sentence, or plain text such as dx and exp(x), in terms of ``variable``."""
    if variable == "x" or not text:
        return text
    shown = GREEK.get(variable, variable)
    places = {"x": shown, "dx": f"d{shown}"}
    if variable in _STEP_LETTERS or variable in GREEK:
        places |= {shown: "x", f"d{shown}": "dx"}
    return re.sub(r"(?<!['’\\])\b[A-Za-zα-ω]+\b", lambda m: places.get(m.group(), m.group()), text)


# Fields of a result that hold neither a formula nor a sentence.
_LEFT_ALONE = {"key", "text_key", "note_key", "detail_key", "class", "note_class", "state"}


def present(value, variable: str):
    """A result model with every formula and sentence written in ``variable``."""
    if variable == "x":
        return value
    if isinstance(value, dict):
        return {
            key: item
            if key in _LEFT_ALONE
            else swap_latex(item, variable)
            if key == "latex" and isinstance(item, str)
            else present(item, variable)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [present(item, variable) for item in value]
    return swap_prose(value, variable) if isinstance(value, str) else value


__all__ = ["GREEK", "present", "swap_latex", "swap_math", "swap_prose", "variable_from"]
