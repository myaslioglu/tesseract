#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""diary.py — the life of a colony of evolve-6, 7 or 8 as one page: what each being did, day by day, and why.

Usage: python3 beings.py --seed 7 --ancestors data/evolve6/ancestors.json --out runs/s7 --choices
       python3 diary.py runs/s7              # writes runs/s7/diary.html
       python3 diary.py runs/s7 --lang tr    # opens in Turkish whatever the reader's browser speaks

The page is one file, in Turkish and in English, that needs nothing from anywhere else. Every reason in it is the
one the being recorded when it chose (mind.Reason); nothing is worked out afterwards. In a run of evolve-7 (selves.py) it
also tells what the world did to a being and hid from it; those lines stand in brackets, for the reader alone. In a run of
evolve-8 (memory.py) it tells what a being knows of the great hunger and from whom, and how the hive came through each.
"""
import argparse
import gzip
import html
import json
import sys
from pathlib import Path

from beings import LEARNS
from memory import WORKS as ALL_WORKS
from mind import CHOICES, DRIVES
from selves import FALSELY, WORKS

GROUPS = {"feed": "food", "guard": "watch", "repair": "watch", "study": "growth", "breed": "growth", "help": "growth", "rest": "rest"}
MORE_GROUPS = {"look": "watch", "store": "food", "tell": "growth"}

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


# and what a run of evolve-8 has to say besides that of evolve-7: the great hunger, and what is known of it
MEMORY = {
    "en": {
        "choice": {"store": "I store food", "tell": "I gather the young and tell"},
        "doing": {"store": "storing food", "tell": "telling the young"},
        "noun": {"store": "storing food", "tell": "telling"},
        "drive": {"unease": "the evenings are red", "legacy": "what I know should not die with me"},
        "groups": {"food": "feed, store food", "growth": "study, help, breed, tell"},
        "arm": {"forgets": "nobody speaks of the great hunger, and children are born knowing nothing of it",
                "descent": "of the great hunger they know what their parents hand on by birth",
                "told": "what they know of the great hunger goes from mouth to mouth",
                "tellers": "some of the old are storytellers, and give days of their own to tell the young of the great hunger",
                "written": "what they know of the great hunger they write in a book",
                "both": "they tell each other of the great hunger, and write it in a book",
                "weighed": "they write of the great hunger in a book, and newer pages count for more",
                "knowing": "from the second great hunger on the world tells them what helps"},
        "do": {"store": "store food", "study": "study", "guard": "stand guard"},
        "useless": "%s does not help", "when_red": "when the evenings turn red, %s", "try": {"store": "I will try storing food",
                "study": "I will try studying", "guard": "I will try standing guard"}, "all_the_same": "%s all the same",
        "red": "the evenings turn red: something is coming. %s", "ignorant": "I do not know what helps",
        "knows": {"lived": "I have lived through this. I remember: %s", "line": "I have never lived this. My line knows: %s",
                  "told": "I have never lived this. I was told: %s", "read": "I have never lived this. The book says: %s",
                  "world": "The world tells me: %s"},
        "otherwise": {"lived": "I remembered it otherwise: %s", "line": "My line knew it otherwise: %s",
                      "told": "I had been told otherwise: %s", "read": "The book had it otherwise: %s",
                      "world": "The world told it otherwise: %s"},
        "over": "the great hunger is over. Leaving out who died of old age or in a storm, alive are %s. %s",
        "over_for_all": "the great hunger is over. Nobody who saw it begin is alive, and none of them starved. %s", "best": "Those who %s came through best. ", "who_did": {"store": "%s who stored food", "study": "%s who studied",
                "guard": "%s who stood guard", "nothing": "%s who did little"},
        "of_them": "%(alive)d of %(all)d", "none_of": "none of %(all)d",
        "those": {"store": "stored food", "study": "studied", "guard": "stood guard", "nothing": "did little"},
        "lesson": "What I take from it: %s", "no_lesson": "I do not know what helped",
        "come": "the great hunger has come: there is hardly anything to eat",
        "ready": ("(what helps here is %s; it did nothing of it)", "(what helps here is %s; it did a little of it)",
                  "(what helps here is %s; it is ready)"),
        "listens": ("nobody listens", "%s listens", "%s listen"), "and": " and ", "others": "%d more",
        "gets_through": " What gets one through a great hunger here is %s", "and_then": ", and from the third on %s",
        "hungers": "The great hungers", "lean": "great hunger", "red_evenings": "red evenings",
        "span": "Days %d to %d", "since": "From day %d",
        "sign": "%d were alive when the evenings turned red. ",
        "saw": ("None of them had ever lived through one. ", "Nobody who lived through the last one was alive any more. ",
                "%d of them had lived through the last one. "),
        "knew": ("Nobody knew what helps.", "%d of them knew what helps.", "All of them knew what helps."),
        "went": "Of %d who saw it begin %d were alive at its end", "went_so": "; %s", "of_what": {
            "starved": "%d starved", "killed": "%d died in storms", "old age": "%d died of old age"},
        "unfinished": "The page ends before it is over.", "nobody_left": "Nobody lived to its end.",
        "deeds": {"store": "stored food", "study": "studied", "guard": "stood guard", "nothing": "did little"}, "helps_here": "this helps here",
        "changed": "The world had changed: what helped before no longer did. ",
        "bars": "The bars: what they did in the red evenings, and in green who was alive at the end. Who died of old age or in a storm is "
                "not counted.",
    },
    "tr": {
        "choice": {"store": "yiyecek saklıyorum", "tell": "gençleri toplayıp anlatıyorum"},
        "doing": {"store": "yiyecek saklıyor", "tell": "gençlere anlatıyor"},
        "noun": {"store": "yiyecek saklamak", "tell": "anlatmak"},
        "drive": {"unease": "akşamlar kızıl", "legacy": "bildiğim benimle ölmesin"},
        "groups": {"food": "beslenme, yiyecek saklama", "growth": "çalışma, yardım, üreme, anlatma"},
        "arm": {"forgets": "büyük kıtlığı kimse anlatmaz, çocuklar ondan habersiz doğar",
                "descent": "büyük kıtlık hakkında bildikleri, ebeveynlerinden doğuştan geçer",
                "told": "büyük kıtlık hakkında bildikleri ağızdan ağıza geçer",
                "tellers": "yaşlıların bazısı hikâye anlatıcısıdır, günlerini verip gençlere büyük kıtlığı anlatır",
                "written": "büyük kıtlık hakkında bildiklerini bir kitaba yazarlar",
                "both": "büyük kıtlığı birbirlerine anlatır, bir kitaba da yazarlar",
                "weighed": "büyük kıtlığı bir kitaba yazarlar, yeni sayfalar daha çok sayılır",
                "knowing": "ikinci büyük kıtlıktan başlayarak neyin işe yaradığını dünya söyler"},
        "do": {"store": "yiyecek sakla", "study": "çalış", "guard": "nöbet tut"},
        "useless": "%s işe yaramıyor", "when_red": "akşamlar kızarınca %s", "try": {"store": "Yiyecek saklamayı deneyeceğim",
                "study": "Çalışmayı deneyeceğim", "guard": "Nöbet tutmayı deneyeceğim"}, "all_the_same": "Ben yine de %s",
        "red": "akşamlar kızardı: bir şey geliyor. %s", "ignorant": "Neyin işe yaradığını bilmiyorum",
        "knows": {"lived": "Bunu yaşadım. Hatırladığım: %s", "line": "Bunu hiç yaşamadım. Soyumdan bildiğim: %s",
                  "told": "Bunu hiç yaşamadım. Bana anlatılan: %s", "read": "Bunu hiç yaşamadım. Kitapta yazan: %s",
                  "world": "Dünya söylüyor: %s"},
        "otherwise": {"lived": "Hatırladığım başkaydı: %s", "line": "Soyumdan bildiğim başkaydı: %s",
                      "told": "Bana anlatılan başkaydı: %s", "read": "Kitapta yazan başkaydı: %s",
                      "world": "Dünyanın söylediği başkaydı: %s"},
        "over": "büyük kıtlık bitti. Yaşlılıktan ya da fırtınada ölenler bir yana, sağ kalan: %s. %s",
        "over_for_all": "büyük kıtlık bitti. Başladığını görenlerden kimse sağ değil, açlıktan ölen de yok. %s", "best": "En iyi atlatanlar: %s. ", "who_did": {"store": "yiyecek saklayanlardan %s",
                "study": "çalışanlardan %s", "guard": "nöbet tutanlardan %s", "nothing": "pek bir şey yapmayanlardan %s"},
        "of_them": "%(alive)d/%(all)d", "none_of": "0/%(all)d",
        "those": {"store": "yiyecek saklayanlar", "study": "çalışanlar", "guard": "nöbet tutanlar", "nothing": "pek bir şey yapmayanlar"},
        "lesson": "Aklımda kalan: %s", "no_lesson": "Neyin işe yaradığını anlayamadım",
        "come": "büyük kıtlık geldi: yiyecek yok denecek kadar az",
        "ready": ("(burada işe yarayan %s; o hiç yapmadı)", "(burada işe yarayan %s; o biraz yaptı)", "(burada işe yarayan %s; o hazır)"),
        "listens": ("kimse dinlemiyor", "%s dinliyor", "%s dinliyor"), "and": " ve ", "others": "%d birey daha",
        "gets_through": " Burada büyük kıtlığı atlatmaya yarayan: %s", "and_then": "; üçüncüsünden sonra: %s",
        "hungers": "Büyük kıtlıklar", "lean": "büyük kıtlık", "red_evenings": "kızıl akşamlar",
        "span": "%d–%d. günler", "since": "%d. günden sonra",
        "sign": "Akşamlar kızardığında %d birey yaşıyordu. ",
        "saw": ("Hiçbiri daha önce bir kıtlık yaşamamıştı. ", "Bir öncekini yaşayanlardan kimse sağ değildi. ",
                "%d tanesi bir öncekini yaşamıştı. "),
        "knew": ("Neyin işe yaradığını kimse bilmiyordu.", "%d tanesi neyin işe yaradığını biliyordu.",
                 "Hepsi neyin işe yaradığını biliyordu."),
        "went": "Başladığını gören %d bireyin %d tanesi sonunda sağdı", "went_so": "; %s öldü", "of_what": {
            "starved": "%d tanesi açlıktan", "killed": "%d tanesi fırtınada", "old age": "%d tanesi yaşlılıktan"},
        "unfinished": "Sayfa bittiğinde henüz bitmemişti.", "nobody_left": "Sonunu gören olmadı.",
        "deeds": {"store": "yiyecek sakladı", "study": "çalıştı", "guard": "nöbet tuttu", "nothing": "pek bir şey yapmadı"},
        "helps_here": "burada işe yarayan bu",
        "changed": "Dünya değişmişti: önce işe yarayan artık yaramıyordu. ",
        "bars": "Çubuklar: kızıl akşamlarda ne yaptıkları; yeşil, sonunda sağ olanlar. Yaşlılıktan ya da fırtınada ölenler sayılmadı.",
    },
}


def words_of(lang, selves=False, company=False, memory=False):
    """The words of a language; for a run of evolve-7 with what it has to say besides, and more where beings speak."""
    words = WORDS[lang]
    for more in (SELVES,) * selves + (COMPANY,) * company + (MEMORY,) * memory:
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
    """What the others said to a being since yesterday: how it looks to them, once while they go on saying it, their advice,
    and what they know of the great hunger."""
    for who, what in day["me"].get("said", ()):
        if [who, what] not in before:
            yield words["said"]["%s %s" % (who, what)]
    if "advice" in day["me"]:
        adviser, work = day["me"]["advice"]
        yield words["advice"] % (names.get(adviser, "?"), words["noun"][work])
    if "heard" in day["me"]:
        teller, says = day["me"]["heard"]
        yield "%s: %s" % (names.get(teller, "?"), words["when_red"] % saying(says, words))


def capital(text, lang):
    """The first letter made large; in Turkish i becomes İ."""
    return ("İ" if lang == "tr" and text[0] == "i" else text[0].upper()) + text[1:]


def saying(says, words):
    """[a way, whether it helps] as one says it."""
    way, helps = says
    return words["do"][way] if helps else words["useless"] % words["noun"][way]


def otherwise(before, after):
    """Whether what a being knew before does not go with what it has seen."""
    if not before or not after:
        return False
    return before[1] != after[1] if before[0] == after[0] else before[1] and after[1]


def fates(story, words, lesson, after):
    """Of those who had done each thing, how many are alive; who came through best, unless the lesson goes by many others and not by
    them; then the lesson."""
    told = [words["who_did"][way] % (words["of_them" if alive else "none_of"] % {"alive": alive, "all": there})
            for way, (there, alive, _) in story.items() if there]
    if not told:
        return words["over_for_all"] % lesson
    well = {way: came for way, (there, _, came) in story.items() if there}
    best = [way for way in well if well[way] == max(well.values())]
    told_best = len(best) == 1 < len(well) and not (after and after[1] and after[0] != best[0])
    return words["over"] % (", ".join(told), (words["best"] % words["those"][best[0]] if told_best else "") + lesson)


def of_the_hunger(day, words, book, lang):
    """evolve-8, before the day's deed: what a being heard, what it draws from a hunger, and what it sets its mind on."""
    me = day["me"]
    if "over" in me:
        over = me["over"]
        lesson = words["lesson"] % (words["when_red"] % saying(over["after"], words)) if over["after"] else words["no_lesson"]
        if otherwise(over["before"], over["after"]):
            lesson += ". " + words["otherwise"][over["how"]] % saying(over["before"], words)
        yield fates(book[over["k"]]["story"], words, lesson, over["after"])
    if "plan" in me:
        way, held = me["plan"]["way"], me["plan"]["held"]
        said = words["knows"][me["plan"]["how"]] % saying(held, words) if held else words["ignorant"]
        if held != [way, True]:                              # it does another thing than what it knows to help
            attempt = words["try"][way]
            all_the_same = bool(held) and (held[1] or held[0] == way)
            said += ". " + (words["all_the_same"] % (attempt[0].lower() + attempt[1:] if lang == "tr" else attempt) if all_the_same else attempt)
        yield words["red"] % said
    if "hunger" in day["truth"]:
        yield words["come"]


