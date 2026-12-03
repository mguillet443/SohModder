"""Confort d'utilisation de SohModder : thème clair/sombre, barre latérale, palette Ctrl+K,
info-bulles, notifications, réglages mémorisés.

Rien ici ne modifie le mod : c'est uniquement l'habillage de la fenêtre (utilisé par gui.App).
"""
import json
import time
import tkinter as tk
import tkinter.font as tkfont
from collections import deque
from pathlib import Path
from tkinter import ttk

REGLAGES_UI = Path.home() / ".config/sohmod/interface.json"
TAILLE_MIN, TAILLE_MAX, TAILLE_DEFAUT = 9, 18, 11


# ---------------------------------------------------------------- réglages
def lire_reglages():
    try:
        d = json.loads(REGLAGES_UI.read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def ecrire_reglages(d):
    try:
        REGLAGES_UI.parent.mkdir(parents=True, exist_ok=True)
        REGLAGES_UI.write_text(json.dumps(d, indent=1, ensure_ascii=False))
    except OSError:
        pass


# ---------------------------------------------------------------- couleurs
CLAIR = dict(bg="#f2f4f8", surface="#ffffff", fg="#1f2430", mute="#5b6270", accent="#3b6fd4", accent_fg="#ffffff",
             accent_actif="#2f5cb5", bouton="#e3e7ef", bouton_actif="#d3d9e6", bord="#cfd5e1", sel="#d8e4fb",
             lateral="#232a3b", lateral_fg="#cdd3e4", lateral_titre="#7f89a6", lateral_survol="#2e374d",
             lateral_sel="#3b6fd4")
SOMBRE = dict(bg="#1b1e25", surface="#262b35", fg="#e4e7ee", mute="#9aa2b3", accent="#5b8def", accent_fg="#ffffff",
              accent_actif="#7aa2f7", bouton="#333948", bouton_actif="#414959", bord="#3a4050", sel="#33466e",
              lateral="#13151a", lateral_fg="#c4cadb", lateral_titre="#6f7893", lateral_survol="#222733",
              lateral_sel="#3b6fd4")


def luminance(w, couleur):
    try:
        r, g, b = (v / 65535 for v in w.winfo_rgb(couleur))
    except tk.TclError:
        return 1.0
    return 0.299 * r + 0.587 * g + 0.114 * b


def eclaircir(w, couleur, t=0.6):
    try:
        r, g, b = (v // 257 for v in w.winfo_rgb(couleur))
    except tk.TclError:
        return couleur
    return "#%02x%02x%02x" % tuple(int(c + (255 - c) * t) for c in (r, g, b))


def _recolorer(w, P, sombre):
    if getattr(w, "_garde", False) or type(w).__name__.startswith("Vue3D"):
        return
    cl = w.winfo_class()
    try:
        if cl in ("Listbox", "Text", "Canvas", "Entry", "Spinbox"):
            if not hasattr(w, "_bg0"):
                w._bg0, w._fg0 = w.cget("bg"), (w.cget("fg") if cl != "Canvas" else None)
            clair = luminance(w, w._bg0) > 0.5
            if cl == "Canvas":
                if clair:
                    w.configure(bg=P["surface"] if sombre else w._bg0)
            else:
                dessus = sombre and clair
                if dessus or not sombre:
                    w.configure(bg=P["surface"] if dessus else w._bg0, fg=P["fg"] if dessus else w._fg0)
                    if cl in ("Text", "Entry", "Spinbox"):
                        w.configure(insertbackground=P["fg"] if dessus else "black")
                if cl == "Listbox":  # les listes suivent toujours le thème (leur fond par défaut est blanc)
                    w.configure(bg=P["surface"], fg=P["fg"], relief="flat", bd=0, highlightthickness=1,
                                highlightbackground=P["bord"], highlightcolor=P["accent"])
                if cl in ("Listbox", "Text", "Entry", "Spinbox"):
                    w.configure(selectbackground=P["accent"], selectforeground="#ffffff")
        elif cl in ("Frame", "Toplevel", "Labelframe"):
            w.configure(bg=P["bg"])
        elif cl in ("Label", "Checkbutton", "Radiobutton", "Scale"):
            w.configure(bg=P["bg"], fg=P["fg"])
        elif cl == "Button":
            texte = str(w.cget("text"))
            if "Fabriquer et jouer" in texte:
                w.configure(bg=P["accent"], fg=P["accent_fg"], activebackground=P["accent_actif"],
                            activeforeground=P["accent_fg"], relief="flat", bd=0, cursor="hand2")
            else:
                w.configure(bg=P["bouton"], fg=P["fg"], activebackground=P["bouton_actif"],
                            activeforeground=P["fg"], relief="flat", bd=0)
        elif cl == "TLabel":
            if not hasattr(w, "_fgx"):
                w._fgx = str(w.cget("foreground"))
            f0 = w._fgx
            if f0:
                w.configure(foreground=eclaircir(w, f0) if sombre and luminance(w, f0) < 0.6 else f0)
    except tk.TclError:
        pass
    for c in w.winfo_children():
        _recolorer(c, P, sombre)


def appliquer_theme(app, sombre, taille):
    """Style ttk « clam » personnalisé + recoloration des widgets Tk classiques."""
    P = SOMBRE if sombre else CLAIR
    app._palette = P
    st = ttk.Style(app)
    st.theme_use("clam")
    for nom in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont", "TkFixedFont"):
        try:
            tkfont.nametofont(nom).configure(size=taille)
        except tk.TclError:
            pass
    app.configure(bg=P["bg"])
    st.configure(".", background=P["bg"], foreground=P["fg"], fieldbackground=P["surface"], bordercolor=P["bord"],
                 lightcolor=P["bg"], darkcolor=P["bg"], troughcolor=P["bouton"], selectbackground=P["accent"],
                 selectforeground="#ffffff", insertcolor=P["fg"], focuscolor=P["accent"])
    st.map(".", foreground=[("disabled", P["mute"])])
    st.configure("TLabel", background=P["bg"])
    st.configure("TButton", padding=(10, 5), relief="flat", background=P["bouton"], bordercolor=P["bouton"],
                 lightcolor=P["bouton"], darkcolor=P["bouton"], foreground=P["fg"])
    st.map("TButton", background=[("disabled", P["bg"]), ("pressed", P["bouton_actif"]), ("active", P["bouton_actif"])],
           bordercolor=[("active", P["bouton_actif"])], lightcolor=[("active", P["bouton_actif"])],
           darkcolor=[("active", P["bouton_actif"])])
    st.configure("Accent.TButton", background=P["accent"], foreground=P["accent_fg"], bordercolor=P["accent"],
                 lightcolor=P["accent"], darkcolor=P["accent"], padding=(12, 6))
    st.map("Accent.TButton", background=[("disabled", P["bouton"]), ("pressed", P["accent_actif"]),
                                         ("active", P["accent_actif"])],
           foreground=[("disabled", P["mute"])], bordercolor=[("active", P["accent_actif"])],
           lightcolor=[("active", P["accent_actif"])], darkcolor=[("active", P["accent_actif"])])
    st.configure("Barre.TButton", padding=(8, 4))
    for nom in ("TCheckbutton", "TRadiobutton"):
        st.configure(nom, background=P["bg"], indicatorbackground=P["surface"], indicatorforeground=P["accent"])
        st.map(nom, background=[("active", P["bg"])], indicatorbackground=[("selected", P["accent"])])
    for nom in ("TEntry", "TSpinbox"):
        st.configure(nom, fieldbackground=P["surface"], foreground=P["fg"], bordercolor=P["bord"],
                     lightcolor=P["surface"], darkcolor=P["surface"], padding=4, insertcolor=P["fg"])
    st.map("TEntry", bordercolor=[("focus", P["accent"])], lightcolor=[("focus", P["accent"])])
    st.configure("TCombobox", fieldbackground=P["surface"], background=P["bouton"], foreground=P["fg"],
                 arrowcolor=P["fg"], bordercolor=P["bord"], lightcolor=P["surface"], darkcolor=P["surface"],
                 padding=3, selectbackground=P["surface"], selectforeground=P["fg"])
    st.map("TCombobox", fieldbackground=[("readonly", P["surface"])], foreground=[("readonly", P["fg"])],
           selectbackground=[("readonly", P["surface"])], selectforeground=[("readonly", P["fg"])],
           bordercolor=[("focus", P["accent"])])
    st.configure("TLabelframe", background=P["bg"], bordercolor=P["bord"], lightcolor=P["bg"], darkcolor=P["bg"])
    st.configure("TLabelframe.Label", background=P["bg"], foreground=P["accent"])
    st.configure("TFrame", background=P["bg"])
    st.configure("TSeparator", background=P["bord"])
    st.configure("TScrollbar", background=P["bouton"], troughcolor=P["bg"], bordercolor=P["bg"], arrowcolor=P["fg"],
                 lightcolor=P["bouton"], darkcolor=P["bouton"])
    st.map("TScrollbar", background=[("active", P["bouton_actif"])])
    st.configure("TScale", background=P["bg"], troughcolor=P["bouton"], lightcolor=P["bg"], darkcolor=P["bg"])
    st.configure("TProgressbar", background=P["accent"], troughcolor=P["bouton"])
    st.configure("Treeview", background=P["surface"], fieldbackground=P["surface"], foreground=P["fg"],
                 rowheight=int(taille * 2.3), bordercolor=P["bord"], lightcolor=P["surface"], darkcolor=P["surface"])
    st.map("Treeview", background=[("selected", P["accent"])], foreground=[("selected", "#ffffff")])
    st.configure("Treeview.Heading", background=P["bouton"], foreground=P["fg"], relief="flat", padding=4)
    st.map("Treeview.Heading", background=[("active", P["bouton_actif"])])
    # onglets internes (sous-onglets de « Outils ») : visibles et modernes
    st.configure("TNotebook", background=P["bg"], bordercolor=P["bord"], lightcolor=P["bg"], darkcolor=P["bg"],
                 tabmargins=(2, 4, 2, 0))
    st.configure("TNotebook.Tab", background=P["bouton"], foreground=P["fg"], padding=(12, 5),
                 lightcolor=P["bouton"], darkcolor=P["bouton"], bordercolor=P["bord"])
    st.map("TNotebook.Tab", background=[("selected", P["surface"]), ("active", P["bouton_actif"])],
           lightcolor=[("selected", P["surface"])], foreground=[("selected", P["accent"])])
    # le grand notebook de la fenêtre : onglets cachés, la barre latérale les remplace
    st.layout("Cache.TNotebook.Tab", [])
    st.configure("Cache.TNotebook", background=P["bg"], borderwidth=0, tabmargins=0, lightcolor=P["bg"],
                 darkcolor=P["bg"], bordercolor=P["bg"])
    # menu déroulant des combobox
    app.option_add("*TCombobox*Listbox.background", P["surface"])
    app.option_add("*TCombobox*Listbox.foreground", P["fg"])
    app.option_add("*TCombobox*Listbox.selectBackground", P["accent"])
    app.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    app.option_add("*Listbox.background", P["surface"])
    app.option_add("*Listbox.foreground", P["fg"])
    app.option_add("*Menu.background", P["surface"])
    app.option_add("*Menu.foreground", P["fg"])
    app.option_add("*Menu.activeBackground", P["accent"])
    app.option_add("*Menu.activeForeground", "#ffffff")
    _recolorer(app, P, sombre)


def recolorer(app, racine=None):
    if hasattr(app, "_palette"):
        _recolorer(racine or app, app._palette, app.sombre)


# ---------------------------------------------------------------- info-bulles
class InfoBulle:
    """Petite bulle d'aide qui apparaît après 600 ms de survol : InfoBulle(widget, "texte")."""

    def __init__(self, widget, texte, delai=600):
        self.widget, self.texte, self.delai = widget, texte, delai
        self._id = None
        self._fen = None
        widget.bind("<Enter>", self._prevoir, add="+")
        widget.bind("<Leave>", self._cacher, add="+")
        widget.bind("<ButtonPress>", self._cacher, add="+")
        widget.bind("<Destroy>", self._cacher, add="+")

    def _prevoir(self, _e=None):
        self._cacher()
        self._id = self.widget.after(self.delai, self._montrer)

    def _montrer(self):
        self._id = None
        try:
            if not self.widget.winfo_exists():
                return
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
            self._fen = tk.Toplevel(self.widget)
            self._fen._garde = True
            self._fen.wm_overrideredirect(True)
            tk.Label(self._fen, text=self.texte, justify="left", bg="#fffbe6", fg="#222", relief="solid", bd=1,
                     padx=7, pady=4, wraplength=360).pack()
            self._fen.update_idletasks()
            larg = self._fen.winfo_reqwidth()
            x = max(0, min(x, self.widget.winfo_screenwidth() - larg - 4))
            self._fen.wm_geometry(f"+{x}+{y}")
        except tk.TclError:
            self._fen = None

    def _cacher(self, _e=None):
        try:
            if self._id:
                self.widget.after_cancel(self._id)
        except tk.TclError:
            pass
        self._id = None
        if self._fen is not None:
            try:
                self._fen.destroy()
            except tk.TclError:
                pass
            self._fen = None


# ---------------------------------------------------------------- barre latérale
# (titre, mots-clés dans le titre de l'onglet, dans l'ordre d'affichage)
CATEGORIES = [
    ("Mon mod", ["mon mod", "accueil", "équipe", "equipe"]),
    ("Images et textes", ["textures", "textes", "menus", "image"]),
    ("3D", ["modèles", "modeles", "animations", "monde", "scènes", "scenes", "ciel", "ambiance"]),
    ("Mon jeu", ["mes lieux", "quêtes", "quetes", "cinématiques", "donjon", "objets", "boutique", "ennemis", "dialogues", "ocarina"]),
    ("Personnages", ["créer un perso", "creer un perso", "personnage"]),
    ("Son", ["sons", "musiques"]),
    ("Avancé", ["scripts", "code des objets", "tout le jeu", "outils"]),
    ("Autres", []),
    ("Tester", ["jouer", "réglages de soh", "journal"]),
]


def classer_onglets(notebook):
    """-> [(titre, [(widget_onglet, texte)])] ; onglet inconnu -> « Autres »."""
    rang = {titre: [] for titre, _ in CATEGORIES}
    for t in notebook.tabs():
        texte = " ".join(notebook.tab(t, "text").split())
        bas = texte.lower()
        for titre, mots in CATEGORIES:
            idx = next((i for i, m in enumerate(mots) if m in bas), None)
            if idx is not None:
                rang[titre].append((idx, t, texte))
                break
        else:
            rang["Autres"].append((99, t, texte))
    return [(titre, [(t, tx) for _, t, tx in sorted(rang[titre], key=lambda r: r[0])])
            for titre, _ in CATEGORIES if rang[titre]]


class BarreLaterale(tk.Frame):
    LARGEUR = 210

    def __init__(self, parent, app, notebook):
        super().__init__(parent, width=self.LARGEUR)
        self._garde = True
        self.app, self.notebook = app, notebook
        self.pack_propagate(False)
        # zone qui défile (molette) : avec beaucoup d'onglets, la barre dépasse de l'écran
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, width=self.LARGEUR)
        self.defil = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._barre_defil)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas)
        self._fen = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._fen, width=e.width))
        for w in (self.canvas, self.inner):
            w.bind("<Enter>", lambda _e: self._molette(True))
            w.bind("<Leave>", lambda _e: self._molette(False))
        self.items = {}   # id onglet -> label
        self.categories = []
        self.reconstruire()
        notebook.bind("<<NotebookTabChanged>>", lambda _e: self.suivre(), add="+")

    def reconstruire(self):
        for c in self.inner.winfo_children():
            c.destroy()
        self.items.clear()
        self.categories = classer_onglets(self.notebook)
        for n, (titre, onglets) in enumerate(self.categories, 1):
            ligne = tk.Frame(self.inner)
            ligne.pack(fill="x", pady=(10 if n > 1 else 6, 1))
            ligne._role = "ligne"
            t = tk.Label(ligne, text=titre.upper(), anchor="w", padx=14)
            t._role = "titre"
            t.pack(side="left")
            if n <= 9:
                k = tk.Label(ligne, text=f"Ctrl+{n}", anchor="e", padx=10)
                k._role = "titre"
                k.pack(side="right")
            for tab, texte in onglets:
                lb = tk.Label(self.inner, text=texte, anchor="w", padx=18, pady=5, cursor="hand2")
                lb._role = "item"
                lb.pack(fill="x", padx=6, pady=1)
                lb.bind("<Button-1>", lambda _e, t=tab: self.notebook.select(t))
                lb.bind("<Enter>", lambda _e, w=lb: self._survol(w, True))
                lb.bind("<Leave>", lambda _e, w=lb: self._survol(w, False))
                self.items[tab] = lb
        self.habiller()
        self.suivre()

    def _barre_defil(self, a, b):
        """la barre de défilement n'apparaît que si tout ne tient pas"""
        if float(a) <= 0.0 and float(b) >= 1.0:
            self.defil.pack_forget()
        else:
            self.defil.pack(side="right", fill="y", before=self.canvas)
        self.defil.set(a, b)

    def _molette(self, oui):
        if oui:
            self.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units"))
            self.bind_all("<Button-4>", lambda _e: self.canvas.yview_scroll(-2, "units"))
            self.bind_all("<Button-5>", lambda _e: self.canvas.yview_scroll(2, "units"))
        else:
            for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.unbind_all(ev)

    def _voir(self, w):
        """fait défiler pour que l'onglet actif soit visible"""
        try:
            self.update_idletasks()
            h = self.inner.winfo_height() or 1
            y0, y1 = w.winfo_y() / h, (w.winfo_y() + w.winfo_height()) / h
            a, b = self.canvas.yview()
            if y0 < a:
                self.canvas.yview_moveto(y0)
            elif y1 > b:
                self.canvas.yview_moveto(y1 - (b - a))
        except tk.TclError:
            pass

    def _survol(self, w, oui):
        P = self.app._palette
        if w is self._actif():
            return
        w.configure(bg=P["lateral_survol"] if oui else P["lateral"])

    def _actif(self):
        try:
            return self.items.get(self.notebook.select())
        except tk.TclError:
            return None

    def habiller(self):
        P = self.app._palette
        pol = tkfont.nametofont("TkDefaultFont")
        f_item = (pol.actual("family"), pol.actual("size"))
        f_titre = (pol.actual("family"), max(8, pol.actual("size") - 2), "bold")
        self.configure(bg=P["lateral"])
        self.canvas.configure(bg=P["lateral"])
        self.inner.configure(bg=P["lateral"])
        for ligne in self.inner.winfo_children():
            ligne.configure(bg=P["lateral"])
            for w in (ligne,) + tuple(ligne.winfo_children()):
                role = getattr(w, "_role", "")
                if role == "titre":
                    w.configure(bg=P["lateral"], fg=P["lateral_titre"], font=f_titre)
                elif role == "item":
                    w.configure(bg=P["lateral"], fg=P["lateral_fg"], font=f_item)
        self.suivre()

    def suivre(self):
        P = self.app._palette
        actif = self._actif()
        for lb in self.items.values():
            if lb is actif:
                lb.configure(bg=P["lateral_sel"], fg="#ffffff")
            else:
                lb.configure(bg=P["lateral"], fg=P["lateral_fg"])
        if actif is not None:
            self.after_idle(lambda: self._voir(actif))

    def aller_categorie(self, n):
        if 1 <= n <= len(self.categories):
            onglets = self.categories[n - 1][1]
            if onglets:
                self.notebook.select(onglets[0][0])


