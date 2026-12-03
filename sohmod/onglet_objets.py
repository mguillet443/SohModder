"""Onglet « 🗡️ Objets » : changer un objet du jeu (texte, icône, modèle) et créer des variantes de comportement."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from . import objets, donnees as donnees_jeu
from .compil_commun import BasDePage

TITRE = "  🗡️ Objets  "


class OngletObjets:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.d = {"textes": {}, "comportements": []}
        self.cle = objets.OBJETS[0][0]
        self._maj = False
        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text=TITRE)
        self.frame = f
        self.lbl_info = ttk.Label(f, wraplength=900, justify="left")
        self.lbl_info.pack(anchor="w", fill="x")
        corps = ttk.Frame(f)
        corps.pack(fill="both", expand=True, pady=4)

        # ---- gauche : objets du jeu
        g = ttk.Frame(corps)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="Objet du jeu (★ = modifié) :").pack(anchor="w")
        self.liste = tk.Listbox(g, width=28, height=16, activestyle="none", exportselection=False)
        self.liste.pack(fill="y", expand=True)
        self.liste.bind("<<ListboxSelect>>", lambda _e: self.choisir())

        # ---- milieu : l'objet choisi
        m = ttk.LabelFrame(corps, text=" Cet objet ", padding=8)
        m.pack(side="left", fill="both", expand=True, padx=8)
        self.lbl_obj = ttk.Label(m, font=("TkDefaultFont", 11, "bold"))
        self.lbl_obj.pack(anchor="w")
        ttk.Label(m, wraplength=380, justify="left", foreground="#555", text=(
            "Texte affiché quand Link obtient l'objet (nom + description). Laisse vide pour garder celui du jeu. "
            "Codes : {COLOR:RED}…{COLOR:DEFAULT}, {BOX_BREAK}. Ex. : Tu as trouvé l'{COLOR:RED}Épée du Max{COLOR:DEFAULT} !")
                  ).pack(anchor="w", pady=(4, 0))
        self.txt = tk.Text(m, height=5, width=46, wrap="word")
        self.txt.pack(fill="x", pady=2)
        self.txt.bind("<KeyRelease>", lambda _e: self.lire_texte())
        self.lbl_icone = ttk.Label(m, wraplength=380, justify="left")
        self.lbl_icone.pack(anchor="w", pady=(6, 0))
        self.btn_icone = ttk.Button(m, text="🖼️  Choisir une icône (image de ton PC)…", command=self.choisir_icone)
        self.btn_icone.pack(anchor="w")
        self.lbl_modele = ttk.Label(m, wraplength=380, justify="left", foreground="#555")
        self.lbl_modele.pack(anchor="w", pady=(6, 0))
        ttk.Button(m, text="🧊 Ouvrir l'onglet Modèles 3D", command=self.vers_modeles).pack(anchor="w")

        # ---- droite : variantes
        dr = ttk.LabelFrame(corps, text=" Variantes (comportements ajoutés) ", padding=8)
        dr.pack(side="left", fill="both", expand=True)
        self.liste_c = tk.Listbox(dr, height=6, width=52, activestyle="none", exportselection=False)
        self.liste_c.pack(fill="x")
        ttk.Button(dr, text="🗑️  Retirer la variante choisie", command=self.retirer).pack(anchor="w", pady=2)
        ttk.Separator(dr).pack(fill="x", pady=4)
        ttk.Label(dr, text="Nouvelle variante :").pack(anchor="w")
        self.titres = {v[0]: k for k, v in objets.MODELES.items()}
        self.v_modele = tk.StringVar(value=list(self.titres)[0])
        cb = ttk.Combobox(dr, textvariable=self.v_modele, state="readonly", width=44, values=list(self.titres))
        cb.pack(anchor="w")
        cb.bind("<<ComboboxSelected>>", lambda _e: self.formulaire())
        self.lbl_desc = ttk.Label(dr, wraplength=420, justify="left", foreground="#555")
        self.lbl_desc.pack(anchor="w", pady=2)
        self.form = ttk.Frame(dr)
        self.form.pack(anchor="w", fill="x")
        self.v_objet, self.v_arme, self.v_effet = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.v_quant, self.v_mult = tk.StringVar(value="1"), tk.StringVar(value="2")
        self.champs = {}
        for nom, var, valeurs, txt in (
                ("objet", self.v_objet, [o[1] for o in objets.OBJETS], "Objet reçu"),
                ("arme", self.v_arme, [a[0] for a in objets.ARMES.values()], "Arme"),
                ("effet", self.v_effet, [e[0] for e in objets.EFFETS.values()], "Gain"),
                ("quantite", self.v_quant, None, "Quantité"), ("multiplicateur", self.v_mult, None, "Dégâts ×")):
            fr = ttk.Frame(self.form)
            ttk.Label(fr, text=txt, width=10).pack(side="left")
            if valeurs:
                ttk.Combobox(fr, textvariable=var, state="readonly", values=valeurs, width=30).pack(side="left")
            else:
                ttk.Spinbox(fr, from_=1, to=99, width=6, textvariable=var).pack(side="left")
            self.champs[nom] = fr
        self.v_objet.set(objets.OBJETS[0][1])
        self.v_arme.set(list(objets.ARMES.values())[0][0])
        self.v_effet.set(objets.EFFETS["coeurs"][0])
        ttk.Button(dr, text="➕ Ajouter cette variante", command=self.ajouter).pack(anchor="w", pady=4)
        self.formulaire()
        self.bas = BasDePage(self, f, "Objets", self.enregistrer)
        self.bas.actif(False)

    # ------------------------------------------------------------ chargement
    def charger(self, projet):
        self.projet = projet
        if not projet:
            return
        self.d = objets.charger(projet)
        ok = donnees_jeu.sources_ok(projet.conf.get("sources_soh"))
        self.lbl_info.config(foreground="" if ok else "#a03000", text=(
            "Le texte et l'icône s'appliquent en « Fabriquer » (sans compiler). Les variantes de comportement sont du "
            "C++ généré : Enregistrer, puis Compiler (1 à 3 minutes)."
            if ok else "⚠️ Les variantes ont besoin des sources de SoH (sources_soh dans sohmod.toml) pour compiler. "
                       "Les textes et icônes marchent sans."))
        self.bas.actif(ok)
        self.remplir_liste()
        self.liste.selection_set(0)
        self.choisir()
        self.remplir_comps()

    def remplir_liste(self):
        i = next((i for i, o in enumerate(objets.OBJETS) if o[0] == self.cle), 0)
        self.liste.delete(0, "end")
        for o in objets.OBJETS:
            mod = o[0] in self.d["textes"] and (self.d["textes"][o[0]].get("texte") or "").strip()
            self.liste.insert("end", ("★ " if mod or self.icone_faite(o) else "    ") + o[1])
        self.liste.selection_set(i)

    def icone_faite(self, o):
        if not self.projet or not o[4]:
            return False
        return bool(list((self.projet.dossier / "textures" / "textures/icon_item_static").glob(f"{o[4]}.*.png"))) \
            or bool(list((self.projet.dossier / "textures/icon_item_static").glob(f"{o[4]}.*.png")))

    def choisir(self):
        sel = self.liste.curselection()
        if sel:
            self.cle = objets.OBJETS[sel[0]][0]
        o = objets.PAR_CLE[self.cle]
        self.lbl_obj.config(text=f"{o[1]}  ({o[2]})")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", self.d["textes"].get(self.cle, {}).get("texte", ""))
        if o[4]:
            self.lbl_icone.config(text=f"Icône du menu : texture {o[4]}" + ("  (modifiée ✓)" if self.icone_faite(o) else ""))
            self.btn_icone.state(["!disabled"])
        else:
            self.lbl_icone.config(text="Icône du menu : cet objet n'a pas d'icône simple dans le menu "
                                       "(cherche-la dans l'onglet Textures, dossier icon_item_24).")
            self.btn_icone.state(["disabled"])
        self.lbl_modele.config(text=f"Modèle 3D tenu / obtenu : objet {o[5]} (dossier objects/{o[5].lower().replace('object_', 'object_')} "
                                    "dans l'onglet Modèles 3D).")

    def lire_texte(self):
        t = self.txt.get("1.0", "end").strip()
        if t:
            self.d["textes"][self.cle] = {"texte": t}
        else:
            self.d["textes"].pop(self.cle, None)

    def choisir_icone(self):
        o = objets.PAR_CLE[self.cle]
        if not self.projet or not o[4]:
            return
        f = filedialog.askopenfilename(title="Image pour l'icône", filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.gif")])
        if not f:
            return
        try:
            self.projet.importer_image(f"textures/icon_item_static/{o[4]}", f)
        except Exception as e:
            messagebox.showerror("Icône", f"Impossible d'importer l'image : {e}")
            return
        self.app.dire(f"Icône de « {o[1]} » remplacée. Elle sera dans le mod à la prochaine fabrication.")
        self.remplir_liste()
        self.choisir()

    def vers_modeles(self):
        for t in self.app.onglets.tabs():
            if "Modèles" in self.app.onglets.tab(t, "text"):
                self.app.onglets.select(t)
                return

    # ------------------------------------------------------------ variantes
    def formulaire(self):
        modele = self.titres[self.v_modele.get()]
        for fr in self.champs.values():
            fr.pack_forget()
        for p in objets.MODELES[modele][2]:
            self.champs[p].pack(anchor="w", pady=1)
        self.lbl_desc.config(text=objets.MODELES[modele][1])

    def ajouter(self):
        modele = self.titres[self.v_modele.get()]
        par = lambda d, txt, i: next((k for k, v in d.items() if v[i] == txt), None)
        c = {"modele": modele, "objet": next((o[0] for o in objets.OBJETS if o[1] == self.v_objet.get()), "bombe"),
             "arme": par(objets.ARMES, self.v_arme.get(), 0), "effet": par(objets.EFFETS, self.v_effet.get(), 0),
             "quantite": self.v_quant.get(), "multiplicateur": self.v_mult.get()}
        self.d["comportements"].append(objets.normaliser(c))
        self.remplir_comps()

    def retirer(self):
        sel = self.liste_c.curselection()
        if sel:
            del self.d["comportements"][sel[0]]
            self.remplir_comps()

    def remplir_comps(self):
        self.liste_c.delete(0, "end")
        for c in self.d["comportements"]:
            self.liste_c.insert("end", objets.resume(c))

    def enregistrer(self):
        if not self.projet:
            return False
        self.lire_texte()
        try:
            f = objets.enregistrer(self.projet, self.d)
        except OSError as e:
            self.app.dire(f"Impossible d'enregistrer : {e}")
            return False
        self.app.dire(f"Objets enregistrés ({len(self.d['comportements'])} variante(s))."
                      + ("" if f else " Rien à compiler."))
        self.remplir_liste()
        return True


def creer(app, notebook):
    return OngletObjets(app, notebook)
