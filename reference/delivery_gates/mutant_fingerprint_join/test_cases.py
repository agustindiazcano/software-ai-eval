from __future__ import annotations

import hashlib
from typing import Any


def make_fp(qualname: str, operator: str, ast_context: str) -> str:
    ctx_hash = hashlib.sha1(ast_context.encode("utf-8")).hexdigest()
    raw = f"{qualname}|{operator}|{ctx_hash}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def build_test_fixtures() -> dict[str, dict[str, Any]]:
    fp_alpha = make_fp("Account.deposit", "cmp_lte", "if amount <= 0: raise ValueError")
    fp_beta = make_fp("Account.withdraw", "sub_to_add", "self.balance -= amount")
    fp_gamma = make_fp("Ledger.sync", "bool_flip", "return is_valid and is_synced")

    return {
        "1_empty_shards": {
            "shards": [],
            "strict": True,
        },
        "2_line_offset_and_retry_dominance": {
            "shards": [
                {
                    "worker_id": "w-01",
                    "shard_index": 0,
                    "timestamp": 1700000100.0,
                    "mutants": [
                        {
                            "fingerprint": fp_alpha,
                            "qualname": "Account.deposit",
                            "operator": "cmp_lte",
                            "lineno_in_shard": 40,
                            "ordinal_in_shard": 0,
                            "status": "killed",
                            "runtime_s": 0.45,
                            "killing_test": "tests/test_account.py::test_reject_negative_deposit",
                        },
                        {
                            "fingerprint": fp_gamma,
                            "qualname": "Ledger.sync",
                            "operator": "bool_flip",
                            "lineno_in_shard": 12,
                            "ordinal_in_shard": 1,
                            "status": "not_run",
                            "runtime_s": 0.0,
                            "killing_test": None,
                        },
                    ],
                },
                {
                    "worker_id": "w-02",
                    "shard_index": 1,
                    "timestamp": 1700000200.0,
                    "mutants": [
                        {
                            "fingerprint": fp_alpha,
                            "qualname": "Account.deposit",
                            "operator": "cmp_lte",
                            "lineno_in_shard": 52,
                            "ordinal_in_shard": 3,
                            "status": "survived",
                            "runtime_s": 0.12,
                            "killing_test": None,
                        },
                        {
                            "fingerprint": make_fp(
                                "Account.deposit", "add_to_sub", "self.balance += amount"
                            ),
                            "qualname": "Account.deposit",
                            "operator": "add_to_sub",
                            "lineno_in_shard": 40,
                            "ordinal_in_shard": 0,
                            "status": "timeout",
                            "runtime_s": 5.00,
                            "killing_test": None,
                        },
                        {
                            "fingerprint": fp_beta,
                            "qualname": "Account.withdraw",
                            "operator": "sub_to_add",
                            "lineno_in_shard": 88,
                            "ordinal_in_shard": 1,
                            "status": "survived",
                            "runtime_s": 0.30,
                            "killing_test": None,
                        },
                    ],
                },
            ],
            "strict": True,
        },
        "3_bankers_rounding_trap": {
            "shards": [
                {
                    "worker_id": "w-math",
                    "shard_index": 0,
                    "timestamp": 1700000500.0,
                    "mutants": [
                        {
                            "fingerprint": f"fp_{i:06d}",
                            "qualname": "Math.kernel",
                            "operator": "op_arith",
                            "lineno_in_shard": i,
                            "ordinal_in_shard": i,
                            "status": "killed" if i < 29 else "survived",
                            "runtime_s": 0.01,
                            "killing_test": "test_math" if i < 29 else None,
                        }
                        for i in range(32)
                    ],
                }
            ],
            "strict": True,
        },
        "4_strict_conflict_rejection": {
            "shards": [
                {
                    "worker_id": "w-1",
                    "shard_index": 0,
                    "timestamp": 100.0,
                    "mutants": [
                        {
                            "fingerprint": fp_alpha,
                            "qualname": "Account.deposit",
                            "operator": "cmp_lte",
                            "lineno_in_shard": 10,
                            "ordinal_in_shard": 0,
                            "status": "killed",
                            "runtime_s": 0.1,
                            "killing_test": "test_1",
                        }
                    ],
                },
                {
                    "worker_id": "w-2",
                    "shard_index": 1,
                    "timestamp": 200.0,
                    "mutants": [
                        {
                            "fingerprint": fp_alpha,
                            "qualname": "Account.deposit",
                            "operator": "cmp_gte",
                            "lineno_in_shard": 10,
                            "ordinal_in_shard": 0,
                            "status": "survived",
                            "runtime_s": 0.2,
                            "killing_test": None,
                        }
                    ],
                },
            ],
            "strict": True,
        },
        "5_non_strict_conflict_degrades_to_error": {
            "shards": [
                {
                    "worker_id": "w-1",
                    "shard_index": 0,
                    "timestamp": 100.0,
                    "mutants": [
                        {
                            "fingerprint": fp_alpha,
                            "qualname": "Account.deposit",
                            "operator": "cmp_lte",
                            "lineno_in_shard": 10,
                            "ordinal_in_shard": 0,
                            "status": "killed",
                            "runtime_s": 0.1,
                            "killing_test": "test_1",
                        }
                    ],
                },
                {
                    "worker_id": "w-2",
                    "shard_index": 1,
                    "timestamp": 200.0,
                    "mutants": [
                        {
                            "fingerprint": fp_alpha,
                            "qualname": "Account.withdraw",
                            "operator": "cmp_lte",
                            "lineno_in_shard": 25,
                            "ordinal_in_shard": 0,
                            "status": "survived",
                            "runtime_s": 0.05,
                            "killing_test": None,
                        }
                    ],
                },
            ],
            "strict": False,
        },
        "6_invalid_status_rejection": {
            "shards": [
                {
                    "worker_id": "w-bad",
                    "shard_index": 0,
                    "timestamp": 100.0,
                    "mutants": [
                        {
                            "fingerprint": fp_alpha,
                            "qualname": "Account.deposit",
                            "operator": "cmp_lte",
                            "lineno_in_shard": 10,
                            "ordinal_in_shard": 0,
                            "status": "flaky_skipped",
                            "runtime_s": 0.1,
                            "killing_test": None,
                        }
                    ],
                }
            ],
            "strict": True,
        },
    }
