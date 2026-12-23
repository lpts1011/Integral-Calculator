import re
from functools import lru_cache

from parser_utils import (
    PARSER_TRANSFORMATIONS,
    SAFE_GLOBALS,
    SAFE_LOCALS,
    normalize_input_text,
    parse_input_to_solving,
    reject_unknown_functions,
    unknown_function_names,
    x_sym,
)

from solving.core.numbers import Float
from solving.core.power import Pow
from solving.core.symbol import Symbol
from solving.parsing.solving_parser import parse_expr
from solving.polys.polyerrors import PolynomialError
from solving.polys.polytools import cancel
from solving.printing.str import sstr

PARAMETER_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
RESERVED_NAMES = set(SAFE_LOCALS) | {"x"}


@lru_cache(maxsize=256)
def _parse_parameter_assignments_cached(params_text):
    text = normalize_input_text(params_text).strip()
    if not text:
        return ()

    assignments = {}
    for part in re.split(r"[;,]", text):
        item = part.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError("Parameters must use name=value format, for example a=2, b=pi.")
        name, value_text = [piece.strip() for piece in item.split("=", 1)]
        if not PARAMETER_NAME_RE.match(name):
            raise ValueError(f"Invalid parameter name: {name}")
        if name in RESERVED_NAMES:
            raise ValueError(f"Parameter name '{name}' is reserved.")
        if name in assignments:
            raise ValueError(f"Duplicate parameter value for {name}.")
        assignments[name] = parse_input_to_solving(value_text)
    return tuple(assignments.items())


def parse_parameter_assignments(params_text):
    return dict(_parse_parameter_assignments_cached(params_text))


# Larger rational functions are read as written: expanding them can take seconds.
_CANCEL_OPERATIONS = 60
_CANCEL_POWER = 12


def _cancel_common_factors(expr):
    """(x^2 - 1)/(x - 1) becomes x + 1; everything else stays as the user wrote it.

    A general simplify() is not safe here. It turns 1/sqrt(Abs(x)) into
    1/Abs(sqrt(x)), which has no real value for x < 0, and products with sign()
    into conditions the parser does not read. It can also run for minutes, on
    sin(64*x)^2 for example, while the window waits for it.
    """
    if (
        not expr.is_rational_function(x_sym)
        or not expr.as_numer_denom()[1].has(x_sym)
        or expr.has(Float)
        or expr.count_ops() > _CANCEL_OPERATIONS
        or any(not p.exp.is_Integer or abs(p.exp) > _CANCEL_POWER for p in expr.atoms(Pow))
    ):
        return expr
    try:
        reduced = cancel(expr)
    except (PolynomialError, NotImplementedError):
        return expr
    # Without a common factor, cancel() only expands what the user wrote.
    before, after = (e.as_numer_denom()[1].as_poly(x_sym) for e in (expr, reduced))
    if before is None or after is None:
        return expr
    if after.degree() >= before.degree() or reduced.count_ops() > 1.5 * expr.count_ops():
        return expr
    return reduced


@lru_cache(maxsize=256)
def evaluate_function_with_parameters(func_str, params_text="", bounds=None):
    assignments = parse_parameter_assignments(params_text)
    local_dict = dict(SAFE_LOCALS)
    local_dict["x"] = x_sym
    parameter_symbols = {name: Symbol(name) for name in assignments}
    local_dict.update(parameter_symbols)

    try:
        expr = parse_expr(
            normalize_input_text(func_str).strip(),
            local_dict=local_dict,
            global_dict=SAFE_GLOBALS,
            transformations=PARSER_TRANSFORMATIONS,
            evaluate=True,
        )
        reject_unknown_functions(expr)
    except Exception as exc:
        unknown = unknown_function_names(func_str, assignments)
        if unknown:
            raise ValueError(f"Invalid input: Unknown function: {', '.join(unknown)}") from exc
        raise ValueError(f"Invalid input: {exc}") from exc

    allowed_symbols = {x_sym, *parameter_symbols.values()}
    unknown_symbols = expr.free_symbols - allowed_symbols
    if unknown_symbols:
        unknown = unknown_function_names(func_str, assignments)
        if unknown:
            raise ValueError(f"Invalid input: Unknown function: {', '.join(unknown)}")
        names = ", ".join(sorted(str(symbol) for symbol in unknown_symbols))
        raise ValueError(f"Missing parameter values for: {names}")

    substitutions = {parameter_symbols[name]: value for name, value in assignments.items()}
    from real_roots import nested_real_expression

    nested = nested_real_expression(
        normalize_input_text(func_str).strip(), local_dict, substitutions, bounds
    )
    if nested is not None:
        return nested
    expr = _cancel_common_factors(expr.subs(substitutions))
    remaining = expr.free_symbols - {x_sym}
    if remaining:
        names = ", ".join(sorted(str(symbol) for symbol in remaining))
        raise ValueError(f"Missing parameter values for: {names}")
    return expr


@lru_cache(maxsize=256)
def resolve_function_text(func_str, params_text="", bounds=None):
    return sstr(evaluate_function_with_parameters(func_str, params_text, bounds))


def parameter_names(func_str) -> list[str] | None:
    """The letters besides x in a function, in the order they appear; None if it does not read.

    sinx reads as s*i*n*x. It is a function without its brackets, not three
    parameters, so it is left for the error message that says so.
    """
    text = normalize_input_text(func_str).strip()
    if not text:
        return []
    try:
        expr = parse_expr(
            text,
            local_dict={**SAFE_LOCALS, "x": x_sym},
            global_dict=SAFE_GLOBALS,
            transformations=PARSER_TRANSFORMATIONS,
            evaluate=True,
        )
        reject_unknown_functions(expr)
    except Exception:
        return None
    if unknown_function_names(func_str) or _function_without_brackets(text):
        return None
    names = {str(symbol) for symbol in expr.free_symbols} - {"x"}
    return sorted(names, key=lambda name: (text.find(name), name))


def _function_without_brackets(text: str) -> bool:
    functions = [name for name, value in SAFE_LOCALS.items() if callable(value) and len(name) > 1]
    # The editor can write the letters of sinx apart.
    text = re.sub(r"(?<![A-Za-z])([A-Za-z]) +(?=[A-Za-z](?![A-Za-z]))", r"\1", text)
    return any(
        word not in SAFE_LOCALS and any(word.startswith(name) for name in functions)
        for word in re.findall(r"[A-Za-z]+", text)
    )


def assignment_texts(params_text) -> dict[str, str]:
    """{"a": "2", "b": "pi"} for "a=2, b=pi", with each value as it was written."""
    found = {}
    for part in re.split(r"[;,]", normalize_input_text(params_text)):
        name, equals, value = part.partition("=")
        if equals and name.strip() and value.strip():
            found[name.strip()] = value.strip()
    return found


def display_function_with_parameters(func_str, params_text=""):
    params = params_text.strip()
    if not params:
        return func_str.strip()
    return f"{func_str.strip()} [{params}]"