# ---------------------------------------------------------------- notifications
class Notifications:
    """Bulles non bloquantes en bas à droite de la fenêtre + historique des messages."""
    COULEURS = {"info": "#34425f", "ok": "#1f7a4d", "erreur": "#b3362f"}
    ICONES = {"info": "🔹", "ok": "✅", "erreur": "❌"}

    def __init__(self, app):
        self.app = app
        self.actives = []
        self.historique = deque(maxlen=60)

    def noter(self, icone, msg):
        self.historique.append((time.strftime("%H:%M:%S"), icone, msg))

    def toast(self, msg, type_="info"):
        type_ = type_ if type_ in self.COULEURS else "info"
        cadre = tk.Frame(self.app, bg=self.COULEURS[type_], padx=14, pady=9, cursor="hand2")
        cadre._garde = True
        lb = tk.Label(cadre, text=f"{self.ICONES[type_]}  {msg}", bg=self.COULEURS[type_], fg="white",
                      justify="left", wraplength=380, anchor="w")
        lb.pack()
        for w in (cadre, lb):
            w.bind("<Button-1>", lambda _e, c=cadre: self._fermer(c))
        self.actives.append(cadre)
        self._placer()
        self.app.after(7000 if type_ == "erreur" else 4000, lambda c=cadre: self._fermer(c))

    def _fermer(self, cadre):
        if cadre in self.actives:
            self.actives.remove(cadre)
            cadre.destroy()
            self._placer()

    def _placer(self):
        y = 40
        for c in reversed(self.actives):
            c.place(relx=1.0, rely=1.0, x=-18, y=-y, anchor="se")
            c.lift()
            c.update_idletasks()
            y += c.winfo_reqheight() + 8

    def montrer_historique(self, ancre):
        top = tk.Toplevel(self.app)
        top.title("Derniers messages")
        top.transient(self.app)
        top.geometry(f"560x300+{self.app.winfo_rootx() + 30}+{max(0, ancre.winfo_rooty() - 310)}")
        lst = tk.Listbox(top, activestyle="none")
        lst.pack(fill="both", expand=True)
        for h, ic, m in reversed(self.historique):
            lst.insert("end", f"{h}  {ic} {m}")
        if not self.historique:
            lst.insert("end", "(aucun message pour l'instant)")
        top.bind("<Escape>", lambda _e: top.destroy())
        top.bind("<FocusOut>", lambda _e: None)
        recolorer(self.app, top)
        lst.focus_set()


