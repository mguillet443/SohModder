"""Onglet « 📜 Quêtes et cinématiques » : des événements (QUAND / SI / ALORS) et des cinématiques, sans écrire de code.

Trois pages : 📜 Quêtes (éditeur d'événements), 🎬 Cinématiques (plans de caméra, répliques, mouvements + aperçu 2D/3D),
🗺️ Journal (l'enchaînement des quêtes). Les données sont enregistrées dans quetes.json (voir quetes.py) et le C++
est généré dans scripts/quetes_auto.cpp.
"""
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from . import quetes as Q
from . import textes as T_

TITRE = "📜 Quêtes et cinématiques"
GENRES_LISTE = ("perso", "qui", "lieu", "entree", "gi", "objet", "musique", "son", "chant", "ennemi", "acteur")
NUMEROS = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"


def pastille(i):
    return NUMEROS[i] if i < len(NUMEROS) else f"{i + 1}."


def glisser_pour_ordonner(lb, deplacer):
    """Glisser-déposer dans une Listbox : deplacer(i, j) range l'élément i à la place j."""
    etat = {"i": None}

    def appui(e):
        etat["i"] = lb.nearest(e.y) if lb.size() else None

    def bouge(e):
        i = etat["i"]
        if i is None or not lb.size():
            return
        j = max(0, min(lb.size() - 1, lb.nearest(e.y)))
        if j != i:
            deplacer(i, j)
            etat["i"] = j

    lb.bind("<ButtonPress-1>", appui, add="+")
    lb.bind("<B1-Motion>", bouge, add="+")


# =================================================================== formulaire généré à partir d'un type
class Formulaire(ttk.Frame):
    """Un formulaire pour une condition, un déclencheur ou une étape : les champs viennent de quetes.py."""

    def __init__(self, parent, registre, type_, valeurs, ctx, donnees, carte=None, apres_changement=None):
        super().__init__(parent)
        self.registre, self.type_, self.ctx, self.d = registre, type_, ctx, donnees
        self.carte = carte
        self.apres = apres_changement or (lambda: None)
        self.lecteurs = {}
        self.ecrivains = {}
        self.apercu = None
        champs = Q.champs(registre, type_)
        for i, c in enumerate(champs):
            cle, genre, lib, defaut = c[:4]
            extra = c[4] if len(c) > 4 else None
            v = valeurs.get(cle, defaut) if valeurs else defaut
            ttk.Label(self, text=lib + " :", wraplength=190, justify="left").grid(row=i, column=0, sticky="nw", pady=3, padx=(0, 8))
            w = self._champ(genre, cle, v, extra)
            w.grid(row=i, column=1, sticky="w", pady=3)
        if not champs:
            ttk.Label(self, text="(rien à régler)", foreground="#666").grid(row=0, column=0)
        if type_ == "message":
            self.apercu = ttk.Label(self, foreground="#335", wraplength=420, justify="left")
            self.apercu.grid(row=len(champs), column=0, columnspan=2, sticky="w", pady=(6, 0))
            self._maj_apercu()

    # ---- fabrication des champs
    def _champ(self, genre, cle, v, extra):
        if genre == "ligne":
            var = tk.StringVar(value=str(v))
            e = ttk.Entry(self, textvariable=var, width=46)
            var.trace_add("write", lambda *_: self._change())
            self.lecteurs[cle] = var.get
            self.ecrivains[cle] = var.set
            return e
        if genre == "texte":
            t = tk.Text(self, width=48, height=6, wrap="word", font=("DejaVu Sans", 10))
            t.insert("1.0", str(v))
            t.bind("<KeyRelease>", lambda _e: self._change())
            self.lecteurs[cle] = lambda: t.get("1.0", "end").rstrip("\n")
            self.ecrivains[cle] = lambda x: (t.delete("1.0", "end"), t.insert("1.0", x))
            return t
        if genre in ("entier", "reel"):
            a, b = extra if extra else (-9999, 9999)
            var = tk.StringVar(value=str(v))
            if genre == "entier":
                s = ttk.Spinbox(self, from_=a, to=b, width=10, textvariable=var, command=self._change)
            else:
                s = ttk.Spinbox(self, from_=a, to=b, increment=0.5, width=10, textvariable=var, command=self._change)
            var.trace_add("write", lambda *_: self._change())

            def lire(var=var, genre=genre, v0=v):
                try:
                    return int(float(var.get())) if genre == "entier" else float(var.get().replace(",", "."))
                except ValueError:
                    return v0
            self.lecteurs[cle] = lire
            self.ecrivains[cle] = lambda x: var.set(str(x))
            return s
        if genre == "oui_non":
            var = tk.BooleanVar(value=bool(v))
            c = ttk.Checkbutton(self, variable=var, text="oui", command=self._change)
            self.lecteurs[cle] = var.get
            self.ecrivains[cle] = var.set
            return c
        if genre == "pos":
            cadre = ttk.Frame(self)
            vs = []
            try:
                vals = [float(x) for x in v]
            except (TypeError, ValueError):
                vals = [0.0, 0.0, 0.0]
            for k, nom in enumerate("xyz"):
                ttk.Label(cadre, text=nom).pack(side="left")
                var = tk.StringVar(value=f"{vals[k]:g}")
                ttk.Spinbox(cadre, from_=-30000, to=30000, increment=10, width=7, textvariable=var).pack(side="left", padx=(1, 6))
                vs.append(var)

            def lire(vs=vs):
                out = []
                for x in vs:
                    try:
                        out.append(float(x.get().replace(",", ".")))
                    except ValueError:
                        out.append(0.0)
                return out
            self.lecteurs[cle] = lire
            self.ecrivains[cle] = lambda x, vs=vs: [vs[k].set(f"{x[k]:g}") for k in range(3)]
            if self.carte is not None:
                ttk.Button(cadre, text="📍 dernier clic de la carte",
                           command=lambda vs=vs: self._depuis_carte(vs, cle)).pack(side="left")
            return cadre
        # listes de choix
        return self._combo(genre, cle, v, extra)

    def _depuis_carte(self, vs, cle):
        p = self.carte()
        if not p:
            messagebox.showinfo("Carte", "Clique d'abord sur la carte (onglet Cinématiques), puis reviens ici.", parent=self)
            return
        x, y, z = p
        vs[0].set(f"{x:g}")
        vs[2].set(f"{z:g}")
        if "vise" in cle:
            vs[1].set(f"{y + 50:g}")
        elif cle.startswith("pos") and self.type_ == "camera":
            vs[1].set(f"{y + 120:g}")
        else:
            vs[1].set(f"{y:g}")

    def _combo(self, genre, cle, v, extra):
        if genre == "drapeau":
            paires = [(n, n) for n in self.ctx.flags(self.d)]
            libre = True
        elif genre == "cinematique":
            paires = [(c["nom"], c["nom"]) for c in self.d["cinematiques"]]
            libre = False
        else:
            paires = self.ctx.liste(genre, extra)
            libre = genre in ("acteur",)
        labels = [str(n) for _, n in paires]
        valeur_de = {str(n): val for val, n in paires}
        courant = next((str(n) for val, n in paires if val == v or str(val) == str(v)), str(v) if v != "" else "")
        var = tk.StringVar(value=courant)
        cb = ttk.Combobox(self, textvariable=var, values=labels, width=46, state="readonly" if genre in ("choix", "cinematique") else "normal")

        def filtre(_e=None):
            t = var.get().lower()
            cb["values"] = [x for x in labels if t in x.lower()] if t else labels
        if genre not in ("choix", "cinematique"):
            cb.bind("<KeyRelease>", lambda e: (filtre(), None) if e.keysym not in ("Up", "Down", "Return") else None)

        def lire():
            t = var.get()
            if t in valeur_de:
                return valeur_de[t]
            cands = [x for x in labels if t.lower() in x.lower()]
            if len(cands) == 1 and t:
                return valeur_de[cands[0]]
            if genre == "drapeau":
                return Q.normaliser_nom(t) if t.strip() else ""
            if libre:
                return t.strip()
            return v if not t else (valeur_de[cands[0]] if cands else v)
        self.lecteurs[cle] = lire
        self.ecrivains[cle] = lambda x: var.set(next((str(n) for val, n in paires if val == x), str(x)))

        def choisi(_e=None):
            if genre == "acteur":
                for n, const, params in Q.ACTEURS:
                    if const == lire() and "params" in self.ecrivains:
                        self.ecrivains["params"](params)
                        break
            self._change()
        cb.bind("<<ComboboxSelected>>", choisi)
        return cb

    # ---- lecture
    def _change(self):
        if self.apercu is not None:
            self._maj_apercu()
        self.apres()

    def _maj_apercu(self):
        e = self.lire()
        try:
            bulles = Q.apercu_message(e)
            self.apercu.config(foreground="#335", text="Aperçu : " + "  ▼  ".join(b.replace("\n", " / ") for b in bulles))
        except T_.ErreurTexte as ex:
            self.apercu.config(foreground="#a00", text=f"⚠️ {ex}")

    def lire(self):
        d = {"type": self.type_}
        for cle, f in self.lecteurs.items():
            d[cle] = f()
        return d


