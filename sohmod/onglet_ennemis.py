"""Onglet « 👹 Ennemis » : des ennemis personnalisés (vie, vitesse, taille, teinte, butin, lieu)."""
import tkinter as tk
from tkinter import ttk

from . import ennemis, lieux_communs, personnages, scenes, donnees as donnees_jeu
from .compil_commun import BasDePage

TITRE = "  👹 Ennemis  "
AUCUN = "(aucun)"
PARTOUT = "Partout dans le jeu"


class OngletEnnemis:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.liste_e = []
        self.cur = None
        self._maj = False
        self.acteurs = {}  # libellé -> NOM
        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text=TITRE)
        self.frame = f
        self.lbl_info = ttk.Label(f, wraplength=900, justify="left")
        self.lbl_info.pack(anchor="w", fill="x")
        corps = ttk.Frame(f)
        corps.pack(fill="both", expand=True, pady=4)
        g = ttk.Frame(corps)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="Mes ennemis :").pack(anchor="w")
        self.liste = tk.Listbox(g, width=30, height=12, activestyle="none", exportselection=False)
        self.liste.pack(fill="y")
        self.liste.bind("<<ListboxSelect>>", lambda _e: self.choisir())
        ttk.Button(g, text="➕ Nouvel ennemi", command=self.ajouter).pack(fill="x", pady=(4, 0))
        ttk.Button(g, text="🗑️  Supprimer", command=self.supprimer).pack(fill="x")
        dr = ttk.LabelFrame(corps, text=" Cet ennemi ", padding=8)
        dr.pack(side="left", fill="both", expand=True, padx=10)
        self.v = {k: tk.StringVar() for k in ("nom", "acteur", "lieu", "teinte", "butin")}
        self.v_pv_on = tk.BooleanVar()
        self.v_pv = tk.StringVar(value="3")
        self.v_vitesse = tk.DoubleVar(value=1.0)
        self.v_taille = tk.DoubleVar(value=1.0)
        self.v_quantite = tk.StringVar(value="1")
        r = 0
        ttk.Label(dr, text="Nom (pour toi)").grid(row=r, column=0, sticky="w")
        e = ttk.Entry(dr, textvariable=self.v["nom"], width=30)
        e.grid(row=r, column=1, sticky="w")
        e.bind("<KeyRelease>", lambda _e: self.lire())
        r += 1
        ttk.Label(dr, text="Basé sur l'ennemi").grid(row=r, column=0, sticky="w")
        self.cb_acteur = ttk.Combobox(dr, textvariable=self.v["acteur"], state="readonly", width=34)
        self.cb_acteur.grid(row=r, column=1, sticky="w")
        self.cb_acteur.bind("<<ComboboxSelected>>", lambda _e: self.lire())
        r += 1
        ttk.Label(dr, text="Où ?").grid(row=r, column=0, sticky="w")
        self.cb_lieu = ttk.Combobox(dr, textvariable=self.v["lieu"], state="readonly", width=34,
                                    values=[PARTOUT] + [v[0] for v in ennemis.LIEUX.values()])
        self.cb_lieu.grid(row=r, column=1, sticky="w")
        self.cb_lieu.bind("<<ComboboxSelected>>", lambda _e: self.lire())
        r += 1
        ttk.Checkbutton(dr, text="Points de vie :", variable=self.v_pv_on, command=self.lire).grid(row=r, column=0, sticky="w")
        sp = ttk.Spinbox(dr, from_=1, to=255, width=6, textvariable=self.v_pv, command=self.lire)
        sp.grid(row=r, column=1, sticky="w")
        sp.bind("<KeyRelease>", lambda _e: self.lire())
        r += 1
        for txt, var, lim, aide in (("Vitesse (×)", self.v_vitesse, ennemis.LIMITES["vitesse"], "1 = normale, 0 = immobile"),
                                    ("Taille (×)", self.v_taille, ennemis.LIMITES["taille"], "2 = géant, 0.5 = minuscule")):
            ttk.Label(dr, text=txt).grid(row=r, column=0, sticky="w")
            fr = ttk.Frame(dr)
            fr.grid(row=r, column=1, sticky="w")
            lbl = ttk.Label(fr, width=5)
            var._lbl = lbl

            def ch(_v=None, var=var, lbl=lbl):
                var.set(round(float(var.get()) * 20) / 20)
                lbl.config(text=f"{var.get():g}")
                self.lire()
            ttk.Scale(fr, from_=lim[0], to=lim[1], variable=var, length=220, command=ch).pack(side="left")
            lbl.pack(side="left")
            ttk.Label(fr, text=aide, foreground="#555").pack(side="left", padx=6)
            r += 1
        ttk.Label(dr, text="Teinte").grid(row=r, column=0, sticky="w")
        cb = ttk.Combobox(dr, textvariable=self.v["teinte"], state="readonly", width=24,
                          values=[AUCUN] + [v[0] for v in ennemis.TEINTES.values()])
        cb.grid(row=r, column=1, sticky="w")
        cb.bind("<<ComboboxSelected>>", lambda _e: self.lire())
        r += 1
        ttk.Label(dr, text="Butin à sa mort").grid(row=r, column=0, sticky="w")
        fr = ttk.Frame(dr)
        fr.grid(row=r, column=1, sticky="w")
        cb = ttk.Combobox(fr, textvariable=self.v["butin"], state="readonly", width=24,
                          values=[AUCUN] + [v[0] for v in ennemis.BUTINS.values()])
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda _e: self.lire())
        ttk.Label(fr, text="  × ").pack(side="left")
        sq = ttk.Spinbox(fr, from_=1, to=10, width=4, textvariable=self.v_quantite, command=self.lire)
        sq.pack(side="left")
        sq.bind("<KeyRelease>", lambda _e: self.lire())
        r += 1
        ttk.Label(dr, foreground="#555", wraplength=620, justify="left", text=(
            "Apparence : pour changer ses couleurs ou son dessin, ouvre l'onglet Textures et cherche sa texture "
            "(les modifs de texture sont partagées par tous les ennemis de ce type). La teinte ne marche que sur les "
            "ennemis dont le dessin gère le filtre de couleur. Dégâts infligés : non réglables (chaque ennemi a ses "
            "propres attaques). Évite de régler le même ennemi ici et dans l'onglet Personnages.")).grid(
            row=r, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.bas = BasDePage(self, f, "Ennemis", self.enregistrer)
        self.bas.actif(False)
        self.sensible(False)

    def sensible(self, oui):
        pass

    def charger(self, projet):
        self.projet = projet
        if not projet:
            return
        self.liste_e = ennemis.charger(projet)
        ok = donnees_jeu.sources_ok(projet.conf.get("sources_soh"))
        self.lbl_info.config(foreground="" if ok else "#a03000", text=(
            "Crée des ennemis sur mesure à partir d'un ennemi du jeu, puis Enregistrer et Compiler (1 à 3 minutes)."
            if ok else "⚠️ Cet onglet a besoin des sources de SoH (sources_soh dans sohmod.toml) pour compiler."))
        self.bas.actif(ok)
        try:
            num, _, _ = scenes.table_acteurs(projet.conf.get("sources_soh"))
        except Exception:
            num = {}
        tous = sorted(set(num.values())) or ["EN_TEST"]
        courants = [n for n in personnages.COURANTS if n in tous] or tous[:30]
        autres = [n for n in tous if n not in courants]
        self.acteurs = {}
        for n in courants + autres:
            fr = personnages.nom_francais(n)
            self.acteurs[f"{fr} ({n})" if fr else n] = n
        self.cb_acteur.config(values=list(self.acteurs))
        self._maj_lieux()
        self.cur = 0 if self.liste_e else None
        self.remplir_liste()

    def libelle_acteur(self, nom):
        for k, v in self.acteurs.items():
            if v == nom:
                return k
        return nom

    def remplir_liste(self):
        self.liste.delete(0, "end")
        for e in self.liste_e:
            self.liste.insert("end", e["nom"])
        if self.cur is not None and self.cur < len(self.liste_e):
            self.liste.selection_set(self.cur)
        self.afficher()

    def choisir(self):
        sel = self.liste.curselection()
        if sel:
            self.cur = sel[0]
            self.afficher()

    def afficher(self):
        self._maj = True
        self._maj_lieux()
        e = self.liste_e[self.cur] if self.cur is not None and self.cur < len(self.liste_e) else None
        if e is None:
            e = ennemis.normaliser({})
        self.v["nom"].set(e["nom"])
        self.v["acteur"].set(self.libelle_acteur(e["acteur"]))
        self.v["lieu"].set(ennemis.nom_lieu(e["lieu"], self.projet) if e["lieu"] else PARTOUT)
        self.v["teinte"].set(ennemis.TEINTES[e["teinte"]][0] if e["teinte"] else AUCUN)
        self.v["butin"].set(ennemis.BUTINS[e["butin"]][0] if e["butin"] else AUCUN)
        self.v_pv_on.set(e["pv"] is not None)
        self.v_pv.set(str(e["pv"] if e["pv"] is not None else 3))
        self.v_vitesse.set(e["vitesse"])
        self.v_taille.set(e["taille"])
        self.v_quantite.set(str(e["quantite"]))
        for v in (self.v_vitesse, self.v_taille):
            v._lbl.config(text=f"{v.get():g}")
        self._maj = False

    def _noms_lieux_mod(self):
        """{nom affiché: "mod:<slug>"} : tes lieux de « Mes lieux »"""
        try:
            return {l["nom"]: l["valeur"] for l in lieux_communs.liste(self.projet, jeu=False)} if self.projet else {}
        except Exception:
            return {}

    def _maj_lieux(self):
        """les lieux proposés : tes lieux (🗺️) en tête, puis ceux du jeu"""
        self.cb_lieu.config(values=[PARTOUT] + list(self._noms_lieux_mod()) + [v[0] for v in ennemis.LIEUX.values()])

    def _lieu_choisi(self):
        txt = self.v["lieu"].get()
        mod = self._noms_lieux_mod()
        if txt in mod:
            return mod[txt]
        return next((k for k, v in ennemis.LIEUX.items() if v[0] == txt), None)

    def lire(self):
        if self._maj or self.cur is None or self.cur >= len(self.liste_e):
            return
        inv = lambda d, txt: next((k for k, v in d.items() if v[0] == txt), None)
        try:
            pv = int(self.v_pv.get()) if self.v_pv_on.get() else None
            q = int(self.v_quantite.get())
        except ValueError:
            pv, q = None, 1
        e = {"nom": self.v["nom"].get() or "Ennemi", "acteur": self.acteurs.get(self.v["acteur"].get(), "EN_TEST"),
             "lieu": self._lieu_choisi(), "pv": pv,
             "vitesse": round(float(self.v_vitesse.get()), 2), "taille": round(float(self.v_taille.get()), 2),
             "teinte": inv(ennemis.TEINTES, self.v["teinte"].get()), "butin": inv(ennemis.BUTINS, self.v["butin"].get()),
             "quantite": q}
        self.liste_e[self.cur] = ennemis.normaliser(e)
        self.liste.delete(self.cur)
        self.liste.insert(self.cur, self.liste_e[self.cur]["nom"])
        self.liste.selection_set(self.cur)

    def ajouter(self):
        if not self.projet:
            return
        self.liste_e.append(ennemis.normaliser({"nom": f"Ennemi {len(self.liste_e) + 1}"}))
        self.cur = len(self.liste_e) - 1
        self.remplir_liste()

    def supprimer(self):
        if self.cur is not None and self.cur < len(self.liste_e):
            del self.liste_e[self.cur]
            self.cur = min(self.cur, len(self.liste_e) - 1) if self.liste_e else None
            self.remplir_liste()

    def enregistrer(self):
        if not self.projet:
            return False
        try:
            f = ennemis.enregistrer(self.projet, self.liste_e)
        except OSError as e:
            self.app.dire(f"Impossible d'enregistrer : {e}")
            return False
        self.app.dire(f"Ennemis enregistrés ({len(self.liste_e)})." + ("" if f else " Rien à compiler."))
        return True


def creer(app, notebook):
    return OngletEnnemis(app, notebook)