# ---------------------------------------------------------------- palette de commandes
def _score(q, t):
    """Plus grand = meilleur ; None = ne correspond pas."""
    t = t.lower()
    mots = q.split()
    if not mots or not all(m in t for m in mots):
        return None
    pos = t.find(mots[0])
    return 100 - min(pos, 60) - len(t) * 0.05 + (15 if t.startswith(mots[0]) else 0)


def _sous_suite(q, t):
    t = t.lower()
    i = 0
    trou = 0
    for ch in q:
        j = t.find(ch, i)
        if j < 0:
            return None
        trou += j - i
        i = j + 1
    return 40 - trou * 0.5


class Palette(tk.Toplevel):
    MAX = 40

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Recherche")
        self.transient(app)
        larg = 680
        x = app.winfo_rootx() + (app.winfo_width() - larg) // 2
        self.geometry(f"{larg}x440+{max(0, x)}+{app.winfo_rooty() + 70}")
        self.resizable(False, False)
        tk.Label(self, text="🔍  Tape : onglet, texture, dialogue, scène, modèle 3D, son ou action", anchor="w", padx=8).pack(fill="x", pady=(8, 0))
        self.var = tk.StringVar()
        self.champ = ttk.Entry(self, textvariable=self.var, font=("TkDefaultFont", app.taille + 3))
        self.champ.pack(fill="x", padx=8, pady=8)
        cadre = tk.Frame(self)
        cadre.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.liste = tk.Listbox(cadre, activestyle="none", exportselection=False, font=("TkDefaultFont", app.taille + 1))
        sb = ttk.Scrollbar(cadre, command=self.liste.yview)
        self.liste.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.liste.pack(side="left", fill="both", expand=True)
        self.lignes = []
        self.index = None
        self.var.trace_add("write", lambda *_: self.chercher())
        self.champ.bind("<Return>", lambda _e: self.lancer())
        self.champ.bind("<Down>", lambda _e: self.bouger(1))
        self.champ.bind("<Up>", lambda _e: self.bouger(-1))
        self.liste.bind("<Double-1>", lambda _e: self.lancer())
        self.bind("<Escape>", lambda _e: self.destroy())
        recolorer(app, self)
        self.chercher()
        self.champ.focus_force()

    def bouger(self, d):
        if not self.lignes:
            return "break"
        sel = self.liste.curselection()
        i = max(0, min(len(self.lignes) - 1, (sel[0] if sel else -1) + d))
        self.liste.selection_clear(0, "end")
        self.liste.selection_set(i)
        self.liste.see(i)
        return "break"

    def chercher(self):
        q = self.var.get().strip().lower()
        trouves = self.app.palette_resultats(q)
        self.lignes = trouves[:self.MAX]
        self.liste.delete(0, "end")
        for icone, texte, genre, _ in self.lignes:
            self.liste.insert("end", f"{icone}  {texte}" + (f"     · {genre}" if genre else ""))
        if self.lignes:
            self.liste.selection_set(0)

    def lancer(self):
        sel = self.liste.curselection()
        if not sel:
            return
        action = self.lignes[sel[0]][3]
        self.destroy()
        self.app.after(30, action)


