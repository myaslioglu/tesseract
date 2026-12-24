#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""diary.py — the life of a colony of evolve-6 or evolve-7 as one page: what each being did, day by day, and why.

Usage: python3 beings.py --seed 7 --ancestors data/evolve6/ancestors.json --out runs/s7 --choices
       python3 diary.py runs/s7              # writes runs/s7/diary.html
       python3 diary.py runs/s7 --lang tr    # opens in Turkish whatever the reader's browser speaks

The page is one file, in Turkish and in English, that needs nothing from anywhere else. Every reason in it is the
one the being recorded when it chose (mind.Reason); nothing is worked out afterwards. In a run of evolve-7 (selves.py) it
also tells what the world did to a being and hid from it; those lines stand in brackets, for the reader alone.
"""
import argparse
import gzip
import html
import json
import sys
from pathlib import Path

from beings import LEARNS
from mind import CHOICES, DRIVES
from selves import FALSELY, WORKS

GROUPS = {"feed": "food", "guard": "watch", "repair": "watch", "study": "growth", "breed": "growth", "help": "growth", "rest": "rest"}

ALARMED = 0.3                        # an alarm this strong counts as one
WINDOWS = 8                          # parts of a run in which the page shows what beings do while the alarm stands

WORDS = {
    "en": {
        "choice": {"feed": "I feed", "study": "I study", "guard": "I stand guard", "repair": "I repair myself",
                   "help": "I help", "breed": "I have a child", "rest": "I rest"},
        "doing": {"feed": "feeding", "study": "studying", "guard": "on guard", "repair": "under repair", "help": "helping",
                  "breed": "having a child", "rest": "resting"},
        "drive": {"hunger": "I am hungry", "curiosity": "I am curious", "danger": "there is danger", "hurt": "I am hurt",
                  "care": "someone is in need", "urge": "I want a child", "weary": "I am tired"},
        "noun": {"feed": "feeding", "study": "studying", "guard": "standing guard", "repair": "mending myself", "help": "helping",
                 "breed": "having a child", "rest": "resting"},
        "meets": {"hunger": "fills me", "curiosity": "teaches me", "danger": "keeps me safe", "hurt": "heals me",
                  "care": "ends another's need", "urge": "stills my wish for a child", "weary": "restores me"},
        "a_little": {"hunger": "fills me a little", "curiosity": "teaches me a little", "danger": "keeps me a little safer",
                     "hurt": "heals me a little", "care": "eases another's need a little",
                     "urge": "stills my wish for a child a little", "weary": "restores me a little"},
        "better": {"hunger": "fills me better than instinct says", "curiosity": "teaches me better than instinct says",
                   "danger": "keeps me safer than instinct says", "hurt": "heals me better than instinct says",
                   "care": "ends another's need better than instinct says",
                   "urge": "stills my wish for a child better than instinct says",
                   "weary": "restores me better than instinct says"},
        "less": {"hunger": "fills me less than instinct says", "curiosity": "teaches me less than instinct says",
                 "danger": "keeps me less safe than instinct says", "hurt": "heals me less than instinct says",
                 "care": "ends another's need less than instinct says",
                 "urge": "stills my wish for a child less than instinct says",
                 "weary": "restores me less than instinct says"},
        "fails": {"hunger": "hardly fills me", "curiosity": "hardly teaches me", "danger": "hardly keeps me safe",
                  "hurt": "hardly heals me", "care": "hardly ends another's need", "urge": "hardly stills my wish for a child",
                  "weary": "hardly restores me"},
        "by": {"rule": "the rule says so", "rota": "it is the rota's turn", "lot": "by lot"},
        "cause": {"old age": "I die of old age", "starved": "I starve", "killed": "the storm kills me", "alive": "I live on"},
        "arm": {"whole": "drives and minds that learn, also from each other", "alone": "minds that learn alone", "instinct": "instinct alone",
                "knowing": "instinct born knowing what shelters", "careless": "instinct that minds no danger", "fixed": "one fixed rule",
                "told": "the fixed rule, told what shelters here", "rota": "a rota", "lottery": "everything by lot",
                "deaf": "minds that hear another day's hive"},
        "learned": "I have learned that here %s %s", "known": "my line knows that here %s %s", "whim": "a whim",
        "idle": "nothing presses me", "breed_failed": "I went to have a child, but the hive has no place left",
        "help_failed": "I went to help, but the need was met already",
        "believed": "what I believed: here %s shelters best from a storm",
        "believes": "what I believe: here %s shelters best from a storm",
        "ways": "In this hive %s shelters from a storm. Rest mends %s and study pays %s. ",
        "untold": "Nobody tells the beings.", "was_told": "The rule was told what shelters.",
        "mends": ("slowly", "as usual", "quickly"), "pays": ("poorly", "as usual", "well"),
        "in_alarm": "What they do while the alarm stands (shelter: %s)",
        "attacked": "I was attacked, but it was kept out", "hurt": "I was attacked, and my seal is broken",
        "child": "a child is born to me: %s", "born": "I am born, child of %s", "first": "I am one of the first",
        "title": "The diary of a hive", "groups": {"food": "feed", "watch": "guard, repair", "growth": "study, help, breed", "rest": "rest"},
        "died_out": "The colony died out on day %d.", "lives_on": "%d beings are alive on day %d.",
        "lived": "%d lived in all", "seed": "seed %d", "storm": "storm", "alarm": "alarm", "food_now": "food",
        "alive": "Living beings", "work": "What the hive does", "rich": "How rich each food is", "beings": "The beings",
        "tap": "Tap a being to read its life. Tap the charts to read a day.", "more": "Show more",
        "gen": "generation %d", "days_lived": "%d days", "children": "%d children", "foods": ["lore", "count", "recall"],
        "order": {"born": "in order of birth", "long": "longest life", "kids": "most children"},
    },
    "tr": {
        "choice": {"feed": "besleniyorum", "study": "çalışıyorum", "guard": "nöbet tutuyorum", "repair": "kendimi onarıyorum",
                   "help": "yardım ediyorum", "breed": "çocuk yapıyorum", "rest": "dinleniyorum"},
        "doing": {"feed": "besleniyor", "study": "çalışıyor", "guard": "nöbette", "repair": "onarımda", "help": "yardım ediyor",
                  "breed": "çocuk yapıyor", "rest": "dinleniyor"},
        "drive": {"hunger": "açım", "curiosity": "merak ediyorum", "danger": "tehlike var", "hurt": "yaralıyım",
                  "care": "birinin derdi var", "urge": "çocuk istiyorum", "weary": "yorgunum"},
        "noun": {"feed": "beslenmek", "study": "çalışmak", "guard": "nöbet tutmak", "repair": "onarılmak", "help": "yardım etmek",
                 "breed": "çocuk yapmak", "rest": "dinlenmek"},
        "meets": {"hunger": "doyuruyor", "curiosity": "öğretiyor", "danger": "koruyor", "hurt": "iyileştiriyor",
                  "care": "derde deva oluyor", "urge": "çocuk isteğimi dindiriyor", "weary": "dinlendiriyor"},
        "a_little": {"hunger": "biraz doyuruyor", "curiosity": "biraz öğretiyor", "danger": "biraz koruyor",
                     "hurt": "biraz iyileştiriyor", "care": "derde biraz deva oluyor", "urge": "çocuk isteğimi biraz dindiriyor",
                     "weary": "biraz dinlendiriyor"},
        "better": {"hunger": "içgüdümün dediğinden iyi doyuruyor", "curiosity": "içgüdümün dediğinden iyi öğretiyor",
                   "danger": "içgüdümün dediğinden iyi koruyor", "hurt": "içgüdümün dediğinden iyi iyileştiriyor",
                   "care": "derde içgüdümün dediğinden iyi deva oluyor", "urge": "çocuk isteğimi içgüdümün dediğinden iyi dindiriyor",
                   "weary": "içgüdümün dediğinden iyi dinlendiriyor"},
        "less": {"hunger": "içgüdümün dediğinden az doyuruyor", "curiosity": "içgüdümün dediğinden az öğretiyor", "danger": "içgüdümün dediğinden az koruyor",
                 "hurt": "içgüdümün dediğinden az iyileştiriyor", "care": "derde içgüdümün dediğinden az deva oluyor",
                 "urge": "çocuk isteğimi içgüdümün dediğinden az dindiriyor", "weary": "içgüdümün dediğinden az dinlendiriyor"},
        "fails": {"hunger": "pek doyurmuyor", "curiosity": "pek öğretmiyor", "danger": "pek korumuyor",
                  "hurt": "pek iyileştirmiyor", "care": "derde pek deva olmuyor", "urge": "çocuk isteğimi pek dindirmiyor",
                  "weary": "pek dinlendirmiyor"},
        "by": {"rule": "kural böyle", "rota": "sıra onda", "lot": "kura böyle çıktı"},
        "cause": {"old age": "yaşlılıktan ölüyorum", "starved": "açlıktan ölüyorum", "killed": "fırtınada ölüyorum",
                  "alive": "yaşamaya devam ediyorum"},
        "arm": {"whole": "dürtüler ve birbirinden de öğrenen zihinler", "alone": "yalnız öğrenen zihinler", "instinct": "yalnızca içgüdü",
                "knowing": "neyin koruduğunu bilerek doğan içgüdü", "careless": "tehlikeye aldırmayan içgüdü", "fixed": "tek bir sabit kural",
                "told": "neyin koruduğu söylenmiş sabit kural", "rota": "nöbet çizelgesi", "lottery": "her şey kurayla",
                "deaf": "başka günün kovanını duyan zihinler"},
        "learned": "öğrendim, burada %s %s", "known": "soyumdan biliyorum, burada %s %s", "whim": "içimden öyle geldi",
        "idle": "beni zorlayan bir şey yok", "breed_failed": "çocuk yapacaktım ama kovanda yer kalmamış",
        "help_failed": "yardıma gittim ama ihtiyaç çoktan karşılanmış",
        "believed": "inandığım şuydu: burada fırtınadan en iyi %s koruyor",
        "believes": "inandığım: burada fırtınadan en iyi %s koruyor",
        "ways": "Bu kovanda fırtınadan %s koruyor. Dinlenmek %s iyileştiriyor, çalışmak %s öğretiyor. ",
        "untold": "Bunu bireylere kimse söylemiyor.", "was_told": "Kurala neyin koruduğu söylendi.",
        "mends": ("yavaş", "her zamanki kadar", "çabuk"), "pays": ("az", "her zamanki kadar", "çok"),
        "in_alarm": "Alarm varken ne yapıyorlar (koruyan: %s)",
        "attacked": "saldırıya uğradım ama zarar görmedim", "hurt": "saldırıya uğradım, mührüm kırıldı",
        "child": "çocuğum doğdu: %s", "born": "doğdum, beni %s dünyaya getirdi", "first": "ilklerdenim",
        "title": "Bir kovanın günlüğü", "groups": {"food": "beslenme", "watch": "nöbet, onarım", "growth": "çalışma, yardım, üreme", "rest": "dinlenme"},
        "died_out": "Koloni %d. günde yok oldu.", "lives_on": "%d birey yaşıyor (%d. gün).",
        "lived": "toplam %d birey yaşadı", "seed": "tohum %d", "storm": "fırtına", "alarm": "alarm", "food_now": "yiyecek",
        "alive": "Yaşayan bireyler", "work": "Kovan ne yapıyor", "rich": "Yiyeceklerin bolluğu", "beings": "Bireyler",
        "tap": "Yaşamını okumak için bir bireye dokunun. Bir günü okumak için grafiklere dokunun.", "more": "Daha fazla",
        "gen": "%d. kuşak", "days_lived": "%d gün", "children": "%d çocuk", "foods": ["bilgi", "sayma", "hatırlama"],
        "order": {"born": "doğum sırası", "long": "en uzun yaşam", "kids": "en çok çocuk"},
    },
}


# what a run of evolve-7 has to say besides; a word that stands above too is said in this way there
SELVES = {
    "en": {
        "choice": {"look": "I look at myself"}, "doing": {"look": "looking at themselves"},
        "drive": {"hurt": "I have found what is wrong with me", "doubt": "I doubt myself"},
        "groups": {"watch": "guard, repair, look at themselves"},
        "arm": {"whole": "they doubt themselves, and can begin again", "routine": "they look at themselves by lot",
                "clinging": "they doubt themselves, and never begin again", "sourceless": "they do not know where their beliefs come from",
                "neither": "they do not know where their beliefs come from, and never begin again",
                "inward": "they do not see how the others do", "rule": "they look at themselves by a rule",
                "told": "the world tells them what was done to them", "blind": "they never look at themselves"},
        "why": {"answers": "the world has not changed, something is wrong with me", "inward": "my answers have fallen",
                "trouble": "my tiredness does not pass, something is wrong with me"},
        "ill": "I looked at myself: what I know is fading",
        "foreign": "I looked at myself: something I believe is not mine; I threw it away",
        "both": "I looked at myself: what I know is fading; and something I believe is not mine, I threw it away",
        "empty": "I looked at myself and found nothing",
        "begun": "I cannot trust what I believe. But it is I who doubt. I begin again",
        "by_lot": "I looked at myself and found nothing; I begin again, by lot",
        "by_rule": "I looked at myself and found nothing; I begin again, for the rule says so",
        "hurt": "I was attacked, and it got through", "told_what": "the world has told me what is wrong",
        "told_poison": "(quietly poisoned today; the world tells it)",
        "told_lie": "(quietly made to believe that %s takes its tiredness away; the world tells it, and it throws the lie out)",
        "held": "I believe that here %s %s",
        "poison": "(quietly poisoned today; it does not know)",
        "lie": "(quietly made to believe that %s takes its tiredness away; it does not know)",
        "by_birth": "(born with a lie: its parent was deceived)", "was_right": "(it was right: something had been done to it)",
        "was_well": "(nothing had been done to it)",
        "quiet": "Harm comes quietly here, and nobody tells them of it.", "loud": "Harm comes quietly here, but the world tells them at once.",
        "selves": "What nobody tells them", "with_lie": "beings with a lie about themselves", "with_poison": "poisoned beings",
        "looks": "looks at oneself", "fog": "fog: everybody answers badly",
        "claim": "These sentences say which part of the program took the next step; they claim no consciousness.",
    },
    "tr": {
        "choice": {"look": "kendime bakıyorum"}, "doing": {"look": "kendine bakıyor"},
        "drive": {"hurt": "neyim olduğunu buldum", "doubt": "kendimden kuşkulanıyorum"},
        "groups": {"watch": "nöbet, onarım, kendine bakma"},
        "arm": {"whole": "kendilerinden kuşkulanır, baştan başlayabilirler", "routine": "kendilerine kurayla bakarlar",
                "clinging": "kendilerinden kuşkulanır, hiç baştan başlamazlar", "sourceless": "bildiklerinin nereden geldiğini bilmezler",
                "neither": "bildiklerinin nereden geldiğini bilmez, hiç baştan başlamazlar",
                "inward": "ötekilerin nasıl olduğunu görmezler", "rule": "kendilerine bir kuralla bakarlar",
                "told": "başlarına geleni dünya söyler", "blind": "kendilerine hiç bakmazlar"},
        "why": {"answers": "dünya değişmedi, bana bir şey olmuş", "inward": "yanıtlarım düştü",
                "trouble": "yorgunluğum geçmiyor, bana bir şey olmuş"},
        "ill": "kendime baktım: bildiklerim soluyor",
        "foreign": "kendime baktım: inandığım bir şey benim değil, onu attım",
        "both": "kendime baktım: bildiklerim soluyor; inandığım bir şey de benim değil, onu attım",
        "empty": "kendime baktım, bir şey bulamadım",
        "begun": "bildiklerime güvenemem. Ama kuşkulanan benim. Baştan başlıyorum",
        "by_lot": "kendime baktım, bir şey bulamadım; baştan başlıyorum, kura böyle çıktı",
        "by_rule": "kendime baktım, bir şey bulamadım; baştan başlıyorum, kural böyle",
        "hurt": "saldırıya uğradım, içeri girdi", "told_what": "dünya neyim olduğunu söyledi",
        "told_poison": "(bugün gizlice zehirlendi, dünya ona söylüyor)",
        "told_lie": "(bugün gizlice kandırıldı: yorgunluğunu %s alır sandı; dünya söyledi, o da attı)",
        "held": "inanıyorum ki burada %s %s",
        "poison": "(bugün gizlice zehirlendi, haberi yok)",
        "lie": "(bugün gizlice kandırıldı, haberi yok: yorgunluğunu %s alır sanıyor)",
        "by_birth": "(yanlış bir bilgiyle doğdu: ebeveyni kandırılmıştı)", "was_right": "(haklıydı: ona gerçekten bir şey yapılmıştı)",
        "was_well": "(aslında ona bir şey yapılmamıştı)",
        "quiet": "Burada zarar sessizce gelir, kimse onlara söylemez.", "loud": "Burada zarar sessizce gelir, ama dünya onlara hemen söyler.",
        "selves": "Onlara kimsenin söylemediği", "with_lie": "kendisi hakkında yalan taşıyan bireyler", "with_poison": "zehirli bireyler",
        "looks": "kendine bakışlar", "fog": "sis: herkes yanılır",
        "claim": "Bu cümleler programın hangi parçasının sonraki adımı attığını söyler; bilinç iddiası değildir.",
    },
}


# and what a run of mirrors.py has to say besides that: what others say to a being
COMPANY = {
    "en": {
        "arm": {"mirrored": "they doubt themselves, and the others tell them how they look",
                "advised": "they doubt themselves, and the others give advice",
                "company": "they doubt themselves, and the others tell them how they look and give advice",
                "astray": "they doubt themselves, and what the others say reaches the wrong one",
                "remembered-alone": "only the others can make them doubt, saying that they have changed",
                "compared-alone": "only the others can make them doubt, saying that they are not like them",
                "mirrored-alone": "only the others can make them doubt, telling them how they look",
                "advised-alone": "they never look at themselves, and the others give advice",
                "company-alone": "only the others can make them doubt, or teach them"},
        "why": {"remembers": "they tell me that I have changed", "compares": "they tell me that I am not like them"},
        "said": {"remembers answers": "the others: you used to answer better; you have changed",
                 "remembers rest": "the others: you rest otherwise than you used to; you have changed",
                 "compares answers": "the others: we answer better; you are not like us",
                 "compares rest": "the others: you rest otherwise than we do; you are not like us"},
        "advice": "%s: %s does me good",
        "shared": "(it came with a lie, as others in this hive did)",
    },
    "tr": {
        "arm": {"mirrored": "kendilerinden kuşkulanır, ötekiler de nasıl göründüklerini söyler",
                "advised": "kendilerinden kuşkulanır, ötekiler de öğüt verir",
                "company": "kendilerinden kuşkulanır, ötekiler nasıl göründüklerini söyler ve öğüt verir",
                "astray": "kendilerinden kuşkulanır, ötekilerin sözü yanlış kişiye gider",
                "remembered-alone": "onları yalnız ötekilerin \"değişmişsin\" demesi kuşkulandırır",
                "compared-alone": "onları yalnız ötekilerin \"bize benzemiyorsun\" demesi kuşkulandırır",
                "mirrored-alone": "onları yalnız ötekilerin sözü kuşkulandırır",
                "advised-alone": "kendilerine hiç bakmazlar, ötekiler öğüt verir",
                "company-alone": "onları yalnız ötekiler kuşkulandırır ya da eğitir"},
        "why": {"remembers": "değiştiğimi söylüyorlar", "compares": "onlara benzemediğimi söylüyorlar"},
        "said": {"remembers answers": "ötekiler: eskiden daha iyi biliyordun, değişmişsin",
                 "remembers rest": "ötekiler: dinlenmen eskisi gibi değil, değişmişsin",
                 "compares answers": "ötekiler: biz daha iyi biliyoruz, bize benzemiyorsun",
                 "compares rest": "ötekiler: dinlenmen bizimki gibi değil, bize benzemiyorsun"},
        "advice": "%s: %s bana iyi geliyor",
        "shared": "(kovana yanlış bir bilgiyle geldi, başkaları da öyle)",
    },
}


def words_of(lang, selves=False, company=False):
    """The words of a language; for a run of evolve-7 with what it has to say besides, and more where beings speak."""
    words = WORDS[lang]
    for more in (SELVES,) * selves + (COMPANY,) * company:
        words = {**words, **{k: {**words.get(k, {}), **v} if isinstance(v, dict) else v for k, v in more[lang].items()}}
    return words


def reason(day, words):
    """What moved a choice, in words: only what the being recorded."""
    by = day["by"]
    if by in words["by"]:
        return words["by"][by]
    if by in ("whim", "idle"):
        return words[by]
    if day["choice"] == "look":
        return words["why"][day["me"]["look"].get("who") or day["me"]["look"]["why"]]          # others called it, or its own sign
    said = words["drive"][day["drive"]]
    if by == "instinct":
        return said
    work, need, helps, known, belief = day["lesson"]
    own = CHOICES.index(work) == DRIVES.index(need)          # what this work is for, by instinct
    if helps:
        how = "better" if own else "meets" if belief >= 0.5 else "a_little"
    else:
        how = "less" if belief >= 1 / 3 else "fails"
    held = "me" in day and need == "weary" and belief == (0.0 if own else FALSELY)          # nobody learned it: it was put there
    return "%s; %s" % (said, words["known" if known else "held" if held else "learned"] % (words["noun"][work], words[how][need]))


def deed(day, words):
    """What a being did with a day, and why. What came to nothing is told as that, not as done."""
    choice, why = day["choice"], reason(day, words)
    if choice in ("breed", "help") and day["came"] is None:
        for_itself = day["by"] == "instinct" and DRIVES.index(day["drive"]) == CHOICES.index(choice)
        return words[choice + "_failed"] + ("" if for_itself else ": " + why)
    return "%s: %s" % (words["choice"][choice], why)


def as_said_in(arm, words):
    """evolve-7: what is not so in an arm is not said there."""
    if arm == "inward":                                      # it does not see how the others did
        return {**words, "why": {**words["why"], "answers": words["why"]["inward"]}}
    if arm in ("routine", "rule"):                           # it begins again by lot or by a rule, and not because it doubts
        return {**words, "begun": words["by_lot" if arm == "routine" else "by_rule"]}
    if arm == "told":                                        # it finds nothing out: it is told
        return {**words, "drive": {**words["drive"], "hurt": words["told_what"]}, "poison": words["told_poison"],
                "lie": words["told_lie"]}
    return words


def of_itself(day, words):
    """evolve-7: what a being found when it looked at itself, and what became of it."""
    look = day["me"].get("look")
    if look:
        yield words["begun" if look["begun"] else "both" if look["ill"] and look["foreign"] else "ill" if look["ill"]
                    else "foreign" if look["foreign"] else "empty"]


def from_others(day, before, words, names):
    """evolve-7 in company: what the others said to a being since yesterday, once while they go on saying it, and their advice."""
    for who, what in day["me"].get("said", ()):
        if [who, what] not in before:
            yield words["said"]["%s %s" % (who, what)]
    if "advice" in day["me"]:
        adviser, work = day["me"]["advice"]
        yield words["advice"] % (names.get(adviser, "?"), words["noun"][work])


def hidden(life, days, words):
    """evolve-7: what was done to a being and nobody told it, by day; for the reader."""
    found = {}
    if days and days[0]["truth"]["depth"] > 1:
        found.setdefault(life["born"], []).append(words["by_birth" if life["parent"] else "shared"])
    for h in life["harmed"]:
        found.setdefault(h["day"], []).append(words["poison"] if h["kind"] == "poison" else words["lie"] % words["noun"][h["work"]])
    for d in days:
        if d["me"].get("look"):
            found.setdefault(d["day"], []).append(words["was_right" if d["me"]["look"]["harmed"] else "was_well"])
    return found


def tell(life, days, names, lang, arm=None):
    """A being's life as lines: (which days, what). Days alike in what and why are told once.

    In a life of evolve-7 a line of three is the world's, not the being's: what it was not told.
    """
    selves = "harmed" in life
    words, lines = words_of(lang, selves, company=selves), []
    births, truths = life.get("births") or {}, {}
    if selves:
        words = as_said_in(arm, words)
        truths = hidden(life, days, words)

    def add(day, text, fold=False):
        if fold and lines and lines[-1][2] and lines[-1][1] == text:
            lines[-1][0][1] = day
        else:
            lines.append([[day, day], text, fold])

    if life["born"]:
        add(life["born"], words["born"] % names.get(life["parent"], "?"))
    elif days and days[0]["day"] == 1:
        add(1, words["first"])
    before = ()
    for d in days:
        if selves:
            for text in from_others(d, before, words, names):
                add(d["day"], text)
            before = d["me"].get("said", ())
        if d["kept"] is not None:                            # an attack yesterday, told on the morning after
            add(d["day"], words["attacked"] if d["kept"] else words["hurt"])
        add(d["day"], deed(d, words), fold=not (selves and (d["me"].get("look") or d["day"] in truths)))
        for text in of_itself(d, words) if selves else ():
            add(d["day"], text)
        if d["day"] in births:
            add(d["day"], words["child"] % births[d["day"]])
    last = days[-1]["day"] if days else life["born"]
    if life.get("knows"):
        add(last, words["believes" if life["cause"] == "alive" else "believed"] % words["noun"][life["knows"]])
    if life["cause"] != "alive":
        add(life["died"], words["cause"][life["cause"]])
    told = [("%d" % a if a == b else "%d–%d" % (a, b), text) for (a, b), text, _ in lines]
    for day, texts in truths.items():
        place = max((i for i, ((a, b), _, _) in enumerate(lines) if a <= day), default=-1) + 1
        lines[place:place] = [[[day, day], None, False]] * len(texts)
        told[place:place] = [("%d" % day, text, 1) for text in texts]
    return told


def read(folder):
    folder = Path(folder)
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    days = [json.loads(line) for line in (folder / "days.jsonl").read_text(encoding="utf-8").splitlines()]
    lives = [json.loads(line) for line in (folder / "lives.jsonl").read_text(encoding="utf-8").splitlines()]
    by_being = {}
    with gzip.open(folder / "choices.jsonl.gz", "rt", encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            by_being.setdefault(row["id"], []).append(row)
    return config, days, lives, by_being


def write(folder, lang=None):
    """Write diary.html beside a run's records; returns its path. `lang`: what it opens in (else the browser says)."""
    config, days, lives, by_being = read(folder)
    selves = config.get("world") == "evolve-7"
    works, groups = (WORKS, {**GROUPS, "look": "watch"}) if selves else (CHOICES, GROUPS)
    WORDS = {lang: words_of(lang, selves, company="shared" in config) for lang in globals()["WORDS"]}
    names = {life["id"]: life["name"] for life in lives}
    born = {life["id"]: life["born"] for life in lives}
    beings = []
    for life in sorted(lives, key=lambda x: (x["born"], x["id"])):
        life["births"] = {born[c]: names[c] for c in life["children"] if c in names}
        rows = by_being.get(life["id"], [])
        if (selves or config["arm"] in LEARNS) and life.get("beliefs"):
            life["knows"] = max(life["beliefs"]["danger"], key=life["beliefs"]["danger"].get)
        beings.append({
            "n": life["name"], "g": life["generation"], "b": life["born"], "k": len(life["children"]),
            "d": len(rows), "c": life["cause"], "s": rows[0]["day"] if rows else life["born"],
            "w": "".join(str(works.index(r["choice"])) for r in rows),
            "t": {lang: tell(life, rows, names, lang, config["arm"]) for lang in WORDS}})
    last = days[-1]
    head = {lang: (WORDS[lang]["died_out"] % last["day"] if last["alive"] == 0 else WORDS[lang]["lives_on"] % (last["alive"], last["day"]))
            for lang in WORDS}
    ways, alarm = config["ways"], [[0] * len(works) for _ in range(WINDOWS)]
    for rows in by_being.values():
        for r in rows:
            if r["senses"]["alarm"] > ALARMED and r["senses"]["seal"] == 1:
                alarm[(r["day"] - 1) * WINDOWS // last["day"]][works.index(r["choice"])] += 1
    here = {}
    for tongue, words in WORDS.items():
        level = [words[k][1 + (ways[w] > usual) - (ways[w] < usual)] for k, w, usual in (("mends", "mends", 0.5), ("pays", "pace", 1.0))]
        here[tongue] = [words["ways"] % (words["noun"][ways["shelter"]], *level)
                        + (words["loud" if config["arm"] == "told" else "quiet"] if selves
                           else words["was_told" if config["arm"] == "told" else "untold"]),
                        words["in_alarm"] % words["noun"][ways["shelter"]]]
    data = {"beings": beings, "head": head, "here": here, "alarm": alarm, "seed": config["seed"], "arm": config["arm"], "lang": lang,
            "days": [[d["day"], d["alive"], int(d["storm"]), [round(r, 2) for r in d["richness"]],
                      [d["choices"][c] for c in works], int(d["alarm"] > ALARMED)] for d in days]}
    words = {lang: {k: v for k, v in WORDS[lang].items() if k in SHOWN + (SHOWN_SELVES if selves else ())} for lang in WORDS}
    body = PAGE
    if selves:
        truth = {d["day"]: [0, 0] for d in days}                   # how many carry a lie, how many are poisoned
        for rows in by_being.values():
            for r in rows:
                truth[r["day"]][0] += r["truth"]["lied"]
                truth[r["day"]][1] += r["truth"]["poisoned"]
        data["selves"] = [[*truth[d["day"]], d["choices"]["look"], int(d["fog"])] for d in days]
        for old, new in PAGE_SELVES:
            body = body.replace(old, new)
    for key, value in (("DATA", data), ("WORDS", words), ("CHOICES", list(works)), ("GROUPS", groups)):
        body = body.replace("/*%s*/" % key, json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    title = "%s · %s" % (WORDS["tr"]["title"], WORDS["en"]["title"])
    out = Path(folder) / "diary.html"
    out.write_text(body.replace("TITLE", html.escape(title)), encoding="utf-8")
    return out


SHOWN_SELVES = ("selves", "with_lie", "with_poison", "looks", "fog", "claim")
SHOWN = ("title", "arm", "groups", "lived", "seed", "storm", "alarm", "alive", "work", "rich", "beings", "tap", "more", "gen",
         "days_lived", "children", "foods", "order", "doing")

PAGE = """<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TITLE</title>
<style>
:root { color-scheme: light; --page:#f6f6f4; --card:#ffffff; --ink:#191919; --soft:#666666; --line:#e4e4e0;
  --food:#257de0; --watch:#f47230; --growth:#00b894; --rest:#c9c9c4; --storm:rgba(120,120,116,.18); }
@media (prefers-color-scheme: dark) { :root { color-scheme: dark; --page:#111111; --card:#191919; --ink:#efefef;
  --soft:#9c9c9c; --line:#2d2d2b; --food:#338ced; --watch:#e76624; --growth:#00a888; --rest:#4a4a47; --storm:rgba(170,170,166,.16); } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--ink); font: 16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 960px; margin: 0 auto; padding: 24px 16px 64px; }
header { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; }
h1 { font-size: 26px; line-height: 1.2; margin: 0 0 6px; text-wrap: balance; }
h2 { font-size: 15px; margin: 0 0 10px; }
p { margin: 0; }
#here { margin-top: 10px; font-size: 15px; }
.soft { color: var(--soft); font-size: 14px; }
.lang { display: flex; border: 1px solid var(--line); border-radius: 8px; overflow: hidden; flex: none; }
.lang button { font: inherit; font-size: 14px; padding: 6px 12px; border: 0; background: var(--card); color: var(--soft); cursor: pointer; }
.lang button[aria-pressed="true"] { background: var(--ink); color: var(--card); }
section { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 16px; margin-top: 16px; }
canvas { display: block; width: 100%; touch-action: manipulation; }
#work { height: clamp(150px, 24vw, 230px); } #alive { height: 72px; } #rich { height: 66px; } #alarm { height: 96px; }
.axis { display: flex; justify-content: space-between; color: var(--soft); font-size: 12px; margin-top: 4px; }
.legend { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 14px; color: var(--soft); margin-bottom: 10px; }
.legend i { width: 12px; height: 12px; border-radius: 3px; display: inline-block; margin-right: 6px; vertical-align: -1px; }
#told { min-height: 48px; margin-top: 10px; }
.row { display: grid; grid-template-columns: 1fr; gap: 4px 16px; align-items: center; width: 100%; padding: 9px 0;
  border: 0; border-top: 1px solid var(--line); background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; }
.row div { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 8px; }
.row b { font-weight: 600; }
@media (min-width: 720px) { .row { grid-template-columns: 270px 1fr; } }
.row small { color: var(--soft); font-size: 13px; }
.row canvas { height: 14px; }
ol { list-style: none; margin: 0 0 12px; padding: 4px 0 8px; }
li { display: grid; grid-template-columns: 108px 1fr; gap: 8px; padding: 2px 0; font-size: 15px; }
li span { color: var(--soft); font-variant-numeric: tabular-nums; }
.controls { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
.controls button, #more { font: inherit; font-size: 14px; padding: 6px 12px; border: 1px solid var(--line); border-radius: 8px; background: none; color: var(--ink); cursor: pointer; }
.controls button[aria-pressed="true"] { border-color: var(--ink); }
#more { margin-top: 12px; }
button:focus-visible { outline: 2px solid var(--food); outline-offset: 2px; }
</style>
</head>
<body>
<main>
<header>
  <div><h1 id="title"></h1><p id="head"></p><p class="soft" id="sub"></p></div>
  <div class="lang" role="group"><button data-lang="tr" aria-pressed="true">TR</button><button data-lang="en" aria-pressed="false">EN</button></div>
</header>
<p id="here"></p>
<section><h2 id="h-work"></h2><div class="legend" id="legend"></div><canvas id="work" role="img"></canvas>
  <h2 id="h-alive" style="margin-top:16px"></h2><div class="legend" id="storms"></div><canvas id="alive" role="img"></canvas>
  <h2 id="h-rich" style="margin-top:16px"></h2><canvas id="rich" role="img"></canvas>
  <h2 id="h-alarm" style="margin-top:16px"></h2><canvas id="alarm" role="img"></canvas>
  <p class="axis"><span id="from"></span><span id="to"></span></p>
  <p id="told" class="soft" aria-live="polite"></p></section>
<section><h2 id="h-beings"></h2><div class="controls" id="order"></div><div id="list"></div><button id="more"></button></section>
</main>
<script>
const DATA = /*DATA*/, WORDS = /*WORDS*/, CHOICES = /*CHOICES*/, GROUPS = /*GROUPS*/;
const KEYS = ["food", "watch", "growth", "rest"], $ = id => document.getElementById(id);
const recall = () => { try { return localStorage.getItem("diary-lang"); } catch { return null; } };
const keep = value => { try { localStorage.setItem("diary-lang", value); } catch { /* a page shown inside another keeps nothing */ } };
let lang = recall() || DATA.lang || (navigator.language || "tr").slice(0, 2), order = "born", shown = 40, picked = null, strips = [], wide = innerWidth;
if (!WORDS[lang]) lang = "tr";
const fill = (text, ...args) => { let i = 0; return text.replace(/%[ds]/g, () => args[i++]); };
const css = name => getComputedStyle(document.documentElement).getPropertyValue("--" + name).trim();
const groupOf = CHOICES.map(c => KEYS.indexOf(GROUPS[c]));
const snap = x => Math.round(x * (devicePixelRatio || 1)) / (devicePixelRatio || 1);      // whole pixels: no seams between days
const dayName = n => lang === "tr" ? n + ". gün" : "day " + n;
function canvas(el, draw) {
  const w = el.clientWidth, h = el.clientHeight, k = devicePixelRatio || 1;
  el.width = w * k; el.height = h * k; const c = el.getContext("2d"); c.scale(k, k); c.clearRect(0, 0, w, h); draw(c, w, h);
}
function buckets(width) {
  const days = DATA.days, n = Math.max(1, Math.ceil(days.length / Math.max(1, Math.floor(width / 4)))), out = [];
  for (let i = 0; i < days.length; i += n) out.push(days.slice(i, i + n));
  return out;
}
function storms(c, w, h) {
  const step = w / DATA.days.length; c.fillStyle = css("storm");
  DATA.days.forEach((d, i) => { if (d[2]) c.fillRect(snap(i * step), 0, snap((i + 1) * step) - snap(i * step), h); });
}
function marker(c, w, h) {
  if (picked === null) return; const x = (picked + .5) / DATA.days.length * w;
  c.strokeStyle = css("ink"); c.lineWidth = 1; c.beginPath(); c.moveTo(x, 0); c.lineTo(x, h); c.stroke();
}
function stack(c, x, wide, h, sums) {      // one bar of the four kinds of work, as shares of the whole
  const all = sums.reduce((a, n) => a + n, 0); if (!all) return; let y = h;
  sums.forEach((n, g) => { const t = n / all * h; if (t > 0) { c.fillStyle = css(KEYS[g]); c.fillRect(x, y - t, wide, Math.max(0, t - 1)); } y -= t; });
}
const kinds = counts => { const sums = [0, 0, 0, 0]; counts.forEach((n, k) => sums[groupOf[k]] += n); return sums; };
function charts() {
  canvas($("work"), (c, w, h) => {
    const bs = buckets(w), step = w / bs.length;
    bs.forEach((b, i) => {
      const counts = CHOICES.map((_, k) => b.reduce((a, d) => a + d[4][k], 0));
      stack(c, snap(i * step), Math.max(1, snap((i + 1) * step) - snap(i * step) - 1), h, kinds(counts));
    });
    marker(c, w, h);
  });
  canvas($("alive"), (c, w, h) => {
    storms(c, w, h); const top = Math.max(1, ...DATA.days.map(d => d[1])), step = w / DATA.days.length;
    c.strokeStyle = css("ink"); c.lineWidth = 2; c.beginPath();
    DATA.days.forEach((d, i) => { const x = (i + .5) * step, y = h - 7 - d[1] / top * (h - 12); i ? c.lineTo(x, y) : c.moveTo(x, y); }); c.stroke();
    c.fillStyle = css("watch"); DATA.days.forEach((d, i) => { if (d[5]) c.fillRect(snap(i * step), h - 4, snap((i + 1) * step) - snap(i * step), 4); });
    c.fillStyle = css("soft"); c.font = "12px system-ui"; c.fillText(String(top), 4, 13); marker(c, w, h);
  });
  canvas($("alarm"), (c, w, h) => {
    const step = w / DATA.alarm.length; DATA.alarm.forEach((counts, i) => stack(c, snap(i * step), snap((i + 1) * step) - snap(i * step) - 2, h, kinds(counts)));
  });
  canvas($("rich"), (c, w, h) => {
    const step = w / DATA.days.length, row = h / 3;
    DATA.days.forEach((d, i) => d[3].forEach((r, f) => { c.globalAlpha = Math.min(1, .08 + r / 1.6 * .92); c.fillStyle = css("food"); c.fillRect(snap(i * step), f * row, snap((i + 1) * step) - snap(i * step), row - 3); }));
    c.globalAlpha = 1; c.font = "12px system-ui"; c.fillStyle = css("ink");
    WORDS[lang].foods.forEach((n, f) => { c.fillStyle = css("card"); const t = c.measureText(n).width; c.fillRect(3, f * row + 2, t + 8, 15); c.fillStyle = css("ink"); c.fillText(n, 7, f * row + 14); });
    marker(c, w, h);
  });
}
function tellDay(i) {
  picked = i; const d = DATA.days[i], W = WORDS[lang], parts = CHOICES.map((c, k) => d[4][k] ? d[4][k] + " " + W.doing[c] : "").filter(Boolean);
  $("told").textContent = dayName(d[0]) + " · " + d[1] + (lang === "tr" ? " birey" : " beings") + (d[2] ? " · " + W.storm : "") + " · " + parts.join(", ");
  charts();
}
function lifeline(el, b) {
  canvas(el, (c, w, h) => {
    const from = 1, span = DATA.days.length, step = w / span; let i = 0;
    while (i < b.w.length) { const g = groupOf[+b.w[i]]; let j = i; while (j < b.w.length && groupOf[+b.w[j]] === g) j++;
      c.fillStyle = css(KEYS[g]); c.fillRect((b.s - from + i) * step, 2, Math.max(1, (j - i) * step), h - 4); i = j; }
  });
}
function list() {
  const W = WORDS[lang], bs = [...DATA.beings];
  if (order === "long") bs.sort((a, b) => b.d - a.d); if (order === "kids") bs.sort((a, b) => b.k - a.k);
  const box = $("list"); box.textContent = ""; strips = [];
  bs.slice(0, shown).forEach(b => {
    const row = document.createElement("button"); row.className = "row"; row.setAttribute("aria-expanded", "false");
    const who = document.createElement("div"), name = document.createElement("b"), small = document.createElement("small"), strip = document.createElement("canvas");
    name.textContent = b.n; small.textContent = [fill(W.gen, b.g), fill(W.days_lived, b.d), b.k ? fill(W.children, b.k) : ""].filter(Boolean).join(" · ");
    who.append(name, small); row.append(who, strip); box.append(row); strips.push([strip, b]); lifeline(strip, b);
    row.addEventListener("click", () => {
      const open = row.getAttribute("aria-expanded") === "true"; row.setAttribute("aria-expanded", String(!open));
      if (open) { row.nextSibling.remove(); return; }
      const ol = document.createElement("ol");
      b.t[lang].forEach(([days, text]) => { const li = document.createElement("li"), s = document.createElement("span"); s.textContent = dayName(days); li.append(s, text); ol.append(li); });
      row.after(ol);
    });
  });
  $("more").hidden = shown >= bs.length; $("more").textContent = W.more;
}
function all() {
  const W = WORDS[lang]; document.documentElement.lang = lang;
  $("title").textContent = W.title; $("head").textContent = DATA.head[lang];
  $("here").textContent = DATA.here[lang][0]; $("h-alarm").textContent = DATA.here[lang][1]; $("alarm").setAttribute("aria-label", DATA.here[lang][1]);
  $("sub").textContent = [W.arm[DATA.arm], fill(W.seed, DATA.seed), fill(W.lived, DATA.beings.length)].join(" · ");
  for (const [id, key] of [["h-work", "work"], ["h-alive", "alive"], ["h-rich", "rich"], ["h-beings", "beings"]]) $(id).textContent = W[key];
  $("legend").innerHTML = KEYS.map(k => `<span><i style="background:var(--${k})"></i>${W.groups[k]}</span>`).join("");
  $("storms").innerHTML = `<span><i style="background:var(--storm);border:1px solid var(--line)"></i>${W.storm}</span><span><i style="background:var(--watch)"></i>${W.alarm}</span>`;
  $("from").textContent = dayName(DATA.days[0][0]); $("to").textContent = dayName(DATA.days[DATA.days.length - 1][0]);
  for (const id of ["work", "alive", "rich"]) $(id).setAttribute("aria-label", W[id]);
  if (picked === null) $("told").textContent = W.tap; else tellDay(picked);
  $("order").innerHTML = ""; Object.entries(W.order).forEach(([k, v]) => { const b = document.createElement("button"); b.textContent = v; b.setAttribute("aria-pressed", String(k === order)); b.onclick = () => { order = k; all(); }; $("order").append(b); });
  document.querySelectorAll("[data-lang]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
  charts(); list();
}
["work", "alive", "rich"].forEach(id => { const el = $(id), at = e => { const r = el.getBoundingClientRect(); tellDay(Math.min(DATA.days.length - 1, Math.max(0, Math.floor((e.clientX - r.left) / r.width * DATA.days.length)))); };
  el.addEventListener("click", at); el.addEventListener("pointermove", e => { if (e.pointerType === "mouse") at(e); }); });
document.querySelectorAll("[data-lang]").forEach(b => b.onclick = () => { lang = b.dataset.lang; keep(lang); all(); });
$("more").onclick = () => { shown += 40; list(); };
addEventListener("resize", () => {      // a phone's address bar comes and goes while one reads: that must not close a life
  if (innerWidth === wide) return;
  wide = innerWidth; charts(); strips.forEach(([strip, b]) => lifeline(strip, b));
});
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", all);
all();
</script>
</body>
</html>
"""

# what the page of a run of evolve-7 has besides: one chart, lines that are the world's, and what its sentences do not claim
PAGE_SELVES = (
    ("#alarm { height: 96px; }", "#alarm { height: 96px; } #self { height: 96px; } li.truth { font-style: italic; color: var(--soft); }"),
    ('<canvas id="alarm" role="img"></canvas>', '<canvas id="alarm" role="img"></canvas>\n  <h2 id="h-self" style="margin-top:16px"></h2>'
     '<div class="legend" id="selves"></div><canvas id="self" role="img"></canvas>'),
    ('</section>\n</main>', '</section>\n<p class="soft" id="claim" style="margin-top:16px"></p>\n</main>'),
    ('  canvas($("rich"), (c, w, h) => {', """  canvas($("self"), (c, w, h) => {
    const S = DATA.selves, step = w / S.length, top = Math.max(.1, ...S.map((s, i) => Math.max(s[0], s[1], s[2]) / Math.max(1, DATA.days[i][1])));
    c.fillStyle = css("storm"); S.forEach((s, i) => { if (s[3]) c.fillRect(snap(i * step), 0, snap((i + 1) * step) - snap(i * step), h); });
    c.fillStyle = css("rest"); S.forEach((s, i) => { const t = s[2] / Math.max(1, DATA.days[i][1]) / top * (h - 14); c.fillRect(snap(i * step), h - t, Math.max(1, snap((i + 1) * step) - snap(i * step)), t); });
    [[1, "food"], [0, "watch"]].forEach(([k, colour]) => { c.strokeStyle = css(colour); c.lineWidth = 2; c.beginPath();
      S.forEach((s, i) => { const x = (i + .5) * step, y = h - 1 - s[k] / Math.max(1, DATA.days[i][1]) / top * (h - 14); i ? c.lineTo(x, y) : c.moveTo(x, y); }); c.stroke(); });
    c.fillStyle = css("soft"); c.font = "12px system-ui"; c.fillText((lang === "tr" ? "%" : "") + Math.round(100 * top) + (lang === "tr" ? "" : " %"), 4, 12); marker(c, w, h);
  });
  canvas($("rich"), (c, w, h) => {"""),
    ("b.t[lang].forEach(([days, text]) => { const li = document.createElement(\"li\"), s = document.createElement(\"span\");",
     "b.t[lang].forEach(([days, text, truth]) => { const li = document.createElement(\"li\"), s = document.createElement(\"span\"); if (truth) li.className = \"truth\";"),
    ('  $("from").textContent', """  $("h-self").textContent = W.selves; $("self").setAttribute("aria-label", W.selves); $("claim").textContent = W.claim;
  $("selves").innerHTML = [["watch", "with_lie"], ["food", "with_poison"], ["rest", "looks"], ["storm", "fog"]].map(([k, t]) => `<span><i style="background:var(--${k})"></i>${W[t]}</span>`).join("");
  $("from").textContent"""),
    ('["work", "alive", "rich"].forEach(id => { const el', '["work", "alive", "rich", "self"].forEach(id => { const el'),
)


def main():
    ap = argparse.ArgumentParser(description="Tell a run of beings.py or selves.py (made with --choices) as one page.")
    ap.add_argument("folder", type=Path)
    ap.add_argument("--lang", choices=sorted(WORDS), help="the language the page opens in (default: the reader's browser says)")
    args = ap.parse_args()
    if not (args.folder / "choices.jsonl.gz").exists():
        print("%s holds no choices: run it with --choices" % args.folder, file=sys.stderr)
        return 1
    print(write(args.folder, args.lang))
    return 0


if __name__ == "__main__":
    sys.exit(main())
