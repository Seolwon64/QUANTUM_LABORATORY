"""Raw bitstrings -> logical outcomes. The only place that touches bit order.

Conventions
-----------
* Input strings are in Qiskit order: the RIGHTMOST character is clbit 0.
  With `with_measurement`, clbit i holds qubit index i, so the rightmost
  character is paper qubit 1 and, for 5-bit strings, the leftmost is the ancilla.
* `decode` returns the logical outcome as a tuple (l1, l2) in paper order.
* `logical_key` turns (l1, l2) into a Qiskit-order key "l2l1", so decoded counts
  can be compared directly with Statevector distributions of 2-qubit circuits.
"""

from dataclasses import dataclass


def paper_bits(bitstring: str) -> tuple[int, ...]:
    """Qiskit-order string -> bits in paper order (b1, b2, b3, b4[, a])."""
    return tuple(int(ch) for ch in reversed(bitstring))


def decode(bitstring: str) -> tuple[int, int] | None:
    """Decode one shot. Returns (l1, l2), or None if the shot must be discarded.

    Discard rules (paper, Fig. 2 caption):
      * ancilla measured 1 (only for 5-bit strings), or
      * odd number of 1s among the four data bits.
    Otherwise l1 = b1 XOR b2 and l2 = b1 XOR b3.
    """
    bits = paper_bits(bitstring)
    if len(bits) == 5:
        data, ancilla = bits[:4], bits[4]
        if ancilla == 1:
            return None
    elif len(bits) == 4:
        data = bits
    else:
        raise ValueError(f"expected 4 or 5 bits, got {bitstring!r}")
    if sum(data) % 2 == 1:
        return None
    b1, b2, b3, _ = data
    return (b1 ^ b2, b1 ^ b3)


def logical_key(l1: int, l2: int) -> str:
    """(l1, l2) in paper order -> Qiskit-order key (logical qubit 1 rightmost)."""
    return f"{l2}{l1}"


def swap_logical(dist: dict[str, float]) -> dict[str, float]:
    """Relabel a bare circuit's 2-bit outcomes for the logical SWAP it did not apply.

    H on all four physical qubits is logical H(x)H followed by a SWAP. The bare circuit
    runs only H(x)H (no extra gates), so its outcome "ab" stands for the logical "ba".
    Works for counts and for probabilities.
    """
    if any(len(k) != 2 for k in dist):
        raise ValueError(f"expected 2-bit keys, got {sorted(dist)}")
    return {k[::-1]: v for k, v in dist.items()}


def clbit_value(bitstring: str, clbit: int) -> int:
    """Value of classical bit `clbit` in a Qiskit-order bitstring (clbit 0 is the rightmost)."""
    return int(bitstring[len(bitstring) - 1 - clbit])


def flip_clbit(dist: dict[str, float], clbit: int) -> dict[str, float]:
    """The distribution after classical bit `clbit` is misread (a measurement bit flip)."""
    out: dict[str, float] = {}
    for bitstring, v in dist.items():
        i = len(bitstring) - 1 - clbit  # Qiskit order: clbit 0 is the rightmost character
        flipped = bitstring[:i] + ("1" if bitstring[i] == "0" else "0") + bitstring[i + 1 :]
        out[flipped] = out.get(flipped, 0) + v
    return out


@dataclass
class DecodedCounts:
    logical: dict[str, int]  # accepted shots, keys in Qiskit order
    accepted: int
    total: int

    @property
    def acceptance(self) -> float:
        return self.accepted / self.total if self.total else 0.0


def decode_counts(counts: dict[str, int]) -> DecodedCounts:
    """Post-select and decode a whole counts dictionary."""
    logical: dict[str, int] = {}
    accepted = 0
    total = 0
    for bitstring, n in counts.items():
        total += n
        result = decode(bitstring)
        if result is None:
            continue
        key = logical_key(*result)
        logical[key] = logical.get(key, 0) + n
        accepted += n
    return DecodedCounts(logical=logical, accepted=accepted, total=total)
