"""Outil « 💾 Sauvegardes de test » : installer une partie toute prête dans un emplacement de SoH."""
import json
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from . import reglages_soh as R
from . import sauvegardes_test as S


def creer(app, notebook):
    return OngletSauvegardes(app, notebook)


class OngletSauvegardes:
    def __init__(self, app, notebook):
        self.app, self.projet = app, None
        f = ttk.Frame(notebook, padding=8)
        notebook.add(f, text="  💾 Sauvegardes de test  ")
        ttk.Label(f, wraplength=800, justify="left", text=(
            "Installe une partie toute prête dans un emplacement de sauvegarde de SoH, pour tester ton mod sans rejouer "
            "le début. L'ancienne sauvegarde de l'emplacement est copiée dans Save/secours_sohmod/. "
            "Ferme SoH avant d'installer.")).pack(anchor="w")
        self.var_kind = tk.StringVar(value="debut")
        for k, t in S.SORTS.items():
            ttk.Radiobutton(f, text=t, value=k, variable=self.var_kind).pack(anchor="w", padx=12)
        ttk.Label(f, text="Mes parties du projet (dossier sauvegardes/, partagé par git) :").pack(anchor="w", pady=(8, 0))
        self.lb = tk.Listbox(f, height=5, exportselection=False)
        self.lb.pack(fill="x", padx=12)
        self.lb.bind("<<ListboxSelect>>", lambda _e: self.var_kind.set(""))
        r = ttk.Frame(f)
        r.pack(anchor="w", pady=8)
        ttk.Label(r, text="Emplacement :").pack(side="left")
        self.var_slot = tk.StringVar(value="1")
        ttk.Combobox(r, values=["1", "2", "3"], textvariable=self.var_slot, width=3, state="readonly").pack(side="left", padx=4)
        ttk.Label(r, text="  Nom de Link :").pack(side="left")
        self.var_nom = tk.StringVar(value="Link")
        ttk.Entry(r, textvariable=self.var_nom, width=10).pack(side="left", padx=4)
        ttk.Button(r, text="💾 Installer", command=self.installer).pack(side="left", padx=8)
        r = ttk.Frame(f)
        r.pack(anchor="w")
        ttk.Button(r, text="📥 Garder ma partie de cet emplacement dans le projet", command=self.garder).pack(side="left")
        self.lbl = ttk.Label(f, wraplength=800, justify="left")
        self.lbl.pack(anchor="w", pady=6)

    def dossier_save(self):
        return Path(self.projet.soh) / "Save"

    def charger(self, projet):
        self.projet = projet
        self.lb.delete(0, "end")
        for p in S.mes_parties(projet):
            self.lb.insert("end", p.stem)

    def installer(self):
        if not self.projet:
            return
        if R.soh_tourne():
            self.app.notifier("Ferme SoH avant : il réécrit les sauvegardes en quittant.", "erreur")
            return
        try:
            sel = self.lb.curselection()
            if sel and not self.var_kind.get():
                d = json.loads(S.mes_parties(self.projet)[sel[0]].read_text(encoding="utf-8"))
            else:
                d = S.construire(S.charger_modele(self.dossier_save(), self.projet), self.var_kind.get() or "debut",
                                 self.var_nom.get())
            sec = S.installer(d, self.dossier_save(), int(self.var_slot.get()))
        except Exception as e:
            self.app.notifier(f"Impossible : {e}", "erreur")
            return
        self.lbl.config(text=f"Installé dans l'emplacement {self.var_slot.get()}." + (f" Ancienne partie : {sec}" if sec else ""))
        self.app.notifier("Sauvegarde de test installée.", "ok")

    def garder(self):
        src = S.fichier_sav(self.dossier_save(), int(self.var_slot.get()))
        if not src.exists():
            self.app.notifier("Cet emplacement est vide.", "erreur")
            return
        from tkinter import simpledialog
        nom = simpledialog.askstring("Ma partie", "Nom de cette partie :", initialvalue="ma_partie")
        if nom:
            S.garder_ma_partie(self.projet, src, nom)
            self.charger(self.projet)
            self.app.notifier("Partie copiée dans le projet (sauvegardes/).", "ok")
