"""Onglet « 🛒 Boutiques » : ce que vend chaque magasin et à quel prix."""
import tkinter as tk
from tkinter import ttk

from . import boutiques, donnees as donnees_jeu
from .compil_commun import BasDePage

TITRE = "  🛒 Boutiques  "


class OngletBoutiques:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.d = {}
        self.b = 0
        self._maj = False
        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text=TITRE)
        self.frame = f
        self.lbl_info = ttk.Label(f, wraplength=900, justify="left")
        self.lbl_info.pack(anchor="w", fill="x")
        corps = ttk.Frame(f)
        corps.pack(fill="both", expand=True, pady=4)
        g = ttk.Frame(corps)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="Boutique (★ = modifiée) :").pack(anchor="w")
        self.liste = tk.Listbox(g, width=34, height=12, activestyle="none", exportselection=False)
        self.liste.pack(fill="y")
        self.liste.bind("<<ListboxSelect>>", lambda _e: self.choisir())
        dr = ttk.LabelFrame(corps, text=" Étagères (8 par boutique) ", padding=8)
        dr.pack(side="left", fill="both", expand=True, padx=10)
        ttk.Label(dr, text="Place").grid(row=0, column=0, sticky="w")
        ttk.Label(dr, text="Objet vendu").grid(row=0, column=1, sticky="w")
        ttk.Label(dr, text="Prix (rubis)").grid(row=0, column=2, sticky="w")
        ttk.Label(dr, text="Prix d'origine").grid(row=0, column=3, sticky="w")
        self.v_objet, self.v_prix, self.cb, self.sp, self.lbl_orig = [], [], [], [], []
        for s in range(8):
            ttk.Label(dr, text=f"{s + 1}. {boutiques.NOM_SLOT[s]}").grid(row=s + 1, column=0, sticky="w", pady=2)
            vo, vp = tk.StringVar(), tk.StringVar()
            cb = ttk.Combobox(dr, textvariable=vo, state="readonly", width=30)
            cb.grid(row=s + 1, column=1, padx=4)
            cb.bind("<<ComboboxSelected>>", lambda _e, s=s: self.lire(s))
            sp = ttk.Spinbox(dr, from_=0, to=999, width=6, textvariable=vp, command=lambda s=s: self.lire(s, True))
            sp.grid(row=s + 1, column=2)
            sp.bind("<KeyRelease>", lambda _e, s=s: self.lire(s, True))
            lo = ttk.Label(dr, foreground="#555")
            lo.grid(row=s + 1, column=3, sticky="w", padx=6)
            self.v_objet.append(vo), self.v_prix.append(vp), self.cb.append(cb), self.sp.append(sp)
            self.lbl_orig.append(lo)
        ttk.Button(dr, text="↩️  Remettre cette boutique normale", command=self.remettre).grid(
            row=9, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(dr, foreground="#555", wraplength=560, justify="left", text=(
            "Les 4 places de gauche sur l'écran = 5 à 8, celles de droite = 1 à 4 (vue de face). Certains objets "
            "(bouclier, tunique) ne sont vendus qu'une fois l'objet trouvé dans le jeu. Le texte de description "
            "de l'objet (« 60 rubis ») reste celui du jeu : c'est le prix payé et affiché sur l'étagère qui change. "
            "Pas de prix pour le marchand de masques (il prête).")).grid(row=10, column=0, columnspan=4, sticky="w", pady=4)
        self.bas = BasDePage(self, f, "Boutiques", self.enregistrer)
        self.bas.actif(False)

    def charger(self, projet):
        self.projet = projet
        if not projet:
            return
        self.d = boutiques.charger(projet)
        ok = donnees_jeu.sources_ok(projet.conf.get("sources_soh"))
        self.lbl_info.config(foreground="" if ok else "#a03000", text=(
            "Choisis une boutique, change l'objet et le prix de chaque étagère. Puis Enregistrer et Compiler "
            "(1 à 3 minutes)." if ok else "⚠️ Cet onglet a besoin des sources de SoH (sources_soh dans sohmod.toml) pour compiler."))
        self.bas.actif(ok)
        self.remplir_liste()
        self.liste.selection_set(self.b)
        self.choisir()

    def remplir_liste(self):
        self.liste.delete(0, "end")
        for b, nom in boutiques.BOUTIQUES:
            self.liste.insert("end", ("★ " if self.d.get(b) else "    ") + nom)
        self.liste.selection_set(self.b)

    def choisir(self):
        sel = self.liste.curselection()
        if sel:
            self.b = sel[0]
        self._maj = True
        choix = boutiques.choix_possibles(self.b)
        for s in range(8):
            obj, prix, _ = boutiques.contenu(self.d, self.b, s)
            valeurs = [boutiques.nom_si(k) for k in choix]
            if obj not in choix:
                valeurs.insert(0, boutiques.nom_si(obj))
            self.cb[s].config(values=valeurs)
            self.v_objet[s].set(boutiques.nom_si(obj))
            self.v_prix[s].set(str(prix))
            orig = boutiques.ORIGINE[self.b][s]
            self.lbl_orig[s].config(text=f"{boutiques.nom_si(orig)} : {boutiques.PRIX_ORIGINE.get(orig, 0)}")
            vide = obj in boutiques.VIDES or self.b == boutiques.MASQUES
            self.sp[s].state(["disabled"] if vide else ["!disabled"])
            self.cb[s].state(["disabled"] if obj in boutiques.VIDES else ["!disabled", "readonly"])
        self._maj = False

    def lire(self, s, prix_change=False):
        if self._maj:
            return
        b = self.b
        choix = boutiques.choix_possibles(b)
        par_nom = {boutiques.nom_si(k): k for k in choix}
        objet = par_nom.get(self.v_objet[s].get())
        orig = boutiques.ORIGINE[b][s]
        r = dict(self.d.get(b, {}).get(s, {"objet": None, "prix": None}))
        r["objet"] = objet if objet and objet != orig else None
        if prix_change:
            try:
                r["prix"] = max(0, min(999, int(self.v_prix[s].get())))
            except ValueError:
                r["prix"] = None
        elif r["objet"] != self.d.get(b, {}).get(s, {}).get("objet"):
            r["prix"] = None  # nouvel objet : son prix habituel
            self._maj = True
            self.v_prix[s].set(str(boutiques.PRIX_ORIGINE.get(objet or orig, 0)))
            self._maj = False
        if r["prix"] is not None and r["prix"] == boutiques.PRIX_ORIGINE.get(r["objet"] or orig, 0):
            r["prix"] = None
        if r["objet"] or r["prix"] is not None:
            self.d.setdefault(b, {})[s] = r
        else:
            self.d.get(b, {}).pop(s, None)
        if not self.d.get(b):
            self.d.pop(b, None)

    def remettre(self):
        self.d.pop(self.b, None)
        self.choisir()
        self.remplir_liste()

    def enregistrer(self):
        if not self.projet:
            return False
        try:
            f = boutiques.enregistrer(self.projet, self.d)
        except OSError as e:
            self.app.dire(f"Impossible d'enregistrer : {e}")
            return False
        self.app.dire(f"Boutiques enregistrées ({len(self.d)} modifiée(s))." + ("" if f else " Rien à compiler."))
        self.remplir_liste()
        return True


def creer(app, notebook):
    return OngletBoutiques(app, notebook)
