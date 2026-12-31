"""Read the lines of the sheet: curves, functions, values, equations and integrals.

All lines are read together, because a line may use what another defines, in any
order. Each formula comes back as JavaScript (see js_printer).

With angles in degrees sin(30) means the sine of 30 degrees and asin(1/2) is 30. The factor
pi/180 is written into the formula as soon as it is read, so that curves, integrals and
derivatives all have it.
"""

from __future__ import annotations

import re
from fractions import Fraction

from derivatives import (
    DERIVE,
    MARKS,
    MOST_ORDERS,
    PRIME,
    Definitions,
    NoDerivative,
    has_mark,
    shown,
)
from exact_values import AS_WRITTEN, DEGREES, in_degrees
from grid_program import grid_program
from integral_line import IntegralError, split_integral
from js_printer import NotDrawable, to_js
from parser_utils import PARSER_TRANSFORMATIONS, SAFE_GLOBALS, SAFE_LOCALS, normalize_input_text

from math_editor import syntax
from solving.core import Add, Mul, Pow
from solving.core.function import AppliedUndef, UndefinedFunction
from solving.core.relational import Ge, Gt, Le, Lt
from solving.core.symbol import Symbol
from solving.parsing.solving_parser import parse_expr

GREEK = [
    "alpha",
    "beta",
    "gamma",
    "delta",
    "epsilon",
    "varepsilon",
    "zeta",
    "eta",
    "theta",
    "vartheta",
    "iota",
    "kappa",
    "lambda",
    "mu",
    "nu",
    "xi",
    "rho",
    "sigma",
    "tau",
    "upsilon",
    "phi",
    "varphi",
    "chi",
    "psi",
    "omega",
    "Gamma",
    "Delta",
    "Theta",
    "Lambda",
    "Xi",
    "Sigma",
    "Phi",
    "Psi",
    "Omega",
]
FUNCTIONS = frozenset(name for name, value in SAFE_LOCALS.items() if callable(value))
CONSTANTS = frozenset(SAFE_LOCALS) - FUNCTIONS - {"I"}
AXES = {"x", "y"}
RESERVED = (FUNCTIONS - set(GREEK)) | CONSTANTS | AXES
# Longest first, so that asin is not read as a·sin.
_WORDS = sorted({*FUNCTIONS, *CONSTANTS, *GREEK, "root"}, key=len, reverse=True)
_NAME = re.compile("|".join(map(re.escape, _WORDS)) + r"|[A-Za-z]")
_INVERSE = {
    name: f"a{name}"
    for name in ["sin", "cos", "tan", "sec", "csc", "cot", "sinh", "cosh", "tanh", "coth"]
}


class LineError(ValueError):
    """What is wrong with a line, in words for the reader.

    ``missing`` names the letters that need a value."""

    def __init__(self, message: str, missing: list[str] | None = None):
        super().__init__(message)
        self.missing = missing or []


class _Incomplete(ValueError):
    """The line is still being typed."""


# Signs that the text loses or changes, found in the LaTeX: (pattern, message).
_UNREADABLE = (
    (r"\\int(?![a-z])", "An integral needs a line of its own."),
    (r"\\(sum|prod|lim)(?![a-z])", "Sums, products and limits cannot be read yet."),
    (r"\\partial(?![a-z])", "Write d/dx, not ∂/∂x."),
    (r"!", "Write gamma(x+1) for x!."),
    (r"\\%", "Write mod(x, 2) for the remainder, or /100 for percent."),
    (r"\\to(?![a-z])", "Sums, products and limits cannot be read yet."),
    (r"\\(le|ge|lt|gt|ne)(?![a-z])|[<>]", "Inequalities cannot be drawn yet."),
)
# dy/dx, d/dx y or y' at the start of a line, as the editor writes it.
_D = r"(?:\\left\()?(?:d|\\differentialD)\s*{}\s*(?:\\right\))?"
_SLOPE = re.compile(
    rf"(?:\\frac\{{{_D.format('y')}\}}\{{{_D.format('x')}\}}"
    rf"|\\frac\{{{_D.format('')}\}}\{{{_D.format('x')}\}}\s*(?:y|\\left\(y\\right\))"
    r"|y(?:\^\{?\\prime\}?|'))\s*(=.*|)$",
    re.S,
)
# sin 1/2 x loses the bar's reach: is it sin(1/2) x or sin(x/2)?
_FUNCTION_BEFORE_BAR = re.compile(
    r"\\(?:operatorname\{(\w+)\}|([a-z]+))(?:\^(?:\{[^{}]*\}|.))?\s*\\frac"
)


def _reject_unreadable(latex: str) -> None:
    for pattern, message in _UNREADABLE:
        # The conditions of a function given in pieces are inequalities.
        if "Piecewise" in latex and message.startswith("Inequalities"):
            continue
        if re.search(pattern, latex):
            raise LineError(message)
    for match in _FUNCTION_BEFORE_BAR.finditer(latex):
        name = match[1] or match[2]
        if name in FUNCTIONS:
            raise _needs_brackets(name)


def _needs_brackets(name: str) -> LineError:
    return LineError(f"Write {name} with brackets, such as {name}(x).")


