"""Step 4: the paper's circuit family (Sec. III), each member built three ways from one spec.

A member is a preparation (|00>, |0+> or the logical Bell state) followed by logical gates,
then measurement of both logical qubits. From one `Member` we build:

  encoded : transversal gates on the code (4 or 5 qubits), decoded by `stab422.decode`
  bare    : the unencoded 2-qubit circuit
  logical : 2-qubit reference, used only for Statevector ideal distributions

Logical gates and their transversal form (paper qubit k = index k-1):
  X1 = X on paper 1,3        X2 = X on paper 1,2
  H  = H on all four = H(x)H, then a logical SWAP
  S  = S on all four = CZ, then Z(x)Z

The logical reference includes the SWAP. The bare circuit does not (no extra gates on the
unencoded side): it tracks which qubit holds which logical qubit, and its outputs are
relabeled with `stab422.decode.swap_logical` when `swap_outputs` is set.
"""

from collections.abc import Callable
from dataclasses import dataclass

from qiskit import QuantumCircuit

from stab422.circuits import (
    DATA,
    bare_00,
    bare_0p,
    bare_bell,
    encode_00_fork,
    encode_0p,
    encode_bell,
)

ENCODERS = {"00": encode_00_fork, "0p": encode_0p, "bell": encode_bell}
BARE_PREPS = {"00": bare_00, "0p": bare_0p, "bell": bare_bell}
GATES = ("X1", "X2", "H", "S")


@dataclass(frozen=True)
class Member:
    prep: str  # "00", "0p" (|0+>) or "bell"
    gates: tuple[str, ...] = ()  # logical gates in time order, from GATES

    def __post_init__(self):
        if self.prep not in ENCODERS:
            raise ValueError(f"unknown preparation {self.prep!r}")
        unknown = set(self.gates) - set(GATES)
        if unknown:
            raise ValueError(f"unknown logical gates {sorted(unknown)}")

    @property
    def suffix(self) -> str:
        return "".join(f"_{g.lower()}" for g in self.gates)

    @property
    def id(self) -> str:
        return self.prep + self.suffix

    @property
    def swap_outputs(self) -> bool:
        """Odd number of H layers: the bare circuit's outputs need `swap_logical`."""
        return self.gates.count("H") % 2 == 1


# Roadmap step 4, suggested set, in roadmap order.
FAMILY = (
    Member("00"),
    Member("0p"),
    Member("bell"),
    Member("00", ("H",)),
    Member("0p", ("H",)),  # checks the logical SWAP
    Member("00", ("X1",)),
    Member("00", ("X2",)),
    Member("00", ("X1", "X2")),
    Member("bell", ("S", "H")),  # checks the CZ phase: ideal is 01/10, not 00/11
)
FAMILY_BY_ID = {m.id: m for m in FAMILY}


def encoded(m: Member, encoder: Callable[[], QuantumCircuit] | None = None) -> QuantumCircuit:
    """Encoded circuit, measurement-free. `encoder` replaces the default |00> preparation
    (`encode_00_paper` for the SWAP-routed control); other preparations have only one."""
    if encoder is not None and m.prep != "00":
        raise ValueError(f"{m.id}: only the |00> preparation takes another encoder")
    qc = (encoder or ENCODERS[m.prep])()
    for g in m.gates:
        if g == "X1":
            qc.x([0, 2])
        elif g == "X2":
            qc.x([0, 1])
        elif g == "H":
            qc.h(list(DATA))
        elif g == "S":
            qc.s(list(DATA))
    qc.name += m.suffix
    qc.metadata = {"member": m.id, "role": "encoded"}
    return qc


def _two_qubit(m: Member, swap_gate: bool) -> QuantumCircuit:
    qc = BARE_PREPS[m.prep]()
    perm = [0, 1]  # perm[i] = qubit currently holding logical qubit i
    for g in m.gates:
        if g == "X1":
            qc.x(perm[0])
        elif g == "X2":
            qc.x(perm[1])
        elif g == "H":
            qc.h([0, 1])
            if swap_gate:
                qc.swap(0, 1)
            else:
                perm.reverse()
        elif g == "S":
            qc.cz(0, 1)  # symmetric, so perm does not matter
            qc.z([0, 1])
    return qc


def bare(m: Member) -> QuantumCircuit:
    """Unencoded circuit on 2 qubits, measurement-free, with no SWAP gate."""
    qc = _two_qubit(m, swap_gate=False)
    qc.name += m.suffix
    qc.metadata = {"member": m.id, "role": "bare", "swap_outputs": m.swap_outputs}
    return qc


def logical(m: Member) -> QuantumCircuit:
    """2-qubit reference including the logical SWAP. Only for `ideal_distribution`."""
    qc = _two_qubit(m, swap_gate=True)
    qc.name = f"logical_{m.id}"
    return qc
