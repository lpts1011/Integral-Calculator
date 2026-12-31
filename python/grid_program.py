"""Optional vector program for the graph's regular grid.

Read only the arithmetic subset of the expression emitted by js_printer.
It has identical precedence in Python and JS. Using the emitted grouping
preserves division order, unevaluated radicals and slider references. Never
evaluate the source. Anything else keeps the full scalar implementation.
"""

import ast
import math
from functools import lru_cache

_BINARY = {ast.Add: "+", ast.Mult: "*", ast.Div: "/"}
_UNARY = {"sqrt", "abs", "sin", "cos"}


def _emit(node, out):
    if isinstance(node, ast.Name) and node.id in {"x", "y"}:
        out.append(node.id)
    elif isinstance(node, ast.Constant) and type(node.value) in (int, float):
        if not math.isfinite(node.value):
            raise ValueError
        out.append(node.value)
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        if not isinstance(node.operand, ast.Constant):
            raise ValueError
        out.append(-node.operand.value)
    elif (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "U"
    ):
        out.append("$" + node.attr)
    elif isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        _emit(node.left, out)
        _emit(node.right, out)
        out.append(_BINARY[type(node.op)])
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and not node.keywords:
        owner = node.func.value
        op = node.func.attr
        if not isinstance(owner, ast.Name):
            raise ValueError
        if owner.id == "S" and op == "difference" and len(node.args) == 2:
            for arg in node.args:
                _emit(arg, out)
            out.append("difference")
        elif owner.id == "Math" and op in _UNARY and len(node.args) == 1:
            _emit(node.args[0], out)
            out.append(op)
        elif (
            owner.id == "Math"
            and op == "pow"
            and len(node.args) == 2
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value == 2
        ):
            _emit(node.args[0], out)
            out.append("square")
        else:
            raise ValueError
    else:
        raise ValueError


@lru_cache(maxsize=400)
def grid_program(source):
    if len(source) > 1024:
        return None
    out = []
    try:
        _emit(ast.parse(source, mode="eval").body, out)
    except (ValueError, SyntaxError, RecursionError, OverflowError):
        return None
    return tuple(out) if len(out) <= 64 else None
