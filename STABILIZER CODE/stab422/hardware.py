"""Backend loading, placement and calibration helpers shared by steps 5 and 6."""

import copy
from dataclasses import dataclass

import rustworkx as rx
from qiskit import QuantumCircuit
from qiskit.transpiler import InstructionProperties, generate_preset_pass_manager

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


def _readout_errors(backend, readout: dict[int, float] | None = None) -> list[float]:
    """Measurement error per qubit: the reported one, or `readout` (measured by the step 6
    readout check) when given. A missing value counts as 1, so that qubit is never chosen."""
    if readout is not None:
        return [readout.get(q, 1.0) for q in range(backend.num_qubits)]
    measure = backend.target["measure"]
    errors = []
    for q in range(backend.num_qubits):
        props = measure.get((q,))
        errors.append(props.error if props is not None and props.error is not None else 1.0)
    return errors


def _fingerprint(readout: dict[int, float] | None):
    return None if readout is None else tuple(sorted(readout.items()))


def best_readout_qubits(backend, n: int, exclude: frozenset[int] = frozenset(),
                        readout: dict[int, float] | None = None) -> list[int]:
    """The n qubits with the lowest measurement error (reported, or measured if `readout` is
    given), never an excluded one."""
    errors = _readout_errors(backend, readout)
    return [q for _, q in sorted((e, q) for q, e in enumerate(errors) if q not in exclude)[:n]]


def _two_qubit_gate(target) -> str:
    name = next((g for g in ("cz", "ecr", "cx") if g in target.operation_names), None)
    if name is None:
        raise ValueError(f"no cz/ecr/cx in the target: {sorted(target.operation_names)}")
    return name


def _coupler_errors(target, exclude: frozenset[int] = frozenset()) -> dict[frozenset[int], float]:
    """Reported error of the native two-qubit gate on each coupler (best direction).
    Couplers without a reported error, or touching an excluded qubit, are left out, so
    nothing is placed on them."""
    errors: dict[frozenset[int], float] = {}
    for qargs, props in target[_two_qubit_gate(target)].items():
        if props is not None and props.error is not None and not exclude.intersection(qargs):
            edge = frozenset(qargs)
            errors[edge] = min(props.error, errors.get(edge, 1.0))
    return errors


_MASKED_TARGETS: dict[tuple, object] = {}


def _masked_target(backend, exclude: frozenset[int], readout: dict[int, float] | None = None):
    """A copy of the backend's target for Qiskit's own layout and routing: measured readout
    errors replace the reported ones (when given), and excluded qubits look broken (readout
    and coupler error 1), so Qiskit steers clear of them. Gates and couplers are unchanged,
    so circuits compiled against it still run on the backend."""
    key = (backend.name, tuple(sorted(exclude)), _fingerprint(readout))
    if key not in _MASKED_TARGETS:
        target = copy.deepcopy(backend.target)
        two_q = _two_qubit_gate(target)
        measure_error = {q: 1.0 for q in exclude}
        if readout is not None:
            measure_error = {q: 1.0 if q in exclude else readout.get(q, 1.0) for q in range(backend.num_qubits)}
        marked = [("measure", (q,), error) for q, error in measure_error.items()]
        marked += [(two_q, qargs, 1.0) for qargs in target[two_q] if exclude.intersection(qargs)]
        for name, qargs, error in marked:
            old = target[name].get(qargs)
            if old is not None:
                target.update_instruction_properties(name, qargs, InstructionProperties(duration=old.duration, error=error))
        _MASKED_TARGETS[key] = target
    return _MASKED_TARGETS[key]


def active_qubits(tqc: QuantumCircuit) -> list[int]:
    """Device qubits a compiled circuit actually uses (barriers and delays do not count)."""
    return sorted(
        {tqc.find_bit(q).index for inst in tqc.data if inst.operation.name not in ("barrier", "delay")
         for q in inst.qubits}
    )