class Dialogue(tk.Toplevel):
    """Fenêtre « choisis un type puis règle-le » pour un déclencheur / une condition / une action."""

    def __init__(self, parent, titre, registre, valeur, ctx, donnees, carte=None, types=None):
        super().__init__(parent)
        self.title(titre)
        self.transient(parent.winfo_toplevel())
        self.registre, self.ctx, self.donnees, self.carte = registre, ctx, donnees, carte
        self.resultat = None
        types = types or list(registre)
        self.libelles = {registre[t][0]: t for t in types}
        top = ttk.Frame(self, padding=8)
        top.pack(fill="both", expand=True)
        ttk.Label(top, text="Quoi :").grid(row=0, column=0, sticky="w")
        self.var_type = tk.StringVar(value=registre[valeur["type"]][0] if valeur and valeur.get("type") in registre
                                     else registre[types[0]][0])
        cb = ttk.Combobox(top, textvariable=self.var_type, values=list(self.libelles), state="readonly", width=56)
        cb.grid(row=0, column=1, sticky="w", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda _e: self.reconstruire(None))
        self.cadre = ttk.Frame(top)
        self.cadre.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=8)
        bas = ttk.Frame(top)
        bas.grid(row=2, column=0, columnspan=2, sticky="e")
        ttk.Button(bas, text="Annuler", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(bas, text="✅ OK", command=self.valider).pack(side="right")
        self.form = None
        self.reconstruire(valeur)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())
        self.wait_visibility()
        self.wait_window()

    def reconstruire(self, valeur):
        for w in self.cadre.winfo_children():
            w.destroy()
        t = self.libelles[self.var_type.get()]
        if valeur and valeur.get("type") != t:
            valeur = None
        self.form = Formulaire(self.cadre, self.registre, t, valeur, self.ctx, self.donnees, self.carte)
        self.form.pack(anchor="w")

    def valider(self):
        self.resultat = self.form.lire()
        if self.resultat["type"] == "message":
            try:
                Q.apercu_message(self.resultat)
            except T_.ErreurTexte as e:
                messagebox.showwarning("Message", f"Ce texte est impossible dans le jeu :\n{e}", parent=self)
                return
        if self.resultat["type"] == "message" and self.form is not None:
            pass
        self.destroy()


def demander(parent, titre, registre, valeur, ctx, donnees, carte=None, types=None):
    dlg = Dialogue(parent, titre, registre, valeur, ctx, donnees, carte, types)
    return dlg.resultat


