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
    left, right = Workflow(case["left"]), Workflow(case["right"])
    symbols = sorted(case["alphabet"])
    start = (left.start, right.start)
    states, ids, table, reverse, observations = [start], {start: 0}, [], [[]], []
    for index, (a, b) in enumerate(states):
        observations.append((left.observe(a), right.observe(b)))
        row = []
        for symbol in symbols:
            pair = (left.move(a, symbol), right.move(b, symbol))
            if pair not in ids:
                ids[pair] = len(states)
                states.append(pair)
                reverse.append([])
            dest = ids[pair]
            row.append(dest)
            reverse[dest].append(index)
        table.append(row)
    distance = {}
    queue = deque()
    for i, (a, b) in enumerate(observations):
        if a != b:
            distance[i] = 0
            queue.append(i)
    while queue:
        for predecessor in reverse[queue.popleft()]:
            if predecessor not in distance:
                # All children at the current distance have already entered the queue.
                distance[predecessor] = min(distance[k] for k in table[predecessor] if k in distance)+1
                queue.append(predecessor)
    if 0 not in distance:
        return {"equivalent": True, "trace": None, "left": None, "right": None}
    node, path = 0, []
    while distance[node]:
        for symbol, dest in zip(symbols, table[node]):
            if distance.get(dest) == distance[node]-1:
                path.append(symbol)
                node = dest
                break
    a, b = observations[node]
    return {"equivalent": False, "trace": path, "left": a, "right": b}
