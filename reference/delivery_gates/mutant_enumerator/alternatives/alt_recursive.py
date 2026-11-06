import ast
import hashlib
from collections import defaultdict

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


def enumerate_mutants(source: str) -> list[str]:
    tree = ast.parse(source)
    raw_sites: list[tuple[int, int, int, str, str]] = []
    counter = 0

    def emit(node: ast.AST, qualname: str, op_name: str) -> None:
        nonlocal counter
        raw_sites.append((node.lineno, node.col_offset, counter, qualname, op_name))
        counter += 1

    def child_qualname(parent_qual: str, parent_is_func: bool, name: str) -> str:
        if parent_qual == "<module>":
            return name
        if parent_is_func:
            return f"{parent_qual}.<locals>.{name}"
        return f"{parent_qual}.{name}"

    def traverse(node: ast.AST | None, qualname: str, is_func_scope: bool) -> None:
        if node is None:
            return

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                traverse(dec, qualname, is_func_scope)
            args = node.args
            for arg in args.posonlyargs + args.args + args.kwonlyargs:
                traverse(arg.annotation, qualname, is_func_scope)
            if args.vararg:
                traverse(args.vararg.annotation, qualname, is_func_scope)
            if args.kwarg:
                traverse(args.kwarg.annotation, qualname, is_func_scope)
            for d in args.defaults + args.kw_defaults:
                traverse(d, qualname, is_func_scope)
            traverse(node.returns, qualname, is_func_scope)

            inner_qual = child_qualname(qualname, is_func_scope, node.name)
            for stmt in node.body:
                traverse(stmt, inner_qual, True)
            return

        if isinstance(node, ast.Lambda):
            for d in node.args.defaults + node.args.kw_defaults:
                traverse(d, qualname, is_func_scope)
            inner_qual = child_qualname(qualname, is_func_scope, "<lambda>")
            traverse(node.body, inner_qual, True)
            return

        if isinstance(node, ast.ClassDef):
            for dec in node.decorator_list:
                traverse(dec, qualname, is_func_scope)
            for base in node.bases:
                traverse(base, qualname, is_func_scope)
            for kw in node.keywords:
                traverse(kw.value, qualname, is_func_scope)

            inner_qual = child_qualname(qualname, is_func_scope, node.name)
            for stmt in node.body:
                traverse(stmt, inner_qual, False)
            return

        if isinstance(node, ast.Compare):
            for op in node.ops:
                op_str = CMP_OPS.get(type(op))
                if op_str:
                    emit(node, qualname, op_str)
        elif isinstance(node, ast.BoolOp):
            op_str = BOOL_OPS.get(type(node.op))
            if op_str:
                emit(node, qualname, op_str)
        elif isinstance(node, ast.BinOp):
            op_str = ARITH_OPS.get(type(node.op))
            if op_str:
                emit(node, qualname, op_str)
        elif isinstance(node, ast.AugAssign):
            op_str = AUG_OPS.get(type(node.op))
            if op_str:
                emit(node, qualname, op_str)
        elif isinstance(node, ast.UnaryOp):
            op_str = UNARY_OPS.get(type(node.op))
            if op_str:
                emit(node, qualname, op_str)
        elif isinstance(node, (ast.Constant, ast.MatchSingleton)):
            if type(node.value) is bool:
                emit(node, qualname, "const_true" if node.value else "const_false")
        elif isinstance(node, ast.Return):
            if node.value is not None:
                emit(node, qualname, "return_value")

        for child in ast.iter_child_nodes(node):
            traverse(child, qualname, is_func_scope)

    traverse(tree, "<module>", False)
    raw_sites.sort(key=lambda item: (item[0], item[1], item[2]))

    ordinals: dict[tuple[str, str], int] = defaultdict(int)
    result: list[str] = []
    for _, _, _, qname, op_str in raw_sites:
        idx = ordinals[(qname, op_str)]
        ordinals[(qname, op_str)] += 1
        digest = hashlib.sha1(f"{qname}|{op_str}|{idx}".encode("utf-8")).hexdigest()
        result.append(digest)

    return result
