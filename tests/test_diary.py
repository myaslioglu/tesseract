"""The diary: a run told as a page, from what the beings recorded and nothing else."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import diary                                              # noqa: E402
from beings import ARMS, Params, World                    # noqa: E402
from mind import CHOICES, DRIVES, SENSES                   # noqa: E402


def entry(day, choice="feed", by="instinct", drive="hunger", lesson=None, energy=20.0, kept=None, **senses):
    base = dict.fromkeys(SENSES, 0.0)
    base.update({"seal": 1.0}, **senses)
    return {"day": day, "id": "b0001", "choice": choice, "by": by, "drive": drive, "lesson": lesson, "energy": energy,
            "wellbeing": 0.0, "kept": kept, "senses": base, "drives": [0] * 7, "margin": 0.1}


LIFE = {"id": "b0001", "name": "Ada", "parent": "", "generation": 1, "born": 0, "died": 50, "cause": "old age",
        "children": ["b0002"], "skills": {}}


class Words(unittest.TestCase):
    def test_both_languages_have_every_word(self):
        for lang in ("tr", "en"):
            words = diary.WORDS[lang]
            for table, names in (("choice", CHOICES), ("doing", CHOICES), ("noun", CHOICES), ("drive", DRIVES), ("meets", DRIVES),
                                 ("fails", DRIVES), ("cause", ("old age", "starved", "killed", "alive")), ("arm", ARMS),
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
            (entry(3, "rest", "judgement", "danger", ["rest", "danger", True, False]),
             "I rest: there is danger; I have learned that here resting keeps me safe",
             "dinleniyorum: tehlike var; öğrendim, burada dinlenmek koruyor"),
            (entry(3, "feed", "judgement", "hunger", ["guard", "danger", False, False]),
             "I feed: I am hungry; I have learned that here standing guard hardly keeps me safe",
             "besleniyorum: açım; öğrendim, burada nöbet tutmak pek korumuyor"),
            (entry(3, "rest", "judgement", "danger", ["rest", "danger", True, True]),
             "I rest: there is danger; my line knows that here resting keeps me safe",
             "dinleniyorum: tehlike var; soyumdan biliyorum, burada dinlenmek koruyor"),
            (entry(3, "rest", "whim", "weary"), "I rest: a whim", "dinleniyorum: içimden öyle geldi"),
            (entry(3, "feed", "rule", "hunger"), "I feed: the rule says so", "besleniyorum: kural böyle"),
        ]
        for row, en, tr in cases:
            self.assertEqual(self.tell(row)[0], en)
            self.assertEqual(self.tell(row, lang="tr")[0], tr)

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
        self.assertEqual(diary.tell(wise, [entry(50)], {}, "en")[-2][1], "what I knew: here resting is the best shelter from a storm")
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
        self.assertGreater(felt, 5)
        self.assertEqual(told, felt)
        self.assertLessEqual(felt, sum(d["attacks"] for d in days))
        lost = sum(d["attacks"] for d in days) - felt                         # of those who did not live to tell, or on the last day
        self.assertTrue(0 < hurt <= sum(d["breaches"] for d in days) <= hurt + lost)

    def test_the_page_says_what_is_true_in_this_hive(self):
        html = self.page(days=5)
        self.assertTrue(re.search(r"In this hive (standing guard|studying) shelters from a storm", html))
        self.assertTrue(re.search(r"Bu kovanda fırtınadan (nöbet tutmak|çalışmak) koruyor", html))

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
                                                       [CHOICES[(k * d) % 7], DRIVES[d % 7], bool(d % 2), False]), id="b%04d" % k)) + "\n")
                    lives.write(json.dumps(dict(LIFE, id="b%04d" % k, born=born, died=born + 53, children=[])) + "\n")
            self.assertLess(diary.write(out).stat().st_size, 20_000_000)


if __name__ == "__main__":
    unittest.main()
