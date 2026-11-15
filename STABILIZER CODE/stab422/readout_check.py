"""Step 6 readout pre-check: prepare every placed device qubit in |1> and read it, just before a run.

Why: in the first ibm_marrakesh full run, device qubit 55 read |1> as 0 in about 8% of shots while
its reported calibration said 0.2%, which inflated P_u of every bare circuit that put it in |1>.
Reported calibration can be out of date, so the qubits are measured directly instead.

Rule (roadmap, step 6): a qubit whose measured 1->0 error is above 2% is excluded and the plan is
placed again; qubits that the new placement brings in are checked in the next round.
"""

from collections.abc import Callable
from dataclasses import dataclass

from qiskit import ClassicalRegister, QuantumCircuit

from stab422.decode import clbit_value

THRESHOLD = 0.02  # 1->0 error above which a qubit is excluded
SHOTS = 4_000  # standard error about 0.002 at a 2% error rate
MAX_ROUNDS = 3


def check_circuit(num_device_qubits: int, qubits: list[int]) -> QuantumCircuit:
    """X on each listed device qubit, then measure qubit qubits[i] into clbit i of register 'c'.
    Native gates on device indices only, so it runs on the backend without transpiling."""
    qc = QuantumCircuit(num_device_qubits, name="readout_check")
    creg = ClassicalRegister(len(qubits), "c")
    qc.add_register(creg)
    for q in qubits:
        qc.x(q)
    for i, q in enumerate(qubits):
        qc.measure(q, creg[i])
    return qc


def one_to_zero_rates(counts: dict[str, int], qubits: list[int]) -> dict[int, float]:
    """Fraction of shots in which each qubit, prepared in |1>, was read as 0."""
    total = sum(counts.values())
    return {
        q: sum(n for bits, n in counts.items() if clbit_value(bits, i) == 0) / total for i, q in enumerate(qubits)
    }


@dataclass(frozen=True)
class CheckRound:
    qubits: list[int]  # device qubits measured in this round
    rates: dict[int, float]  # 1->0 error of each
    bad: list[int]  # those above the threshold, excluded afterwards
    record: str | None  # data file holding this round's raw counts


def select_qubits(
    place: Callable[[frozenset[int]], set[int]],
    measure: Callable[[list[int]], tuple[dict[int, float], str | None]],
    exclude: frozenset[int] = frozenset(),
    threshold: float = THRESHOLD,
    max_rounds: int = MAX_ROUNDS,
) -> tuple[frozenset[int], list[CheckRound]]:
    """Exclude qubits until every qubit of the placement passes.

    place(exclude) -> device qubits the plan uses with those exclusions;
    measure(qubits) -> (1->0 error per qubit, record path). A qubit that passed once is
    not measured again. Returns the final exclusions and the rounds that were run.
    """
    exclude = frozenset(exclude)
    passed: set[int] = set()
    rounds: list[CheckRound] = []
    for _ in range(max_rounds):
        todo = sorted(place(exclude) - passed)
        if not todo:
            return exclude, rounds
        rates, record = measure(todo)
        bad = sorted(q for q in todo if rates[q] > threshold)
        rounds.append(CheckRound(todo, rates, bad, record))
        if not bad:
            return exclude, rounds
        passed |= set(todo) - set(bad)
        exclude |= set(bad)
    raise RuntimeError(f"qubits above {threshold:.0%} 1->0 error in all {max_rounds} rounds; not running")
