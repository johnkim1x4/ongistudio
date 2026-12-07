"""Checks for the static site. Standard library only:  python3 -m unittest -v"""
import html.parser
import importlib.util
import pathlib
import re
import unittest
from urllib.parse import urlparse

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://ongistudio.app"
PAGES = sorted(p for p in ROOT.rglob("*.html") if ".git" not in p.parts and "scripts" not in p.parts)
INDEXABLE = [p for p in PAGES if p.name == "index.html"]
GAMLOG_EN = [ROOT / "gamlog/index.html", ROOT / "gamlog/privacy/index.html"]
HEALTH_DATA = ROOT / "gamlog/privacy/health-data/index.html"
SUGOBEE_PRIVACY = [ROOT / "sugobee/privacy/index.html", ROOT / "sugobee/privacy/ko/index.html", ROOT / "sugobee/privacy/ja/index.html"]
GAMLOG_KO = [ROOT / "gamlog/ko/index.html", ROOT / "gamlog/privacy/ko/index.html"]
SUPPORT_EMAIL = "support@ongistudio.app"
# The only addresses allowed anywhere on the public site. A personal address must never leak.
PUBLIC_EMAILS = {SUPPORT_EMAIL, "support@splitpeak.me"}


class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []      # (tag, attrs dict)
        self.text = []
        self.h1 = 0
        self.html_lang = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if tag == "h1":
            self.h1 += 1
        if tag == "html":
            self.html_lang = a.get("lang")

    handle_startendtag = handle_starttag

    def handle_data(self, data):
        self.text.append(data)

    def find(self, tag, **want):
        return [a for t, a in self.tags if t == tag and all(a.get(k) == v for k, v in want.items())]

    def meta(self, key, value):
        found = [a.get("content") for t, a in self.tags if t == "meta" and a.get(key) == value]
        return found[0] if found else None

    @property
    def plain(self):
        return re.sub(r"\s+", " ", " ".join(self.text))


def parse(path):
    p = Page()
    p.feed(path.read_text(encoding="utf-8"))
    return p


def site_path(url: str, page: pathlib.Path):
    """Map a same-site URL to the file that serves it, or None for other sites."""
    u = urlparse(url)
    if u.scheme in ("mailto", "tel"):
        return None
    if u.scheme or u.netloc:
        if f"{u.scheme}://{u.netloc}" != SITE:
            return None
        path = u.path
    elif url.startswith("#") or not url:
        return None
    elif url.startswith("/"):
        path = u.path
    else:
        path = "/" + str((page.parent / u.path).resolve().relative_to(ROOT))
    target = ROOT / path.lstrip("/")
    return target / "index.html" if path.endswith("/") else target


def norm(s: str) -> str:
    return s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')


class Structure(unittest.TestCase):
    def test_every_page_has_the_basics(self):
        for page in PAGES:
            with self.subTest(page=page.relative_to(ROOT)):
                p = parse(page)
                self.assertIn(p.html_lang, ("en", "ko", "ja"))
                self.assertTrue(p.find("title"), "title")
                self.assertTrue(p.meta("name", "description"), "meta description")
                self.assertIn("width=device-width", p.meta("name", "viewport") or "")
                self.assertTrue(p.find("link", rel="icon"), "favicon")
                self.assertTrue(p.find("link", rel="stylesheet", href="/assets/css/site.css"))
                self.assertEqual(p.h1, 1, "exactly one h1")
                self.assertTrue(p.find("a", **{"class": "skip", "href": "#main"}), "skip link")
                self.assertTrue([a for t, a in p.tags if a.get("id") == "main"], "#main target")

    def test_indexable_pages_have_canonical_and_previews(self):
        for page in INDEXABLE:
            with self.subTest(page=page.relative_to(ROOT)):
                p = parse(page)
                canon = p.find("link", rel="canonical")
                rel = page.parent.relative_to(ROOT).as_posix()
                expected = SITE + "/" + ("" if rel == "." else rel + "/")
                self.assertEqual(canon[0]["href"] if canon else None, expected)

    def test_link_previews_point_at_real_images(self):
        for page in INDEXABLE:
            p = parse(page)
            img = p.meta("property", "og:image")
            if page.parent.name == "privacy" or page.parent.parent.name == "privacy":
                continue
            with self.subTest(page=page.relative_to(ROOT)):
                self.assertTrue(img, "og:image")
                self.assertTrue(site_path(img, page).exists(), img)

    def test_images_have_alt_and_size(self):
        for page in PAGES:
            for a in parse(page).find("img"):
                with self.subTest(page=page.relative_to(ROOT), src=a.get("src")):
                    self.assertIn("alt", a, "alt attribute (empty is fine when decorative)")
                    self.assertTrue(a.get("width") and a.get("height"), "width/height to avoid layout shift")

    def test_404_is_not_indexed(self):
        self.assertEqual(parse(ROOT / "404.html").meta("name", "robots"), "noindex")

    def test_cname_and_no_jekyll(self):
        self.assertEqual((ROOT / "CNAME").read_text().strip(), "ongistudio.app")
        self.assertTrue((ROOT / ".nojekyll").exists())

    def test_sitemap_lists_every_indexable_page(self):
        sitemap = (ROOT / "sitemap.xml").read_text()
        for page in INDEXABLE:
            rel = page.parent.relative_to(ROOT).as_posix()
            url = SITE + "/" + ("" if rel == "." else rel + "/")
            self.assertIn(f"<loc>{url}</loc>", sitemap)