def told_on(day, words, names, lang):
    """evolve-8, after the day's deed: who listened to a storyteller."""
    tells = day["me"].get("tells")
    if tells:
        who = [names.get(x, "?") for x in tells["to"]]
        some = who if len(who) <= 3 else who[:3] + [words["others"] % (len(who) - 3)]
        listen = words["listens"][min(2, len(who))]
        if some:
            listen %= some[0] if len(some) == 1 else ", ".join(some[:-1]) + words["and"] + some[-1]
        yield "“%s.” %s" % (capital(words["when_red"] % saying(tells["says"], words), lang), listen)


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
        if "hunger" in d["truth"]:
            way, ready = d["truth"]["hunger"]
            found.setdefault(d["day"], []).append(words["ready"][int(ready > 0) + int(ready == 1)] % words["noun"][way])
    return found


def tell(life, days, names, lang, arm=None, book=None):
    """A being's life as lines: (which days, what). Days alike in what and why are told once.

    In a life of evolve-7 a line of three is the world's, not the being's: what it was not told. `book`: the great hungers of
    a run of evolve-8.
    """
    selves, memory = "harmed" in life, book is not None
    words, lines = words_of(lang, selves, company=selves, memory=memory), []
    births, truths = life.get("births") or {}, {}
    if selves:
        words = words if memory else as_said_in(arm, words)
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
        for text in of_the_hunger(d, words, book, lang) if memory else ():
            add(d["day"], text)
        add(d["day"], deed(d, words), fold=not (selves and (d["me"].get("look") or d["day"] in truths)))
        for text in told_on(d, words, names, lang) if memory else ():
            add(d["day"], text)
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


