#!/usr/bin/env python3
"""
tab2pdf.py - mini bot perso : lien de tab -> PDF mis en page.

Exemples :
    python tab2pdf.py "https://tabs.ultimate-guitar.com/tab/..."
    python tab2pdf.py URL --cols 2 --landscape --font Consolas --size 9
    python tab2pdf.py --txt ma_tab.txt -t "Titre" -a "Artiste"
    python tab2pdf.py --list-fonts

Installation :
    pip install playwright reportlab pymupdf
    playwright install chromium     (inutile si Edge ou Chrome sont installes)
"""
import argparse
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from reportlab.lib.pagesizes import A4, LETTER
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

CHORD_OPEN, CHORD_CLOSE = "\x01", "\x02"

# --------------------------------------------------------------------------
#  Options de mise en page
# --------------------------------------------------------------------------
PAPERS = {"A4": A4, "Letter": LETTER}

CHORD_COLORS = {
    "Bleu": (0.05, 0.25, 0.60),
    "Rouge": (0.75, 0.10, 0.10),
    "Vert": (0.05, 0.45, 0.20),
    "Orange": (0.85, 0.40, 0.00),
    "Violet": (0.45, 0.20, 0.65),
    "Noir": (0.0, 0.0, 0.0),
}

MARGINS = {"Étroites": 28, "Normales": 42, "Larges": 60}
SPACINGS = {"Serré": 1.2, "Normal": 1.35, "Aéré": 1.6}

# Polices MONOSPACE uniquement (sinon l'alignement accords/paroles saute).
# nom -> liste de (fichier normal, fichier gras) a chercher dans les dossiers de polices.
FONT_FILES = {
    "Courier (intégrée)": None,
    "Consolas": [("consola.ttf", "consolab.ttf")],
    "Courier New": [("cour.ttf", "courbd.ttf"), ("Courier New.ttf", "Courier New Bold.ttf")],
    "Lucida Console": [("lucon.ttf", "lucon.ttf")],
    "DejaVu Sans Mono": [("DejaVuSansMono.ttf", "DejaVuSansMono-Bold.ttf")],
    "Liberation Mono": [("LiberationMono-Regular.ttf", "LiberationMono-Bold.ttf")],
}


def _font_dirs():
    dirs = []
    if os.name == "nt":
        win = os.environ.get("WINDIR", r"C:\Windows")
        dirs.append(Path(win) / "Fonts")
        local = os.environ.get("LOCALAPPDATA")
        if local:
            dirs.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
    else:
        dirs += [Path("/usr/share/fonts/truetype/dejavu"),
                 Path("/usr/share/fonts/truetype/liberation"),
                 Path("/Library/Fonts"), Path("/System/Library/Fonts/Supplemental"),
                 Path.home() / ".fonts", Path.home() / "Library" / "Fonts"]
    return [d for d in dirs if d.is_dir()]


def _find_font_files(name):
    cands = FONT_FILES.get(name)
    if not cands:
        return None
    for reg, bold in cands:
        for d in _font_dirs():
            r, b = d / reg, d / bold
            if r.is_file():
                return r, (b if b.is_file() else r)
    return None


def available_fonts():
    """Polices utilisables sur cette machine (la Courier integree est toujours la)."""
    return [n for n in FONT_FILES if FONT_FILES[n] is None or _find_font_files(n)]


def register_font(name):
    """Retourne (nom_normal, nom_gras) utilisables par reportlab."""
    files = _find_font_files(name)
    if files is None:
        return "Courier", "Courier-Bold"
    safe = re.sub(r"\W+", "", name)
    reg_n, bold_n = f"{safe}-R", f"{safe}-B"
    if reg_n not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(reg_n, str(files[0])))
        pdfmetrics.registerFont(TTFont(bold_n, str(files[1])))
    return reg_n, bold_n


@dataclass
class Options:
    font: str = "Courier (intégrée)"
    size: float = 0            # 0 = automatique (ajuste a la largeur de colonne)
    cols: int = 1              # 1 ou 2
    paper: str = "A4"          # A4 / Letter
    landscape: bool = False
    margin: float = 42
    line_spacing: float = 1.35
    chord_color: str = "Bleu"
    bold_chords: bool = True
    page_numbers: bool = True
    divider: bool = True       # trait entre les colonnes


# --------------------------------------------------------------------------
#  Recuperation de la page
# --------------------------------------------------------------------------
# Remplace chaque accord par des marqueurs, puis lit le texte tel qu'affiche
# (les lignes sont preformatees : l'alignement accords/paroles est conserve).
JS_EXTRACT = """
() => {
  const el = document.querySelector('.js-tab-text');
  if (!el) return null;
  const c = el.cloneNode(true);
  c.querySelectorAll('span[data-name]').forEach(s => {
    s.textContent = '\\x01' + s.textContent + '\\x02';
  });
  document.body.appendChild(c);          // innerText exige un noeud rendu
  c.style.cssText = 'position:absolute;left:-99999px;white-space:pre;';
  const txt = c.innerText;
  c.remove();
  return txt;
}
"""


