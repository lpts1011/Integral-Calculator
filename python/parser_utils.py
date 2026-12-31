import re
import unicodedata
from functools import lru_cache

import solving_additions  # noqa: F401 - Glaisher's constant, and huge numbers as powers

import calengine as np
from solving.core.expr import Expr
from solving.core.function import AppliedUndef, Function
from solving.core.numbers import E, Float, I, Integer, Rational, oo, pi
from solving.core.singleton import S
from solving.core.symbol import Symbol, symbols
from solving.functions import (
    Abs,
    Max,
    Min,
    Piecewise,
    acos,
    acosh,
    acot,
    acoth,
    acsc,
    asec,
    asin,
    asinh,
    atan,
    atanh,
    ceiling,
    cos,
    cosh,
    cot,
    coth,
    csc,
    csch,
    erf,
    erfc,
    exp,
    floor,
    gamma,
    log,
    sec,
    sech,
    sign,
    sin,
    sinh,
    sqrt,
    tan,
    tanh,
    zeta,
)
from solving.parsing.solving_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

SAFE_LOCALS = {
    "pi": pi,
    "E": E,
    "e": E,
    "I": I,
    "Catalan": S.Catalan,
    "EulerGamma": S.EulerGamma,
    "Glaisher": S.Glaisher,
    "inf": oo,
    "-inf": -oo,
    "oo": oo,
    "sin": sin,
    "cos": cos,
    "tan": tan,
    "sec": sec,
    "csc": csc,
    "cot": cot,
    "asin": asin,
    "acos": acos,
    "atan": atan,
    "asec": asec,
    "acsc": acsc,
    "acot": acot,
    # The editor's own commands for the inverse functions.
    "arcsin": asin,
    "arccos": acos,
    "arctan": atan,
    "arcsec": asec,
    "arccsc": acsc,
    "arccot": acot,
    "sinh": sinh,
    "cosh": cosh,
    "tanh": tanh,
    "sech": sech,
    "csch": csch,
    "coth": coth,
    "asinh": asinh,
    "acosh": acosh,
    "atanh": atanh,
    "acoth": acoth,
    "sqrt": sqrt,
    "log": log,
    "ln": log,
    "log10": lambda z: log(z, 10),
    "exp": exp,
    "gamma": gamma,
    "zeta": zeta,
    "erf": erf,
    "erfc": erfc,
    "abs": Abs,
    "Abs": Abs,
    "sign": sign,
    "Piecewise": Piecewise,
    "Min": Min,
    "Max": Max,
    "min": Min,
    "max": Max,
    "floor": floor,
    "ceil": ceiling,
    "ceiling": ceiling,
    # Written with floor, so that every engine and check needs to know only floor.
    "mod": lambda a, b: a - b * floor(a / b),
    "True": True,
    "False": False,
}

# The parser writes unknown names as Symbol(...) or Function(...) calls. With both
# names defined, an unknown name reaches the checks below and gets a clear message.
SAFE_GLOBALS = {
    "__builtins__": {},
    "Integer": Integer,
    "Float": Float,
    "Rational": Rational,
    "Symbol": Symbol,
    "Function": Function,
}

x_sym = symbols("x")
PARSER_TRANSFORMATIONS = standard_transformations + (
    implicit_multiplication_application,
    convert_xor,
)


_SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")
_SUPERSCRIPT_RUN = re.compile("[⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+")
_SYMBOLS = str.maketrans(
    {
        "−": "-",
        "–": "-",
        "—": "-",
        "×": "*",
        "·": "*",
        "⋅": "*",
        "÷": "/",
        "π": "pi",
        "∞": "oo",
    }
)
_OPENS_ABSOLUTE = set("(+-*/^,=|[")


def _absolute_bars(text):
    """Write |f| as Abs(f). A bar opens after an operator or at the start and
    closes otherwise, so |x-1|+|x| and ||x|-1| are read as written."""
    if "|" not in text:
        return text
    out, depth, previous = [], 0, ""
    for char in text:
        if char == "|":
            if depth and previous not in _OPENS_ABSOLUTE:
                out.append(")")
                depth -= 1
            else:
                # A space lets sin|x| and 2|x| read as sin(|x|) and 2*|x|.
                out.append(" Abs(" if previous.isalnum() or previous == ")" else "Abs(")
                depth += 1
        else:
            out.append(char)
        if not char.isspace():
            previous = char
    return "".join(out) if depth == 0 else text