def what_helps(ways, words):
    """evolve-8: what gets one through a great hunger in this hive, and what does when the world has changed."""
    if not ways:
        return ""
    then = words["and_then"] % words["noun"][ways[-1]] if ways[-1] != ways[0] else ""
    return words["gets_through"] % words["noun"][ways[0]] + then + "."


def of_a_hunger(k, book, arm, alive_at_last, words):
    """evolve-8: one great hunger, for the reader: who had seen one before, who knew what helps, and what became of them."""
    h, alive = book[k], book[k]["alive_at_sign"]
    saw, knew = h["saw"], alive if arm == "knowing" and k else round(h["know"] * alive)
    text = words["sign"] % alive + (words["saw"][2] % saw if saw else words["saw"][min(k, 1)])
    if k and h["way"] != book[k - 1]["way"]:
        text += words["changed"]
    text += words["knew"][0] if not knew else words["knew"][2] if knew == alive else words["knew"][1] % knew
    if "day" in h:
        died = ", ".join(words["of_what"][cause] % n for cause, n in h["died"].items() if n)
        text += " " + words["went"] % (h["there"], h["through"]) + (words["went_so"] % died if died else "") + "."
    else:
        text += " " + words["unfinished" if alive_at_last else "nobody_left"]
    return [words["span"] % (h["start"], h["day"]) if "day" in h else words["since"] % h["start"], text]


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
    memory = config.get("world") == "evolve-8"
    selves = memory or config.get("world") == "evolve-7"
    works = ALL_WORKS if memory else WORKS if selves else CHOICES
    groups = {**GROUPS, **{work: MORE_GROUPS[work] for work in works if work not in GROUPS}}
    book = json.loads((Path(folder) / "book.json").read_text(encoding="utf-8")) if memory else None
    WORDS = {lang: words_of(lang, selves, company="shared" in config, memory=memory) for lang in globals()["WORDS"]}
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
            "t": {lang: tell(life, rows, names, lang, config["arm"], book) for lang in WORDS}})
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
                        + (words["loud" if config["arm"] == "told" and not memory else "quiet"] if selves
                           else words["was_told" if config["arm"] == "told" else "untold"])
                        + (what_helps(config["helps"], words) if memory else ""),
                        words["in_alarm"] % words["noun"][ways["shelter"]]]
    data = {"beings": beings, "head": head, "here": here, "alarm": alarm, "seed": config["seed"], "arm": config["arm"], "lang": lang,
            "days": [[d["day"], d["alive"], int(d["storm"]), [round(r, 2) for r in d["richness"]],
                      [d["choices"][c] for c in works], int(d["alarm"] > ALARMED)] for d in days]}
    shown = SHOWN + (SHOWN_SELVES if selves else ()) + (SHOWN_MEMORY if memory else ())
    words = {lang: {k: v for k, v in WORDS[lang].items() if k in shown} for lang in WORDS}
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
    if memory:
        spans = [(h["start"], config["params"]["lasts"], config["params"]["red_evenings"]) for h in book]
        data["lean"] = [max([2 * (start <= d["day"] < start + lasts) or int(start - red <= d["day"] < start) for start, lasts, red in spans],
                            default=0) for d in days]
        data["hungers"] = [{**{k: h.get(k) for k in ("start", "way", "story")},
                            "t": {lang: of_a_hunger(k, book, config["arm"], last["alive"], WORDS[lang]) for lang in WORDS}} for k, h in enumerate(book)]
        for old, new in PAGE_MEMORY:
            body = body.replace(old, new)
    for key, value in (("DATA", data), ("WORDS", words), ("CHOICES", list(works)), ("GROUPS", groups)):
        body = body.replace("/*%s*/" % key, json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    title = "%s · %s" % (WORDS["tr"]["title"], WORDS["en"]["title"])
    out = Path(folder) / "diary.html"
    out.write_text(body.replace("TITLE", html.escape(title)), encoding="utf-8")
    return out


SHOWN_SELVES = ("selves", "with_lie", "with_poison", "looks", "fog", "claim")
SHOWN_MEMORY = ("hungers", "lean", "red_evenings", "deeds", "helps_here", "bars")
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

# and what the page of a run of evolve-8 has besides that: the hungers in the charts, and a section that tells of each
PAGE_MEMORY = (
    ("--storm:rgba(120,120,116,.18); }", "--storm:rgba(120,120,116,.18); --lean:rgba(196,140,20,.32); --red:#c62828; }"),
    ("--storm:rgba(170,170,166,.16); }", "--storm:rgba(170,170,166,.16); --lean:rgba(226,170,60,.30); --red:#e5534b; }"),
    ("li.truth {", """h3 { font-size: 15px; margin: 14px 0 4px; }
.fate { display: grid; grid-template-columns: 1fr auto; gap: 2px 12px; margin-top: 8px; font-size: 14px; }
.fate i { grid-column: 1 / -1; display: block; height: 10px; background: var(--rest); border-radius: 3px; overflow: hidden; }
.fate b { display: block; height: 100%; background: var(--growth); }
li.truth {"""),
    ("function storms(c, w, h) {\n  const step = w / DATA.days.length;", """function storms(c, w, h) {
  const step = w / DATA.days.length;
  DATA.lean.forEach((k, i) => { if (k) { c.fillStyle = css(k === 1 ? "red" : "lean"); c.fillRect(snap(i * step), 0, snap((i + 1) * step) - snap(i * step), h); } });
 """),
    ('<section><h2 id="h-beings"></h2>', '<section><h2 id="h-hungers"></h2><p class="soft" id="bars"></p><div id="hungers"></div></section>\n<section><h2 id="h-beings"></h2>'),
    ('(d[2] ? " · " + W.storm : "")', '(d[2] ? " · " + W.storm : "") + (DATA.lean[i] ? " · " + (DATA.lean[i] === 1 ? W.red_evenings : W.lean) : "")'),
    ('${W.alarm}</span>`;', """${W.alarm}</span>`
    + `<span><i style="background:var(--red)"></i>${W.red_evenings}</span><span><i style="background:var(--lean);border:1px solid var(--line)"></i>${W.lean}</span>`;
  const most = Math.max(1, ...DATA.hungers.flatMap(h => Object.values(h.story || {}).map(n => n[0])));
  $("h-hungers").textContent = W.hungers; $("bars").textContent = W.bars;
  $("hungers").innerHTML = DATA.hungers.map(h => `<article><h3>${h.t[lang][0]}</h3><p>${h.t[lang][1]}</p>` + Object.entries(h.story || {}).filter(([, n]) => n[0]).map(([way, [all, alive]]) =>
    `<div class="fate"><span>${W.deeds[way]}${way === h.way ? ` <small class="soft">· ${W.helps_here}</small>` : ""}</span><span>${alive} / ${all}</span><i style="width:${100 * all / most}%"><b style="width:${100 * alive / all}%"></b></i></div>`).join("") + "</article>").join("");"""),
)


def main():
    ap = argparse.ArgumentParser(description="Tell a run of beings.py, selves.py, mirrors.py or memory.py (made with --choices) as a page.")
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