def _launch(p, headless):
    """Essaie Edge, puis Chrome (deja installes), puis le Chromium de Playwright."""
    last = None
    for kw in ({"channel": "msedge"}, {"channel": "chrome"}, {}):
        try:
            return p.chromium.launch(headless=headless, **kw)
        except Exception as e:
            last = e
    raise RuntimeError(f"Aucun navigateur utilisable (Edge/Chrome introuvable) : {last}")


def fetch_tab(url, headless=True):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = _launch(p, headless)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        # Bandeau cookies eventuel
        for label in ("Accept", "I Accept", "Agree", "Accepter", "Tout accepter"):
            try:
                page.get_by_role("button", name=label).first.click(timeout=1500)
                break
            except Exception:
                pass
        page.wait_for_selector(".js-tab-text", timeout=30_000)
        raw = page.evaluate(JS_EXTRACT)
        title = page.title()
        browser.close()
    if not raw:
        raise RuntimeError("Bloc .js-tab-text introuvable.")
    return title, raw


def parse_title(page_title):
    """'SONG TITLE CHORDS (ver 2) by Artist @ Site' -> (titre, artiste)"""
    t = page_title.split("@")[0].strip()
    m = re.match(r"(.+?)\s+(?:CHORDS|TAB|TABS|BASS|UKULELE|PRO|OFFICIAL)\b.*?\bby\s+(.+)$",
                 t, re.I)
    if m:
        return m.group(1).title(), m.group(2)
    return t, ""


def parse_lines(raw):
    """Texte brut -> liste de (type, segments). segments = [(texte, est_accord)]."""
    out = []
    for line in raw.replace("\r", "").split("\n"):
        line = line.rstrip()
        if re.fullmatch(r"\s*\[[^\]]+\]\s*", line):
            out.append(("section", [(line.strip(), False)]))
            continue
        segs, buf, in_chord = [], "", False
        for ch in line:
            if ch == CHORD_OPEN:
                if buf:
                    segs.append((buf, False))
                buf, in_chord = "", True
            elif ch == CHORD_CLOSE:
                segs.append((buf, True))
                buf, in_chord = "", False
            else:
                buf += ch
        if buf:
            segs.append((buf, in_chord))
        out.append(("line", segs))
    return out


# --------------------------------------------------------------------------
#  Generation du PDF
# --------------------------------------------------------------------------
def build_pdf(lines, title, artist, out_path, opt=None):
    """Genere le PDF. Retourne un dict d'infos : size, pages, overflow, font."""
    opt = opt or Options()
    cols = 2 if opt.cols == 2 else 1

    W, H = PAPERS.get(opt.paper, A4)
    if opt.landscape:
        W, H = H, W
    mx = opt.margin
    bottom = mx + 6
    gutter = 24
    col_w = (W - 2 * mx - gutter * (cols - 1)) / cols

    # Police (retombe sur Courier si absente)
    font_name = opt.font if opt.font in available_fonts() else "Courier (intégrée)"
    reg, bold = register_font(font_name)
    chord_font = bold if opt.bold_chords else reg
    rgb = CHORD_COLORS.get(opt.chord_color, CHORD_COLORS["Bleu"])

    # Taille : auto = la ligne la plus longue doit tenir dans une colonne
    cw = stringWidth("M", reg, 1)
    longest = max((sum(len(t) for t, _ in segs) for _, segs in lines), default=1) or 1
    if opt.size and opt.size > 0:
        size = float(opt.size)
    else:
        size = max(min(10.5, col_w / (longest * cw)), 5.5)
    overflow = longest * cw * size > col_w + 0.5
    lead = size * opt.line_spacing

    target = out_path if hasattr(out_path, "write") else str(out_path)   # fichier ou BytesIO
    c = canvas.Canvas(target, pagesize=(W, H))
    c.setTitle(f"{artist} - {title}" if artist else title)
    if artist:
        c.setAuthor(artist)

    pages = 1

    def start_page(first):
        y = H - mx - 14
        if first:
            c.setFont("Helvetica-Bold", 20)
            c.setFillGray(0)
            c.drawString(mx, y, title)
            y -= 20
            if artist:
                c.setFont("Helvetica", 12)
                c.setFillGray(0.35)
                c.drawString(mx, y, artist)
                c.setFillGray(0)
                y -= 8
            c.setStrokeGray(0.7)
            c.line(mx, y, W - mx, y)
            y -= 22
        else:
            c.setFont("Helvetica", 8)
            c.setFillGray(0.4)
            c.drawString(mx, H - max(18, mx * 0.55),
                         f"{artist} - {title}" if artist else title)
            c.setFillGray(0)
        if opt.page_numbers:
            c.setFont("Helvetica", 8)
            c.setFillGray(0.4)
            c.drawRightString(W - mx, max(14, mx * 0.5), str(pages))
            c.setFillGray(0)
        if cols == 2 and opt.divider:
            xm = mx + col_w + gutter / 2
            c.setStrokeGray(0.82)
            c.setLineWidth(0.5)
            c.line(xm, y + 6, xm, bottom - 4)
            c.setStrokeGray(0)
            c.setLineWidth(1)
        return y

    top = start_page(True)
    col, y = 0, top

    def next_column():
        nonlocal col, y, top, pages
        col += 1
        if col >= cols:
            c.showPage()
            pages += 1
            top = start_page(False)
            col = 0
        y = top

    for kind, segs in lines:
        blank = not any(t.strip() for t, _ in segs)
        if blank and y == top:
            continue                      # pas de ligne vide en haut de colonne
        extra = lead * 0.6 if kind == "section" and y != top else 0
        need = extra + lead * (3 if kind == "section" else 1)   # titre jamais orphelin
        if y - need < bottom:
            next_column()
            extra = 0
            if blank:
                continue
        y -= extra
        x = mx + col * (col_w + gutter)
        if kind == "section":
            c.setFont("Helvetica-Bold", size + 1)
            c.setFillColorRGB(0.15, 0.15, 0.15)
            c.drawString(x, y, segs[0][0])
            c.setFillGray(0)
        else:
            for text, is_chord in segs:
                if is_chord:
                    c.setFont(chord_font, size)
                    c.setFillColorRGB(*rgb)
                    c.drawString(x, y, text)
                    x += stringWidth(text, chord_font, size)
                else:
                    c.setFont(reg, size)
                    c.setFillGray(0)
                    c.drawString(x, y, text)
                    x += stringWidth(text, reg, size)
            c.setFillGray(0)
        y -= lead
    c.save()
    return {"size": size, "pages": pages, "overflow": overflow, "font": font_name}


