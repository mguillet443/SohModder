"""Outil « 🔍 Revue du jeu » : tous les lieux du jeu et ce que ton mod y change."""
import threading
import tkinter as tk
from tkinter import ttk

from . import revue


def creer(app, notebook):
    return OngletRevue(app, notebook)


COLS = (("nom", "Lieu", 330), ("salles", "Salles", 55), ("acteurs", "Acteurs (+/−)", 95), ("decors", "Décors", 60),
        ("geometrie", "Géométrie", 75), ("sorties", "Sorties", 60), ("textures", "Textures", 70), ("details", "Ce que le mod change", 500))


class OngletRevue:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.lignes = []
        self.par_iid = {}
        f = self.cadre = ttk.Frame(notebook, padding=8)
        notebook.add(f, text="  🔍 Revue du jeu  ")
        haut = ttk.Frame(f)
        haut.pack(fill="x")
        self.var_modif = tk.BooleanVar(value=True)
        ttk.Checkbutton(haut, text="Seulement les lieux modifiés", variable=self.var_modif, command=self.afficher).pack(side="left")
        self.var_q = tk.StringVar()
        e = ttk.Entry(haut, textvariable=self.var_q, width=24)
        e.pack(side="left", padx=8)
        e.bind("<KeyRelease>", lambda _e: self.afficher())
        ttk.Label(haut, text="🔎").pack(side="left")
        ttk.Button(haut, text="Actualiser", command=self.actualiser).pack(side="left", padx=8)
        ttk.Button(haut, text="Ouvrir dans Scènes", command=lambda: self.ouvrir("scenes")).pack(side="left")
        ttk.Button(haut, text="Ouvrir dans Monde 3D", command=lambda: self.ouvrir("monde3d")).pack(side="left", padx=4)
        self.etat = ttk.Label(haut, text="")
        self.etat.pack(side="left", padx=10)
        ttk.Label(f, text="Double-clic sur un lieu : l'ouvrir dans l'onglet Monde 3D (ou Mes lieux pour tes propres lieux).",
                  foreground="#555").pack(anchor="w", pady=2)
        cl = ttk.Frame(f)
        cl.pack(fill="both", expand=True)
        self.arbre = ttk.Treeview(cl, columns=[c[0] for c in COLS], show="headings", selectmode="browse")
        for c, t, w in COLS:
            self.arbre.heading(c, text=t)
            self.arbre.column(c, width=w, stretch=(c == "details"), anchor="w" if c in ("nom", "details") else "center")
        sb = ttk.Scrollbar(cl, command=self.arbre.yview)
        self.arbre.configure(yscrollcommand=sb.set)
        self.arbre.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.arbre.tag_configure("modif", background="#fff4d6")
        self.arbre.tag_configure("mien", background="#e3f2e1")
        self.arbre.bind("<Double-1>", lambda _e: self.ouvrir("auto"))

    def charger(self, projet):
        self.projet = projet
        self.lignes = []
        self.afficher()
        self.etat.config(text="Clique sur « Actualiser » pour lire le jeu et ton mod.")

    def actualiser(self):
        if not self.projet:
            return
        self.etat.config(text="Lecture du jeu…")
        projet = self.projet
        res = {}

        def travail():
            try:
                res["l"] = revue.tableau(projet)
            except BaseException as e:
                res["e"] = e

        t = threading.Thread(target=travail, daemon=True)
        t.start()

        def attendre():
            if t.is_alive():
                self.cadre.after(150, attendre)
                return
            if "e" in res:
                self.etat.config(text=f"Impossible : {res['e']}")
                return
            self.lignes = res["l"]
            self.afficher()
        attendre()

    def afficher(self):
        self.arbre.delete(*self.arbre.get_children())
        self.par_iid = {}
        q = self.var_q.get().strip().lower()
        n = 0
        for l in self.lignes:
            if self.var_modif.get() and not l["modifie"]:
                continue
            if q and q not in l["nom"].lower() and q not in l["scene"].lower():
                continue
            def v(x):
                return x or ""
            iid = self.arbre.insert("", "end", tags=("mien",) if l["mon_lieu"] else ("modif",) if l["modifie"] else (), values=(
                l["nom"], l["salles"], v(l["acteurs"]), v(l["decors"]), "✔" if l["geometrie"] else "", v(l["sorties"]),
                v(l["textures"]), " ; ".join(l["details"])))
            self.par_iid[iid] = l
            n += 1
        if self.lignes:
            self.etat.config(text=f"{n} lieu(x) affiché(s) sur {len(self.lignes)} ; {sum(1 for l in self.lignes if l['modifie'])} modifié(s)")

    def ouvrir(self, vers):
        sel = self.arbre.selection()
        l = self.par_iid.get(sel[0]) if sel else None
        if not l:
            return
        app = self.app
        if l["mon_lieu"] and vers == "auto":
            app._aller("Mes lieux")
            return
        if vers in ("auto", "monde3d"):
            m3d = dict(getattr(app, "_extra", [])).get("monde3d")
            if m3d and app._aller("Monde 3D"):
                try:
                    if l["nom"] in m3d._noms_scenes:
                        m3d.var_scene.set(l["nom"])
                        m3d.choisir_scene()
                    return
                except Exception:
                    return
        if app._aller("Scènes"):
            try:
                app.var_scene.set(l["nom"])
                app.choisir_scene()
            except Exception:
                pass
