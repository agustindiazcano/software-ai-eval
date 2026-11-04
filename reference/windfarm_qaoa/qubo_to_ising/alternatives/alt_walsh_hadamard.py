def to_ising(h, J, lam, K):
    # Build the energy of every bitstring, then take the Walsh-Hadamard transform:
    # the coefficient of the Z-string on the qubit set S is the mean of E(s) * prod_{q in S} (1 - 2 x_q).
    n = len(h)
    size = 1 << n
    energy = []
    for s in range(size):
        x = [(s >> q) & 1 for q in range(n)]
        e = sum(h[i] * x[i] for i in range(n))
        e += sum(J[i][j] * x[i] * x[j] for i in range(n) for j in range(i + 1, n))
        e += lam * (sum(x) - K) ** 2
        energy.append(e)
    terms = []
    offset = 0.0
    for mask in range(size):
        total = 0.0
        for s in range(size):
            sign = -1 if bin(s & mask).count("1") % 2 else 1
            total += sign * energy[s]
        c = total / size
        if mask == 0:
            offset = c
        elif abs(c) >= 1e-10:
            terms.append({"pauli": "".join("Z" if (mask >> q) & 1 else "I" for q in range(n - 1, -1, -1)), "coeff": c})
    return {"offset": offset, "terms": terms}
