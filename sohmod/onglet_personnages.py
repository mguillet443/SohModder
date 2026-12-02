"""Onglet « 👾 Personnages » : régler les ennemis, les PNJ et Link sans écrire de C++."""
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from . import donnees as donnees_jeu, personnages, scenes, scripts

TITRE = "  👾 Personnages  "


class OngletPersonnages:
    def __init__(self, app, notebook):
        self.app = app
        self.d = personnages.charger_vide()
        self.cur = None          # nom de l'acteur affiché (ex. "EN_TEST")
        self.noms = []           # [(nom, libellé)] de la liste affichée
        self.tous = []           # tous les acteurs connus
        self._maj = False        # vrai pendant qu'on remplit le formulaire (pour ne pas le relire)
        self._compile = False

        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text=TITRE)
        self.frame = f

        self.lbl_info = ttk.Label(f, wraplength=900, justify="left")
        self.lbl_info.pack(anchor="w", fill="x")

        corps = ttk.Frame(f)
        corps.pack(fill="both", expand=True, pady=4)

        # ---- gauche : liste des personnages
        g = ttk.Frame(corps)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="Personnage (★ = modifié) :").pack(anchor="w")
        self.var_rech = tk.StringVar()
        self.var_rech.trace_add("write", lambda *_: self.remplir_liste())
        ttk.Entry(g, textvariable=self.var_rech).pack(fill="x")
        cl = ttk.Frame(g)
        cl.pack(fill="y", expand=True)
        self.liste = tk.Listbox(cl, width=36, height=18, activestyle="none", exportselection=False)
        sb = ttk.Scrollbar(cl, command=self.liste.yview)
        self.liste.config(yscrollcommand=sb.set)
        self.liste.pack(side="left", fill="y", expand=True)
        sb.pack(side="left", fill="y")
        self.liste.bind("<<ListboxSelect>>", lambda _e: self.choisir())

        # ---- droite : formulaires
        dr = ttk.Frame(corps, padding=(10, 0))
        dr.pack(side="left", fill="both", expand=True)
        self.cadre_perso = ttk.LabelFrame(dr, text=" Ce personnage ", padding=8)
        self.cadre_perso.pack(fill="x")
        self.lbl_perso = ttk.Label(self.cadre_perso, text="Choisis un personnage dans la liste.")
        self.lbl_perso.grid(row=0, column=0, columnspan=3, sticky="w")
        self.v_taille = tk.DoubleVar(value=1.0)
        self.v_vitesse = tk.DoubleVar(value=1.0)
        self.v_pv_on = tk.BooleanVar(value=False)
        self.v_pv = tk.IntVar(value=3)
        self.v_invisible = tk.BooleanVar(value=False)
        self.v_desactive = tk.BooleanVar(value=False)
        self.curseur(self.cadre_perso, 1, "Taille (×)", self.v_taille, *personnages.LIMITES["taille"],
                     "1 = normale, 2 = géant, 0.5 = minuscule")
        self.curseur(self.cadre_perso, 2, "Vitesse (×)", self.v_vitesse, *personnages.LIMITES["vitesse"],
                     "1 = normale, 0 = immobile. Très rapide : peut traverser un mur")
        ttk.Checkbutton(self.cadre_perso, text="Points de vie :", variable=self.v_pv_on,
                        command=self.lire).grid(row=3, column=0, sticky="w", pady=2)
        self.spin_pv = ttk.Spinbox(self.cadre_perso, from_=1, to=255, width=6, textvariable=self.v_pv,
                                   command=self.lire)
        self.spin_pv.grid(row=3, column=1, sticky="w")
        self.spin_pv.bind("<KeyRelease>", lambda _e: self.lire())
        ttk.Label(self.cadre_perso, foreground="#555",
                  text="(ennemis seulement ; certains ont leur propre vie)").grid(row=3, column=2, sticky="w")
        ttk.Checkbutton(self.cadre_perso, text="Invisible (il est toujours là, on ne le voit pas)",
                        variable=self.v_invisible, command=self.lire).grid(row=4, column=0, columnspan=3, sticky="w")
        ttk.Checkbutton(self.cadre_perso, text="Désactivé (il n'apparaît jamais dans le jeu)",
                        variable=self.v_desactive, command=self.lire).grid(row=5, column=0, columnspan=3, sticky="w")
        ttk.Button(self.cadre_perso, text="↩️  Remettre normal", command=self.remettre).grid(
            row=6, column=0, sticky="w", pady=(6, 0))
        ttk.Button(self.cadre_perso, text="📜 Ajouter un script à ce personnage du jeu",
                   command=self.ajouter_script).grid(row=6, column=1, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(self.cadre_perso, foreground="#555", wraplength=520, justify="left",
                  text="Attention : désactiver un personnage important (porte, PNJ d'une quête) peut bloquer le jeu. "
                       "La taille ne change pas la zone où on le touche.").grid(
            row=7, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.cadre_perso.columnconfigure(2, weight=1)

        self.cadre_link = ttk.LabelFrame(dr, text=" Link (pour tout le jeu) ", padding=8)
        self.cadre_link.pack(fill="x", pady=(8, 0))
        self.v_course = tk.DoubleVar(value=1.0)
        self.v_saut = tk.DoubleVar(value=1.0)
        self.v_coeurs_on = tk.BooleanVar(value=False)
        self.v_coeurs = tk.IntVar(value=3)
        self.v_degats = tk.IntVar(value=1)
        self.curseur(self.cadre_link, 0, "Vitesse de course (×)", self.v_course, *personnages.LIMITES["course"],
                     "1 = normale", lien=True)
        self.curseur(self.cadre_link, 1, "Hauteur de saut (×)", self.v_saut, *personnages.LIMITES["saut"],
                     "1 = normale", lien=True)
        ttk.Checkbutton(self.cadre_link, text="Cœurs au moins :", variable=self.v_coeurs_on,
                        command=self.lire_link).grid(row=2, column=0, sticky="w", pady=2)
        sp = ttk.Spinbox(self.cadre_link, from_=3, to=20, width=6, textvariable=self.v_coeurs, command=self.lire_link)
        sp.grid(row=2, column=1, sticky="w")
        sp.bind("<KeyRelease>", lambda _e: self.lire_link())
        ttk.Label(self.cadre_link, foreground="#555", text="(à chaque chargement de partie)").grid(
            row=2, column=2, sticky="w")
        ttk.Label(self.cadre_link, text="Dégâts reçus ×").grid(row=3, column=0, sticky="w", pady=2)
        sp2 = ttk.Spinbox(self.cadre_link, from_=1, to=10, width=6, textvariable=self.v_degats, command=self.lire_link)
        sp2.grid(row=3, column=1, sticky="w")
        sp2.bind("<KeyRelease>", lambda _e: self.lire_link())
        ttk.Label(self.cadre_link, foreground="#555", text="1 = normal, 2 = double, 10 = mortel !").grid(
            row=3, column=2, sticky="w")
        self.cadre_link.columnconfigure(2, weight=1)

        # ---- boutons
        b = ttk.Frame(dr)
        b.pack(anchor="w", pady=(10, 0))
        ttk.Button(b, text="💾 Enregistrer", command=self.enregistrer).pack(side="left")
        self.btn_compiler = ttk.Button(b, text="🔨 Compiler", command=lambda: self.compiler(False))
        self.btn_compiler.pack(side="left", padx=4)
        self.btn_jouer = ttk.Button(b, text="▶️  Compiler et jouer", command=lambda: self.compiler(True))
        self.btn_jouer.pack(side="left")
        self.sortie = tk.Text(f, height=7, font=("DejaVu Sans Mono", 10), bg="#f4f4f4")
        self.sortie.pack(fill="x", pady=(6, 0))
        self.actif(False)

    # ------------------------------------------------------------ construction
    def curseur(self, parent, ligne, texte, var, mini, maxi, aide, lien=False):
        ttk.Label(parent, text=texte).grid(row=ligne, column=0, sticky="w")
        lbl = ttk.Label(parent, width=5)

        def change(_v=None):
            var.set(round(float(var.get()) * 20) / 20)  # pas de 0,05
            lbl.config(text=f"{var.get():g}")
            (self.lire_link if lien else self.lire)()

        s = ttk.Scale(parent, from_=mini, to=maxi, variable=var, length=240, command=change)
        s.grid(row=ligne, column=1, sticky="w", padx=4)
        lbl.grid(row=ligne, column=2, sticky="w")
        lbl.config(text=f"{var.get():g}")
        var._lbl = lbl
        ttk.Label(parent, foreground="#555", text=aide).grid(row=ligne, column=3, sticky="w", padx=6)

    def actif(self, oui):
        for w in (self.btn_compiler, self.btn_jouer):
            w.state(["!disabled"] if oui else ["disabled"])

    # ------------------------------------------------------------ chargement du mod
    def charger(self, projet):
        self.projet = projet
        self.cur = None
        self.lbl_perso.config(text="Choisis un personnage dans la liste.")
        if not projet:
            return
        self.d = personnages.charger(projet)
        src = projet.conf.get("sources_soh")
        self.sources_ok = donnees_jeu.sources_ok(src)
        if self.sources_ok:
            self.lbl_info.config(foreground="", text=(
                "Règle la taille, la vitesse, la vie des personnages sans écrire de code. Quand tu as fini : "
                "Enregistrer, puis Compiler et jouer (1 à 3 minutes, SoH est recompilé)."))
        else:
            self.lbl_info.config(foreground="#a03000", text=(
                "⚠️ Cet onglet a besoin des sources de SoH (Shipwright) sur ton PC : ses réglages sont des petits "
                "programmes compilés dans le jeu. Indique leur dossier dans sohmod.toml (sources_soh = ...). "
                "Tu peux préparer les réglages, mais pas compiler. Le reste du mod (textures, textes, modèles, "
                "scènes) marche sans."))
        self.actif(self.sources_ok)
        try:
            num, _, _ = scenes.table_acteurs(src)
        except Exception:
            num = {}
        self.tous = sorted(set(num.values()))
        self.remplir_liste()

    def libelle(self, nom):
        fr = personnages.nom_francais(nom)
        return f"{fr} ({nom})" if fr else nom

    def remplir_liste(self):
        mot = self.var_rech.get().strip().lower()
        courants = [n for n in personnages.COURANTS if n in self.tous]
        avec_nom = sorted((n for n in self.tous if n not in courants and personnages.nom_francais(n)),
                          key=lambda n: personnages.nom_francais(n).lower())
        autres = [n for n in self.tous if n not in courants and n not in avec_nom]
        modifies = [n for n in self.d["acteurs"] if personnages.acteur_modifie(self.d["acteurs"][n])]
        ordre = list(dict.fromkeys(modifies + courants + avec_nom + autres))
        self.noms = []
        self.liste.delete(0, "end")
        for n in ordre:
            lib = self.libelle(n)
            if mot and mot not in lib.lower():
                continue
            star = "★ " if n in modifies else "    "
            self.noms.append(n)
            self.liste.insert("end", star + lib)
        if self.cur in self.noms:
            i = self.noms.index(self.cur)
            self.liste.selection_set(i)
            self.liste.see(i)

    # ------------------------------------------------------------ formulaire
    def choisir(self):
        sel = self.liste.curselection()
        if not sel:
            return
        self.cur = self.noms[sel[0]]
        r = self.d["acteurs"].get(self.cur, personnages.REGLAGE_ACTEUR)
        self._maj = True
        self.lbl_perso.config(text=f"👾 {self.libelle(self.cur)}")
        self.v_taille.set(r["taille"])
        self.v_vitesse.set(r["vitesse"])
        self.v_pv_on.set(r["pv"] is not None)
        self.v_pv.set(r["pv"] if r["pv"] is not None else 3)
        self.v_invisible.set(bool(r["invisible"]))
        self.v_desactive.set(bool(r["desactive"]))
        for v in (self.v_taille, self.v_vitesse):
            v._lbl.config(text=f"{v.get():g}")
        self._maj = False
        self.afficher_link()

    def lire(self):
        if self._maj or not self.cur:
            return
        try:
            pv = max(1, min(255, int(self.v_pv.get()))) if self.v_pv_on.get() else None
        except (tk.TclError, ValueError):
            pv = None
        r = {"taille": round(float(self.v_taille.get()), 2), "vitesse": round(float(self.v_vitesse.get()), 2),
             "pv": pv, "invisible": bool(self.v_invisible.get()), "desactive": bool(self.v_desactive.get())}
        if personnages.acteur_modifie(r):
            self.d["acteurs"][self.cur] = r
        else:
            self.d["acteurs"].pop(self.cur, None)

    def remettre(self):
        if self.cur:
            self.d["acteurs"].pop(self.cur, None)
            self.choisir()
            self.remplir_liste()

    def ajouter_script(self):
        """Crée scripts/<acteur>_script.cpp (s'il n'existe pas) et l'ouvre dans l'onglet Scripts."""
        if not self.cur or not getattr(self, "projet", None):
            messagebox.showinfo("Script", "Choisis d'abord un personnage dans la liste.")
            return
        f = personnages.creer_script_acteur(self.projet, self.cur)
        a = self.app
        a.lister_scripts()
        if f in a._scripts:
            i = a._scripts.index(f)
            a.liste_scr.selection_clear(0, "end")
            a.liste_scr.selection_set(i)
            a.ouvrir_script()
        for t in a.onglets.tabs():
            if "Scripts" in a.onglets.tab(t, "text"):
                a.onglets.select(t)
        a.dire(f"Script {f.name} prêt : écris ce que « {self.libelle(self.cur)} » doit faire, puis Compiler.")

    def afficher_link(self):
        l = self.d["link"]
        self._maj = True
        self.v_course.set(l["course"])
        self.v_saut.set(l["saut"])
        self.v_coeurs_on.set(l["coeurs"] is not None)
        self.v_coeurs.set(l["coeurs"] if l["coeurs"] is not None else 3)
        self.v_degats.set(int(l["degats"]))
        for v in (self.v_course, self.v_saut):
            v._lbl.config(text=f"{v.get():g}")
        self._maj = False

    def lire_link(self):
        if self._maj:
            return
        try:
            coeurs = max(3, min(20, int(self.v_coeurs.get()))) if self.v_coeurs_on.get() else None
            degats = max(1, min(10, int(self.v_degats.get())))
        except (tk.TclError, ValueError):
            coeurs, degats = None, 1
        self.d["link"] = {"course": round(float(self.v_course.get()), 2), "saut": round(float(self.v_saut.get()), 2),
                          "coeurs": coeurs, "degats": degats}

    # ------------------------------------------------------------ enregistrer / compiler
    def enregistrer(self):
        if not getattr(self, "projet", None):
            return False
        self.lire()
        self.lire_link()
        try:
            f = personnages.enregistrer(self.projet, self.d)
        except OSError as e:
            messagebox.showerror("Personnages", f"Impossible d'enregistrer : {e}")
            return False
        n = sum(1 for r in self.d["acteurs"].values() if personnages.acteur_modifie(r))
        self.app.dire(f"Personnages enregistrés ({n} modifié(s))." + ("" if f else " Rien à compiler."))
        self.remplir_liste()
        return True

    def ecrire(self, ligne):
        self.frame.after(0, lambda: (self.sortie.insert("end", ligne + "\n"), self.sortie.see("end")))

    def compiler(self, jouer):
        projet = getattr(self, "projet", None)
        if not projet or self._compile:
            return
        if not self.sources_ok:
            messagebox.showinfo("Personnages", (
                "Les réglages des personnages sont compilés dans SoH : il faut les sources de SoH (Shipwright) "
                "sur ton PC. Indique leur dossier dans sohmod.toml (sources_soh = ...).\n\n"
                "Tout le reste (textures, textes, modèles, scènes) marche sans."))
            return
        if not self.enregistrer():
            return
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
                self.frame.after(0, lambda: self.app.lancer(True, True))

        threading.Thread(target=travail, daemon=True).start()


def creer(app, notebook):
    return OngletPersonnages(app, notebook)
