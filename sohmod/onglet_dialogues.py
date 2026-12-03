"""Onglet « 🌳 Dialogues » : des conversations qui se ramifient, dessinées comme un schéma."""
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from . import createur, dialogues, quetes, scripts
from . import textes as textes_jeu

TITRE = "  🌳 Dialogues  "
LARGE, HAUT = 190, 58
COULEUR_GRAVITE = {"erreur": "#b00020", "attention": "#a05a00", "info": "#444"}


class OngletDialogues:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.d = dialogues.vide()
        self.arbre = None
        self.cur = None            # bulle choisie (dict)
        self.rep = 0               # réponse en cours d'édition (0 à 2)
        self._maj = False
        self._compile = False
        self._glisse = None
        self._page = 0
        self._ctx = None
        self.sources_ok = False

        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text=TITRE)
        self.frame = f
        self.lbl_info = ttk.Label(f, wraplength=1150, justify="left")
        self.lbl_info.pack(anchor="w", fill="x")
        corps = ttk.Frame(f)
        corps.pack(fill="both", expand=True, pady=4)

        # ---- colonne 1 : les arbres
        g = ttk.Frame(corps)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="Mes conversations :").pack(anchor="w")
        self.liste = tk.Listbox(g, width=22, height=10, activestyle="none", exportselection=False)
        self.liste.pack(fill="y")
        self.liste.bind("<<ListboxSelect>>", lambda _e: self.choisir_arbre())
        ttk.Button(g, text="➕ Nouvelle conversation", command=self.nouvel_arbre).pack(fill="x", pady=(6, 0))
        ttk.Button(g, text="✏️  Renommer", command=self.renommer).pack(fill="x", pady=2)
        ttk.Button(g, text="🗑️  Supprimer", command=self.supprimer_arbre).pack(fill="x")
        lf = ttk.LabelFrame(g, text=" Qui parle ? ", padding=4)
        lf.pack(fill="x", pady=(8, 0))
        self.v_lie = tk.StringVar(value="aucun")
        for val, txt in (("perso", "Un personnage que j'ai créé"), ("jeu", "Un PNJ du jeu (dialogue remplacé)"),
                         ("aucun", "Personne (brouillon)")):
            ttk.Radiobutton(lf, text=txt, value=val, variable=self.v_lie, command=self.changer_lie).pack(anchor="w")
        self.cb_perso = ttk.Combobox(lf, state="readonly", width=20)
        self.cb_perso.pack(anchor="w", padx=16)
        self.cb_perso.bind("<<ComboboxSelected>>", lambda _e: self.changer_lie())
        self.sp_num = ttk.Spinbox(lf, from_=1, to=20, width=4, command=self.changer_lie)
        ttk.Label(lf, text="Remplace son dialogue n° :").pack(anchor="w", padx=16)
        self.sp_num.pack(anchor="w", padx=16)
        self.sp_num.bind("<KeyRelease>", lambda _e: self.changer_lie())
        ttk.Label(lf, text="Numéro du dialogue du jeu\n(onglet Textes) :").pack(anchor="w", padx=16, pady=(4, 0))
        self.v_tid = tk.StringVar()
        e = ttk.Entry(lf, textvariable=self.v_tid, width=10)
        e.pack(anchor="w", padx=16)
        e.bind("<KeyRelease>", lambda _e: self.changer_lie())

        # ---- colonne 2 : le schéma
        m = ttk.Frame(corps, padding=(8, 0))
        m.pack(side="left", fill="both", expand=True)
        barre = ttk.Frame(m)
        barre.pack(fill="x")
        ttk.Button(barre, text="➕ Nouvelle bulle", command=self.nouvelle_bulle).pack(side="left")
        ttk.Button(barre, text="🔗 Bulle suivante", command=self.bulle_suivante).pack(side="left", padx=4)
        ttk.Button(barre, text="🏁 C'est la première", command=self.mettre_racine).pack(side="left")
        ttk.Button(barre, text="🗑️ Supprimer la bulle", command=self.supprimer_bulle).pack(side="left", padx=4)
        ttk.Label(barre, foreground="#555", text="  (glisse les bulles pour les ranger)").pack(side="left")
        self.cv = tk.Canvas(m, bg="#f4f1e8", width=760, height=430, highlightthickness=1, highlightbackground="#999",
                            scrollregion=(0, 0, 1400, 900))
        self.cv.pack(fill="both", expand=True, pady=4)
        self.cv.bind("<Button-1>", self._clic)
        self.cv.bind("<B1-Motion>", self._glisser)
        self.cv.bind("<ButtonRelease-1>", self._lacher)
        self.lbl_verif = tk.Text(m, height=5, wrap="word", state="disabled", bg="#fbfbf7", relief="flat")
        self.lbl_verif.pack(fill="x")
        for g_, c in COULEUR_GRAVITE.items():
            self.lbl_verif.tag_config(g_, foreground=c)

        # ---- colonne 3 : l'éditeur de la bulle
        r = ttk.Frame(corps)
        r.pack(side="left", fill="y")
        self.f_bulle = ttk.LabelFrame(r, text=" La bulle choisie ", padding=6)
        self.f_bulle.pack(fill="x")
        ttk.Label(self.f_bulle, foreground="#555", wraplength=330,
                  text="Écris ce que dit le personnage. Les lignes se coupent toutes seules ; une ligne vide = nouvelle boîte.").pack(anchor="w")
        self.txt = tk.Text(self.f_bulle, width=40, height=5, wrap="word")
        self.txt.pack(fill="x")
        self.txt.bind("<KeyRelease>", lambda _e: self.changer_texte())
        self.v_nb = tk.IntVar(value=0)
        bf = ttk.Frame(self.f_bulle)
        bf.pack(fill="x", pady=2)
        for val, txt in ((0, "Pas de choix"), (2, "2 réponses"), (3, "3 réponses")):
            ttk.Radiobutton(bf, text=txt, value=val, variable=self.v_nb, command=self.changer_nb).pack(side="left", padx=2)
        sf = ttk.Frame(self.f_bulle)
        sf.pack(fill="x")
        self.lbl_suite = ttk.Label(sf, text="Ensuite :")
        self.lbl_suite.pack(side="left")
        self.cb_suite = ttk.Combobox(sf, state="readonly", width=30)
        self.cb_suite.pack(side="left", padx=4)
        self.cb_suite.bind("<<ComboboxSelected>>", lambda _e: self.changer_suite())
        self.l_act = self._liste_regles(self.f_bulle, "Quand la bulle s'affiche, le jeu :", dialogues.ACTIONS, "actions_bulle")

        self.f_rep = ttk.LabelFrame(r, text=" Une réponse ", padding=6)
        self.f_rep.pack(fill="x", pady=(6, 0))
        rf = ttk.Frame(self.f_rep)
        rf.pack(fill="x")
        self.v_rep = tk.IntVar(value=0)
        self.b_rep = []
        for i in range(3):
            b = ttk.Radiobutton(rf, text=f"Réponse {i + 1}", value=i, variable=self.v_rep, command=self.choisir_rep)
            b.pack(side="left", padx=2)
            self.b_rep.append(b)
        ef = ttk.Frame(self.f_rep)
        ef.pack(fill="x", pady=2)
        ttk.Label(ef, text="Texte :").grid(row=0, column=0, sticky="w")
        self.v_rtxt = tk.StringVar()
        en = ttk.Entry(ef, textvariable=self.v_rtxt, width=24)
        en.grid(row=0, column=1, sticky="w")
        en.bind("<KeyRelease>", lambda _e: self.changer_reponse())
        ttk.Label(ef, text="Mène à :").grid(row=1, column=0, sticky="w")
        self.cb_vers = ttk.Combobox(ef, state="readonly", width=28)
        self.cb_vers.grid(row=1, column=1, sticky="w")
        self.cb_vers.bind("<<ComboboxSelected>>", lambda _e: self.changer_vers())
        ttk.Button(ef, text="➕ Créer", width=7, command=self.creer_pour_reponse).grid(row=1, column=2, padx=2)
        self.l_si = self._liste_regles(self.f_rep, "SI (sinon : « bip » et la question revient) :", dialogues.CONDITIONS, "si")
        self.l_ar = self._liste_regles(self.f_rep, "ALORS, quand on choisit cette réponse :", dialogues.ACTIONS, "actions_rep")

        pf = ttk.LabelFrame(r, text=" Aperçu dans le jeu ", padding=4)
        pf.pack(fill="x", pady=(6, 0))
        self.ap = tk.Canvas(pf, width=360, height=118, bg="#6e8fb0", highlightthickness=0)
        self.ap.pack()
        pn = ttk.Frame(pf)
        pn.pack(fill="x")
        ttk.Button(pn, text="◀", width=3, command=lambda: self._tourner_page(-1)).pack(side="left")
        self.lbl_page = ttk.Label(pn, text="")
        self.lbl_page.pack(side="left", padx=6)
        ttk.Button(pn, text="▶", width=3, command=lambda: self._tourner_page(1)).pack(side="left")

        # ---- bas : actions
        b = ttk.Frame(f)
        b.pack(fill="x")
        ttk.Button(b, text="✅ Vérifier", command=self.verifier).pack(side="left")
        ttk.Button(b, text="⚙️ Générer (textes et C++)", command=self.generer).pack(side="left", padx=4)
        self.btn_comp = ttk.Button(b, text="🔨 Compiler", command=self.compiler)
        self.btn_comp.pack(side="left")
        self.sortie = tk.Text(f, height=4, bg="#111", fg="#ddd")
        self.sortie.pack(fill="x", pady=(4, 0))

    # ------------------------------------------------------------------ petite liste de règles (SI / ALORS)
    def _liste_regles(self, parent, titre, registre, cle):
        cadre = ttk.Frame(parent)
        cadre.pack(fill="x", pady=(4, 0))
        ttk.Label(cadre, text=titre).pack(anchor="w")
        lb = tk.Listbox(cadre, height=3, width=44, activestyle="none", exportselection=False)
        lb.pack(side="left", fill="x", expand=True)
        bt = ttk.Frame(cadre)
        bt.pack(side="left", padx=2)
        ttk.Button(bt, text="➕", width=3, command=lambda: self.ajouter_regle(cle, registre)).pack()
        ttk.Button(bt, text="➖", width=3, command=lambda: self.retirer_regle(cle, lb)).pack()
        lb.cle, lb.registre = cle, registre
        return lb

    def _liste_de(self, cle):
        if cle == "actions_bulle":
            return self.cur["actions"] if self.cur else None
        if self.cur and self.cur["choix"] and self.rep < len(self.cur["choix"]):
            c = self.cur["choix"][self.rep]
            return c["si"] if cle == "si" else c["actions"]
        return None

    def _resume_regle(self, registre, r):
        ctx = self._contexte()
        t = r.get("type")
        lib = registre[t][0]
        genre = registre[t][1]
        if genre == "drapeau":
            return f"{lib} « {r.get('drapeau', '')} »"
        if genre == "gi":
            return f"{lib} : {ctx.libelle('gi', r.get('objet'))}"
        return f"{lib} : {r.get('n', 0)}"

    def ajouter_regle(self, cle, registre):
        liste = self._liste_de(cle)
        if liste is None:
            return
        fen = tk.Toplevel(self.frame)
        fen.title("Ajouter")
        fen.transient(self.frame.winfo_toplevel())
        noms = [v[0] for v in registre.values()]
        cles = list(registre)
        cb = ttk.Combobox(fen, values=noms, state="readonly", width=42)
        cb.current(0)
        cb.pack(padx=10, pady=8)
        zone = ttk.Frame(fen)
        zone.pack(padx=10, fill="x")
        champ = {}

        def maj(_e=None):
            for w in zone.winfo_children():
                w.destroy()
            genre = registre[cles[cb.current()]][1]
            if genre == "drapeau":
                ttk.Label(zone, text="Nom du drapeau (ex. a_parle_au_marchand) :").pack(anchor="w")
                v = ttk.Combobox(zone, values=self._drapeaux(), width=40)
                v.pack()
            elif genre == "gi":
                ttk.Label(zone, text="Objet :").pack(anchor="w")
                self._gi = self._contexte().objets_gi()
                v = ttk.Combobox(zone, values=[n for _, n in self._gi] or ["(sources de SoH introuvables)"], width=40,
                                 state="readonly")
                if self._gi:
                    v.current(0)
                v.pack()
            else:
                ttk.Label(zone, text="Nombre :").pack(anchor="w")
                v = ttk.Spinbox(zone, from_=-500, to=500, width=8)
                v.set(10)
                v.pack(anchor="w")
            champ["w"], champ["genre"] = v, genre

        cb.bind("<<ComboboxSelected>>", maj)
        maj()

        def ok():
            t = cles[cb.current()]
            r = {"type": t}
            g, w = champ["genre"], champ["w"]
            if g == "drapeau":
                nom = w.get().strip()
                if not nom:
                    messagebox.showinfo("Drapeau", "Donne un nom au drapeau.", parent=fen)
                    return
                r["drapeau"] = nom
            elif g == "gi":
                if not self._gi:
                    return
                r["objet"] = self._gi[w.current()][0]
            else:
                try:
                    r["n"] = int(w.get())
                except ValueError:
                    return
            liste.append(r)
            fen.destroy()
            self.sauver()
            self.afficher_bulle()

        ttk.Button(fen, text="Ajouter", command=ok).pack(pady=8)

    def retirer_regle(self, cle, lb):
        liste = self._liste_de(cle)
        sel = lb.curselection()
        if liste is not None and sel:
            del liste[sel[0]]
            self.sauver()
            self.afficher_bulle()

    def _drapeaux(self):
        noms = set(self.d.get("drapeaux", {}))
        try:
            noms |= set(quetes.charger(self.projet).get("drapeaux", {}))
        except Exception:
            pass
        return sorted(noms)

    def _contexte(self):
        if self._ctx is None:
            self._ctx = quetes.Contexte(self.projet)
        return self._ctx

    # ------------------------------------------------------------------ chargement / enregistrement
    def charger(self, projet):
        self.projet = projet
        self._ctx = None
        self.arbre = self.cur = None
        if not projet:
            return
        from . import donnees as donnees_jeu
        self.sources_ok = donnees_jeu.sources_ok(projet.conf.get("sources_soh"))
        self.lbl_info.config(
            foreground="" if self.sources_ok else "#a03000",
            text=("Dessine une conversation : chaque boîte est une bulle de dialogue, chaque flèche est la suite. Une bulle avec "
                  "choix (2 ou 3 réponses) a une flèche par réponse. Lie la conversation à un personnage que tu as créé ou à "
                  "un PNJ du jeu, puis « Générer » et compile (onglet Scripts, ou bouton ci-dessous)."
                  + ("" if self.sources_ok else "\n⚠️ Compiler demande les sources de SoH (sources_soh dans sohmod.toml).")))
        self.d = dialogues.charger(projet)
        self.remplir_liste()

    def remplir_liste(self, choisi=0):
        self.liste.delete(0, "end")
        for a in self.d["arbres"]:
            self.liste.insert("end", a["nom"])
        if self.d["arbres"]:
            self.liste.selection_set(min(choisi, len(self.d["arbres"]) - 1))
        self.choisir_arbre()

    def sauver(self):
        if self.projet and not self._maj:
            dialogues.enregistrer(self.projet, self.d)

    def choisir_arbre(self):
        sel = self.liste.curselection()
        self.arbre = self.d["arbres"][sel[0]] if sel and self.d["arbres"] else None
        self.cur = None
        self._maj = True
        persos = [p["nom"] for p in createur.charger_tous(self.projet)] if self.projet else []
        self.cb_perso.config(values=persos)
        if self.arbre:
            lie = self.arbre["lie"]
            self.v_lie.set(lie["type"])
            self.cb_perso.set(lie.get("perso", ""))
            self.sp_num.set(lie.get("numero", 1))
            self.v_tid.set(str(lie.get("texte_id") or ""))
            self.cur = dialogues.noeud(self.arbre, self.arbre["racine"])
        self._maj = False
        self.rep = 0
        self.v_rep.set(0)
        self.dessiner()
        self.afficher_bulle()
        self.verifier(silencieux=True)

    # ------------------------------------------------------------------ arbres
    def nouvel_arbre(self):
        if not self.projet:
            return
        nom = simpledialog.askstring("Nouvelle conversation", "Nom de la conversation :", parent=self.frame,
                                     initialvalue="Nouvelle conversation")
        if not nom:
            return
        self.d["arbres"].append(dialogues.nouvel_arbre(nom))
        self.sauver()
        self.remplir_liste(len(self.d["arbres"]) - 1)

    def renommer(self):
        if not self.arbre:
            return
        nom = simpledialog.askstring("Renommer", "Nouveau nom :", parent=self.frame, initialvalue=self.arbre["nom"])
        if nom:
            self.arbre["nom"] = nom
            self.sauver()
            self.remplir_liste(self.liste.curselection()[0])

    def supprimer_arbre(self):
        if self.arbre and messagebox.askyesno("Supprimer", f"Supprimer « {self.arbre['nom']} » ?", parent=self.frame):
            self.d["arbres"].remove(self.arbre)
            self.sauver()
            self.remplir_liste()

    def changer_lie(self):
        if not self.arbre or self._maj:
            return
        lie = self.arbre["lie"]
        lie["type"] = self.v_lie.get()
        lie["perso"] = self.cb_perso.get()
        try:
            lie["numero"] = max(1, int(self.sp_num.get()))
        except ValueError:
            lie["numero"] = 1
        try:
            lie["texte_id"] = int(self.v_tid.get(), 0) if self.v_tid.get().strip() else 0
        except ValueError:
            lie["texte_id"] = 0
        self.sauver()

    # ------------------------------------------------------------------ bulles
    def _libelle(self, ident):
        n = dialogues.noeud(self.arbre, ident) if self.arbre else None
        return f"« {dialogues.resume(n, 28)} »" if n else "(fin de la conversation)"

    def nouvelle_bulle(self, x=None, y=None, texte="Nouvelle bulle"):
        if not self.arbre:
            return None
        if x is None:
            x = 40 + 30 * (len(self.arbre["noeuds"]) % 6)
            y = 330 + 20 * (len(self.arbre["noeuds"]) % 4)
        n = dialogues.nouveau_noeud(texte, x, y)
        self.arbre["noeuds"].append(n)
        self.cur = n
        self.sauver()
        self.dessiner()
        self.afficher_bulle()
        return n

    def bulle_suivante(self):
        """Crée une bulle à droite de la bulle choisie et la relie (suite, ou première réponse libre)."""
        if not self.cur:
            return
        c = self.cur
        n = dialogues.nouveau_noeud("Et ensuite...", c["x"] + LARGE + 70, c["y"] + (self.rep * 80 if c["choix"] else 0))
        if c["choix"]:
            libres = [i for i, r in enumerate(c["choix"]) if not r["vers"]]
            i = libres[0] if libres else self.rep
            c["choix"][i]["vers"] = n["id"]
        else:
            c["suite"] = n["id"]
        self.arbre["noeuds"].append(n)
        self.cur = n
        self.sauver()
        self.dessiner()
        self.afficher_bulle()

    def creer_pour_reponse(self):
        if not self.cur or not self.cur["choix"]:
            return
        n = dialogues.nouveau_noeud("Réponse...", self.cur["x"] + LARGE + 70, self.cur["y"] + self.rep * 80)
        self.cur["choix"][self.rep]["vers"] = n["id"]
        self.arbre["noeuds"].append(n)
        self.sauver()
        self.dessiner()
        self.afficher_bulle()

    def mettre_racine(self):
        if self.cur:
            self.arbre["racine"] = self.cur["id"]
            self.sauver()
            self.dessiner()

    def supprimer_bulle(self):
        if not (self.arbre and self.cur):
            return
        if len(self.arbre["noeuds"]) <= 1:
            messagebox.showinfo("Bulle", "Une conversation a besoin d'au moins une bulle.", parent=self.frame)
            return
        i = self.cur["id"]
        self.arbre["noeuds"].remove(self.cur)
        for n in self.arbre["noeuds"]:
            if n.get("suite") == i:
                n["suite"] = None
            for c in n["choix"]:
                if c["vers"] == i:
                    c["vers"] = None
        if self.arbre["racine"] == i:
            self.arbre["racine"] = self.arbre["noeuds"][0]["id"]
        self.cur = None
        self.sauver()
        self.dessiner()
        self.afficher_bulle()

    # ------------------------------------------------------------------ édition de la bulle choisie
    def afficher_bulle(self):
        n = self.cur
        self._maj = True
        ok = n is not None
        for w in (self.txt, self.cb_suite, self.cb_vers):
            w.config(state="normal" if ok else "disabled")
        self.txt.delete("1.0", "end")
        for lb in (self.l_act, self.l_si, self.l_ar):
            lb.delete(0, "end")
        if ok:
            self.txt.insert("1.0", n["texte"])
            self.v_nb.set(len(n["choix"]))
            cibles = [x for x in self.arbre["noeuds"] if x is not n]
            self._cibles = [None] + [x["id"] for x in cibles]
            noms = ["(fin de la conversation)"] + [self._libelle(x["id"]) for x in cibles]
            self.cb_suite.config(values=noms, state="readonly" if not n["choix"] else "disabled")
            self.cb_vers.config(values=noms)
            self.cb_suite.current(self._cibles.index(n["suite"]) if n.get("suite") in self._cibles else 0)
            for r in n["actions"]:
                self.l_act.insert("end", self._resume_regle(dialogues.ACTIONS, r))
            nc = len(n["choix"])
            for i, b in enumerate(self.b_rep):
                b.config(state="normal" if i < nc else "disabled")
            for w in self.f_rep.winfo_children():
                pass
            self.rep = min(self.rep, max(nc - 1, 0))
            self.v_rep.set(self.rep)
            if nc:
                c = n["choix"][self.rep]
                self.v_rtxt.set(c["reponse"])
                v = c["vers"] if c["vers"] in self._cibles else None
                self.cb_vers.current(self._cibles.index(v))
                for r in c["si"]:
                    self.l_si.insert("end", self._resume_regle(dialogues.CONDITIONS, r))
                for r in c["actions"]:
                    self.l_ar.insert("end", self._resume_regle(dialogues.ACTIONS, r))
            else:
                self.v_rtxt.set("")
                self.cb_vers.set("")
        else:
            self.v_nb.set(0)
            self.cb_suite.set("")
            self.cb_vers.set("")
        self._maj = False
        self._page = 0
        self.apercu()

    def changer_texte(self):
        if self.cur and not self._maj:
            self.cur["texte"] = self.txt.get("1.0", "end-1c")
            self.sauver()
            self.apercu()
            self.dessiner()

    def changer_nb(self):
        if self.cur and not self._maj:
            dialogues.ajouter_choix(self.cur, self.v_nb.get())
            self.rep = 0
            self.sauver()
            self.dessiner()
            self.afficher_bulle()

    def changer_suite(self):
        if self.cur and not self._maj and not self.cur["choix"]:
            self.cur["suite"] = self._cibles[self.cb_suite.current()]
            self.sauver()
            self.dessiner()
            self.verifier(silencieux=True)

    def choisir_rep(self):
        self.rep = self.v_rep.get()
        self.afficher_bulle()

    def changer_reponse(self):
        if self.cur and self.cur["choix"] and not self._maj:
            self.cur["choix"][self.rep]["reponse"] = self.v_rtxt.get()
            self.sauver()
            self.apercu()
            self.dessiner()

    def changer_vers(self):
        if self.cur and self.cur["choix"] and not self._maj:
            self.cur["choix"][self.rep]["vers"] = self._cibles[self.cb_vers.current()]
            self.sauver()
            self.dessiner()
            self.verifier(silencieux=True)

    # ------------------------------------------------------------------ le schéma
    def _pos_ports(self, n):
        """-> liste des points de départ des flèches de la bulle : [(x, y, étiquette, id visé)]"""
        x, y = n["x"], n["y"]
        if n["choix"]:
            k = len(n["choix"])
            return [(x + LARGE, y + 14 + i * (HAUT - 20) / max(k - 1, 1) if k > 1 else y + HAUT / 2, c["reponse"], c["vers"])
                    for i, c in enumerate(n["choix"])]
        return [(x + LARGE, y + HAUT / 2, "", n["suite"])] if n.get("suite") else []

    def dessiner(self):
        cv = self.cv
        cv.delete("all")
        if not self.arbre:
            cv.create_text(380, 200, text="Crée une conversation à gauche.", fill="#666")
            return
        for n in self.arbre["noeuds"]:
            for (px, py, etiq, vers) in self._pos_ports(n):
                cible = dialogues.noeud(self.arbre, vers) if vers else None
                if cible:
                    tx, ty = cible["x"], cible["y"] + HAUT / 2
                    cv.create_line(px, py, px + 25, py, (px + tx) / 2, (py + ty) / 2, tx - 25, ty, tx, ty, smooth=True,
                                   arrow="last", width=2, fill="#3a6ea5")
                else:
                    cv.create_line(px, py, px + 22, py, fill="#999", dash=(3, 2))
                    cv.create_text(px + 24, py, text="⏹", anchor="w", fill="#999")
                if etiq:
                    cv.create_text(px - 4, py, text=etiq[:14], anchor="e", fill="#7a4a00", font=("TkDefaultFont", 8, "bold"))
        for n in self.arbre["noeuds"]:
            x, y = n["x"], n["y"]
            choisi = n is self.cur
            racine = n["id"] == self.arbre["racine"]
            cv.create_rectangle(x, y, x + LARGE, y + HAUT, fill="#fff8d8" if choisi else "#ffffff",
                                outline="#d4572b" if choisi else ("#2c8a3a" if racine else "#555"), width=3 if (choisi or racine) else 1,
                                tags=("noeud", n["id"]))
            k = len(n["choix"])
            cv.create_text(x + 6, y + 4, anchor="nw", width=LARGE - (70 if k else 12), text=dialogues.resume(n, 48), tags=("noeud", n["id"]),
                           font=("TkDefaultFont", 9))
            if racine:
                cv.create_text(x + 4, y - 9, anchor="w", text="🏁 départ", fill="#2c8a3a", font=("TkDefaultFont", 8))
            if k:
                cv.create_text(x + LARGE - 4, y - 9, anchor="e", text=f"❓ {k} choix", fill="#7a4a00", font=("TkDefaultFont", 8))
            if n["actions"] or any(c["actions"] or c["si"] for c in n["choix"]):
                cv.create_text(x + LARGE - 4, y + HAUT - 3, anchor="se", text="⚙", fill="#666")

    def _noeud_sous(self, x, y):
        for t in reversed(self.arbre["noeuds"] if self.arbre else []):
            if t["x"] <= x <= t["x"] + LARGE and t["y"] <= y <= t["y"] + HAUT:
                return t
        return None

    def _clic(self, e):
        if not self.arbre:
            return
        x, y = self.cv.canvasx(e.x), self.cv.canvasy(e.y)
        n = self._noeud_sous(x, y)
        self._glisse = (n, x - n["x"], y - n["y"]) if n else None
        if n is not self.cur:
            self.cur = n
            self.rep = 0
            self.dessiner()
            self.afficher_bulle()

    def _glisser(self, e):
        if self._glisse:
            n, dx, dy = self._glisse
            n["x"] = max(0, self.cv.canvasx(e.x) - dx)
            n["y"] = max(14, self.cv.canvasy(e.y) - dy)
            self.dessiner()

    def _lacher(self, _e):
        if self._glisse:
            self._glisse = None
            self.sauver()

    # ------------------------------------------------------------------ aperçu de la bulle du jeu
    def _tourner_page(self, s):
        self._page += s
        self.apercu()

    def apercu(self):
        ap = self.ap
        ap.delete("all")
        if not self.cur:
            self.lbl_page.config(text="")
            return
        try:
            pages, reps = dialogues.bulles_apercu(self.cur)
            err = None
        except textes_jeu.ErreurTexte as e:
            pages, reps, err = [[str(e).split(" : ", 1)[-1]]], [], True
        self._page = max(0, min(self._page, len(pages) - 1))
        derniere = self._page == len(pages) - 1
        # la boîte du jeu : fond sombre arrondi, texte blanc
        ap.create_rectangle(10, 8, 350, 110, fill="#101820", outline="#d8d0b0", width=3)
        lignes = pages[self._page]
        y = 14
        for ligne in lignes:
            ap.create_text(22, y, anchor="nw", text=ligne, fill="#ff9090" if err else "#ffffff", font=("Courier", 11, "bold"))
            y += 18
        if derniere and reps:
            y = 14 + 18 * 2 if len(reps) == 2 else 14 + 18
            for i, r in enumerate(reps):
                ap.create_text(36, y, anchor="nw", text=r, fill="#58d870", font=("Courier", 11, "bold"))
                if i == 0:
                    ap.create_text(22, y, anchor="nw", text="▸", fill="#58d870", font=("Courier", 11, "bold"))
                y += 18
        elif not derniere or self.cur.get("suite"):
            ap.create_text(338, 100, anchor="se", text="▼", fill="#80c0ff")
        self.lbl_page.config(text=f"boîte {self._page + 1} / {len(pages)}")

    # ------------------------------------------------------------------ vérifier, générer, compiler
    def _verifs(self):
        return dialogues.verifier_tout(self.projet, self.d) if self.projet else []

    def verifier(self, silencieux=False):
        t = self.lbl_verif
        t.config(state="normal")
        t.delete("1.0", "end")
        v = self._verifs() if self.arbre or not silencieux else []
        mien = [x for x in v if not self.arbre or x[1].startswith(f"[{self.arbre['nom']}]")]
        if not mien:
            t.insert("end", "✅ Rien à signaler." if self.arbre else "", "info")
        for g, txt in mien:
            t.insert("end", {"erreur": "❌ ", "attention": "⚠️ ", "info": "ℹ️ "}[g] + txt + "\n", g)
        t.config(state="disabled")

    def generer(self):
        if not self.projet:
            return
        try:
            if dialogues.attribuer_ids(self.projet, self.d):
                pass
            ecrits, av = dialogues.generer(self.projet, self.d)
            self.d = dialogues.charger(self.projet)
        except Exception as e:
            messagebox.showerror("Dialogues", str(e), parent=self.frame)
            return
        self.ecrire("✅ Fichiers écrits : " + ", ".join(f.name for f in ecrits) if ecrits else "Rien à écrire.")
        for a in av:
            self.ecrire("⚠️ " + a)
        self.ecrire("Les textes sont ajoutés au mod quand tu fabriques le mod (bouton Fabriquer).")

    def ecrire(self, ligne):
        self.frame.after(0, lambda: (self.sortie.insert("end", ligne + "\n"), self.sortie.see("end")))

    def compiler(self):
        projet = self.projet
        if not projet or self._compile:
            return
        if not self.sources_ok:
            messagebox.showinfo("Compiler", "Il faut les sources de SoH (sources_soh dans sohmod.toml).")
            return
        self.generer()
        self._compile = True

        def travail():
            try:
                scripts.compiler(projet, self.ecrire)
            except Exception as e:
                self.ecrire(f"❌ {e}")
            self._compile = False

        threading.Thread(target=travail, daemon=True).start()


def creer(app, notebook):
    return OngletDialogues(app, notebook)