def _token(kind: str, text: str):
    return syntax._Token(kind, text)


# ---- derivatives ----

_PRIMES = {"'": 1, "\u2032": 1, "\u2033": 2, "\u2034": 3}
_PRIME_SIGNS = re.compile(
    r"\^?\s*\(\s*\^?\s*([{0}][{0}\s]*)\)|\^?\s*([{0}]+)".format("".join(_PRIMES))
)
_SLOPE_FIELD = "For a slope field, write dy/dx = and then the rest."
_LATEX_PRIMES = re.compile(r"(?:(?:'|\\(?:double)?prime(?![a-z]))\s*)+")


def _with_plain_primes(latex: str, text: str) -> str:
    """f^(\u2032\u2032)(x) and f^\u2033(x) as f\u2032\u2032(x). The editor's text has one prime too
    few for f''(x), so they are counted in the LaTeX where the two can be matched."""
    counts = [
        len(re.findall(r"'|\\prime", run)) + 2 * run.count("double")
        for run in _LATEX_PRIMES.findall(latex)
    ]
    if len(counts) != len(_PRIME_SIGNS.findall(text)):
        counts = []

    def plain(match) -> str:
        written = sum(_PRIMES.get(sign, 0) for sign in match[1] or match[2])
        return "\u2032" * (counts.pop(0) if counts else written)

    return _PRIME_SIGNS.sub(plain, text)


def _call(name: str, *arguments: list) -> list:
    """The tokens of name(argument, argument)."""
    inside = [part for argument in arguments for part in (_token("delimiter", ","), *argument)]
    opened = [_token("identifier", name), _token("delimiter", "(")]
    return [*opened, *inside[1:], _token("delimiter", ")")]


def _of(name: str, functions: set[str]) -> None:
    if name == "y":
        raise LineError(_SLOPE_FIELD)
    if name in FUNCTIONS - set(GREEK):
        raise LineError(f"Write a derivative of {name} as d/dx ({name}(x)).")
    if name not in functions:
        raise LineError(f"{name} is not a function yet. Add a line such as {name}(x) = x^2.")


def _order(tokens: list) -> int | None:
    """The order in ^2 or ^(2); 1 for nothing, None for anything else."""
    text = "".join(token.text for token in tokens)
    if not text:
        return 1
    number = re.fullmatch(r"\^(\d+|\(\d+\))", text)
    return int(number[1].strip("()")) if number else None


def _derivative_sign(tokens: list, i: int):
    """(factor before d, order, letter, what stands after d, next position) for the
    fraction d/dx that starts at i, or None."""
    if tokens[i].text != "(" or (middle := syntax._closing_bracket(tokens, i)) is None:
        return None
    if [token.text for token in tokens[middle + 1 : middle + 3]] != ["/", "("]:
        return None
    end = syntax._closing_bracket(tokens, middle + 2)
    if end is None:
        return None
    above, below = tokens[i + 1 : middle], tokens[middle + 3 : end]
    names = [token.text for token in above]
    if len(below) < 2 or below[0].text != "d" or below[1].kind != "identifier" or "d" not in names:
        return None
    at = names.index("d")
    after = at + 1
    if names[after : after + 1] == ["^"]:
        after = _after_factor(above, after + 1)
    order, again = _order(above[at + 1 : after]), _order(below[2:])
    if again is None:
        raise LineError(
            "Move out of the fraction with the right arrow key, then write what to differentiate."
        )
    if order != again:
        raise LineError("Write the same order above and below, as in d^2/dx^2.")
    if not 1 <= order <= MOST_ORDERS:
        raise LineError(f"The order of a derivative must be from 1 to {MOST_ORDERS}.")
    if below[1].text in RESERVED - AXES:
        raise LineError("Use a single letter after d, such as dx or dt.")
    return above[:at], order, below[1], above[after:], end + 1


def _after_term(tokens: list, i: int) -> int:
    """The position after what d/dx in front of i applies to: up to the next + or -."""
    start = i
    while i < len(tokens):
        text = tokens[i].text
        first = i == start or tokens[i - 1].text in {"*", "/", "^", "+", "-"}
        if (text in {"+", "-"} and not first) or text in {")", ",", "=", "<", ">", "<=", ">="}:
            break
        i = syntax._closing_bracket(tokens, i) + 1 if text == "(" else i + 1
    return i