def chercher_dans(q, sources, genre, icone, agir, limite=8, souple=False):
    """sources : liste de (texte, valeur) ; renvoie [(score, icone, texte, genre, action)]."""
    res = []
    for texte, val in sources:
        s = _score(q, texte)
        if s is None and souple and " " not in q and len(q) >= 2:
            s = _sous_suite(q, texte)
        if s is not None:
            res.append((s, icone, texte, genre, lambda v=val: agir(v)))
    res.sort(key=lambda r: -r[0])
    return res[:limite]


# ---------------------------------------------------------------- aide raccourcis
RACCOURCIS = [
    ("F5", "Fabriquer et jouer"),
    ("Ctrl+B", "Fabriquer seulement"),
    ("Ctrl+O", "Ouvrir un mod"),
    ("Ctrl+K", "Rechercher partout (palette de commandes)"),
    ("F1", "Tutos et aide"),
    ("Ctrl+1 … Ctrl+8", "Aller à la catégorie de la barre latérale (1 = Mon mod, 2 = Images et textes…)"),
    ("Ctrl+Tab / Ctrl+Maj+Tab", "Onglet suivant / précédent"),
    ("Ctrl + molette", "Agrandir / réduire la police"),
    ("Ctrl+= / Ctrl+-", "Agrandir / réduire la police"),
    ("Échap", "Fermer la recherche"),
]


