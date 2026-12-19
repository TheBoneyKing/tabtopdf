#!/usr/bin/env python3
"""TabToPDF - fenetre noire : colle un lien, regle le format, apercu, PDF."""
import io
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import tab2pdf as core

try:                                   # rendu de l'apercu (pip install pymupdf)
    import pymupdf
except Exception:                      # anciens noms du module
    try:
        import fitz as pymupdf
    except Exception:
        pymupdf = None

BG, PANEL, FG, MUTED = "#121212", "#1e1e1e", "#e6e6e6", "#8a8a8a"
ACCENT, ACCENT_H, OK, ERR, WARN = "#3b82f6", "#2563eb", "#4ade80", "#f87171", "#fbbf24"
OUT_DIR = Path.home() / "Documents" / "TabsPDF"
SETTINGS = Path.home() / ".tabtopdf.json"

SIZES = ["Auto", "6", "7", "8", "9", "10", "11", "12", "14"]
OPTION_KEYS = ("font", "size", "cols", "paper", "orient", "margin", "spacing",
               "chord_color", "bold", "pnum", "divider")
DEFAULTS = {
    "font": "Courier (intégrée)", "size": "Auto", "cols": 1, "paper": "A4",
    "orient": "Portrait", "margin": "Normales", "spacing": "Normal",
    "chord_color": "Bleu", "bold": True, "pnum": True, "divider": True,
    "show": False, "reuse": True,
}
OVERFLOW_MSG = ("Certaines lignes dépassent de la colonne : baisse la taille, "
                "passe en Paysage ou en 1 colonne.")


def open_path(path):
    path = str(path)
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def dark_btn(parent, text, cmd, accent=False, **kw):
    return tk.Button(parent, text=text, command=cmd, relief="flat", cursor="hand2",
                     bg=ACCENT if accent else PANEL, fg="white" if accent else FG,
                     activebackground=ACCENT_H if accent else "#2a2a2a",
                     activeforeground="white" if accent else FG,
                     font=("Segoe UI", 10, "bold" if accent else "normal"),
                     padx=kw.pop("padx", 14), **kw)


def summary(info, opt):
    txt = (f"{info['font']} · {info['size']:.1f} pt · {info['pages']} page(s) · "
           f"{opt.cols} col.")
    return txt + (" · ⚠ lignes trop larges" if info["overflow"] else "")


