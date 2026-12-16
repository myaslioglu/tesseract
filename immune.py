#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""immune.py — what an organism carries and checks: signatures, the strength model, the seal and offers.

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

The strength model is closed-form, and no real search runs (spec §4.3). The
attacker's budget is 2**b tries, and b gains a bit every N generations. One
attack breaks a cassette of k_eff effective bits with probability
min(1, 2**(b − k_eff)): two to the shortfall. In the quantum era, which comes
at once or over a ramp of generations, a hash cassette keeps half its bits
(Grover) and a classical one none (Shor); `none`, and a trapdoored tag, have
no bits in any era. A careful defender carries b + m bits, or 2(b + m) in the
quantum era, since Grover halves the margin too; below the 64-bit cap, one
attack then breaks it with probability at most 2**−m in either era. Upkeep is
charged on a signature's size: measured from the construction above for
`hash`, modelled for `classical`.

The seal covers what an organism is: its weights, architecture, memory and
cassette, hashed with SHA-256 as canonical JSON (sorted keys, no spaces). It
is an HMAC-SHA256 under a key only the runner holds, since the runner both
seals and checks (plan, decision 1). Trust runs down a chain (spec §4.6): the
operator's root key certifies one notary a generation, a notary certifies
each organism's key and cassette, and an organism signs its offers. An offer
names its recipient, generation and round, so it cannot be replayed. It is
not held to the cassette its donor was certified with: a donor's key can
vouch for any cassette, which is what a forger who breaks it gets (plan,
decision 6).

Said plainly: inside the simulation these signatures protect no one; they
price the defence honestly. The runner can do anything. What is real here is
the size of a signature at a key's strength, and code that can be lifted out
as a gatekeeper.
"""
import hashlib
import hmac
import json
import math

W = 16             # Winternitz parameter: a digit is 4 bits, a chain 15 steps
MIN_KEY_BITS = 8   # no key is shorter
_PUB_SEED = 16     # the seed's first 16 bytes are public; the rest is the secret seed
_MAX_HEIGHT = 16   # the leaf index travels in 2 bytes

SCHEMES = ("none", "classical", "hash")   # what a cassette can declare
STEP = 4           # a cassette's bits change in steps of 4
MAX_BITS = 64      # and never pass 64
MARGIN = 4         # m: the bits a careful defender carries beyond the budget
ORG_HEIGHT = 4     # an organism key has 16 leaves, ample for one offer a round
_TAG_CHARS = frozenset("0123456789abcdef")   # a tag is 16 of these
_CASSETTE = ("scheme", "bits", "tag")       # a cassette's fields, read off whatever record carries them
_FULL_BITS = 256   # the root and every notary hash at full SHA-256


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


# ---------------------------------------------------------------- the strength model
def budget_bits(gen, b0, double_every):
    """b(t), the attacker's budget in bits: `b0` at generation 0, a bit more every `double_every` generations."""
    return b0 + gen / double_every


def quantum_share(gen, quantum_gen, ramp):
    """The share of generation `gen`'s attacks that are quantum.

    None before `quantum_gen`. From then on, all of them at once if `ramp` is 0,
    a cliff; otherwise a share that grows by 1/`ramp` a generation up to 1.
    """
    if gen < quantum_gen:
        return 0.0
    if ramp == 0:
        return 1.0
    return min(1.0, (gen - quantum_gen + 1) / ramp)


def effective_bits(scheme, bits, quantum, trapdoored=False):
    """k_eff, the bits an attack has to get through (spec §4.3).

    Against a classical attack a classical or hash cassette has all its `bits`.
    A quantum attack halves a hash cassette (Grover) and breaks a classical one
    outright (Shor). `none`, and a trapdoored tag, have no bits in any era.
    """
    _check_scheme(scheme)
    if scheme == "none" or trapdoored:
        return 0.0
    if not quantum:
        return float(bits)
    return bits / 2 if scheme == "hash" else 0.0


def break_probability(budget, k_eff):
    """The chance that one attack with `budget` bits breaks `k_eff` bits: two to the shortfall, at most 1.

    1 wherever the budget reaches the bits, however far past them: the power
    is taken only below them, so no budget, however large, overflows.
    """
    return 1.0 if budget >= k_eff else 2 ** (budget - k_eff)