def _with_derivatives(tokens: list, functions: set[str]) -> list:
    """The tokens with d/dx x^2 as Derive(x^2, x, 1) and f'(x) as Prime(f(x), 1)."""
    result, i = [], 0
    while i < len(tokens):
        token = tokens[i]
        end = i + 1
        while end < len(tokens) and tokens[end].text == "\u2032":
            end += 1
        if order := end - i - 1:
            if token.kind != "identifier":
                raise LineError("Write a prime after the name of a function, such as f'(x).")
            _of(token.text, functions)
            if order > MOST_ORDERS:
                raise LineError(f"The order of a derivative must be from 1 to {MOST_ORDERS}.")
            if end == len(tokens) or tokens[end].text != "(":
                raise LineError(f"Write {token.text}{chr(39) * order}(x) with brackets.")
            close = syntax._closing_bracket(tokens, end)
            argument = _with_derivatives(tokens[end + 1 : close], functions)
            call = _call(token.text, argument)
            result += _call(PRIME, call, [_token("number", str(order))])
            i = close + 1
            continue
        found = _derivative_sign(tokens, i)
        if found is None:
            result.append(token)
            i += 1
            continue
        factor, order, letter, body, i = found
        if len(body) == 1 and body[0].kind == "identifier":
            _of(body[0].text, functions)
            body = _call(body[0].text, [letter])
        elif not body:
            start, i = i, _after_term(tokens, i)
            body = tokens[start:i]
        if not body:
            raise _Incomplete
        body = _with_derivatives(body, functions)
        if factor:
            result += [*_bracketed(_with_derivatives(factor, functions)), _token("operator", "*")]
        result += _call(DERIVE, body, [letter], [_token("number", str(order))])
    return result


def _written_out(tokens: list, letter: str, order: int) -> list:
    """The tokens of a derivative of a formula that uses no other line."""
    mark = _parsed(
        _call(DERIVE, tokens, [_token("identifier", letter)], [_token("number", str(order))]),
        set(MARKS),
    )
    text = str(Definitions({}).plain(mark))
    return _bracketed([t for t in syntax._tokenize(text) if t.kind != "whitespace"])


def _with_brackets(tokens: list) -> list:
    """Write sin^2(x), sin^(-1)(x), sin 2x and ln sqrt(x) with a bracket after each name."""
    result, i = [], 0
    texts = [token.text for token in tokens]
    while i < len(tokens):
        name = texts[i]
        following = texts[i + 1] if i + 1 < len(texts) else ""
        if name not in FUNCTIONS or following == "(" or name in GREEK:
            result.append(tokens[i])
            i += 1
            continue
        if following == "\u2032":
            _of(name, set())
        i += 1
        power = []
        if following == "^":
            start, i = i, _after_factor(tokens, i + 1)
            power = tokens[start:i]
        if i >= len(tokens) or texts[i].startswith("_"):
            raise _needs_brackets(name)
        if texts[i] == "(" and power:
            end = syntax._closing_bracket(tokens, i)
            argument = tokens[i + 1 : end]
            i = end + 1
        elif tokens[i].kind == "identifier" and texts[i] in FUNCTIONS - set(GREEK):
            # The next function and what belongs to it: sin sqrt(x).
            end = i + 1
            if texts[end : end + 1] == ["("]:
                end = syntax._closing_bracket(tokens, end) + 1
            else:
                end = _after_letters(tokens, end)
            argument, i = tokens[i:end], end
        else:
            end = _after_letters(tokens, i)
            argument, i = tokens[i:end], end
        if not argument:
            raise _needs_brackets(name)
        exponent = "".join(token.text for token in power[1:])
        if exponent in {"(-1)", "-1"}:
            if name not in _INVERSE:
                raise _needs_brackets(name)
            name, power = _INVERSE[name], []
        call = [
            _token("identifier", name),
            _token("delimiter", "("),
            *_with_brackets(argument),
            _token("delimiter", ")"),
        ]
        if power:
            call = [
                _token("delimiter", "("),
                *call,
                *_with_brackets(power),
                _token("delimiter", ")"),
            ]
        result.extend(_times(result, call) if power else call)
    return result


def _times(before: list, bracket: list) -> list:
    """A bracket after the letter gamma, which is no argument of the function gamma."""
    if before and before[-1].text in FUNCTIONS:
        return [_token("operator", "*"), *bracket]
    return bracket


_OF_AN_ANGLE = {"sin", "cos", "tan", "sec", "csc", "cot"}
_GIVES_AN_ANGLE = {f"{prefix}{name}" for prefix in ("a", "arc") for name in _OF_AN_ANGLE}


def _in_degrees(tokens: list) -> list:
    """sin(x) as sin((x)*pi/180) and asin(x) as (asin(x)*180/pi)."""

    def factor(top: str, bottom: str) -> list:
        kinds = [("operator", "*"), (None, top), ("operator", "/"), (None, bottom)]
        return [_token(kind or ("number" if t.isdigit() else "identifier"), t) for kind, t in kinds]

    result, i = [], 0
    while i < len(tokens):
        name = tokens[i].text
        called = i + 1 < len(tokens) and tokens[i + 1].text == "("
        if not called or name not in _OF_AN_ANGLE | _GIVES_AN_ANGLE:
            result.append(tokens[i])
            i += 1
            continue
        end = syntax._closing_bracket(tokens, i + 1)
        argument = _in_degrees(tokens[i + 2 : end])
        opening, closing = tokens[i + 1], tokens[end]
        if name in _OF_AN_ANGLE:
            result += [tokens[i], opening, *_bracketed(argument), *factor("pi", "180"), closing]
        else:
            call = [tokens[i], opening, *argument, closing]
            result += _times(result, _bracketed([*call, *factor("180", "pi")]))
        i = end + 1
    return result


