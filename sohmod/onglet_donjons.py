"""Onglet « 🏰 Donjons » : les briques de donjon posées dans chaque lieu, qui ouvre quoi, et les vérifications.

Les briques se POSENT dans Blender (panneau SohModder, section « 🏰 Donjon ») ; ici on les LIT (lieux/<lieu>/export.json,
clé « briques », écrite par Blender au Ctrl+S) et on vérifie que le donjon est jouable.
"""
import tkinter as tk
from tkinter import messagebox, ttk

from . import donjons, lieux

ICONES = {"erreur": "❌", "avert": "⚠", "ok": "✅"}


def creer(app, notebook):
    return OngletDonjons(app, notebook)


def analyser(projet, sl):
    """-> (briques, énigmes, vérifications) d'un lieu ; briques = [] si le lieu n'a pas de brique"""
    exp = lieux.exporte(projet, sl)
    if not exp:
        return [], [], [("avert", "ce lieu n'a pas encore été exporté : ouvre-le dans Blender et fais Ctrl+S.")], []
    briques = exp.get("briques") or []
    noms = [s.get("nom", f"Salle {i + 1}") for i, s in enumerate(exp.get("salles", []))]
    departs = exp.get("departs") or [{"salle": 0}]
    verifs = donjons.verifier(briques, len(noms), int(departs[0].get("salle", 0)))
    # deux lieux dans le même casier de scène partagent leurs drapeaux (interrupteurs, coffres) et leurs clés
    mon = (lieux.charger_tous(projet).get(sl) or {}).get("casier")
    for autre, l in lieux.charger_tous(projet).items():
        if autre == sl or l.get("casier") != mon:
            continue
        b2 = (lieux.exporte(projet, autre) or {}).get("briques") or []
        for champ, nom in (("sw", "interrupteur"), ("coffre", "coffre"), ("collect", "objet ramassé")):
            communs = {b[champ] for b in briques if b.get(champ) is not None} & {b[champ] for b in b2 if b.get(champ) is not None}
            if communs:
                verifs.append(("avert", f"le lieu « {l.get('nom', autre)} » est dans le même casier de scène : les {nom}s "
                                        f"{sorted(communs)} sont les mêmes drapeaux pour les deux lieux (change de casier dans « Mes lieux »)."))
    if not briques and not verifs:
        verifs = [("avert", "aucune brique dans ce lieu.")]
    return briques, donjons.enigmes(briques, noms), verifs, noms


