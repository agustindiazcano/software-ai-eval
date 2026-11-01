"""Budget guard: measured spend per entry and per provider group, checked before every trial.

Vertex entries share one group so Vertex credits are one budget; Meta Muse and every other
provider are separate groups. A trial is allowed only if the spend so far plus the estimated
cost of the next trial stays within the cap.
"""

from __future__ import annotations


def group_of(provider: str) -> str:
    return "vertex" if provider.startswith("vertex_") else provider


class BudgetGuard:
    def __init__(self, entry_caps: dict | None = None, provider_caps: dict | None = None, groups: dict | None = None):
        self.entry_caps = dict(entry_caps or {})
        self.provider_caps = dict(provider_caps or {})
        self.groups = dict(groups or {})
        self.entry_spent: dict = {}
        self.group_spent: dict = {}

    def add(self, name: str, cost) -> None:
        if cost is None:
            return
        self.entry_spent[name] = self.entry_spent.get(name, 0.0) + cost
        g = self.groups.get(name)
        if g is not None:
            self.group_spent[g] = self.group_spent.get(g, 0.0) + cost

    def blocked_by(self, name: str, estimate: float) -> str | None:
        """Returns None if the trial fits, else which budget would be exceeded ('entry' or the group name)."""
        eps = 1e-12
        cap = self.entry_caps.get(name)
        if cap is not None and self.entry_spent.get(name, 0.0) + estimate > cap + eps:
            return "entry"
        g = self.groups.get(name)
        gcap = self.provider_caps.get(g)
        if gcap is not None and self.group_spent.get(g, 0.0) + estimate > gcap + eps:
            return g
        return None

    def allow(self, name: str, estimate: float) -> bool:
        return self.blocked_by(name, estimate) is None

    def remaining(self, name: str) -> float | None:
        cap = self.entry_caps.get(name)
        return None if cap is None else cap - self.entry_spent.get(name, 0.0)