def fenetre_raccourcis(app):
    top = tk.Toplevel(app)
    top.title("Raccourcis clavier")
    top.transient(app)
    top.geometry(f"+{app.winfo_rootx() + 120}+{app.winfo_rooty() + 100}")
    f = ttk.Frame(top, padding=18)
    f.pack(fill="both", expand=True)
    ttk.Label(f, text="⌨️ Raccourcis clavier", font=("TkDefaultFont", app.taille + 4, "bold")).grid(
        row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
    for i, (k, d) in enumerate(RACCOURCIS, 1):
        ttk.Label(f, text=k, font=("TkFixedFont", app.taille, "bold"), foreground="#3b6fd4").grid(
            row=i, column=0, sticky="w", padx=(0, 20), pady=2)
        ttk.Label(f, text=d, wraplength=380).grid(row=i, column=1, sticky="w", pady=2)
    ttk.Button(f, text="Fermer", command=top.destroy).grid(row=len(RACCOURCIS) + 1, column=0, columnspan=2, pady=(14, 0))
    top.bind("<Escape>", lambda _e: top.destroy())
    recolorer(app, top)


# ---------------------------------------------------------------- décoration des boutons
INFOBULLES = [
    ("Fabriquer et jouer", "Fabrique ton mod puis lance Ship of Harkinian (F5)."),
    ("Fabriquer le mod", "Crée le fichier .o2r et l'installe dans le dossier mods de SoH (Ctrl+B)."),
    ("Vérifier mon mod", "Contrôle que tout est en ordre, sans rien fabriquer."),
    ("Modifier cette texture", "Copie la texture dans ton mod et l'ouvre dans ton logiciel de dessin."),
    ("Recharger l'aperçu", "Relit l'image enregistrée pour voir ta modification."),
    ("Annuler ma modif", "Remet la texture d'origine du jeu."),
    ("Importer une image", "Prends n'importe quelle image : SohModder la met à la bonne taille et au bon format."),
    ("Voir sur le modèle 3D", "Ouvre dans Blender le modèle qui porte cette texture."),
    ("Enregistrer dans mon mod", "Garde ton texte dans le mod (il sera dans le jeu à la prochaine fabrication)."),
    ("Remettre le texte du jeu", "Supprime ta version et revient au dialogue d'origine."),
    ("Ouvrir dans Blender", "Ouvre le modèle 3D dans Blender pour le déformer ou le repeindre."),
    ("Annuler mes modifs 3D", "Remet le modèle d'origine du jeu."),
    ("Remplacer par un modèle", "Remplace le modèle du jeu par un fichier FBX / OBJ / GLB."),
    ("Écouter l'original", "Joue le son d'origine du jeu."),
    ("Écouter le mien", "Joue le son que tu as mis à la place."),
    ("Remplacer par un fichier", "WAV, MP3, OGG ou FLAC : converti automatiquement."),
    ("Remettre l'original", "Supprime ton son et revient à celui du jeu."),
    ("Nouveau mod", "Crée un nouveau dossier de mod."),
    ("Ouvrir un mod", "Ouvre un mod existant (Ctrl+O)."),
    ("Dossier du mod", "Ouvre le dossier de ton mod dans le gestionnaire de fichiers."),
    ("Tutos et aide", "Ouvre les tutos dans ton navigateur (F1)."),
    ("Dossier mods de SoH", "Ouvre le dossier où SoH cherche les mods."),
    ("Ouvrir le dossier du mod", "Ouvre le dossier de ton mod dans le gestionnaire de fichiers."),
    ("Fabriquer et lancer en debug", "Démarre le jeu directement au lieu choisi, avec l'équipement voulu."),
    ("Actualiser", "Recompte ce que ton mod change."),
]
PRINCIPAUX = ("Fabriquer et jouer", "Enregistrer dans mon mod", "Modifier cette texture", "Ouvrir dans Blender",
              "Importer une image", "Remplacer par un fichier")


def decorer(racine):
    """Info-bulles + boutons d'accent sur les boutons connus (idempotent, ne change aucun comportement)."""
    try:
        enfants = racine.winfo_children()
    except tk.TclError:
        return
    for w in enfants:
        if getattr(w, "_garde", False):
            continue
        cl = w.winfo_class()
        if cl in ("TButton", "Button") and not getattr(w, "_deco", False):
            try:
                texte = str(w.cget("text"))
            except tk.TclError:
                texte = ""
            for cle, tip in INFOBULLES:
                if cle in texte:
                    InfoBulle(w, tip)
                    w._deco = True
                    break
            if cl == "TButton" and any(p in texte for p in PRINCIPAUX):
                try:
                    if str(w.cget("style")) in ("", "TButton"):
                        w.configure(style="Accent.TButton")
                except tk.TclError:
                    pass
        decorer(w)


# ---------------------------------------------------------------- liste déroulante avec recherche
def _sans_accents(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def combobox_cherchable(cb, valeurs, choisir, extra=None):
    """Rend une ttk.Combobox cherchable : on tape des mots (ordre et accents indifférents), la liste se filtre et
    s'ouvre ; Entrée ou flèche bas + Entrée choisit. valeurs() -> liste complète ; choisir() appelé au choix ;
    extra(valeur) -> texte supplémentaire où chercher (ex. le nom interne « spot04 »)."""
    cb.config(state="normal")

    def filtrer(e):
        if e.keysym in ("Return", "KP_Enter", "Down", "Up", "Escape", "Tab"):
            return
        mots = _sans_accents(cb.get()).split()
        tout = valeurs()
        garde = [v for v in tout if all(m in _sans_accents(v + " " + (extra(v) if extra else "")) for m in mots)]
        cb["values"] = garde or tout
        if mots and garde:
            try:
                cb.tk.call("ttk::combobox::Post", cb)  # ouvre la liste sans voler la saisie
                cb.after(1, cb.focus_set)
                cb.icursor("end")
            except Exception:
                pass

    def valider(_e=None):
        v = cb["values"]
        if cb.get() not in valeurs() and v:
            cb.set(v[0])
        if cb.get() in valeurs():
            choisir()
        return "break"

    def selection(_e=None):
        cb["values"] = valeurs()
        choisir()

    cb._filtrer = filtrer
    cb.bind("<KeyRelease>", filtrer, add="+")
    cb.bind("<Return>", valider)
    cb.bind("<KP_Enter>", valider)
    cb.bind("<<ComboboxSelected>>", selection)
    cb.bind("<FocusIn>", lambda _e: cb.selection_range(0, "end"), add="+")


# ---------------------------------------------------------------- sélecteur de fichiers moderne
# Linux : la fenêtre de fichiers du bureau (GTK via zenity, ou KDE via kdialog) au lieu de celle, vieillotte, de Tk :
# favoris, dossiers récents, aperçu des images, recherche. Windows/macOS : Tk utilise déjà la fenêtre native.
# Chaque sorte de fichier se souvient de son dernier dossier.
_KINDS = (("images", (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")),
          ("sons", (".wav", ".mp3", ".ogg", ".flac")),
          ("midi", (".mid", ".midi")),
          ("modeles", (".fbx", ".obj", ".glb", ".gltf", ".dae", ".bvh", ".blend")),
          ("mods", (".o2r", ".otr", ".zip")))
_DEFAUT = {"images": "PICTURES", "sons": "MUSIC", "midi": "MUSIC", "modeles": "DOWNLOAD", "mods": "DOWNLOAD"}


def _motifs(filetypes):
    out = []
    for nom, motifs in filetypes or ():
        if isinstance(motifs, str):
            motifs = motifs.split()
        out.append((nom, [m if m.startswith("*") else f"*{m}" if m.startswith(".") else m for m in motifs]))
    return out


def _sorte(filetypes, defaut=""):
    ext = " ".join(m for _, ms in _motifs(filetypes) for m in ms).lower() + " " + defaut.lower()
    for sorte, exts in _KINDS:
        if any(e in ext for e in exts):
            return sorte
    return "autre"


def _dossier_xdg(cle):
    import subprocess
    try:
        d = subprocess.run(["xdg-user-dir", cle], capture_output=True, text=True, timeout=2).stdout.strip()
        if d and Path(d).is_dir():
            return d
    except Exception:
        pass
    return str(Path.home())


def _dossier_initial(sorte, initialdir):
    if initialdir and Path(initialdir).expanduser().is_dir():
        return str(Path(initialdir).expanduser())
    d = lire_reglages().get("dossiers", {}).get(sorte)
    if d and Path(d).is_dir():
        return d
    return _dossier_xdg(_DEFAUT.get(sorte, "DOWNLOAD"))


def _retenir(sorte, chemin):
    if not chemin:
        return
    p = Path(chemin)
    d = lire_reglages()
    d.setdefault("dossiers", {})[sorte] = str(p if p.is_dir() else p.parent)
    ecrire_reglages(d)


def _lancer(app, cmd):
    """Lance le sélecteur sans figer l'appli (elle continue à se redessiner)."""
    import subprocess
    import time
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    while p.poll() is None:
        try:
            app.update()
        except Exception:
            pass
        time.sleep(0.03)
    return p.stdout.read().strip() if p.returncode == 0 else ""


def installer_selecteur_natif(app):
    import shutil
    import sys
    from tkinter import filedialog
    if not sys.platform.startswith("linux") or getattr(filedialog, "_sohmod", False):
        return
    zenity, kdialog = shutil.which("zenity"), shutil.which("kdialog")
    if not (zenity or kdialog):
        return
    import os
    kde = kdialog and "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "") or (kdialog and not zenity)

    def filtres_zenity(filetypes):
        out = []
        motifs = _motifs(filetypes)
        if len(motifs) > 1 or (motifs and motifs[0][1] != ["*"]):
            tous = sorted({m for _, ms in motifs for m in ms if m != "*"})
            if len(motifs) > 1 and tous:
                out.append(f"--file-filter=Tous les fichiers utiles | {' '.join(tous)}")
        for nom, ms in motifs:
            out.append(f"--file-filter={nom} | {' '.join(ms)}")
        return out

    def filtre_kde(filetypes):
        return " ".join(m for _, ms in _motifs(filetypes) for m in ms if m != "*") or "*"

    def ouvrir(multiple=False, **kw):
        sorte = _sorte(kw.get("filetypes"))
        dossier = _dossier_initial(sorte, kw.get("initialdir"))
        titre = kw.get("title") or "Choisir un fichier"
        if kde:
            cmd = [kdialog, "--title", titre, "--getopenfilename", dossier, filtre_kde(kw.get("filetypes"))]
            if multiple:
                cmd[3:3] = ["--multiple", "--separate-output"]
        else:
            cmd = [zenity, "--file-selection", f"--title={titre}", f"--filename={dossier}/"] + \
                filtres_zenity(kw.get("filetypes"))
            if multiple:
                cmd += ["--multiple", "--separator=\n"]
        r = _lancer(app, cmd)
        fichiers = [f for f in r.split("\n") if f] if r else []
        if fichiers:
            _retenir(sorte, fichiers[0])
        return tuple(fichiers) if multiple else (fichiers[0] if fichiers else "")

    def enregistrer(**kw):
        ext = kw.get("defaultextension") or ""
        sorte = _sorte(kw.get("filetypes"), ext)
        dossier = _dossier_initial(sorte, kw.get("initialdir"))
        nom = kw.get("initialfile") or ""
        titre = kw.get("title") or "Enregistrer sous"
        if kde:
            cmd = [kdialog, "--title", titre, "--getsavefilename", str(Path(dossier) / nom), filtre_kde(kw.get("filetypes"))]
        else:
            cmd = [zenity, "--file-selection", "--save", "--confirm-overwrite", f"--title={titre}",
                   f"--filename={Path(dossier) / nom}"] + filtres_zenity(kw.get("filetypes"))
        r = _lancer(app, cmd)
        if r and ext and not Path(r).suffix:
            r += ext
        _retenir(sorte, r)
        return r

    def dossier(**kw):
        d = _dossier_initial("dossier", kw.get("initialdir"))
        titre = kw.get("title") or "Choisir un dossier"
        cmd = [kdialog, "--title", titre, "--getexistingdirectory", d] if kde else \
            [zenity, "--file-selection", "--directory", f"--title={titre}", f"--filename={d}/"]
        r = _lancer(app, cmd)
        _retenir("dossier", r)
        return r

    filedialog.askopenfilename = lambda **kw: ouvrir(False, **kw)
    filedialog.askopenfilenames = lambda **kw: ouvrir(True, **kw)
    filedialog.asksaveasfilename = enregistrer
    filedialog.askdirectory = dossier
    filedialog._sohmod = True