def _after_factor(tokens: list, i: int) -> int:
    """The position after one number, letter or bracket."""
    if i < len(tokens) and tokens[i].text == "(":
        return syntax._closing_bracket(tokens, i) + 1
    return i + 1


def _after_letters(tokens: list, i: int) -> int:
    """The position after 2x^2 y in sin 2x^2 y: numbers and letters with their powers."""
    while i < len(tokens) and tokens[i].kind in {"number", "identifier"}:
        if tokens[i].text in FUNCTIONS - set(GREEK):
            break
        i += 1
        if i < len(tokens) and tokens[i].text == "^":
            i = _after_factor(tokens, i + 1)
    return i


def _tokens(text: str) -> list:
    """The editor's text as tokens, with run-together letters taken apart."""
    for left, right, name in (("\u230a", "\u230b", "floor"), ("\u2308", "\u2309", "ceil")):
        text = text.replace(left, f" {name}(").replace(right, ")")
    text = re.sub(r"\bGamma\s*\(", "gamma(", text)
    raw = [t for t in syntax._tokenize(normalize_input_text(text)) if t.kind != "whitespace"]
    tokens, i = [], 0
    while i < len(raw):
        token = raw[i]
        i += 1
        if token.text == "=" and tokens and tokens[-1].text in {"<", ">"}:
            # One sign, not an equation.
            tokens[-1] = _token("operator", tokens[-1].text + "=")
            continue
        if token.kind != "identifier":
            both = [item.text for item in (*tokens[-1:], token) if item.kind == "number"]
            if len(both) == 2 and (both[0].endswith(".") or both[1].startswith(".")):
                raise LineError(f"{both[0]}{both[1]} is not a number.")
            tokens.append(token)
            continue
        rest = token.text
        while rest:
            if rest.startswith("_"):
                if not tokens or tokens[-1].kind != "identifier" or tokens[-1].text == "log":
                    # The base of a logarithm, for _read_logarithm_bases.
                    tokens.append(_token("identifier", rest))
                    break
                if len(rest) > 1:
                    index, rest = rest[1], rest[2:]
                else:
                    # A longer index, such as a_(12).
                    group = [item.text for item in raw[i : i + 3]]
                    if len(group) < 3 or group[0] != "(" or group[2] != ")":
                        raise LineError("This index cannot be read.")
                    index, rest, i = group[1], "", i + 3
                tokens[-1].text += f"_{index}"
                continue
            match = _NAME.match(rest)
            if match is None:
                raise LineError(f"{rest} cannot be read.")
            tokens.append(_token("identifier", match.group()))
            rest = rest[match.end() :]
    return syntax._rejoin_function_names(tokens)


def _reject_loose_commas(tokens: list) -> None:
    """A comma has a meaning only between the arguments of a function."""
    called = []
    for previous, token in zip([None, *tokens], tokens, strict=False):
        if token.text == "(":
            called.append(previous is not None and previous.kind == "identifier")
        elif token.text == ")" and called:
            called.pop()
        elif token.text == "," and not any(called):
            raise LineError("Points and lists cannot be drawn yet.")


def _formula(tokens: list, functions: set[str]) -> str:
    """The tokens as text for the parser, with every multiplication written out."""
    text, previous = "", None
    for token in tokens:
        if previous is not None and syntax._is_left_factor(previous):
            called = (
                previous.kind == "identifier"
                and token.text == "("
                and (previous.text in FUNCTIONS or previous.text in functions)
            )
            if syntax._is_right_factor(token) and not called:
                text += "*"
        text += token.text
        previous = token
    return text


def _complete(tokens: list) -> bool:
    texts = [token.text for token in tokens]
    return bool(
        texts
        and texts[-1] not in {"+", "-", "*", "/", "^", "**", "(", ",", "="}
        and texts.count("(") <= texts.count(")")
        and texts.count("|") % 2 == 0
        and ("(", ")") not in zip(texts, texts[1:], strict=False)
    )


def _bracketed(tokens: list) -> list:
    if len(tokens) == 1:
        return tokens
    return [_token("delimiter", "("), *tokens, _token("delimiter", ")")]


def _with_fractions(tokens: list) -> list:
    """The tokens with 1.25 as (5/4): the engine rounds what it finds from decimals."""
    result = []
    for token in tokens:
        if token.kind != "number" or "." not in token.text:
            result.append(token)
            continue
        value = Fraction(token.text)
        parts = [_token("number", str(value.numerator))]
        if value.denominator > 1:
            parts += [_token("operator", "/"), _token("number", str(value.denominator))]
        result.extend(_bracketed(parts))
    return result


def _prepared(tokens: list) -> list:
    """The tokens with logarithm bases, roots, bars and brackets written out."""
    tokens = syntax._read_logarithm_bases(tokens)
    tokens = syntax._replace_roots(tokens)
    return _with_brackets(syntax._replace_absolute_values(tokens))


