# The film and the two-page summary

A short cartoon and two printed pages that say, very simply, what Tesseract is. They are in [../media/](../media/), in
Turkish and in English, and the film plays at [myaslioglu.github.io/tesseract](https://myaslioglu.github.io/tesseract/)
(the page is [../site/](../site/)):

- `tesseract-film-tr.mp4`, `tesseract-film-en.mp4`: a minute and a half, silent, with captions.
- `tesseract-ozet-tr.pdf`, `tesseract-summary-en.pdf`: two A4 pages.

**The story is true, the drawings are drawings.** Pelin, Güneş, Asya, Yıldız and Nehir are beings of one real run of the
study of evolve-6 (hive 1030; see [../EVOLVE6.md](../EVOLVE6.md)). Their names, the days and the numbers come from that run.
Their faces, and the figures in the background, do not. They are programs in a simulation; they feel nothing.

```
python3 docs/film/facts.py                       # lives that hive once more and checks every day and number told
cd docs/film
node render.mjs film.html en --video film.mp4    # the film, about a minute; needs Chrome (or chrome-headless-shell) and ffmpeg
node render.mjs summary.html en --pdf summary.pdf
```

`characters.js` draws the beings and their things, `scenes.js` the scenes with their captions and the fact behind each.
`film.html` plays the film when a browser opens it (`?lang=en` or `?lang=tr`), `summary.html` is the two pages. The
letters are Baloo 2, under the SIL Open Font License (`fonts/OFL.txt`).
