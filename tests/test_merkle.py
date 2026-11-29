"""Unit tests for the domain-separated SHA-256 Merkle tree ledger engine."""

from __future__ import annotations

import pytest

from sciproof.merkle import (
    EMPTY_ROOT,
    compute_merkle_root,
    leaf_hash,
    merkle_proof,
    node_hash,
    verify_merkle_proof,
)


def test_empty_and_single_leaf_roots():
    assert compute_merkle_root([]) == EMPTY_ROOT
    h = "a" * 64
    assert compute_merkle_root([("a.sciproof.json", h)]) == leaf_hash("a.sciproof.json", h)
    assert merkle_proof([("a.sciproof.json", h)], "a.sciproof.json") == []
    assert verify_merkle_proof(
        compute_merkle_root([("a.sciproof.json", h)]), "a.sciproof.json", h, []
    )


def test_merkle_root_is_order_independent():
    items = [
        ("z.sciproof.json", "1" * 64),
        ("a.sciproof.json", "2" * 64),
        ("m.sciproof.json", "3" * 64),
    ]
    assert compute_merkle_root(items) == compute_merkle_root(list(reversed(items)))


@pytest.mark.parametrize("count", [2, 3, 4, 5, 7, 8])
def test_inclusion_proofs_verify_and_detect_tampering(count):
    items = [(f"exp_{i:02d}.sciproof.json", f"{i:064x}") for i in range(count)]
    root = compute_merkle_root(items)
    for path, digest in items:
        proof = merkle_proof(items, path)
        assert verify_merkle_proof(root, path, digest, proof)
        # Tampering with digest, path, or root must fail verification
        assert not verify_merkle_proof(root, path, "f" * 64, proof)
        assert not verify_merkle_proof(root, "other.sciproof.json", digest, proof)
        assert not verify_merkle_proof("0" * 64, path, digest, proof)


def test_missing_path_raises_key_error():
    items = [("a.sciproof.json", "1" * 64)]
    with pytest.raises(KeyError):
        merkle_proof(items, "missing.sciproof.json")


def test_domain_separation_prevents_leaf_node_collision():
    left = "a" * 64
    right = "b" * 64
    assert leaf_hash(left, right) != node_hash(left, right)
