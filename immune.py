#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""immune.py — what an organism carries and checks: hash-based signatures.

Standard library only: no NumPy, and no import of world_net, so that spore.py
and a later gatekeeper can import this file as it is. Random bytes come from
the caller; nothing here draws any.

A key is a Merkle tree over 2**height Winternitz one-time keys, and every hash
in it is SHA-256 cut to the key's strength in bits. A signature spends one
leaf, and a key whose leaves are all spent refuses to sign. The construction
is pinned, because the cost model charges for the size of real signatures:

  * every hash is the top `bits` bits of SHA-256(domain + pub_seed + parts),
    except a chain's start, which takes the secret seed in place of pub_seed.
    An integer inside a hash is 4 bytes and a hash value ceil(bits/8) bytes,
    both big-endian;
  * a leaf is a Winternitz key with w = 16. The message digest gives
    l1 = ceil(bits/4) base-16 digits, and their checksum Σ(15 − d) gives
    l2 = floor(log2(15·l1)/4) + 1 more. Each digit is a position on a chain
    of 15 steps, and the leaf hashes the ends of its chains;
  * a tree node hashes its level, its index and its two children;
  * the public key is pub_seed (16 bytes), then the root;
  * a signature is the leaf index in 2 bytes, then the l1 + l2 chain values
    and the `height` path nodes, bit-packed at `bits` bits each and padded to
    a whole byte.

Said plainly: inside the simulation these signatures protect no one; they
price the defence honestly. The runner can do anything. What is real here is
the size of a signature at a key's strength, and code that can be lifted out
as a gatekeeper.
"""
import hashlib
import math

W = 16             # Winternitz parameter: a digit is 4 bits, a chain 15 steps
MIN_KEY_BITS = 8   # no key is shorter
_PUB_SEED = 16     # the seed's first 16 bytes are public; the rest is the secret seed
_MAX_HEIGHT = 16   # the leaf index travels in 2 bytes


class KeyExhausted(Exception):
    """Every leaf has signed once: one more signature would reuse a one-time key."""


def digest_bits(data, bits):
    """The top `bits` bits of SHA-256(`data`), as an integer below 2**bits."""
    return int.from_bytes(hashlib.sha256(data).digest(), "big") >> (256 - bits)


def signature_length(bits, height):
    """Bytes in a signature by a key of `bits` bits and height `height`; what the cost model charges for."""
    l1, l2 = _chains(bits)
    return 2 + ((l1 + l2 + height) * bits + 7) // 8


class MerkleKey:
    """A many-time key: 2**height Winternitz one-time keys under one Merkle root.

    `seed` is at least 32 bytes: the first 16 are the public seed, the rest the
    secret seed every chain starts from. `bits`, from 8 to 256, cuts every hash.
    `public` is the public key. Each signature spends the next of the `leaves`;
    `used` counts the spent ones.
    """

    def __init__(self, seed, bits, height):
        if len(seed) < 32:
            raise ValueError("a key's seed is at least 32 bytes, not %d" % len(seed))
        if not MIN_KEY_BITS <= bits <= 256:
            raise ValueError("a key has %d to 256 bits, not %s" % (MIN_KEY_BITS, bits))
        if not 0 <= height <= _MAX_HEIGHT:
            raise ValueError("a key's height is 0 to %d, not %s" % (_MAX_HEIGHT, height))
        self.bits, self.height, self.leaves, self.used = bits, height, 2 ** height, 0
        self._seed = bytes(seed)
        self._pub_seed, self._secret_seed = self._seed[:_PUB_SEED], self._seed[_PUB_SEED:]
        nodes = tuple(self._leaf(leaf) for leaf in range(self.leaves))
        self._tree = [nodes]                   # every level, the leaves first: a signature's path is read off it
        for level in range(1, height + 1):
            nodes = tuple(_node(self._pub_seed, level, k, nodes[2 * k], nodes[2 * k + 1], bits)
                          for k in range(len(nodes) // 2))
            self._tree.append(nodes)
        self.public = self._pub_seed + _encode(nodes[0], bits)

    def sign(self, message):
        """Sign `message` with the next unused leaf; KeyExhausted once all `leaves` have signed."""
        if self.used >= self.leaves:
            raise KeyExhausted("all %d leaves of this key have signed" % self.leaves)
        leaf = self.used
        digits = _digits(_message_digest(self._pub_seed, leaf, message, self.bits), self.bits)
        self.used += 1                         # spent before its secret chains are read: a leaf never signs twice
        values = [_walk(self._pub_seed, leaf, i, self._start(leaf, i), 0, d, self.bits)
                  for i, d in enumerate(digits)]
        path = [self._tree[h][(leaf >> h) ^ 1] for h in range(self.height)]
        return leaf.to_bytes(2, "big") + _pack(values + path, self.bits)

    def copy(self):
        """An independent copy with its counter at 0: what an attacker who broke the key holds.

        It is rebuilt from the seed, as the attacker would rebuild it, and its
        signatures never spend the owner's leaves.
        """
        return MerkleKey(self._seed, self.bits, self.height)

    def _start(self, leaf, i):
        return digest_bits(b"s" + self._secret_seed + _int4(leaf) + _int4(i), self.bits)

    def _leaf(self, leaf):
        l1, l2 = _chains(self.bits)
        ends = [_walk(self._pub_seed, leaf, i, self._start(leaf, i), 0, W - 1, self.bits) for i in range(l1 + l2)]
        return _leaf_hash(self._pub_seed, leaf, ends, self.bits)


def verify(public, message, signature, bits, height):
    """True if `signature` signs `message` under `public`, a key of `bits` bits and height `height`.

    Anything malformed is refused with False, never an exception: a value of the
    wrong type, a strength or height out of range, a wrong length, a leaf the
    tree does not have, or padding that is not zero. A gatekeeper calls this on
    whatever arrives.
    """
    if not (isinstance(bits, int) and MIN_KEY_BITS <= bits <= 256
            and isinstance(height, int) and 0 <= height <= _MAX_HEIGHT):
        return False
    if not (isinstance(public, bytes) and isinstance(message, bytes) and isinstance(signature, bytes)):
        return False
    if len(public) != _PUB_SEED + (bits + 7) // 8 or len(signature) != signature_length(bits, height):
        return False
    l1, l2 = _chains(bits)
    leaf, values = int.from_bytes(signature[:2], "big"), _unpack(signature[2:], l1 + l2 + height, bits)
    if leaf >= 2 ** height or values is None:
        return False
    pub_seed, chains, path = public[:_PUB_SEED], values[:l1 + l2], values[l1 + l2:]
    digits = _digits(_message_digest(pub_seed, leaf, message, bits), bits)
    ends = [_walk(pub_seed, leaf, i, v, d, W - 1, bits) for i, (v, d) in enumerate(zip(chains, digits))]
    node = _leaf_hash(pub_seed, leaf, ends, bits)
    for h, sibling in enumerate(path):
        left, right = (sibling, node) if (leaf >> h) & 1 else (node, sibling)
        node = _node(pub_seed, h + 1, leaf >> (h + 1), left, right, bits)
    return _encode(node, bits) == public[_PUB_SEED:]


# ---------------------------------------------------------------- the construction
def _chains(bits):
    """Chains per leaf: l1 for the digest's base-16 digits, l2 for their checksum."""
    l1 = math.ceil(bits / 4)
    return l1, math.floor(math.log2((W - 1) * l1) / 4) + 1


