import itertools
import math

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit.library import StatePreparation, UnitaryGate


def build(n, K, p, gamma, beta, h, J):
    ones = [s for s in range(2 ** n) if sum((s >> q) & 1 for q in range(n)) == K]
    state = np.zeros(2 ** n, dtype=complex)
    state[ones] = 1 / math.sqrt(len(ones))
    qc = QuantumCircuit(n)
    qc.append(StatePreparation(state), range(n))

    # Cost layer: one diagonal unitary on all qubits, from the energy of every bitstring
    energy = np.zeros(2 ** n)
    for s in range(2 ** n):
        x = [(s >> q) & 1 for q in range(n)]
        energy[s] = sum(h[i] * x[i] for i in range(n)) + sum(J[i][j] * x[i] * x[j] for i, j in itertools.combinations(range(n), 2))

    even = [(i, i + 1) for i in range(0, n - 1, 2)]
    odd = [(i, i + 1) for i in range(1, n - 1, 2)]
    groups = [even, odd + [(n - 1, 0)]] if n % 2 == 0 else [even, odd, [(n - 1, 0)]]
    for layer in range(p):
        qc.append(UnitaryGate(np.diag(np.exp(-1j * gamma[layer] * energy))), range(n))
        c, s_ = math.cos(2 * beta[layer]), -1j * math.sin(2 * beta[layer])
        pair = np.array([[1, 0, 0, 0], [0, c, s_, 0], [0, s_, c, 0], [0, 0, 0, 1]], dtype=complex)
        for group in groups:
            for a, b in group:
                qc.append(UnitaryGate(pair), [a, b])
    return qc
