import ast
import hashlib
from collections import defaultdict

CMP_OPS = {
    ast.Eq: "cmp_eq", ast.NotEq: "cmp_noteq", ast.Lt: "cmp_lt", ast.LtE: "cmp_lte",
    ast.Gt: "cmp_gt", ast.GtE: "cmp_gte", ast.Is: "cmp_is", ast.IsNot: "cmp_isnot",
    ast.In: "cmp_in", ast.NotIn: "cmp_notin",
}
BOOL_OPS = {ast.And: "bool_and", ast.Or: "bool_or"}
ARITH_OPS = {
    ast.Add: "arith_add", ast.Sub: "arith_sub", ast.Mult: "arith_mult",
    ast.Div: "arith_div", ast.FloorDiv: "arith_floordiv", ast.Mod: "arith_mod", ast.Pow: "arith_pow",
}
AUG_OPS = {
    ast.Add: "aug_add", ast.Sub: "aug_sub", ast.Mult: "aug_mult",
    ast.Div: "aug_div", ast.FloorDiv: "aug_floordiv", ast.Mod: "aug_mod", ast.Pow: "aug_pow",
}
UNARY_OPS = {ast.Not: "unary_not", ast.USub: "unary_neg"}


def enumerate_mutants(source: str) -> list[str]:
    tree = ast.parse(source)
    current_qual = "<module>"
    is_func = False
    raw_sites: list[tuple[str, str]] = []

    # BUG: ast.walk recorre en BFS sin restaurar scopes al salir de un nodo y sin ordenar por posición
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            current_qual = node.name if current_qual == "<module>" else (
                f"{current_qual}.<locals>.{node.name}" if is_func else f"{current_qual}.{node.name}"
            )
            is_func = True
        elif isinstance(node, ast.Lambda):
            current_qual = "<lambda>" if current_qual == "<module>" else (
                f"{current_qual}.<locals>.<lambda>" if is_func else f"{current_qual}.<lambda>"
            )
            is_func = True
        elif isinstance(node, ast.ClassDef):
            current_qual = node.name if current_qual == "<module>" else (
                f"{current_qual}.<locals>.{node.name}" if is_func else f"{current_qual}.{node.name}"
            )
            is_func = False
        elif isinstance(node, ast.Compare):
            for op in node.ops:
                if type(op) in CMP_OPS:
                    raw_sites.append((current_qual, CMP_OPS[type(op)]))
        elif isinstance(node, ast.BoolOp):
            if type(node.op) in BOOL_OPS:
                raw_sites.append((current_qual, BOOL_OPS[type(node.op)]))
        elif isinstance(node, ast.BinOp):
            if type(node.op) in ARITH_OPS:
                raw_sites.append((current_qual, ARITH_OPS[type(node.op)]))
        elif isinstance(node, ast.AugAssign):
            if type(node.op) in AUG_OPS:
                raw_sites.append((current_qual, AUG_OPS[type(node.op)]))
        elif isinstance(node, ast.UnaryOp):
            if type(node.op) in UNARY_OPS:
                raw_sites.append((current_qual, UNARY_OPS[type(node.op)]))
        elif isinstance(node, (ast.Constant, ast.MatchSingleton)):
            if type(node.value) is bool:
                raw_sites.append((current_qual, "const_true" if node.value else "const_false"))
        elif isinstance(node, ast.Return):
            if node.value is not None:
                raw_sites.append((current_qual, "return_value"))

    counts: dict[tuple[str, str], int] = defaultdict(int)
    out: list[str] = []
    for qname, op in raw_sites:
        idx = counts[(qname, op)]
        counts[(qname, op)] += 1
        out.append(hashlib.sha1(f"{qname}|{op}|{idx}".encode("utf-8")).hexdigest())
    return out