class OngletDonjons:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.slugs = []
        f = ttk.Frame(notebook, padding=6)
        self.cadre = f
        notebook.add(f, text="🏰 Donjons")
        ttk.Label(f, text="Pose les briques dans Blender (panneau SohModder → « 🏰 Donjon »), enregistre avec Ctrl+S : "
                          "elles apparaissent ici avec leurs vérifications.", wraplength=900, justify="left").pack(anchor="w")
        corps = ttk.Frame(f)
        corps.pack(fill="both", expand=True, pady=6)
        g = ttk.Frame(corps)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="Mes lieux :").pack(anchor="w")
        self.lb = tk.Listbox(g, width=30, height=22, exportselection=False, activestyle="none")
        self.lb.pack(fill="y", expand=True)
        self.lb.bind("<<ListboxSelect>>", lambda _e: self.afficher())
        ttk.Button(g, text="🔄 Actualiser", command=self.actualiser).pack(fill="x", pady=(4, 0))
        ttk.Button(g, text="🧊 Ouvrir dans Blender", command=self.ouvrir_blender).pack(fill="x", pady=2)

        d = ttk.Frame(corps, padding=(10, 0))
        d.pack(side="left", fill="both", expand=True)
        self.titre = ttk.Label(d, text="Choisis un lieu à gauche.", font=("", 11, "bold"))
        self.titre.pack(anchor="w")
        nb = ttk.Notebook(d)
        nb.pack(fill="both", expand=True, pady=4)
        p1, p2, p3 = ttk.Frame(nb, padding=4), ttk.Frame(nb, padding=4), ttk.Frame(nb, padding=4)
        nb.add(p1, text="  Briques posées  ")
        nb.add(p2, text="  Énigmes (qui ouvre quoi)  ")
        nb.add(p3, text="  Vérifications  ")
        cols = ("salle", "drapeau", "coffre", "role")
        self.arbre = ttk.Treeview(p1, columns=cols, show="tree headings", height=16)
        for c, t, w in (("#0", "Élément", 280), ("salle", "Salle", 110), ("drapeau", "Drapeau", 70), ("coffre", "Coffre / objet", 90),
                        ("role", "Rôle", 160)):
            self.arbre.heading(c, text=t)
            self.arbre.column(c, width=w)
        self.arbre.pack(fill="both", expand=True)
        self.liste_enigmes = tk.Listbox(p2, activestyle="none", font=("", 10))
        self.liste_enigmes.pack(fill="both", expand=True)
        self.arbre_verifs = ttk.Treeview(p3, columns=("texte",), show="tree", height=16)
        self.arbre_verifs.column("#0", width=900)
        self.arbre_verifs.column("texte", width=0, stretch=False)
        self.arbre_verifs.pack(fill="both", expand=True)
        self.etat = ttk.Label(d, text="", foreground="#555")
        self.etat.pack(anchor="w")

    # ------------------------------------------------------------------------------------------
    def charger(self, projet):
        self.projet = projet
        self.actualiser()

    def actualiser(self):
        sel = self.slugs[self.lb.curselection()[0]] if self.lb.curselection() and self.slugs else None
        self.lb.delete(0, "end")
        self.slugs = []
        if not self.projet:
            return
        for sl, l in lieux.charger_tous(self.projet).items():
            exp = lieux.exporte(self.projet, sl) or {}
            n = len({b["id"] for b in exp.get("briques") or []})
            self.slugs.append(sl)
            self.lb.insert("end", f"{l.get('nom', sl)}  ({n} brique{'s' if n > 1 else ''})")
        if sel in self.slugs:
            self.lb.selection_set(self.slugs.index(sel))
        elif self.slugs:
            self.lb.selection_set(0)
        self.afficher()

    def _lieu(self):
        sel = self.lb.curselection()
        return self.slugs[sel[0]] if sel and self.slugs else None

    def afficher(self):
        sl = self._lieu()
        self.arbre.delete(*self.arbre.get_children())
        self.liste_enigmes.delete(0, "end")
        self.arbre_verifs.delete(*self.arbre_verifs.get_children())
        if not sl:
            self.titre.config(text="Aucun lieu : crée-en un dans l'onglet « Mes lieux ».")
            return
        res = analyser(self.projet, sl)
        briques, enigmes, verifs = res[0], res[1], res[2]
        noms = res[3] if len(res) > 3 else []
        l = lieux.charger_tous(self.projet).get(sl, {})
        self.titre.config(text=f"{l.get('nom', sl)} : {len(briques)} élément(s) de donjon")
        groupes = {}
        for b in briques:
            groupes.setdefault(b["id"], []).append(b)
        for ident, L in sorted(groupes.items(), key=lambda kv: int(kv[0][1:]) if kv[0][1:].isdigit() else 0):
            nom_b = donjons.BRIQUES.get(L[0].get("brique"), (L[0].get("brique", "?"),))[0]
            pere = self.arbre.insert("", "end", text=f"{nom_b}  [{ident}]", open=True)
            for b in L:
                s = b.get("salle")
                self.arbre.insert(pere, "end", text=b["nom"], values=(
                    noms[s] if isinstance(s, int) and 0 <= s < len(noms) else "?", b.get("sw", ""),
                    b.get("coffre", b.get("collect", "")), b["fn"]))
        for texte, _id in enigmes:
            self.liste_enigmes.insert("end", texte)
        if not enigmes:
            self.liste_enigmes.insert("end", "(aucune énigme : pose par exemple « Interrupteur + porte »)")
        for grav, texte in verifs:
            self.arbre_verifs.insert("", "end", text=f"{ICONES.get(grav, '•')}  {texte}")
        n_err = sum(1 for g, _t in verifs if g == "erreur")
        self.etat.config(text=(f"{n_err} problème(s) à régler avant de jouer." if n_err else "Aucune erreur."))

    def ouvrir_blender(self):
        sl = self._lieu()
        if not sl or not self.projet:
            messagebox.showinfo("Donjons", "Choisis d'abord un lieu dans la liste.")
            return
        try:
            lieux.ouvrir_blender(self.projet, sl)
            self.etat.config(text="Blender s'ouvre : panneau SohModder (touche N) → « 🏰 Donjon ».")
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Donjons", f"Impossible d'ouvrir Blender : {e}")