def required_bits(budget, quantum, margin=MARGIN):
    """The bits a careful defender carries against `budget`.

    `budget` + `margin`; in the quantum era, where only a hash cassette can hold
    and Grover halves its bits, the margin with them, 2·(`budget` + `margin`).
    Rounded up to a multiple of STEP, at most MAX_BITS. Below that cap, one
    attack on the required bits breaks them with probability at most
    2**−`margin`, in either era. The cap is applied first, so a budget too
    large to double as a float still needs MAX_BITS, and raises nothing.
    """
    need = 2 * (budget + margin) if quantum else budget + margin
    return MAX_BITS if need >= MAX_BITS else STEP * math.ceil(need / STEP)


def sig_bytes(scheme, bits):
    """The bytes of one signature under a cassette: what its upkeep is charged on, every life.

    `hash` is measured: a real signature by an organism key, which is never
    shorter than MIN_KEY_BITS. `classical` is a modelled bits / 2, since no
    classical scheme is implemented. `none` signs nothing.
    """
    _check_scheme(scheme)
    if scheme == "none":
        return 0
    if scheme == "classical":
        return bits // 2
    return signature_length(max(bits, MIN_KEY_BITS), ORG_HEIGHT)


def cassette(scheme, bits, tag):
    """A cassette, `{"scheme", "bits", "tag"}`, checked: the only thing ever transferred (spec §4.1).

    ValueError unless `scheme` is one of SCHEMES, `bits` an integer from 0 to
    MAX_BITS in steps of STEP, and `tag` 16 lowercase hex characters. An offer
    can carry anything, so a value of the wrong type is a ValueError too.
    """
    _check_scheme(scheme)
    if isinstance(bits, bool) or not isinstance(bits, int) or not 0 <= bits <= MAX_BITS or bits % STEP:
        raise ValueError("a cassette has 0 to %d bits in steps of %d, not %r" % (MAX_BITS, STEP, bits))
    if not (isinstance(tag, str) and len(tag) == 16 and set(tag) <= _TAG_CHARS):
        raise ValueError("a cassette's tag is 16 lowercase hex characters, not %r" % (tag,))
    return {"scheme": scheme, "bits": bits, "tag": tag}


def _check_scheme(scheme):
    if scheme not in SCHEMES:
        raise ValueError("a cassette's scheme is one of %s, not %r" % (SCHEMES, scheme))


# ---------------------------------------------------------------- the seal, certificates and offers
def canonical(obj):
    """`obj` as the bytes that are hashed or signed: JSON with sorted keys and no spaces."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def state_digest(genome):
    """SHA-256 of what the seal covers: the weights, architecture, memory and cassette of `genome`.

    The cassette is the scheme, bits and tag of genome["immune"]. Energy, id
    and lineage are not covered, nor is the rest of the immune record.
    """
    state = {"weights": genome["weights"], "arch": genome["arch"], "memory": genome["memory"],
             "cassette": {k: genome["immune"][k] for k in _CASSETTE}}
    return hashlib.sha256(canonical(state)).digest()


def seal(genome, key):
    """The seal of `genome`: the HMAC-SHA256 of its state digest under the runner's sealing `key`, in hex."""
    return hmac.new(key, state_digest(genome), hashlib.sha256).hexdigest()


def seal_holds(genome, key):
    """True if genome["immune"]["seal"] is the seal of `genome` as it is now: nothing it covers has changed."""
    return hmac.compare_digest(genome["immune"]["seal"], seal(genome, key))


def notary_certificate(root, gen, public, height):
    """The root's certificate for the notary of generation `gen`: its public key, and its tree's height."""
    body = {"gen": gen, "pub": public.hex(), "height": height}
    return dict(body, sig=root.sign(canonical(body)).hex())


def register_notary(registry, cert, root_public, root_height):
    """Enter a notary in `registry`, as registry[gen] = (public, height), if the root signed its certificate.

    True if it did. A certificate the root did not sign, or a malformed one,
    gives False and leaves `registry` as it was.
    """
    if not (isinstance(cert, dict) and set(cert) == {"gen", "pub", "height", "sig"}
            and isinstance(cert["gen"], int) and isinstance(cert["height"], int)):
        return False
    public = _unhex(cert["pub"])
    if public is None or not _signed(root_public, _unsigned(cert), cert["sig"], _FULL_BITS, root_height):
        return False
    registry[cert["gen"]] = (public, cert["height"])
    return True


