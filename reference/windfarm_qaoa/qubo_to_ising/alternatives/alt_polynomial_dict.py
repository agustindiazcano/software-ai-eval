from collections import defaultdict


def to_ising(h, J, lam, K):
    n = len(h)
    # Polynomial in the binary variables, keyed by the frozenset of variables in each monomial.
    poly = defaultdict(float)
    poly[frozenset()] += lam * K * K
    for i in range(n):
        poly[frozenset([i])] += h[i] + lam * (1 - 2 * K)
        for j in range(i + 1, n):
            poly[frozenset([i, j])] += J[i][j] + 2 * lam
    # A monomial prod_{i in S} x_i is prod_{i in S} (1 - Z_i)/2: expand over the subsets of S.
    spin = defaultdict(float)
    for monomial, c in poly.items():
        members = sorted(monomial)
        for mask in range(1 << len(members)):
            chosen = frozenset(members[b] for b in range(len(members)) if (mask >> b) & 1)
            spin[chosen] += c * (-1) ** len(chosen) / 2 ** len(members)
    offset = spin.pop(frozenset(), 0.0)
    terms = []
    for qubits, c in spin.items():
        if abs(c) >= 1e-10:
            terms.append({"pauli": "".join("Z" if q in qubits else "I" for q in range(n - 1, -1, -1)), "coeff": c})
    return {"offset": offset, "terms": terms}