def _int4(n):
    return n.to_bytes(4, "big")


def _encode(value, bits):
    """A hash value as it enters another hash or the public key: ceil(bits/8) bytes."""
    return value.to_bytes((bits + 7) // 8, "big")


def _message_digest(pub_seed, leaf, message, bits):
    return digest_bits(b"m" + pub_seed + _int4(leaf) + message, bits)


def _digits(digest, bits):
    """The digest's l1 base-16 digits, most significant first, then the l2 of its checksum."""
    l1, l2 = _chains(bits)
    digits = [(digest >> 4 * k) % W for k in reversed(range(l1))]
    checksum = sum(W - 1 - d for d in digits)
    return digits + [(checksum >> 4 * k) % W for k in reversed(range(l2))]


def _walk(pub_seed, leaf, i, value, first, last, bits):
    """Chain `i` of a leaf from position `first` to position `last`: steps first .. last - 1."""
    head = b"c" + pub_seed + _int4(leaf) + _int4(i)
    for step in range(first, last):
        value = digest_bits(head + _int4(step) + _encode(value, bits), bits)
    return value


def _leaf_hash(pub_seed, leaf, ends, bits):
    return digest_bits(b"l" + pub_seed + _int4(leaf) + b"".join(_encode(e, bits) for e in ends), bits)


def _node(pub_seed, level, index, left, right, bits):
    children = _encode(left, bits) + _encode(right, bits)
    return digest_bits(b"n" + pub_seed + _int4(level) + _int4(index) + children, bits)


def _pack(values, bits):
    """`bits` bits per value, the first value at the top, zero-padded to a whole byte."""
    whole = 0
    for v in values:
        whole = (whole << bits) | v
    pad = -len(values) * bits % 8
    return (whole << pad).to_bytes((len(values) * bits + pad) // 8, "big")


def _unpack(blob, n, bits):
    """The `n` values `_pack` wrote into `blob`; None if `_pack` could not have written it."""
    pad = 8 * len(blob) - n * bits
    whole = int.from_bytes(blob, "big")
    if not 0 <= pad < 8 or whole & ((1 << pad) - 1):
        return None
    whole >>= pad
    return [(whole >> bits * k) & ((1 << bits) - 1) for k in reversed(range(n))]
