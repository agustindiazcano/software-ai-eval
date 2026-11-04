import math

from qiskit import QuantumCircuit
from qiskit.circuit.library import PauliEvolutionGate
from qiskit.quantum_info import SparsePauliOp


def build(n, K, p, gamma, beta, h, J):
    def pauli(qubits, letter):
        chars = ["I"] * n
        for q in qubits:
            chars[n - 1 - q] = letter  # Qiskit strings: rightmost character is qubit 0
        return "".join(chars)

    # Dicke state by explicit amplitudes
    amp = [0.0] * (2 ** n)
    ones = [s for s in range(2 ** n) if bin(s).count("1") == K]
    for s in ones:
        amp[s] = 1 / math.sqrt(len(ones))
    qc = QuantumCircuit(n)
    qc.initialize(amp, range(n))

    # H_C as a Pauli operator, built term by term from x = (1 - Z) / 2
    labels, coeffs = [], []
    for i in range(n):
        labels.append(pauli([i], "Z"))
        coeffs.append(-h[i] / 2)
    for i in range(n):
        for j in range(i + 1, n):
            c = J[i][j]
            labels += [pauli([i], "Z"), pauli([j], "Z"), pauli([i, j], "Z")]
            coeffs += [-c / 4, -c / 4, c / 4]
    cost = SparsePauliOp(labels, coeffs).simplify()

    groups = [[(i, i + 1) for i in range(0, n - 1, 2)], [(i, i + 1) for i in range(1, n - 1, 2)]]
    if n % 2 == 0:
        groups[1].append((n - 1, 0))
    else:
        groups.append([(n - 1, 0)])
    for layer in range(p):
        qc.append(PauliEvolutionGate(cost, time=gamma[layer]), range(n))
        for group in groups:
            for a, b in group:
                mixer = SparsePauliOp([pauli([a, b], "X"), pauli([a, b], "Y")], [1.0, 1.0])
                qc.append(PauliEvolutionGate(mixer, time=beta[layer]), range(n))
    return qc
