"""Step 4b: exhaustive single-fault injection, judged exactly with Statevector.

Fault model (roadmap step 4b), one fault at a time:
  * X, Y or Z on each qubit right after preparation and after each single-qubit gate;
  * each of the 15 non-identity two-qubit Paulis right after each two-qubit gate
    (CNOT in the design, CZ once compiled for hardware);
  * a bit flip on each measurement outcome.
A fault is harmless if every shot is rejected, or if the accepted shots decode to exactly
the ideal distribution. Otherwise it is undetected: the code let a wrong answer through.
"""

import itertools
from dataclasses import dataclass

import numpy as np
from qiskit import QuantumCircuit
from qiskit.circuit import Gate
from qiskit.quantum_info import Operator, Pauli, Statevector

from stab422.decode import flip_clbit
from stab422.family import FAMILY_BY_ID, logical
from stab422.hardware import Compiled
from stab422.metrics import ideal_distribution, post_select, tvd

TOL = 1e-9
FAULT_MODEL = (
    "one fault at a time: X/Y/Z on each qubit after preparation and after each 1q gate; "
    "each of the 15 non-identity 2q Paulis after each 2q gate; a bit flip on each measured bit. "
    "Harmless if every shot is rejected or the accepted shots decode exactly to the ideal."
)


@dataclass(frozen=True)
class FaultResult:
    where: str  # "prep", the gate the fault follows (e.g. "cx"), or "measure"
    step: int | None  # index of that gate in the circuit; None for prep and measure
    qubits: tuple[int, ...]  # qubit labels (device qubits when compiled); the clbit for "measure"
    pauli: str  # one letter per entry of `qubits`, or "flip"
    acceptance: float
    tvd: float | None  # None when every shot is rejected

    @property
    def undetected(self) -> bool:
        return self.tvd is not None and self.tvd > TOL

    def __str__(self) -> str:
        if self.where == "measure":
            return f"flip of clbit {self.qubits[0]}"
        at = "after preparation" if self.where == "prep" else f"after {self.where} #{self.step}"
        return f"{self.pauli} on {','.join(f'q{q}' for q in self.qubits)} {at}"


def inject_all(
    qc: QuantumCircuit,
    ideal: dict[str, float],
    measured: list[int] | None = None,
    labels: list[int] | None = None,
) -> list[FaultResult]:
    """Every fault of the model in the measurement-free circuit `qc`, each judged exactly.

    measured[i] is the qubit read into clbit i (default: qubit i); labels[q] names qubit q
    in the results (default: q). Raises if the fault-free run does not decode to `ideal`
    with acceptance 1, which would mean the harness, not the circuit, is wrong.
    """
    n = qc.num_qubits
    measured = list(range(n)) if measured is None else list(measured)
    labels = list(range(n)) if labels is None else list(labels)
    gates = []
    for inst in qc.data:
        qargs = [qc.find_bit(q).index for q in inst.qubits]
        if not isinstance(inst.operation, Gate) or len(qargs) not in (1, 2):
            raise ValueError(f"{qc.name}: unsupported {inst.operation.name!r}; pass a measurement-free circuit")
        gates.append((inst.operation, qargs))

    # states[k]: state after the first k gates. rest[k]: the gates from k on, as one operator.
    # A fault after gate k-1 is then one Pauli on states[k] followed by rest[k].
    states = [Statevector.from_int(0, 2**n)]
    for op, qargs in gates:
        states.append(states[-1].evolve(op, qargs))
    identity = Operator(np.eye(2**n))
    rest = [identity] * (len(gates) + 1)
    for k in range(len(gates) - 1, -1, -1):
        op, qargs = gates[k]
        rest[k] = identity.compose(op, qargs=qargs).compose(rest[k + 1])

    def judge(probs: dict[str, float]) -> tuple[float, float | None]:
        decoded, acceptance = post_select(probs)
        return acceptance, (tvd(decoded, ideal) if decoded else None)

    fault_free = states[-1].probabilities_dict(qargs=measured)
    acceptance, distance = judge(fault_free)
    if distance is None or distance > TOL or abs(acceptance - 1) > TOL:
        raise ValueError(f"{qc.name}: fault-free run is not ideal (acceptance {acceptance}, TVD {distance})")

    results = []
    sites = [("prep", None, [q], 0) for q in range(n)]
    sites += [(op.name, k, qargs, k + 1) for k, (op, qargs) in enumerate(gates)]
    for where, step, qargs, s in sites:
        for letters in itertools.product("IXYZ", repeat=len(qargs)):
            if set(letters) == {"I"}:
                continue
            pauli = "".join(letters)  # pauli[i] acts on qargs[i]; Qiskit labels run the other way
            state = states[s].evolve(Pauli(pauli[::-1]), qargs).evolve(rest[s])
            acc, d = judge(state.probabilities_dict(qargs=measured))
            results.append(FaultResult(where, step, tuple(labels[q] for q in qargs), pauli, acc, d))
    for clbit in range(len(measured)):
        acc, d = judge(flip_clbit(fault_free, clbit))
        results.append(FaultResult("measure", None, (clbit,), "flip", acc, d))
    return results


