"""Onglet « 🌍 Monde 3D » : modifier les lieux du jeu en 3D, avec une bibliothèque d'éléments du jeu.

Au centre la vue 3D (vue3d.py), à droite la bibliothèque (acteurs et décors) puis les propriétés de ce qui est choisi.
Les acteurs sont écrits dans acteurs.json (comme l'onglet Scènes), les décors dans monde.json (voir monde.py).
"""
import copy
import hashlib
import json
import re
import shutil
import tkinter as tk
import uuid
from pathlib import Path
from tkinter import messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

from . import debug, lieux, monde, scenes, textures

TUILE = 88
CACHE_VIGNETTES = Path.home() / ".cache/sohmod/vignettes"

# ------------------------------------------------------------------ bibliothèque d'acteurs : (nom, acteur, params, catégorie, emoji)
CATEGORIES_ACTEURS = ["🌳 Arbres et nature", "📦 À casser et à ouvrir", "💎 Objets au sol", "🧑 Personnages",
                      "👾 Ennemis", "⚙️ Tous les acteurs"]
ACTEURS = [
    ("Grand arbre", "EN_WOOD02", 0x0200, 0, "🌳"), ("Arbre moyen", "EN_WOOD02", 0x0201, 0, "🌳"),
    ("Petit arbre", "EN_WOOD02", 0x0202, 0, "🌲"), ("Arbre rond vert", "EN_WOOD02", 0x0205, 0, "🌳"),
    ("Buisson", "EN_WOOD02", 0x020B, 0, "🌿"), ("Gros buisson", "EN_WOOD02", 0x020C, 0, "🌿"),
    ("Herbe à couper", "EN_KUSA", 0x0000, 0, "🌱"), ("Fleurs", "OBJ_HANA", 0x0001, 0, "🌼"),
    ("Pierre à lever", "EN_ISHI", 0x0000, 0, "🪨"), ("Papillon", "EN_BUTTE", 0x0000, 0, "🦋"),
    ("Fée", "EN_ELF", 0x0002, 0, "🧚"), ("Torche allumée", "OBJ_SYOKUDAI", 0x2000, 0, "🔥"),
    ("Panneau", "EN_KANBAN", 0x0312, 0, "🪧"),
    ("Jarre", "OBJ_TSUBO", 0x0000, 1, "🏺"), ("Caisse", "OBJ_KIBAKO", 0x0000, 1, "📦"),
    ("Grosse caisse", "OBJ_KIBAKO2", 0x0000, 1, "🧱"),
    ("Petit coffre (rubis bleu)", "EN_BOX", 0x5000 | (0x4D << 5), 1, "🧰"),
    ("Petit coffre (quart de cœur)", "EN_BOX", 0x5000 | (0x3E << 5) | 1, 1, "🧰"),
    ("Grand coffre (grappin)", "EN_BOX", 0x0000 | (0x08 << 5) | 2, 1, "🎁"),
    ("Rubis vert", "EN_ITEM00", 0x0000, 2, "🟢"), ("Rubis bleu", "EN_ITEM00", 0x0001, 2, "🔷"),
    ("Rubis rouge", "EN_ITEM00", 0x0002, 2, "🔴"), ("Cœur", "EN_ITEM00", 0x0003, 2, "❤️"),
    ("Quart de cœur", "EN_ITEM00", 0x0006, 2, "💖"), ("Bombes", "EN_ITEM00", 0x0008, 2, "💣"),
    ("Kokiri", "EN_KO", 0xFF00, 3, "🧒"), ("Saria", "EN_SA", 0x0000, 3, "🎶"), ("Mido", "EN_MD", 0x0100, 3, "😠"),
    ("Cocotte", "EN_NIW", 0x0000, 3, "🐔"), ("Charpentier", "EN_DAIKU_KAKARIKO", 0xFF01, 3, "🔨"),
    ("Habitant", "EN_HY", 0x0007, 3, "🧑"),
    ("Skulltula", "EN_SW", 0x0000, 4, "🕷️"), ("Mojo Baba", "EN_DEKUBABA", 0x0000, 4, "🌺"),
    ("Octorok", "EN_OKUTA", 0x0000, 4, "🐙"), ("Araknon", "EN_TITE", 0xFFFF, 4, "🦂"),
    ("Stalenfant", "EN_SKB", 0x0000, 4, "💀"), ("Lézalfos", "EN_ZF", 0xFFFF, 4, "🦎"),
    ("Stalfos", "EN_TEST", 0x0000, 4, "☠️"), ("Peehat", "EN_PEEHAT", 0xFFFF, 4, "🌀"),
    ("Chauve-souris", "EN_FIREFLY", 0x0000, 4, "🦇"),
]
COULEURS_CAT = {0: (0.2, 0.65, 0.25), 1: (0.85, 0.6, 0.2), 2: (0.95, 0.85, 0.2), 3: (0.3, 0.55, 1.0), 4: (0.95, 0.25, 0.25),
                5: (0.6, 0.6, 0.65)}
TAILLES = {"EN_WOOD02": (230, 28), "OBJ_SYOKUDAI": (60, 10), "EN_BOX": (28, 20), "EN_KUSA": (25, 12),
           "OBJ_TSUBO": (30, 12), "EN_KANBAN": (45, 12), "EN_ISHI": (24, 14)}

# Décors « du jeu » triés à la main (nom français, display list, morceau) : voir monde.FAVORIS
FAVORIS = getattr(monde, "FAVORIS", [])


def joli_nom(nom):
    n = re.sub(r"_[0-9A-Fa-f]{4,8}$", "", nom)
    n = re.sub(r"DL$", "", n)
    n = re.sub(r"^g(?=[A-Z])", "", n)
    n = re.sub(r"^object_", "", n)
    n = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", n).replace("_", " ").strip()
    return n or nom


def entree_de_scene(sources, scene):
    """numéro d'entrée (ENTR_xxx) qui mène dans cette scène, pour « Tester ici »"""
    try:
        src = Path(sources).expanduser()
        st = (src / "soh/include/tables/scene_table.h").read_text()
        m = re.search(rf"DEFINE_SCENE\({re.escape(scene)}_scene,\s*\w+,\s*(SCENE_\w+)", st)
        if m:
            et = (src / "soh/include/tables/entrance_table.h").read_text()
            m2 = re.search(rf"/\* (0x[0-9A-Fa-f]+) \*/ DEFINE_ENTRANCE\(ENTR_\w+, {m.group(1)}, 0,", et)
            if m2:
                return int(m2.group(1), 16)
    except OSError:
        pass
    nom = scenes.NOMS_SCENES.get(scene)
    if nom:
        for num, n in debug.entrees(sources):
            if n.strip("★ ").startswith(nom):
                return num
    return None


