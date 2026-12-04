"""Onglet « 🧙 Créer un personnage » : fabriquer un personnage (apparence, comportements, dialogues, scripts)."""
import re
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from . import createur, debug, donnees as donnees_jeu, lieux, lieux_communs, scenes, scripts
from . import textes as textes_jeu

TITRE = "  🧙 Créer un personnage  "
AUCUNE = "(aucune)"
AUCUN = "(aucun)"


class OngletCreateur:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.persos = []
        self.cur = None
        self._maj = False
        self._compile = False
        self._squelettes = []      # chemins des squelettes du jeu
        self._anims = {}           # libellé -> chemin
        self._objets = []          # [(numéro GI, libellé)]
        self.sources_ok = False

        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text=TITRE)
        self.frame = f
        self.lbl_info = ttk.Label(f, wraplength=1100, justify="left")
        self.lbl_info.pack(anchor="w", fill="x")
        corps = ttk.Frame(f)
        corps.pack(fill="both", expand=True, pady=4)

        # ---- colonne 1 : la liste des personnages
        g = ttk.Frame(corps)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="Mes personnages :").pack(anchor="w")
        self.liste = tk.Listbox(g, width=22, height=14, activestyle="none", exportselection=False)
        self.liste.pack(fill="y")
        self.liste.bind("<<ListboxSelect>>", lambda _e: self.choisir())
        ttk.Button(g, text="➕ Nouveau personnage", command=self.nouveau).pack(fill="x", pady=(6, 0))
        ttk.Button(g, text="🗑️  Supprimer", command=self.supprimer).pack(fill="x", pady=2)

        # ---- colonne 2 : le formulaire
        m = ttk.Frame(corps, padding=(10, 0))
        m.pack(side="left", fill="both")
        self.f_nom = ttk.LabelFrame(m, text=" 1. Nom et apparence ", padding=6)
        self.f_nom.pack(fill="x")
        self.v_nom = tk.StringVar()
        ttk.Label(self.f_nom, text="Nom :").grid(row=0, column=0, sticky="w")
        ttk.Entry(self.f_nom, textvariable=self.v_nom, width=22).grid(row=0, column=1, sticky="w")
        self.v_type = tk.StringVar(value="squelette")
        ttk.Radiobutton(self.f_nom, text="Un personnage du jeu (avec ses animations)", value="squelette",
                        variable=self.v_type, command=self.maj_apparence).grid(row=1, column=0, columnspan=4, sticky="w")
        self.cadre_sq = ttk.Frame(self.f_nom)
        self.cadre_sq.grid(row=2, column=0, columnspan=4, sticky="we", padx=18)
        self.v_rech = tk.StringVar()
        self.v_rech.trace_add("write", lambda *_: self.remplir_squelettes())
        ttk.Label(self.cadre_sq, text="Chercher :").grid(row=0, column=0, sticky="w")
        ttk.Entry(self.cadre_sq, textvariable=self.v_rech, width=20).grid(row=0, column=1, sticky="w")
        cl = ttk.Frame(self.cadre_sq)
        cl.grid(row=1, column=0, columnspan=2, sticky="we")
        self.liste_sq = tk.Listbox(cl, width=26, height=6, activestyle="none", exportselection=False)
        sb = ttk.Scrollbar(cl, command=self.liste_sq.yview)
        self.liste_sq.config(yscrollcommand=sb.set)
        self.liste_sq.pack(side="left")
        sb.pack(side="left", fill="y")
        self.liste_sq.bind("<<ListboxSelect>>", lambda _e: self.choisir_squelette())
        self.v_anim = {}
        an = ttk.Frame(self.cadre_sq)
        an.grid(row=0, column=2, rowspan=2, sticky="n", padx=8)
        for i, (cle, txt) in enumerate((("repos", "Au repos :"), ("marche", "Quand il marche :"),
                                        ("parole", "Quand il parle :"), ("mort", "Quand il meurt :"))):
            ttk.Label(an, text=txt).grid(row=i, column=0, sticky="w")
            v = tk.StringVar(value=AUCUNE)
            cb = ttk.Combobox(an, textvariable=v, values=[AUCUNE], state="readonly", width=24)
            cb.grid(row=i, column=1, sticky="w")
            self.v_anim[cle] = (v, cb)
        ttk.Radiobutton(self.f_nom, text="Un modèle que je dessine dans Blender", value="modele",
                        variable=self.v_type, command=self.maj_apparence).grid(row=3, column=0, columnspan=4, sticky="w")
        self.cadre_bl = ttk.Frame(self.f_nom)
        self.cadre_bl.grid(row=4, column=0, columnspan=4, sticky="we", padx=18)
        ttk.Button(self.cadre_bl, text="🎨 Modeler dans Blender", command=self.ouvrir_blender).pack(side="left")
        self.lbl_modele = ttk.Label(self.cadre_bl, foreground="#555")
        self.lbl_modele.pack(side="left", padx=8)

        self.f_corps = ttk.LabelFrame(m, text=" 2. Taille et collision ", padding=6)
        self.f_corps.pack(fill="x", pady=(6, 0))
        self.v_taille = tk.DoubleVar(value=1.0)
        self.lbl_taille = ttk.Label(self.f_corps, width=5)
        ttk.Label(self.f_corps, text="Taille (×)").grid(row=0, column=0, sticky="w")
        ttk.Scale(self.f_corps, from_=0.2, to=4.0, variable=self.v_taille, length=200,
                  command=self._taille).grid(row=0, column=1, sticky="w", padx=4)
        self.lbl_taille.grid(row=0, column=2, sticky="w")
        self.v_ombre, self.v_rayon, self.v_hauteur = tk.IntVar(), tk.IntVar(), tk.IntVar()
        for i, (txt, v, a, b) in enumerate((("Ombre (0 = aucune)", self.v_ombre, 0, 100),
                                            ("Rayon de collision", self.v_rayon, 5, 100),
                                            ("Hauteur de collision", self.v_hauteur, 10, 200))):
            ttk.Label(self.f_corps, text=txt).grid(row=1, column=2 * i, sticky="w", padx=(0 if i == 0 else 8, 0))
            ttk.Spinbox(self.f_corps, from_=a, to=b, width=5, textvariable=v).grid(row=1, column=2 * i + 1, sticky="w")
        ttk.Label(self.f_corps, foreground="#555", wraplength=520,
                  text="Le cylindre de collision empêche Link de traverser le personnage (100 = environ 1 mètre).").grid(
            row=2, column=0, columnspan=6, sticky="w")

        self.f_comp = ttk.LabelFrame(m, text=" 3. Ce qu'il fait ", padding=6)
        self.f_comp.pack(fill="x", pady=(6, 0))
        self.v_comp = {}
        for i, (cle, txt, aide) in enumerate(createur.COMPORTEMENTS):
            v = tk.BooleanVar()
            ttk.Checkbutton(self.f_comp, text=txt, variable=v).grid(row=i, column=0, columnspan=6, sticky="w")
            self.v_comp[cle] = v
        r = len(createur.COMPORTEMENTS)
        self.v_vitesse, self.v_pv, self.v_degats = tk.DoubleVar(), tk.IntVar(), tk.IntVar()
        for i, (txt, v, a, b, inc) in enumerate((("Vitesse", self.v_vitesse, 0.5, 8, 0.5),
                                                 ("Points de vie", self.v_pv, 1, 100, 1),
                                                 ("Dégâts (demi-cœurs)", self.v_degats, 1, 8, 1))):
            ttk.Label(self.f_comp, text=txt).grid(row=r, column=2 * i, sticky="w", padx=(0 if i == 0 else 8, 0))
            ttk.Spinbox(self.f_comp, from_=a, to=b, increment=inc, width=5, textvariable=v).grid(
                row=r, column=2 * i + 1, sticky="w")
        ttk.Label(self.f_comp, text="Objet donné :").grid(row=r + 1, column=0, sticky="w", pady=(4, 0))
        self.v_objet = tk.StringVar(value=AUCUN)
        self.cb_objet = ttk.Combobox(self.f_comp, textvariable=self.v_objet, values=[AUCUN], state="readonly", width=34)
        self.cb_objet.grid(row=r + 1, column=1, columnspan=5, sticky="w", pady=(4, 0))

        # ---- colonne 3 : dialogues et boutons
        d = ttk.Frame(corps)
        d.pack(side="right", fill="both")
        self.f_dial = ttk.LabelFrame(d, text=" 4. Ses dialogues ", padding=6)
        self.f_dial.pack(fill="both", expand=True)
        h = ttk.Frame(self.f_dial)
        h.pack(fill="x")
        self.liste_d = tk.Listbox(h, width=12, height=4, activestyle="none", exportselection=False)
        self.liste_d.pack(side="left")
        self.liste_d.bind("<<ListboxSelect>>", lambda _e: self.choisir_dialogue())
        bd = ttk.Frame(h)
        bd.pack(side="left", padx=6)
        ttk.Button(bd, text="➕ Ajouter", command=self.ajouter_dialogue).pack(fill="x")
        ttk.Button(bd, text="➖ Retirer", command=self.retirer_dialogue).pack(fill="x", pady=2)
        ttk.Label(self.f_dial, wraplength=235, foreground="#555", justify="left",
                  text="Le 1er est dit en premier. Les autres servent avec « Dire le suivant » ou dans tes scripts "
                       "(dire(moi, 2)). Ligne vide = nouvelle bulle.").pack(anchor="w")
        self.txt = tk.Text(self.f_dial, width=29, height=6, wrap="word", font=("DejaVu Sans", 10))
        self.txt.pack(fill="x", pady=2)
        self.txt.bind("<KeyRelease>", lambda _e: self.maj_apercu())
        ttk.Label(self.f_dial, text="Aperçu (bulles du jeu) :").pack(anchor="w")
        self.apercu = tk.Text(self.f_dial, width=29, height=6, state="disabled", bg="#222", fg="#fff",
                              font=("DejaVu Sans Mono", 10))
        self.apercu.pack(fill="x")

        b = ttk.Frame(d)
        b.pack(fill="x", pady=(6, 0))
        ttk.Button(b, text="💾 Enregistrer", command=self.enregistrer).grid(row=0, column=0, sticky="we", pady=1)
        ttk.Button(b, text="✏️ Modifier le script", command=self.modifier_script).grid(row=1, column=0, sticky="we", pady=1)
        ttk.Button(b, text="📍 Placer dans une scène", command=self.placer).grid(row=2, column=0, sticky="we", pady=1)
        self.btn_comp = ttk.Button(b, text="🔨 Compiler", command=lambda: self.compiler(False))
        self.btn_comp.grid(row=3, column=0, sticky="we", pady=1)
        self.btn_jouer = ttk.Button(b, text="▶️ Compiler et jouer", command=lambda: self.compiler(True))
        self.btn_jouer.grid(row=4, column=0, sticky="we", pady=1)
        b.columnconfigure(0, weight=1)
        self.lbl_place = ttk.Label(d, wraplength=235, foreground="#555", justify="left")
        self.lbl_place.pack(anchor="w", pady=4)

        self.sortie = tk.Text(f, height=6, font=("DejaVu Sans Mono", 10), bg="#f4f4f4")
        self.sortie.pack(fill="x", pady=(6, 0))
        self._actif(False)

    # ------------------------------------------------------------ état
    def _actif(self, oui):
        for w in (self.btn_comp, self.btn_jouer):
            w.state(["!disabled"] if (oui and self.sources_ok) else ["disabled"])

    def _taille(self, _v=None):
        self.v_taille.set(round(float(self.v_taille.get()) * 20) / 20)
        self.lbl_taille.config(text=f"{self.v_taille.get():g}")

    def ecrire(self, ligne):
        self.frame.after(0, lambda: (self.sortie.insert("end", ligne + "\n"), self.sortie.see("end")))

    # ------------------------------------------------------------ chargement du mod
    def charger(self, projet):
        self.projet = projet
        self.cur = None
        if not projet:
            return
        src = projet.conf.get("sources_soh")
        self.sources_ok = donnees_jeu.sources_ok(src)
        if self.sources_ok:
            self.lbl_info.config(foreground="", text=(
                "Crée un personnage : choisis son apparence, ce qu'il fait et ce qu'il dit. Pour lui donner plus de "
                "vie, écris son script (bouton ✏️). Puis « Placer dans une scène » et « Compiler et jouer » "
                "(1 à 3 minutes, SoH est recompilé)."))
        else:
            self.lbl_info.config(foreground="#a03000", text=(
                "⚠️ Cet onglet a besoin des sources de SoH (Shipwright) sur ton PC : les personnages sont de petits "
                "programmes compilés dans le jeu. Indique leur dossier dans sohmod.toml (sources_soh = ...). "
                "Tu peux préparer tes personnages, mais pas compiler. Le reste du mod marche sans."))
        try:
            self._squelettes = createur.squelettes_du_jeu(projet.archive)
        except Exception:
            self._squelettes = []
        try:
            self._objets = scenes.objets_a_donner(src)
        except Exception:
            self._objets = []
        self.cb_objet.config(values=[AUCUN] + [n for _, n in self._objets])
        self.remplir_liste()
        self.remplir_squelettes()
        self.afficher()

    def remplir_liste(self, choisi=None):
        self.persos = createur.charger_tous(self.projet) if self.projet else []
        self.liste.delete(0, "end")
        for p in self.persos:
            self.liste.insert("end", "🧙 " + p["nom"])
        if choisi is not None:
            for i, p in enumerate(self.persos):
                if p["numero"] == choisi:
                    self.liste.selection_set(i)
                    self.liste.see(i)

    # ------------------------------------------------------------ squelettes
    @staticmethod
    def nom_squelette(chemin):
        parts = chemin.split("/")
        return f"{parts[-1]}   ({parts[1].replace('object_', '')})"

    def remplir_squelettes(self):
        mot = self.v_rech.get().strip().lower()
        self._liste_sq = [s for s in self._squelettes if not mot or mot in s.lower()]
        self.liste_sq.delete(0, "end")
        for s in self._liste_sq[:600]:
            self.liste_sq.insert("end", self.nom_squelette(s))
        self._selectionner_sq()

    def _selectionner_sq(self):
        if not self.cur:
            return
        sq = self.cur["apparence"].get("squelette")
        if sq in getattr(self, "_liste_sq", []):
            i = self._liste_sq.index(sq)
            if i < 600:
                self.liste_sq.selection_clear(0, "end")
                self.liste_sq.selection_set(i)
                self.liste_sq.see(i)

    def choisir_squelette(self):
        sel = self.liste_sq.curselection()
        if not sel or not self.cur or self._maj:
            return
        chemin = self._liste_sq[sel[0]]
        a = self.cur["apparence"]
        a["squelette"] = chemin
        a["flex"] = createur.squelette_flex(self.projet.archive, chemin)
        a["animations"] = {}
        self.remplir_animations(auto=True)

    def remplir_animations(self, auto=False):
        a = self.cur["apparence"]
        anims = createur.animations_du_squelette(self.projet.archive, a["squelette"]) if a.get("squelette") else []
        self._anims = {n.split("/", 1)[1]: n for n in anims}
        etiquettes = [AUCUNE] + list(self._anims)
        self._maj = True
        for cle, (v, cb) in self.v_anim.items():
            cb.config(values=etiquettes)
            chemin = a["animations"].get(cle) or (createur.animation_par_defaut(anims, cle) if auto else "")
            v.set(chemin.split("/", 1)[1] if chemin and chemin.split("/", 1)[1] in self._anims else AUCUNE)
        self._maj = False

    # ------------------------------------------------------------ formulaire <-> personnage
    def afficher(self):
        p = self.cur
        actif = p is not None
        for fr in (self.f_nom, self.f_corps, self.f_comp, self.f_dial):
            for w in fr.winfo_children():
                self._etat_widget(w, actif)
        self._actif(actif)
        self._maj = True
        if not actif:
            self.v_nom.set("")
            self.txt.delete("1.0", "end")
            self.liste_d.delete(0, "end")
            self.lbl_place.config(text="Crée ou choisis un personnage à gauche.")
            self._maj = False
            return
        a = p["apparence"]
        self.v_nom.set(p["nom"])
        self.v_type.set(a["type"])
        self.v_taille.set(p["taille"])
        self._taille()
        self.v_ombre.set(int(p["ombre"]))
        self.v_rayon.set(int(p["rayon"]))
        self.v_hauteur.set(int(p["hauteur"]))
        for cle, v in self.v_comp.items():
            v.set(bool(p["comportements"].get(cle)))
        self.v_vitesse.set(p["vitesse"])
        self.v_pv.set(p["pv"])
        self.v_degats.set(p["degats"])
        nom_obj = next((n for i, n in self._objets if i == p["objet"]), AUCUN)
        self.v_objet.set(nom_obj)
        self._maj = False
        self.remplir_animations()
        self._selectionner_sq()
        self.maj_apparence()
        self.remplir_dialogues(0)
        self.maj_placements()

    def _etat_widget(self, w, actif):
        try:
            if isinstance(w, (ttk.Frame,)):
                for c in w.winfo_children():
                    self._etat_widget(c, actif)
            elif isinstance(w, (tk.Listbox, tk.Text)):
                w.config(state="normal" if actif else "disabled")
            elif isinstance(w, ttk.Combobox):
                w.state(["!disabled", "readonly"] if actif else ["disabled"])
            elif hasattr(w, "state"):
                w.state(["!disabled"] if actif else ["disabled"])
        except tk.TclError:
            pass

    def maj_apparence(self):
        modele = self.v_type.get() == "modele"
        for c in self.cadre_sq.winfo_children():
            self._etat_widget(c, not modele)
        self._etat_widget(self.cadre_bl, modele)
        if self.cur:
            if modele:
                if createur.modele_exporte(self.projet, self.cur):
                    import json
                    n = len(json.loads((createur.dossier_modele(self.projet, self.cur) / "perso.json").read_text())["triangles"])
                    self.lbl_modele.config(text=f"✅ modèle exporté ({n} triangles)")
                else:
                    self.lbl_modele.config(text="Pas encore de modèle : clique pour en dessiner un.")
            else:
                self.lbl_modele.config(text="")

    def lire(self):
        """Formulaire -> self.cur"""
        p = self.cur
        if not p or self._maj:
            return
        a = p["apparence"]
        a["type"] = self.v_type.get()
        a["animations"] = {cle: self._anims.get(v.get(), "") for cle, (v, _cb) in self.v_anim.items()}
        p["nom"] = self.v_nom.get().strip() or p["nom"]
        for cle, var, defaut in (("taille", self.v_taille, 1.0), ("ombre", self.v_ombre, 20), ("rayon", self.v_rayon, 20),
                                 ("hauteur", self.v_hauteur, 46), ("vitesse", self.v_vitesse, 2.0), ("pv", self.v_pv, 3),
                                 ("degats", self.v_degats, 1)):
            try:
                p[cle] = float(var.get()) if cle in ("taille", "vitesse") else int(float(var.get()))
            except (tk.TclError, ValueError):
                p[cle] = defaut
        p["comportements"] = {cle: bool(v.get()) for cle, v in self.v_comp.items()}
        p["objet"] = next((i for i, n in self._objets if n == self.v_objet.get()), 0)
        self.lire_dialogue()

    # ------------------------------------------------------------ dialogues
    def remplir_dialogues(self, i):
        self.liste_d.delete(0, "end")
        for k, _d in enumerate(self.cur["dialogues"]):
            self.liste_d.insert("end", f"Dialogue {k + 1}")
        i = max(0, min(i, len(self.cur["dialogues"]) - 1))
        self._dial = i
        if self.cur["dialogues"]:
            self.liste_d.selection_set(i)
            self.txt.delete("1.0", "end")
            self.txt.insert("1.0", self.cur["dialogues"][i]["texte"])
        else:
            self.txt.delete("1.0", "end")
        self.maj_apercu()

    def lire_dialogue(self):
        if self.cur and self.cur["dialogues"] and 0 <= getattr(self, "_dial", 0) < len(self.cur["dialogues"]):
            self.cur["dialogues"][self._dial]["texte"] = self.txt.get("1.0", "end-1c")

    def choisir_dialogue(self):
        sel = self.liste_d.curselection()
        if not sel or not self.cur:
            return
        self.lire_dialogue()
        self.remplir_dialogues(sel[0])

    def ajouter_dialogue(self):
        if self.cur:
            self.lire_dialogue()
            self.cur["dialogues"].append({"id": None, "texte": "Un autre dialogue."})
            self.remplir_dialogues(len(self.cur["dialogues"]) - 1)

    def retirer_dialogue(self):
        if self.cur and len(self.cur["dialogues"]) > 1:
            del self.cur["dialogues"][self._dial]
            self.remplir_dialogues(0)

    def maj_apercu(self):
        t = self.txt.get("1.0", "end-1c")
        self.apercu.config(state="normal")
        self.apercu.delete("1.0", "end")
        try:
            bulles = createur.apercu(t)
            self.apercu.insert("end", "\n┄┄┄┄┄┄┄┄┄┄┄┄\n".join(bulles))
        except textes_jeu.ErreurTexte as e:
            self.apercu.insert("end", f"⚠ {e}")
        self.apercu.config(state="disabled")

    # ------------------------------------------------------------ actions
    def nouveau(self):
        if not self.projet:
            return
        nom = simpledialog.askstring("Nouveau personnage", "Comment s'appelle ton personnage ?", initialvalue="Bob le Kokiri")
        if not nom or not nom.strip():
            return
        try:
            p = createur.nouveau(self.projet, nom.strip())
        except ValueError as e:
            messagebox.showwarning("Nouveau personnage", str(e))
            return
        self.remplir_liste(p["numero"])
        self.choisir()
        self.app.dire(f"Personnage « {p['nom']} » créé : choisis son apparence.")

    def choisir(self):
        sel = self.liste.curselection()
        if self.cur and not self._maj:
            self.lire()
        if not sel:
            return
        self.cur = self.persos[sel[0]]
        self.afficher()

    def enregistrer(self, silencieux=False):
        if not self.cur:
            return False
        self.lire()
        a = self.cur["apparence"]
        if a["type"] == "squelette" and not a.get("squelette"):
            if not silencieux:
                messagebox.showinfo("Apparence", "Choisis d'abord un personnage du jeu dans la liste (ou « Modèle Blender »).")
            return False
        try:
            for d in self.cur["dialogues"]:
                createur.apercu(d["texte"])
        except textes_jeu.ErreurTexte as e:
            messagebox.showwarning("Dialogue impossible", str(e))
            return False
        ancien = next((p["nom"] for p in createur.charger_tous(self.projet) if p["numero"] == self.cur["numero"]), None)
        try:
            createur.enregistrer(self.projet, self.cur, ancien_nom=ancien)
        except (OSError, ValueError) as e:
            messagebox.showerror("Personnage", f"Impossible d'enregistrer : {e}")
            return False
        self.remplir_liste(self.cur["numero"])
        self.remplir_dialogues(getattr(self, "_dial", 0))
        if hasattr(self.app, "lister_scripts"):
            self.app.lister_scripts()
        self.app.dire(f"Personnage « {self.cur['nom']} » enregistré.")
        return True

    def supprimer(self):
        if not self.cur:
            return
        if not messagebox.askyesno("Supprimer", f"Supprimer « {self.cur['nom']} » ?\n(Il est aussi retiré des scènes ; "
                                   "son script est gardé dans personnages_crees/_supprimes.)"):
            return
        createur.supprimer(self.projet, self.cur)
        self.cur = None
        self.remplir_liste()
        self.afficher()
        if hasattr(self.app, "lister_scripts"):
            self.app.lister_scripts()

    def ouvrir_blender(self):
        if not self.cur:
            return
        self.v_type.set("modele")
        if not self.enregistrer(silencieux=True):
            return
        try:
            createur.ouvrir_blender(self.projet, self.cur)
        except FileNotFoundError as e:
            messagebox.showerror("Blender", str(e))
            return
        self.app.dire("Blender s'ouvre : modèle ton personnage (pieds en Z = 0, face vers -Y), puis Ctrl+S.")
        self.frame.after(4000, self._guetter_modele)

    def _guetter_modele(self):
        self.maj_apparence()
        if self.cur and not createur.modele_exporte(self.projet, self.cur):
            self.frame.after(4000, self._guetter_modele)

    def modifier_script(self):
        if not self.cur or not self.enregistrer():
            return
        f = createur.fichier_cpp(self.projet, self.cur)
        self.app.lister_scripts()
        if f in self.app._scripts:
            i = self.app._scripts.index(f)
            self.app.liste_scr.selection_clear(0, "end")
            self.app.liste_scr.selection_set(i)
            self.app.ouvrir_script()
        for t in self.app.onglets.tabs():
            if "Scripts" in self.app.onglets.tab(t, "text"):
                self.app.onglets.select(t)

    def maj_placements(self):
        pl = self.cur.get("placements", []) if self.cur else []
        if not pl:
            self.lbl_place.config(text="Pas encore placé dans une scène.")
        else:
            self.lbl_place.config(text="📍 Placé dans : " + ", ".join(scenes.nom_scene(q["scene"], lieux.noms_lieux(self.projet)) for q in pl)
                                  + ". Tu peux ajuster sa position dans l'onglet Scènes.")

    def placer(self):
        if not self.cur or not self.enregistrer():
            return
        A = lieux.archive_vue(self.projet)   # le jeu + tes lieux (🗺️, en tête)
        noms = scenes.liste_scenes(self.projet, scenes.scenes(A))
        fen = tk.Toplevel(self.frame)
        fen.title("Où placer le personnage ?")
        fen.transient(self.frame.winfo_toplevel())
        ttk.Label(fen, padding=8, wraplength=380, text=(
            "Choisis la scène. Le personnage est posé juste devant l'endroit où Link arrive. "
            "Tu pourras le déplacer ensuite dans l'onglet 🗺️ Scènes (cherche « Personnage créé »).")).pack()
        v = tk.StringVar(value="Forêt Kokiri (spot04)")
        cb = ttk.Combobox(fen, textvariable=v, values=list(noms), width=40)
        cb.pack(padx=8)

        def go():
            scene = noms.get(v.get())
            if not scene:
                messagebox.showinfo("Scène", "Choisis une scène de la liste.")
                return
            fen.destroy()
            try:
                pl = createur.placer(self.projet, self.cur, scene)
            except Exception as e:
                messagebox.showerror("Placer", str(e))
                return
            self.maj_placements()
            self.app.dire(f"Placé dans {scenes.nom_scene(scene, lieux.noms_lieux(self.projet))} en ({pl['x']}, {pl['y']}, {pl['z']}).")
            if hasattr(self.app, "_charger_scenes"):
                pass

        ttk.Button(fen, text="📍 Placer ici", command=go).pack(pady=8)

    def compiler(self, jouer):
        projet = self.projet
        if not projet or self._compile or not self.cur:
            return
        if not self.sources_ok:
            messagebox.showinfo("Compiler", "Il faut les sources de SoH (sources_soh dans sohmod.toml).")
            return
        if not self.enregistrer():
            return
        pl = self.cur.get("placements", [])
        self.sortie.delete("1.0", "end")
        self._compile = True

        def travail():
            ok = False
            try:
                ok, _ = scripts.compiler(projet, self.ecrire)
            except Exception as e:
                self.ecrire(f"❌ {e}")
            self._compile = False
            if ok and jouer:
                self.frame.after(0, lambda: self._jouer(pl))

        threading.Thread(target=travail, daemon=True).start()

    def _jouer(self, placements):
        entree = next((q["entree"] for q in reversed(placements) if q.get("entree") is not None), None)
        if entree is not None and debug.module_present(self.projet):
            try:   # entrée du jeu, ou aiguillage vers ton lieu
                lieux_communs.preparer_lancement(self.projet, entree, self.app.var_age.get(),
                                                 debug.NIVEAUX.index(self.app.var_niveau.get()), 12, True)
            except (ValueError, OSError) as ex:
                self.ecrire(f"⚠️ {ex}")
            self.app.lancer(True, True, garder_debug=True)
            self.ecrire("🐞 Démarrage dans la scène où le personnage est placé.")
        else:
            if placements:
                self.ecrire("(Le lancement direct dans la scène a besoin du module debug de SoH : utilise le menu Warp.)")
            self.app.lancer(True, True)


def creer(app, notebook):
    return OngletCreateur(app, notebook)
