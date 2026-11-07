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


class _BuggyCompareVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.scope_stack: list[tuple[str, bool]] = [("<module>", False)]
        self.sites: list[tuple[int, int, int, str, str]] = []
        self._order_counter: int = 0

    def _push_scope(self, name: str, is_func: bool) -> None:
        parent_qual, parent_is_func = self.scope_stack[-1]
        if parent_qual == "<module>":
            new_qual = name
        elif parent_is_func:
            new_qual = f"{parent_qual}.<locals>.{name}"
        else:
            new_qual = f"{parent_qual}.{name}"
        self.scope_stack.append((new_qual, is_func))

    def _record_site(self, node: ast.AST, operator: str) -> None:
        self.sites.append(
            (node.lineno, node.col_offset, self._order_counter, self.scope_stack[-1][0], operator)  # type: ignore[attr-defined]
        )
        self._order_counter += 1

    def _visit_nodes(self, nodes: list[ast.AST | None]) -> None:
        for n in nodes:
            if n is not None:
                self.visit(n)

    def _visit_arguments(self, args: ast.arguments) -> None:
        for arg in args.posonlyargs + args.args + args.kwonlyargs:
            if arg.annotation is not None:
                self.visit(arg.annotation)
        if args.vararg and args.vararg.annotation is not None:
            self.visit(args.vararg.annotation)
        if args.kwarg and args.kwarg.annotation is not None:
            self.visit(args.kwarg.annotation)
        self._visit_nodes(args.defaults)
        self._visit_nodes(args.kw_defaults)

    def _handle_func_def(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self._visit_nodes(node.decorator_list)
        self._visit_arguments(node.args)
        if node.returns is not None:
            self.visit(node.returns)
        self._push_scope(node.name, is_func=True)
        self._visit_nodes(node.body)
        self.scope_stack.pop()

    visit_FunctionDef = _handle_func_def
    visit_AsyncFunctionDef = _handle_func_def

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self._visit_arguments(node.args)
        self._push_scope("<lambda>", is_func=True)
        self.visit(node.body)
        self.scope_stack.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._visit_nodes(node.decorator_list)
        self._visit_nodes(node.bases)
        for kw in node.keywords:
            self.visit(kw.value)
        self._push_scope(node.name, is_func=False)
        self._visit_nodes(node.body)
        self.scope_stack.pop()

    def visit_Compare(self, node: ast.Compare) -> None:
        # BUG: Solo toma el primer operador ignorando comparaciones encadenadas
        if node.ops:
            op_name = CMP_OPS.get(type(node.ops[0]))
            if op_name is not None:
                self._record_site(node, op_name)
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        op_name = BOOL_OPS.get(type(node.op))
        if op_name is not None:
            self._record_site(node, op_name)
        self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> None:
        op_name = ARITH_OPS.get(type(node.op))
        if op_name is not None:
            self._record_site(node, op_name)
        self.generic_visit(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        op_name = AUG_OPS.get(type(node.op))
        if op_name is not None:
            self._record_site(node, op_name)
        self.generic_visit(node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> None:
        op_name = UNARY_OPS.get(type(node.op))
        if op_name is not None:
            self._record_site(node, op_name)
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if type(node.value) is bool:
            self._record_site(node, "const_true" if node.value else "const_false")
        self.generic_visit(node)

    def visit_MatchSingleton(self, node: ast.MatchSingleton) -> None:
        if type(node.value) is bool:
            self._record_site(node, "const_true" if node.value else "const_false")
        self.generic_visit(node)

    def visit_Return(self, node: ast.Return) -> None:
        if node.value is not None:
            self._record_site(node, "return_value")
        self.generic_visit(node)


def enumerate_mutants(source: str) -> list[str]:
    tree = ast.parse(source)
    visitor = _BuggyCompareVisitor()
    visitor.visit(tree)
    sorted_sites = sorted(visitor.sites, key=lambda s: (s[0], s[1], s[2]))
    ordinals: dict[tuple[str, str], int] = defaultdict(int)
    hashes: list[str] = []
    for _, _, _, qualname, operator in sorted_sites:
        key = (qualname, operator)
        ordinal = ordinals[key]
        ordinals[key] += 1
        hashes.append(hashlib.sha1(f"{qualname}|{operator}|{ordinal}".encode("utf-8")).hexdigest())
    return hashes