# ================================================================== galerie de vignettes
class Galerie(tk.Frame):
    """Grille de vignettes qui défile ; seules les vignettes visibles sont dessinées (et demandées)."""

    def __init__(self, master, choisir, placer, demander):
        super().__init__(master)
        self.choisir, self.placer, self.demander = choisir, placer, demander
        self.items, self.cle_choisie = [], None
        self.photos = {}
        self.canvas = tk.Canvas(self, bg="#e9ecef", highlightthickness=0, width=300, height=300)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.dessiner())
        self.canvas.bind("<Button-1>", self._clic)
        self.canvas.bind("<Double-Button-1>", self._double)
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind(ev, self._roue)
        self._attente = None

    def remplir(self, items):
        self.items = items
        self.canvas.yview_moveto(0)
        self.dessiner()

    def _colonnes(self):
        return max(1, self.canvas.winfo_width() // TUILE)

    def _roue(self, e):
        d = -1 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else 1
        self.canvas.yview_scroll(d * 2, "units")
        self.dessiner()

    def dessiner(self):
        c = self.canvas
        c.delete("all")
        cols = self._colonnes()
        lignes = (len(self.items) + cols - 1) // cols
        c.configure(scrollregion=(0, 0, cols * TUILE, max(lignes * TUILE, 1)))
        y0 = int(c.canvasy(0))
        h = c.winfo_height()
        premiere = max(0, y0 // TUILE)
        derniere = min(lignes, (y0 + h) // TUILE + 1)
        for i in range(premiere * cols, min(len(self.items), derniere * cols)):
            it = self.items[i]
            x, y = (i % cols) * TUILE, (i // cols) * TUILE
            choisi = it["cle"] == self.cle_choisie
            c.create_rectangle(x + 2, y + 2, x + TUILE - 2, y + TUILE - 2, fill="#fff3bf" if choisi else "#ffffff",
                               outline="#f59f00" if choisi else "#ced4da", width=2 if choisi else 1)
            if it.get("emoji"):
                r, g, b = it.get("couleur", (0.6, 0.6, 0.6))
                c.create_rectangle(x + 14, y + 4, x + TUILE - 14, y + 64, fill=f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}",
                                   outline="")
                c.create_text(x + TUILE // 2, y + 34, text=it["emoji"], font=("TkDefaultFont", 22))
            else:
                ph = it.get("photo")
                if ph is None:
                    c.create_text(x + TUILE // 2, y + 34, text="…", fill="#868e96")
                    self.demander(it)
                else:
                    c.create_image(x + TUILE // 2, y + 34, image=ph)
            nom = it["nom"]
            c.create_text(x + TUILE // 2, y + 77, text=nom if len(nom) < 30 else nom[:28] + "…", width=TUILE - 6,
                          font=("TkDefaultFont", 8), fill="#212529")

    def _item_en(self, e):
        c = self.canvas
        i = int(c.canvasy(e.y) // TUILE) * self._colonnes() + int(c.canvasx(e.x) // TUILE)
        return self.items[i] if 0 <= i < len(self.items) and c.canvasx(e.x) < self._colonnes() * TUILE else None

    def _clic(self, e):
        it = self._item_en(e)
        self.cle_choisie = it["cle"] if it else None
        self.dessiner()
        self.choisir(it)

    def _double(self, e):
        it = self._item_en(e)
        if it:
            self.placer(it)

    def donner_photo(self, it, image):
        it["photo"] = ImageTk.PhotoImage(image.resize((64, 64), Image.LANCZOS) if image.size != (64, 64) else image)
        self.dessiner()


# ================================================================== l'onglet
class OngletMonde3D:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.salle = self.ressource = None
        self.acteurs, self.decors = [], []
        self.orig_acteurs = []
        self.historique = []
        self.sale = False
        self.pret = False
        self._mails, self._plats, self._tex_pil, self._tailles = {}, {}, {}, {}
        self._cache_vtx = {}
        self.item_arme = None
        self._demandes = set()
        self._ignorer = False
        self.f = ttk.Frame(notebook)
        notebook.add(self.f, text="  🌍 Monde 3D  ")
        self.notebook = notebook
        self._construire()
        notebook.bind("<<NotebookTabChanged>>", self._onglet_change, add="+")

    # ---------------------------------------------------------------- interface
    def _construire(self):
        f = self.f
        haut = ttk.Frame(f, padding=(6, 4))
        haut.pack(fill="x")
        ttk.Label(haut, text="Lieu :").pack(side="left")
        self.var_scene = tk.StringVar()
        self.cb_scene = ttk.Combobox(haut, textvariable=self.var_scene, width=34)
        self.cb_scene.pack(side="left", padx=3)
        self.cb_scene.bind("<<ComboboxSelected>>", lambda e: self.choisir_scene())
        self.cb_scene.bind("<KeyRelease>", self._filtrer_scenes)
        ttk.Label(haut, text="Salle :").pack(side="left", padx=(8, 0))
        self.var_salle = tk.StringVar()
        self.cb_salle = ttk.Combobox(haut, textvariable=self.var_salle, width=4, state="readonly")
        self.cb_salle.pack(side="left", padx=3)
        self.cb_salle.bind("<<ComboboxSelected>>", lambda e: self.choisir_salle())
        ttk.Label(haut, text="Version :").pack(side="left", padx=(8, 0))
        self.var_couche = tk.StringVar()
        self.cb_couche = ttk.Combobox(haut, textvariable=self.var_couche, width=16, state="readonly")
        self.cb_couche.pack(side="left", padx=3)
        self.cb_couche.bind("<<ComboboxSelected>>", lambda e: self.choisir_couche())
        ttk.Button(haut, text="💾 Enregistrer", command=self.enregistrer).pack(side="left", padx=(14, 3))
        ttk.Button(haut, text="↩ Annuler (Ctrl+Z)", command=self.annuler).pack(side="left", padx=3)
        ttk.Button(haut, text="🧹 Annuler tout", command=self.annuler_tout).pack(side="left", padx=3)
        ttk.Button(haut, text="▶️ Tester ici", command=self.tester).pack(side="left", padx=3)

        corps = ttk.Frame(f)
        corps.pack(fill="both", expand=True)
        droite = ttk.Frame(corps, width=330, padding=(4, 0))
        droite.pack(side="right", fill="y")
        droite.pack_propagate(False)
        centre = ttk.Frame(corps)
        centre.pack(side="left", fill="both", expand=True)
        # barre d'options de la vue
        opt = ttk.Frame(centre, padding=(4, 2))
        opt.pack(fill="x")
        self.var_sol = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Coller au sol en déplaçant", variable=self.var_sol,
                        command=lambda: setattr(self.vue, "coller_au_sol", self.var_sol.get())).pack(side="left")
        ttk.Label(opt, text="  Grille :").pack(side="left")
        self.var_grille = tk.StringVar(value="Aucune")
        cb = ttk.Combobox(opt, textvariable=self.var_grille, values=["Aucune", "10", "20", "50", "100"], width=7,
                          state="readonly")
        cb.pack(side="left", padx=3)
        cb.bind("<<ComboboxSelected>>", lambda e: setattr(self.vue, "grille", int(self.var_grille.get())
                                                            if self.var_grille.get().isdigit() else 0))
        self.var_marq = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Voir les acteurs", variable=self.var_marq, command=self._marqueurs).pack(side="left", padx=8)
        ttk.Button(opt, text="🎯 Centrer (F)", command=self.centrer).pack(side="left")
        ttk.Button(opt, text="❓ Aide", command=self.aide).pack(side="right")
        try:
            from .vue3d import Vue3D
            self.vue = Vue3D(centre, self, width=700, height=560)
        except Exception as e:  # pas d'OpenGL : on le dit clairement
            self.vue = None
            ttk.Label(centre, wraplength=500, text=f"La vue 3D n'a pas pu démarrer : {e}\n\n"
                      "Installe les bibliothèques avec : .venv/bin/pip install PyOpenGL pyopengltk").pack(pady=40)
            return
        self.vue.pack(fill="both", expand=True)
        self.vue.acteurs, self.vue.decors = self.acteurs, self.decors
        self.lbl_aide = ttk.Label(centre, foreground="#555", padding=(4, 2), wraplength=700,
                                  text="Clic droit tenu + souris : regarder · Z Q S D (ou W A S D) : avancer · Maj : vite · "
                                       "molette : zoom · clic molette : tourner autour · clic gauche : choisir / déplacer")
        self.lbl_aide.pack(fill="x")
        # bibliothèque
        bib = ttk.LabelFrame(droite, text=" 📚 Bibliothèque ", padding=4)
        bib.pack(fill="both", expand=True)
        r1 = ttk.Frame(bib)
        r1.pack(fill="x")
        self.var_genre = tk.StringVar(value="Acteurs")
        ttk.Radiobutton(r1, text="🎭 Acteurs", value="Acteurs", variable=self.var_genre, command=self._genre).pack(side="left")
        ttk.Radiobutton(r1, text="🏠 Décors", value="Décors", variable=self.var_genre, command=self._genre).pack(side="left", padx=8)
        self.var_cat = tk.StringVar()
        self.cb_cat = ttk.Combobox(bib, textvariable=self.var_cat, state="readonly")
        self.cb_cat.pack(fill="x", pady=3)
        self.cb_cat.bind("<<ComboboxSelected>>", lambda e: self._remplir_galerie())
        self.var_rech = tk.StringVar()
        e = ttk.Entry(bib, textvariable=self.var_rech)
        e.pack(fill="x")
        e.bind("<KeyRelease>", lambda ev: self._remplir_galerie())
        ttk.Label(bib, text="🔎 tape pour chercher", foreground="#888").pack(anchor="w")
        self.galerie = Galerie(bib, self._choisir_item, self._placer_item, self._demander_vignette)
        self.galerie.pack(fill="both", expand=True)
        self.lbl_item = ttk.Label(bib, text="Clique un élément, puis clique dans la vue pour le poser.",
                                  wraplength=300, foreground="#555")
        self.lbl_item.pack(fill="x")
        rb = ttk.Frame(bib)
        rb.pack(fill="x")
        ttk.Button(rb, text="➕ Poser au centre", command=self.poser_centre).pack(side="left")
        self.var_solide = tk.BooleanVar(value=True)
        ttk.Checkbutton(rb, text="solide", variable=self.var_solide).pack(side="left", padx=6)
        ttk.Label(rb, text="échelle").pack(side="left")
        self.var_ech_def = tk.StringVar(value="1.0")
        ttk.Entry(rb, textvariable=self.var_ech_def, width=5).pack(side="left", padx=2)
        # propriétés
        pr = ttk.LabelFrame(droite, text=" ✏️ Ce qui est choisi ", padding=4)
        pr.pack(fill="x", pady=(4, 0))
        self.lbl_sel = ttk.Label(pr, text="Rien de choisi", font=("TkDefaultFont", 9, "bold"), wraplength=300)
        self.lbl_sel.pack(anchor="w")
        g = ttk.Frame(pr)
        g.pack(fill="x")
        self.vars = {k: tk.StringVar() for k in ("x", "y", "z", "rot", "ech", "params")}
        self.entrees = {}
        for i, (k, nom) in enumerate((("x", "X (est-ouest)"), ("y", "Y (hauteur)"), ("z", "Z (nord-sud)"),
                                       ("rot", "Rotation (°)"), ("ech", "Échelle"), ("params", "Réglage (hex)"))):
            ttk.Label(g, text=nom).grid(row=i, column=0, sticky="w")
            en = ttk.Entry(g, textvariable=self.vars[k], width=12)
            en.grid(row=i, column=1, sticky="w", padx=4, pady=1)
            en.bind("<Return>", lambda ev: self.appliquer_champs())
            en.bind("<FocusOut>", lambda ev: self.appliquer_champs())
            self.entrees[k] = en
        self.var_solide_sel = tk.BooleanVar()
        self.chk_solide = ttk.Checkbutton(g, text="Solide (on ne passe pas à travers)", variable=self.var_solide_sel,
                                          command=self.appliquer_champs)
        self.chk_solide.grid(row=6, column=0, columnspan=2, sticky="w")
        self.cadre_coffre = ttk.Frame(pr)
        ttk.Label(self.cadre_coffre, text="Contenu du coffre :").pack(anchor="w")
        self.var_contenu = tk.StringVar()
        self.cb_contenu = ttk.Combobox(self.cadre_coffre, textvariable=self.var_contenu, state="readonly", width=34)
        self.cb_contenu.pack(anchor="w")
        self.cb_contenu.bind("<<ComboboxSelected>>", lambda e: self._contenu_coffre())
        b = self.cadre_btn = ttk.Frame(pr)
        b.pack(fill="x", pady=3)
        ttk.Button(b, text="⬇ Au sol (G)", command=self.au_sol).pack(side="left")
        ttk.Button(b, text="📋 Dupliquer", command=self.dupliquer).pack(side="left", padx=3)
        ttk.Button(b, text="🗑 Supprimer", command=self.supprimer).pack(side="left")
        self.cacher_champs()

    def aide(self):
        messagebox.showinfo("Aide : Monde 3D", (
            "CAMÉRA\n• Clic droit tenu + souris : regarder\n• Z Q S D (ou W A S D) : avancer, E / C : monter / descendre\n"
            "• Maj : plus vite · molette : zoom (avec clic droit tenu : change la vitesse)\n"
            "• Clic molette + souris : tourner autour (Maj en plus : glisser) · F : centrer sur l'objet choisi\n\n"
            "OBJETS\n• Clic gauche : choisir ; glisser : déplacer sur le sol\n• Alt + glisser : monter / descendre\n"
            "• Flèches haut/bas : hauteur · flèches gauche/droite ou R + molette : tourner\n"
            "• G : poser au sol · Ctrl+D : dupliquer · Suppr : supprimer · Ctrl+Z : annuler\n\n"
            "BIBLIOTHÈQUE\n• Clique un élément puis clique dans la vue pour le poser (Échap pour arrêter)\n"
            "• Double-clic : le poser au centre de l'écran"))

    # ---------------------------------------------------------------- chargement
    def charger(self, projet):
        self.projet = projet
        self.pret = False
        self._mails, self._plats, self._tex_pil, self._tailles, self._cache_vtx = {}, {}, {}, {}, {}
        self.salle = self.ressource = None
        self.acteurs[:] = []
        self.decors[:] = []
        self.historique = []
        self.sale = False
        if self.vue and self.notebook.select() == str(self.f):
            self.after_show()

    def _onglet_change(self, e=None):
        if self.vue is None or self.projet is None:
            return
        if self.notebook.select() == str(self.f):
            self.after_show()

    def after_show(self):
        """quand l'onglet apparaît : première fois = on charge ; ensuite on relit les fichiers (l'onglet Scènes a pu changer)"""
        if not self.pret:
            self._preparer()
        elif not self.sale and self.ressource:
            if self.projet.archive_vue is not self._vue_vue:   # un lieu a changé (Blender, Scènes...) : tout relire
                self._rafraichir_lieux()
            else:
                self._relire()

    def _A(self):
        """archive du jeu + tes lieux (« Mes lieux »)"""
        return self.projet.archive_vue

    def _nom_scene(self, s):
        return scenes.nom_scene(s, lieux.noms_lieux(self.projet))

    def _rafraichir_lieux(self):
        self._vue_vue = self._A()
        self._scenes = scenes.scenes(self._vue_vue)
        self._noms_scenes = scenes.liste_scenes(self.projet, self._scenes)
        self.cb_scene["values"] = list(self._noms_scenes)
        for d in (self._plats, self._mails, self._tex_pil, self._tailles, self._cache_vtx):
            for k in [k for k in d if "sohmod_" in str(k)]:
                del d[k]
        if getattr(self, "scene", None) in self._scenes:
            salle = self.var_salle.get()
            self.var_scene.set(self._nom_scene(self.scene))
            self._salles = self._scenes[self.scene]
            self.cb_salle["values"] = [str(i) for i in range(len(self._salles))]
            self.cb_salle.current(int(salle) if salle.isdigit() and int(salle) < len(self._salles) else 0)
            self._choisir_salle()

    def _preparer(self):
        try:
            self.app.dire("Lecture des lieux du jeu…")
            self._vue_vue = self._A()
            self._scenes = scenes.scenes(self._vue_vue)
            self._noms_scenes = scenes.liste_scenes(self.projet, self._scenes)
            self.cb_scene["values"] = list(self._noms_scenes)
            self._infos_tex = self.projet.infos_textures
            self._sources = self.projet.conf.get("sources_soh") or str(Path("~/Documents/Zelda/soh").expanduser())
            self.num_acteurs = scenes.table_acteurs(self._sources)[0]
            self.id_de = {v: k for k, v in self.num_acteurs.items()}
            self.pret = True
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.app.dire(f"Monde 3D : {e}")
            return
        self._genre()
        defaut = "spot04" if "spot04" in self._scenes else next(iter(self._scenes))
        self.var_scene.set(self._nom_scene(defaut))
        self.choisir_scene()

    def _filtrer_scenes(self, e=None):
        q = self.var_scene.get().lower()
        tout = list(self._noms_scenes)
        self.cb_scene["values"] = [n for n in tout if q in n.lower()] or tout

    # ---------------------------------------------------------------- scène / salle / couche
    def _confirmer_changement(self):
        if not self.sale:
            return True
        r = messagebox.askyesnocancel("Changements non enregistrés", "Enregistrer tes changements de ce lieu avant de changer ?")
        if r is None:
            return False
        if r:
            self.enregistrer()
        return True

    def choisir_scene(self):
        nom = self.var_scene.get()
        if nom not in self._noms_scenes:
            return
        if not self._confirmer_changement():
            self.var_scene.set(self._nom_scene(self.scene)) if getattr(self, "scene", None) else None
            return
        self.sale = False
        self.scene = self._noms_scenes[nom]
        self._salles = self._scenes[self.scene]
        self.cb_salle["values"] = [str(i) for i in range(len(self._salles))]
        self.cb_salle.current(0)
        self._choisir_salle()

    def choisir_salle(self):
        if not self._confirmer_changement():
            return
        self.sale = False
        self._choisir_salle()

    def _choisir_salle(self):
        self.salle = self._salles[int(self.var_salle.get())]
        A = self._A()
        if scenes.lieu_de(self.salle):   # un lieu à toi n'a qu'une version
            self._couches = [("Une seule version (ton lieu)", self.salle)]
        else:
            self._couches = [c for c in scenes.couches(A, self.salle) if c[1] in A]
        self.cb_couche["values"] = [c[0] for c in self._couches]
        self.cb_couche.current(0)
        self._charger_couche(True)

    def choisir_couche(self):
        if not self._confirmer_changement():
            return
        self.sale = False
        self._charger_couche(False)

    def _charger_couche(self, nouvelle_salle):
        self.ressource = self._couches[self.cb_couche.current()][1]
        self.base = re.sub(r"Set_[0-9A-F]+$", "", self.ressource)
        self._relire()
        self.app.dire("Construction de la vue 3D…")
        self.app.update_idletasks()
        A = self._A()
        _, _, dls = scenes.contenu(A, self.ressource)
        M = self._modeles()
        plat = monde.Plat.depuis(M, dls, self._cache_vtx, tolerant=True)
        mail = monde.construire_maillage(plat, self.taille_tex)
        sol = self._charger_sol()
        self._dls_salle = dls
        # type de mesh (les fonds pré-calculés n'acceptent pas de décors)
        self.type_mesh = None
        for c in scenes.lire_commandes(A.lire(self.base)):
            if c["id"] == 0x0A:
                self.type_mesh = monde.lire_mesh(A.lire(self.base), c)[1]
        self.vue.charger_lieu(mail, sol if len(sol.t) else monde.Sol(plat.positions() if plat.tris else []))
        self._morceaux = None
        if self.var_genre.get() == "Décors":
            self._remplir_galerie()
        n_tris = len(plat.tris)
        avert = "  ⚠️ Cette salle est faite d'images de fond : pas de décors possibles ici." if self.type_mesh == 1 else ""
        self.app.dire(f"{len(self.acteurs)} acteurs, {len(self.decors)} décors, {n_tris} triangles.{avert}")
        self.choisir(None)

    def _modeles(self):
        if not hasattr(self, "_M") or self._M.A is not self._A():
            from .modeles import Modeles
            self._M = Modeles(self._A(), self._infos_tex)
        return self._M

    def _charger_sol(self):
        A = self._A()
        nom = monde._nom_collision(A, self.base)
        if nom and nom in A:
            try:
                return monde.Sol(monde.triangles_collision(monde.lire_collision(A.lire(nom))))
            except Exception:
                pass
        return monde.Sol([])

    def _relire(self):
        """relit acteurs.json et monde.json de ce lieu (ou les acteurs/décors d'origine)"""
        A = self._A()
        acteurs, _, _ = scenes.contenu(A, self.ressource)
        # ton lieu : les acteurs sont déjà dans la salle construite depuis lieux/<lieu>/export.json (source unique)
        modif = None if scenes.lieu_de(self.ressource) else scenes.acteurs_du_mod(
            scenes.dossier_couche(self.projet, self.ressource))
        self.orig_acteurs = [dict(a) for a in acteurs]
        self.acteurs[:] = [dict(a) for a in (modif if modif is not None else acteurs)]
        self.decors[:] = monde.lire_monde(self.projet, self.base)
        self.historique = []
        self.sale = False
        if self.vue:
            self.vue.liberer_cache()
            self.vue.sel = None
            self.vue.demander()
        self._maj_champs()

    # ---------------------------------------------------------------- textures
    def texture(self, nom):
        if nom not in self._tex_pil:
            try:
                if "@" in nom:  # texture à palette : la palette est celle chargée par la display list
                    tex, tlut = nom.split("@")
                    A = self._A()
                    fmt, w, h, brut = textures.lire_ressource(A.lire(tex))
                    pal = textures.lire_ressource(A.lire(tlut))[3]
                    self._tex_pil[nom] = textures.decoder(fmt, w, h, brut, pal).convert("RGBA")
                else:
                    self._tex_pil[nom] = self.app._decoder(nom)[3].convert("RGBA")
            except Exception:
                self._tex_pil[nom] = None
        return self._tex_pil[nom]

    def taille_tex(self, nom):
        if not nom:
            return 32, 32
        if nom not in self._tailles:
            self._tailles[nom] = monde.vraie_taille_texture(self._A(), nom)
        return self._tailles[nom]

    # ---------------------------------------------------------------- décors : maillages
    def _plat_decor(self, dl):
        if dl not in self._plats:
            self._plats[dl] = monde.Plat.depuis(self._modeles(), dl, self._cache_vtx, 1)
        return self._plats[dl]

    def maillage_cle(self, dl, comp):
        cle = (dl, comp)
        if cle not in self._mails:
            plat = self._plat_decor(dl)
            if not plat.ok:
                self._mails[cle] = None
            else:
                filtre = plat.composantes()[comp] if comp is not None and comp < len(plat.composantes()) else None
                self._mails[cle] = monde.construire_maillage(plat, self.taille_tex, filtre, plat.origine(filtre))
        return self._mails[cle]

    def maillage_decor(self, d):
        return self.maillage_cle(d["dl"], d.get("comp"))

    # ---------------------------------------------------------------- acteurs : apparence
    def couleur_acteur(self, a):
        nom = self.num_acteurs.get(a["id"], "")
        cat = next((c for n, an, p, c, e in ACTEURS if an == nom), None)
        if cat is None:
            cat = 4 if nom.startswith(("BOSS_",)) else 3 if nom.startswith(("EN_KO", "EN_MD", "EN_SA")) else 5
        h, r = TAILLES.get(nom, (40, 12))
        return COULEURS_CAT.get(cat, (0.6, 0.6, 0.65)), h, r

    def nom_acteur(self, a):
        return scenes.nom_acteur(self._sources, a["id"])

    # ---------------------------------------------------------------- historique
    def avant_modif(self):
        self.historique.append((copy.deepcopy(self.acteurs), copy.deepcopy(self.decors)))
        del self.historique[:-100]
        self.sale = True

    def annuler(self):
        if not self.historique:
            self.app.dire("Rien à annuler.")
            return
        a, d = self.historique.pop()
        self.acteurs[:] = a
        self.decors[:] = d
        sel = self.vue.sel
        if sel and (sel[1] >= len(self.acteurs if sel[0] == "a" else self.decors)):
            sel = None
        self.sale = True
        self.vue.liberer_cache()
        self.choisir(sel)
        self.app.dire("Annulé.")

    def modifie(self, kind):
        self.sale = True
        self._maj_champs()

    # ---------------------------------------------------------------- sélection / champs
    def selectionne(self, sel):
        self._maj_champs()

    def choisir(self, sel):
        self.vue.choisir(sel)

    def cacher_champs(self):
        self.lbl_sel.config(text="Rien de choisi (clique sur un objet dans la vue)")
        for e in self.entrees.values():
            e.state(["disabled"])
        self.chk_solide.state(["disabled"])
        self.cadre_coffre.pack_forget()
        for v in self.vars.values():
            v.set("")

    def _maj_champs(self):
        sel = self.vue.sel if self.vue else None
        o = self.vue._objet(sel) if sel else None
        if o is None:
            self.cacher_champs()
            return
        k = sel[0]
        for e in self.entrees.values():
            e.state(["!disabled"])
        self.vars["x"].set(str(round(o["x"])))
        self.vars["y"].set(str(round(o["y"])))
        self.vars["z"].set(str(round(o["z"])))
        if k == "a":
            self.lbl_sel.config(text=f"🎭 {self.nom_acteur(o)}")
            self.vars["rot"].set(str(round((o.get("ry", 0) & 0xFFFF) * 360 / 65536)))
            self.vars["ech"].set("—")
            self.entrees["ech"].state(["disabled"])
            self.vars["params"].set(f"0x{o['params']:04X}")
            self.chk_solide.state(["disabled"])
            nom = self.num_acteurs.get(o["id"], "")
            if nom == "EN_BOX":
                gi = scenes.objets_a_donner(self._sources)
                self.cb_contenu["values"] = [n for _, n in gi]
                item = (o["params"] >> 5) & 0x7F
                self.var_contenu.set(next((n for i, n in gi if i == item), f"[0x{item:02X}]"))
                self.cadre_coffre.pack(fill="x", before=self.cadre_btn)
            else:
                self.cadre_coffre.pack_forget()
        else:
            self.lbl_sel.config(text=f"🏠 {o.get('nom', o['dl'].split('/')[-1])}")
            self.vars["rot"].set(str(round(o.get("ry", 0))))
            self.vars["ech"].set(f"{o.get('echelle', 1.0):g}")
            self.vars["params"].set("—")
            self.entrees["params"].state(["disabled"])
            self.var_solide_sel.set(o.get("solide", True))
            self.chk_solide.state(["!disabled"])
            self.cadre_coffre.pack_forget()

    def appliquer_champs(self):
        if self._ignorer or not self.vue or not self.vue.sel:
            return
        o = self.vue._objet(self.vue.sel)
        if o is None:
            return
        k = self.vue.sel[0]
        try:
            nouv = {c: int(float(self.vars[c].get())) for c in ("x", "y", "z")}
            rot = float(self.vars["rot"].get())
            if k == "a":
                p = int(self.vars["params"].get(), 0) & 0xFFFF
                r = round(rot * 65536 / 360) & 0xFFFF
                nouv.update(ry=r - 0x10000 if r >= 0x8000 else r, params=p)
            else:
                ech = float(self.vars["ech"].get().replace(",", "."))
                if not 0.05 <= ech <= 50:
                    raise ValueError("l'échelle doit être entre 0,05 et 50")
                nouv.update(ry=round(((rot + 180) % 360) - 180), echelle=ech, solide=self.var_solide_sel.get())
        except ValueError as e:
            self.app.dire(f"Valeur invalide : {e}")
            return
        if all(o.get(c) == v for c, v in nouv.items()):
            return
        self.avant_modif()
        o.update(nouv)
        self.vue.demander()
        self._maj_champs()

    def _contenu_coffre(self):
        o = self.vue._objet(self.vue.sel) if self.vue.sel else None
        m = re.search(r"\[0x([0-9A-Fa-f]+)\]", self.var_contenu.get())
        if o is None or not m:
            return
        self.avant_modif()
        item = int(m.group(1), 16)
        o["params"] = (o["params"] & ~(0x7F << 5)) | (item << 5)
        self._maj_champs()

    def au_sol(self):
        if self.vue.sel:
            self.avant_modif()
            if not self.vue.poser_sur_sol(self.vue.sel):
                self.app.dire("Pas de sol trouvé sous cet objet.")
            self._maj_champs()
            self.vue.demander()

    def dupliquer(self):
        sel = self.vue.sel
        o = self.vue._objet(sel) if sel else None
        if o is None:
            return
        self.avant_modif()
        n = copy.deepcopy(o)
        n["x"] += 40
        n["z"] += 40
        if sel[0] == "d":
            n["id"] = uuid.uuid4().hex[:6]
        (self.acteurs if sel[0] == "a" else self.decors).append(n)
        self.choisir((sel[0], len(self.acteurs if sel[0] == "a" else self.decors) - 1))

    def supprimer(self):
        sel = self.vue.sel
        if not sel or self.vue._objet(sel) is None:
            return
        self.avant_modif()
        del (self.acteurs if sel[0] == "a" else self.decors)[sel[1]]
        self.vue.liberer_cache()
        self.choisir(None)

    def echap(self):
        if self.vue.mode_pose:
            self._armer(None)
        else:
            self.choisir(None)

    def centrer(self):
        o = self.vue._objet(self.vue.sel) if self.vue.sel else None
        if o:
            self.vue.aller_a((o["x"], o["y"], o["z"]), 500)
        elif self.vue.mail_lieu:
            self.vue.cadrer(self.vue.mail_lieu["mn"], self.vue.mail_lieu["mx"])

    def _marqueurs(self):
        self.vue.afficher_acteurs = self.var_marq.get()
        self.vue.demander()

    # ---------------------------------------------------------------- bibliothèque
    def _genre(self):
        if self.var_genre.get() == "Acteurs":
            self.cb_cat["values"] = CATEGORIES_ACTEURS
        else:
            self.cb_cat["values"] = ["⭐ Favoris", "🏞️ Morceaux de ce lieu", "📦 Tous les objets du jeu"]
        self.cb_cat.current(0)
        self._remplir_galerie()

    def _remplir_galerie(self):
        if not self.pret:
            return
        q = self.var_rech.get().lower().split()
        cat = self.cb_cat.current()
        items = []
        if self.var_genre.get() == "Acteurs":
            if cat < 5:
                for nom, an, p, c, em in ACTEURS:
                    if c == cat and an in self.id_de:
                        items.append({"genre": "a", "cle": ("a", nom), "nom": nom, "emoji": em, "couleur": COULEURS_CAT[c],
                                      "id": self.id_de[an], "params": p})
            else:
                for num, an in sorted(self.num_acteurs.items()):
                    fr = scenes.NOMS_FR.get(an)
                    items.append({"genre": "a", "cle": ("a", an), "nom": fr or an, "emoji": "⚙️", "couleur": COULEURS_CAT[5],
                                  "id": num, "params": 0, "tech": an})
        else:
            if cat == 0:
                for fv in FAVORIS:
                    it = self._item_decor(fv["dl"], fv.get("comp"), fv["nom"])
                    it["echelle"] = fv.get("echelle")
                    items.append(it)
            elif cat == 1:
                items = self._morceaux_du_lieu()
            else:
                try:
                    self.app.dire("Préparation de la liste des objets du jeu (la 1re fois seulement)…")
                    self.app.update_idletasks()
                    tous = monde.liste_decors(self.projet.archive)
                except Exception as e:
                    self.app.dire(f"Liste impossible : {e}")
                    tous = []
                from . import noms
                items = [self._item_decor(t["dl"], None,
                                          noms.nom_ressource(t["dl"]).rsplit(" (", 1)[0] if noms.a_un_nom(t["dl"]) else joli_nom(t["nom"]),
                                          extra=t["objet"] + " " + t["nom"]) for t in tous]
        if q:
            from . import noms
            items = [i for i in items if all(noms._sans_accents(w) in noms._sans_accents(
                (i["nom"] + " " + i.get("tech", "") + " " + i.get("extra", "")).lower()) for w in q)]
        self.galerie.remplir(items)

    def _item_decor(self, dl, comp, nom, extra=""):
        return {"genre": "d", "cle": ("d", dl, comp), "nom": nom, "dl": dl, "comp": comp, "extra": extra}

    def _morceaux_du_lieu(self):
        if getattr(self, "_morceaux", None) is None:
            res = []
            for dl in sorted(set(getattr(self, "_dls_salle", []))):
                plat = self._plat_decor(dl)
                if not plat.ok:
                    continue
                for i, c in enumerate(plat.composantes()):
                    if len(c) >= 12:
                        res.append((len(c), dl, i))
            res.sort(reverse=True)
            self._morceaux = [self._item_decor(dl, i, f"Morceau {n} ({t} triangles)", extra="lieu")
                              for n, (t, dl, i) in enumerate(res[:150], 1)]
        return self._morceaux

    def _demander_vignette(self, it):
        cle = it["cle"]
        if cle in self._demandes or it["genre"] != "d":
            return
        self._demandes.add(cle)
        fichier = CACHE_VIGNETTES / (hashlib.sha1(json.dumps([it["dl"], it["comp"]]).encode()).hexdigest() + ".png")
        if fichier.exists():
            try:
                im = Image.open(fichier)
                im.load()
                self.galerie.after(1, lambda: self.galerie.donner_photo(it, im))
                return
            except OSError:
                pass
        mail = self.maillage_cle(it["dl"], it["comp"])
        if mail is None or not mail["lots"]:
            im = Image.new("RGB", (64, 64), "#dee2e6")
            ImageDraw.Draw(im).text((18, 24), "?", fill="#868e96")
            self.galerie.after(1, lambda: self.galerie.donner_photo(it, im))
            return

        def fini(img):
            try:
                CACHE_VIGNETTES.mkdir(parents=True, exist_ok=True)
                img.save(fichier)
            except OSError:
                pass
            self.galerie.donner_photo(it, img)
        self.vue.demander_miniature(mail, 128, fini)

    def _echelle_conseillee(self, it):
        if it.get("echelle"):
            return it["echelle"]
        if it["extra"] == "lieu":
            return 1.0
        mail = self.maillage_cle(it["dl"], it["comp"])
        if not mail or not len(mail["lots"]):
            return 1.0
        m = float((mail["mx"] - mail["mn"]).max())
        if m <= 300:
            return 1.0
        return min((0.005, 0.01, 0.015, 0.02, 0.03, 0.05, 0.08, 0.1, 0.15, 0.2, 0.3, 0.5, 1.0), key=lambda e: abs(e * m - 150))

    def _choisir_item(self, it):
        self._armer(it)
        if it and it["genre"] == "d":
            self.var_ech_def.set(f"{self._echelle_conseillee(it):g}")

    def _armer(self, it):
        self.item_arme = it
        self.vue.mode_pose = it is not None
        if it is None:
            self.galerie.cle_choisie = None
            self.galerie.dessiner()
            self.lbl_item.config(text="Clique un élément, puis clique dans la vue pour le poser.")
            self.vue.config(cursor="")
        else:
            self.lbl_item.config(text=f"« {it['nom']} » : clique dans la vue pour le poser (Échap pour arrêter).")
            self.vue.config(cursor="crosshair")

    def _placer_item(self, it):
        self._armer(it)
        self.poser_centre()

    def poser_centre(self):
        if not self.item_arme:
            self.app.dire("Choisis d'abord un élément dans la bibliothèque.")
            return
        p = self.vue.centre_vue_sol()
        if p is None:
            self.app.dire("Rien à viser : approche la caméra du sol.")
            return
        self.poser(round(p[0]), round(p[1]), round(p[2]))

    def poser(self, x, y, z):
        it = self.item_arme
        if not it:
            return
        if it["genre"] == "a":
            self.avant_modif()
            self.acteurs.append({"id": it["id"], "x": x, "y": y, "z": z, "rx": 0, "ry": 0, "rz": 0, "params": it["params"]})
            self.vue.choisir(("a", len(self.acteurs) - 1))
        else:
            if self.type_mesh == 1:
                messagebox.showinfo("Pas de décors ici", "Cette salle est faite d'images de fond (comme le Bourg d'Hyrule) : "
                                    "on peut y déplacer des acteurs, mais pas y ajouter de décors.")
                return
            mail = self.maillage_cle(it["dl"], it["comp"])
            if mail is None:
                messagebox.showinfo("Décor impossible", "Cet élément ne peut pas être copié (il utilise des matrices ou "
                                    "des textures choisies pendant le jeu). Essaie-en un autre.")
                return
            try:
                ech = float(self.var_ech_def.get().replace(",", "."))
            except ValueError:
                ech = 1.0
            self.avant_modif()
            self.decors.append({"id": uuid.uuid4().hex[:6], "nom": it["nom"], "dl": it["dl"], "comp": it["comp"],
                                "x": x, "y": y, "z": z, "ry": 0, "echelle": ech, "solide": self.var_solide.get()})
            self.vue.choisir(("d", len(self.decors) - 1))
        self.sale = True
        self.vue.demander()
        self.app.dire(f"« {it['nom']} » posé. Clique ailleurs pour en poser un autre, Échap pour arrêter.")

    # ---------------------------------------------------------------- fichiers
    def enregistrer(self):
        if not self.ressource:
            return
        lieu = scenes.lieu_de(self.ressource)
        if lieu:   # ton lieu : acteurs dans lieux/<lieu>/export.json (source unique, Blender les relit), décors dans monde.json
            try:
                lieux.ecrire_acteurs(self.projet, lieu[0], lieu[1], [dict(a, nom=self.nom_acteur(a)) for a in self.acteurs])
            except ValueError as e:
                messagebox.showinfo("Lieu", str(e))
                return
            monde.ecrire_monde(self.projet, self.base, self.decors)
            self.sale = False
            self.app.dire(f"Enregistré : {len(self.acteurs)} acteurs, {len(self.decors)} décors. Si ce lieu est ouvert dans "
                          "Blender, ferme-le et rouvre-le pour retrouver les acteurs.")
            return
        d = scenes.dossier_couche(self.projet, self.ressource)
        egal = len(self.orig_acteurs) == len(self.acteurs) and all(
            all(round(a[k]) == round(b[k]) for k in ("id", "x", "y", "z", "rx", "ry", "rz", "params"))
            for a, b in zip(self.orig_acteurs, self.acteurs))
        if egal:
            f = d / "acteurs.json"
            if f.exists():
                f.unlink()
        else:
            d.mkdir(parents=True, exist_ok=True)
            (d / "couche.json").write_text(json.dumps({"ressource": self.ressource}))
            (d / "acteurs.json").write_text(json.dumps({"acteurs": self.acteurs}))
        monde.ecrire_monde(self.projet, self.base, self.decors)
        self.sale = False
        self.app.dire(f"Enregistré : {len(self.acteurs)} acteurs, {len(self.decors)} décors. "
                      "Va dans Jouer > Fabriquer (ou « Tester ici ») pour voir le résultat.")

    def annuler_tout(self):
        if not self.ressource:
            return
        if not messagebox.askyesno("Annuler tout", "Effacer TOUTES tes modifications de ce lieu (acteurs et décors) "
                                   "et remettre le lieu d'origine ?"):
            return
        d = scenes.dossier_couche(self.projet, self.ressource)
        for n in ("acteurs.json", "acteurs.blender.json"):
            if (d / n).exists() and not scenes.lieu_de(self.ressource):   # les acteurs d'un lieu à toi restent (export.json)
                (d / n).unlink()
        monde.ecrire_monde(self.projet, self.base, [])
        self._relire()
        self.vue.liberer_cache()
        self.app.dire("Lieu remis d'origine.")

    def tester(self):
        if not self.ressource:
            return
        self.enregistrer()
        sources = self._sources
        app = self.app
        if self.scene.startswith("sohmod_"):
            return self._tester_lieu()
        num = entree_de_scene(sources, self.scene)
        if num is None:
            messagebox.showinfo("Tester ici", "Je ne sais pas comment entrer dans ce lieu depuis le jeu. "
                                "Fabrique le mod (onglet Jouer) et rends-toi-y avec le menu Developer Tools de SoH.")
            return
        if not debug.module_present(self.projet):
            messagebox.showwarning("Tester ici", "Ton SoH n'a pas le module de lancement en debug de SohModder : le jeu va "
                                   "se lancer normalement, utilise le menu Developer Tools > Warp pour aller dans ce lieu.")
        age = app.var_age.get() if hasattr(app, "var_age") else "enfant"
        niveau = debug.NIVEAUX.index(app.var_niveau.get()) if hasattr(app, "var_niveau") else 1
        heure = int(app.var_heure.get()) if hasattr(app, "var_heure") else 12
        debug.preparer(self.projet.soh, num, age, niveau, heure, True)
        app.lancer(True, True, garder_debug=True)
        app.dire("Le mod est fabriqué et le jeu se lance dans ce lieu (détails dans l'onglet Jouer).")


    def _tester_lieu(self):
        """ton lieu : on vise l'entrée d'AIGUILLAGE du mod (lieux.preparer_test), pas une entrée d'origine du jeu"""
        sl = self.scene[len("sohmod_"):]
        app = self.app
        entrees = lieux.entrees_du_lieu(self.projet, sl)
        try:
            self.projet.ressources()   # écrit scripts/lieux_auto.cpp à jour
            num = lieux.preparer_test(self.projet, sl, entrees[0][0] if entrees else 0)
        except Exception as ex:
            app.dire(f"Impossible de préparer le test : {ex}")
            return
        if num is None:
            messagebox.showinfo("Tester ici", "Aucun casier d'aiguillage libre (les 8 sont pris par « Créer une scène »).")
            return
        from . import createur
        if createur.a_recompiler(self.projet):
            messagebox.showinfo("Il faut recompiler SoH", "Les lieux utilisent un petit morceau de C++ (scripts/lieux_auto.cpp) "
                                "qui n'est pas encore dans ton SoH. Va dans l'onglet 📜 Scripts, clique sur « Compiler », "
                                "puis reviens tester.")
        age = app.var_age.get() if hasattr(app, "var_age") else "enfant"
        niveau = debug.NIVEAUX.index(app.var_niveau.get()) if hasattr(app, "var_niveau") else 1
        heure = int(app.var_heure.get()) if hasattr(app, "var_heure") else 12
        debug.preparer(self.projet.soh, num, age, niveau, heure, True,
                       extra={"lieu": sl, "depart": entrees[0][0] if entrees else 0})
        app.lancer(True, True, garder_debug=True)
        app.dire("Le mod est fabriqué et le jeu se lance dans ton lieu (détails dans l'onglet Jouer).")


def creer(app, notebook):
    return OngletMonde3D(app, notebook)
