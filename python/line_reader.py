"""Read the lines of the sheet: curves, functions, values and integrals.

All lines are read together, because a line may use what another defines, in any
order. Each formula comes back as JavaScript (see js_printer).
"""

from __future__ import annotations

import re

from js_printer import NotDrawable, to_js
from math_editor import syntax
from parser_utils import PARSER_TRANSFORMATIONS, SAFE_GLOBALS, SAFE_LOCALS, normalize_input_text
from solving.core import Add, Mul, Pow
from solving.core.function import AppliedUndef, UndefinedFunction
from solving.core.symbol import Symbol
from solving.parsing.solving_parser import parse_expr

GREEK = (
    "alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi "
    "rho sigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Sigma Phi Psi Omega"
).split()
FUNCTIONS = frozenset(name for name, value in SAFE_LOCALS.items() if callable(value))
CONSTANTS = frozenset(SAFE_LOCALS) - FUNCTIONS - {"I"}
AXES = {"x", "y"}
RESERVED = (FUNCTIONS - set(GREEK)) | CONSTANTS | AXES
# Longest first, so that asin is not read as a·sin.
_WORDS = sorted({*FUNCTIONS, *CONSTANTS, *GREEK, "root"}, key=len, reverse=True)
_NAME = re.compile("|".join(map(re.escape, _WORDS)) + r"|[A-Za-z]")
_INVERSE = {name: f"a{name}" for name in "sin cos tan sec csc cot sinh cosh tanh coth".split()}
LATER = "Equations in x and y cannot be drawn yet."


class LineError(ValueError):
    """What is wrong with a line, in words for the reader."""


class _Incomplete(ValueError):
    """The line is still being typed."""


# Signs that the text loses or changes, found in the LaTeX: (pattern, message).
_UNREADABLE = (
    (r"\\int(?![a-z])", "An integral needs a line of its own."),
    (r"\\(sum|prod|lim)(?![a-z])", "Sums, products and limits cannot be read yet."),
    (r"'|\\prime|\\frac\{d\}\{d|\\frac\{\\partial", "Derivatives cannot be read yet."),
    (r"\\(le|ge|lt|gt|ne)(?![a-z])|[<>]", "Inequalities cannot be drawn yet."),
)
# sin 1/2 x loses the bar's reach: is it sin(1/2) x or sin(x/2)?
_FUNCTION_BEFORE_BAR = re.compile(
    r"\\(?:operatorname\{(\w+)\}|([a-z]+))(?:\^(?:\{[^{}]*\}|.))?\s*\\frac"
)


def _reject_unreadable(latex: str) -> None:
    for pattern, message in _UNREADABLE:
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
        result.extend(call)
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
        if token.kind != "identifier":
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


