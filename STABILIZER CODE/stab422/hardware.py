"""Backend loading, placement and calibration helpers shared by steps 5 and 6."""

from dataclasses import dataclass

import rustworkx as rx
from qiskit import QuantumCircuit
from qiskit.transpiler import generate_preset_pass_manager

from stab422.circuits import encode_00_paper, with_measurement
from stab422.family import FAMILY, bare, encoded

NON_GATE_OPS = {"barrier", "measure", "delay", "reset"}
ENCODED_OPT_LEVEL = 1
BARE_OPT_LEVEL = 3
PLAN_SEED = 20261115  # transpiler seed of the step 6 run; step 4b checks exactly these compilations


def hardware_plan() -> list[QuantumCircuit]:
    """Circuits sent to hardware, in plan order.

    enc00_fork  : main encoded |00> (SWAP-free on heavy-hex)
    enc00_paper : control, paper circuit routed with SWAPs
    bare00      : unencoded reference
    then, for every other member of `stab422.family.FAMILY`: its encoded and bare circuits.
    """
    first, *rest = FAMILY
    plan = [encoded(first), encoded(first, encode_00_paper), bare(first)]
    for m in rest:
        plan += [encoded(m), bare(m)]
    return [with_measurement(qc) for qc in plan]


def load_backend(name: str):
    """'fake_kingston' etc. -> offline calibration snapshot (no account, no QPU).
    Any other name -> real backend via the IBM account saved on this machine."""
    if name.startswith("fake_"):
        from qiskit_ibm_runtime import fake_provider

        cls_name = "Fake" + "".join(part.capitalize() for part in name[len("fake_"):].split("_"))
        if not hasattr(fake_provider, cls_name):
            raise ValueError(f"unknown fake backend {name!r}")
        return getattr(fake_provider, cls_name)()
    from qiskit_ibm_runtime import QiskitRuntimeService

    return QiskitRuntimeService().backend(name)


def two_qubit_gate_count(qc: QuantumCircuit) -> int:
    return sum(
        1 for inst in qc.data if inst.operation.num_qubits == 2 and inst.operation.name not in NON_GATE_OPS
    )


def _readout_errors(backend) -> list[float]:
    """Reported measurement error per qubit; a missing value counts as 1 (never chosen)."""
    measure = backend.target["measure"]
    errors = []
    for q in range(backend.num_qubits):
        props = measure.get((q,))
        errors.append(props.error if props is not None and props.error is not None else 1.0)
    return errors


def best_readout_qubits(backend, n: int) -> list[int]:
    """The n qubits with the lowest reported measurement error."""
    errors = _readout_errors(backend)
    return [q for _, q in sorted((e, q) for q, e in enumerate(errors))[:n]]


def _coupler_errors(target) -> dict[frozenset[int], float]:
    """Reported error of the native two-qubit gate on each coupler (best direction).
    Couplers without a reported error are left out, so nothing is placed on them."""
    name = next((g for g in ("cz", "ecr", "cx") if g in target.operation_names), None)
    if name is None:
        raise ValueError(f"no cz/ecr/cx in the target: {sorted(target.operation_names)}")
    errors: dict[frozenset[int], float] = {}
    for qargs, props in target[name].items():
        if props is not None and props.error is not None:
            edge = frozenset(qargs)
            errors[edge] = min(props.error, errors.get(edge, 1.0))
    return errors


def _interaction_uses(qc: QuantumCircuit) -> dict[frozenset[int], int]:
    """How many two-qubit gates act on each pair of circuit qubits."""
    uses: dict[frozenset[int], int] = {}
    for inst in qc.data:
        if inst.operation.num_qubits == 2 and inst.operation.name not in NON_GATE_OPS:
            edge = frozenset(qc.find_bit(q).index for q in inst.qubits)
            uses[edge] = uses.get(edge, 0) + 1
    return uses


_EMBEDDINGS: dict[tuple, list[int] | None] = {}


def best_embedding(backend, qc: QuantumCircuit) -> list[int] | None:
    """SWAP-free placement with the lowest estimated error, or None if there is none.

    Cost = sum over the circuit's two-qubit gates of the reported error of the coupler
    each lands on, plus the reported readout error of every qubit used. Single-qubit
    gate errors are about ten times smaller than either term and are left out. Every
    SWAP-free embedding of the interaction graph is scored (rustworkx VF2); ties go to
    the smallest qubit list. With no two-qubit gates the same cost picks the best-readout
    qubits, which is what `transpile_for` uses for gate-free circuits.
    Cached per backend name and interaction pattern.
    """
    uses = _interaction_uses(qc)
    n = qc.num_qubits
    if {q for edge in uses for q in edge} != set(range(n)):
        raise ValueError(f"{qc.name}: every qubit must take part in a two-qubit gate")
    key = (backend.name, n, tuple(sorted((tuple(sorted(e)), k) for e, k in uses.items())))
    if key not in _EMBEDDINGS:
        _EMBEDDINGS[key] = _search_embedding(backend, n, uses)
    found = _EMBEDDINGS[key]
    return None if found is None else list(found)


