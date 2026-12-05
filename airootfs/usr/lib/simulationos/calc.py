"""Safe arithmetic for the menu (Super+A) and search (Super+D).

    python3 calc.py "12*7+3"     prints 87; fails (exit 1) if it is not a sum

Only numbers, + - * / // % ^ (power), brackets and a few math functions:
nothing else is evaluated.
"""
import ast
import math
import operator as o
import sys

OPS = {ast.Add: o.add, ast.Sub: o.sub, ast.Mult: o.mul, ast.Div: o.truediv, ast.Pow: o.pow,
       ast.Mod: o.mod, ast.FloorDiv: o.floordiv, ast.USub: o.neg, ast.UAdd: o.pos}
FN = {k: getattr(math, k) for k in ("sqrt", "sin", "cos", "tan", "log", "log10", "exp", "floor", "ceil")}
FN.update(pi=math.pi, e=math.e, abs=abs, round=round)


def _ev(n):
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
        return n.value
    if isinstance(n, ast.BinOp) and type(n.op) in OPS:
        if isinstance(n.op, ast.Pow) and abs(_ev(n.right)) > 1000:
            raise ValueError("too big")
        return OPS[type(n.op)](_ev(n.left), _ev(n.right))
    if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
        return OPS[type(n.op)](_ev(n.operand))
    if isinstance(n, ast.Name) and n.id in FN and not callable(FN[n.id]):
        return FN[n.id]
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and callable(FN.get(n.func.id)):
        return FN[n.func.id](*[_ev(a) for a in n.args])
    raise ValueError("not a sum")


def calc(text):
    """The answer as text, or None if `text` is not a sum."""
    x = text.strip().lstrip("=").replace("^", "**").replace("×", "*").replace("÷", "/").replace(",", "")
    if not x:
        return None
    try:
        r = _ev(ast.parse(x, mode="eval").body)
    except (SyntaxError, ValueError, TypeError, ZeroDivisionError, OverflowError):
        return None
    if isinstance(r, float):
        if r.is_integer() and abs(r) < 1e15:
            return str(int(r))
        return str(round(r, 10))
    return str(r)


if __name__ == "__main__":
    answer = calc(" ".join(sys.argv[1:]))
    if answer is None:
        sys.exit(1)
    print(answer)
