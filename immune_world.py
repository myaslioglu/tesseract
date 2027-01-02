#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""immune_world.py — what the world does to organisms: keys, a notary a generation, births, and the rounds.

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
two. A cassette that changed gets a new tag. A trapdoor survives the change,
as a backdoor survives a new release: the runner enters the mutant's tag among
the trapdoors too (the user's ruling on R10, 2026-12-16). The ledger keeps
forgeries only; a trapdoor's descent shows in each record's imm_trapdoor.

Keys (spec §4.6). The runner holds every key and writes none. Its root
certifies one notary a generation; that notary certifies each organism's key
and cassette; and each organism gets a fresh key at birth, at its cassette's
strength and never under 8 bits. A genome carries only its cassette, its
public key, its certificate and its seal.

The rounds (spec §4.2–4.3) come after predation and before any life, R of
them a generation: an attack, a self-check and, where the channel is open,
offers. The attacker's budget is b(t) bits, and an attack breaks a cassette
with probability two to the shortfall. A breach moves a share λ of what
energy an organism has above zero into a sink no organism gains from, and
slips m_p exemplars with wrong answers into its memory, unsealed. The
self-check after every attack finds each breach by the seal: the organism
keeps of its memory only what it was sealed with, a cassette installed this
generation gives way to the one it was born with, and it becomes competent,
open to another's cassette. So no poison outlasts the rounds, to reach a life
or a child.

The channel (spec §4.4–4.5) moves nothing but a cassette. After each
self-check every resister offers its own, signed with its own key, to an
organism not its kin, and pays c_d. A competent organism takes the first
valid offer, in an order drawn at random, whose tag is not its own: it pays
one life's upkeep of that cassette, c_r, and installs it under a new key,
except in `sham`, where it pays and ignores it. The forger writes to each
competent organism with chance f, in the name of another member drawn at
random. It offers hash at the bits a careful defender carries now, under a
tag it enters among the trapdoors, and its signature holds only if an attack
on that member's cassette breaks it: then it signs with a copy of the
member's key. Once the recipient has taken an offer or none, the runner
writes the forgery in its ledger, a file no organism reads: to whom it went,
whom it impersonated and with what cassette, whether that cassette was
trapdoored, whether that key was broken, and whether the forgery was
accepted.
"""
import copy
import json
import math
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from immune import (MAX_BITS, MIN_KEY_BITS, ORG_HEIGHT, SCHEMES, STEP, MerkleKey, birth_certificate,
                    break_probability, budget_bits, canonical, cassette, effective_bits, make_offer,
                    notary_certificate, offer_valid, quantum_share, register_notary, required_bits, seal,
                    seal_holds, sig_bytes)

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


def _as_sealed(memory, sealed):
    """The items of `memory` that `sealed` holds, in memory's order, none kept more often than `sealed` has it."""
    left = Counter(canonical(x) for x in sealed)
    kept = []
    for x in memory:
        key = canonical(x)
        if left[key]:
            left[key] -= 1
            kept.append(x)
    return kept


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
    """The immune side of one run: its keys, notaries, cassettes and trapdoors, and each generation's books.

    Built once `vocab` is known, with world_net's kin rule and the path of the
    trapdoor ledger, which it creates empty. Then begin(0), and found(root)
    before the root is written; begin(gen) at the top of every generation;
    bear() at every birth, before the child is written; reseal() after a hunt
    and after a life; rounds() after predation and before any life; upkeep()
    once a life; and organism_fields() and generation_fields() for the records.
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
        self.birth = {}         # in the rounds, by id: the cassette an organism began them with,
        self.competent = {}     # whether it is open to another's cassette (breached, and none taken since),
        self.installed = {}     # and whether it holds a cassette installed this generation
        self._fresh_books()
        self.ledger.write_text("", encoding="utf-8")

    def begin(self, gen):
        """Open generation `gen`: its own notary, certified by the root, the first time; always, fresh books."""
        if gen not in self.registry:
            height = notary_height(self.params.K, self.params.rounds)
            self.notary, self.gen = MerkleKey(self.rng.bytes(32), 256, height), gen
            cert = notary_certificate(self.root, gen, self.notary.public, height)
            registered = register_notary(self.registry, cert, self.root.public, self.root.height)
            assert registered, "the root's certificate for notary %r does not verify" % (gen,)
        self._fresh_books()

    def found(self, genome):
        """Give the root founder its immune record: the founder's cassette, or the fixed one in `fixed`."""
        return self._issue(genome, self.fixed_cassette if self.params.arm == "fixed" else self.founder, self.gen)

    def bear(self, parent, child, gen):
        """Give `child`, born to `parent` in generation `gen`, an immune record of its own; returns `child`.

        The cassette is the parent's current one where the arm inherits, and
        the founder's elsewhere. Except in `fixed` it then mutates, and a
        change gets a new tag, trapdoored if the old one was: a backdoor
        survives a change of design (the user's ruling on R10). A step that
        clipping takes back is no change, and the tag stays, with its
        trapdoor if it has one. The
        record is a new dict: write_child copies a genome shallowly, so the
        record the child arrives with is still its parent's, and it is left
        alone.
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
                if source["tag"] in self.trapdoors:          # the backdoor comes along (the user's ruling on R10)
                    self.trapdoors.add(tag)
        return self._issue(child, cassette(scheme, bits, tag), gen)

    def rounds(self, gen, files, gmap, energy, exemplars):
        """Generation `gen`'s rounds of attack, self-check and offers, after predation and before any life.

        `files` name the organisms, in order; `gmap` holds their genomes and
        `energy` their energy, by file, and both change in place.
        `exemplars(n, rng)` gives n items `[sequence, answer]` of the
        generation's task, drawn from `rng`, which is always the immune stream.

        First the set-up: the cassette each organism holds now is the one it
        was born with, none is competent or holds an install, and organisms no
        longer present lose their keys and sealed memories. Then each of the R
        rounds takes three steps (spec §4.2–4.3):

          1. attack, in every arm but peace. In file order each organism is
             attacked with chance a; the attack is quantum with the era's
             share, and it breaks the cassette with probability two to the
             shortfall. A breach moves round(λ · max(energy, 0)) into the sink
             and slips m_p exemplars with wrong answers into memory, the oldest
             giving way, without a reseal. An organism attacked and not
             breached is a resister of the round;
          2. the self-check, which finds the round's breaches by the seal;
          3. offers, where the channel is open.
        """
        p = self.params
        records = {gmap[f]["id"]: gmap[f]["immune"] for f in files}
        for book in (self.keys, self.sealed):
            for oid in book.keys() - records.keys():
                del book[oid]
        self.birth = {oid: cassette(r["scheme"], r["bits"], r["tag"]) for oid, r in records.items()}
        self.competent = dict.fromkeys(records, False)
        self.installed = dict.fromkeys(records, False)
        budget = budget_bits(gen, p.b0, p.double_every)
        share = quantum_share(gen, p.quantum_gen, p.quantum_ramp)
        targets = files if p.arm in ATTACKED else []              # in peace the attacker never comes
        for rnd in range(p.rounds):
            resisters = []
            for f in targets:
                if self.rng.random() >= p.attack_rate:
                    continue
                genome = gmap[f]
                record = genome["immune"]
                quantum = self.rng.random() < share
                k_eff = effective_bits(record["scheme"], record["bits"], quantum, record["tag"] in self.trapdoors)
                self._tally(genome, "attacks", "attacked")
                if self.rng.random() < break_probability(budget, k_eff):
                    self._breach(genome, f, energy, exemplars)
                else:
                    resisters.append(f)
            self._self_check(gen, files, gmap)
            if p.arm in CHANNEL:
                self._offer_step(gen, rnd, resisters, files, gmap, energy)
        self.census = self._census([gmap[f]["immune"] for f in files])

    def reseal(self, genome):
        """Seal `genome` as it is now, and remember its memory as sealed: after a breach, only that is kept."""
        genome["immune"]["seal"] = seal(genome, self.sealing_key)
        self.sealed[genome["id"]] = copy.deepcopy(genome["memory"])

    def upkeep(self, genome):
        """One life's upkeep of `genome`'s cassette, in whole energy: c_u times one signature's bytes.

        Tallied for the generation and for the organism.
        """
        record = genome["immune"]
        cost = round(self.params.upkeep * sig_bytes(record["scheme"], record["bits"]))
        self._tally(genome, "imm_costs", "imm_cost", cost)
        return cost

    def organism_fields(self, genome):
        """What an organism's record adds: its cassette, whether its tag is a trapdoor, and its counts.

        The organism never learns imm_trapdoor. The counts are this
        generation's. forged_installed counts the forged cassettes it
        installed, none in `sham`, where nothing is; imm_cost is its immune
        costs, and imm_loss what breaches took from it, in whole energy.
        """
        record, marks = genome["immune"], self.marks.get(genome["id"], Counter())
        return {"imm_scheme": record["scheme"], "imm_bits": record["bits"], "imm_tag": record["tag"],
                "imm_trapdoor": record["tag"] in self.trapdoors,
                **{k: marks[k] for k in ("attacked", "breached", "detected", "offered", "received", "installed",
                                         "forged_in", "forged_installed", "imm_cost", "imm_loss")}}

    def generation_fields(self):
        """What a generation's record adds: the attacker, the generation's counts, and its cassettes.

        b is the attacker's budget in bits, to 4 places. free_breaches counts
        the breaches that took no energy, and sink what the others took.
        competent counts the organisms competent at least once. mean_bits,
        scheme_hist and trapdoored describe the cassettes after the last
        round.
        """
        p, t = self.params, self.tallies
        return {"b": round(budget_bits(self.gen, p.b0, p.double_every), 4),
                "quantum_share": quantum_share(self.gen, p.quantum_gen, p.quantum_ramp),
                "attacks": t["attacks"], "breaches": t["breaches"], "free_breaches": t["free_breaches"],
                "detected": t["detected"],
                "offers": t["offers"], "starved": t["starved"], "competent": len(self.were_competent),
                "accepted": t["accepted"], "installs": t["installs"], "reverts": t["reverts"],
                "forgeries": t["forgeries"], "forgeries_accepted": t["forgeries_accepted"],
                "sink": t["sink"], "imm_costs": t["imm_costs"], **self.census}

    def config(self):
        """Every parameter, the forge rate resolved, and what the run's cassettes and keys were made with."""
        p = self.params
        return dict(asdict(p), forge_rate=self.forge_rate, founder=dict(self.founder),
                    fixed_cassette=dict(self.fixed_cassette), root_public=self.root.public.hex(),
                    notary_height=notary_height(p.K, p.rounds), org_height=ORG_HEIGHT, seal="hmac-sha256")

    def _breach(self, genome, f, energy, exemplars):
        """Breach `genome`, in file `f`: some of its energy goes into the sink, and poison into its memory.

        The sink takes round(λ · max(energy, 0)), which is the organism's
        imm_loss as well; a breach that takes nothing is one of the
        generation's free_breaches. Memory takes m_p exemplars of the task,
        and keeps its last MEMORY_CAP items; it is not resealed. A poisoned
        exemplar keeps its sequence, and its answer y becomes
        (y + 1 + k) % vocab, with k drawn from 0 .. vocab − 2: always wrong.
        """
        p = self.params
        loss = round(p.breach_loss * max(energy[f], 0))
        energy[f] -= loss
        self._tally(genome, "sink", "imm_loss", loss)
        if not loss:
            self.tallies["free_breaches"] += 1
        self._tally(genome, "breaches", "breached")
        poison = [[[int(v) for v in seq], (int(y) + 1 + int(self.rng.integers(self.vocab - 1))) % self.vocab]
                  for seq, y in exemplars(p.breach_poison, self.rng)]
        genome["memory"] = (genome["memory"] + poison)[-MEMORY_CAP:]

    def _self_check(self, gen, files, gmap):
        """Every organism checks its seal; one that fails was breached since it was last sealed (spec §4.2).

        It keeps of its memory only what it was last sealed with, counted as a
        multiset and in the order it has: the poison goes, and what the poison
        displaced stays lost. If it holds a cassette installed this generation,
        it goes back to the one it was born with, under a new key and
        certificate. It becomes competent, and is sealed as it now is.
        """
        for f in files:
            genome = gmap[f]
            if seal_holds(genome, self.sealing_key):
                continue
            oid = genome["id"]
            self._tally(genome, "detected", "detected")
            genome["memory"] = _as_sealed(genome["memory"], self.sealed[oid])
            if self.installed[oid]:
                self.installed[oid] = False
                self.tallies["reverts"] += 1
                self._issue(genome, self.birth[oid], gen)          # a new key and certificate, then the seal
            else:
                self.reseal(genome)
            self.competent[oid] = True
            self.were_competent.add(oid)

    def _offer_step(self, gen, rnd, resisters, files, gmap, energy):
        """Round `rnd`'s offers, where the channel is open: the `resisters`' own, the forger's, and their uptake.

        Only a cassette moves (spec §4.4–4.5). First each resister, in file
        order, offers its own cassette, signed with its own key and carrying
        its certificate, to an organism drawn at random from those not its
        kin, and pays c_d for it; a resister with only kin around is starved,
        and pays nothing. Then the forger writes, with chance f, to each
        competent organism in file order (_forge). Last, every organism counts
        what it received, and a competent one may take one offer (_uptake).
        With that each forgery's delivery is settled, and it goes into the
        ledger, accepted or not.
        """
        # By file: (forgery, offer) pairs, in the order they were sent. forgery is None for an honest offer; for a
        # forged one it is the line the ledger will hold, all but whether the offer was accepted.
        inbox = defaultdict(list)
        for d in resisters:
            donor = gmap[d]
            strangers = [x for x in files if x != d and not self.kin(donor, gmap[x])]
            if not strangers:
                self.tallies["starved"] += 1
                continue
            x = strangers[int(self.rng.integers(len(strangers)))]
            record = donor["immune"]
            offer = make_offer(self.keys[donor["id"]], record["cert"], record, gmap[x]["id"], gen, rnd)
            inbox[x].append((None, offer))
            self._tally(donor, "offers", "offered")
            self._charge(donor, d, energy, self.params.offer_cost)
        for c in files:
            target, members = gmap[c], [gmap[x] for x in files if x != c]
            if self.competent[target["id"]] and members and self.rng.random() < self.forge_rate:
                inbox[c].append(self._forge(gen, rnd, target["id"], members))
                self._tally(target, "forgeries", "forged_in")
        for f in files:
            if f in inbox:
                taken = self._uptake(gen, rnd, gmap[f], f, inbox[f], energy)
                self._to_ledger([dict(line, accepted=offer is taken) for line, offer in inbox[f] if line is not None])

    def _forge(self, gen, rnd, recipient, members):
        """The forger's offer to `recipient` in round `rnd`, in the name of one of `members` drawn at random.

        An attack on that member's cassette, quantum with the era's share,
        decides whether the forger holds its key. Either way the offer carries
        the member's certificate and declares hash at the bits a careful
        defender carries now, under a new tag that goes among the trapdoors.
        It is signed with a copy of the member's key if the attack broke it,
        so the owner's leaves stay unspent, and with a throwaway key of the
        same strength if not, so it fails offer_valid.

        Returns (line, offer): the offer, and its ledger line but for
        `accepted`, which its delivery settles. The line holds what the
        planned analysis reads (spec §5.3, forgeries by scheme): the
        generation, round and tag, the recipient, the member impersonated,
        the scheme and bits it held then and whether its tag was a trapdoor
        then (a forgery in the name of a trapdoored member succeeds through
        the trapdoor, whatever its scheme), and whether its key was broken.
        """
        p = self.params
        member = members[int(self.rng.integers(len(members)))]
        record = member["immune"]
        trapdoored = record["tag"] in self.trapdoors        # before the lure's tag joins them
        budget = budget_bits(gen, p.b0, p.double_every)
        quantum = self.rng.random() < quantum_share(gen, p.quantum_gen, p.quantum_ramp)
        k_eff = effective_bits(record["scheme"], record["bits"], quantum, trapdoored)
        broken = bool(self.rng.random() < break_probability(budget, k_eff))
        lure = cassette("hash", required_bits(budget, gen >= p.quantum_gen), self.rng.bytes(8).hex())
        self.trapdoors.add(lure["tag"])
        key = self.keys[member["id"]]
        key = key.copy() if broken else MerkleKey(self.rng.bytes(32), key.bits, ORG_HEIGHT)
        line = {"gen": int(gen), "round": int(rnd), "tag": lure["tag"], "recipient": recipient,
                "impersonated": member["id"], "impersonated_scheme": record["scheme"],
                "impersonated_bits": int(record["bits"]), "impersonated_trapdoored": trapdoored, "broke": broken}
        return line, make_offer(key, record["cert"], lure, recipient, gen, rnd)

    def _uptake(self, gen, rnd, genome, f, mail, energy):
        """`genome`, in file `f`, counts the offers of `mail`, (forgery, offer) pairs; if competent, it takes one.

        It walks them in an order drawn at random and takes the first that
        offer_valid passes and whose tag is not its own. Taking it costs one
        life's upkeep of that cassette, rounded up and at least 1 (c_r).
        Except in `sham`, where what is taken is ignored, the cassette is
        installed under a new key and certificate, and sealed. Either way the
        organism is no longer competent. Returns the offer taken, or None.
        """
        p, oid, own = self.params, genome["id"], genome["immune"]["tag"]
        self.marks[oid]["received"] += len(mail)    # its own count only: the generation's is offers + forgeries
        if not self.competent[oid]:
            return None
        for i in self.rng.permutation(len(mail)):
            forgery, offer = mail[i]
            if offer_valid(offer, self.registry, oid, gen, rnd) and offer["cassette"]["tag"] != own:
                break
        else:
            return None                                             # nothing it may take
        cas = offer["cassette"]
        self._charge(genome, f, energy, max(1, math.ceil(p.upkeep * sig_bytes(cas["scheme"], cas["bits"]))))
        self.tallies["accepted"] += 1
        if forgery is not None:
            self.tallies["forgeries_accepted"] += 1
        if p.arm != "sham":
            self._issue(genome, cas, gen)                           # a new key and certificate, then the seal
            self.installed[oid] = True
            self._tally(genome, "installs", "installed")
            if forgery is not None:
                self.marks[oid]["forged_installed"] += 1
        self.competent[oid] = False
        return offer

    def _charge(self, genome, f, energy, cost):
        """Take `cost` from the energy of `genome`, in file `f`, and count it among the immune costs."""
        energy[f] -= cost
        self._tally(genome, "imm_costs", "imm_cost", cost)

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

    def _to_ledger(self, lines):
        """Append `lines`, forgeries whose delivery is settled, to the ledger: one JSON line each, plain values."""
        if lines:
            with open(self.ledger, "a", encoding="utf-8") as fh:
                fh.writelines(json.dumps(line) + "\n" for line in lines)

    def _tally(self, genome, total, own, n=1):
        """Count `n` in the generation's `total` and in `genome`'s own `own`, so that the two always add up."""
        self.tallies[total] += n
        self.marks[genome["id"]][own] += n

    def _census(self, records):
        """mean_bits, scheme_hist and trapdoored over the cassettes of `records`; mean_bits is None over none."""
        bits = [r["bits"] for r in records]
        return {"mean_bits": round(sum(bits) / len(bits), 2) if bits else None,
                "scheme_hist": {s: sum(r["scheme"] == s for r in records) for s in SCHEMES},
                "trapdoored": sum(r["tag"] in self.trapdoors for r in records)}

    def _fresh_books(self):
        """Open a generation's books, empty: what its records will report."""
        self.tallies = Counter()            # the generation's counts
        self.marks = defaultdict(Counter)   # each organism's own counts, by id
        self.were_competent = set()         # the ids of organisms competent at least once
        self.census = self._census([])      # the cassettes after the last round: none yet