# --------------------------------------------------------------------------
#  Ligne de commande
# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Lien de tab -> PDF mis en page")
    ap.add_argument("url", nargs="?", help="URL de la tab")
    ap.add_argument("--txt", help="fichier texte local (au lieu d'une URL)")
    ap.add_argument("-t", "--title", help="forcer le titre")
    ap.add_argument("-a", "--artist", help="forcer l'artiste")
    ap.add_argument("-o", "--out", help="fichier PDF de sortie")
    ap.add_argument("--show", action="store_true", help="afficher le navigateur")
    g = ap.add_argument_group("format")
    g.add_argument("--font", default=Options.font, help="police monospace (--list-fonts)")
    g.add_argument("--size", type=float, default=0, help="taille en pt (0 = auto)")
    g.add_argument("--cols", type=int, choices=(1, 2), default=1)
    g.add_argument("--paper", choices=list(PAPERS), default="A4")
    g.add_argument("--landscape", action="store_true", help="orientation paysage")
    g.add_argument("--margin", choices=list(MARGINS), default="Normales")
    g.add_argument("--spacing", choices=list(SPACINGS), default="Normal")
    g.add_argument("--chord-color", choices=list(CHORD_COLORS), default="Bleu")
    g.add_argument("--no-bold-chords", action="store_true")
    g.add_argument("--no-page-numbers", action="store_true")
    g.add_argument("--no-divider", action="store_true")
    ap.add_argument("--list-fonts", action="store_true", help="liste les polices dispo")
    args = ap.parse_args()

    if args.list_fonts:
        print("\n".join(available_fonts()))
        return

    if args.txt:
        raw, title, artist = Path(args.txt).read_text(encoding="utf-8"), "Sans titre", ""
    elif args.url:
        page_title, raw = fetch_tab(args.url, headless=not args.show)
        title, artist = parse_title(page_title)
    else:
        ap.error("donne une URL ou --txt")

    title = args.title or title
    artist = args.artist or artist
    out = Path(args.out or re.sub(r"[^\w\-]+", "_", f"{artist}_{title}").strip("_") + ".pdf")

    opt = Options(font=args.font, size=args.size, cols=args.cols, paper=args.paper,
                  landscape=args.landscape, margin=MARGINS[args.margin],
                  line_spacing=SPACINGS[args.spacing], chord_color=args.chord_color,
                  bold_chords=not args.no_bold_chords,
                  page_numbers=not args.no_page_numbers, divider=not args.no_divider)
    info = build_pdf(parse_lines(raw), title, artist, out, opt)
    print(f"OK -> {out}  ({info['pages']} page(s), {info['font']}, {info['size']:.1f} pt)")
    if info["overflow"]:
        print("Attention : certaines lignes depassent de la colonne (reduis --size ou passe a 1 colonne).")


if __name__ == "__main__":
    main()
