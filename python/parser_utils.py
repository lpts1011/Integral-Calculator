import re
from functools import lru_cache

import calengine as np
from solving.core.expr import Expr
from solving.core.function import AppliedUndef, Function
from solving.core.numbers import E, I, Float, Integer, Rational, oo, pi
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
    cos,
    cosh,
    cot,
    coth,
    csc,
    csch,
    exp,
    log,
    sec,
    sech,
    sign,
    sin,
    sinh,
    sqrt,
    tan,
    tanh,
)
from solving.parsing.solving_parser import (
    parse_expr,
    standard_transformations,
    implicit_multiplication_application,
    convert_xor,
)


SAFE_LOCALS = {
    "pi": pi, "E": E, "e": E, "I": I,
    "inf": oo, "-inf": -oo,
    "sin": sin, "cos": cos, "tan": tan,
    "sec": sec, "csc": csc, "cot": cot,
    "asin": asin, "acos": acos, "atan": atan,
    "asec": asec, "acsc": acsc, "acot": acot,
    # The editor's own commands for the inverse functions.
    "arcsin": asin, "arccos": acos, "arctan": atan,
    "arcsec": asec, "arccsc": acsc, "arccot": acot,
    "sinh": sinh, "cosh": cosh, "tanh": tanh,
    "sech": sech, "csch": csch, "coth": coth,
    "asinh": asinh, "acosh": acosh, "atanh": atanh, "acoth": acoth,
    "sqrt": sqrt, "log": log, "ln": log,
    "log10": lambda z: log(z, 10),
    "exp": exp,
    "abs": Abs, "Abs": Abs, "sign": sign,
    "Piecewise": Piecewise, "Min": Min, "Max": Max,
    "True": True, "False": False,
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


_CALLED_NAME = re.compile(r"([A-Za-z_]\w*)\s*\(")


def unknown_function_names(text, known=()):
    """Names written as calls, such as floor in floor(x), that the calculator lacks."""
    return sorted({
        name for name in _CALLED_NAME.findall(text)
        if name != "x" and name not in SAFE_LOCALS and name not in known
    })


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
    s = expr_str.strip()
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
        if allow_x and (expr.free_symbols - {x_sym}):
            raise ValueError("Only variable x is allowed.")
        return expr
    except Exception as e:
        # The parser reads an unknown name letter by letter, so name it here.
        unknown = unknown_function_names(s)
        if unknown:
            raise ValueError(f"Invalid input: Unknown function: {', '.join(unknown)}")
        raise ValueError(f"Invalid input: {e}")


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
