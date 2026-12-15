#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""immune_world.py — what the world does to organisms: keys, a notary a generation, founders and births by arm.

NumPy is allowed here. Every draw comes from the world's own generator,
np.random.default_rng([seed, 0x1AA]), so the main stream of world_net.py
draws the same in every arm. The cryptography is immune.py's, and nothing
here imports world_net: it passes in its kin rule instead.

The seven arms (spec §5.1) are told apart by three sets: INHERITS, where a
child starts from its parent's current cassette and not the founder's;
CHANNEL, where cassettes pass between organisms; and ATTACKED, every arm but
`peace`. Founders carry `classical` at the first generation's budget plus the
margin, 12 bits with the defaults. In `fixed` every organism carries `hash`
at what a careful defender needs in the last generation of the quantum era,
44 bits with the defaults, and it never mutates.

At birth a cassette mutates on the immune stream: its bits move 4 either
way, clipped to 0..64, and now and then its scheme becomes one of the other
two. A cassette that changed gets a new tag. A trapdoored cassette passes its
trapdoor on to its mutant, and the runner enters the new tag in its ledger,
a file no organism reads.

Keys (spec §4.6). The runner holds every key and writes none. Its root
certifies one notary a generation; that notary certifies each organism's key
and cassette; and each organism gets a fresh key at birth, at its cassette's
strength and never under 8 bits. A genome carries only its cassette, its
public key, its certificate and its seal.
"""
import copy
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from immune import (MAX_BITS, MIN_KEY_BITS, ORG_HEIGHT, SCHEMES, STEP, MerkleKey, birth_certificate, budget_bits,
                    cassette, notary_certificate, register_notary, required_bits, seal, sig_bytes)

ARMS = ("none", "vertical", "horizontal", "both", "sham", "fixed", "peace")
INHERITS = {"vertical", "both", "sham", "fixed", "peace"}   # a child starts from its parent's current cassette
CHANNEL = {"horizontal", "both", "sham"}                    # cassettes pass between organisms
ATTACKED = set(ARMS) - {"peace"}                            # the attacker comes
MEMORY_CAP = 32    # the most exemplars a memory holds, as in world_net.py


def root_height(gens):
    """The root's height: 2**height leaves, more than the `gens` notaries it certifies, one a generation."""
    return max(1, gens.bit_length())


def notary_height(K, rounds):
    """A notary's height: room for its generation's busiest case, and one level more.

    A generation has at most max(10, 3·max(3, K)) organisms: ten founders, or
    the broods of up to max(3, K) survivors. Its notary certifies at most one
    birth for each, and in every round an install and a revert for each. The
    extra level is headroom: generation 0's notary also certifies the founders.
    """
    return math.ceil(math.log2((1 + 2 * rounds) * max(10, 3 * max(3, K)))) + 1


@dataclass(frozen=True)
class ImmuneParams:
    """What an immune run is set to. The defaults are the values fixed a priori (spec §5.5)."""
    arm: str
    attack_rate: float = 0.3          # a: the chance that an organism is attacked in a round
    rounds: int = 3                   # R: attack rounds a generation
    b0: float = 8.0                   # the attacker's budget in bits at generation 0
    double_every: float = 3.0         # N: the budget doubles every N generations
    quantum_gen: int = 15             # T_Q: the first generation of the quantum era
    quantum_ramp: int = 0             # generations over which quantum attacks take over; 0 is a cliff
    forge_rate: float | None = None   # f: the chance of a forged offer; None means f = a
    breach_loss: float = 0.2          # λ: the share of its energy a breach takes
    breach_poison: int = 2            # m_p: wrong-labelled exemplars a breach puts in memory
    upkeep: float = 0.05              # c_u: energy per byte of a cassette's signature, each life
    offer_cost: int = 1               # c_d: what a donor pays per offer
    bits_mu: float = 0.2              # the chance at birth that a cassette's bits move
    scheme_mu: float = 0.05           # the chance at birth that its scheme changes
    gens: int = 30                    # generations in the run: they size the root and the fixed cassette
    K: int = 12                       # the population target: it sizes the notary

    def __post_init__(self):
        if self.arm not in ARMS:
            raise ValueError("an arm is one of %s, not %r" % (ARMS, self.arm))


