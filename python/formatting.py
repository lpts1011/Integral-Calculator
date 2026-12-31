import math
import re

from solving.core.evalf import PrecisionExhausted
from solving.core.exprtools import factor_terms
from solving.core.function import Function, count_ops
from solving.core.mul import Mul
from solving.core.numbers import I, Integer, pi
from solving.core.singleton import S
from solving.functions.elementary.complexes import arg, im, unpolarify
from solving.functions.elementary.complexes import re as real_part
from solving.functions.elementary.exponential import exp, exp_polar, log
from solving.functions.elementary.hyperbolic import cosh, sinh
from solving.functions.special.error_functions import Ei, expint
from solving.functions.special.zeta_functions import polylog
from solving.integrals.integrals import Integral
from solving.printing.str import sstr
from solving.simplify.powsimp import powsimp
from solving.simplify.simplify import simplify

ELEMENTARY_FUNCTIONS = frozenset(
    {
        "exp",
        "log",
        "sin",
        "cos",
        "tan",
        "cot",
        "sec",
        "csc",
        "asin",
        "acos",
        "atan",
        "acot",
        "asec",
        "acsc",
        "sinh",
        "cosh",
        "tanh",
        "coth",
        "sech",
        "csch",
        "asinh",
        "acosh",
        "atanh",
        "acoth",
        "Abs",
        "sign",
        "Piecewise",
        "Max",
        "Min",
    }
)
# Constants such as 2ζ(3) and Γ(1/4) read well when they are all there is.
KNOWN_VALUES = frozenset({"zeta", "gamma", "erf"})
# Functions with a name and a short meaning, which stands under the answer: the texts are
# "function_Si" and so on. Other special functions say less than the number.
EXPLAINED_FUNCTIONS = (
    "Si",
    "Ci",
    "Shi",
    "Chi",
    "Ei",
    "li",
    "erf",
    "erfc",
    "erfi",
    "fresnels",
    "fresnelc",
    "gamma",
    "lowergamma",
    "uppergamma",
    "zeta",
    "polylog",
    "LambertW",
)
EXPLAINED_NUMBERS = (S.EulerGamma, S.Catalan)
# A value with more operations than this reads better as a number.
COMPLICATED_OPS = 20
# The table for the result has room for a formula of this many.
READABLE_OPS = 60
# Larger results are left as they are so simplification stays quick.
SIMPLIFY_MAX_OPS = 150
# The constant only: "expint" and "elliptic_pi" keep their letters.
_PI_NAME = re.compile(r"\bpi\b")


def sure_value(expr, digits=17):
    """expr.evalf(), with digits that are right. Where large terms cancel, as in
    cosh(245) - sinh(245), ordinary evaluation gives what rounding left: 1e-16 for 1e-104.
    None when even 4000 digits do not tell the value from 0; special functions, which are slow
    at many digits, get 200."""
    plain = all(type(func).__name__ in ELEMENTARY_FUNCTIONS for func in expr.atoms(Function))
    for most in (100, 500, 4000) if plain else (100, 200):
        try:
            return expr.evalf(digits, maxn=most, strict=True)
        except PrecisionExhausted:
            continue
        except (NotImplementedError, ValueError, TypeError, AttributeError):
            return expr.evalf(digits)
    return None


def _value(expr):
    """The number that a constant stands for, or None."""
    try:
        value = complex(expr.evalf(25) if expr.has(I) else sure_value(expr, 25) or 0)
    except (TypeError, ValueError, OverflowError, AttributeError):
        return None
    return value if math.isfinite(value.real) and math.isfinite(value.imag) else None


def _same_value(first, second) -> bool:
    before, after = _value(first), _value(second)
    if before is None or after is None:
        return before is None
    return abs(before - after) <= 1e-12 * max(abs(before), 1e-12)