# =================================================================== la carte vue du dessus
class CarteLieu(ttk.Frame):
    """Carte du lieu vue du dessus (collision du sol) + trajet de la caméra. Clic = noter un point."""

    def __init__(self, parent, au_clic=None):
        super().__init__(parent)
        self.au_clic = au_clic
        self.canvas = tk.Canvas(self, bg="#20242a", width=560, height=440, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.tris = None
        self.sol = None
        self.vue = [0.0, 0.0, 0.2]       # centre x, centre z, pixels par unité
        self.plans = []
        self.temps = None
        self.dernier = None
        self._img = None
        self._photo = None
        self._pan = None
        self.canvas.bind("<Configure>", lambda _e: self.dessiner())
        self.canvas.bind("<ButtonPress-1>", self._clic)
        self.canvas.bind("<ButtonPress-3>", self._pan_debut)
        self.canvas.bind("<B3-Motion>", self._pan_bouge)
        self.canvas.bind("<ButtonPress-2>", self._pan_debut)
        self.canvas.bind("<B2-Motion>", self._pan_bouge)
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind(ev, self._molette)

    # ---- données
    def charger(self, tris):
        import numpy as np
        self.tris = np.asarray(tris, dtype=float).reshape(-1, 3, 3) if tris is not None else None
        self.sol = None
        if self.tris is not None and len(self.tris):
            from . import monde
            self.sol = monde.Sol(self.tris)
            mn, mx = self.tris.min((0, 1)), self.tris.max((0, 1))
            self.vue[0], self.vue[1] = float((mn[0] + mx[0]) / 2), float((mn[2] + mx[2]) / 2)
            w, h = max(self.canvas.winfo_width(), 400), max(self.canvas.winfo_height(), 300)
            self.vue[2] = 0.9 * min(w / max(mx[0] - mn[0], 1), h / max(mx[2] - mn[2], 1))
        self.dessiner()

    def definir_plans(self, plans, temps=None):
        self.plans, self.temps = plans, temps
        self.dessiner()

    # ---- conversions
    def vers_ecran(self, x, z):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        return (x - self.vue[0]) * self.vue[2] + w / 2, (z - self.vue[1]) * self.vue[2] + h / 2

    def vers_monde(self, px, py):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        return (px - w / 2) / self.vue[2] + self.vue[0], (py - h / 2) / self.vue[2] + self.vue[1]

    # ---- interaction
    def _clic(self, e):
        x, z = self.vers_monde(e.x, e.y)
        y = 0.0
        if self.sol is not None:
            h = self.sol.sol_sous(x, 5000, z, marge=0)
            y = float(h) if h is not None else 0.0
        self.dernier = (round(x), round(y), round(z))
        if self.au_clic:
            self.au_clic(self.dernier)
        self.dessiner()

    def _pan_debut(self, e):
        self._pan = (e.x, e.y, self.vue[0], self.vue[1])

    def _pan_bouge(self, e):
        if self._pan:
            px, py, cx, cz = self._pan
            self.vue[0] = cx - (e.x - px) / self.vue[2]
            self.vue[1] = cz - (e.y - py) / self.vue[2]
            self.dessiner()

    def _molette(self, e):
        f = 1.15 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else 1 / 1.15
        x, z = self.vers_monde(e.x, e.y)
        self.vue[2] = max(0.02, min(5.0, self.vue[2] * f))
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        self.vue[0] = x - (e.x - w / 2) / self.vue[2]
        self.vue[1] = z - (e.y - h / 2) / self.vue[2]
        self.dessiner()

    # ---- dessin
    def _fond(self, w, h):
        from PIL import Image, ImageDraw, ImageTk
        img = Image.new("RGB", (w, h), (32, 36, 42))
        if self.tris is not None and len(self.tris):
            dr = ImageDraw.Draw(img)
            t = self.tris
            ymin, ymax = float(t[:, :, 1].min()), float(t[:, :, 1].max())
            ordre = t[:, :, 1].mean(1).argsort()
            pas = max(1, len(ordre) // 8000)
            for i in ordre[::pas]:
                tr = t[i]
                n = (tr[1] - tr[0])
                n2 = (tr[2] - tr[0])
                ny = n[2] * n2[0] - n[0] * n2[2]            # pente : les murs (normale presque horizontale) en sombre
                aire = (n[1] * n2[2] - n[2] * n2[1]) ** 2 + (n[2] * n2[0] - n[0] * n2[2]) ** 2 + (n[0] * n2[1] - n[1] * n2[0]) ** 2
                plat = abs(ny) / (aire ** 0.5 + 1e-9)
                k = (tr[:, 1].mean() - ymin) / max(ymax - ymin, 1)
                g = int(70 + 130 * k)
                couleur = (g // 2, g, g // 2) if plat > 0.6 else (g // 2, g // 2, g // 2 + 30)
                pts = [self.vers_ecran(p[0], p[2]) for p in tr]
                dr.polygon(pts, fill=couleur)
        self._photo = ImageTk.PhotoImage(img)

    def dessiner(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        if w < 20 or h < 20:
            return
        c.delete("all")
        try:
            self._fond(w, h)
            c.create_image(0, 0, image=self._photo, anchor="nw")
        except Exception as e:  # PIL absent...
            c.create_text(10, 10, anchor="nw", fill="#ccc", text=f"(carte indisponible : {e})")
        if self.tris is None or not len(self.tris):
            c.create_text(w / 2, h / 2, fill="#aab", text="Choisis un lieu pour voir sa carte\n(clic : noter un point, molette : zoom,\nclic droit tenu : déplacer)", justify="center")
        # axes
        ox, oz = self.vers_ecran(0, 0)
        c.create_line(ox - 6, oz, ox + 6, oz, fill="#778")
        c.create_line(ox, oz - 6, ox, oz + 6, fill="#778")
        for i, p in enumerate(self.plans):
            self._plan(i, p)
        if self.temps is not None and self.plans:
            r = Q.point_au_temps(self.plans, self.temps)
            if r:
                (px, py, pz), (vx, vy, vz) = r
                a, b = self.vers_ecran(px, pz)
                v1, v2 = self.vers_ecran(vx, vz)
                c.create_line(a, b, v1, v2, fill="#ffd34d", width=2, arrow="last")
                c.create_oval(a - 7, b - 7, a + 7, b + 7, outline="#ffd34d", width=2)
        if self.dernier:
            x, z = self.vers_ecran(self.dernier[0], self.dernier[2])
            c.create_oval(x - 4, z - 4, x + 4, z + 4, outline="#fff")
            c.create_text(x + 8, z - 8, anchor="sw", fill="#fff", text=f"x={self.dernier[0]}  z={self.dernier[2]}")

    def _plan(self, i, p):
        c = self.canvas
        a = self.vers_ecran(p["pos"][0], p["pos"][2])
        v = self.vers_ecran(p["vise"][0], p["vise"][2])
        a2 = self.vers_ecran(p["pos_fin"][0], p["pos_fin"][2])
        v2 = self.vers_ecran(p["vise_fin"][0], p["vise_fin"][2])
        glisse = p["pos"] != p["pos_fin"] or p["vise"] != p["vise_fin"]
        c.create_line(*a, *v, fill="#ff7b7b", dash=(3, 3))
        c.create_oval(v[0] - 3, v[1] - 3, v[0] + 3, v[1] + 3, fill="#ff7b7b", outline="")
        if glisse:
            c.create_line(*a, *a2, fill="#6db3ff", width=2, arrow="last")
            c.create_line(*a2, *v2, fill="#ff7b7b", dash=(3, 3))
            c.create_oval(v2[0] - 3, v2[1] - 3, v2[0] + 3, v2[1] + 3, fill="#ff7b7b", outline="")
        # petit triangle de caméra, tourné vers ce qu'elle regarde
        import math
        ang = math.atan2(v[1] - a[1], v[0] - a[0])
        pts = [(a[0] + 10 * math.cos(ang), a[1] + 10 * math.sin(ang)),
               (a[0] + 7 * math.cos(ang + 2.5), a[1] + 7 * math.sin(ang + 2.5)),
               (a[0] + 7 * math.cos(ang - 2.5), a[1] + 7 * math.sin(ang - 2.5))]
        c.create_polygon(*[q for pt in pts for q in pt], fill="#6db3ff", outline="#fff")
        c.create_text(a[0], a[1] - 12, text=str(i + 1), fill="#fff", font=("DejaVu Sans", 9, "bold"))


# =================================================================== l'onglet
class OngletQuetes:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.d = Q.vide()
        self.ctx = Q.Contexte(None)
        self._chargement = False
        self._compile = False
        self._gen_prevue = None
        self.q_cur = None           # index de la quête choisie
        self.e_cur = None           # index de l'événement choisi
        self.c_cur = None           # index de la cinématique choisie
        self.s_cur = None           # index de l'étape choisie
        self._lecture = None

        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text=TITRE)
        self.frame = f
        self.lbl_info = ttk.Label(f, wraplength=1100, justify="left", foreground="#444")
        self.lbl_info.pack(anchor="w", fill="x")
        self.sous = ttk.Notebook(f)
        self.sous.pack(fill="both", expand=True, pady=4)
        self.page_q = ttk.Frame(self.sous, padding=6)
        self.page_c = ttk.Frame(self.sous, padding=6)
        self.page_j = ttk.Frame(self.sous, padding=6)
        self.sous.add(self.page_q, text="  📜 Quêtes  ")
        self.sous.add(self.page_c, text="  🎬 Cinématiques  ")
        self.sous.add(self.page_j, text="  🗺️ Journal des quêtes  ")
        self._page_quetes()
        self._page_cinematiques()
        self._page_journal()
        self.sous.bind("<<NotebookTabChanged>>", lambda _e: self._onglet_change())

        bas = ttk.Frame(f)
        bas.pack(fill="x")
        ttk.Button(bas, text="💾 Enregistrer", command=self.enregistrer).pack(side="left")
        ttk.Button(bas, text="⚙️ Générer le C++", command=self.generer).pack(side="left", padx=4)
        self.btn_compiler = ttk.Button(bas, text="🔨 Compiler SoH", command=self.compiler)
        self.btn_compiler.pack(side="left")
        self.lbl_etat = ttk.Label(bas, foreground="#555")
        self.lbl_etat.pack(side="left", padx=10)
        self.sortie = tk.Text(f, height=5, font=("DejaVu Sans Mono", 9), bg="#f4f4f4")
        self.sortie.pack(fill="x", pady=(4, 0))

    # ================================================================ chargement / enregistrement
    def charger(self, projet):
        self.projet = projet
        self._chargement = True
        self.ctx = Q.Contexte(projet)
        self.d = Q.charger(projet) if projet else Q.vide()
        self.q_cur = self.e_cur = self.c_cur = self.s_cur = None
        ok = bool(projet and projet.conf.get("sources_soh"))
        self.lbl_info.config(foreground="" if ok else "#a03000", text=(
            "Écris des événements : QUAND quelque chose arrive (on parle à un personnage, on ouvre un coffre, on entre dans un "
            "lieu...), SI des conditions sont vraies (drapeau, objet, rubis...), ALORS il se passe des choses (message, objet, "
            "cinématique...). Puis « Compiler SoH » (1 à 3 minutes)." if ok else
            "⚠️ Les quêtes ont besoin des sources de SoH (sources_soh dans sohmod.toml) pour proposer les lieux et les objets, "
            "et pour être compilées. Tu peux quand même préparer tes événements."))
        self._remplir_quetes()
        self._remplir_cines()
        self._chargement = False
        self.dessiner_journal()

    def dire(self, msg):
        if hasattr(self.app, "dire"):
            try:
                self.app.dire(msg)
            except Exception:
                pass
        self.lbl_etat.config(text=msg)

    def ecrire(self, ligne):
        def f():
            self.sortie.insert("end", ligne + "\n")
            self.sortie.see("end")
        self.frame.after(0, f)

    def modifie(self):
        """À appeler après chaque changement : enregistre le fichier et prévoit la génération du C++."""
        if self._chargement or not self.projet:
            return
        try:
            Q.enregistrer(self.projet, self.d)
        except OSError as e:
            self.dire(f"❌ Enregistrement impossible : {e}")
            return
        self.lbl_etat.config(text="💾 enregistré")
        if self._gen_prevue:
            self.frame.after_cancel(self._gen_prevue)
        self._gen_prevue = self.frame.after(1200, self._generer_silencieux)

    def enregistrer(self):
        self.modifie()
        self._generer_silencieux(vrai=True)

    def _generer_silencieux(self, vrai=False):
        self._gen_prevue = None
        if not self.projet:
            return
        try:
            ecrits, avert = Q.generer(self.projet, self.d)
        except SystemExit as e:
            self.dire(f"⚠️ {e}")
            return
        except Exception as e:
            self.dire(f"❌ Génération impossible : {e}")
            return
        self.lbl_etat.config(text="💾 enregistré · C++ à jour" + (f" · ⚠️ {len(avert)} avertissement(s)" if avert else ""))
        if vrai or avert:
            for a in avert:
                self.ecrire("⚠️ " + a)

    def generer(self):
        if not self.projet:
            return
        self.sortie.delete("1.0", "end")
        self.modifie()
        try:
            ecrits, avert = Q.generer(self.projet, self.d)
        except Exception as e:
            self.ecrire(f"❌ {e}")
            return
        for f in ecrits:
            self.ecrire(f"✅ {f.name}")
        for a in avert:
            self.ecrire("⚠️ " + a)
        if not ecrits:
            self.ecrire("Rien à générer : il n'y a aucune quête ni cinématique.")

    def compiler(self):
        projet = self.projet
        if not projet or self._compile:
            return
        if not projet.conf.get("sources_soh"):
            messagebox.showinfo("Compiler", "Il faut les sources de SoH (sources_soh dans sohmod.toml).")
            return
        self.generer()
        from . import scripts
        self._compile = True
        self.btn_compiler.state(["disabled"])

        def travail():
            try:
                scripts.compiler(projet, self.ecrire)
            except Exception as e:
                self.ecrire(f"❌ {e}")
            self._compile = False
            self.frame.after(0, lambda: self.btn_compiler.state(["!disabled"]))
        threading.Thread(target=travail, daemon=True).start()

    # ================================================================ page « Quêtes »
    def _page_quetes(self):
        p = self.page_q
        g = ttk.Frame(p)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="Mes quêtes :").pack(anchor="w")
        self.lb_q = tk.Listbox(g, width=22, height=14, activestyle="none", exportselection=False)
        self.lb_q.pack(fill="y", expand=True)
        self.lb_q.bind("<<ListboxSelect>>", lambda _e: self.choisir_quete())
        glisser_pour_ordonner(self.lb_q, self._deplacer_quete)
        b = ttk.Frame(g)
        b.pack(fill="x", pady=4)
        ttk.Button(b, text="➕", width=3, command=self.nouvelle_quete).pack(side="left")
        ttk.Button(b, text="✏️", width=3, command=self.renommer_quete).pack(side="left", padx=2)
        ttk.Button(b, text="🗑️", width=3, command=self.supprimer_quete).pack(side="left")
        ttk.Label(g, text="Description :").pack(anchor="w")
        self.v_desc = tk.StringVar()
        e = ttk.Entry(g, textvariable=self.v_desc, width=24)
        e.pack(fill="x")
        self.v_desc.trace_add("write", lambda *_: self._desc_change())

        m = ttk.Frame(p, padding=(8, 0))
        m.pack(side="left", fill="y")
        ttk.Label(m, text="Événements de la quête (glisse pour réordonner) :").pack(anchor="w")
        self.lb_e = tk.Listbox(m, width=40, height=14, activestyle="none", exportselection=False)
        self.lb_e.pack(fill="y", expand=True)
        self.lb_e.bind("<<ListboxSelect>>", lambda _e: self.choisir_evenement())
        glisser_pour_ordonner(self.lb_e, self._deplacer_evenement)
        b = ttk.Frame(m)
        b.pack(fill="x", pady=4)
        ttk.Button(b, text="➕ Événement", command=self.nouvel_evenement).pack(side="left")
        ttk.Button(b, text="⧉", width=3, command=self.dupliquer_evenement).pack(side="left", padx=2)
        ttk.Button(b, text="🗑️", width=3, command=self.supprimer_evenement).pack(side="left")
        ttk.Label(m, foreground="#555", wraplength=300, justify="left",
                  text="L'ordre compte : quand plusieurs événements ont le même QUAND, le premier dont les conditions "
                       "sont vraies se déclenche (et « arrête les suivants » si c'est coché).").pack(anchor="w", pady=4)

        self.ed = ttk.Frame(p, padding=(8, 0))
        self.ed.pack(side="left", fill="both", expand=True)
        ligne = ttk.Frame(self.ed)
        ligne.pack(fill="x")
        ttk.Label(ligne, text="Nom :").pack(side="left")
        self.v_ev_nom = tk.StringVar()
        ttk.Entry(ligne, textvariable=self.v_ev_nom, width=40).pack(side="left", padx=4)
        self.v_ev_nom.trace_add("write", lambda *_: self._ev_nom_change())

        cq = ttk.LabelFrame(self.ed, text=" QUAND ", padding=6)
        cq.pack(fill="x", pady=(6, 0))
        self.lbl_quand = ttk.Label(cq, wraplength=520, justify="left", font=("DejaVu Sans", 10, "bold"))
        self.lbl_quand.pack(side="left", fill="x", expand=True)
        ttk.Button(cq, text="Modifier…", command=self.modifier_quand).pack(side="right")
        r = ttk.Frame(cq)
        r.pack(side="bottom", fill="x")
        self.v_repeter = tk.StringVar(value="une_fois")
        ttk.Radiobutton(r, text="une seule fois", value="une_fois", variable=self.v_repeter,
                        command=self._repeter_change).pack(side="left")
        ttk.Radiobutton(r, text="à chaque fois", value="toujours", variable=self.v_repeter,
                        command=self._repeter_change).pack(side="left", padx=8)
        self.v_arreter = tk.BooleanVar(value=True)
        ttk.Checkbutton(r, text="arrêter les événements suivants", variable=self.v_arreter,
                        command=self._repeter_change).pack(side="left", padx=8)

        cs = ttk.LabelFrame(self.ed, text=" SI (toutes ces conditions doivent être vraies ; aucune = toujours) ", padding=6)
        cs.pack(fill="x", pady=6)
        self.lb_si = tk.Listbox(cs, height=4, activestyle="none", exportselection=False)
        self.lb_si.pack(side="left", fill="x", expand=True)
        self.lb_si.bind("<Double-Button-1>", lambda _e: self.modifier_si())
        bb = ttk.Frame(cs)
        bb.pack(side="left", padx=4)
        ttk.Button(bb, text="➕", width=3, command=self.ajouter_si).pack()
        ttk.Button(bb, text="✏️", width=3, command=self.modifier_si).pack(pady=2)
        ttk.Button(bb, text="🗑️", width=3, command=self.supprimer_si).pack()

        ca = ttk.LabelFrame(self.ed, text=" ALORS (dans l'ordre, l'un après l'autre) ", padding=6)
        ca.pack(fill="both", expand=True)
        self.lb_al = tk.Listbox(ca, height=8, activestyle="none", exportselection=False)
        self.lb_al.pack(side="left", fill="both", expand=True)
        self.lb_al.bind("<Double-Button-1>", lambda _e: self.modifier_alors())
        glisser_pour_ordonner(self.lb_al, self._deplacer_alors)
        bb = ttk.Frame(ca)
        bb.pack(side="left", padx=4)
        ttk.Button(bb, text="➕", width=3, command=self.ajouter_alors).pack()
        ttk.Button(bb, text="✏️", width=3, command=self.modifier_alors).pack(pady=2)
        ttk.Button(bb, text="🗑️", width=3, command=self.supprimer_alors).pack()
        ttk.Button(bb, text="⬆", width=3, command=lambda: self._monter_alors(-1)).pack(pady=(8, 0))
        ttk.Button(bb, text="⬇", width=3, command=lambda: self._monter_alors(1)).pack()
        ttk.Label(self.ed, foreground="#555", wraplength=560, justify="left",
                  text="Un message tout en haut de ALORS remplace le dialogue quand le QUAND est « on parle à… ». "
                       "« Téléporter » doit être la dernière action.").pack(anchor="w", pady=(4, 0))

    # ---- quêtes
    def _remplir_quetes(self, choisir=None):
        self.lb_q.delete(0, "end")
        for q in self.d["quetes"]:
            self.lb_q.insert("end", "📜 " + q["nom"])
        if choisir is None and self.d["quetes"]:
            choisir = self.q_cur if self.q_cur is not None and self.q_cur < len(self.d["quetes"]) else 0
        self.q_cur = None
        if choisir is not None and self.d["quetes"]:
            self.lb_q.selection_set(choisir)
        self.choisir_quete()

    def quete(self):
        return self.d["quetes"][self.q_cur] if self.q_cur is not None and self.q_cur < len(self.d["quetes"]) else None

    def evenement(self):
        q = self.quete()
        if q is None or self.e_cur is None or self.e_cur >= len(q["evenements"]):
            return None
        return q["evenements"][self.e_cur]

    def choisir_quete(self):
        s = self.lb_q.curselection()
        self.q_cur = s[0] if s else None
        q = self.quete()
        self._chargement_local = True
        self.v_desc.set(q["description"] if q else "")
        self._chargement_local = False
        self._remplir_evenements()

    def _desc_change(self):
        q = self.quete()
        if q is not None and not getattr(self, "_chargement_local", False):
            q["description"] = self.v_desc.get()
            self.modifie()

    def nouvelle_quete(self):
        nom = simpledialog.askstring("Nouvelle quête", "Nom de la quête :", parent=self.frame)
        if nom and nom.strip():
            self.d["quetes"].append(Q.nouvelle_quete(nom.strip()))
            self.q_cur = len(self.d["quetes"]) - 1
            self._remplir_quetes(self.q_cur)
            self.modifie()
            self.dessiner_journal()

    def renommer_quete(self):
        q = self.quete()
        if q is None:
            return
        nom = simpledialog.askstring("Renommer", "Nouveau nom :", initialvalue=q["nom"], parent=self.frame)
        if nom and nom.strip():
            q["nom"] = nom.strip()
            self._remplir_quetes(self.q_cur)
            self.modifie()
            self.dessiner_journal()

    def supprimer_quete(self):
        q = self.quete()
        if q is None or not messagebox.askyesno("Supprimer", f"Supprimer la quête « {q['nom']} » et ses événements ?"):
            return
        del self.d["quetes"][self.q_cur]
        self.q_cur = None
        self._remplir_quetes()
        self.modifie()
        self.dessiner_journal()

    def _deplacer_quete(self, i, j):
        L = self.d["quetes"]
        L.insert(j, L.pop(i))
        self.q_cur = j
        self._remplir_quetes(j)
        self.modifie()

    # ---- événements
    def _remplir_evenements(self, choisir=None):
        self.lb_e.delete(0, "end")
        q = self.quete()
        if q:
            for i, ev in enumerate(q["evenements"]):
                self.lb_e.insert("end", f"{pastille(i)} {ev['nom']}")
            if choisir is None and q["evenements"]:
                choisir = self.e_cur if self.e_cur is not None and self.e_cur < len(q["evenements"]) else 0
        self.e_cur = None
        if choisir is not None and q and q["evenements"]:
            self.lb_e.selection_set(choisir)
        self.choisir_evenement()

    def choisir_evenement(self):
        s = self.lb_e.curselection()
        self.e_cur = s[0] if s else None
        ev = self.evenement()
        self._chargement_local = True
        for w in (self.v_ev_nom, ):
            w.set(ev["nom"] if ev else "")
        if ev:
            self.v_repeter.set(ev["repeter"])
            self.v_arreter.set(bool(ev.get("arreter")))
        self._chargement_local = False
        for w in self.ed.winfo_children():
            try:
                w.state(["!disabled"] if ev else ["disabled"])
            except (tk.TclError, AttributeError):
                pass
        self._remplir_ev_detail()

    def _remplir_ev_detail(self):
        ev = self.evenement()
        self.lbl_quand.config(text=Q.resume(Q.QUAND, ev["quand"], self.ctx) if ev else "(choisis ou crée un événement)")
        self.lb_si.delete(0, "end")
        self.lb_al.delete(0, "end")
        if ev:
            for c in ev["si"]:
                self.lb_si.insert("end", "SI  " + Q.resume(Q.SI, c, self.ctx))
            for i, a in enumerate(ev["alors"]):
                self.lb_al.insert("end", f"{i + 1}. " + Q.resume(Q.ALORS, a, self.ctx))

    def nouvel_evenement(self):
        q = self.quete()
        if q is None:
            messagebox.showinfo("Événement", "Crée d'abord une quête (➕ à gauche).")
            return
        ev = Q.nouvel_evenement(f"Événement {len(q['evenements']) + 1}")
        res = demander(self.frame, "QUAND ?", Q.QUAND, ev["quand"], self.ctx, self.d)
        if res is None:
            return
        ev["quand"] = res
        ev["repeter"] = "une_fois" if res["type"] in ("parler_perso", "parler_jeu", "entrer", "objet_recu") else "toujours"
        ev["arreter"] = res["type"] in ("parler_perso", "parler_jeu")
        q["evenements"].append(ev)
        self._remplir_evenements(len(q["evenements"]) - 1)
        self.modifie()
        self.dessiner_journal()

    def dupliquer_evenement(self):
        import copy
        ev, q = self.evenement(), self.quete()
        if ev is None:
            return
        c = copy.deepcopy(ev)
        c["id"] = Q.nouvel_id()
        c["nom"] += " (copie)"
        for a in c["alors"]:
            a.pop("id_msg", None)
        q["evenements"].insert(self.e_cur + 1, c)
        self._remplir_evenements(self.e_cur + 1)
        self.modifie()
        self.dessiner_journal()

    def supprimer_evenement(self):
        ev, q = self.evenement(), self.quete()
        if ev is None or not messagebox.askyesno("Supprimer", f"Supprimer l'événement « {ev['nom']} » ?"):
            return
        del q["evenements"][self.e_cur]
        self.e_cur = None
        self._remplir_evenements()
        self.modifie()
        self.dessiner_journal()

    def _deplacer_evenement(self, i, j):
        L = self.quete()["evenements"]
        L.insert(j, L.pop(i))
        self._remplir_evenements(j)
        self.modifie()
        self.dessiner_journal()

    def _ev_nom_change(self):
        ev = self.evenement()
        if ev is not None and not getattr(self, "_chargement_local", False):
            ev["nom"] = self.v_ev_nom.get()
            i = self.e_cur
            self.lb_e.delete(i)
            self.lb_e.insert(i, f"{pastille(i)} {ev['nom']}")
            self.lb_e.selection_set(i)
            self.modifie()

    def _repeter_change(self):
        ev = self.evenement()
        if ev is not None and not getattr(self, "_chargement_local", False):
            ev["repeter"] = self.v_repeter.get()
            ev["arreter"] = self.v_arreter.get()
            self.modifie()

    def modifier_quand(self):
        ev = self.evenement()
        if ev is None:
            return
        res = demander(self.frame, "QUAND ?", Q.QUAND, ev["quand"], self.ctx, self.d)
        if res is not None:
            ev["quand"] = res
            self._remplir_ev_detail()
            self.modifie()
            self.dessiner_journal()

    # ---- conditions et actions
    def ajouter_si(self):
        ev = self.evenement()
        if ev is None:
            return
        res = demander(self.frame, "Ajouter une condition", Q.SI, None, self.ctx, self.d)
        if res is not None:
            ev["si"].append(res)
            self._remplir_ev_detail()
            self.modifie()
            self.dessiner_journal()

    def modifier_si(self):
        ev, s = self.evenement(), self.lb_si.curselection()
        if ev is None or not s:
            return
        res = demander(self.frame, "Modifier la condition", Q.SI, ev["si"][s[0]], self.ctx, self.d)
        if res is not None:
            ev["si"][s[0]] = res
            self._remplir_ev_detail()
            self.modifie()
            self.dessiner_journal()

    def supprimer_si(self):
        ev, s = self.evenement(), self.lb_si.curselection()
        if ev is None or not s:
            return
        del ev["si"][s[0]]
        self._remplir_ev_detail()
        self.modifie()
        self.dessiner_journal()

    def ajouter_alors(self):
        ev = self.evenement()
        if ev is None:
            return
        res = demander(self.frame, "Ajouter une action", Q.POUR_EVENEMENT, None, self.ctx, self.d)
        if res is not None:
            ev["alors"].append(res)
            self._remplir_ev_detail()
            self.modifie()
            self.dessiner_journal()

    def modifier_alors(self):
        ev, s = self.evenement(), self.lb_al.curselection()
        if ev is None or not s:
            return
        res = demander(self.frame, "Modifier l'action", Q.POUR_EVENEMENT, ev["alors"][s[0]], self.ctx, self.d)
        if res is not None:
            if res["type"] == "message" and ev["alors"][s[0]].get("id_msg") and ev["alors"][s[0]]["type"] == "message":
                res["id_msg"] = ev["alors"][s[0]]["id_msg"]
            ev["alors"][s[0]] = res
            self._remplir_ev_detail()
            self.modifie()
            self.dessiner_journal()

    def supprimer_alors(self):
        ev, s = self.evenement(), self.lb_al.curselection()
        if ev is None or not s:
            return
        del ev["alors"][s[0]]
        self._remplir_ev_detail()
        self.modifie()
        self.dessiner_journal()

    def _deplacer_alors(self, i, j):
        ev = self.evenement()
        if ev is None:
            return
        ev["alors"].insert(j, ev["alors"].pop(i))
        self._remplir_ev_detail()
        self.lb_al.selection_set(j)
        self.modifie()

    def _monter_alors(self, sens):
        s = self.lb_al.curselection()
        ev = self.evenement()
        if ev is None or not s:
            return
        i, j = s[0], s[0] + sens
        if 0 <= j < len(ev["alors"]):
            self._deplacer_alors(i, j)

    # ================================================================ page « Cinématiques »
    def _page_cinematiques(self):
        p = self.page_c
        g = ttk.Frame(p)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="Mes cinématiques :").pack(anchor="w")
        self.lb_c = tk.Listbox(g, width=24, height=8, activestyle="none", exportselection=False)
        self.lb_c.pack(fill="x")
        self.lb_c.bind("<<ListboxSelect>>", lambda _e: self.choisir_cine())
        b = ttk.Frame(g)
        b.pack(fill="x", pady=4)
        ttk.Button(b, text="➕", width=3, command=self.nouvelle_cine).pack(side="left")
        ttk.Button(b, text="✏️", width=3, command=self.renommer_cine).pack(side="left", padx=2)
        ttk.Button(b, text="🗑️", width=3, command=self.supprimer_cine).pack(side="left")
        ttk.Label(g, text="Lieu (pour la carte) :").pack(anchor="w", pady=(8, 0))
        self.v_lieu_c = tk.StringVar()
        self.cb_lieu_c = ttk.Combobox(g, textvariable=self.v_lieu_c, width=26)
        self.cb_lieu_c.pack(fill="x")
        self.cb_lieu_c.bind("<<ComboboxSelected>>", lambda _e: self._lieu_cine_choisi())
        ttk.Label(g, foreground="#555", wraplength=200, justify="left",
                  text="Pour la lancer : dans un événement, ajoute l'action « 🎬 Lancer une cinématique ».\n\n"
                       "Pendant la cinématique Link ne bouge plus ; Start la passe.").pack(anchor="w", pady=8)

        m = ttk.Frame(p, padding=(8, 0))
        m.pack(side="left", fill="y")
        ttk.Label(m, text="Étapes (glisse pour réordonner) :").pack(anchor="w")
        self.lb_s = tk.Listbox(m, width=48, height=18, activestyle="none", exportselection=False)
        self.lb_s.pack(fill="y", expand=True)
        self.lb_s.bind("<<ListboxSelect>>", lambda _e: self.choisir_etape())
        self.lb_s.bind("<Double-Button-1>", lambda _e: self.modifier_etape())
        glisser_pour_ordonner(self.lb_s, self._deplacer_etape)
        b = ttk.Frame(m)
        b.pack(fill="x", pady=4)
        ttk.Button(b, text="➕ Étape", command=self.ajouter_etape).pack(side="left")
        ttk.Button(b, text="🎥 Plan", command=lambda: self.ajouter_etape("camera")).pack(side="left", padx=2)
        ttk.Button(b, text="✏️", width=3, command=self.modifier_etape).pack(side="left")
        ttk.Button(b, text="⧉", width=3, command=self.dupliquer_etape).pack(side="left", padx=2)
        ttk.Button(b, text="🗑️", width=3, command=self.supprimer_etape).pack(side="left")
        ttk.Button(b, text="⬆", width=3, command=lambda: self._monter_etape(-1)).pack(side="left", padx=(8, 0))
        ttk.Button(b, text="⬇", width=3, command=lambda: self._monter_etape(1)).pack(side="left")

        dr = ttk.Frame(p, padding=(8, 0))
        dr.pack(side="left", fill="both", expand=True)
        haut = ttk.Frame(dr)
        haut.pack(fill="x")
        ttk.Label(haut, text="Aperçu vu du dessus (bleu = caméra, rouge = ce qu'elle regarde) :").pack(side="left")
        ttk.Button(haut, text="🌍 Aperçu 3D", command=self.apercu_3d).pack(side="right")
        self.carte = CarteLieu(dr, au_clic=self._clic_carte)
        self.carte.pack(fill="both", expand=True)
        bas = ttk.Frame(dr)
        bas.pack(fill="x", pady=4)
        self.btn_lire = ttk.Button(bas, text="▶ Lire", width=8, command=self.lire_apercu)
        self.btn_lire.pack(side="left")
        self.v_temps = tk.DoubleVar(value=0)
        self.curseur = ttk.Scale(bas, from_=0, to=10, variable=self.v_temps, command=lambda _v: self._temps_change())
        self.curseur.pack(side="left", fill="x", expand=True, padx=6)
        self.lbl_temps = ttk.Label(bas, text="0,0 s", width=22)
        self.lbl_temps.pack(side="left")
        self.lbl_clic = ttk.Label(dr, foreground="#555",
                                  text="Clique sur la carte pour noter un point, puis dans une étape : « 📍 dernier clic de la carte ».")
        self.lbl_clic.pack(anchor="w")

    def cine(self):
        return self.d["cinematiques"][self.c_cur] if self.c_cur is not None and self.c_cur < len(self.d["cinematiques"]) else None

    def etape(self):
        c = self.cine()
        if c is None or self.s_cur is None or self.s_cur >= len(c["etapes"]):
            return None
        return c["etapes"][self.s_cur]

    def _remplir_cines(self, choisir=None):
        self.lb_c.delete(0, "end")
        for c in self.d["cinematiques"]:
            self.lb_c.insert("end", "🎬 " + c["nom"])
        paires = []
        try:
            paires = self.ctx.lieux()
        except Exception:
            pass
        self.cb_lieu_c["values"] = [n for _, n in paires]
        if choisir is None and self.d["cinematiques"]:
            choisir = self.c_cur if self.c_cur is not None and self.c_cur < len(self.d["cinematiques"]) else 0
        self.c_cur = None
        if choisir is not None and self.d["cinematiques"]:
            self.lb_c.selection_set(choisir)
        self.choisir_cine()

    def choisir_cine(self):
        s = self.lb_c.curselection()
        self.c_cur = s[0] if s else None
        c = self.cine()
        self._arreter_lecture()
        self._chargement_local = True
        self.v_lieu_c.set(self.ctx.libelle("lieu", c["lieu"]) if c and c.get("lieu") else "")
        self._chargement_local = False
        self._remplir_etapes()
        self._charger_carte()

    def _charger_carte(self):
        c = self.cine()
        tris = None
        if c and c.get("lieu") and self.projet:
            try:
                tris = Q.triangles_du_lieu(self.projet, c["lieu"], self.ctx)
            except SystemExit:
                tris = None
        self.carte.charger(tris)
        self._maj_plans()

    def _lieu_cine_choisi(self):
        c = self.cine()
        if c is None:
            return
        txt = self.v_lieu_c.get()
        for const, nom in self.ctx.lieux():
            if nom == txt:
                c["lieu"] = const
                break
        self.modifie()
        self._charger_carte()

    def nouvelle_cine(self):
        nom = simpledialog.askstring("Nouvelle cinématique", "Nom de la cinématique :", parent=self.frame)
        if nom and nom.strip():
            if any(c["nom"] == nom.strip() for c in self.d["cinematiques"]):
                messagebox.showinfo("Cinématique", "Une cinématique porte déjà ce nom.")
                return
            self.d["cinematiques"].append(Q.nouvelle_cinematique(nom.strip()))
            self._remplir_cines(len(self.d["cinematiques"]) - 1)
            self.modifie()
            self.dessiner_journal()

    def renommer_cine(self):
        c = self.cine()
        if c is None:
            return
        nom = simpledialog.askstring("Renommer", "Nouveau nom :", initialvalue=c["nom"], parent=self.frame)
        if nom and nom.strip() and nom.strip() != c["nom"]:
            ancien = c["nom"]
            c["nom"] = nom.strip()
            for q in self.d["quetes"]:   # les événements qui la lancent suivent
                for ev in q["evenements"]:
                    for a in ev["alors"]:
                        if a.get("type") == "cinematique" and a.get("cinematique") == ancien:
                            a["cinematique"] = c["nom"]
            self._remplir_cines(self.c_cur)
            self.modifie()
            self.dessiner_journal()

    def supprimer_cine(self):
        c = self.cine()
        if c is None or not messagebox.askyesno("Supprimer", f"Supprimer la cinématique « {c['nom']} » ?"):
            return
        del self.d["cinematiques"][self.c_cur]
        self.c_cur = None
        self._remplir_cines()
        self.modifie()
        self.dessiner_journal()

    # ---- étapes
    def _remplir_etapes(self, choisir=None):
        self.lb_s.delete(0, "end")
        c = self.cine()
        if c:
            for i, e in enumerate(c["etapes"]):
                self.lb_s.insert("end", f"{i + 1}. " + Q.resume(Q.ALORS, e, self.ctx))
            if choisir is None and c["etapes"]:
                choisir = self.s_cur if self.s_cur is not None and self.s_cur < len(c["etapes"]) else None
        self.s_cur = None
        if choisir is not None and c and choisir < len(c["etapes"]):
            self.lb_s.selection_set(choisir)
            self.s_cur = choisir
        self._maj_plans()

    def choisir_etape(self):
        s = self.lb_s.curselection()
        self.s_cur = s[0] if s else None
        self._maj_plans()

    def _clic_carte(self, p):
        self.lbl_clic.config(text=f"Dernier clic : x = {p[0]}, y (sol) = {p[1]}, z = {p[2]}  —  dans une étape : « 📍 dernier clic de la carte ».")

    def _dernier_clic(self):
        return self.carte.dernier

    def ajouter_etape(self, type_=None):
        c = self.cine()
        if c is None:
            messagebox.showinfo("Étape", "Crée d'abord une cinématique (➕ à gauche).")
            return
        val = Q.nouveau_dict(Q.POUR_CINEMATIQUE, type_) if type_ else None
        if val is not None and type_ == "camera" and self.carte.dernier:
            x, y, z = self.carte.dernier
            val["pos"] = [x, y + 120, z + 150]
            val["vise"] = [x, y + 50, z]
        res = demander(self.frame, "Ajouter une étape", Q.POUR_CINEMATIQUE, val, self.ctx, self.d, carte=self._dernier_clic)
        if res is not None:
            at = self.s_cur + 1 if self.s_cur is not None else len(c["etapes"])
            c["etapes"].insert(at, res)
            self._remplir_etapes(at)
            self.modifie()
            self.dessiner_journal()

    def modifier_etape(self):
        c, e = self.cine(), self.etape()
        if e is None:
            return
        res = demander(self.frame, "Modifier l'étape", Q.POUR_CINEMATIQUE, e, self.ctx, self.d, carte=self._dernier_clic)
        if res is not None:
            if e.get("id_msg") and res["type"] == "message":
                res["id_msg"] = e["id_msg"]
            c["etapes"][self.s_cur] = res
            self._remplir_etapes(self.s_cur)
            self.modifie()

    def dupliquer_etape(self):
        import copy
        c, e = self.cine(), self.etape()
        if e is None:
            return
        n = copy.deepcopy(e)
        n.pop("id_msg", None)
        c["etapes"].insert(self.s_cur + 1, n)
        self._remplir_etapes(self.s_cur + 1)
        self.modifie()

    def supprimer_etape(self):
        c, e = self.cine(), self.etape()
        if e is None:
            return
        del c["etapes"][self.s_cur]
        self._remplir_etapes(min(self.s_cur, len(c["etapes"]) - 1) if c["etapes"] else None)
        self.modifie()

    def _deplacer_etape(self, i, j):
        c = self.cine()
        if c is None:
            return
        c["etapes"].insert(j, c["etapes"].pop(i))
        self._remplir_etapes(j)
        self.modifie()

    def _monter_etape(self, sens):
        c = self.cine()
        if c is None or self.s_cur is None:
            return
        j = self.s_cur + sens
        if 0 <= j < len(c["etapes"]):
            self._deplacer_etape(self.s_cur, j)

    # ---- aperçu
    def _maj_plans(self):
        c = self.cine()
        plans = Q.trajectoire(c["etapes"]) if c else []
        self.plans = plans
        fin = plans[-1]["fin"] if plans else 0
        self.curseur.config(to=max(fin, 0.1))
        self.carte.definir_plans(plans, self.v_temps.get() if plans and self._lecture else None)
        self.lbl_temps.config(text=f"0,0 / {fin:.1f} s".replace(".", ","))

    def _temps_change(self):
        t = self.v_temps.get()
        fin = self.plans[-1]["fin"] if getattr(self, "plans", None) else 0
        self.lbl_temps.config(text=f"{t:.1f} / {fin:.1f} s".replace(".", ","))
        if getattr(self, "plans", None):
            self.carte.definir_plans(self.plans, t)

    def lire_apercu(self):
        if self._lecture:
            self._arreter_lecture()
            return
        if not getattr(self, "plans", None):
            return
        fin = self.plans[-1]["fin"]
        if self.v_temps.get() >= fin:
            self.v_temps.set(0)
        self.btn_lire.config(text="⏸ Pause")
        self._lecture = True

        def pas():
            if not self._lecture:
                return
            t = self.v_temps.get() + 0.05
            if t >= fin:
                self.v_temps.set(fin)
                self._temps_change()
                self._arreter_lecture()
                return
            self.v_temps.set(t)
            self._temps_change()
            self.frame.after(50, pas)
        pas()

    def _arreter_lecture(self):
        self._lecture = None
        try:
            self.btn_lire.config(text="▶ Lire")
        except tk.TclError:
            pass

    def apercu_3d(self):
        c = self.cine()
        if c is None or not getattr(self, "plans", None):
            messagebox.showinfo("Aperçu 3D", "Choisis une cinématique qui a au moins un plan de caméra.")
            return
        m3d = next((o for n, o in getattr(self.app, "_extra", []) if n == "monde3d"), None)
        try:
            from .vue3d import Vue3D
        except Exception as e:
            messagebox.showinfo("Aperçu 3D", f"La vue 3D n'est pas disponible ({e}).\nL'aperçu vu du dessus marche toujours.")
            return
        FenetreApercu3D(self.frame, Vue3D, m3d, self.projet, self.ctx, c, self.plans)

    # ================================================================ page « Journal »
    def _page_journal(self):
        p = self.page_j
        ttk.Label(p, foreground="#444", wraplength=1000, justify="left",
                  text="L'enchaînement de tes quêtes : chaque case est un événement ; une flèche va d'un événement qui met un "
                       "drapeau vers ceux qui en ont besoin. Clique sur une case pour l'éditer.").pack(anchor="w")
        cadre = ttk.Frame(p)
        cadre.pack(fill="both", expand=True, pady=4)
        self.cj = tk.Canvas(cadre, bg="#f7f7fa", highlightthickness=0)
        sy = ttk.Scrollbar(cadre, orient="vertical", command=self.cj.yview)
        sx = ttk.Scrollbar(cadre, orient="horizontal", command=self.cj.xview)
        self.cj.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        sy.pack(side="right", fill="y")
        sx.pack(side="bottom", fill="x")
        self.cj.pack(side="left", fill="both", expand=True)
        self._cases = {}
        self.cj.bind("<Button-1>", self._clic_journal)

    def _onglet_change(self):
        t = self.sous.index(self.sous.select())
        if t == 2:
            self.dessiner_journal()
        elif t == 1:
            self.carte.dessiner()

    def dessiner_journal(self):
        c = self.cj
        c.delete("all")
        self._cases = {}
        noeuds, fleches = Q.journal(self.d, self.ctx)
        if not noeuds:
            c.create_text(30, 30, anchor="nw", text="Aucun événement pour l'instant : crée une quête dans l'onglet 📜 Quêtes.",
                          fill="#666")
            return
        L, H, ecart_x, ecart_y, par_ligne = 230, 96, 60, 56, 4
        pos = {}
        y = 20
        for qi, q in enumerate(self.d["quetes"]):
            c.create_text(20, y, anchor="nw", text="📜 " + q["nom"], font=("DejaVu Sans", 12, "bold"), fill="#223")
            if q.get("description"):
                c.create_text(20 + 12 * len(q["nom"]) + 40, y + 3, anchor="nw", text=q["description"], fill="#666")
            y += 30
            idx = [i for i, n in enumerate(noeuds) if n["quete"] == qi]
            for k, i in enumerate(idx):
                col, lig = k % par_ligne, k // par_ligne
                pos[i] = (20 + col * (L + ecart_x), y + lig * (H + ecart_y))
            y += ((len(idx) - 1) // par_ligne + 1) * (H + ecart_y) + 10 if idx else 20
        # flèches d'abord (sous les cases)
        for a, b, nom in fleches:
            (xa, ya), (xb, yb) = pos[a], pos[b]
            x1, y1 = xa + L, ya + H / 2
            x2, y2 = xb, yb + H / 2
            if yb == ya and xb > xa:
                c.create_line(x1, y1, x2, y2, arrow="last", fill="#4a7fd0", width=2)
                c.create_text((x1 + x2) / 2, y1 - 10, text="🚩 " + nom, fill="#4a7fd0", font=("DejaVu Sans", 9))
            else:
                mx = max(x1, x2) + 25 + 12 * (a % 3)
                c.create_line(x1, y1, mx, y1, mx, y2 + 14 * (b % 3), x2, y2 + 14 * (b % 3), arrow="last", fill="#4a7fd0",
                              width=2, smooth=False)
                c.create_text(mx + 4, (y1 + y2) / 2, anchor="w", text="🚩 " + nom, fill="#4a7fd0", font=("DejaVu Sans", 9))
        for i, n in enumerate(noeuds):
            x, yy = pos[i]
            ev = n["evenement"]
            une = "1×" if ev["repeter"] == "une_fois" else "∞"
            rect = c.create_rectangle(x, yy, x + L, yy + H, fill="#ffffff", outline="#7a86a8", width=2)
            c.create_text(x + 8, yy + 6, anchor="nw", width=L - 16, font=("DejaVu Sans", 10, "bold"),
                          text=f"{pastille(n['num'])} {ev['nom']}  [{une}]", fill="#223")
            c.create_text(x + 8, yy + 28, anchor="nw", width=L - 16, fill="#355", text="QUAND " + n["quand"])
            si = [Q.resume(Q.SI, s, self.ctx) for s in ev["si"]]
            al = [Q.resume(Q.ALORS, a, self.ctx) for a in ev["alors"]]
            c.create_text(x + 8, yy + 52, anchor="nw", width=L - 16, fill="#665",
                          text=("SI " + " ET ".join(si)) if si else "SI toujours")
            c.create_text(x + 8, yy + 74, anchor="nw", width=L - 16, fill="#252",
                          text=f"ALORS {len(al)} action(s)" + (f", 🎬 {n['cines'][0]}" if n["cines"] else ""))
            self._cases[rect] = (n["quete"], n["num"])
        # table des drapeaux
        y += 10
        c.create_text(20, y, anchor="nw", text="🚩 Drapeaux (mémoire du jeu, partagée avec les personnages) :", font=("DejaVu Sans", 10, "bold"))
        y += 22
        met, demande = {}, {}
        for n in noeuds:
            for f in n["met"]:
                met.setdefault(f, []).append(n["evenement"]["nom"])
            for f in n["demande"] | n["interdit"]:
                demande.setdefault(f, []).append(n["evenement"]["nom"])
        for nom, num in sorted(self.d.get("drapeaux", {}).items(), key=lambda x: -x[1]):
            if nom.startswith("fait_"):
                continue
            c.create_text(30, y, anchor="nw", fill="#333",
                          text=f"n°{num}  « {nom} »   mis par : {', '.join(met.get(nom, ['—']))}   ·   utilisé par : {', '.join(demande.get(nom, ['—']))}")
            y += 18
        c.configure(scrollregion=(0, 0, 20 + par_ligne * (L + ecart_x), y + 30))

    def _clic_journal(self, e):
        x, y = self.cj.canvasx(e.x), self.cj.canvasy(e.y)
        for it in self.cj.find_overlapping(x, y, x, y):
            if it in self._cases:
                qi, ei = self._cases[it]
                self.sous.select(self.page_q)
                self.lb_q.selection_clear(0, "end")
                self.lb_q.selection_set(qi)
                self.choisir_quete()
                self.lb_e.selection_clear(0, "end")
                self.lb_e.selection_set(ei)
                self.choisir_evenement()
                return


# =================================================================== aperçu 3D (réutilise Vue3D sans la modifier)
class FenetreApercu3D(tk.Toplevel):
    """Le lieu en 3D avec la trajectoire de la caméra : des petites boîtes bleues (caméra), rouges (point visé)
    et jaunes (trajet), posées avec le même moteur que l'onglet Monde 3D (vue3d.Vue3D)."""

    def __init__(self, parent, Vue3D, m3d, projet, ctx, cine, plans):
        super().__init__(parent)
        self.title("🌍 Aperçu 3D de la cinématique « %s »" % cine["nom"])
        self.geometry("900x640")
        self.cine, self.plans = cine, plans
        self.acteurs = []
        self.decors = []
        self.vue = Vue3D(self, self, width=880, height=560)
        self.vue.pack(fill="both", expand=True)
        self.vue.acteurs, self.vue.decors = self.acteurs, self.decors
        ttk.Label(self, foreground="#555", wraplength=860,
                  text="Boîtes bleues = position de la caméra (numéro du plan dans l'ordre), rouges = ce qu'elle regarde, "
                       "jaunes = le trajet. Clic droit tenu + souris : regarder · Z Q S D : avancer · molette : zoom.").pack(anchor="w")
        self.var = tk.StringVar()
        lieu_ok = self._charger_lieu(m3d, projet, ctx, cine)
        self._poser()
        if not lieu_ok:
            ttk.Label(self, foreground="#a03000", text="(le décor du lieu n'a pas pu être chargé : seule la trajectoire est visible)").pack()
        self.vue.demander() if hasattr(self.vue, "demander") else None

    def _charger_lieu(self, m3d, projet, ctx, cine):
        if m3d is None or projet is None or not cine.get("lieu"):
            return False
        try:
            import re
            from . import createur, monde, scenes
            sc, _ = createur._scenes_sources(ctx.sources)
            dossier = {c: d for d, c in sc.items()}.get(cine["lieu"])
            A = projet.archive
            salles = scenes.scenes(A).get(dossier)
            salle = salles[0]
            ressource = scenes.couches(A, salle)[0][1]
            if not hasattr(m3d, "_cache_vtx") or not hasattr(m3d, "taille_tex"):
                return False
            _, _, dls = scenes.contenu(A, ressource)
            plat = monde.Plat.depuis(m3d._modeles(), dls, m3d._cache_vtx, tolerant=True)
            mail = monde.construire_maillage(plat, m3d.taille_tex)
            nom = monde._nom_collision(A, re.sub(r"Set_[0-9A-F]+$", "", ressource))
            sol = monde.Sol(monde.triangles_collision(monde.lire_collision(A.lire(nom)))) if nom and nom in A else monde.Sol([])
            self.vue.charger_lieu(mail, sol if len(sol.t) else monde.Sol(plat.positions() if plat.tris else []))
            return True
        except Exception:
            return False

    def _poser(self):
        ac = self.acteurs
        for i, p in enumerate(self.plans):
            ac.append({"id": 1, "params": i + 1, "x": p["pos"][0], "y": p["pos"][1], "z": p["pos"][2], "ry": 0})
            ac.append({"id": 2, "params": i + 1, "x": p["vise"][0], "y": p["vise"][1], "z": p["vise"][2], "ry": 0})
            if p["pos"] != p["pos_fin"] or p["vise"] != p["vise_fin"]:
                ac.append({"id": 1, "params": i + 1, "x": p["pos_fin"][0], "y": p["pos_fin"][1], "z": p["pos_fin"][2], "ry": 0})
                ac.append({"id": 2, "params": i + 1, "x": p["vise_fin"][0], "y": p["vise_fin"][1], "z": p["vise_fin"][2], "ry": 0})
            for k in range(1, 12):
                t = p["debut"] + (p["fin"] - p["debut"]) * k / 12
                r = Q.point_au_temps(self.plans, t)
                if r:
                    ac.append({"id": 3, "params": 0, "x": r[0][0], "y": r[0][1], "z": r[0][2], "ry": 0})
        if ac:
            xs = [a["x"] for a in ac]
            ys = [a["y"] for a in ac]
            zs = [a["z"] for a in ac]
            try:
                self.vue.cadrer(__import__("numpy").array([min(xs), min(ys), min(zs)]), __import__("numpy").array([max(xs), max(ys), max(zs)]))
            except Exception:
                pass

    # rappels attendus par Vue3D
    def couleur_acteur(self, a):
        if a["id"] == 1:
            return (0.3, 0.55, 1.0), 30, 18
        if a["id"] == 2:
            return (0.95, 0.25, 0.25), 20, 10
        return (0.95, 0.85, 0.2), 8, 5

    def maillage_decor(self, d):
        return None

    def texture(self, nom):
        return None

    def miniature_prete(self):
        pass


def creer(app, notebook):
    return OngletQuetes(app, notebook)