class ImmuneWorld:
    """The immune side of one run: its keys, notaries, cassettes and trapdoors.

    Built once `vocab` is known, with world_net's kin rule and the path of the
    trapdoor ledger, which it creates empty. Then begin(0), and found(root)
    before the root is written; begin(gen) at the top of every generation;
    bear() at every birth, before the child is written; reseal() after a hunt
    and after a life; and upkeep() once a life.
    """

    def __init__(self, params, seed, vocab, kin, ledger):
        p = self.params = params
        self.vocab, self.kin, self.ledger = vocab, kin, Path(ledger)
        self.forge_rate = p.attack_rate if p.forge_rate is None else p.forge_rate
        self.rng = np.random.default_rng([seed, 0x1AA])
        self.sealing_key = self.rng.bytes(32)
        self.root = MerkleKey(self.rng.bytes(32), 256, root_height(p.gens))
        self.founder = cassette("classical", required_bits(budget_bits(0, p.b0, p.double_every), False),
                                self.rng.bytes(8).hex())
        self.fixed_cassette = cassette("hash", required_bits(budget_bits(p.gens - 1, p.b0, p.double_every), True),
                                       self.rng.bytes(8).hex())
        self.trapdoors = set()
        self.registry = {}      # every notary's public key and height, by generation, as offer_valid reads them
        self.notary = None      # the notary of generation `gen`, the one begun last; older ones are dropped
        self.gen = None
        self.keys = {}          # every organism's key, by id: in the runner's memory only
        self.sealed = {}        # every organism's memory as last sealed, by id
        self.tallies = Counter()
        self.ledger.write_text("", encoding="utf-8")

    def begin(self, gen):
        """Open generation `gen`: its own notary, certified by the root, the first time; always, fresh tallies."""
        if gen not in self.registry:
            height = notary_height(self.params.K, self.params.rounds)
            self.notary, self.gen = MerkleKey(self.rng.bytes(32), 256, height), gen
            cert = notary_certificate(self.root, gen, self.notary.public, height)
            registered = register_notary(self.registry, cert, self.root.public, self.root.height)
            assert registered, "the root's certificate for notary %r does not verify" % (gen,)
        self.tallies = Counter()

    def found(self, genome):
        """Give the root founder its immune record: the founder's cassette, or the fixed one in `fixed`."""
        return self._issue(genome, self.fixed_cassette if self.params.arm == "fixed" else self.founder, self.gen)

    def bear(self, parent, child, gen):
        """Give `child`, born to `parent` in generation `gen`, an immune record of its own; returns `child`.

        The cassette is the parent's current one where the arm inherits, and
        the founder's elsewhere. Except in `fixed` it then mutates, and a
        change gets a new tag, trapdoored if the old one was. A step that
        clipping takes back is no change, and the tag stays. The record is a
        new dict: write_child copies a genome shallowly, so the record the
        child arrives with is still its parent's, and it is left alone.
        """
        p = self.params
        source = parent["immune"] if p.arm in INHERITS else self.founder
        scheme, bits, tag = source["scheme"], source["bits"], source["tag"]
        if p.arm != "fixed":
            u = self.rng.random(2)
            if u[0] < p.bits_mu:
                bits = min(MAX_BITS, max(0, bits + int(self.rng.choice([-STEP, STEP]))))
            if u[1] < p.scheme_mu:
                scheme = str(self.rng.choice([s for s in SCHEMES if s != scheme]))
            if (scheme, bits) != (source["scheme"], source["bits"]):
                tag = self.rng.bytes(8).hex()
                if source["tag"] in self.trapdoors:
                    self._trapdoor(gen, tag, source["tag"])
        return self._issue(child, cassette(scheme, bits, tag), gen)

    def reseal(self, genome):
        """Seal `genome` as it is now, and remember its memory as sealed: after a breach, only that is kept."""
        genome["immune"]["seal"] = seal(genome, self.sealing_key)
        self.sealed[genome["id"]] = copy.deepcopy(genome["memory"])

    def upkeep(self, genome):
        """One life's upkeep of `genome`'s cassette, in whole energy: c_u times one signature's bytes. Tallied."""
        record = genome["immune"]
        cost = round(self.params.upkeep * sig_bytes(record["scheme"], record["bits"]))
        self.tallies["imm_costs"] += cost
        return cost

    def config(self):
        """Every parameter, the forge rate resolved, and what the run's cassettes and keys were made with."""
        p = self.params
        return dict(asdict(p), forge_rate=self.forge_rate, founder=dict(self.founder),
                    fixed_cassette=dict(self.fixed_cassette), root_public=self.root.public.hex(),
                    notary_height=notary_height(p.K, p.rounds), org_height=ORG_HEIGHT, seal="hmac-sha256")

    def _issue(self, genome, cas, gen):
        """Give `genome` cassette `cas`, a fresh key that notary `gen` certifies, and a seal; returns `genome`.

        Only the notary of the generation begun last is in hand.
        """
        if self.notary is None or gen != self.gen:
            raise ValueError("generation %r has not begun, or is over: its notary is not in hand" % (gen,))
        key = MerkleKey(self.rng.bytes(32), max(cas["bits"], MIN_KEY_BITS), ORG_HEIGHT)
        self.keys[genome["id"]] = key
        genome["immune"] = dict(cas, pub=key.public.hex(),
                                cert=birth_certificate(self.notary, gen, genome["id"], key.public, cas))
        self.reseal(genome)
        return genome

    def _trapdoor(self, gen, tag, source):
        """Enter `tag` among the trapdoors, and in the ledger as one JSON line: when, and from which tag."""
        self.trapdoors.add(tag)
        with open(self.ledger, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"gen": gen, "tag": tag, "from": source}) + "\n")