def birth_certificate(notary, notary_gen, org_id, public, cas):
    """The certificate the notary of generation `notary_gen` signs for organism `org_id`: its key and cassette.

    The certificate's `gen` names its notary, so a verifier can find it in the
    registry. ValueError if `cas` is not a cassette: a notary certifies
    nothing else.
    """
    body = {"id": org_id, "gen": notary_gen, "pub": public.hex(),
            "cassette": cassette(cas["scheme"], cas["bits"], cas["tag"])}
    return dict(body, sig=notary.sign(canonical(body)).hex())


def make_offer(key, cert, cas, recipient, gen, rnd):
    """An offer of cassette `cas` to `recipient` in round `rnd` of generation `gen`, signed with `key`.

    The donor is the organism `cert` certifies, and the certificate travels
    with the offer. The signature covers everything but the certificate and
    itself. Nothing here checks `cas`: whoever holds a key can sign any
    cassette, and the recipient's offer_valid judges it.
    """
    body = {"cassette": {k: cas[k] for k in _CASSETTE}, "donor": cert["id"],
            "recipient": recipient, "gen": gen, "round": rnd}
    return dict(body, cert=cert, sig=key.sign(canonical(body)).hex())


def offer_valid(offer, registry, recipient, gen, rnd):
    """True if `recipient` may take `offer` in round `rnd` of generation `gen`.

    The offer must be addressed to this recipient, generation and round, so it
    cannot be replayed. Its certificate must be signed by the notary that
    `registry` holds for the certificate's generation, at 256 bits and the
    registered height. Its donor must be the certified organism, and its
    signature must verify under the certified key, at the certified
    cassette's bits (at least MIN_KEY_BITS) and ORG_HEIGHT. What it offers
    must pass `cassette()`, with no other field. It need not be the certified
    cassette: a donor's key can vouch for any (plan, decision 6).

    Anything malformed is refused with False, never an exception: a field
    missing or extra, a value of the wrong type, hex that is not hex.
    """
    if not (isinstance(offer, dict)
            and set(offer) == {"cassette", "donor", "recipient", "gen", "round", "cert", "sig"}):
        return False
    if (offer["recipient"], offer["gen"], offer["round"]) != (recipient, gen, rnd):
        return False
    cert = offer["cert"]
    if not (isinstance(cert, dict) and set(cert) == {"id", "gen", "pub", "cassette", "sig"}
            and isinstance(cert["id"], str) and isinstance(cert["gen"], int) and cert["gen"] in registry
            and offer["donor"] == cert["id"]
            and _is_cassette(cert["cassette"]) and _is_cassette(offer["cassette"])):
        return False
    notary, height = registry[cert["gen"]]
    donor = _unhex(cert["pub"])
    # What the donor must have signed, built from the context the offer was
    # just found to match, so canonical() is only ever handed plain JSON.
    body = {"cassette": offer["cassette"], "donor": cert["id"], "recipient": recipient, "gen": gen, "round": rnd}
    return (donor is not None
            and _signed(notary, _unsigned(cert), cert["sig"], _FULL_BITS, height)
            and _signed(donor, body, offer["sig"], max(cert["cassette"]["bits"], MIN_KEY_BITS), ORG_HEIGHT))


def _is_cassette(cas):
    """True if `cas` is a dict that `cassette()` accepts, with no field beyond the three."""
    if not (isinstance(cas, dict) and set(cas) == set(_CASSETTE)):
        return False
    try:
        cassette(cas["scheme"], cas["bits"], cas["tag"])
    except ValueError:
        return False
    return True


def _unhex(text):
    """The bytes that hex `text` spells; None if `text` is not hex."""
    if not isinstance(text, str):
        return None
    try:
        return bytes.fromhex(text)
    except ValueError:
        return None


def _unsigned(cert):
    """What a certificate's signature covers: everything but the signature."""
    return {k: v for k, v in cert.items() if k != "sig"}


def _signed(public, body, sig, bits, height):
    """True if `sig`, in hex, signs canonical(`body`) under `public`, a key of `bits` bits and height `height`."""
    signature = _unhex(sig)
    return signature is not None and verify(public, canonical(body), signature, bits, height)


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