def without_polar(expr):
    """SymPy's numbers on the logarithm's surface, such as Ei(exp_polar(I*pi)), in plain
    form: Ei(-1) + I*pi. The function expint(1, x) is -Ei(-x). Left as it is where that would
    change the value."""
    if not expr.has(exp_polar, expint):
        return expr

    def plain_expint(order, argument):
        if order == 1 and argument.is_positive:
            return -Ei(-argument)
        return expint(order, argument)

    def plain_ei(argument):
        size, turns = Integer(1), Integer(0)
        for factor in Mul.make_args(argument):
            if isinstance(factor, exp_polar):
                turns += factor.args[0] / (I * pi)
            else:
                size *= factor
        if not (size.is_positive and turns.is_Integer):
            return Ei(argument)
        if turns % 2:
            # Ei(-x) stands on the edge that is half a turn from x.
            return Ei(-size) + turns * I * pi
        return Ei(size) + turns * I * pi

    try:
        plain = expr.replace(Ei, plain_ei)
        plain = plain.replace(expint, plain_expint)
        plain = plain.replace(log, lambda argument: log(argument.replace(exp_polar, exp)))
        plain = plain.replace(polylog, lambda s, z: polylog(s, z.replace(exp_polar, exp)))
        plain = unpolarify(plain)
    except Exception:
        return expr
    return plain if _same_value(expr, plain) else expr


def without_i(expr):
    """A real number that is written with i, such as sin(1) in exponentials, without it."""
    value = _value(expr) if expr.has(I) and not expr.free_symbols else None
    if value is None or abs(value.imag) > 1e-15 * abs(value):
        return expr
    real = simplify(expr.expand(complex=True).as_real_imag()[0])
    if real.has(I, real_part, im, arg) or not _same_value(expr, real):
        return expr
    return real


def tidy_result(expr):
    """Simplify an integration result, e.g. gamma(3/4)/gamma(7/4) to 4/3.

    The value of a constant stays the same: simplify turned the integral of exp(-x)/x from
    1 to oo, which is -Ei(-1), into a form that differs by 2*pi*i."""
    constant = not expr.free_symbols
    if constant:
        expr = without_polar(expr)
    try:
        if count_ops(expr) <= SIMPLIFY_MAX_OPS:
            simple = simplify(expr)
            if not constant:
                return simple
            if simple == expr or _same_value(expr, simple):
                expr = simple
            if expr.has(I):
                return without_i(expr)
            return _shorter(expr)
    except Exception:
        pass
    return expr


def _shorter(expr):
    """The shortest of a few ways to write a constant: 2*(1 + sqrt(7))*exp(-sqrt(7)) instead
    of four terms with sinh and cosh, and no common factor exp(-21/2) taken out of a sum."""
    if count_ops(expr) <= COMPLICATED_OPS // 2 and not expr.has(sinh, cosh):
        return expr
    forms = [expr, factor_terms(expr), powsimp(expr.expand())]
    if expr.has(sinh, cosh):
        forms.append(simplify(expr.rewrite(exp)))
    for form in sorted(forms, key=lambda form: (count_ops(form), len(sstr(form)))):
        if form == expr or _same_value(expr, form):
            return form
    return expr


def is_complicated(expr, allowed=frozenset()):
    """True when a value needs special functions, other than those allowed, or is too
    long to read."""
    known = ELEMENTARY_FUNCTIONS | allowed
    try:
        if any(type(func).__name__ not in known for func in expr.atoms(Function)):
            return True
        return count_ops(expr) > COMPLICATED_OPS
    except Exception:
        return False


def explained_functions(expr) -> list[str]:
    """The functions and constants in ``expr`` whose meaning is worth a line."""
    found = {type(func).__name__ for func in expr.atoms(Function)}
    functions = [name for name in EXPLAINED_FUNCTIONS if name in found]
    return functions + [sstr(number) for number in EXPLAINED_NUMBERS if expr.has(number)]