def _parsed(tokens: list, functions: set[str]):
    """The formula as an expression, exactly as written."""
    names = {token.text for token in tokens if token.kind == "identifier"}
    letters = names - FUNCTIONS - CONSTANTS - functions
    texts = [token.text for token in tokens]
    for i, token in enumerate(tokens):
        if texts[i + 1 : i + 2] == ["("]:
            continue
        # A Greek letter such as gamma is a function only in front of a bracket.
        if token.text in FUNCTIONS:
            if token.text not in GREEK:
                raise _needs_brackets(token.text)
            letters.add(token.text)
        if token.text in functions:
            raise LineError(
                f"{token.text} is a function. Write it with brackets, such as {token.text}(x)."
            )
    # The parser runs Python, where lambda is a word of the language.
    text = re.sub(r"\blambda\b", "lambda_", _formula(tokens, functions))
    return parse_expr(
        text.replace("^", "**"),
        local_dict={
            **SAFE_LOCALS,
            **AS_WRITTEN,
            **{name: Symbol(name) for name in letters if not name.startswith("_")},
            **{name: UndefinedFunction(name) for name in functions},
            "lambda_": Symbol("lambda"),
        },
        # Without evaluation the parser writes these itself.
        global_dict={
            **SAFE_GLOBALS,
            **{"Add": Add, "Mul": Mul, "Pow": Pow, "Lt": Lt, "Le": Le, "Gt": Gt, "Ge": Ge},
        },
        transformations=PARSER_TRANSFORMATIONS,
        evaluate=False,
    )


def _calls(expr) -> list:
    return [call for call in expr.atoms(AppliedUndef) if call.func.__name__ not in MARKS]


def _joined(text: str) -> str:
    """The editor writes a name it does not know with spaces, as in P i e c e w i s e."""
    for name in ("Piecewise", "True"):
        text = re.sub(r"\s*".join(name) + r"\s*", f" {name} ", text)
    return text


