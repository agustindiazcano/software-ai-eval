"""Set-based reachable product, derived from the trace contract."""
from collections import deque


class Workflow:
    def __init__(self, spec):
        self.outcomes = spec["outcomes"]
        self.edges = spec["edges"]
        self.silent = {i: [] for i in range(len(self.outcomes))}
        self.outgoing = set()
        for a, label, b in self.edges:
            self.outgoing.add(a)
            if label is None:
                self.silent[a].append(b)
        self.cyclic = set()
        for start in self.silent:
            todo = list(self.silent[start])
            seen = set()
            while todo:
                node = todo.pop()
                if node == start:
                    self.cyclic.add(start)
                    break
                if node not in seen:
                    seen.add(node)
                    todo.extend(self.silent[node])
        self.start = self.close(spec["initial"])

    def close(self, states):
        reached = set(states)
        todo = list(states)
        while todo:
            for node in self.silent[todo.pop()]:
                if node not in reached:
                    reached.add(node)
                    todo.append(node)
        return frozenset(reached)

    def move(self, states, symbol):
        return self.close({b for a, label, b in self.edges if a in states and label == symbol})

    def observe(self, states):
        result = {"reachable"} if states else set()
        for node in states:
            if self.outcomes[node] is not None:
                result.add(self.outcomes[node])
            elif node not in self.outgoing:
                result.add("deadlock")
        if self.cyclic & states:
            result.add("diverge")
        return sorted(result)


def compare(case):
    alphabet = sorted(case["alphabet"])
    def determinize(spec):
        w = Workflow(spec)
        states, ids, table, observed = [w.start], {w.start: 0}, [], []
        for state in states:
            row = []
            observed.append(w.observe(state))
            for symbol in alphabet:
                nxt = w.move(state, symbol)
                if nxt not in ids:
                    ids[nxt] = len(states)
                    states.append(nxt)
                row.append(ids[nxt])
            table.append(row)
        return table, observed
    lt, lo = determinize(case["left"])
    rt, ro = determinize(case["right"])
    queue, seen = deque([(0, 0, [])]), {(0, 0)}
    while queue:
        a, b, path = queue.popleft()
        if lo[a] != ro[b]:
            return {"equivalent": False, "trace": path, "left": lo[a], "right": ro[b]}
        for i, symbol in enumerate(alphabet):
            key = lt[a][i], rt[b][i]
            if key not in seen:
                seen.add(key)
                queue.append((*key, path+[symbol]))
    return {"equivalent": True, "trace": None, "left": None, "right": None}
