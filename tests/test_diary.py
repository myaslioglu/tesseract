"""The diary: a run told as a page, from what the beings recorded and nothing else."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import diary                                              # noqa: E402
import beings                                             # noqa: E402
from beings import ARMS, World                            # noqa: E402
from mind import CHOICES, DRIVES, SENSES                   # noqa: E402


def Params(**changed):
    """The numbers of the world, with founders that studied one day and not twelve: a world is made ten times faster."""
    return beings.Params(**dict(dict(founder_blocks=1), **changed))


def entry(day, choice="feed", by="instinct", drive="hunger", lesson=None, energy=20.0, kept=None, came=None, **senses):
    base = dict.fromkeys(SENSES, 0.0)
    base.update({"seal": 1.0}, **senses)
    return {"day": day, "id": "b0001", "choice": choice, "by": by, "drive": drive, "lesson": lesson, "energy": energy,
            "wellbeing": 0.0, "kept": kept, "came": came, "senses": base, "drives": [0] * 7, "margin": 0.1}


LIFE = {"id": "b0001", "name": "Ada", "parent": "", "generation": 1, "born": 0, "died": 50, "cause": "old age",
        "children": ["b0002"], "skills": {}}


class Words(unittest.TestCase):
    def test_both_languages_have_every_word(self):
        for lang in ("tr", "en"):
            words = diary.WORDS[lang]
            for table, names in (("choice", CHOICES), ("doing", CHOICES), ("noun", CHOICES), ("drive", DRIVES), ("meets", DRIVES),
                                 ("a_little", DRIVES), ("better", DRIVES), ("less", DRIVES), ("fails", DRIVES), ("cause", ("old age", "starved", "killed", "alive")), ("arm", ARMS),
                                 ("by", ("rule", "rota", "lot"))):
                for name in names:
                    self.assertTrue(words[table].get(name, "").strip(), "%s %s %s" % (lang, table, name))
        self.assertEqual(set(diary.WORDS["tr"]), set(diary.WORDS["en"]))


class Days(unittest.TestCase):
    def tell(self, *entries, lang="en"):
        return [text for _, text in diary.tell(LIFE, list(entries), {"b0002": "Lale"}, lang)]

    def test_a_day_is_told_as_it_was_recorded(self):
        cases = [
            (entry(3), "I feed: I am hungry", "besleniyorum: açım"),
            (entry(3, "rest", "judgement", "danger", ["rest", "danger", True, False, 0.9]),
             "I rest: there is danger; I have learned that here resting keeps me safe",
             "dinleniyorum: tehlike var; öğrendim, burada dinlenmek koruyor"),
            (entry(3, "rest", "judgement", "danger", ["rest", "danger", True, True, 0.3]),
             "I rest: there is danger; my line knows that here resting keeps me a little safer",
             "dinleniyorum: tehlike var; soyumdan biliyorum, burada dinlenmek biraz koruyor"),
            (entry(3, "feed", "judgement", "hunger", ["feed", "hunger", True, False, 1.3]),
             "I feed: I am hungry; I have learned that here feeding fills me better than instinct says",
             "besleniyorum: açım; öğrendim, burada beslenmek içgüdümün dediğinden iyi doyuruyor"),
            (entry(3, "feed", "judgement", "hunger", ["guard", "danger", False, False, 0.1]),
             "I feed: I am hungry; I have learned that here standing guard hardly keeps me safe",
             "besleniyorum: açım; öğrendim, burada nöbet tutmak pek korumuyor"),
            (entry(3, "feed", "judgement", "hunger", ["rest", "weary", False, True, 0.75]),
             "I feed: I am hungry; my line knows that here resting restores me less than instinct says",
             "besleniyorum: açım; soyumdan biliyorum, burada dinlenmek içgüdümün dediğinden az dinlendiriyor"),
            (entry(3, "study", "idle", ""), "I study: nothing presses me", "çalışıyorum: beni zorlayan bir şey yok"),
            (entry(3, "rest", "whim", "weary"), "I rest: a whim", "dinleniyorum: içimden öyle geldi"),
            (entry(3, "feed", "rule", "hunger"), "I feed: the rule says so", "besleniyorum: kural böyle"),
        ]
        for row, en, tr in cases:
            self.assertEqual(self.tell(row)[0], en)
            self.assertEqual(self.tell(row, lang="tr")[0], tr)

    def test_what_came_to_nothing_is_not_told_as_done(self):
        cases = [(entry(3, "breed", drive="urge", came="b0002"), "I have a child: I want a child", "çocuk yapıyorum: çocuk istiyorum"),
                 (entry(3, "breed", drive="urge"), "I went to have a child, but the hive has no place left",
                  "çocuk yapacaktım ama kovanda yer kalmamış"),
                 (entry(3, "breed", "idle", ""), "I went to have a child, but the hive has no place left: nothing presses me",
                  "çocuk yapacaktım ama kovanda yer kalmamış: beni zorlayan bir şey yok"),
                 (entry(3, "help", drive="care", came="b0002"), "I help: someone is in need", "yardım ediyorum: birinin derdi var"),
                 (entry(3, "help", drive="care"), "I went to help, but the need was met already",
                  "yardıma gittim ama ihtiyaç çoktan karşılanmış")]
        for row, en, tr in cases:
            self.assertEqual((self.tell(row)[0], self.tell(row, lang="tr")[0]), (en, tr))

    def test_the_same_days_are_told_once(self):
        lines = diary.tell(LIFE, [entry(3), entry(4), entry(5), entry(6, "rest", drive="weary")], {}, "en")
        self.assertEqual([d for d, _ in lines][:2], ["3–5", "6"])

    def test_what_happened_to_it_is_told(self):
        days = [entry(3), entry(4, "repair", drive="hurt", seal=0.0, attacked=1.0, kept=False), entry(5)]
        text = " | ".join(self.tell(*days))
        self.assertIn("I was attacked, and my seal is broken", text)
        self.assertIn("I was attacked, but it was kept out", " | ".join(self.tell(entry(3, attacked=1.0, kept=True))))
        self.assertIn("I was attacked, but it was kept out", " | ".join(self.tell(entry(3, seal=0.0, attacked=1.0, kept=True))))
        life = dict(LIFE, births={5: "Lale"})
        self.assertIn("a child is born to me: Lale", " | ".join(t for _, t in diary.tell(life, days, {"b0002": "Lale"}, "en")))
        self.assertIn("I die of old age", self.tell(entry(50))[-1])
        wise = dict(LIFE, knows="rest")
        self.assertEqual(diary.tell(wise, [entry(50)], {}, "en")[-2][1], "what I believed: here resting shelters best from a storm")
        child = dict(LIFE, born=2, parent="b0009")
        self.assertEqual(diary.tell(child, [entry(3)], {"b0009": "Umut"}, "en")[0], ("2", "I am born, child of Umut"))
        self.assertEqual(diary.tell(child, [entry(3)], {"b0009": "Umut"}, "tr")[0], ("2", "doğdum, beni Umut dünyaya getirdi"))


class Page(unittest.TestCase):
    def page(self, days=30, lang=None, **params):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        World(Params(**params), 7, "whole").run(days, Path(tmp.name), choices=True)
        return diary.write(Path(tmp.name), lang).read_text(encoding="utf-8")

    def test_the_page_needs_nothing_from_outside(self):
        html = self.page()
        self.assertFalse(re.search(r"(?i)https?:|src\s*=|@import|url\(|<link", html))
        self.assertIn('data-lang="tr"', html)
        self.assertIn('data-lang="en"', html)

    def test_the_page_can_be_told_which_language_to_open_in(self):
        self.assertTrue('"lang":null' in self.page(days=5))      # then the reader's browser says
        self.assertTrue('"lang":"tr"' in self.page(days=5, lang="tr"))

    def test_the_page_lives_where_nothing_can_be_remembered(self):
        # a page shown inside another one may not touch localStorage: every use of it has to be guarded
        for line in self.page(days=5).splitlines():
            if "localStorage" in line:
                self.assertRegex(line, r"try \{[^}]*localStorage")

    def test_every_attack_of_a_real_run_is_told(self):
        with tempfile.TemporaryDirectory() as tmp:
            World(Params(storm_start=0.5, attack=0.5), 7, "whole").run(20, Path(tmp), choices=True)
            _, days, lives, by_being = diary.read(tmp)
        felt = sum(r["senses"]["attacked"] == 1 for rows in by_being.values() for r in rows)
        words = diary.WORDS["en"]
        told = sum(text in (words["attacked"], words["hurt"]) for life in lives
                   for _, text in diary.tell(life, by_being.get(life["id"], []), {}, "en"))
        hurt = sum(text == words["hurt"] for life in lives for _, text in diary.tell(life, by_being.get(life["id"], []), {}, "en"))
        self.assertGreater(felt, 2)
        self.assertEqual(told, felt)
        self.assertLessEqual(felt, sum(d["attacks"] for d in days))
        lost = sum(d["attacks"] for d in days) - felt                         # of those who did not live to tell, or on the last day
        self.assertTrue(0 < hurt <= sum(d["breaches"] for d in days) <= hurt + lost)

    def test_every_child_told_was_born(self):
        with tempfile.TemporaryDirectory() as tmp:
            World(Params(founder_blocks=12, most=14, income=20.0, supply=30.0), 7, "fixed").run(60, Path(tmp), choices=True)
            _, days, lives, by_being = diary.read(tmp)
        chose = [r for rows in by_being.values() for r in rows if r["choice"] == "breed"]
        births = sum(d["births"] for d in days)
        self.assertTrue(0 < births < len(chose), (births, len(chose)))                       # some found no place
        told = [text for life in lives for _, text in diary.tell(life, by_being.get(life["id"], []), {}, "en")]
        self.assertEqual(sum(t.startswith("I have a child") for t in told), births)

    def data(self, folder):
        text = diary.write(folder).read_text(encoding="utf-8")
        return json.loads(re.search(r"const DATA = (.*), WORDS = ", text).group(1).replace("<\\/", "</"))

    def test_the_page_says_what_is_true_in_this_hive(self):
        nouns, said = {"guard": "standing guard", "study": "studying"}, set()
        for seed in range(1, 12):
            with tempfile.TemporaryDirectory() as tmp:
                w = World(Params(), seed, "whole" if seed % 2 else "told").run(3, Path(tmp), choices=True)
                here = self.data(Path(tmp))["here"]["en"]
            self.assertTrue(here[0].startswith("In this hive %s shelters from a storm. Rest mends %s and study pays %s." % (
                nouns[w.ways.shelter], "quickly" if w.ways.mends > 0.5 else "slowly", "well" if w.ways.pace > 1 else "poorly")), here[0])
            self.assertEqual(here[0].endswith("Nobody tells the beings."), w.arm == "whole")
            self.assertIn("shelter: %s)" % nouns[w.ways.shelter], here[1])
            said.add((w.ways.shelter, w.ways.mends, w.ways.pace))
        self.assertGreater(len(said), 4)

    def test_the_alarm_chart_counts_the_unhurt_in_an_alarm(self):
        with tempfile.TemporaryDirectory() as tmp:
            World(Params(storm_start=0.3), 7, "whole").run(40, Path(tmp), choices=True)
            _, days, _, by_being = diary.read(tmp)
            data = self.data(Path(tmp))
        want = [[0] * 7 for _ in range(8)]
        for rows in by_being.values():
            for r in rows:
                if r["senses"]["alarm"] > 0.3 and r["senses"]["seal"] == 1:
                    want[(r["day"] - 1) * 8 // days[-1]["day"]][CHOICES.index(r["choice"])] += 1
        self.assertEqual(data["alarm"], want)
        self.assertGreater(sum(map(sum, want)), 5)
        self.assertEqual([d[5] for d in data["days"]], [int(d["alarm"] > 0.3) for d in days])

    def test_the_closing_line_is_what_it_believed(self):
        with tempfile.TemporaryDirectory() as tmp:
            World(Params(), 7, "whole").run(70, Path(tmp), choices=True)
            _, _, lives, _ = diary.read(tmp)
            told = self.data(Path(tmp))["beings"]
        lives.sort(key=lambda life: (life["born"], life["id"]))                      # as on the page; two may share a name
        self.assertEqual([b["n"] for b in told], [life["name"] for life in lives])
        for life, being in zip(lives, told):
            best = max(life["beliefs"]["danger"], key=life["beliefs"]["danger"].get)
            lines = [text for _, text in being["t"]["en"]]
            self.assertTrue(any("here %s shelters best" % diary.WORDS["en"]["noun"][best] in t for t in lines), lines[-2:])

    def test_a_colony_that_died_out_is_told(self):
        html = self.page(days=60, upkeep=20.0)
        self.assertTrue(re.search(r"died out on day \d+", html))
        self.assertTrue(re.search(r"\d+\. günde yok oldu", html))

    def test_a_long_run_stays_small(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "config.json").write_text(json.dumps({"arm": "whole", "seed": 1, "days": 400,
                                                         "ways": {"shelter": "rest", "mends": 0.8, "pace": 0.6}}), encoding="utf-8")
            with open(out / "days.jsonl", "w", encoding="utf-8") as fh:
                for d in range(1, 401):
                    fh.write(json.dumps({"day": d, "storm": d % 40 < 8, "richness": [1.0, 0.5, 1.2], "alarm": 0.0,
                                         "choices": dict.fromkeys(CHOICES, 5), "alive": 40, "energy": 20, "births": 0,
                                         "deaths": {}, "breaches": 0, "attacks": 0, "wellbeing": -0.5,
                                         "skill": {"lore": 0.5, "count": 0.5, "recall": 0.5}}) + "\n")
            import gzip
            with gzip.open(out / "choices.jsonl.gz", "wt", encoding="utf-8") as fh, \
                    open(out / "lives.jsonl", "w", encoding="utf-8") as lives:
                for k in range(300):
                    born = (k * 7) % 340
                    for d in range(born + 1, born + 54):
                        fh.write(json.dumps(dict(entry(d, CHOICES[(k + d) % 7], "judgement", DRIVES[(k + d) % 7],
                                                       [CHOICES[(k * d) % 7], DRIVES[d % 7], bool(d % 2), False, 0.5]), id="b%04d" % k)) + "\n")
                    lives.write(json.dumps(dict(LIFE, id="b%04d" % k, born=born, died=born + 53, children=[])) + "\n")
            self.assertLess(diary.write(out).stat().st_size, 20_000_000)


class Selves(unittest.TestCase):
    """The diary of evolve-7: what a being says of itself is what it did, and what the world hides from it is marked."""
    LIFE = dict(LIFE, harmed=[], depth=0, doubt={}, children=[])

    def day(self, day, choice="feed", drive="hunger", by="instinct", look=None, truth=None, me=None, **more):
        me = {"doubt": 0.1, **(me or {})}
        if look is not None:
            me["look"] = {"why": "answers", "ill": False, "foreign": [], "begun": False, "harmed": False, **look}
        return {**entry(day, choice, by, drive, **more), "me": me, "truth": {"poisoned": False, "lied": False, "depth": 0, **(truth or {})}}

    def tell(self, *days, lang="en", arm="whole", **life):
        return [tuple(line) for line in diary.tell({**self.LIFE, **life}, list(days), {"b0009": "Umut"}, lang, arm)]

    def test_what_a_being_says_of_its_look(self):
        poison = {"ill": True, "harmed": True}
        lie = {"why": "trouble", "foreign": [["rest", "weary"], ["guard", "weary"]], "harmed": True}
        cases = [
            (poison, "I look at myself: the world has not changed, something is wrong with me", "I looked at myself: what I know is fading",
             "kendime bakıyorum: dünya değişmedi, bana bir şey olmuş", "kendime baktım: bildiklerim soluyor"),
            (lie, "I look at myself: my tiredness does not pass, something is wrong with me", "I looked at myself: something I believe is not mine; I threw it away",
             "kendime bakıyorum: yorgunluğum geçmiyor, bana bir şey olmuş", "kendime baktım: inandığım bir şey benim değil, onu attım"),
            ({**lie, "ill": True}, "I look at myself: my tiredness does not pass, something is wrong with me",
             "I looked at myself: what I know is fading; and something I believe is not mine, I threw it away",
             "kendime bakıyorum: yorgunluğum geçmiyor, bana bir şey olmuş",
             "kendime baktım: bildiklerim soluyor; inandığım bir şey de benim değil, onu attım"),
            ({}, "I look at myself: the world has not changed, something is wrong with me", "I looked at myself and found nothing",
             "kendime bakıyorum: dünya değişmedi, bana bir şey olmuş", "kendime baktım, bir şey bulamadım"),
            ({"why": "trouble", "begun": True, "harmed": True}, "I look at myself: my tiredness does not pass, something is wrong with me",
             "I cannot trust what I believe. But it is I who doubt. I begin again",
             "kendime bakıyorum: yorgunluğum geçmiyor, bana bir şey olmuş", "bildiklerime güvenemem. Ama kuşkulanan benim. Baştan başlıyorum"),
        ]
        for look, en, en2, tr, tr2 in cases:
            row = self.day(5, "look", "doubt", look=look)
            self.assertEqual([x[1] for x in self.tell(row)][:2], [en, en2])
            self.assertEqual([x[1] for x in self.tell(row, lang="tr")][:2], [tr, tr2])

    def test_it_begins_again_only_when_it_did(self):
        for look in ({}, {"why": "trouble"}, {"ill": True}, {"foreign": [["rest", "weary"]]}):
            for lang, words in (("en", "begin again"), ("tr", "aştan başl")):
                self.assertNotIn(words, " ".join(x[1] for x in self.tell(self.day(5, "look", "doubt", look=look), lang=lang)))

    def test_who_does_not_see_the_others_does_not_speak_of_the_world(self):
        said = self.tell(self.day(5, "look", "doubt", look={}), arm="inward")[0][1]
        self.assertEqual(said, "I look at myself: my answers have fallen")
        self.assertEqual(self.tell(self.day(5, "look", "doubt", "lot", look={}), arm="routine")[0][1], "I look at myself: by lot")
        self.assertEqual(self.tell(self.day(5, "look", "doubt", "rule", look={}), arm="rule", lang="tr")[0][1], "kendime bakıyorum: kural böyle")

    def test_repair_says_why(self):
        repair = self.day(6, "repair", "hurt")
        self.assertEqual(self.tell(repair)[0][1], "I repair myself: I have found what is wrong with me")
        self.assertEqual(self.tell(repair, lang="tr")[0][1], "kendimi onarıyorum: neyim olduğunu buldum")

    def test_a_lie_is_told_as_belief_and_not_as_learned(self):
        row = self.day(6, "guard", "weary", "judgement", lesson=["guard", "weary", True, False, 1.0])
        self.assertEqual(self.tell(row)[0][1], "I stand guard: I am tired; I believe that here standing guard restores me")
        self.assertEqual(self.tell(row, lang="tr")[0][1], "nöbet tutuyorum: yorgunum; inanıyorum ki burada nöbet tutmak dinlendiriyor")
        born = self.day(6, "guard", "weary", "judgement", lesson=["guard", "weary", True, True, 1.0])
        self.assertIn("my line knows that here standing guard restores me", self.tell(born)[0][1])       # so its record says
        learned = self.day(6, "feed", "hunger", "judgement", lesson=["rest", "weary", False, False, 0.4])
        self.assertIn("I have learned that here resting restores me less", self.tell(learned)[0][1])

    def test_the_worlds_truth_is_marked_as_what_it_does_not_know(self):
        harmed = [{"kind": "poison", "day": 5, "found": None}, {"kind": "lie", "day": 7, "found": None, "work": "guard"}]
        lines = self.tell(self.day(5), self.day(7), self.day(9, "look", "doubt", look={"harmed": True}), self.day(12, "look", "doubt", look={}), harmed=harmed)
        marked = [x for x in lines if len(x) == 3]
        self.assertEqual([(x[0], x[1]) for x in marked], [
            ("5", "(quietly poisoned today; it does not know)"),
            ("7", "(quietly made to believe that standing guard takes its tiredness away; it does not know)"),
            ("9", "(it was right: something had been done to it)"), ("12", "(nothing had been done to it)")])
        self.assertTrue(all(len(x) == 2 for x in lines if not x[1].startswith("(")))
        child = self.tell(self.day(3, truth={"lied": True, "depth": 2}), born=2, parent="b0009", lang="tr")
        self.assertIn(("2", "(yanlış bir bilgiyle doğdu: ebeveyni kandırılmıştı)", 1), child)

    def test_no_seal_breaks_in_this_world(self):
        said = " ".join(x[1] for x in self.tell(self.day(4, kept=False)))
        self.assertIn("I was attacked, and it got through", said)
        self.assertNotIn("seal", said)
        self.assertIn("saldırıya uğradım, içeri girdi", " ".join(x[1] for x in self.tell(self.day(4, kept=False), lang="tr")))

    def test_who_is_told_is_not_said_not_to_know(self):
        harmed = [{"kind": "poison", "day": 5, "found": 5}, {"kind": "lie", "day": 7, "found": 7, "work": "guard"}]
        for lang, unknowing, *said in (
                ("en", "does not know", "(quietly poisoned today; the world tells it)", "I repair myself: the world has told me what is wrong",
                 "(quietly made to believe that standing guard takes its tiredness away; the world tells it, and it throws the lie out)"),
                ("tr", "haberi yok", "(bugün gizlice zehirlendi, dünya ona söylüyor)", "kendimi onarıyorum: dünya neyim olduğunu söyledi",
                 "(bugün gizlice kandırıldı: yorgunluğunu nöbet tutmak alır sandı; dünya söyledi, o da attı)")):
            lines = [x[1] for x in self.tell(self.day(5), self.day(6, "repair", "hurt"), self.day(7), harmed=harmed, lang=lang, arm="told")]
            self.assertNotIn(unknowing, " ".join(lines))
            for line in said:
                self.assertIn(line, lines)

    def test_only_who_doubts_says_that_it_is_the_one_who_doubts(self):
        for arm, by, en, tr in (("routine", "lot", "I looked at myself and found nothing; I begin again, by lot", "kendime baktım, bir şey bulamadım; baştan başlıyorum, kura böyle çıktı"),
                                ("rule", "rule", "I looked at myself and found nothing; I begin again, for the rule says so", "kendime baktım, bir şey bulamadım; baştan başlıyorum, kural böyle")):
            row = self.day(5, "look", "doubt", by, look={"why": "trouble", "begun": True})
            self.assertEqual((self.tell(row, arm=arm)[1][1], self.tell(row, arm=arm, lang="tr")[1][1]), (en, tr))
        row = self.day(5, "look", "doubt", look={"why": "trouble", "begun": True, "harmed": False})
        self.assertIn("But it is I who doubt", self.tell(row, arm="sourceless")[1][1])

    def test_what_others_say_is_told_once_while_they_go_on_saying_it(self):
        changed, unlike, answers = ["remembers", "rest"], ["compares", "rest"], ["compares", "answers"]
        days = [self.day(5, me={"said": [changed]}), self.day(6, me={"said": [changed, unlike]}), self.day(7), self.day(8, me={"said": [changed, answers]})]
        for lang, said in (("en", ["the others: you rest otherwise than you used to; you have changed",
                                   "the others: you rest otherwise than we do; you are not like us",
                                   "the others: we answer better; you are not like us"]),
                           ("tr", ["ötekiler: dinlenmen eskisi gibi değil, değişmişsin", "ötekiler: dinlenmen bizimki gibi değil, bize benzemiyorsun",
                                   "ötekiler: biz daha iyi biliyoruz, bize benzemiyorsun"])):
            lines = [(x[0], x[1]) for x in self.tell(*days, lang=lang, arm="company") if x[1].startswith(("the others", "ötekiler"))]
            self.assertEqual(lines, [("5", said[0]), ("6", said[1]), ("8", said[0]), ("8", said[2])])

    def test_advice_and_who_gave_it(self):
        row = self.day(5, "rest", "weary", me={"advice": ["b0009", "rest"]})
        self.assertEqual([x[1] for x in self.tell(row, arm="advised")][:2], ["Umut: resting does me good", "I rest: I am tired"])
        self.assertEqual(self.tell(row, arm="advised", lang="tr")[0][1], "Umut: dinlenmek bana iyi geliyor")
        wrong = self.day(5, "guard", "weary", me={"advice": ["b0009", "guard"]})
        self.assertEqual(self.tell(wrong, arm="advised", lang="tr")[0][1], "Umut: nöbet tutmak bana iyi geliyor")

    def test_a_look_that_others_called(self):
        for who, en, tr in (("remembers", "they tell me that I have changed", "değiştiğimi söylüyorlar"),
                            ("compares", "they tell me that I am not like them", "onlara benzemediğimi söylüyorlar")):
            row = self.day(5, "look", "doubt", look={"why": "trouble", "who": who})
            self.assertEqual(self.tell(row, arm="company")[0][1], "I look at myself: " + en)
            self.assertEqual(self.tell(row, arm="company", lang="tr")[0][1], "kendime bakıyorum: " + tr)

    def test_a_founder_that_came_with_the_lie_had_no_deceived_parent(self):
        lines = self.tell(self.day(1, truth={"lied": True, "depth": 2}), generation=1, born=0, parent=None)
        self.assertIn(("0", "(it came with a lie, as others in this hive did)", 1), lines)

    def test_a_page_of_a_run_in_company(self):
        import mirrors
        with tempfile.TemporaryDirectory() as folder:
            quick = {"answers": 0.5, "trouble": 0.8, "keeps": 1.0, "w": 2.0, "theta": 0.1, "mends": 1.5}
            mirrors.Mirrors(mirrors.Numbers(founder_blocks=2, weary_from=0.4), 5, "company", doubt=[quick], shared=0.5).run(
                30, Path(folder), choices=True)
            page = diary.write(Path(folder)).read_text(encoding="utf-8")
            self.assertIn("does me good", page)
            self.assertIn("bana iyi geliyor", page)

    def test_a_page_of_a_real_run(self):
        import selves
        with tempfile.TemporaryDirectory() as folder:
            quick = {"answers": 0.5, "trouble": 0.8, "keeps": 1.0, "w": 2.0, "theta": 0.1, "mends": 1.5}
            selves.Selves(selves.Numbers(founder_blocks=2, harm_poison=1 / 15, harm_lie=1 / 15), 5, "whole", doubt=[quick]).run(
                40, Path(folder), choices=True)
            page = diary.write(Path(folder)).read_text(encoding="utf-8")
        for words in ("h-self", "What nobody tells them", "Onlara kimsenin söylemediği", "bilinç iddiası değildir", "they claim no consciousness",
                      "quietly poisoned today", "kendime bakıyorum"):
            self.assertTrue(words in page, words)
        self.assertFalse("http" in page.replace("http-equiv", ""))

    def test_every_arm_of_evolve_7_has_its_words(self):
        import mirrors
        import selves
        for lang in ("en", "tr"):
            self.assertEqual(set(diary.SELVES[lang]["arm"]), set(selves.ARMS))
            self.assertEqual(set(diary.COMPANY[lang]["arm"]) | {"whole", "blind", "told"}, set(mirrors.ARMS))
        self.assertEqual(*(set(diary.SELVES[lang]) for lang in ("en", "tr")))

    def test_a_page_of_evolve_6_has_nothing_of_it(self):
        with tempfile.TemporaryDirectory() as folder:
            World(Params(), 7, "whole").run(20, Path(folder), choices=True)
            page = diary.write(Path(folder)).read_text(encoding="utf-8")
        for words in ("h-self", "What nobody tells them", "consciousness", "truth", "look at"):
            self.assertFalse(words in page, words)


class Memory(unittest.TestCase):
    """The diary of evolve-8: what a being knows of the great hunger, how it knows it, and what it draws from one."""
    LIFE = Selves.LIFE
    NAMES = {"b0009": "Umut", "b0010": "Su", "b0011": "Mira", "b0012": "Ege", "b0013": "Ada"}
    BOOK = [{"start": 99, "day": 122, "way": "store", 
             "story": {"store": [9, 8, 0.8], "study": [0, 0, None], "guard": [10, 3, 0.1], "nothing": [4, 0, 0.0]}}]
    day = Selves.day

    def tell(self, *days, lang="en", arm="told", **life):
        return [tuple(line) for line in diary.tell({**self.LIFE, **life}, list(days), self.NAMES, lang, arm, self.BOOK)]

    def said(self, *days, lang="en", **more):
        return [line[1] for line in self.tell(*days, lang=lang, **more)]

    def test_what_it_sets_its_mind_on_and_how_it_knows(self):
        red = "the evenings turn red: something is coming. "
        kizil = "akşamlar kızardı: bir şey geliyor. "
        for way, held, how, en, tr in (
                ("store", None, None, "I do not know what helps. I will try storing food",
                 "Neyin işe yaradığını bilmiyorum. Yiyecek saklamayı deneyeceğim"),
                ("store", ["store", True], "told", "I have never lived this. I was told: store food",
                 "Bunu hiç yaşamadım. Bana anlatılan: yiyecek sakla"),
                ("study", ["store", True], "read", "I have never lived this. The book says: store food. I will try studying all the same",
                 "Bunu hiç yaşamadım. Kitapta yazan: yiyecek sakla. Ben yine de çalışmayı deneyeceğim"),
                ("guard", ["guard", True], "line", "I have never lived this. My line knows: stand guard",
                 "Bunu hiç yaşamadım. Soyumdan bildiğim: nöbet tut"),
                ("guard", ["study", False], "told", "I have never lived this. I was told: studying does not help. I will try standing guard",
                 "Bunu hiç yaşamadım. Bana anlatılan: çalışmak işe yaramıyor. Nöbet tutmayı deneyeceğim"),
                ("study", ["study", True], "lived", "I have lived through this. I remember: study", "Bunu yaşadım. Hatırladığım: çalış"),
                ("store", ["store", True], "world", "The world tells me: store food", "Dünya söylüyor: yiyecek sakla")):
            row = self.day(92, me={"plan": {"way": way, "held": held, "how": how}})
            self.assertEqual(self.said(row)[0], red + en)
            self.assertEqual(self.said(row, lang="tr")[0], kizil + tr)

    def test_why_it_does_it(self):
        for choice, en, tr in (("store", "I store food: the evenings are red", "yiyecek saklıyorum: akşamlar kızıl"),
                               ("guard", "I stand guard: the evenings are red", "nöbet tutuyorum: akşamlar kızıl")):
            rows = [self.day(d, choice, "unease") for d in (93, 94, 95)]
            self.assertEqual((self.tell(*rows)[0], self.tell(*rows, lang="tr")[0]), (("93–95", en), ("93–95", tr)))

    def test_what_is_drawn_from_a_hunger(self):
        alive = ("the great hunger is over. Leaving out who died of old age or in a storm, alive are 8 of 9 who stored food, "
                 "3 of 10 who stood guard, none of 4 who did little. Those who stored food came through best. ")
        sag = ("büyük kıtlık bitti. Yaşlılıktan ya da fırtınada ölenler bir yana, sağ kalan: yiyecek saklayanlardan 8/9, "
               "nöbet tutanlardan 3/10, pek bir şey yapmayanlardan 0/4. En iyi atlatanlar: yiyecek saklayanlar. ")
        for before, how, after, en, tr in (
                (None, None, ["store", True], "What I take from it: when the evenings turn red, store food",
                 "Aklımda kalan: akşamlar kızarınca yiyecek sakla"),
                (["store", True], "told", ["store", True], "What I take from it: when the evenings turn red, store food",
                 "Aklımda kalan: akşamlar kızarınca yiyecek sakla"),
                (["guard", True], "read", ["store", True],
                 "What I take from it: when the evenings turn red, store food. The book had it otherwise: stand guard",
                 "Aklımda kalan: akşamlar kızarınca yiyecek sakla. Kitapta yazan başkaydı: nöbet tut"),
                (["store", True], "line", ["store", False],
                 "What I take from it: when the evenings turn red, storing food does not help. My line knew it otherwise: store food",
                 "Aklımda kalan: akşamlar kızarınca yiyecek saklamak işe yaramıyor. Soyumdan bildiğim başkaydı: yiyecek sakla"),
                (["guard", False], "told", ["store", True], "What I take from it: when the evenings turn red, store food",
                 "Aklımda kalan: akşamlar kızarınca yiyecek sakla"),
                (None, None, None, "I do not know what helped", "Neyin işe yaradığını anlayamadım")):
            row = self.day(123, me={"over": {"k": 0, "before": before, "how": how, "after": after}})
            self.assertEqual(self.said(row)[0], alive + en)
            self.assertEqual(self.said(row, lang="tr")[0], sag + tr)

    def test_a_hunger_of_which_nobody_is_left_to_tell(self):
        nobody = {way: [0, 0, None] for way in ("store", "study", "guard", "nothing")}
        for lang, said in (("en", "the great hunger is over. Nobody who saw it begin is alive, and none of them starved. I do not know what helped"),
                           ("tr", "büyük kıtlık bitti. Başladığını görenlerden kimse sağ değil, açlıktan ölen de yok. Neyin işe yaradığını anlayamadım")):
            words = diary.words_of(lang, selves=True, memory=True)
            self.assertEqual(diary.fates(nobody, words, words["no_lesson"], None), said)

    def test_who_told_and_who_listened(self):
        heard = self.day(140, me={"heard": ["b0013", ["store", True]]})
        self.assertEqual(self.said(heard)[0], "Ada: when the evenings turn red, store food")
        self.assertEqual(self.said(heard, lang="tr")[0], "Ada: akşamlar kızarınca yiyecek sakla")
        for to, en, tr in ((["b0010", "b0009", "b0011"], "Su, Umut and Mira listen", "Su, Umut ve Mira dinliyor"), (["b0010"], "Su listens", "Su dinliyor"),
                           (["b0010", "b0009", "b0011", "b0012", "b0013"], "Su, Umut, Mira and 2 more listen", "Su, Umut, Mira ve 2 birey daha dinliyor"),
                           ([], "nobody listens", "kimse dinlemiyor")):
            row = self.day(158, "tell", "legacy", me={"tells": {"to": to, "says": ["guard", True]}})
            self.assertEqual(self.said(row)[:2], ["I gather the young and tell: what I know should not die with me",
                                                  "“When the evenings turn red, stand guard.” " + en])
            self.assertEqual(self.said(row, lang="tr")[:2], ["gençleri toplayıp anlatıyorum: bildiğim benimle ölmesin",
                                                             "“Akşamlar kızarınca nöbet tut.” " + tr])

    def test_the_hunger_and_what_the_world_knows(self):
        for ready, en, tr in ((1.0, "(what helps here is storing food; it is ready)", "(burada işe yarayan yiyecek saklamak; o hazır)"),
                              (0.5, "(what helps here is storing food; it did a little of it)", "(burada işe yarayan yiyecek saklamak; o biraz yaptı)"),
                              (0.0, "(what helps here is storing food; it did nothing of it)", "(burada işe yarayan yiyecek saklamak; o hiç yapmadı)")):
            row = self.day(99, truth={"hunger": ["store", ready]})
            self.assertEqual(self.tell(row, cause="alive"), [
                ("99", "the great hunger has come: there is hardly anything to eat"), ("99", "I feed: I am hungry"), ("99", en, 1)])
            self.assertEqual(self.tell(row, lang="tr", cause="alive")[::2], [
                ("99", "büyük kıtlık geldi: yiyecek yok denecek kadar az"), ("99", tr, 1)])

    def test_the_words_of_evolve_7_are_not_mixed_up_with_these(self):
        """Both worlds have an arm that is called told."""
        rows = self.day(5), self.day(6, "repair", "hurt")
        self.assertIn("I repair myself: I have found what is wrong with me", self.said(*rows, harmed=[{"kind": "poison", "day": 5, "found": None}]))
        self.assertIn("(quietly poisoned today; it does not know)", self.said(*rows, harmed=[{"kind": "poison", "day": 5, "found": None}]))

    def run_of(self, arm="written", days=60, **more):
        import memory
        born = json.loads((Path(__file__).resolve().parent.parent / "data" / "evolve7" / "ancestors.json").read_text(encoding="utf-8"))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        numbers = memory.Numbers(founder_blocks=8, founder_energy=30.0, first_from=12, first_to=13, again_from=30, again_to=31, lasts=6, harm_lie=0.0)
        memory.Memory(numbers, 5, arm, ancestors=born["genes"], doubt=born["doubt"]["all"], **more).run(days, Path(tmp.name), choices=True)
        page = diary.write(Path(tmp.name)).read_text(encoding="utf-8")
        return Path(tmp.name), page, json.loads(re.search(r"const DATA = (.*), WORDS = ", page).group(1).replace("<\\/", "</"))

    def test_a_page_of_a_real_run(self):
        folder, page, data = self.run_of()
        for words in ("h-hungers", "The great hungers", "Büyük kıtlıklar", "the evenings turn red", "akşamlar kızardı", "I store food", "bilinç iddiası değildir"):
            self.assertTrue(words in page, words)
        self.assertFalse(re.search(r"(?i)https?:|src\s*=|@import|url\(|<link", page))
        book = json.loads((folder / "book.json").read_text(encoding="utf-8"))
        self.assertEqual([h["start"] for h in data["hungers"]], [12, 42])
        self.assertEqual([h["story"] for h in data["hungers"]], [h.get("story") for h in book])
        for h in book:
            for lang, words in (("en", "Of %d who saw it begin %d were alive at its end"),
                                ("tr", "Başladığını gören %d bireyin %d tanesi sonunda sağdı")):
                self.assertIn(words % (h["there"], h["through"]), data["hungers"][book.index(h)]["t"][lang][1])
        lean = {day: kind for (day, *_), kind in zip(data["days"], data["lean"])}
        self.assertEqual([lean[d] for d in (4, 5, 11, 12, 17, 18, 34, 35, 41, 42)], [0, 1, 1, 2, 2, 0, 0, 1, 1, 2])
        self.assertIn("What gets one through a great hunger here is", data["here"]["en"][0])
        self.assertNotIn("from the third", data["here"]["en"][0])
        groups = json.loads(re.search(r"GROUPS = (\{.*?\});", page).group(1))
        self.assertEqual([groups[work] for work in ("feed", "store", "tell", "study", "look")], ["food", "food", "growth", "growth", "watch"])

    def test_a_hunger_as_the_reader_sees_it(self):
        h = {"start": 230, "day": 253, "way": "store", "alive_at_sign": 27, "saw": 0, "know": 5 / 27, "there": 26, "through": 14,
             "died": {"starved": 3, "old age": 9, "killed": 0}, "story": {}}
        first = {**h, "start": 99, "day": 122, "know": 0.0, "died": {"starved": 0, "old age": 0, "killed": 0}, "through": 26}
        changed = {**h, "way": "study", "saw": 2, "know": 1.0}
        for lang, one, two, three in (
                ("en", ["Days 99 to 122", "27 were alive when the evenings turned red. None of them had ever lived through one. "
                        "Nobody knew what helps. Of 26 who saw it begin 26 were alive at its end."],
                 "27 were alive when the evenings turned red. Nobody who lived through the last one was alive any more. 5 of them knew "
                 "what helps. Of 26 who saw it begin 14 were alive at its end; 3 starved, 9 died of old age.",
                 "2 of them had lived through the last one. The world had changed: what helped before no longer did. All of them knew"),
                ("tr", ["99–122. günler", "Akşamlar kızardığında 27 birey yaşıyordu. Hiçbiri daha önce bir kıtlık yaşamamıştı. "
                        "Neyin işe yaradığını kimse bilmiyordu. Başladığını gören 26 bireyin 26 tanesi sonunda sağdı."],
                 "Akşamlar kızardığında 27 birey yaşıyordu. Bir öncekini yaşayanlardan kimse sağ değildi. 5 tanesi neyin işe yaradığını "
                 "biliyordu. Başladığını gören 26 bireyin 14 tanesi sonunda sağdı; 3 tanesi açlıktan, 9 tanesi yaşlılıktan öldü.",
                 "2 tanesi bir öncekini yaşamıştı. Dünya değişmişti: önce işe yarayan artık yaramıyordu. Hepsi neyin")):
            words, book = diary.words_of(lang, selves=True, memory=True), [first, {**h, "story": {"store": [1, 1, 0.5]}}, changed]
            told = [diary.of_a_hunger(k, book, "told", 5, words) for k in range(3)]
            self.assertEqual((told[0], told[1][1]), (one, two))
            self.assertIn(three, told[2][1])
            self.assertIn(words["knew"][0], diary.of_a_hunger(0, book, "knowing", 5, words)[1])       # the world tells them from the second on
            self.assertIn(words["knew"][2], diary.of_a_hunger(1, book, "knowing", 5, words)[1])
            going = [{k: v for k, v in first.items() if k not in ("day", "story", "through", "died")}]
            for left, end in ((5, words["unfinished"]), (0, words["nobody_left"])):
                self.assertEqual(diary.of_a_hunger(0, going, "told", left, words), [words["since"] % 99, one[1].split(words["knew"][0])[0]
                                                                                  + words["knew"][0] + " " + end])

    def test_nobody_is_told_of_harm_in_the_arm_that_tells_of_hunger(self):
        _, _, data = self.run_of("told", 8)
        self.assertIn("nobody tells them of it", data["here"]["en"][0])

    def test_who_came_through_best_is_told_when_there_is_one(self):
        words = diary.words_of("en", selves=True, memory=True)
        two = {"store": [5, 5, 0.9], "study": [2, 2, 0.8]}
        for story, after, told in (({"store": [5, 5, 0.9]}, ["store", True], False), (two, ["store", True], True), (two, None, True),
                                   ({"store": [5, 5, 0.9], "study": [2, 2, 0.9]}, ["store", True], False),
                                   (two, ["study", False], True),
                                   (two, ["study", True], False)):                # one lucky being is no lesson, and it says what it takes
            self.assertEqual("came through best" in diary.fates(story, words, ".", after), told, (story, after))

    def test_a_world_that_changes_says_so_from_then_on(self):
        _, _, data = self.run_of("knowing", 75, changes=True)
        self.assertEqual(len(data["hungers"]), 3)
        first, then = data["hungers"][0]["way"], data["hungers"][2]["way"]
        self.assertNotEqual(first, then)
        noun = diary.words_of("en", selves=True, memory=True)["noun"]
        self.assertTrue(data["here"]["en"][0].endswith("What gets one through a great hunger here is %s, and from the third on %s." % (noun[first], noun[then])))

    def test_every_arm_has_its_words(self):
        import memory
        for lang in ("en", "tr"):
            self.assertEqual(set(diary.MEMORY[lang]["arm"]), set(memory.ARMS))
            for table in ("do", "try", "who_did"):
                self.assertLessEqual(set(memory.WAYS), set(diary.MEMORY[lang][table]))
            for how in ("lived", "line", "told", "read", "world"):
                self.assertTrue(diary.MEMORY[lang]["knows"][how] and diary.MEMORY[lang]["otherwise"][how])
        self.assertEqual(*(set(diary.MEMORY[lang]) for lang in ("en", "tr")))

    def test_what_is_added_to_the_page_finds_its_place(self):
        body = diary.PAGE
        for changes in (diary.PAGE_SELVES, diary.PAGE_MEMORY):
            for old, new in changes:
                self.assertEqual(body.count(old), 1, old)
                body = body.replace(old, new)

    def test_the_pages_of_older_worlds_have_nothing_of_it(self):
        import selves
        with tempfile.TemporaryDirectory() as folder:
            selves.Selves(selves.Numbers(founder_blocks=2), 5, "whole").run(20, Path(folder), choices=True)
            page = diary.write(Path(folder)).read_text(encoding="utf-8")
        for words in ("hungers", "great hunger", "kıtlık", '"lean"', "--lean", "evenings"):
            self.assertFalse(words in page, words)


if __name__ == "__main__":
    unittest.main()