def is_hard_to_read(expr) -> bool:
    """True when a value reads better as a number than as a formula.

    Si(pi) and erf(1)*sqrt(pi)/2 are short, and their functions can be explained. With i,
    or with a second argument as in Hurwitz's zeta, they are no help to most readers.
    """
    named = [func for func in expr.atoms(Function) if type(func).__name__ in EXPLAINED_FUNCTIONS]
    if named and expr.has(I):
        return True
    if any(len(func.args) > 1 and type(func).__name__ != "polylog" for func in named):
        return True
    return is_complicated(expr, frozenset(EXPLAINED_FUNCTIONS))


def is_unreadable(expr) -> bool:
    """True when the table shows the number alone: the formula has a function that says
    nothing to a reader, such as Meijer's G, or is longer than a line or two."""
    known = ELEMENTARY_FUNCTIONS | frozenset(EXPLAINED_FUNCTIONS)
    functions = expr.atoms(Function)
    names = {type(func).__name__ for func in functions}
    if names - known or (names & frozenset(EXPLAINED_FUNCTIONS) and expr.has(I)):
        return True
    if any(type(func).__name__ == "zeta" and len(func.args) > 1 for func in functions):
        return True
    return count_ops(expr) > READABLE_OPS


def pretty_math_str(expr):
    """
    Convert Solving string to nicer math form:
    exp(2) -> e^(2)
    exp(x+1) -> e^(x+1)
    ** -> ^
    pi -> π
    """
    try:
        s = _PI_NAME.sub("π", sstr(expr).replace("**", "^"))

        def replace_exp(text):
            max_iterations = 100
            iteration = 0

            while "exp(" in text and iteration < max_iterations:
                iteration += 1
                start = text.find("exp(")
                if start == -1:
                    break

                depth = 0
                end = -1
                for i in range(start + 4, len(text)):
                    if text[i] == "(":
                        depth += 1
                    elif text[i] == ")":
                        if depth == 0:
                            end = i
                            break
                        depth -= 1

                if end == -1:
                    break

                content = text[start + 4 : end]
                text = text[:start] + f"e^({content})" + text[end + 1 :]

            return text

        return replace_exp(s)
    except Exception:
        return _PI_NAME.sub("π", sstr(expr).replace("**", "^"))


def display_number(expr):
    """Retain a real value's exponent when conversion to float loses it."""
    value = expr.evalf()
    if not value.has(I) and not expr.is_Rational:
        value = sure_value(expr) or value
    if value.has(I):
        # Rounding leaves 1e-36*i in the value of a Meijer function.
        real, imaginary = expr.evalf(30).as_real_imag()
        if abs(imaginary) <= 1e-20 * abs(real):
            value = real.evalf()
    number = float(value)
    if (not math.isfinite(number) or (number == 0 and value.is_zero is False)) and (
        value.is_real is True and value.is_finite is True
    ):
        return value
    return number


def format_result_for_display(expr, significant_digits=10, symbolic_len_limit=50):
    """
    Improved unified display formatting for symbolic/numeric results.
    Returns dict: {display, raw, type, numeric}
    """
    raw_str = sstr(expr)

    if isinstance(expr, Integral) or expr.has(Integral):
        return {
            "display": raw_str,
            "raw": raw_str,
            "type": "unevaluated",
            "numeric": None,
        }

    if (
        len(raw_str) <= symbolic_len_limit
        and not is_hard_to_read(expr)
        and "exp(exp" not in raw_str
    ):
        return {
            "display": pretty_math_str(expr),
            "raw": raw_str,
            "type": "exact",
            "numeric": None,
        }

    try:
        val = display_number(expr)
        if not isinstance(val, float):
            return {
                "display": f"≈ {sstr(val.evalf(significant_digits))}",
                "raw": raw_str,
                "type": "exact",
                "numeric": None,
            }
        return {
            "display": f"≈ {val:.{significant_digits}g}",
            "raw": raw_str,
            "type": "exact",
            "numeric": val,
        }
    except Exception:
        return {
            "display": raw_str,
            "raw": raw_str,
            "type": "unevaluated",
            "numeric": None,
        }
