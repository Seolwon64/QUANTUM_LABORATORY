"""Circuit builders.

Every builder returns a circuit WITHOUT measurements, so the same object can be
fed to Statevector checks and (later) fault injection. Call `with_measurement`
as the last step before sampling.
"""

from qiskit import ClassicalRegister, QuantumCircuit

DATA = (0, 1, 2, 3)  # paper qubits 1..4
ANCILLA = 4  # paper qubit A


def encode_00_paper() -> QuantumCircuit:
    """Logical |00> exactly as in Fig. 2 of the paper.

    The cat state |0000>+|1111> is grown from paper qubit 2 outwards, then paper
    qubits 1 and 4 are copied onto the ancilla. Ancilla = 1 means qubits 1 and 4
    disagree, i.e. a single fault spread into two bit flips -> discard the shot.

    Needs the 5-cycle 1-2-3-4-A-1, so it cannot run on heavy-hex hardware
    without SWAPs.
    """
    qc = QuantumCircuit(5, name="enc00_paper")
    qc.h(1)  # paper 2
    qc.cx(1, 2)  # 2 -> 3
    qc.cx(1, 0)  # 2 -> 1
    qc.cx(2, 3)  # 3 -> 4
    qc.cx(3, 4)  # 4 -> A
    qc.cx(0, 4)  # 1 -> A
    return qc


def encode_00_fork() -> QuantumCircuit:
    """Logical |00> for heavy-hex hardware (deviation from the paper).

    Physical shape:   L - C - R
                          |
                          A - F        (C has three neighbours)

    Labels: L = paper 1 (idx 0), C = paper 2 (idx 1), R = paper 3 (idx 2),
            F = paper 4 (idx 3), A = ancilla (idx 4).

    The ancilla first relays C's value to F, then C uncomputes it. Ancilla = 1
    means C and F disagree -> discard the shot. Exhaustively checked: every
    single fault is either discarded or leaves at most one detectable error.
    """
    qc = QuantumCircuit(5, name="enc00_fork")
    qc.h(0)  # L
    qc.cx(0, 1)  # L -> C
    qc.cx(1, 4)  # C -> A   (A copies C)
    qc.cx(1, 2)  # C -> R
    qc.cx(4, 3)  # A -> F   (A relays to F)
    qc.cx(1, 4)  # C -> A   (uncompute A; checks C == F)
    return qc


def encode_0p() -> QuantumCircuit:
    """Logical |0+> = Bell pairs on paper qubits (1,2) and (3,4). Four qubits, no ancilla.

    Paper, Sec. III: fault tolerant as it stands, because an error on one qubit of a
    Bell pair is equivalent to an error on the other.
    """
    qc = QuantumCircuit(4, name="enc0p")
    qc.h(0)  # paper 1
    qc.cx(0, 1)  # 1 -> 2
    qc.h(2)  # paper 3
    qc.cx(2, 3)  # 3 -> 4
    return qc


def encode_bell() -> QuantumCircuit:
    """Logical Bell (|00>+|11>)/sqrt(2) = Bell pairs on paper qubits (2,3) and (1,4). Four qubits.

    The paper builds the (1,4) pair through the ancilla because 1 and 4 are not neighbours
    on its ring. On heavy-hex the two pairs are placed directly, so no SWAP is needed.
    """
    qc = QuantumCircuit(4, name="encbell")
    qc.h(1)  # paper 2
    qc.cx(1, 2)  # 2 -> 3
    qc.h(0)  # paper 1
    qc.cx(0, 3)  # 1 -> 4
    return qc


def bare_00() -> QuantumCircuit:
    """Unencoded reference for logical |00>: two qubits, no gates.

    Qubit index 0 = logical qubit 1, index 1 = logical qubit 2.
    Also serves as the logical circuit for computing the ideal distribution.
    """
    return QuantumCircuit(2, name="bare00")


def bare_0p() -> QuantumCircuit:
    """Unencoded |0+>: logical qubit 1 stays |0>, logical qubit 2 (index 1) gets H."""
    qc = QuantumCircuit(2, name="bare0p")
    qc.h(1)
    return qc


def bare_bell() -> QuantumCircuit:
    """Unencoded Bell state (|00>+|11>)/sqrt(2)."""
    qc = QuantumCircuit(2, name="barebell")
    qc.h(0)
    qc.cx(0, 1)
    return qc


def with_measurement(qc: QuantumCircuit) -> QuantumCircuit:
    """Measure every qubit i into clbit i of a single register named 'c'.

    One register for all bits keeps each shot's data and ancilla bits together,
    which post-selection needs.
    """
    out = qc.copy()
    creg = ClassicalRegister(qc.num_qubits, "c")
    out.add_register(creg)
    out.barrier()
    out.measure(range(qc.num_qubits), creg)
    return out


def interaction_edges(qc: QuantumCircuit) -> set[frozenset[int]]:
    """Pairs of qubit indices that share a two-qubit gate.

    This is the connectivity the hardware must provide without SWAPs.
    """
    edges = set()
    for inst in qc.data:
        if inst.operation.num_qubits == 2:
            a, b = (qc.find_bit(q).index for q in inst.qubits)
            edges.add(frozenset((a, b)))
    return edges
