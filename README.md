# ongistudio.app

The website for **Ongi Studio** (온기 스튜디오): a home page with links to the studio's
apps, plus GamLog's app page, privacy policy and support page. Plain static HTML and one
stylesheet, served by GitHub Pages from `main` at <https://ongistudio.app>.

| Path | Page |
|---|---|
| `/` | Studio home: the apps (Split Peak, GamLog, SugoBee), what we care about, why "Ongi", contact |
| `/gamlog/`, `/gamlog/ko/` | GamLog app page, English and Korean ("coming soon to the App Store and Google Play"; iPhone and Android) |
| `/gamlog/privacy/`, `/gamlog/privacy/ko/` | GamLog privacy policy (the URL for App Store Connect) |
| `/gamlog/privacy/health-data/` | GamLog Consumer Health Data Privacy Policy (Washington My Health My Data Act and similar laws), linked on its own from the home and GamLog footers |
| `/sugobee/`, `/sugobee/ko/`, `/sugobee/ja/` | SugoBee app page in English, Korean and Japanese (on the App Store and Google Play since 2026-12-01) |
| `/sugobee/privacy/` (+ `ko/`, `ja/`) | SugoBee privacy policy, built by `sync_privacy.py` |
| `/support/` | Support for both apps, with a Korean section at `#ko` (the App Store support URL) |
| `/404.html` | Not-found page (GitHub Pages serves it for missing paths) |

No scripts, cookies, analytics or third-party requests: fonts and images are self-hosted,
and a test enforces it.

## Preview and test

```bash
python3 -m http.server 8737
```

```bash
python3 -m unittest discover -s tests -v
```

The tests (standard library only, also run in CI) check page structure, alt text, that every
internal link and asset exists, that nothing loads from another site, WCAG AA contrast for
every colour token in light and dark, the Korean font subset, and the wording rules below.

## Wording rules (pinned by tests)

- GamLog pages say up front that GamLog doesn't measure blood pressure or diagnose (Apple 1.4.1).
- GamLog pages show no prices and never say "free" / "무료", same as the App Store screenshots.
- No GamLog store links (App Store or Google Play) until they're live; then add them and drop "coming soon". SugoBee is live on both and links both.
- The SugoBee mascot is called SugoBee, same as the app (never "Sugo"), and the name stays in Latin letters in every language.
- SugoBee pages say pay figures are estimates and name no price.
- "HIPAA" never appears.
- The Consumer Health Data Privacy Policy has its own link, with that exact name, on the home page and the GamLog page (Washington AG: a separate, distinct homepage link).
- The only email addresses on the site are `support@ongistudio.app` and `support@splitpeak.me`.

## Logo and hero art

- **Logo (interim, chosen 2026-11-26):** the "ongi studio" wordmark in Fraunces Soft whose first
  i-dot is a small ember app tile; the favicon is that tile-dotted ı on a cream tile. Option 5 of
  round 2 on the design canvas, kept until a final mark is picked. It is drawn as outlines by
  `scripts/make_logo.py`. Narrow phones with three nav items show the square mark instead.
- **Hero art:** our app icons (Split Peak, GamLog, SugoBee) rising out of an ember glow (round 3, "R2", glow centred), built in
  CSS (`.hero-art` in `site.css`) so it scales with the page and honours reduced motion.

## Generated files

These scripts live in `scripts/` and read from the GamLog repo checked out next to this one
(`../bp-log`). Rerun them, don't hand-edit their output.

| Script | Writes | Rerun when |
|---|---|---|
| `sync_privacy.py` | `gamlog/privacy/**` from `bp-log/GamLog/Resources/privacy-{en,ko}.md` and `health-data-en.md` | the policy text changes (bump the date line in the source files; the pages take it from there) |
| `build_fonts.py` | `assets/fonts/*.woff2`, the Jua Korean subset and `jua-subset.txt` | Korean copy changes (a test fails if a syllable is missing) |
| `make_logo.py` | `assets/img/logo.svg` (header wordmark, dark-mode aware), `mark.svg` (favicon), `apple-touch-icon.png`, `mark-512.png` | the logo changes (the current one is an interim pick, see above) |
| `render_og.py` | `assets/img/og/*.png` link previews (headless Chrome) | headline copy changes |

`build_fonts.py` and `make_logo.py` need `pip install fonttools brotli`; `make_logo.py` also
needs `rsvg-convert` (`brew install librsvg`).

Store badges are Apple's and Google's official artwork, unmodified, in each page's language
(`assets/img/badges/`): Apple's from <https://toolbox.marketingtools.apple.com/app-store/>
(`/api/badges/download-on-the-app-store/black/{en-us,ko-kr,ja-jp}`), Google's from
<https://play.google.com/intl/en_us/badges/> (`{en,ko,ja}_badge_web_generic.png`).

Images: app icons and Gami art come from the app repos (Gami is Recraft Pro-plan art, see
`bp-log/docs/ASSETS-PROVENANCE.md`), converted to WebP with `cwebp`. Fonts are SIL OFL 1.1
and their licences ship in `assets/fonts/`.

## Hosting

- GitHub Pages, branch `main`, folder `/`, custom domain in `CNAME`, HTTPS enforced
  (`.app` domains only work over HTTPS).
- DNS at Hover: apex `A`/`AAAA` records to GitHub Pages, `www` CNAME to `johnkim1x4.github.io`,
  and a `_github-pages-challenge-johnkim1x4` TXT record verifying the domain.