class _Line:
    def __init__(self, item: dict):
        self.id = item["id"]
        self.degrees = bool(item.get("degrees"))
        # Whether the unit makes a difference.
        self.angles = False
        self.kind = "empty"
        self.name = self.variable = self.body = None
        # An integral's two limits as tokens; none when they are blank.
        self.limits: list[list] = []
        # x and y in an integral over another letter are constants. Their values belong
        # to the integral: {letter: text}.
        self.constants: dict[str, str] = item.get("constants") or {}
        # The right side of an equation, whose left side is the body.
        self.right: list = []
        self.message = ""
        self.missing: list[str] = []
        self.uses: list[str] = []
        # The formula with its derivatives worked out, as LaTeX.
        self.derived = ""
        latex = item["latex"].strip()
        text = _with_plain_primes(latex, _joined(item["ascii"])).strip()
        if not latex:
            return
        try:
            if re.match(r"\\int(?![a-z])", latex):
                self._divide_integral(latex, text)
                return
            if r"\placeholder" in latex:
                raise _Incomplete
            if slope := _SLOPE.match(latex):
                self._divide_slope(slope[1].lstrip("= "), text.partition("=")[2].lstrip("= "))
                return
            _reject_unreadable(latex)
            self._divide(_tokens(text))
        except (_Incomplete, syntax._IncompleteAbsoluteValue):
            self.kind = "incomplete"
        except (LineError, IntegralError) as error:
            self.fail(str(error))
        except Exception:
            self.fail("This formula cannot be read.")

    def _divide_integral(self, latex: str, text: str) -> None:
        lower, upper, body, variable = split_integral(text)
        if not body.strip("() "):
            raise _Incomplete
        _reject_unreadable(latex[latex.index("t") + 1 :])
        self.body = _tokens(body)
        self.limits = [_tokens(limit) for limit in (lower, upper) if limit]
        if not all(_complete(part) for part in (self.body, *self.limits)):
            raise _Incomplete
        if "=" in (token.text for part in (self.body, *self.limits) for token in part):
            raise LineError("An integral needs a line of its own.")
        if variable in RESERVED - AXES or "_" in variable:
            raise LineError("Use a single letter after d, such as dx or dt.")
        self.variable, self.kind = variable, "integral"
        for tokens in (self.body, *self.limits):
            for token in tokens:
                if token.text in AXES - {variable} and token.text in self.constants:
                    token.text = self._constant_name(token.text)

    def _divide_slope(self, latex: str, text: str) -> None:
        """dy/dx = ..., which is drawn as a slope field."""
        _reject_unreadable(latex)
        tokens = _tokens(text)
        if not tokens or not _complete(tokens):
            raise _Incomplete
        _reject_loose_commas(tokens)
        if "=" in (token.text for token in tokens):
            raise LineError("Use only one = in a line.")
        self.body, self.kind = tokens, "slopes"

    def _constant_name(self, letter: str) -> str:
        return f"{letter}__{self.id}"

    def constant_lines(self) -> list[_Line]:
        """A line of its own for each constant in use, so that it has a slider."""
        used = {token.text for part in (self.body or [], *self.limits) for token in part}
        lines = []
        for letter in sorted(AXES):
            if self.kind != "integral" or self._constant_name(letter) not in used:
                continue
            line = _Line({"id": f"{self.id}:{letter}", "latex": "", "ascii": ""})
            line.name, line.kind = self._constant_name(letter), "value"
            line.body = _tokens(self.constants[letter])
            lines.append(line)
        return lines

    def fail(self, message: str) -> None:
        self.kind, self.message = "error", message

    def _divide(self, tokens: list) -> None:
        """Find what the line defines, and the formula it gives."""
        if not _complete(tokens):
            raise _Incomplete
        _reject_loose_commas(tokens)
        texts = [token.text for token in tokens]
        if "=" not in texts:
            self.body, self.kind = tokens, "curve"
            return
        if texts.count("=") > 1:
            raise LineError("Use only one = in a line.")
        middle = texts.index("=")
        if texts[:middle].count("(") != texts[:middle].count(")"):
            raise LineError(
                "The = is inside a bracket, a fraction or a root. Move out of it first."
            )
        left, right = tokens[:middle], tokens[middle + 1 :]
        if not left or not right:
            raise _Incomplete
        names = texts[:middle]
        if names == ["y"] or texts[middle + 1 :] == ["y"]:
            self.body, self.kind = (right if names == ["y"] else left), "curve"
            if "y" in (token.text for token in self.body):
                self._equate(left, right)
            return
        is_name = left[0].kind == "identifier" and left[0].text not in FUNCTIONS - set(GREEK)
        if len(left) == 1 and is_name and names[0] != "x" and "y" not in texts:
            self._define(names[0], right, "value")
            if "x" in (token.text for token in right):
                raise LineError(f"Write {self.name}(x) = … to define a function.")
            return
        # A bracket with letters only, and no function that already exists.
        if is_name and names[1:2] == ["("] and names[-1] == ")" and names[0] not in RESERVED:
            inside = left[2:-1]
            if (
                len(inside) == 1
                and inside[0].kind == "identifier"
                and inside[0].text not in (RESERVED - AXES)
            ):
                self.variable = inside[0].text
                self._define(names[0], right, "function")
                return
            if any(token.text == "," for token in inside):
                raise LineError("Functions of one variable only, such as f(x).")
        self._equate(left, right)

    def _equate(self, left: list, right: list) -> None:
        self.body, self.right, self.kind = left, right, "equation"

    def _define(self, name: str, body: list, kind: str) -> None:
        if name in RESERVED:
            raise LineError(f"{name} cannot be used as a name.")
        self.name, self.body, self.kind = name, body, kind

    def parse(self, functions: set[str]) -> None:
        def prepared(tokens: list) -> list:
            tokens = _prepared(tokens)
            self.angles |= any(t.text in _OF_AN_ANGLE | _GIVES_AN_ANGLE for t in tokens)
            if self.degrees:
                tokens = _in_degrees(tokens)
            return _with_derivatives(tokens, functions)

        known = functions | MARKS
        self.body = prepared(self.body)
        self.limits = [prepared(limit) for limit in self.limits]
        self.expr = _parsed(self.body, known)
        if self.kind == "equation":
            self.right = prepared(self.right)
            self.right_expr = _parsed(self.right, known)
        self.limit_exprs = [_parsed(limit, known) for limit in self.limits]

    def check(self, lines: dict[str, _Line]) -> None:
        """Every letter must be the variable or have a value in another line."""
        if self.kind == "equation":
            self._check_equation(lines)
            return
        if self.kind == "slopes":
            letters = {symbol.name for symbol in self.expr.free_symbols}
            self._use(letters - AXES, _calls(self.expr), lines)
            return
        letters = {symbol.name for symbol in self.expr.free_symbols}
        in_limits = {symbol.name for limit in self.limit_exprs for symbol in limit.free_symbols}
        calls = [call for part in (self.expr, *self.limit_exprs) for call in _calls(part)]
        variable = self.variable or ("x" if self.kind == "curve" else None)
        if self.kind == "function" and variable != "x" and "x" in letters:
            raise LineError(f"The variable of {self.name} is {variable}, not x.")
        if self.kind == "integral":
            if variable in in_limits:
                raise LineError(
                    f"{variable} cannot be in a limit, because the integral is over {variable}."
                )
            stray = next((axis for axis in "xy" if axis in letters - {variable} | in_limits), None)
            if stray:
                raise LineError(
                    f"{stray} is a constant here and needs a value. "
                    f"The integral is over {variable}.",
                    [stray],
                )
        used = letters - {variable} | in_limits
        if "y" in used:
            raise LineError("y can only be used in an equation.")
        self._use(used, calls, lines)
        if self.kind == "curve":
            if "x" in letters or self.body_is_height:
                self.variable = "x"
            else:
                self.kind = "value"

    def write(self, lines: dict[str, _Line]) -> None:
        """The JavaScript, once every line that this one uses is known to be right."""
        functions = Definitions(
            {name: (line.variable, line.expr) for name, line in lines.items() if line.variable},
            {name: line.expr for name, line in lines.items() if line.kind == "value"},
        )

        def js(expr, variable, *, plane=False) -> str:
            return to_js(expr, variable, plane=plane, slope=functions.slope)

        if self.kind == "equation":
            left, right = (js(side, "x", plane=True) for side in (self.expr, self.right_expr))
            self.js = f"S.difference({left}, {right})"
        elif self.kind == "slopes":
            self.js = js(self.expr, "x", plane=True)
        else:
            self.js = js(self.expr, self.variable)
            self.limits_js = [js(limit, None) for limit in self.limit_exprs]
            if self.kind != "integral" and has_mark(self.expr):
                plain = functions.plain(self.expr)
                self.derived = shown(in_degrees(plain) if self.degrees else plain)

    def _use(self, letters: set[str], calls: list, lines: dict[str, _Line]) -> None:
        """Note what the line needs from others, which must have a value for it."""
        missing = sorted(letters - set(lines))
        if missing:
            verb = "has" if len(missing) == 1 else "have"
            raise LineError(
                f"{' and '.join(missing)} {verb} no value yet. "
                f"Add a line such as {missing[0]} = 2.",
                missing,
            )
        if any(len(call.args) != 1 for call in calls):
            raise LineError("Functions of one variable only, such as f(x).")
        self.uses = sorted(letters | {call.func.__name__ for call in calls})

    def _check_equation(self, lines: dict[str, _Line]) -> None:
        sides = (self.expr, self.right_expr)
        letters = {symbol.name for side in sides for symbol in side.free_symbols}
        if not letters & AXES:
            raise LineError("An equation needs x or y.")
        self._use(letters - AXES, [call for side in sides for call in _calls(side)], lines)

    def expanded(self, tokens: list, lines: dict[str, _Line], own: dict[str, list]) -> list:
        """The tokens with every definition filled in. ``own`` says what the
        variable of this line stands for; it comes before any value of that name."""
        result, i = [], 0
        while i < len(tokens):
            token = tokens[i]
            i += 1
            line = lines.get(token.text) if token.kind == "identifier" else None
            if token.text in MARKS:
                end = syntax._closing_bracket(tokens, i)
                result.extend(self._derivative(tokens[i - 1 : end + 1], lines, own))
                i = end + 1
            elif token.kind == "identifier" and token.text in own:
                result.extend(own[token.text])
            elif line is None:
                result.append(token)
            elif line.variable is None:
                result.extend(_bracketed(line.expanded(line.body, lines, {})))
            else:
                end = syntax._closing_bracket(tokens, i)
                argument = _bracketed(self.expanded(tokens[i + 1 : end], lines, own))
                inside = line.expanded(line.body, lines, {line.variable: argument})
                result.extend(_bracketed(inside))
                i = end + 1
        return result

    def _derivative(self, tokens: list, lines: dict[str, _Line], own: dict[str, list]) -> list:
        """Derive(...) or Prime(...) worked out, with every definition filled in."""
        order = int(tokens[-2].text)
        if tokens[0].text == DERIVE:
            letter = tokens[-4].text
            # The letters are given their values only afterwards.
            kept = {name: [_token("identifier", name)] for name in (*own, letter)}
            others = {name: line for name, line in lines.items() if name != letter}
            body = self.expanded(tokens[2:-5], others, kept)
            return _bracketed(self.expanded(_written_out(body, letter, order), lines, own))
        line = lines[tokens[2].text]
        letter = line.variable
        body = line.expanded(line.body, lines, {letter: [_token("identifier", letter)]})
        argument = _bracketed(self.expanded(tokens[4:-4], lines, own))
        return _bracketed(self.expanded(_written_out(body, letter, order), {}, {letter: argument}))

    @property
    def is_plain(self) -> bool:
        """3 and -3, but not 3 - 2, which is worked out."""
        texts = [token.text for token in self.body or []]
        return (
            self.kind == "value"
            and [token.kind for token in self.body[-1:]] == ["number"]
            and texts[:-1] in ([], ["-"])
        )

    @property
    def has_slider(self) -> bool:
        """A named number can be moved with a slider."""
        return bool(self.is_plain and self.name)

    def adjustable(self, lines: dict[str, _Line]) -> dict | None:
        """The integral for a calculator with sliders of its own: as in request, but
        the letters that have a slider stay, and ``values`` says what they are. None if
        there are none."""
        # x__3 is the letter x of line 3 (see constant_lines).
        letters = {name: name.partition("__")[0] for name, line in lines.items() if line.has_slider}
        letters = {
            name: letter
            for name, letter in letters.items()
            if letter != self.variable and letter not in RESERVED - AXES and "_" not in letter
        }
        others = {name: line for name, line in lines.items() if name not in letters}
        own = {self.variable: [_token("identifier", self.variable)]}
        parts = [self.expanded(self.body, others, own)]
        parts += [self.expanded(limit, others, {}) for limit in self.limits]
        used = [n for n in letters if any(n == token.text for part in parts for token in part)]
        if not used:
            return None
        named = [
            [_token(token.kind, letters.get(token.text, token.text)) for token in part]
            for part in parts
        ]
        return self._as_request(named) | {
            "values": {letters[n]: "".join(t.text for t in lines[n].body) for n in used}
        }

    def request(self, lines: dict[str, _Line]) -> dict:
        """The integral for the engine (engine/web_api.py), without other lines' names."""
        own = {self.variable: [_token("identifier", self.variable)]}
        filled = [self.expanded(self.body, lines, own)]
        filled += [self.expanded(limit, lines, {}) for limit in self.limits]
        return self._as_request(filled)

    def _as_request(self, filled: list[list]) -> dict:
        text = [_formula(_with_fractions(tokens), set()) for tokens in filled]
        lower, upper = text[1:] or ("", "")
        return {
            "function": text[0],
            "lower": lower.replace("oo", "inf"),
            "upper": upper.replace("oo", "inf"),
            "variable": self.variable,
        }

    def sides(self, lines: dict[str, _Line]) -> list[str]:
        """The curve as text without other lines' names, for exact_points: [f(x)], or
        the two sides of an equation."""
        own = {self.variable or "x": [_token("identifier", "x")]}
        parts = [self.body] if self.kind != "equation" else [self.body, self.right]
        filled = [_with_fractions(self.expanded(part, lines, own)) for part in parts]
        return [_formula(tokens, set()) for tokens in filled]

    def number_text(self, lines: dict[str, _Line]) -> str:
        """A value without other lines' names, for exact_values."""
        text = _formula(_with_fractions(self.expanded(self.body, lines, {})), set())
        return f"{DEGREES}{text}" if self.degrees else text

    body_is_height = False

    def result(self) -> dict:
        found = {"id": self.id, "kind": self.kind, "uses": self.uses}
        if self.kind == "error":
            found |= {"message": self.message, "missing": self.missing}
        if self.kind in {"equation", "slopes"}:
            found["js"] = self.js
        if self.kind in {"curve", "function", "value"}:
            found |= {"js": self.js, "name": self.name, "variable": self.variable}
            # A bare number needs no answer under it.
            found["plain"] = self.is_plain
            found["slider"] = self.has_slider
            if self.derived:
                found["derived"] = self.derived
        if self.kind == "integral":
            found |= {"js": self.js, "request": self.asked, "adjustable": self.open}
            found["angles"] = self.angles
            found["limits"] = self.limits_js or None
        if self.kind in _DRAWN and (program := grid_program(self.js)):
            found["grid"] = list(program)
        return found