def normalize_input_text(text):
    """Plain ASCII input from what people type or paste.

    Full-width characters from a Chinese keyboard (，（）＝), typographic signs
    (− × ÷ π ∞), superscript powers (x²) and absolute-value bars (|x|) are
    rewritten in the calculator's own syntax.
    """
    text = _SUPERSCRIPT_RUN.sub(
        lambda match: "^(" + match.group().translate(_SUPERSCRIPTS) + ")", text
    )
    text = unicodedata.normalize("NFKC", text).translate(_SYMBOLS)
    return _absolute_bars(text)


_CALLED_NAME = re.compile(r"([A-Za-z_]\w*)\s*\(")


def unknown_function_names(text, known=()):
    """Names written as calls, such as floor in floor(x), that the calculator lacks."""
    return sorted(
        {
            name
            for name in _CALLED_NAME.findall(text)
            if name != "x" and name not in SAFE_LOCALS and name not in known
        }
    )


def reject_unknown_functions(expr):
    """Raise for an undefined function that parsing left in the expression."""
    unknown = sorted({str(applied.func) for applied in expr.atoms(AppliedUndef)})
    if unknown:
        raise ValueError(f"Unknown function: {', '.join(unknown)}")


@lru_cache(maxsize=512)
def parse_expr_str(expr_str: str, *, allow_x: bool):
    """
    Unified Solving expression parser.
    - allow_x=True: expression may contain variable x (functions)
    - allow_x=False: expression must be constant (limits)
    """
    s = normalize_input_text(expr_str).strip()
    if s == "":
        raise ValueError("Empty input.")
    try:
        local_dict = dict(SAFE_LOCALS)
        if allow_x:
            local_dict["x"] = x_sym
        expr = parse_expr(
            s,
            local_dict=local_dict,
            global_dict=SAFE_GLOBALS,
            transformations=PARSER_TRANSFORMATIONS,
            evaluate=True,
        )
        reject_unknown_functions(expr)
        if not allow_x and expr.free_symbols:
            raise ValueError("This field does not allow variables.")
        if not allow_x:
            from real_roots import nested_real_expression, real_odd_roots

            nested = nested_real_expression(s, local_dict, {}, ())
            expr = real_odd_roots(expr) if nested is None else nested
        if not allow_x and expr.is_extended_real is not True:
            # 1/0 gives zoo and sqrt(-1) gives I; neither is a limit or a parameter value.
            raise ValueError("Enter a real number, inf or -inf.")
        if allow_x and (expr.free_symbols - {x_sym}):
            raise ValueError("Only variable x is allowed.")
        return expr
    except Exception as e:
        # The parser reads an unknown name letter by letter, so name it here.
        unknown = unknown_function_names(s)
        if unknown:
            raise ValueError(f"Invalid input: Unknown function: {', '.join(unknown)}") from e
        raise ValueError(f"Invalid input: {e}") from e


def parse_input_to_solving(value: str):
    return parse_expr_str(value, allow_x=False)


def parse_input_to_float(value: str) -> float:
    expr = parse_input_to_solving(value)
    if expr == oo:
        return np.inf
    if expr == -oo:
        return -np.inf
    return float(expr.evalf())


def evaluate_symbolic_function(func_str: str) -> Expr:
    return parse_expr_str(func_str, allow_x=True)


def has_complete_limits(lower_text: str, upper_text: str) -> bool:
    has_lower = bool(lower_text.strip())
    has_upper = bool(upper_text.strip())
    if has_lower != has_upper:
        raise ValueError(
            "Please provide both lower and upper limits, "
            "or leave both empty for an indefinite integral."
        )
    return has_lower


def as_fractions(expr):
    """The decimals of a formula as fractions: 0.878 is 439/500. (nsimplify first looks for
    a formula with roots and logarithms, which can take seconds for each number.)"""
    from solving import Float, Rational

    decimals = {number: Rational(str(number)) for number in expr.atoms(Float) if number.is_finite}
    return expr.xreplace(decimals) if decimals else expr
