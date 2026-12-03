"""Onglet « ⚙️ Réglages de SoH » : cases et curseurs en français lus/écrits dans shipofharkinian.json,
et réglages imposés par le mod (reglages_soh.json, appliqués à chaque « Fabriquer et jouer »)."""
import tkinter as tk
from tkinter import ttk

from . import reglages_soh as R


def creer(app, notebook):
    return OngletReglages(app, notebook)


class OngletReglages:
    def __init__(self, app, notebook):
        self.app, self.projet = app, None
        self.vars, self.imp = {}, {}
        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text="  ⚙️ Réglages de SoH  ")
        self.lbl = ttk.Label(f, wraplength=900, justify="left")
        self.lbl.pack(anchor="w")
        ttk.Label(f, text="Coche « 📌 imposer » pour que le réglage soit appliqué à tous ceux qui fabriquent ce mod.",
                  foreground="#555").pack(anchor="w", pady=(0, 4))
        cv = tk.Canvas(f, highlightthickness=0)
        sb = ttk.Scrollbar(f, command=cv.yview)
        cv.config(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        self.corps = ttk.Frame(cv)
        fen = cv.create_window((0, 0), window=self.corps, anchor="nw")
        cv.bind("<Configure>", lambda e: cv.itemconfigure(fen, width=e.width))
        self.corps.bind("<Configure>", lambda _e: cv.config(scrollregion=cv.bbox("all")))
        for titre, lst in R.CATALOGUE:
            lf = ttk.LabelFrame(self.corps, text=titre, padding=6)
            lf.pack(fill="x", padx=4, pady=4)
            for cvar, lib, typ, defaut, extra, aide in lst:
                self._ligne(lf, cvar, lib, typ, defaut, extra, aide)
        b = ttk.Frame(self.corps)
        b.pack(fill="x", pady=6)
        ttk.Button(b, text="💾 Enregistrer dans SoH", command=self.enregistrer).pack(side="left", padx=4)
        ttk.Button(b, text="📌 Enregistrer les réglages imposés par le mod", command=self.enregistrer_mod).pack(side="left", padx=4)
        ttk.Button(b, text="🔄 Relire", command=self.relire).pack(side="left", padx=4)

    def _ligne(self, parent, cvar, lib, typ, defaut, extra, aide):
        r = ttk.Frame(parent)
        r.pack(fill="x", pady=1)
        if typ == "case":
            v = tk.IntVar(value=defaut)
            ttk.Checkbutton(r, text=lib, variable=v).pack(side="left")
        elif typ == "curseur":
            v = tk.DoubleVar(value=defaut)
            ttk.Label(r, text=lib, width=48).pack(side="left")
            mn, mx, pas = extra
            ttk.Scale(r, from_=mn, to=mx, variable=v, length=220).pack(side="left")
            e = ttk.Spinbox(r, from_=mn, to=mx, increment=pas, textvariable=v, width=7)
            e.pack(side="left", padx=4)
        else:
            v = tk.StringVar()
            ttk.Label(r, text=lib, width=48).pack(side="left")
            cb = ttk.Combobox(r, state="readonly", width=16, textvariable=v, values=[t for _k, t in extra])
            cb.pack(side="left")
        if aide:
            ttk.Label(r, text=aide, foreground="#777").pack(side="left", padx=6)
        imp = tk.IntVar()
        ttk.Checkbutton(r, text="📌 imposer", variable=imp).pack(side="right")
        self.vars[cvar] = (v, typ, defaut, extra)
        self.imp[cvar] = imp

    def _valeur(self, cvar):
        v, typ, defaut, extra = self.vars[cvar]
        if typ == "case":
            return int(v.get())
        if typ == "choix":
            return next((k for k, t in extra if t == v.get()), defaut)
        try:
            return R._nombre(round(float(v.get()), 3), defaut)
        except (tk.TclError, ValueError):
            return defaut

    def _poser(self, cvar, val):
        v, typ, defaut, extra = self.vars[cvar]
        if typ == "choix":
            v.set(next((t for k, t in extra if k == val), extra[0][1]))
        else:
            try:
                v.set(val)
            except tk.TclError:
                v.set(defaut)

    def charger(self, projet):
        self.projet = projet
        self.relire()

    def relire(self):
        if not self.projet:
            return
        f = R.chemin_json(self.projet.soh)
        mod = R.charger_reglages_mod(self.projet)
        donnees = R.lire(f) if f.exists() else {}
        for c, (v, typ, defaut, extra) in self.vars.items():
            val = R.get(donnees, c, None)
            if c in mod and val is None:
                val = mod[c]
            if val is None:
                val = 1 if c in R.CONSEILLES_PAR_DEFAUT and not mod and not f.exists() else defaut
            self._poser(c, val)
            self.imp[c].set(1 if c in mod else (1 if (not mod and c in R.CONSEILLES_PAR_DEFAUT) else 0))
        txt = f"Fichier : {f}" if f.exists() else f"{f} introuvable : lance SoH une fois."
        if R.soh_tourne():
            txt += "\n⚠️ SoH est ouvert : ferme-le avant d'enregistrer (il réécrit ce fichier en quittant)."
        self.lbl.config(text=txt)

    def enregistrer(self):
        f = R.chemin_json(self.projet.soh)
        if R.soh_tourne():
            self.app.notifier("Ferme SoH avant d'enregistrer ses réglages.", "erreur")
            return
        if not f.exists():
            self.app.notifier("shipofharkinian.json introuvable : lance SoH une fois.", "erreur")
            return
        d = R.lire(f)
        for c in self.vars:
            R.set_(d, c, self._valeur(c))
        R.ecrire(f, d)
        self.app.notifier("Réglages de SoH enregistrés (copie de secours faite).", "ok")

    def enregistrer_mod(self):
        d = {c: self._valeur(c) for c in self.vars if self.imp[c].get()}
        R.sauver_reglages_mod(self.projet, d)
        self.app.notifier(f"{len(d)} réglage(s) imposés par le mod (reglages_soh.json).", "ok")