def _interaction_uses(qc: QuantumCircuit) -> dict[frozenset[int], int]:
    """How many two-qubit gates act on each pair of circuit qubits."""
    uses: dict[frozenset[int], int] = {}
    for inst in qc.data:
        if inst.operation.num_qubits == 2 and inst.operation.name not in NON_GATE_OPS:
            edge = frozenset(qc.find_bit(q).index for q in inst.qubits)
            uses[edge] = uses.get(edge, 0) + 1
    return uses


_EMBEDDINGS: dict[tuple, list[int] | None] = {}


def best_embedding(backend, qc: QuantumCircuit, exclude: frozenset[int] = frozenset(),
                   readout: dict[int, float] | None = None) -> list[int] | None:
    """SWAP-free placement with the lowest estimated error, or None if there is none.

    Cost = sum over the circuit's two-qubit gates of the reported error of the coupler
    each lands on, plus the readout error of every qubit used: the reported one, or the
    one measured by the step 6 readout check when `readout` is given. Single-qubit gate
    errors are about ten times smaller than either term and are left out. Every SWAP-free
    embedding of the interaction graph is scored (rustworkx VF2); ties go to the smallest
    qubit list. With no two-qubit gates the same cost picks the best-readout qubits,
    which is what `transpile_for` uses for gate-free circuits. Excluded qubits are never
    used. Cached per backend name, exclusions, readout values and interaction pattern.
    """
    uses = _interaction_uses(qc)
    n = qc.num_qubits
    if {q for edge in uses for q in edge} != set(range(n)):
        raise ValueError(f"{qc.name}: every qubit must take part in a two-qubit gate")
    key = (backend.name, tuple(sorted(exclude)), _fingerprint(readout), n,
           tuple(sorted((tuple(sorted(e)), k) for e, k in uses.items())))
    if key not in _EMBEDDINGS:
        _EMBEDDINGS[key] = _search_embedding(backend, n, uses, exclude, readout)
    found = _EMBEDDINGS[key]
    return None if found is None else list(found)


def _search_embedding(backend, n: int, uses: dict[frozenset[int], int], exclude: frozenset[int],
                      readout_override: dict[int, float] | None) -> list[int] | None:
    readout = _readout_errors(backend, readout_override)
    coupler = _coupler_errors(backend.target, exclude)  # excluded qubits have no couplers left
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


def placement_cost(backend, qc: QuantumCircuit, physical: list[int], readout: dict[int, float] | None = None) -> float:
    """The cost `best_embedding` minimises, for a given SWAP-free placement."""
    gates = [(*sorted(edge), k) for edge, k in _interaction_uses(qc).items()]
    return _cost(physical, gates, _coupler_errors(backend.target), _readout_errors(backend, readout))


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


def transpile_for(backend, qc: QuantumCircuit, seed: int = 7, exclude: frozenset[int] = frozenset(),
                  readout: dict[int, float] | None = None) -> Compiled:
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

    `exclude`: device qubits never to use (e.g. ones the step 6 readout check failed).
    Raises if a compiled circuit still touches one.
    `readout`: measured readout error per device qubit (step 6 readout check), used instead
    of the reported calibration; qubits missing from it count as excluded.
    """
    exclude = frozenset(exclude)
    if readout is not None:
        exclude |= frozenset(range(backend.num_qubits)) - frozenset(readout)
    level = BARE_OPT_LEVEL if (qc.metadata or {}).get("role") == "bare" else ENCODED_OPT_LEVEL
    design = two_qubit_gate_count(qc)
    if design == 0:
        layout = best_readout_qubits(backend, qc.num_qubits, exclude, readout)
    else:
        layout = best_embedding(backend, qc, exclude, readout)
    if exclude or readout is not None:
        where = {"target": _masked_target(backend, exclude, readout)}
    else:
        where = {"backend": backend}
    pm = generate_preset_pass_manager(optimization_level=level, initial_layout=layout, seed_transpiler=seed, **where)
    tqc = pm.run(qc)
    tqc.name = qc.name
    used = exclude.intersection(active_qubits(tqc))
    if used:
        raise ValueError(f"{qc.name}: compiled onto excluded qubit(s) {sorted(used)}")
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
