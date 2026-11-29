"""Domain-separated SHA-256 Merkle tree for cryptographic ledger attestation.

Proves that a collection of experiment manifests in a directory has not been
silently cherry-picked, reordered, deleted, or modified, and generates O(log N)
inclusion proofs for individual manifests without revealing the full ledger.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

LEAF_PREFIX = b"sciproof.leaf.v1:"
NODE_PREFIX = b"sciproof.node.v1:"
EMPTY_ROOT = hashlib.sha256(b"sciproof.empty.v1").hexdigest()


def leaf_hash(path: str, sha256_hex: str) -> str:
    """Compute a domain-separated leaf digest for a single (path, manifest_sha256) pair."""
    payload = LEAF_PREFIX + f"{path}:{sha256_hex.lower()}".encode()
    return hashlib.sha256(payload).hexdigest()


def node_hash(left: str, right: str) -> str:
    """Compute a domain-separated internal node digest from two child hex digests."""
    payload = NODE_PREFIX + left.encode("ascii") + b":" + right.encode("ascii")
    return hashlib.sha256(payload).hexdigest()


def _canonical_leaves(items: Sequence[tuple[str, str]]) -> list[tuple[str, str]]:
    """Sort (path, sha256) entries canonically by relative POSIX path."""
    return sorted(items, key=lambda pair: pair[0])


def compute_merkle_root(items: Sequence[tuple[str, str]]) -> str:
    """Return the deterministic SHA-256 Merkle root of ``(path, sha256)`` manifest pairs."""
    ordered = _canonical_leaves(items)
    if not ordered:
        return EMPTY_ROOT
    level = [leaf_hash(path, digest) for path, digest in ordered]
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        level = [node_hash(level[i], level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


def merkle_proof(items: Sequence[tuple[str, str]], target_path: str) -> list[dict[str, str]]:
    """Generate an O(log N) Merkle inclusion proof for ``target_path``.

    Raises ``KeyError`` if ``target_path`` is not present in ``items``.
    """
    ordered = _canonical_leaves(items)
    idx = next((i for i, (p, _) in enumerate(ordered) if p == target_path), None)
    if idx is None:
        raise KeyError(f"path not found in ledger: {target_path!r}")

    level = [leaf_hash(path, digest) for path, digest in ordered]
    proof: list[dict[str, str]] = []
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        if idx % 2 == 0:
            proof.append({"position": "right", "hash": level[idx + 1]})
        else:
            proof.append({"position": "left", "hash": level[idx - 1]})
        level = [node_hash(level[i], level[i + 1]) for i in range(0, len(level), 2)]
        idx //= 2
    return proof


def verify_merkle_proof(
    root: str,
    target_path: str,
    target_sha256: str,
    proof: Sequence[dict[str, str]],
) -> bool:
    """Verify that ``(target_path, target_sha256)`` is included in ``root``."""
    current = leaf_hash(target_path, target_sha256)
    for step in proof:
        pos = step.get("position")
        sibling = step.get("hash", "")
        if pos == "left":
            current = node_hash(sibling, current)
        elif pos == "right":
            current = node_hash(current, sibling)
        else:
            return False
    return current == root