_DRAWN = {"curve", "function", "equation", "integral"}


def _goes_round(name: str, lines: dict[str, _Line]) -> bool:
    seen, waiting = set(), list(lines[name].uses)
    while waiting:
        used = waiting.pop()
        if used == name:
            return True
        if used not in seen and used in lines:
            seen.add(used)
            waiting.extend(lines[used].uses)
    return False


def _spread_errors(active: list[_Line], defined: dict[str, _Line], numbers: dict) -> None:
    """An error reaches every line that uses the bad one, however far away."""
    changed = True
    while changed:
        changed = False
        for line in active:
            bad = next((n for n in line.uses if defined[n].kind in {"error", "incomplete"}), None)
            if line.kind not in {"error", "incomplete"} and bad:
                line.fail(f"{bad} has an error in line {numbers[defined[bad].id]}.")
                changed = True


def read_lines(items: list[dict]) -> list[dict]:
    lines = [_Line(item) for item in items]
    for line, item in zip(lines, items, strict=True):
        # y = 3 is a horizontal line, while 3 alone is a number.
        line.body_is_height = line.kind == "curve" and "=" in item["ascii"]
    lines += [constant for line in list(lines) for constant in line.constant_lines()]
    numbers = {line.id: number for number, line in enumerate(lines, 1)}
    defined: dict[str, _Line] = {}
    for line in lines:
        if line.name is None or line.kind == "error":
            # A bad line still owns its name, so that others can point to it.
            if line.name:
                defined.setdefault(line.name, line)
            continue
        if line.name in defined:
            first = numbers[defined[line.name].id]
            line.fail(f"{line.name} is already defined in line {first}.")
        else:
            defined[line.name] = line
    functions = {name for name, line in defined.items() if line.variable is not None}
    formulas = {"curve", "function", "value", "equation", "integral", "slopes"}
    active = [line for line in lines if line.kind in formulas]
    for line in active:
        try:
            line.parse(functions)
            line.check(defined)
        except LineError as error:
            line.fail(str(error))
            line.missing = error.missing
        except (_Incomplete, syntax._IncompleteAbsoluteValue):
            line.kind = "incomplete"
        except Exception:
            line.fail("This formula cannot be read.")
    circles = [
        line
        for line in active
        if line.name
        and line.kind != "error"
        and defined[line.name] is line
        and _goes_round(line.name, defined)
    ]
    for line in circles:
        line.fail(f"{line.name} is defined through itself.")
    _spread_errors(active, defined, numbers)
    for line in active:
        if line.kind in formulas:
            try:
                line.write(defined)
            except (NotDrawable, NoDerivative) as error:
                line.fail(str(error))
            except Exception:
                line.fail("This formula cannot be read.")
    _spread_errors(active, defined, numbers)
    for line in lines:
        if line.kind == "integral":
            line.asked = line.request(defined)
            line.open = line.adjustable(defined)
    found = []
    for line in lines:
        result = line.result()
        if line.kind in _DRAWN:
            result["sides"] = line.sides(defined)
        if line.kind == "value" and not line.is_plain:
            result["formula"] = line.number_text(defined)
        found.append(result)
    return found
