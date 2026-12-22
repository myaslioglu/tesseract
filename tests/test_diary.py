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


def entry(day, choice="feed", by="instinct", drive="hunger", sense="", agreed=True, trust=0.5, energy=20.0, **senses):
    base = dict.fromkeys(SENSES, 0.0)
    base.update({"seal": 1.0}, **senses)
    return {"day": day, "id": "b0001", "choice": choice, "by": by, "drive": drive, "sense": sense, "agreed": agreed,
            "trust": trust, "energy": energy, "wellbeing": 0.0, "senses": base, "drives": [0] * 7, "margin": 0.1}


LIFE = {"id": "b0001", "name": "Ada", "parent": "", "generation": 1, "born": 0, "died": 50, "cause": "old age",
        "children": ["b0002"], "skills": {}}


class Words(unittest.TestCase):
    def test_both_languages_have_every_word(self):
        for lang in ("tr", "en"):
            words = diary.WORDS[lang]
            for table, names in (("choice", CHOICES), ("doing", CHOICES), ("drive", DRIVES), ("sense", SENSES + DRIVES + ("habit",)),
                                 ("cause", ("old age", "starved", "killed", "alive")), ("arm", ARMS),
                                 ("by", ("rule", "rota", "lot")), ("none", diary.EVENTS)):
                for name in names:
                    self.assertTrue(words[table].get(name, "").strip(), "%s %s %s" % (lang, table, name))
        self.assertEqual(set(diary.WORDS["tr"]), set(diary.WORDS["en"]))


class Days(unittest.TestCase):
    def tell(self, *entries, lang="en"):
        return [text for _, text in diary.tell(LIFE, list(entries), {"b0002": "Lale"}, lang)]

    def test_a_day_is_told_as_it_was_recorded(self):
        cases = [
            (entry(3), "I feed: I am hungry; my judgement agrees", "besleniyorum: açım; yargım da aynı fikirde"),
            (entry(3, trust=0.01, agreed=False), "I feed: I am hungry", "besleniyorum: açım"),
            (entry(3, agreed=False), "I feed: I am hungry, though my judgement says otherwise",
             "besleniyorum: açım; yargım başka diyor"),
            (entry(3, "guard", "judgement", "danger", "alarm", False, alarm=0.6),
             "I stand guard: my judgement overrules instinct (the alarm)", "nöbet tutuyorum: yargım içgüdümü bastırdı (alarm)"),
            (entry(3, "study", "judgement", "curiosity", "skill_count", True),
             "I study: my judgement says so (how well I count); instinct agrees",
             "çalışıyorum: yargım böyle diyor (saymayı ne kadar bildiğim); içgüdüm de aynı fikirde"),
            (entry(3, "feed", "judgement", "hunger", "alarm", False),                          # what moved it is its silence
             "I feed: my judgement overrules instinct (no alarm)", "besleniyorum: yargım içgüdümü bastırdı (alarm yok)"),
            (entry(3, "feed", "judgement", "hunger", "danger", False),
             "I feed: my judgement overrules instinct (no danger)", "besleniyorum: yargım içgüdümü bastırdı (tehlike yok)"),
            (entry(3, "rest", "whim", "weary", "", False), "I rest: a whim", "dinleniyorum: içimden öyle geldi"),
            (entry(3, "feed", "rule", "hunger"), "I feed: the rule says so", "besleniyorum: kural böyle"),
        ]
        for row, en, tr in cases:
            self.assertEqual(self.tell(row)[0], en)
            self.assertEqual(self.tell(row, lang="tr")[0], tr)

    def test_the_same_days_are_told_once(self):
        lines = diary.tell(LIFE, [entry(3), entry(4), entry(5), entry(6, "rest", drive="weary")], {}, "en")
        self.assertEqual([d for d, _ in lines][:2], ["3–5", "6"])

    def test_what_happened_to_it_is_told(self):
        days = [entry(3), entry(4, "repair", drive="hurt", seal=0.0, attacked=1.0), entry(5)]
        text = " | ".join(self.tell(*days))
        self.assertIn("I was attacked, and my seal is broken", text)
        life = dict(LIFE, births={5: "Lale"})
        self.assertIn("a child is born to me: Lale", " | ".join(t for _, t in diary.tell(life, days, {"b0002": "Lale"}, "en")))
        self.assertIn("I die of old age", self.tell(entry(50))[-1])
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
        self.assertIn('"lang":null', self.page(days=5))      # then the reader's browser says
        self.assertIn('"lang":"tr"', self.page(days=5, lang="tr"))

    def test_the_page_lives_where_nothing_can_be_remembered(self):
        # a page shown inside another one may not touch localStorage: every use of it has to be guarded
        for line in self.page(days=5).splitlines():
            if "localStorage" in line:
                self.assertRegex(line, r"try \{[^}]*localStorage")

    def test_a_colony_that_died_out_is_told(self):
        html = self.page(days=60, upkeep=20.0)
        self.assertRegex(html, r"died out on day \d+")
        self.assertRegex(html, r"\d+\. günde yok oldu")

    def test_a_long_run_stays_small(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "config.json").write_text(json.dumps({"arm": "whole", "seed": 1, "days": 400}), encoding="utf-8")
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
                                                       SENSES[(k * d) % 16], bool(d % 2)), id="b%04d" % k)) + "\n")
                    lives.write(json.dumps(dict(LIFE, id="b%04d" % k, born=born, died=born + 53, children=[])) + "\n")
            self.assertLess(diary.write(out).stat().st_size, 20_000_000)


if __name__ == "__main__":
    unittest.main()
