"""The daily Merkle tree (UC008, REQ_F301), as RFC 9162 section 2.1 defines it.

    leaf = SHA-256(0x00 || fingerprint)
    node = SHA-256(0x01 || left || right)
    root = MTH over the leaves; a tree of n leaves splits at the largest power of two below n

The 0x00 and 0x01 prefixes stop an inner node being passed off as a record, and an odd node is
promoted rather than duplicated, which avoids the flaw in Bitcoin's tree (CVE-2012-2459).
A proof is the list of sibling hashes from the leaf up to the root (RFC 9162 2.1.3).
"""

import hashlib

HASH_BYTES = 32


def _sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def leaf_hash(fingerprint: bytes) -> bytes:
    if len(fingerprint) != HASH_BYTES:
        raise ValueError("a fingerprint is 32 bytes")
    return _sha256(b"\x00" + fingerprint)


def node_hash(left: bytes, right: bytes) -> bytes:
    return _sha256(b"\x01" + left + right)


def _split(n: int) -> int:
    """Largest power of two strictly below n, for n >= 2."""
    return 1 << ((n - 1).bit_length() - 1)


def tree_root(leaves: list[bytes]) -> bytes:
    """MTH over leaf hashes. The empty tree hashes the empty string."""
    if not leaves:
        return _sha256(b"")

    def root(low: int, high: int) -> bytes:
        if high - low == 1:
            return leaves[low]
        k = _split(high - low)
        return node_hash(root(low, low + k), root(low + k, high))

    return root(0, len(leaves))


def root_and_paths(leaves: list[bytes]) -> tuple[bytes, list[list[bytes]]]:
    """The root, and every leaf's inclusion path (leaf to root), in one pass: O(n log n)."""
    if not leaves:
        raise ValueError("a tree needs at least one leaf")
    paths: list[list[bytes]] = [[] for _ in leaves]

    def build(low: int, high: int) -> bytes:
        if high - low == 1:
            return leaves[low]
        k = _split(high - low)
        left, right = build(low, low + k), build(low + k, high)
        # Every leaf on one side gets the other side's root as its next sibling.
        for i in range(low, low + k):
            paths[i].append(right)
        for i in range(low + k, high):
            paths[i].append(left)
        return node_hash(left, right)

    return build(0, len(leaves)), paths


def root_from_path(index: int, size: int, leaf: bytes, path: list[bytes]) -> bytes:
    """Rebuilds the root from a leaf and its path (RFC 9162 section 2.1.3.2)."""
    if not 0 <= index < size:
        raise ValueError("leaf index is outside the tree")
    fn, sn, r = index, size - 1, leaf
    for p in path:
        if sn == 0:
            raise ValueError("proof is longer than the tree allows")
        if fn % 2 == 1 or fn == sn:
            r = node_hash(p, r)
            # A rightmost node without a sibling rises through levels unchanged.
            while fn != 0 and fn % 2 == 0:
                fn //= 2
                sn //= 2
        else:
            r = node_hash(r, p)
        fn //= 2
        sn //= 2
    if sn != 0:
        raise ValueError("proof is shorter than the tree requires")
    return r