class Links(unittest.TestCase):
    def test_every_internal_link_and_asset_exists(self):
        for page in PAGES:
            p = parse(page)
            for tag, a in p.tags:
                for attr in ("href", "src"):
                    url = a.get(attr)
                    if not url:
                        continue
                    target = site_path(url, page)
                    if target is None:
                        continue
                    with self.subTest(page=page.relative_to(ROOT), url=url):
                        self.assertTrue(target.exists(), f"{url} -> {target}")

    def test_css_urls_exist(self):
        css = (ROOT / "assets/css/site.css").read_text()
        for url in re.findall(r'url\("([^"]+)"\)', css):
            with self.subTest(url=url):
                self.assertTrue(url.startswith("/"), "fonts are self-hosted")
                self.assertTrue((ROOT / url.lstrip("/")).exists(), url)

    def test_nothing_loads_from_other_sites(self):
        """No third-party scripts, styles, fonts or images: the site sets no cookies and tracks nothing."""
        for page in PAGES:
            p = parse(page)
            for tag, a in p.tags:
                url = (a.get("src") if tag in ("img", "script", "iframe", "source") else
                       a.get("href") if tag == "link" and a.get("rel") not in ("canonical", "alternate") else None)
                if url:
                    with self.subTest(page=page.relative_to(ROOT), url=url):
                        self.assertTrue(url.startswith("/"), url)
            self.assertFalse(p.find("script"), f"{page}: no scripts")

    def test_language_versions_point_at_each_other(self):
        pairs = [(ROOT / "gamlog/index.html", "/gamlog/ko/"), (ROOT / "gamlog/ko/index.html", "/gamlog/"),
                 (ROOT / "splitpeak/index.html", "/splitpeak/ko/"), (ROOT / "splitpeak/ko/index.html", "/splitpeak/"),
                 (ROOT / "gamlog/privacy/index.html", "/gamlog/privacy/ko/"),
                 (ROOT / "gamlog/privacy/ko/index.html", "/gamlog/privacy/"),
                 (ROOT / "gamlog/privacy/ja/index.html", "/gamlog/privacy/"),
                 (ROOT / "sugobee/index.html", "/sugobee/ko/"), (ROOT / "sugobee/ko/index.html", "/sugobee/"),
                 (ROOT / "sugobee/ja/index.html", "/sugobee/")]
        for page, other in pairs:
            with self.subTest(page=page.relative_to(ROOT)):
                self.assertTrue(parse(page).find("a", **{"class": "lang-switch", "href": other}))


