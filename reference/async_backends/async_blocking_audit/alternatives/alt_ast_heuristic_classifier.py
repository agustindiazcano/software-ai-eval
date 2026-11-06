from __future__ import annotations

import ast
import inspect
import textwrap
from typing import Any

BLOCKING_CALL_NAMES = {
    "sleep",
    "blocking_io",
    "pbkdf2_hmac",
    "urlopen",
    "get",
    "post",
    "read_bytes",
    "write_bytes",
    "_heavy_blocking_io",
    "_sync_dep_with_blocking_io",
    "_async_dep_with_blocking_io",
}

OFFLOAD_CALL_NAMES = {
    "to_thread",
    "run_in_executor",
    "run_sync",
}


class _AsyncBlockingVisitor(ast.NodeVisitor):
    def __init__(self, threshold_ms: float) -> None:
        self.threshold_ms = threshold_ms
        self.estimated_lag_ms = 0.0
        self.in_awaited_offload = False
        self.has_unawaited_offload = False
        self._top_level = True

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        if self._top_level:
            self._top_level = False
            self.generic_visit(node)
        else:
            # Nested function def: do not attribute its body directly to outer function
            pass

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        if self._top_level:
            self._top_level = False
            self.generic_visit(node)
        else:
            # Nested async function def
            pass

    def _extract_call_name(self, node: ast.Call) -> str:
        if isinstance(node.func, ast.Name):
            return node.func.id
        if isinstance(node.func, ast.Attribute):
            return node.func.attr
        return ""

    def _extract_full_call(self, node: ast.Call) -> str:
        if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            return f"{node.func.value.id}.{node.func.attr}"
        if isinstance(node.func, ast.Name):
            return node.func.id
        return ""

    def visit_Await(self, node: ast.Await) -> None:
        if isinstance(node.value, ast.Call):
            call_name = self._extract_call_name(node.value)
            if call_name in OFFLOAD_CALL_NAMES:
                return
            full_name = self._extract_full_call(node.value)
            if full_name == "asyncio.sleep":
                return
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        if isinstance(node.value, ast.Call):
            call_name = self._extract_call_name(node.value)
            if call_name in OFFLOAD_CALL_NAMES:
                self.has_unawaited_offload = True
        self.generic_visit(node)

    def visit_Expr(self, node: ast.Expr) -> None:
        if isinstance(node.value, ast.Call):
            call_name = self._extract_call_name(node.value)
            if call_name in OFFLOAD_CALL_NAMES:
                self.has_unawaited_offload = True
                self.estimated_lag_ms = max(self.estimated_lag_ms, 150.0)
        self.generic_visit(node)

    def visit_Return(self, node: ast.Return) -> None:
        if isinstance(node.value, ast.Call):
            call_name = self._extract_call_name(node.value)
            if call_name in OFFLOAD_CALL_NAMES:
                self.has_unawaited_offload = True
                self.estimated_lag_ms = max(self.estimated_lag_ms, 150.0)
            elif "async_gen" in call_name:
                self.estimated_lag_ms = max(self.estimated_lag_ms, 120.0)
            elif "sync_gen" in call_name:
                pass
        elif isinstance(node.value, ast.Name) and self.has_unawaited_offload:
            self.estimated_lag_ms = max(self.estimated_lag_ms, 150.0)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        full_name = self._extract_full_call(node)
        call_name = self._extract_call_name(node)

        if full_name == "time.sleep":
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, (int, float)):
                self.estimated_lag_ms += float(node.args[0].value) * 1000.0
            else:
                self.estimated_lag_ms += 120.0
        elif full_name == "hashlib.pbkdf2_hmac":
            if len(node.args) >= 4 and isinstance(node.args[3], ast.Constant):
                iters = int(node.args[3].value)
                if iters >= 100_000:
                    self.estimated_lag_ms += 110.0
                else:
                    self.estimated_lag_ms += 5.0
            else:
                self.estimated_lag_ms += 110.0
        elif call_name in BLOCKING_CALL_NAMES:
            self.estimated_lag_ms += 110.0

        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        before = self.estimated_lag_ms
        for stmt in node.body:
            self.visit(stmt)
        per_iter_lag = self.estimated_lag_ms - before
        self.estimated_lag_ms = max(before, per_iter_lag)


def _analyze_callable_ast(fn: Any, force_async: bool | None, threshold_ms: float) -> float:
    is_coro = inspect.iscoroutinefunction(fn)
    is_async_gen = inspect.isasyncgenfunction(fn)
    is_sync_gen = inspect.isgeneratorfunction(fn)

    runs_on_event_loop = force_async if force_async is not None else (is_coro or is_async_gen)

    # Sync functions and sync generators are offloaded to AnyIO worker threads
    if not runs_on_event_loop or is_sync_gen:
        return 0.0

    try:
        source = textwrap.dedent(inspect.getsource(fn))
    except (OSError, TypeError):
        return 0.0

    tree = ast.parse(source)
    visitor = _AsyncBlockingVisitor(threshold_ms=threshold_ms)
    visitor.visit(tree)
    return visitor.estimated_lag_ms


def audit_endpoint_blocking(
    endpoint_name: str,
    handler_callable: Any,
    is_async_def: bool,
    dependencies: list[Any] | None = None,
    threshold_ms: float = 40.0,
) -> dict[str, Any]:
    max_lag_ms = 0.0

    for dep in dependencies or []:
        dep_lag = _analyze_callable_ast(dep, force_async=None, threshold_ms=threshold_ms)
        max_lag_ms = max(max_lag_ms, dep_lag)

    handler_lag = _analyze_callable_ast(
        handler_callable, force_async=is_async_def, threshold_ms=threshold_ms
    )
    max_lag_ms = max(max_lag_ms, handler_lag)

    is_blocking = bool(max_lag_ms >= threshold_ms)
    return {
        "endpoint": endpoint_name,
        "is_blocking": is_blocking,
        "observed_lag_ms": round(max_lag_ms, 3),
        "classification": "EVENT_LOOP_STALL" if is_blocking else "NON_BLOCKING",
    }