class _Line:
    def __init__(self, item: dict):
        self.id = item["id"]
        self.kind = "empty"
        self.name = self.variable = self.body = self.expr = None
        self.message = ""
        self.uses: list[str] = []
        latex, text = item["latex"].strip(), item["ascii"].strip()
        if not latex:
            return
        if re.match(r"\\int(?![a-z])", latex):
            self.kind = "integral"
            return
        try:
            if r"\placeholder" in latex:
                raise _Incomplete
            _reject_unreadable(latex)
            self._divide(_tokens(text))
        except (_Incomplete, syntax._IncompleteAbsoluteValue):
            self.kind = "incomplete"
        except LineError as error:
            self.fail(str(error))
        except Exception:
            self.fail("This formula cannot be read.")

    def fail(self, message: str) -> None:
        self.kind, self.message = "error", message

    def _divide(self, tokens: list) -> None:
        """Find what the line defines, and the formula it gives."""
        if not _complete(tokens):
            raise _Incomplete
        texts = [token.text for token in tokens]
        if "=" not in texts:
            self.body, self.kind = tokens, "curve"
            return
        if texts.count("=") > 1:
            raise LineError("Use only one = in a line.")
        middle = texts.index("=")
        left, right = tokens[:middle], tokens[middle + 1 :]
        if not left:
            raise _Incomplete
        names = texts[:middle]
        if names == ["y"] or texts[middle + 1 :] == ["y"]:
            self.body, self.kind = (right if names == ["y"] else left), "curve"
            if "y" in (token.text for token in self.body):
                raise LineError(LATER)
            return
        is_name = left[0].kind == "identifier" and left[0].text not in FUNCTIONS - set(GREEK)
        if len(left) == 1 and is_name and names[0] != "x":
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
        raise LineError(LATER)

    def _define(self, name: str, body: list, kind: str) -> None:
        if name in RESERVED:
            raise LineError(f"{name} cannot be used as a name.")
        self.name, self.body, self.kind = name, body, kind

    def parse(self, functions: set[str]) -> None:
        self.body = syntax._read_logarithm_bases(self.body)
        self.body = syntax._replace_roots(self.body)
        self.body = _with_brackets(syntax._replace_absolute_values(self.body))
        names = {token.text for token in self.body if token.kind == "identifier"}
        letters = names - FUNCTIONS - CONSTANTS - functions
        # A Greek letter such as gamma is a function only in front of a bracket.
        texts = [token.text for token in self.body]
        for i, token in enumerate(self.body):
            if token.text in FUNCTIONS and texts[i + 1 : i + 2] != ["("]:
                if token.text not in GREEK:
                    raise _needs_brackets(token.text)
                letters.add(token.text)
            if token.text in functions and texts[i + 1 : i + 2] != ["("]:
                raise LineError(
                    f"{token.text} is a function. Write it with brackets, such as {token.text}(x)."
                )
        # The parser runs Python, where lambda is a word of the language.
        text = _formula(self.body, functions)
        text = re.sub(r"\blambda\b", "lambda_", text)
        self.expr = parse_expr(
            text.replace("^", "**"),
            local_dict={
                **SAFE_LOCALS,
                **{name: Symbol(name) for name in letters if not name.startswith("_")},
                **{name: UndefinedFunction(name) for name in functions},
                "lambda_": Symbol("lambda"),
            },
            # Without evaluation the parser writes these three itself.
            global_dict={**SAFE_GLOBALS, "Add": Add, "Mul": Mul, "Pow": Pow},
            transformations=PARSER_TRANSFORMATIONS,
            evaluate=False,
        )
        self.letters = sorted(symbol.name for symbol in self.expr.free_symbols)
        self.called = sorted({call.func.__name__ for call in self.expr.atoms(AppliedUndef)})

    def check(self, lines: dict[str, _Line], numbers: dict[int, int]) -> None:
        """Every letter must be the variable or have a value in another line."""
        variable = self.variable or ("x" if self.kind == "curve" else None)
        if self.kind == "function" and variable != "x" and "x" in self.letters:
            raise LineError(f"The variable of {self.name} is {variable}, not x.")
        for name in self.letters:
            if name == variable:
                continue
            if name == "y":
                raise LineError("y can only be used in an equation.")
            if name not in lines:
                raise LineError(f"{name} has no value yet. Add a line such as {name} = 2.")
            self.uses.append(name)
        for name in self.called:
            if any(len(call.args) != 1 for call in self.expr.atoms(AppliedUndef)):
                raise LineError("Functions of one variable only, such as f(x).")
            self.uses.append(name)
        self.uses.sort()
        if self.kind == "curve":
            if "x" in self.letters or self.body_is_height:
                self.variable = "x"
            else:
                self.kind = "value"
        self.js = to_js(self.expr, self.variable)

    body_is_height = False

    def result(self) -> dict:
        found = {"id": self.id, "kind": self.kind, "uses": self.uses}
        if self.kind == "error":
            found["message"] = self.message
        if self.kind in {"curve", "function", "value"}:
            found |= {"js": self.js, "name": self.name, "variable": self.variable}
            # A bare number needs no answer under it.
            found["plain"] = self.kind == "value" and all(
                token.kind == "number" or token.text == "-" for token in self.body
            )
        return found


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


def read_lines(items: list[dict]) -> list[dict]:
    lines = [_Line(item) for item in items]
    for line, item in zip(lines, items, strict=True):
        # y = 3 is a horizontal line, while 3 alone is a number.
        line.body_is_height = line.kind == "curve" and "=" in item["ascii"]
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
    active = [line for line in lines if line.kind in {"curve", "function", "value"}]
    for line in active:
        try:
            line.parse(functions)
            line.check(defined, numbers)
        except (LineError, NotDrawable) as error:
            line.fail(str(error))
        except syntax._IncompleteAbsoluteValue:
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
    # An error reaches every line that uses the bad one, however far away.
    changed = True
    while changed:
        changed = False
        for line in active:
            bad = next((n for n in line.uses if defined[n].kind in {"error", "incomplete"}), None)
            if line.kind not in {"error", "incomplete"} and bad:
                line.fail(f"{bad} has an error in line {numbers[defined[bad].id]}.")
                changed = True
    return [line.result() for line in lines]