def _search_embedding(backend, n: int, uses: dict[frozenset[int], int]) -> list[int] | None:
    readout = _readout_errors(backend)
    coupler = _coupler_errors(backend.target)
    device = rx.PyGraph()
    device.add_nodes_from(range(backend.num_qubits))
    device.add_edges_from_no_data([tuple(edge) for edge in coupler])
    pattern = rx.PyGraph()
    pattern.add_nodes_from(range(n))
    pattern.add_edges_from_no_data([tuple(edge) for edge in uses])
    gates = [(*sorted(edge), k) for edge, k in uses.items()]

    best = None
    for mapping in rx.vf2_mapping(device, pattern, subgraph=True, induced=False):
        physical = [0] * n
        for p, q in mapping.items():
            physical[q] = p
        cost = _cost(physical, gates, coupler, readout)
        if best is None or (cost, physical) < best:
            best = (cost, physical)
    return None if best is None else best[1]


def _cost(physical, gates, coupler, readout) -> float:
    return sum(k * coupler[frozenset((physical[a], physical[b]))] for a, b, k in gates) + sum(
        readout[p] for p in physical
    )


def placement_cost(backend, qc: QuantumCircuit, physical: list[int]) -> float:
    """The cost `best_embedding` minimises, for a given SWAP-free placement."""
    gates = [(*sorted(edge), k) for edge, k in _interaction_uses(qc).items()]
    return _cost(physical, gates, _coupler_errors(backend.target), _readout_errors(backend))


@dataclass
class Compiled:
    name: str
    circuit: QuantumCircuit  # compiled for the backend
    physical: list[int]  # physical qubit for each logical-circuit index
    design_2q: int
    compiled_2q: int
    optimization_level: int

    @property
    def swaps_added(self) -> bool:
        return self.compiled_2q > self.design_2q


def transpile_for(backend, qc: QuantumCircuit, seed: int = 7) -> Compiled:
    """Place and compile one circuit.

    Placement is chosen here, not by Qiskit: `best_embedding` (lowest reported
    coupler + readout error among SWAP-free placements) for circuits with two-qubit
    gates, `best_readout_qubits` for gate-free ones (the paper requires the best qubits
    for the unencoded reference). Only a circuit with no SWAP-free placement (the
    paper's ring, `enc00_paper`) is left to Qiskit's default layout and routing.
    Qiskit's own choice is not used because at level 1 TrivialLayout wins whenever the
    identity mapping fits, whatever the error rates.

    Encoded circuits (and anything untagged): optimization level 1, which never
    resynthesises two-qubit blocks, so the fault-tolerant gate order survives.
    Bare circuits (metadata role "bare", see `stab422.family.bare`): level 3, the best
    implementation the compiler finds, because the paper compares the encoding against
    any approach that does not encode, not a poor one.
    """
    level = BARE_OPT_LEVEL if (qc.metadata or {}).get("role") == "bare" else ENCODED_OPT_LEVEL
    design = two_qubit_gate_count(qc)
    layout = best_readout_qubits(backend, qc.num_qubits) if design == 0 else best_embedding(backend, qc)
    pm = generate_preset_pass_manager(
        optimization_level=level, backend=backend, initial_layout=layout, seed_transpiler=seed
    )
    tqc = pm.run(qc)
    tqc.name = qc.name
    physical = list(tqc.layout.final_index_layout()[: qc.num_qubits])
    return Compiled(qc.name, tqc, physical, design, two_qubit_gate_count(tqc), level)


def calibration_snapshot(backend, compiled: Compiled) -> dict:
    """Reported errors of the qubits and couplers this compiled circuit uses."""
    target = backend.target
    readout = {}
    for q in compiled.physical:
        props = target["measure"].get((q,))
        readout[str(q)] = None if props is None else props.error
    gates = {}
    for inst in compiled.circuit.data:
        op = inst.operation
        if op.num_qubits == 2 and op.name not in NON_GATE_OPS:
            a, b = (compiled.circuit.find_bit(x).index for x in inst.qubits)
            props = target[op.name].get((a, b))
            gates[f"{op.name}({a},{b})"] = None if props is None else props.error
    return {"readout_error": readout, "two_qubit_error": gates}
