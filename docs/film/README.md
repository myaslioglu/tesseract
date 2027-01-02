# The film and the four-page summary

A short cartoon and four printed pages that say, very simply, what Tesseract is. They are in [../media/](../media/), in
Turkish and in English, and the film plays at [myaslioglu.github.io/tesseract](https://myaslioglu.github.io/tesseract/)
(the page is [../site/](../site/)):

- `tesseract-film-tr.mp4`, `tesseract-film-en.mp4`: three minutes, silent, with captions.
- `tesseract-ozet-tr.pdf`, `tesseract-summary-en.pdf`: four A4 pages: the stories, what was found, what did not work,
  what it does not show.

**The stories are true, the drawings are drawings.** Names, days and numbers come from three real runs:

| who | the run | its report |
|---|---|---|
| Pelin, Güneş, Asya, Yıldız, Nehir | hive 1030 of the study of evolve-6 | [../EVOLVE6.md](../EVOLVE6.md) |
| Nil and its child Elif | hive 3003 of the study of evolve-7 | [../EVOLVE7.md](../EVOLVE7.md), "A parent and a child" |
| Tan, Su, İpek, another Asya, Emir | hive 6045 of the study of evolve-8 | [../MEMORY.md](../MEMORY.md), "From mouth to mouth" |

The faces, what the beings wear on their heads and the backgrounds are drawings. The beings are programs in a
simulation; they feel nothing. Where the film says that one doubts or is tired, it names a number that the program
keeps, as the diary of a run does. The later scenes tell of no single hive: a hive on its owner's computer
([../TALK.md](../TALK.md)), the file it comes back from ([../AGAIN.md](../AGAIN.md)), the riddles of its nights
([../CODE.md](../CODE.md), [../BETTER.md](../BETTER.md)), its machine ([../MACHINE.md](../MACHINE.md)), and what did
not work. Their numbers stand in those reports, and `scenes.js` says beside each scene where. **The chat on the phone
is made up**, and the film says so: no real owner's talk is shown anywhere, and the bars of the computer's day are a
drawing too.

Every name, day and number that is told of the three hives was checked against the runs: a program lived them once more
and held the film to what it found. That program belongs to [the core of Tesseract](../CORE.md) and is not in this repository.

```
cd docs/film
node render.mjs film.html en --video film.mp4    # the film; needs Chrome (or chrome-headless-shell) and ffmpeg
node render.mjs film.html en --sheet sheet.png --from 60 --to 120 --n 16    # moments of it on one sheet, to look at
node render.mjs summary.html en --pdf summary.pdf
```

`characters.js` draws the beings and their things, `scenes.js` the scenes with their captions and the fact behind each.
`film.html` plays the film when a browser opens it (`?lang=en` or `?lang=tr`), `summary.html` is the four pages. The
letters are Baloo 2, under the SIL Open Font License (`fonts/OFL.txt`).