class Wording(unittest.TestCase):
    """Policy decisions, pinned so a later edit can't quietly undo them."""

    def test_only_public_support_addresses_appear(self):
        found = set()
        for f in ROOT.rglob("*"):
            if f.is_file() and ".git" not in f.parts and f.suffix in (".html", ".xml", ".txt", ".css", ".md"):
                found |= set(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", f.read_text(encoding="utf-8", errors="ignore")))
        self.assertLessEqual(found - {"noreply@anthropic.com"}, PUBLIC_EMAILS)

    def test_support_email_is_on_every_content_page(self):
        for page in INDEXABLE:
            with self.subTest(page=page.relative_to(ROOT)):
                # Split Peak keeps its own support inbox; every other page uses the studio's.
                email = "support@splitpeak.me" if "splitpeak" in page.relative_to(ROOT).parts else SUPPORT_EMAIL
                self.assertIn(f"mailto:{email}", page.read_text())

    def test_gamlog_says_it_does_not_measure_or_diagnose(self):
        # Apple 1.4.1 / FDA wellness line: the disclaimer leads, in both languages.
        for page in GAMLOG_EN:
            self.assertRegex(norm(parse(page).plain), r"(doesn't|does not) measure blood pressure")
        for page in GAMLOG_KO:
            self.assertRegex(parse(page).plain, r"(혈압을 재거나 진단하지 않|혈압을 측정하거나 진단하지 않)")

    def test_gamlog_pages_name_no_price_and_never_say_free(self):
        # Copy rule from the App Store slides: people find out about pricing in the app.
        for page in [ROOT / "gamlog/index.html", ROOT / "gamlog/ko/index.html"]:
            text = parse(page).plain
            with self.subTest(page=page.relative_to(ROOT)):
                self.assertNotRegex(text, r"[$₩]\s?\d|\d\s?원\b|\d+\.99")
                self.assertNotRegex(text.lower(), r"\bfree\b|무료")

    def test_never_mentions_hipaa(self):
        for page in PAGES:
            self.assertNotIn("hipaa", page.read_text().lower(), page)

    GAMLOG_PLAY = "https://play.google.com/store/apps/details?id=kim.john.gamlog"

    GAMLOG_APPLE = "https://apps.apple.com/app/id6839710776"

    def test_gamlog_links_both_stores_and_nothing_is_coming_soon(self):
        # Google Play 2026-12-02, App Store 2026-12-07: both live, no "coming soon".
        for page in (ROOT / "gamlog/index.html", ROOT / "gamlog/ko/index.html"):
            p = parse(page)
            with self.subTest(page=page.relative_to(ROOT)):
                self.assertTrue(p.find("a", href=self.GAMLOG_APPLE), "App Store link")
                self.assertTrue(p.find("a", href=self.GAMLOG_PLAY), "Google Play link")
                self.assertNotRegex(p.plain.lower(), r"coming soon|출시 예정")
        home = (ROOT / "index.html").read_text()
        card = home[home.index('<h3><a href="/gamlog/">'):]
        card = card[:card.index("</article>")]
        self.assertIn(f'href="{self.GAMLOG_APPLE}"', card)
        self.assertIn(f'href="{self.GAMLOG_PLAY}"', card)
        self.assertNotIn("coming soon", card.lower())

    def test_gamlog_pages_cover_android_too(self):
        # The page shouldn't read as iPhone-only now that there's an Android app.
        en, ko = parse(ROOT / "gamlog/index.html").plain, parse(ROOT / "gamlog/ko/index.html").plain
        self.assertIn("Health Connect", en)
        self.assertIn("헬스 커넥트", ko)
        self.assertNotIn("stay on your iPhone", en)
        self.assertNotIn("iPhone에만", ko)

    def test_home_hero_has_one_call_to_action(self):
        # Decided 2026-11-26: "Say hello" lives only in the contact band, not the hero.
        home = (ROOT / "index.html").read_text()
        hero = re.search(r'<section class="hero">(.*?)</section>', home, re.S).group(1)
        self.assertEqual(len(re.findall(r'class="btn[ "]', hero)), 1)
        self.assertNotIn("mailto:", hero)
        band = re.search(r'<section[^>]*aria-labelledby="contact-title">(.*?)</section>', home, re.S).group(1)
        self.assertIn(f"mailto:{SUPPORT_EMAIL}", band)

    def test_ongi_definition_sits_with_why_ongi(self):
        # Decided 2026-11-26: the 온기 definition card belongs beside "Why Ongi?", not in the hero.
        home = (ROOT / "index.html").read_text()
        hero = re.search(r'<section class="hero">(.*?)</section>', home, re.S).group(1)
        story = re.search(r'<section[^>]*aria-labelledby="name-title">(.*?)</section>', home, re.S).group(1)
        self.assertNotIn("word-card", hero)
        self.assertIn("word-card", story)

    def test_home_footer_leaves_app_links_to_the_app_pages(self):
        # 2026-11-26: "GamLog" and "GamLog privacy" live only on the GamLog page's footer.
        # (The Consumer Health Data Privacy Policy link stays: see HealthData.)
        home = (ROOT / "index.html").read_text()
        footer = re.search(r'<footer class="site-footer">(.*?)</footer>', home, re.S).group(1)
        self.assertNotIn('href="/gamlog/"', footer)
        self.assertNotIn('href="/gamlog/privacy/"', footer)
        gamlog_footer = re.search(r'<footer class="site-footer">(.*?)</footer>',
                                  (ROOT / "gamlog/index.html").read_text(), re.S).group(1)
        self.assertIn('href="/gamlog/privacy/"', gamlog_footer)

    def test_home_links_both_apps(self):
        home = (ROOT / "index.html").read_text()
        self.assertIn('href="https://www.splitpeak.me/"', home)
        self.assertIn('href="/gamlog/"', home)
        self.assertIn('<h3><a href="/sugobee/">SugoBee</a></h3>', home)


class Brand(unittest.TestCase):
    """Interim logo and hero art (decided 2026-11-26), pinned so no page drifts from them."""

    def test_every_header_uses_the_wordmark_and_mark(self):
        for page in PAGES:
            with self.subTest(page=page.relative_to(ROOT)):
                brand = {a.get("class"): a.get("src") for t, a in parse(page).tags
                         if t == "img" and a.get("class", "").startswith("brand-")}
                self.assertEqual(brand, {"brand-mark": "/assets/img/mark.svg", "brand-word": "/assets/img/logo.svg"})

    def test_logo_files_are_outlines_and_follow_dark_mode(self):
        logo = (ROOT / "assets/img/logo.svg").read_text()
        mark = (ROOT / "assets/img/mark.svg").read_text()
        for name, svg in (("logo.svg", logo), ("mark.svg", mark)):
            self.assertNotIn("<text", svg, f"{name} must be outlines, not depend on a font")
        self.assertIn("prefers-color-scheme: dark", logo, "the wordmark's ink flips for dark mode")

    def test_home_hero_art_is_our_apps_rising_from_the_glow(self):
        home = (ROOT / "index.html").read_text()
        hero = re.search(r'<section class="hero">(.*?)</section>', home, re.S).group(1)
        art = re.search(r'<div class="hero-art" aria-hidden="true">(.*?)</div>', hero, re.S)
        self.assertTrue(art, "decorative hero art, hidden from screen readers")
        self.assertIn("/assets/img/apps/splitpeak.webp", art.group(1))
        self.assertIn("/assets/img/apps/gamlog.webp", art.group(1))
        self.assertIn("/assets/img/apps/sugobee.webp", art.group(1))
        self.assertNotIn("Next app", hero)

    def test_hero_glow_is_light_not_a_ball_in_dark_mode(self):
        # 2026-11-26: on dark screens the light-mode glow read as an opaque orange disc.
        css = (ROOT / "assets/css/site.css").read_text()
        dark = [m.group(0) for m in re.finditer(r"@media \(prefers-color-scheme: dark\) \{\n(.*?)\n\}", css, re.S)]
        block = next((b for b in dark if ".hero-art" in b), "")
        self.assertIn(".hero-art .glow { mix-blend-mode: screen; }", block)
        for part in ("g1", "g2", "g3", "core"):
            self.assertRegex(block, rf"\.hero-art \.{part} \{{ background: radial-gradient\(")

    def test_hero_art_stops_moving_for_reduced_motion(self):
        css = (ROOT / "assets/css/site.css").read_text()
        block = re.search(r"@media \(prefers-reduced-motion: reduce\) \{\s*\.hero-art(.*?)\n\}", css, re.S)
        self.assertTrue(block, "a reduced-motion block for the hero art")
        rules = [line.strip() for line in block.group(0).splitlines() if ".hero-art" in line and "{" in line]
        moving = {"glow", "app", "spark"}
        covered = {m for m in moving for r in rules if f".hero-art .{m}" in r and "animation: none" in r}
        self.assertEqual(covered, moving, "every moving part of the hero art stops")


class SplitPeakPage(unittest.TestCase):
    """/splitpeak/ (2026-11-26): Split Peak's own look, linked from the homepage card."""

    PAGE = ROOT / "splitpeak/index.html"

    KO = ROOT / "splitpeak/ko/index.html"

    def test_logotype_is_lowercase(self):
        for page in (self.PAGE, self.KO):
            with self.subTest(page=page.relative_to(ROOT)):
                m = re.search(r'<p class="sp-id"[^>]*>.*?>([^<]+)</p>', page.read_text())
                self.assertEqual(m.group(1), "split peak")

    def test_korean_page_never_sells_receipt_scanning(self):
        # Scanning is offered for USD only, so a won group never sees it (store listing, 2026-11-23).
        text = parse(self.KO).plain
        for word in ("영수증", "스캔", "receipt"):
            self.assertNotIn(word, text)
        self.assertNotIn("4-receipt", self.KO.read_text())

    def test_homepage_card_opens_the_page(self):
        home = (ROOT / "index.html").read_text()
        self.assertIn('<h3><a href="/splitpeak/">Split Peak</a></h3>', home)

    def test_links_the_live_stores_and_web_app(self):
        text = self.PAGE.read_text()
        for url in ("https://apps.apple.com/us/app/split-peak-expense-splitter/id6786474883",
                    "https://play.google.com/store/apps/details?id=me.splitpeak.app",
                    "https://www.splitpeak.me/", "https://www.splitpeak.me/privacy"):
            self.assertIn(f'href="{url}"', text)

    def test_plex_ships_unmodified_with_its_licence(self):
        # The OFL reserves "Plex": use IBM's own files, never a subset we made.
        lic = (ROOT / "assets/fonts/IBMPlexSans-OFL.txt").read_text()
        self.assertIn('Reserved Font Name "Plex"', lic)
        for w in ("Regular", "SemiBold", "Bold"):
            self.assertTrue((ROOT / f"assets/fonts/IBMPlexSans-{w}-Latin1.woff2").exists())


class Fonts(unittest.TestCase):
    def test_jua_subset_covers_every_hangul_syllable_on_the_site(self):
        covered = set((ROOT / "assets/fonts/jua-subset.txt").read_text(encoding="utf-8").strip())
        used = set()
        for page in PAGES:
            used |= set(re.findall(r"[가-힣]", page.read_text(encoding="utf-8")))
        self.assertFalse(used - covered, "run scripts/build_fonts.py to refresh the Korean subset")

    def test_font_licences_ship_with_the_fonts(self):
        for lic in ("Fraunces-OFL.txt", "Lexend-OFL.txt", "Jua-OFL.txt"):
            self.assertTrue((ROOT / "assets/fonts" / lic).exists(), lic)


def _hex(c):
    c = c.lstrip("#")
    return [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def _lum(c):
    ch = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in _hex(c)]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class Contrast(unittest.TestCase):
    """Every text/background token pair passes WCAG AA (4.5:1) in every palette, light and dark."""

    def palettes(self):
        css = (ROOT / "assets/css/site.css").read_text()
        blocks = re.findall(r"(:root|\.theme-gamlog|\.theme-splitpeak|\.theme-sugobee)\s*\{([^}]*)\}", css)
        out = {}
        for i, (sel, body) in enumerate(blocks):
            name = f"{sel}#{i}"
            out[name] = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", body))
        return out

    def test_pairs(self):
        header = (ROOT / "assets/css/site.css").read_text().split("*/", 1)[0]
        pairs = [p.split("/") for p in re.search(r"CONTRAST:(.*)", header).group(1).split()]
        palettes = self.palettes()
        self.assertEqual(len(palettes), 8, "studio, GamLog, Split Peak and SugoBee, light and dark")
        for name, tokens in palettes.items():
            for fg, bg in pairs:
                with self.subTest(palette=name, pair=f"{fg}/{bg}"):
                    self.assertGreaterEqual(contrast(tokens[fg], tokens[bg]), 4.5)


class PrivacySource(unittest.TestCase):
    def test_privacy_pages_match_the_apps_policy_text(self):
        spec = importlib.util.spec_from_file_location("sync_privacy", ROOT / "scripts/sync_privacy.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        present = [k for k, a in mod.APPS.items() if a["dir"].exists()]
        if not present:
            self.skipTest("no app checkout next to this repo")
        stale = [out for out in mod.build(check=True)
                 if any(mod.PAGES[k]["out"] == out and mod.PAGES[k]["app"] in present for k in mod.PAGES)]
        self.assertEqual(stale, [], "run scripts/sync_privacy.py")

    def test_privacy_pages_fill_in_the_contact(self):
        for page in GAMLOG_EN + GAMLOG_KO + [HEALTH_DATA] + SUGOBEE_PRIVACY:
            if "privacy" in page.parts:
                text = page.read_text()
                self.assertIn(f"mailto:{SUPPORT_EMAIL}", text)
                self.assertNotIn("[contact address to be added]", text)
                self.assertNotIn("[문의처 추가 예정]", text)
                self.assertNotIn("draft", text.lower())

    def _sync(self):
        spec = importlib.util.spec_from_file_location("sync_privacy", ROOT / "scripts/sync_privacy.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_renderer_turns_lists_links_and_headings_into_html(self):
        mod = self._sync()
        md = ("**Title**\n\nLast updated: today\n\n**What we keep**\n\n"
              "- one **bold** item\n- write to [us](mailto:support@ongistudio.app)\n\n"
              "See [the policy](https://ongistudio.app/gamlog/privacy/) & more.")
        out = mod.body_html(md)
        self.assertIn("<h2>What we keep</h2>", out)
        self.assertIn("<li>one <strong>bold</strong> item</li>", out)
        self.assertIn('<a href="mailto:support@ongistudio.app">us</a>', out)
        self.assertIn('<a href="/gamlog/privacy/">the policy</a> &amp; more.', out)
        self.assertNotIn("Last updated", out)
        self.assertEqual(mod.updated_line(md), "Last updated: today")

    def test_renderer_refuses_other_links_and_a_missing_date(self):
        mod = self._sync()
        with self.assertRaises(ValueError):
            mod.body_html("**T**\n\nLast updated: x\n\nA [link](http://example.com).")
        with self.assertRaises(ValueError):
            mod.updated_line("**T**\n\nNo date here.")

    def test_privacy_pages_show_the_sources_date(self):
        mod = self._sync()
        for key, p in mod.PAGES.items():
            src = mod.APPS[p["app"]]["dir"] / p["src"]
            if not src.exists():
                continue   # that app's checkout isn't next to this repo
            with self.subTest(page=key):
                date = mod.updated_line(src.read_text(encoding="utf-8"))
                self.assertIn(f'<p class="updated">{date}</p>', (ROOT / p["out"]).read_text())


class HealthData(unittest.TestCase):
    """Washington's My Health My Data Act: a separate, prominent homepage link to the policy."""

    LINK = '<a href="/gamlog/privacy/health-data/">Consumer Health Data Privacy Policy</a>'

    def test_homepages_link_the_consumer_health_data_policy_on_its_own(self):
        for page in (ROOT / "index.html", ROOT / "gamlog/index.html"):
            with self.subTest(page=page.relative_to(ROOT)):
                self.assertIn(self.LINK, page.read_text())

    def test_the_policy_names_the_law_and_the_rights(self):
        text = norm(parse(HEALTH_DATA).plain)
        self.assertIn("My Health My Data Act", text)
        for phrase in ("collect, and why", "Where it comes from", "we share, and with whom", "appeal"):
            self.assertIn(phrase, text)

    def test_the_main_policy_points_to_it(self):
        self.assertIn('href="/gamlog/privacy/health-data/"', (ROOT / "gamlog/privacy/index.html").read_text())


class SugoBeePage(unittest.TestCase):
    """/sugobee/ in English, Korean and Japanese (2026-11-30), pinned so later edits keep the rules."""

    PAGES = {"en": ROOT / "sugobee/index.html", "ko": ROOT / "sugobee/ko/index.html", "ja": ROOT / "sugobee/ja/index.html"}
    URLS = {"en": "/sugobee/", "ko": "/sugobee/ko/", "ja": "/sugobee/ja/"}

    def test_each_page_lists_and_links_every_language(self):
        for lang, page in self.PAGES.items():
            text = page.read_text()
            with self.subTest(page=lang):
                self.assertEqual(parse(page).html_lang, lang)
                for other, url in self.URLS.items():
                    self.assertIn(f'hreflang="{other}" href="{SITE}{url}"', text)
                    if other != lang:
                        self.assertIn(f'href="{url}"', text, f"link to the {other} page")
                self.assertIn('href="' + {"en": "/sugobee/privacy/", "ko": "/sugobee/privacy/ko/",
                                          "ja": "/sugobee/privacy/ja/"}[lang] + '"', text)

    PLAY = "https://play.google.com/store/apps/details?id=kim.john.sugobee"

    APPLE = "https://apps.apple.com/app/sugobee-hours-pay-tracker/id6840832241"

    def test_links_both_stores_and_nothing_is_coming_soon(self):
        # Google Play 2026-12-01, then the App Store the same day: both live, no "coming soon".
        for lang, page in self.PAGES.items():
            p = parse(page)
            with self.subTest(page=lang):
                self.assertTrue(p.find("a", href=self.APPLE), "App Store link")
                self.assertTrue(p.find("a", href=self.PLAY), "Google Play link")
                self.assertNotRegex(p.plain.lower(), r"coming soon|출시 예정|近日公開")
        home = (ROOT / "index.html").read_text()
        card = home[home.index('<h3><a href="/sugobee/">'):]
        card = card[:card.index("</article>")]
        self.assertIn(f'href="{self.APPLE}"', card)
        self.assertIn(f'href="{self.PLAY}"', card)
        self.assertNotIn("coming soon", card.lower())

    def test_play_badge_keeps_a_full_tap_target(self):
        css = (ROOT / "assets/css/site.css").read_text()
        self.assertIn(".get-apple, .get-play { display: inline-flex; align-items: center; min-height: 48px; }", css)

    def test_pay_is_an_estimate_and_no_price_is_named(self):
        estimate = {"en": "estimates", "ko": "예상 금액", "ja": "目安"}
        for lang, page in self.PAGES.items():
            text = parse(page).plain
            with self.subTest(page=lang):
                self.assertIn(estimate[lang], text)
                self.assertNotRegex(text, r"[$₩¥€£]\s?\d|\d\s?(원|円)|\d+\.99")

    def test_store_copy_words_stay_out(self):
        # sugobee/CLAUDE.md: store copy never says legal, evidence, proof of income, certified.
        text = parse(self.PAGES["en"]).plain.lower()
        for word in ("legal", "evidence", "proof of income", "certified"):
            self.assertNotIn(word, text)

    def test_the_bee_is_called_sugobee_in_latin_letters(self):
        # John, 2026-11-30: the mascot's name is "SugoBee", not "Sugo". 수고비 / スゴビー are
        # registered marks in Korea and Japan, so the name is never written in Hangul or kana.
        for page in PAGES:
            text = page.read_text(encoding="utf-8")
            with self.subTest(page=page.relative_to(ROOT)):
                self.assertEqual(re.findall(r".{0,20}Sugo(?!Bee).{0,20}", text), [])
                self.assertNotRegex(text, r"수고비|スゴビー|スゴビ")

    def test_bee_art_follows_dark_mode(self):
        for lang, page in self.PAGES.items():
            text = page.read_text()
            with self.subTest(page=lang):
                self.assertIn('<source srcset="/assets/img/sugobee/sugo-wave-dark.svg" media="(prefers-color-scheme: dark)">', text)
                self.assertTrue((ROOT / "assets/img/og" / ("sugobee.png" if lang == "en" else f"sugobee-{lang}.png")).exists())


class ThemeColor(unittest.TestCase):
    def test_browser_bar_matches_the_pages_own_background(self):
        """theme-color is each page's --ground, light and dark (2026-11-30: SugoBee's privacy
        pages had GamLog's green, because sync_privacy.py hard-coded it for every app)."""
        css = (ROOT / "assets/css/site.css").read_text()
        grounds = {}
        for sel, body in re.findall(r"(:root|\.theme-[\w-]+)\s*\{([^}]*)\}", css):
            m = re.search(r"--ground:\s*(#[0-9a-fA-F]{6})", body)
            if m:
                grounds.setdefault(sel, []).append(m.group(1).lower())
        for page in PAGES:
            p = parse(page)
            body = p.find("body")
            theme = "." + body[0]["class"] if body and body[0].get("class") else ":root"
            want = grounds[theme]
            with self.subTest(page=page.relative_to(ROOT)):
                for scheme, colour in (("light", want[0]), ("dark", want[1])):
                    got = [a["content"].lower() for a in p.find("meta", name="theme-color")
                           if scheme in a.get("media", "")]
                    self.assertEqual(got, [colour], scheme)


class StoreBadges(unittest.TestCase):
    def test_badges_are_in_the_pages_language(self):
        """Apple and Google publish their badges per language: a Korean or Japanese page
        uses that language's official badge (2026-12-01), never the English one."""
        seen = 0
        for page in PAGES:
            p = parse(page)
            for a in p.find("img"):
                m = re.fullmatch(r"/assets/img/badges/badge-(app-store|google-play)(?:-(ko|ja))?\.(svg|png)", a.get("src", ""))
                if not m:
                    continue
                seen += 1
                with self.subTest(page=page.relative_to(ROOT), src=a["src"]):
                    self.assertEqual(m.group(2) or "en", p.html_lang)
                    self.assertTrue(int(a["width"]) and a["height"] in ("40", "70"))
        self.assertGreaterEqual(seen, 20, "every store badge on the site was checked")

    def test_badges_are_the_official_files(self):
        # Apple's SVGs carry their artwork name; none may run scripts or load anything.
        for lang, region in (("", "US-UK"), ("-ko", "KR"), ("-ja", "JP")):
            svg = (ROOT / f"assets/img/badges/badge-app-store{lang}.svg").read_text()
            self.assertIn(f"Download_on_the_App_Store_Badge_{region}_RGB_blk", svg)
            self.assertNotRegex(svg, r"<script|<image|href=|<foreignObject")


if __name__ == "__main__":
    unittest.main()


class JapanesePrivacy(unittest.TestCase):
    """The Japanese policy page (added 2026-11-27) is listed everywhere the others are."""

    def test_every_policy_lists_all_three_languages(self):
        for page in ["gamlog/privacy/index.html", "gamlog/privacy/ko/index.html", "gamlog/privacy/ja/index.html"]:
            text = (ROOT / page).read_text()
            for lang, url in [("en", "/gamlog/privacy/"), ("ko", "/gamlog/privacy/ko/"), ("ja", "/gamlog/privacy/ja/")]:
                with self.subTest(page=page, lang=lang):
                    self.assertIn(f'hreflang="{lang}" href="{SITE}{url}"', text)

    def test_japanese_page_is_japanese_and_in_the_sitemap(self):
        p = parse(ROOT / "gamlog/privacy/ja/index.html")
        self.assertEqual(p.html_lang, "ja")
        self.assertIn(f"<loc>{SITE}/gamlog/privacy/ja/</loc>", (ROOT / "sitemap.xml").read_text())

    def test_support_page_has_a_japanese_section(self):
        page = ROOT / "support/index.html"
        text = page.read_text()
        p = parse(page)
        self.assertTrue(p.find("a", **{"class": "lang-switch", "href": "#ja"}), "header link to #ja")
        self.assertIn('<section id="ja" lang="ja"', text)
        section = text[text.index('<section id="ja"'):]
        section = section[:section.index("</section>")]
        for needle in ["mailto:support@ongistudio.app", "/gamlog/privacy/ja/", "119番", "購入を復元",
                       "血圧を測ったり、診断したりはしません"]:
            with self.subTest(needle=needle):
                self.assertIn(needle, section)

    def test_japanese_text_runs_straight_into_links(self):
        """Japanese doesn't put a space between a link and the text around it
        (「…app までお送りください」 read as a typo; textlint ja-spacing, 2026-11-27)."""
        support = (ROOT / "support/index.html").read_text()
        section = support[support.index('<section id="ja"'):]
        section = section[:section.index("</section>")]
        jp = r"[　-ヿ一-鿿＀-￯]"
        for name, text in [("privacy/ja", (ROOT / "gamlog/privacy/ja/index.html").read_text()),
                           ("support #ja", section)]:
            with self.subTest(page=name):
                self.assertEqual(re.findall(rf".{{0,15}}</a>[ \t]+{jp}.{{0,10}}", text), [])
                self.assertEqual(re.findall(rf".{{0,10}}{jp}[ \t]+<a .{{0,30}}", text), [])