def restrict_to_active(tqc: QuantumCircuit) -> tuple[QuantumCircuit, list[int], list[int]]:
    """A compiled, device-wide circuit cut down to the qubits it uses.

    Returns (measurement-free circuit, measured, physical): measured[i] is the qubit read
    into clbit i, physical[q] the device qubit behind qubit q. Barriers are dropped.
    """
    skip = {"barrier", "delay"}
    physical = sorted(
        {tqc.find_bit(q).index for inst in tqc.data if inst.operation.name not in skip for q in inst.qubits}
    )
    index = {p: i for i, p in enumerate(physical)}
    out = QuantumCircuit(len(physical), name=tqc.name, metadata=dict(tqc.metadata or {}))
    reads: dict[int, int] = {}
    for inst in tqc.data:
        name = inst.operation.name
        if name in skip:
            continue
        qargs = [index[tqc.find_bit(q).index] for q in inst.qubits]
        if name == "measure":
            reads[tqc.find_bit(inst.clbits[0]).index] = qargs[0]
        elif set(qargs) & set(reads.values()):
            raise ValueError(f"{tqc.name}: gate after a measurement")
        else:
            out.append(inst.operation, qargs)
    return out, [reads[c] for c in range(len(reads))], physical


def ideal_of(qc: QuantumCircuit) -> dict[str, float]:
    """Ideal distribution of the family member a circuit belongs to (from its metadata)."""
    return ideal_distribution(logical(FAMILY_BY_ID[qc.metadata["member"]]))


def check_compiled(compiled: Compiled) -> list[FaultResult]:
    """Every fault of the model in a hardware-compiled encoded circuit, on its active qubits."""
    qc, measured, physical = restrict_to_active(compiled.circuit)
    return inject_all(qc, ideal_of(compiled.circuit), measured, physical)


def negative_control() -> QuantumCircuit:
    """NOT fault tolerant, on purpose: the harness must catch it. Never run it as an encoder.

    Cat state by fan-out from paper qubit 1 (CX 1->2, 1->3, 1->4), then the same 1-4 ancilla
    check as Fig. 2 (4->A, then 1->A). An X on qubit 1 after CX 1->3, or on qubits 1 and 4
    after CX 1->4, leaves X1X4 = logical X1X2 on the data while the ancilla, flipped twice,
    reads 0. Under the model above exactly 8 faults are undetected (roadmap step 4b).
    """
    qc = QuantumCircuit(5, name="fanout_control", metadata={"member": "00", "role": "control"})
    qc.h(0)  # paper 1
    qc.cx(0, 1)  # 1 -> 2
    qc.cx(0, 2)  # 1 -> 3
    qc.cx(0, 3)  # 1 -> 4
    qc.cx(3, 4)  # 4 -> A
    qc.cx(0, 4)  # 1 -> A
    return qc
