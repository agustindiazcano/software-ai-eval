import ast
import hashlib
from collections import defaultdict
from typing import Callable

CMP_OPS: dict[type[ast.cmpop], str] = {
    ast.Eq: "cmp_eq",
    ast.NotEq: "cmp_noteq",
    ast.Lt: "cmp_lt",
    ast.LtE: "cmp_lte",
    ast.Gt: "cmp_gt",
    ast.GtE: "cmp_gte",
    ast.Is: "cmp_is",
    ast.IsNot: "cmp_isnot",
    ast.In: "cmp_in",
    ast.NotIn: "cmp_notin",
}

BOOL_OPS: dict[type[ast.boolop], str] = {
    ast.And: "bool_and",
    ast.Or: "bool_or",
}

ARITH_OPS: dict[type[ast.operator], str] = {
    ast.Add: "arith_add",
    ast.Sub: "arith_sub",
    ast.Mult: "arith_mult",
    ast.Div: "arith_div",
    ast.FloorDiv: "arith_floordiv",
    ast.Mod: "arith_mod",
    ast.Pow: "arith_pow",
}

AUG_OPS: dict[type[ast.operator], str] = {
    ast.Add: "aug_add",
    ast.Sub: "aug_sub",
    ast.Mult: "aug_mult",
    ast.Div: "aug_div",
    ast.FloorDiv: "aug_floordiv",
    ast.Mod: "aug_mod",
    ast.Pow: "aug_pow",
}

UNARY_OPS: dict[type[ast.unaryop], str] = {
    ast.Not: "unary_not",
    ast.USub: "unary_neg",
}

EXTRACTOR_TABLE: dict[type[ast.AST], Callable[[ast.AST], list[str]]] = {
    ast.Compare: lambda n: [CMP_OPS[type(op)] for op in n.ops if type(op) in CMP_OPS],  # type: ignore[attr-defined]
    ast.BoolOp: lambda n: [BOOL_OPS[type(n.op)]] if type(n.op) in BOOL_OPS else [],  # type: ignore[attr-defined]
    ast.BinOp: lambda n: [ARITH_OPS[type(n.op)]] if type(n.op) in ARITH_OPS else [],  # type: ignore[attr-defined]
    ast.AugAssign: lambda n: [AUG_OPS[type(n.op)]] if type(n.op) in AUG_OPS else [],  # type: ignore[attr-defined]
    ast.UnaryOp: lambda n: [UNARY_OPS[type(n.op)]] if type(n.op) in UNARY_OPS else [],  # type: ignore[attr-defined]
    ast.Constant: lambda n: ["const_true" if n.value else "const_false"] if type(n.value) is bool else [],  # type: ignore[attr-defined]
    ast.MatchSingleton: lambda n: ["const_true" if n.value else "const_false"] if type(n.value) is bool else [],  # type: ignore[attr-defined]
    ast.Return: lambda n: ["return_value"] if n.value is not None else [],  # type: ignore[attr-defined]
}


def _make_qual(parent: str, is_func: bool, name: str) -> str:
    if parent == "<module>":
        return name
    return f"{parent}.<locals>.{name}" if is_func else f"{parent}.{name}"


def enumerate_mutants(source: str) -> list[str]:
    tree = ast.parse(source)

    annotated_nodes: list[tuple[ast.AST, str]] = []
    stack: list[tuple[ast.AST, str, bool]] = [(tree, "<module>", False)]

    while stack:
        curr, qname, is_func = stack.pop()
        annotated_nodes.append((curr, qname))

        children: list[tuple[ast.AST, str, bool]] = []
        if isinstance(curr, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in curr.decorator_list:
                children.append((dec, qname, is_func))
            for arg in curr.args.posonlyargs + curr.args.args + curr.args.kwonlyargs:
                if arg.annotation:
                    children.append((arg.annotation, qname, is_func))
            if curr.args.vararg and curr.args.vararg.annotation:
                children.append((curr.args.vararg.annotation, qname, is_func))
            if curr.args.kwarg and curr.args.kwarg.annotation:
                children.append((curr.args.kwarg.annotation, qname, is_func))
            for d in curr.args.defaults + curr.args.kw_defaults:
                if d is not None:
                    children.append((d, qname, is_func))
            if curr.returns:
                children.append((curr.returns, qname, is_func))
            sub_q = _make_qual(qname, is_func, curr.name)
            for stmt in curr.body:
                children.append((stmt, sub_q, True))

        elif isinstance(curr, ast.Lambda):
            for d in curr.args.defaults + curr.args.kw_defaults:
                if d is not None:
                    children.append((d, qname, is_func))
            sub_q = _make_qual(qname, is_func, "<lambda>")
            children.append((curr.body, sub_q, True))

        elif isinstance(curr, ast.ClassDef):
            for dec in curr.decorator_list:
                children.append((dec, qname, is_func))
            for base in curr.bases:
                children.append((base, qname, is_func))
            for kw in curr.keywords:
                children.append((kw.value, qname, is_func))
            sub_q = _make_qual(qname, is_func, curr.name)
            for stmt in curr.body:
                children.append((stmt, sub_q, False))

        else:
            for ch in ast.iter_child_nodes(curr):
                children.append((ch, qname, is_func))

        for item in reversed(children):
            stack.append(item)

    records: list[tuple[int, int, int, str, str]] = []
    seq = 0
    for node, qname in annotated_nodes:
        extractor = EXTRACTOR_TABLE.get(type(node))
        if extractor is not None:
            for op_name in extractor(node):
                records.append((node.lineno, node.col_offset, seq, qname, op_name))
                seq += 1

    records.sort(key=lambda r: (r[0], r[1], r[2]))

    counters: dict[tuple[str, str], int] = defaultdict(int)
    out: list[str] = []
    for _, _, _, qname, op_name in records:
        ord_val = counters[(qname, op_name)]
        counters[(qname, op_name)] += 1
        out.append(hashlib.sha1(f"{qname}|{op_name}|{ord_val}".encode("utf-8")).hexdigest())

    return out