# ==========================================================================
#  Fenetre d'apercu
# ==========================================================================
class Preview(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Aperçu – TabToPDF")
        self.configure(bg=BG)
        self.geometry("640x820")
        self.minsize(480, 480)
        self.doc, self.page = None, 0
        self.mode, self.scale = "fit", 1.0
        self._img, self._job = None, None

        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=12, pady=(10, 6))
        self.prev_btn = dark_btn(bar, "◀", self.prev_page, padx=10)
        self.prev_btn.pack(side="left")
        self.page_lbl = tk.Label(bar, text="Page 1 / 1", bg=BG, fg=FG,
                                 font=("Segoe UI", 10), width=12)
        self.page_lbl.pack(side="left")
        self.next_btn = dark_btn(bar, "▶", self.next_page, padx=10)
        self.next_btn.pack(side="left")
        dark_btn(bar, "Ajuster", self.fit, padx=10).pack(side="right")
        dark_btn(bar, "+", lambda: self.zoom(1.2), padx=10).pack(side="right", padx=(0, 6))
        self.zoom_lbl = tk.Label(bar, text="", bg=BG, fg=MUTED, font=("Segoe UI", 9), width=6)
        self.zoom_lbl.pack(side="right")
        dark_btn(bar, "−", lambda: self.zoom(1 / 1.2), padx=10).pack(side="right", padx=(0, 6))

        wrap = tk.Frame(self, bg=BG)
        wrap.pack(fill="both", expand=True, padx=12)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        self.cv = tk.Canvas(wrap, bg="#0b0b0b", highlightthickness=0)
        vs = ttk.Scrollbar(wrap, orient="vertical", command=self.cv.yview)
        hs = ttk.Scrollbar(wrap, orient="horizontal", command=self.cv.xview)
        self.cv.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.cv.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")

        foot = tk.Frame(self, bg=BG)
        foot.pack(fill="x", padx=12, pady=10)
        self.info_lbl = tk.Label(foot, text="", bg=BG, fg=MUTED, font=("Segoe UI", 9))
        self.info_lbl.pack(side="left")
        dark_btn(foot, "Créer le PDF", self.app.save_current, accent=True).pack(
            side="right", ipady=4)
        dark_btn(foot, "Fermer", self.destroy).pack(side="right", padx=8, ipady=4)

        self.cv.bind("<Configure>", self.on_resize)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(seq, self.on_wheel)
        self.bind("<Left>", lambda e: self.prev_page())
        self.bind("<Prior>", lambda e: self.prev_page())
        self.bind("<Right>", lambda e: self.next_page())
        self.bind("<Next>", lambda e: self.next_page())
        self.bind("<Escape>", lambda e: self.destroy())

    # -- contenu -------------------------------------------------------
    def update_pdf(self, data, info, opt):
        if self.doc:
            self.doc.close()
        self.doc = pymupdf.open(stream=data, filetype="pdf")
        self.page = min(self.page, len(self.doc) - 1)
        self.info_lbl.configure(text=summary(info, opt), fg=WARN if info["overflow"] else MUTED)
        self.update_idletasks()
        self.render()

    def render(self):
        if not self.doc:
            return
        page = self.doc[self.page]
        pw, ph = page.rect.width, page.rect.height
        cw, ch = max(self.cv.winfo_width(), 60), max(self.cv.winfo_height(), 60)
        if self.mode == "fit":
            self.scale = max(0.2, min((cw - 24) / pw, (ch - 24) / ph))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(self.scale, self.scale), alpha=False)
        self._img = tk.PhotoImage(data=pix.tobytes("ppm"))
        sw, sh = max(pix.width + 24, cw), max(pix.height + 24, ch)
        self.cv.delete("all")
        self.cv.create_image(sw // 2, 12, image=self._img, anchor="n")
        self.cv.configure(scrollregion=(0, 0, sw, sh))
        n = len(self.doc)
        self.page_lbl.configure(text=f"Page {self.page + 1} / {n}")
        self.prev_btn.configure(state="normal" if self.page > 0 else "disabled")
        self.next_btn.configure(state="normal" if self.page < n - 1 else "disabled")
        self.zoom_lbl.configure(text=f"{self.scale * 100:.0f}%")

    # -- navigation / zoom ----------------------------------------------
    def prev_page(self):
        if self.doc and self.page > 0:
            self.page -= 1
            self.cv.yview_moveto(0)
            self.render()

    def next_page(self):
        if self.doc and self.page < len(self.doc) - 1:
            self.page += 1
            self.cv.yview_moveto(0)
            self.render()

    def zoom(self, factor):
        self.mode = "manual"
        self.scale = min(4.0, max(0.3, self.scale * factor))
        self.render()

    def fit(self):
        self.mode = "fit"
        self.render()

    def on_resize(self, _e):
        if self.mode == "fit":
            if self._job:
                self.after_cancel(self._job)
            self._job = self.after(120, self.render)

    def on_wheel(self, e):
        up = getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0
        if e.state & 0x4:                              # Ctrl + molette = zoom
            self.zoom(1.15 if up else 1 / 1.15)
        else:
            self.cv.yview_scroll(-2 if up else 2, "units")

    def destroy(self):
        try:
            if self.doc:
                self.doc.close()
        except Exception:
            pass
        super().destroy()


# ==========================================================================
#  Fenetre principale
# ==========================================================================
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TabToPDF")
        self.configure(bg=BG)
        self.geometry("740x640")
        self.minsize(660, 560)
        self.q = queue.Queue()
        self.cache = None                      # (url, title, artist, raw)
        self.current = None                    # dernier rendu : title, artist, data
        self.preview = None
        self._refresh_job = None
        self.saved = self.load_settings()
        self.setup_style()
        self.build_ui()
        self.write("Prêt.", "dim")
        self.after(100, self.poll)

    # -- style ---------------------------------------------------------
    def setup_style(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("TCombobox", fieldbackground=PANEL, background=PANEL, foreground=FG,
                     arrowcolor=FG, bordercolor="#333", lightcolor=PANEL, darkcolor=PANEL,
                     selectbackground=PANEL, selectforeground=FG)
        st.map("TCombobox", fieldbackground=[("readonly", PANEL)],
               foreground=[("readonly", FG)], selectbackground=[("readonly", PANEL)],
               selectforeground=[("readonly", FG)])
        for kind in ("TCheckbutton", "TRadiobutton"):
            st.configure("D." + kind, background=BG, foreground=FG, focuscolor=BG,
                         font=("Segoe UI", 9))
            st.map("D." + kind, background=[("active", BG)], foreground=[("active", FG)],
                   indicatorcolor=[("selected", ACCENT), ("!selected", PANEL)])
        for o in ("Vertical", "Horizontal"):
            st.configure(f"{o}.TScrollbar", background="#2a2a2a", troughcolor=BG,
                         bordercolor=BG, arrowcolor=FG, lightcolor="#2a2a2a",
                         darkcolor="#2a2a2a")
            st.map(f"{o}.TScrollbar", background=[("active", "#3a3a3a")])
        self.option_add("*TCombobox*Listbox.background", PANEL)
        self.option_add("*TCombobox*Listbox.foreground", FG)
        self.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.option_add("*TCombobox*Listbox.selectForeground", "white")

    # -- reglages memorises -------------------------------------------
    def load_settings(self):
        data = dict(DEFAULTS)
        try:
            data.update(json.loads(SETTINGS.read_text(encoding="utf-8")))
        except Exception:
            pass
        return data

    def save_settings(self):
        try:
            SETTINGS.write_text(json.dumps({k: v.get() for k, v in self.v.items()}),
                                encoding="utf-8")
        except Exception:
            pass

    # -- UI ------------------------------------------------------------
    def build_ui(self):
        s = self.saved
        fonts = core.available_fonts()
        if s["font"] not in fonts:
            s["font"] = fonts[0]

        self.v = {
            "font": tk.StringVar(value=s["font"]),
            "size": tk.StringVar(value=s["size"]),
            "cols": tk.IntVar(value=s["cols"]),
            "paper": tk.StringVar(value=s["paper"]),
            "orient": tk.StringVar(value=s["orient"]),
            "margin": tk.StringVar(value=s["margin"]),
            "spacing": tk.StringVar(value=s["spacing"]),
            "chord_color": tk.StringVar(value=s["chord_color"]),
            "bold": tk.BooleanVar(value=s["bold"]),
            "pnum": tk.BooleanVar(value=s["pnum"]),
            "divider": tk.BooleanVar(value=s["divider"]),
            "show": tk.BooleanVar(value=s["show"]),
            "reuse": tk.BooleanVar(value=s["reuse"]),
        }
        for k in OPTION_KEYS:                  # l'apercu suit les reglages en direct
            self.v[k].trace_add("write", self.on_option_change)

        tk.Label(self, text="TabToPDF", bg=BG, fg=FG,
                 font=("Segoe UI", 18, "bold")).pack(anchor="w", padx=20, pady=(16, 0))
        tk.Label(self, text="Colle le lien de ta tablature", bg=BG, fg=MUTED,
                 font=("Segoe UI", 10)).pack(anchor="w", padx=20, pady=(0, 8))

        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", padx=20)
        self.url = tk.Entry(row, bg=PANEL, fg=FG, insertbackground=FG, relief="flat",
                            font=("Segoe UI", 11), highlightthickness=1,
                            highlightbackground="#333", highlightcolor=ACCENT)
        self.url.pack(side="left", fill="x", expand=True, ipady=8)
        self.url.bind("<Return>", lambda e: self.start(preview=True))
        self.url.focus_set()
        self.btn_prev = dark_btn(row, "Aperçu", lambda: self.start(preview=True))
        self.btn_prev.pack(side="left", padx=(10, 0), ipady=6)
        self.btn = dark_btn(row, "Générer le PDF", lambda: self.start(preview=False),
                            accent=True)
        self.btn.pack(side="left", padx=(8, 0), ipady=6)

        # --- panneau format ---
        box = tk.LabelFrame(self, text=" Format ", bg=BG, fg=MUTED, bd=1, relief="solid",
                            font=("Segoe UI", 9), labelanchor="nw")
        box.pack(fill="x", padx=20, pady=(14, 0))
        box.configure(highlightbackground="#2a2a2a")
        for i in (1, 3, 5):
            box.columnconfigure(i, weight=1)

        def lab(r, c, text):
            tk.Label(box, text=text, bg=BG, fg=MUTED, font=("Segoe UI", 9)).grid(
                row=r, column=c, sticky="w", padx=(12, 6), pady=6)

        def combo(r, c, key, values, width=14):
            cb = ttk.Combobox(box, textvariable=self.v[key], values=values, width=width,
                              state="readonly")
            cb.grid(row=r, column=c, sticky="w", pady=6)
            return cb

        lab(0, 0, "Police")
        combo(0, 1, "font", fonts, 20)
        lab(0, 2, "Taille (pt)")
        combo(0, 3, "size", SIZES, 8)
        lab(0, 4, "Couleur accords")
        combo(0, 5, "chord_color", list(core.CHORD_COLORS), 10)

        lab(1, 0, "Colonnes")
        cf = tk.Frame(box, bg=BG)
        cf.grid(row=1, column=1, sticky="w")
        ttk.Radiobutton(cf, text="1", value=1, variable=self.v["cols"],
                        style="D.TRadiobutton").pack(side="left", padx=(0, 12))
        ttk.Radiobutton(cf, text="2", value=2, variable=self.v["cols"],
                        style="D.TRadiobutton").pack(side="left")
        lab(1, 2, "Papier")
        combo(1, 3, "paper", list(core.PAPERS), 8)
        lab(1, 4, "Orientation")
        combo(1, 5, "orient", ["Portrait", "Paysage"], 10)

        lab(2, 0, "Marges")
        combo(2, 1, "margin", list(core.MARGINS), 12)
        lab(2, 2, "Interligne")
        combo(2, 3, "spacing", list(core.SPACINGS), 8)

        checks = tk.Frame(box, bg=BG)
        checks.grid(row=3, column=0, columnspan=6, sticky="w", padx=12, pady=(2, 8))
        for text, key in (("Accords en gras", "bold"), ("N° de page", "pnum"),
                          ("Trait entre colonnes", "divider")):
            ttk.Checkbutton(checks, text=text, variable=self.v[key],
                            style="D.TCheckbutton").pack(side="left", padx=(0, 18))

        # --- options techniques ---
        opts = tk.Frame(self, bg=BG)
        opts.pack(fill="x", padx=20, pady=(10, 0))
        ttk.Checkbutton(opts, text="Réutiliser la tab déjà chargée (même lien)",
                        variable=self.v["reuse"], style="D.TCheckbutton").pack(side="left")
        ttk.Checkbutton(opts, text="Afficher le navigateur",
                        variable=self.v["show"], style="D.TCheckbutton").pack(side="left", padx=18)
        dark_btn(opts, "Ouvrir le dossier", self.open_folder, padx=10).pack(side="right")

        self.log = tk.Text(self, bg="#0b0b0b", fg=FG, relief="flat", height=6,
                           font=("Consolas", 10), state="disabled", wrap="word",
                           highlightthickness=1, highlightbackground="#222")
        self.log.pack(fill="both", expand=True, padx=20, pady=14)
        for tag, color in (("ok", OK), ("err", ERR), ("dim", MUTED), ("warn", WARN)):
            self.log.tag_configure(tag, foreground=color)

    # -- log -----------------------------------------------------------
    def write(self, msg, tag=None):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n", tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def set_busy(self, busy):
        state = "disabled" if busy else "normal"
        self.btn.configure(state=state, text="En cours…" if busy else "Générer le PDF")
        self.btn_prev.configure(state=state)

    def poll(self):
        try:
            while True:
                kind, msg = self.q.get_nowait()
                if kind == "done":
                    self.set_busy(False)
                elif kind == "preview":
                    self.show_preview(*msg)
                else:
                    self.write(msg, kind)
        except queue.Empty:
            pass
        self.after(100, self.poll)

    # -- helpers -------------------------------------------------------
    def open_folder(self):
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        open_path(OUT_DIR)

    def make_options(self):
        v = {k: x.get() for k, x in self.v.items()}
        size = 0 if v["size"] == "Auto" else float(v["size"])
        return core.Options(
            font=v["font"], size=size, cols=int(v["cols"]), paper=v["paper"],
            landscape=(v["orient"] == "Paysage"), margin=core.MARGINS[v["margin"]],
            line_spacing=core.SPACINGS[v["spacing"]], chord_color=v["chord_color"],
            bold_chords=v["bold"], page_numbers=v["pnum"], divider=v["divider"])

    @staticmethod
    def render(title, artist, raw, opt):
        """Genere le PDF en memoire : ce qu'on voit en apercu = ce qui est enregistre."""
        buf = io.BytesIO()
        info = core.build_pdf(core.parse_lines(raw), title, artist, buf, opt)
        return buf.getvalue(), info

    @staticmethod
    def save_bytes(data, title, artist):
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^\w\-]+", "_", f"{artist}_{title}").strip("_") or "tab"
        out = OUT_DIR / f"{name}.pdf"
        try:
            out.write_bytes(data)
        except PermissionError:                 # PDF deja ouvert dans un lecteur
            out = OUT_DIR / f"{name}_{time.strftime('%H%M%S')}.pdf"
            out.write_bytes(data)
        return out

    def has_preview(self):
        return bool(self.preview and self.preview.winfo_exists())

    # -- actions -------------------------------------------------------
    def start(self, preview):
        url = self.url.get().strip()
        if not re.match(r"https?://", url):
            self.write("Lien invalide : il doit commencer par http(s)://", "err")
            return
        if preview and pymupdf is None:
            self.write("Aperçu indisponible : PyMuPDF manquant (pip install pymupdf). "
                       "Tu peux quand même utiliser « Générer le PDF ».", "err")
            return
        self.save_settings()
        opt = self.make_options()
        self.set_busy(True)
        threading.Thread(target=self.work, daemon=True,
                         args=(url, opt, self.v["show"].get(), self.v["reuse"].get(),
                               preview)).start()

    def work(self, url, opt, show, reuse, preview):
        q = self.q
        try:
            if reuse and self.cache and self.cache[0] == url:
                _, title, artist, raw = self.cache
                q.put(("dim", "Tab déjà chargée : réutilisation (pas de rechargement)."))
            else:
                q.put(("dim", "Ouverture de la page…"))
                page_title, raw = core.fetch_tab(url, headless=not show)
                title, artist = core.parse_title(page_title)
                self.cache = (url, title, artist, raw)
            q.put(("dim", f"Tab : {artist} - {title}" if artist else f"Tab : {title}"))

            data, info = self.render(title, artist, raw, opt)
            q.put(("dim", summary(info, opt)))
            if info["overflow"]:
                q.put(("warn", OVERFLOW_MSG))

            if preview:
                q.put(("preview", (title, artist, data, info, opt)))
            else:
                out = self.save_bytes(data, title, artist)
                q.put(("ok", f"PDF créé : {out}"))
                open_path(out)
        except Exception as e:  # noqa: BLE001
            q.put(("err", f"Erreur : {e}"))
        finally:
            q.put(("done", ""))

    # -- apercu --------------------------------------------------------
    def show_preview(self, title, artist, data, info, opt):
        self.current = {"title": title, "artist": artist, "data": data}
        new = not self.has_preview()
        if new:
            self.preview = Preview(self)
        self.preview.update_pdf(data, info, opt)
        self.preview.deiconify()
        self.preview.lift()
        self.preview.focus_set()
        if new:
            self.write("Aperçu ouvert : il se met à jour quand tu changes le format. "
                       "« Créer le PDF » l'enregistre tel quel.", "ok")

    def on_option_change(self, *_):
        if not (self.has_preview() and self.cache):
            return
        if self._refresh_job:
            self.after_cancel(self._refresh_job)
        self._refresh_job = self.after(250, self.refresh_preview)

    def refresh_preview(self):
        self._refresh_job = None
        if not (self.has_preview() and self.cache):
            return
        try:
            _, title, artist, raw = self.cache
            opt = self.make_options()
            data, info = self.render(title, artist, raw, opt)
            self.current = {"title": title, "artist": artist, "data": data}
            self.preview.update_pdf(data, info, opt)
            self.save_settings()
        except Exception as e:  # noqa: BLE001
            self.write(f"Erreur aperçu : {e}", "err")

    def save_current(self):
        if not self.current:
            return
        out = self.save_bytes(**self.current)
        self.write(f"PDF créé : {out}", "ok")
        open_path(out)


if __name__ == "__main__":
    App().mainloop()
