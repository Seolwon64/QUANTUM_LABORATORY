"""Step 6 readout check: qubits prepared in |0> and in |1> and read, both circuits in one job.

Why: in the first ibm_marrakesh full run, device qubit 55 read |1> as 0 in about 8% of shots while
its reported calibration said 0.2%, which inflated P_u of every bare circuit that put it in |1>.
A check of only the placed qubits, re-placing after each exclusion, did not converge in 3 rounds.
So every qubit is measured at once and placement uses the measured numbers (roadmap, step 6).

Rule: one circuit with all qubits in |0>, one with all in |1>, 10,000 shots each, one job. A qubit
is excluded if the lower end of the 95% Wilson interval of either error, P(1|0) or P(0|1), is above
2%. The readout term of the placement cost becomes the measured (P(1|0) + P(0|1)) / 2, the same
definition as the reported readout error it replaces.

The same pair of circuits, on the qubits a run uses, goes into the run's job as a readout monitor.
"""

import math
from dataclasses import dataclass

from qiskit import ClassicalRegister, QuantumCircuit

from stab422.decode import clbit_value

THRESHOLD = 0.02
SHOTS = 10_000
Z95 = 1.959963984540054  # two-sided 95%


def prepared_circuit(num_device_qubits: int, qubits: list[int], value: int, role: str) -> QuantumCircuit:
    """Prepare each listed device qubit in |value> and measure qubits[i] into clbit i of register 'c'.
    Native gates on device indices only, so it runs on the backend without transpiling."""
    qc = QuantumCircuit(num_device_qubits, name=f"{role}_{value}",
                        metadata={"role": role, "prepared": value, "qubits": list(qubits)})
    creg = ClassicalRegister(len(qubits), "c")
    qc.add_register(creg)
    if value:
        for q in qubits:
            qc.x(q)
    for i, q in enumerate(qubits):
        qc.measure(q, creg[i])
    return qc


def measurable_qubits(backend) -> list[int]:
    """Device qubits that support both X and measure, i.e. that a check circuit may use."""
    target = backend.target
    return [q for q in range(backend.num_qubits)
            if target.instruction_supported("x", (q,)) and target.instruction_supported("measure", (q,))]


def wilson_interval(errors: int, shots: int, z: float = Z95) -> tuple[float, float]:
    """95% Wilson score interval of a binomial proportion errors / shots."""
    p = errors / shots
    denom = 1 + z * z / shots
    centre = (p + z * z / (2 * shots)) / denom
    half = z * math.sqrt(p * (1 - p) / shots + z * z / (4 * shots * shots)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


@dataclass(frozen=True)
class QubitReadout:
    p01: float  # P(read 1 | prepared 0)
    p10: float  # P(read 0 | prepared 1)
    p01_ci: tuple[float, float]
    p10_ci: tuple[float, float]

    @property
    def error(self) -> float:
        """Mean of both directions: the definition of the backend's reported readout error."""
        return (self.p01 + self.p10) / 2

    def fails(self, threshold: float = THRESHOLD) -> bool:
        return self.p01_ci[0] > threshold or self.p10_ci[0] > threshold


def _wrong_reads(counts: dict[str, int], n_qubits: int, value: int) -> tuple[list[int], int]:
    shots = sum(counts.values())
    wrong = [0] * n_qubits
    for bits, n in counts.items():
        for i in range(n_qubits):
            if clbit_value(bits, i) != value:
                wrong[i] += n
    return wrong, shots


def readout_from_counts(counts0: dict[str, int], counts1: dict[str, int], qubits: list[int]) -> dict[int, QubitReadout]:
    """Per-qubit readout errors from the |0> circuit's and the |1> circuit's counts."""
    w0, n0 = _wrong_reads(counts0, len(qubits), 0)
    w1, n1 = _wrong_reads(counts1, len(qubits), 1)
    return {q: QubitReadout(w0[i] / n0, w1[i] / n1, wilson_interval(w0[i], n0), wilson_interval(w1[i], n1))
            for i, q in enumerate(qubits)}


def readout_from_record(record: dict, role: str) -> dict[int, QubitReadout] | None:
    """Per-qubit readout from a saved record's pair of `role` circuits, or None if it has none."""
    pair = {r["metadata"]["prepared"]: r for r in record["results"] if (r.get("metadata") or {}).get("role") == role}
    if not pair:
        return None
    if set(pair) != {0, 1} or pair[0]["metadata"]["qubits"] != pair[1]["metadata"]["qubits"]:
        raise ValueError(f"record does not hold a matching |0>/|1> pair of {role} circuits")
    return readout_from_counts(pair[0]["counts"], pair[1]["counts"], pair[0]["metadata"]["qubits"])
