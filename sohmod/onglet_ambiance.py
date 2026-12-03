"""Onglet « 🌅 Ciel et lumière » : changer l'éclairage, le brouillard, le ciel et l'heure d'un lieu."""
import copy
import tkinter as tk
from tkinter import colorchooser, messagebox, ttk

from . import ambiance as A
from . import scenes

TITRE = "  🌅 Ciel et lumière  "
INCHANGE = "(ciel du jeu, inchangé)"
CHAMPS = (("amb", "Lumière ambiante"), ("c1", "Soleil / lumière 1"), ("c2", "Lumière 2 (contre-jour)"),
          ("fog", "Brouillard"))


def hexa(c):
    return "#%02x%02x%02x" % tuple(A._c(x) for x in c)


def creer(app, notebook):
    return OngletAmbiance(app, notebook)


class OngletAmbiance:
    def __init__(self, app, notebook):
        self.app, self.projet = app, None
        self.noms, self.scene, self.orig, self.cfg = {}, None, None, None
        self.sauve = {}
        self._maj = False
        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text=TITRE)
        self.frame = f
        g = ttk.Frame(f)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="Chercher un lieu :").pack(anchor="w")
        self.v_q = tk.StringVar()
        e = ttk.Entry(g, textvariable=self.v_q, width=34)
        e.pack(fill="x")
        e.bind("<KeyRelease>", lambda _e: self.filtrer())
        self.v_modif = tk.BooleanVar()
        ttk.Checkbutton(g, text="seulement ceux que j'ai changés", variable=self.v_modif,
                        command=self.filtrer).pack(anchor="w")
        self.lb = tk.Listbox(g, width=36, height=28, activestyle="none", exportselection=False)
        self.lb.pack(fill="y", expand=True)
        self.lb.bind("<<ListboxSelect>>", lambda _e: self.choisir())

        d = ttk.Frame(f, padding=(10, 0))
        d.pack(side="left", fill="both", expand=True)
        self.lbl = ttk.Label(d, text="Choisis un lieu à gauche.", font=("", 11, "bold"))
        self.lbl.pack(anchor="w")
        self.cv = tk.Canvas(d, width=560, height=210, highlightthickness=1, highlightbackground="#888")
        self.cv.pack(anchor="w", pady=4)
        ttk.Label(d, text="(aperçu indicatif : le jeu peut rendre un peu différemment)",
                  foreground="#777").pack(anchor="w")

        p = ttk.LabelFrame(d, text=" Préréglages ", padding=4)
        p.pack(fill="x", pady=4)
        for i, nom in enumerate(A.PRESETS):
            ttk.Button(p, text=nom, command=lambda n=nom: self.preset(n)).grid(row=i // 3, column=i % 3, padx=2, pady=1, sticky="we")
        self.lbl_preset = ttk.Label(d, foreground="#555", wraplength=560)
        self.lbl_preset.pack(anchor="w")

        mid = ttk.Frame(d)
        mid.pack(fill="x", pady=4)
        m1 = ttk.LabelFrame(mid, text=" Lumières ", padding=4)
        m1.pack(side="left", fill="y")
        self.v_mode = tk.StringVar(value="look")
        ttk.Radiobutton(m1, text="Une ambiance pour toute la journée", value="look", variable=self.v_mode,
                        command=self.changer_mode).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Radiobutton(m1, text="Moment par moment (avancé)", value="moments", variable=self.v_mode,
                        command=self.changer_mode).grid(row=1, column=0, columnspan=3, sticky="w")
        self.boutons = {}
        for i, (cle, txt) in enumerate(CHAMPS):
            ttk.Label(m1, text=txt + " :").grid(row=2 + i, column=0, sticky="w")
            b = tk.Button(m1, width=8, command=lambda c=cle: self.couleur(c))
            b.grid(row=2 + i, column=1, padx=4, pady=1)
            self.boutons[cle] = b
        self.sc = {}
        for i, (cle, txt, a, b_) in enumerate((("mix", "Force de l'ambiance (%)", 0, 100),
                                               ("near", "Début du brouillard (petit = proche)", 0, 1000),
                                               ("far", "Fin du brouillard (petit = épais)", 0, 12800))):
            ttk.Label(m1, text=txt).grid(row=6 + i, column=0, sticky="w")
            s = tk.Scale(m1, from_=a, to=b_, orient="horizontal", length=200, command=lambda v, c=cle: self.curseur(c, v))
            s.grid(row=6 + i, column=1, columnspan=2)
            self.sc[cle] = s

        m2 = ttk.LabelFrame(mid, text=" Moments de la journée de ce lieu ", padding=4)
        m2.pack(side="left", fill="both", expand=True, padx=8)
        self.lb_m = tk.Listbox(m2, width=24, height=8, activestyle="none", exportselection=False)
        self.lb_m.pack(fill="both", expand=True)
        self.lb_m.bind("<<ListboxSelect>>", lambda _e: self.voir_moment())
        ttk.Label(m2, text="Le jeu passe d'un moment à l'autre\nselon l'heure (aube, jour, soir, nuit…).",
                  foreground="#555").pack(anchor="w")

        c = ttk.LabelFrame(d, text=" Ciel et heure ", padding=4)
        c.pack(fill="x", pady=4)
        ttk.Label(c, text="Ciel :").grid(row=0, column=0, sticky="w")
        self.v_ciel = tk.StringVar(value=INCHANGE)
        cb = ttk.Combobox(c, textvariable=self.v_ciel, state="readonly", width=38,
                          values=[INCHANGE] + [f"{v} [{k}]" for k, v in A.CIELS.items()])
        cb.grid(row=0, column=1, sticky="w")
        cb.bind("<<ComboboxSelected>>", lambda _e: self.maj_ciel())
        self.v_astres = tk.BooleanVar()
        ttk.Checkbutton(c, text="pas de soleil ni de lune", variable=self.v_astres, command=self.maj_ciel).grid(
            row=0, column=2, padx=8)
        self.v_fige = tk.BooleanVar()
        ttk.Checkbutton(c, text="Figer l'heure à", variable=self.v_fige, command=self.maj_ciel).grid(row=1, column=0, sticky="w")
        h = ttk.Frame(c)
        h.grid(row=1, column=1, sticky="w")
        self.v_h, self.v_min = tk.IntVar(value=18), tk.IntVar(value=0)
        for v, mx in ((self.v_h, 23), (self.v_min, 59)):
            sp = ttk.Spinbox(h, from_=0, to=mx, width=4, textvariable=v, command=self.maj_ciel)
            sp.pack(side="left")
            sp.bind("<KeyRelease>", lambda _e: self.maj_ciel())
            ttk.Label(h, text="h" if mx == 23 else "min").pack(side="left", padx=2)

        b = ttk.Frame(d)
        b.pack(anchor="w", pady=4)
        ttk.Button(b, text="✅ Garder cette ambiance dans mon mod", command=self.garder).pack(side="left")
        ttk.Button(b, text="↩️  Remettre l'éclairage du jeu", command=self.remettre).pack(side="left", padx=6)
        self.lbl_info = ttk.Label(d, foreground="#b05a00", wraplength=560)
        self.lbl_info.pack(anchor="w")

    # ------------------------------------------------------------------ données
    def charger(self, projet):
        self.projet = projet
        self.sauve = A.charger_ambiances(projet) if projet else {}
        self.noms = {}
        if projet:
            try:
                av = projet.archive_vue
                self.noms = scenes.liste_scenes(projet, scenes.scenes(av))
            except SystemExit:
                self.noms = {}
        self.filtrer()

    def filtrer(self):
        q = self.v_q.get().lower().strip()
        self.lb.delete(0, "end")
        self.aff = []
        for nom, sc in self.noms.items():
            if q and q not in nom.lower():
                continue
            if self.v_modif.get() and sc not in self.sauve:
                continue
            self.aff.append(sc)
            self.lb.insert("end", ("✅ " if sc in self.sauve else "") + nom)

    def choisir(self):
        sel = self.lb.curselection()
        if not sel or not self.projet:
            return
        self.scene = self.aff[sel[0]]
        self.lbl.config(text=self.lb.get(sel[0]).replace("✅ ", ""))
        self.orig = A.lire_scene(self.projet.archive_vue, self.scene)
        if not self.orig or not self.orig["regl"]:
            self.lbl_info.config(text="Ce lieu n'a pas d'éclairage modifiable.")
            self.cfg = None
            self.cv.delete("all")
            return
        self.lbl_info.config(text="")
        self.cfg = copy.deepcopy(self.sauve.get(self.scene)) or self.nouvelle_cfg()
        self._maj = True
        self.v_mode.set(self.cfg.get("mode", "look"))
        self.lb_m.delete(0, "end")
        for i, r in enumerate(self.orig["regl"]):
            self.lb_m.insert("end", f"Moment {i + 1}")
        self.lb_m.selection_set(min(1, len(self.orig["regl"]) - 1))
        c = self.cfg.get("ciel") or {}
        sk = c.get("skybox")
        self.v_ciel.set(INCHANGE if sk is None else f"{A.CIELS.get(sk, 'Ciel ' + str(sk))} [{sk}]")
        self.v_astres.set(bool(c.get("sans_astres")))
        h = self.cfg.get("heure")
        self.v_fige.set(bool(h))
        if h:
            self.v_h.set(h["h"])
            self.v_min.set(h.get("min", 0))
        self.lbl_preset.config(text=self.cfg.get("texte", ""))
        self._maj = False
        self.sync_editeur()
        self.dessiner()

    def nouvelle_cfg(self):
        r0 = self.orig["regl"]
        mid = r0[min(1, len(r0) - 1)]
        look = {k: list(mid[k]) for k in ("amb", "c1", "c2", "fog")}
        look.update(mix=0, near=mid["near"], far=mid["far"])
        return {"mode": "look", "look": look, "moments": copy.deepcopy(r0), "ciel": None, "heure": None, "preset": None}

    # ------------------------------------------------------------------ édition
    def cible(self):
        if self.v_mode.get() == "moments":
            i = (self.lb_m.curselection() or (0,))[0]
            return self.cfg["moments"][min(i, len(self.cfg["moments"]) - 1)]
        return self.cfg["look"]

    def sync_editeur(self):
        if not self.cfg:
            return
        t = self.cible()
        self._maj = True
        for cle in self.boutons:
            self.boutons[cle].config(bg=hexa(t[cle]), activebackground=hexa(t[cle]))
        look = self.v_mode.get() == "look"
        self.sc["mix"].config(state="normal" if look else "disabled")
        self.sc["mix"].set(t.get("mix", 100))
        self.sc["near"].set(t.get("near") if t.get("near") is not None else 990)
        self.sc["far"].set(t.get("far") if t.get("far") is not None else 5800)
        self._maj = False

    def changer_mode(self):
        if not self.cfg:
            return
        if self.v_mode.get() == "moments" and self.cfg.get("mode") != "moments":
            # on part de ce que donne l'ambiance actuelle : on peut ensuite affiner chaque moment
            self.cfg["moments"] = A.appliquer_look(self.orig["regl"], self.cfg["look"])
        self.cfg["mode"] = self.v_mode.get()
        self.sync_editeur()
        self.dessiner()

    def couleur(self, cle):
        if not self.cfg:
            return
        t = self.cible()
        _rgb, h = colorchooser.askcolor(color=hexa(t[cle]), title="Choisis une couleur")
        if not h:
            return
        t[cle] = [int(h[i:i + 2], 16) for i in (1, 3, 5)]
        if self.v_mode.get() == "look" and t.get("mix", 0) < 30:
            t["mix"] = 80
        self.cfg["preset"] = None
        self.sync_editeur()
        self.dessiner()

    def curseur(self, cle, v):
        if self._maj or not self.cfg:
            return
        t = self.cible()
        t[cle] = int(float(v))
        if cle != "mix" and self.v_mode.get() == "look" and t.get("mix", 0) < 30:
            t["mix"] = 80
            self.sync_editeur()
        self.cfg["preset"] = None
        self.dessiner()

    def preset(self, nom):
        if not self.cfg:
            messagebox.showinfo("Ciel et lumière", "Choisis d'abord un lieu à gauche.")
            return
        p = copy.deepcopy(A.PRESETS[nom])
        self.cfg["look"] = p["look"]
        self.cfg["mode"] = "look"
        self.cfg["ciel"], self.cfg["heure"] = p["ciel"], p["heure"]
        self.cfg["preset"], self.cfg["texte"] = nom, p["texte"]
        self.v_mode.set("look")
        self.lbl_preset.config(text=p["texte"])
        c = p["ciel"] or {}
        sk = c.get("skybox")
        self._maj = True
        self.v_ciel.set(INCHANGE if sk is None else f"{A.CIELS.get(sk, 'Ciel ' + str(sk))} [{sk}]")
        self.v_astres.set(bool(c.get("sans_astres")))
        h = p["heure"]
        self.v_fige.set(bool(h))
        if h:
            self.v_h.set(h["h"])
            self.v_min.set(h["min"])
        self._maj = False
        self.sync_editeur()
        self.dessiner()

    def maj_ciel(self):
        if self._maj or not self.cfg:
            return
        v = self.v_ciel.get()
        c = {}
        if v != INCHANGE:
            c["skybox"] = int(v.rsplit("[", 1)[1].rstrip("]"))
        if self.v_astres.get():
            c["sans_astres"] = True
        self.cfg["ciel"] = c or None
        try:
            self.cfg["heure"] = {"h": int(self.v_h.get()), "min": int(self.v_min.get())} if self.v_fige.get() else None
        except (tk.TclError, ValueError):
            pass
        self.cfg["preset"] = None

    def voir_moment(self):
        self.sync_editeur()
        self.dessiner()

    # ------------------------------------------------------------------ aperçu
    def reglage_apercu(self):
        i = (self.lb_m.curselection() or (0,))[0]
        if self.cfg.get("mode") == "moments" and self.v_mode.get() == "moments":
            mo = self.cfg["moments"]
            return mo[min(i, len(mo) - 1)]
        regl = A.appliquer_look(self.orig["regl"], self.cfg["look"])
        return regl[min(i, len(regl) - 1)]

    def dessiner(self):
        if not self.cfg or not self.orig:
            return
        cv = self.cv
        cv.delete("all")
        W, H = 560, 210
        r = self.reglage_apercu()
        haut, hor, soleil = A.couleurs_apercu(r)
        sans_ciel = (self.cfg.get("ciel") or {}).get("skybox") == 0
        hz = 130
        for y in range(hz):
            t = y / hz
            col = tuple(haut[i] * (1 - t) + hor[i] * t for i in range(3))
            if sans_ciel:
                col = tuple(hor[i] * 0.6 for i in range(3))
            cv.create_line(0, y, W, y, fill=hexa(col))
        if not (self.cfg.get("ciel") or {}).get("sans_astres") and not sans_ciel:
            cv.create_oval(420, 40, 470, 90, fill=hexa(soleil), outline="")
        # collines : de plus en plus de brouillard avec la distance
        near, far = r["near"] / 1000.0, min(1.0, max(r["far"], 1) / 6400.0)
        far = max(far, near + 0.05)
        sol = tuple(r["amb"][i] * 0.45 + r["c1"][i] * 0.25 for i in range(3))
        import math
        for couche in range(5, -1, -1):
            d = couche / 5.0  # 0 = proche, 1 = loin
            t = min(1.0, max(0.0, d * (1.25 - near * 0.9) * (0.5 + far)))
            col = tuple(sol[i] * (1 - t) + r["fog"][i] * t for i in range(3))
            base = hz + 8 + (5 - couche) * 14 - 25
            pts = [0, H]
            for x in range(0, W + 20, 20):
                pts += [x, base + 18 * math.sin(x / 70.0 + couche * 1.7) + 10 * math.sin(x / 31.0 + couche)]
            pts += [W, H]
            cv.create_polygon(*pts, fill=hexa(col), outline="")
        cv.create_text(8, H - 10, anchor="w", fill="white",
                       text=f"Moment {(self.lb_m.curselection() or (0,))[0] + 1} sur {len(self.orig['regl'])}")

    # ------------------------------------------------------------------ enregistrer
    def garder(self):
        if not self.cfg or not self.scene:
            return
        self.maj_ciel()
        self.sauve[self.scene] = copy.deepcopy(self.cfg)
        A.enregistrer_ambiances(self.projet, self.sauve)
        self.filtrer()
        self.app.dire("Ambiance gardée. Fabrique le mod pour la voir en jeu.")

    def remettre(self):
        if self.scene in self.sauve:
            del self.sauve[self.scene]
            A.enregistrer_ambiances(self.projet, self.sauve)
        self.filtrer()
        if self.scene:
            self.choisir_scene(self.scene)

    def choisir_scene(self, sc):
        if sc in self.aff:
            i = self.aff.index(sc)
            self.lb.selection_clear(0, "end")
            self.lb.selection_set(i)
            self.choisir()
