"""Onglet « 🗺️ Mes lieux » : construire un monde entier (village, forêt, donjon...) et voir comment tout est relié.

À gauche la liste des lieux ; à droite les réglages du lieu choisi ; en bas le GRAPHE DES LIEUX : une boîte par lieu,
une flèche par sortie. Clique sur une flèche pour changer où elle mène.
"""
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import debug, lieux

L_BOITE, H_BOITE = 150, 46


class _Mondes:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.cadre = ttk.Frame(notebook, padding=8)
        notebook.add(self.cadre, text="🗺️ Mes lieux")
        self._noeuds, self._aretes = {}, []
        self._glisse = None
        self._construire()

    # ------------------------------------------------------------------ interface
    def _construire(self):
        haut = ttk.Frame(self.cadre)
        haut.pack(fill="x")
        gauche = ttk.LabelFrame(haut, text="Mes lieux", padding=6)
        gauche.pack(side="left", fill="y")
        self.liste = tk.Listbox(gauche, width=28, height=9, exportselection=False)
        self.liste.pack(fill="y")
        self.liste.bind("<<ListboxSelect>>", lambda e: self._choisir())
        b = ttk.Frame(gauche)
        b.pack(fill="x", pady=(4, 0))
        ttk.Button(b, text="➕ Nouveau", command=self.nouveau).grid(row=0, column=0, sticky="ew")
        ttk.Button(b, text="📑 Dupliquer", command=self.dupliquer).grid(row=0, column=1, sticky="ew")
        ttk.Button(b, text="✏️ Renommer", command=self.renommer).grid(row=1, column=0, sticky="ew")
        ttk.Button(b, text="🗑️ Supprimer", command=self.supprimer).grid(row=1, column=1, sticky="ew")

        droite = ttk.LabelFrame(haut, text="Le lieu choisi", padding=8)
        droite.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.var_titre = tk.StringVar(value="Choisis ou crée un lieu à gauche.")
        ttk.Label(droite, textvariable=self.var_titre, font=("TkDefaultFont", 12, "bold")).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(droite, text="Ambiance :").grid(row=1, column=0, sticky="w", pady=2)
        self.var_amb = tk.StringVar()
        self.cb_amb = ttk.Combobox(droite, textvariable=self.var_amb, state="readonly", width=26,
                                   values=[v[0] for v in lieux.AMBIANCES.values()])
        self.cb_amb.grid(row=1, column=1, sticky="w")
        self.cb_amb.bind("<<ComboboxSelected>>", lambda e: self._sauver_reglages())
        ttk.Label(droite, text="Musique :").grid(row=1, column=2, sticky="e", padx=(10, 2))
        self.var_mus = tk.StringVar()
        self.cb_mus = ttk.Combobox(droite, textvariable=self.var_mus, state="readonly", width=24, values=list(lieux.MUSIQUES))
        self.cb_mus.grid(row=1, column=3, sticky="w")
        self.cb_mus.bind("<<ComboboxSelected>>", lambda e: self._sauver_reglages())
        ttk.Label(droite, text="Heure :").grid(row=2, column=0, sticky="w", pady=2)
        self.var_heure = tk.StringVar()
        self.cb_heure = ttk.Combobox(droite, textvariable=self.var_heure, state="readonly", width=26,
                                     values=["Celle de l'ambiance"] + [f"{h} h" for h in range(24)])
        self.cb_heure.grid(row=2, column=1, sticky="w")
        self.cb_heure.bind("<<ComboboxSelected>>", lambda e: self._sauver_reglages())
        self.var_info = tk.StringVar()
        ttk.Label(droite, textvariable=self.var_info, wraplength=520, justify="left").grid(row=3, column=0, columnspan=4, sticky="w", pady=4)
        bb = ttk.Frame(droite)
        bb.grid(row=4, column=0, columnspan=4, sticky="w")
        ttk.Button(bb, text="🧊 Ouvrir dans Blender", command=self.ouvrir_blender).pack(side="left")
        ttk.Button(bb, text="📥 Importer un niveau (FBX / OBJ / GLB)…", command=self.importer).pack(side="left", padx=4)
        ttk.Button(bb, text="🎮 Tester ce lieu", command=self.tester).pack(side="left")
        ttk.Button(bb, text="🚪 Relier une porte du jeu…", command=self.relier_porte_jeu).pack(side="left", padx=4)
        ttk.Label(droite, text="Entrées :").grid(row=5, column=0, sticky="nw", pady=(6, 0))
        self.var_entrees = tk.StringVar()
        ttk.Label(droite, textvariable=self.var_entrees, wraplength=520, justify="left").grid(row=5, column=1, columnspan=3, sticky="w", pady=(6, 0))

        self.var_diag = tk.StringVar()
        ttk.Label(self.cadre, textvariable=self.var_diag, foreground="#a05000", wraplength=980, justify="left").pack(fill="x", pady=(6, 0))
        bas = ttk.LabelFrame(self.cadre, text="Le graphe de mes lieux — clique sur une flèche pour changer sa destination, "
                                              "glisse une boîte pour la ranger", padding=4)
        bas.pack(fill="both", expand=True, pady=(6, 0))
        self.toile = tk.Canvas(bas, background="#fafaf5", height=300, scrollregion=(0, 0, 1400, 900))
        sx = ttk.Scrollbar(bas, orient="horizontal", command=self.toile.xview)
        sy = ttk.Scrollbar(bas, orient="vertical", command=self.toile.yview)
        self.toile.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
        sx.pack(side="bottom", fill="x")
        sy.pack(side="right", fill="y")
        self.toile.pack(fill="both", expand=True)
        self.toile.bind("<ButtonPress-1>", self._appui)
        self.toile.bind("<B1-Motion>", self._glisser)
        self.toile.bind("<ButtonRelease-1>", self._relacher)

    # ------------------------------------------------------------------ contrat
    def charger(self, projet):
        self.projet = projet
        self.rafraichir()
        self._empreinte = self._etat_fichiers()
        if not getattr(self, "_surveille", False):
            self._surveille = True
            self.cadre.after(2000, self._surveiller)

    def _etat_fichiers(self):
        """dates des fichiers des lieux (export Blender, réglages) : sert à voir qu'un Ctrl+S a eu lieu"""
        if not self.projet:
            return ()
        d = self.projet.dossier / "lieux"
        if not d.is_dir():
            return ()
        out = []
        for f in sorted(d.glob("*/*.json")):
            try:
                out.append((str(f), f.stat().st_mtime))
            except OSError:
                pass
        return tuple(out)

    def _surveiller(self):
        """le graphe se met à jour tout seul quand Blender enregistre un lieu (Ctrl+S)"""
        try:
            e = self._etat_fichiers()
            if e != getattr(self, "_empreinte", None):
                self._empreinte = e
                self.rafraichir()
                self.app.dire("Mes lieux : mis à jour (enregistré depuis Blender).")
        except Exception:
            pass
        self.cadre.after(2000, self._surveiller)

    def _lieux(self):
        return lieux.charger_tous(self.projet) if self.projet else {}

    def rafraichir(self, choisir=None):
        tous = self._lieux()
        self._slugs = list(tous)
        courant = choisir or self._courant()
        self.liste.delete(0, "end")
        for sl in self._slugs:
            exp = lieux.exporte(self.projet, sl)
            n = len(exp["salles"]) if exp else 0
            self.liste.insert("end", f"{tous[sl].get('nom', sl)}   ({n} salle{'s' if n > 1 else ''})" if exp else
                              f"{tous[sl].get('nom', sl)}   (pas encore exporté)")
        if courant in self._slugs:
            self.liste.selection_set(self._slugs.index(courant))
        self._choisir()
        self.dessiner()

    def _courant(self):
        sel = self.liste.curselection() if hasattr(self, "liste") else ()
        return self._slugs[sel[0]] if sel and sel[0] < len(getattr(self, "_slugs", [])) else None

    def _choisir(self):
        sl = self._courant()
        if not sl or not self.projet:
            self.var_titre.set("Choisis ou crée un lieu à gauche." if self.projet else "Ouvre d'abord un mod.")
            self.var_info.set("")
            self.var_entrees.set("")
            return
        l = self._lieux()[sl]
        self.var_titre.set(l.get("nom", sl))
        self.var_amb.set(lieux.AMBIANCES.get(l.get("ambiance"), lieux.AMBIANCES["exterieur"])[0])
        mus = next((n for n, v in lieux.MUSIQUES.items() if v == l.get("musique")), "Celle de l'ambiance")
        self.var_mus.set(mus)
        self.var_heure.set("Celle de l'ambiance" if l.get("heure") is None else f"{l['heure']} h")
        exp = lieux.exporte(self.projet, sl)
        casier = l.get("casier")
        self.var_info.set(f"Casier : {casier} (les lieux qui partagent un casier partagent coffres et interrupteurs). "
                          + (f"{len(exp['salles'])} salle(s), {len(exp.get('sorties', []))} sortie(s)." if exp else
                             "Ouvre-le dans Blender : construis, puis Ctrl+S pour l'exporter."))
        self.var_entrees.set(", ".join(f"n°{i + 1} « {n} »" for i, n in lieux.entrees_du_lieu(self.projet, sl)) or "(aucune pour l'instant)")

    def _sauver_reglages(self):
        sl = self._courant()
        if not sl:
            return
        l = self._lieux()[sl]
        l["ambiance"] = next((k for k, v in lieux.AMBIANCES.items() if v[0] == self.var_amb.get()), l.get("ambiance"))
        l["musique"] = lieux.MUSIQUES.get(self.var_mus.get())
        h = self.var_heure.get()
        l["heure"] = None if h.startswith("Celle") or not h else int(h.split()[0])
        lieux.enregistrer(self.projet, l)

    def _diagnostic(self):
        try:
            msgs = lieux.diagnostiquer(self.projet)
        except Exception as e:  # archive du jeu absente...
            msgs = [str(e)]
        self.var_diag.set("⚠ " + "\n⚠ ".join(msgs[:6]) if msgs else "")

    # ------------------------------------------------------------------ actions
    def _besoin_projet(self):
        if not self.projet:
            messagebox.showinfo("Mes lieux", "Ouvre d'abord un mod (en haut de la fenêtre).")
            return False
        return True

    def nouveau(self):
        """Fenêtre « Nouveau lieu » : nom + modèle de départ (prairie, lac, forêt, village, montagne, vide)."""
        if not self._besoin_projet():
            return
        from . import paysage_modeles as PM
        w = tk.Toplevel(self.cadre)
        w.title("Nouveau lieu")
        w.transient(self.cadre.winfo_toplevel())
        w.resizable(False, False)
        f = ttk.Frame(w, padding=14)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Nom du lieu :", font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
        var_nom = tk.StringVar()
        e = ttk.Entry(f, textvariable=var_nom, width=44)
        e.pack(anchor="w", fill="x", pady=(2, 10))
        e.focus_set()
        ttk.Label(f, text="Pour commencer :", font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
        var_mod = tk.StringVar(value="prairie" if "prairie" in PM.MODELES else next(iter(PM.MODELES)))
        icones = {"vide": "⬜", "prairie": "🌾", "lac": "🏞️", "foret": "🌲", "village": "🏘️", "montagne": "⛰️"}
        grille = ttk.Frame(f)
        grille.pack(fill="x", pady=4)
        for i, (cle, (nom, _amb, desc)) in enumerate(PM.MODELES.items()):
            carte = ttk.Frame(grille, padding=6, relief="groove", borderwidth=1)
            carte.grid(row=i // 2, column=i % 2, sticky="nsew", padx=4, pady=4)
            ttk.Radiobutton(carte, text=f"{icones.get(cle, '🗺️')}  {nom}", value=cle, variable=var_mod).pack(anchor="w")
            lbl = ttk.Label(carte, text=desc, wraplength=260, foreground="#777")
            lbl.pack(anchor="w", padx=(22, 0))
            for wd in (carte, lbl):  # clic n'importe où sur la carte = choisir
                wd.bind("<Button-1>", lambda _e, c=cle: var_mod.set(c))
        grille.columnconfigure(0, weight=1)
        grille.columnconfigure(1, weight=1)
        var_ouvrir = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="Ouvrir tout de suite dans Blender", variable=var_ouvrir).pack(anchor="w", pady=(8, 0))
        bas = ttk.Frame(f)
        bas.pack(fill="x", pady=(10, 0))

        def creer(_e=None):
            nom = var_nom.get().strip()
            if not nom:
                e.focus_set()
                return
            try:
                l = lieux.nouveau(self.projet, nom, modele=var_mod.get())
            except ValueError as err:
                messagebox.showwarning("Mes lieux", str(err), parent=w)
                return
            w.destroy()
            self.rafraichir(l["slug"])
            self.app.dire(f"Lieu « {nom} » créé ({PM.MODELES[var_mod.get()][0]}).")
            if var_ouvrir.get():
                self.ouvrir_blender()

        ttk.Button(bas, text="Annuler", command=w.destroy).pack(side="right")
        ttk.Button(bas, text="✨ Créer le lieu", command=creer).pack(side="right", padx=6)
        w.bind("<Return>", creer)
        w.bind("<Escape>", lambda _e: w.destroy())
        w.grab_set()

    def dupliquer(self):
        sl = self._courant()
        if not sl:
            return
        nom = simpledialog.askstring("Dupliquer", "Nom de la copie :", initialvalue=self._lieux()[sl].get("nom", sl) + " 2",
                                     parent=self.cadre)
        if nom and nom.strip():
            self.rafraichir(lieux.dupliquer(self.projet, sl, nom.strip())["slug"])

    def renommer(self):
        sl = self._courant()
        if not sl:
            return
        nom = simpledialog.askstring("Renommer", "Nouveau nom :", initialvalue=self._lieux()[sl].get("nom", sl), parent=self.cadre)
        if nom and nom.strip():
            lieux.renommer(self.projet, sl, nom.strip())
            self.rafraichir(sl)

    def supprimer(self):
        sl = self._courant()
        if sl and messagebox.askyesno("Supprimer", f"Supprimer « {self._lieux()[sl].get('nom', sl)} » pour de bon ?\n"
                                                    "(Les flèches qui y menaient seront enlevées.)"):
            lieux.supprimer(self.projet, sl)
            self.rafraichir()

    def ouvrir_blender(self):
        sl = self._courant()
        if not sl:
            messagebox.showinfo("Mes lieux", "Choisis un lieu dans la liste.")
            return
        try:
            lieux.ouvrir_blender(self.projet, sl)
            self.app.dire("Blender s'ouvre. Construis ton lieu, puis Ctrl+S : il est exporté. Reviens ici ensuite (🔄 en cliquant sur le lieu).")
        except Exception as e:
            self.app.dire(f"Impossible d'ouvrir Blender : {e}")

    def importer(self):
        sl = self._courant()
        if not sl:
            messagebox.showinfo("Mes lieux", "Choisis (ou crée) un lieu dans la liste : le niveau sera importé dedans.")
            return
        f = filedialog.askopenfilename(title="Un niveau 3D", filetypes=[("Niveau 3D", "*.fbx *.obj *.glb *.gltf"), ("Tous", "*")])
        if f:
            try:
                lieux.ouvrir_blender(self.projet, sl, importer=f)
                self.app.dire("Blender importe le niveau. Renomme les matériaux (herbe, eau, lave...) puis Ctrl+S.")
            except Exception as e:
                self.app.dire(f"Import impossible : {e}")

    def tester(self):
        sl = self._courant()
        if not sl:
            messagebox.showinfo("Mes lieux", "Choisis un lieu dans la liste.")
            return
        if lieux.exporte(self.projet, sl) is None:
            messagebox.showinfo("Mes lieux", "Ce lieu n'a pas encore été exporté : ouvre-le dans Blender puis fais Ctrl+S.")
            return
        entrees = lieux.entrees_du_lieu(self.projet, sl)
        e = 0
        if len(entrees) > 1:
            choix = simpledialog.askinteger("Entrée", "Par quelle entrée ? " + ", ".join(f"{i + 1} = {n}" for i, n in entrees),
                                            parent=self.cadre, minvalue=1, maxvalue=len(entrees))
            if not choix:
                return
            e = entrees[choix - 1][0]
        try:
            self.projet.ressources()  # écrit scripts/lieux_auto.cpp à jour
            num = lieux.preparer_test(self.projet, sl, e)
        except Exception as ex:
            self.app.dire(f"Impossible de préparer le test : {ex}")
            return
        from . import createur
        if createur.a_recompiler(self.projet):
            messagebox.showinfo("Il faut recompiler SoH", "Les lieux utilisent un petit morceau de C++ (scripts/lieux_auto.cpp) "
                                "qui n'est pas encore dans ton SoH. Va dans l'onglet 📜 Scripts, clique sur « Compiler », "
                                "puis reviens tester.")
        debug.preparer(self.projet.soh, num, "enfant", 1, 12, True, extra={"lieu": sl, "depart": e})
        self.app.lancer(True, True, garder_debug=True)

    def relier_porte_jeu(self):
        """Une porte du jeu d'origine mène à un de tes lieux."""
        if not self._besoin_projet():
            return
        tous = self._lieux()
        if not tous:
            messagebox.showinfo("Mes lieux", "Crée d'abord un lieu.")
            return
        sources = self.projet.conf.get("sources_soh") or "~/Documents/Zelda/soh"
        sc = lieux.scenes_jeu(sources)
        noms = {f"{lieux.nom_scene_jeu(sources, c)}  [{d}]": d for d, c in sc.items()}
        fen = tk.Toplevel(self.cadre)
        fen.title("Relier une porte du jeu")
        fen.transient(self.cadre.winfo_toplevel())
        ttk.Label(fen, text="Dans quelle zone du jeu ?").grid(row=0, column=0, sticky="w", padx=8, pady=(8, 2))
        v_sc = tk.StringVar()
        ttk.Combobox(fen, textvariable=v_sc, values=sorted(noms), state="readonly", width=44).grid(row=1, column=0, padx=8)
        ttk.Label(fen, text="Quelle sortie de cette zone ? (numéro : 0 = la première ; essaie)").grid(row=2, column=0, sticky="w", padx=8, pady=(8, 2))
        v_n = tk.IntVar(value=0)
        ttk.Spinbox(fen, from_=0, to=30, textvariable=v_n, width=5).grid(row=3, column=0, sticky="w", padx=8)
        ttk.Label(fen, text="Elle mène vers :").grid(row=4, column=0, sticky="w", padx=8, pady=(8, 2))
        v_l = tk.StringVar()
        etiq = {f"{l.get('nom', s)}": s for s, l in tous.items()}
        ttk.Combobox(fen, textvariable=v_l, values=list(etiq), state="readonly", width=44).grid(row=5, column=0, padx=8)

        def ok():
            if not v_sc.get() or not v_l.get():
                return
            liens = lieux.liens_jeu(self.projet)
            liens = [x for x in liens if not (x["scene"] == noms[v_sc.get()] and x["sortie"] == v_n.get())]
            liens.append({"scene": noms[v_sc.get()], "sortie": int(v_n.get()), "lieu": etiq[v_l.get()], "entree": 0})
            lieux.enregistrer_liens_jeu(self.projet, liens)
            fen.destroy()
            self.dessiner()
        ttk.Button(fen, text="OK", command=ok).grid(row=6, column=0, pady=10)

    # ------------------------------------------------------------------ le graphe
    def dessiner(self):
        t = self.toile
        t.delete("all")
        self._noeuds, self._aretes = {}, []
        if not self.projet:
            return
        self._diagnostic()
        try:
            g = lieux.graphe(self.projet)
        except Exception as e:
            t.create_text(20, 20, anchor="nw", text=f"Graphe impossible : {e}")
            return
        # position : celle du lieu ; les lieux du jeu d'origine sont rangés à droite
        n_jeu = 0
        for n in g["noeuds"]:
            if n["pos"] is None:
                n["pos"] = [900, 60 + n_jeu * 80]
                n_jeu += 1
            self._noeuds[n["id"]] = n
        # flèches d'abord (sous les boîtes)
        paires = {}
        for a in g["aretes"]:
            if a["vers"] is None or a["vers"] not in self._noeuds or a["de"] not in self._noeuds:
                continue
            k = tuple(sorted((a["de"], a["vers"])))
            decal = paires.get(k, 0)
            paires[k] = decal + 1
            self._fleche(a, decal)
        for n in g["noeuds"]:
            x, y = n["pos"]
            jeu = n["type"] == "jeu"
            couleur = "#dfe9f7" if jeu else ("#e4f4dc" if n.get("exporte") else "#f6e8c8")
            r = t.create_rectangle(x, y, x + L_BOITE, y + H_BOITE, fill=couleur, outline="#556", width=2,
                                   tags=("boite", f"noeud:{n['id']}"))
            t.create_text(x + L_BOITE / 2, y + H_BOITE / 2, text=("🎮 " if jeu else "📍 ") + n["nom"], width=L_BOITE - 10,
                          tags=("boite", f"noeud:{n['id']}"))
        t.configure(scrollregion=t.bbox("all") or (0, 0, 1000, 500))

    def _centre(self, nid):
        x, y = self._noeuds[nid]["pos"]
        return x + L_BOITE / 2, y + H_BOITE / 2

    def _fleche(self, a, decal):
        t = self.toile
        x1, y1 = self._centre(a["de"])
        x2, y2 = self._centre(a["vers"])
        idx = len(self._aretes)
        self._aretes.append(a)
        tags = ("arete", f"arete:{idx}")
        if a["de"] == a["vers"]:  # boucle
            x, y = x1 + L_BOITE / 2 - 10, y1 - H_BOITE / 2
            t.create_line(x - 20, y, x - 20, y - 30 - decal * 14, x + 20, y - 30 - decal * 14, x + 20, y, arrow="last",
                          width=3, fill="#3a6", smooth=True, tags=tags)
            t.create_text(x, y - 36 - decal * 14, text=a["etiquette"], font=("TkDefaultFont", 8), tags=tags)
            return
        dx, dy = x2 - x1, y2 - y1
        lg = max(1.0, (dx * dx + dy * dy) ** 0.5)
        nx, ny = -dy / lg * 8 * (decal + (1 if a["de"] > a["vers"] else 0)), dx / lg * 8 * (decal + (1 if a["de"] > a["vers"] else 0))
        # on s'arrête au bord de la boîte d'arrivée
        k = min((L_BOITE / 2) / abs(dx) if dx else 1e9, (H_BOITE / 2) / abs(dy) if dy else 1e9)
        k0 = min(1.0, k)
        ax, ay = x1 + dx * k0 + nx, y1 + dy * k0 + ny
        bx, by = x2 - dx * k0 + nx, y2 - dy * k0 + ny
        couleur = "#c60" if "jeu" in a else "#3a6"
        t.create_line(ax, ay, bx, by, arrow="last", width=3, fill=couleur, tags=tags)
        t.create_text((ax + bx) / 2, (ay + by) / 2 - 8, text=a["etiquette"], font=("TkDefaultFont", 8), tags=tags)

    def _appui(self, ev):
        t = self.toile
        x, y = t.canvasx(ev.x), t.canvasy(ev.y)
        proches = t.find_overlapping(x - 4, y - 4, x + 4, y + 4)
        for item in reversed(proches):
            tags = t.gettags(item)
            for tg in tags:
                if tg.startswith("noeud:"):
                    nid = tg[6:]
                    n = self._noeuds.get(nid)
                    if n and n["type"] == "lieu":
                        self._glisse = (nid, x - n["pos"][0], y - n["pos"][1], False)
                        if n["slug"] in self._slugs:
                            self.liste.selection_clear(0, "end")
                            self.liste.selection_set(self._slugs.index(n["slug"]))
                            self._choisir()
                    return
        for item in reversed(proches):
            for tg in t.gettags(item):
                if tg.startswith("arete:"):
                    self._changer_destination(self._aretes[int(tg[6:])])
                    return

    def _glisser(self, ev):
        if not self._glisse:
            return
        nid, dx, dy, _ = self._glisse
        x, y = self.toile.canvasx(ev.x), self.toile.canvasy(ev.y)
        self._noeuds[nid]["pos"] = [max(0, x - dx), max(0, y - dy)]
        self._glisse = (nid, dx, dy, True)
        self._redessiner_rapide()

    def _redessiner_rapide(self):
        # on redessine tout avec les positions déjà modifiées (le graphe est petit)
        t = self.toile
        sauve = {k: list(v["pos"]) for k, v in self._noeuds.items()}
        aretes = list(self._aretes)
        t.delete("all")
        self._aretes = []
        paires = {}
        for a in aretes:
            k = tuple(sorted((a["de"], a["vers"])))
            decal = paires.get(k, 0)
            paires[k] = decal + 1
            self._fleche(a, decal)
        for n in self._noeuds.values():
            x, y = sauve[n["id"]]
            jeu = n["type"] == "jeu"
            couleur = "#dfe9f7" if jeu else ("#e4f4dc" if n.get("exporte") else "#f6e8c8")
            t.create_rectangle(x, y, x + L_BOITE, y + H_BOITE, fill=couleur, outline="#556", width=2, tags=("boite", f"noeud:{n['id']}"))
            t.create_text(x + L_BOITE / 2, y + H_BOITE / 2, text=("🎮 " if jeu else "📍 ") + n["nom"], width=L_BOITE - 10,
                          tags=("boite", f"noeud:{n['id']}"))

    def _relacher(self, ev):
        if self._glisse and self._glisse[3]:
            nid = self._glisse[0]
            n = self._noeuds[nid]
            if n["type"] == "lieu":
                l = self._lieux().get(n["slug"])
                if l:
                    l["pos"] = [int(n["pos"][0]), int(n["pos"][1])]
                    lieux.enregistrer(self.projet, l)
        self._glisse = None

    def _changer_destination(self, arete):
        sources = self.projet.conf.get("sources_soh") or "~/Documents/Zelda/soh"
        tous = self._lieux()
        options = []  # (texte, destination)
        for sl, l in tous.items():
            ent = lieux.entrees_du_lieu(self.projet, sl) or [(0, "Entrée 1")]
            for i, n in ent:
                options.append((f"📍 {l.get('nom', sl)} — {n}", {"type": "lieu", "lieu": sl, "entree": i}))
        for num, nom in debug.entrees(sources):
            options.append((f"🎮 {nom.strip('★ ')}", {"type": "jeu", "entree": num}))
        fen = tk.Toplevel(self.cadre)
        fen.title("Où mène cette flèche ?")
        fen.transient(self.cadre.winfo_toplevel())
        ttk.Label(fen, text=f"« {arete['etiquette']} » — choisis la nouvelle destination :").pack(padx=8, pady=(8, 2))
        recherche = tk.StringVar()
        ttk.Entry(fen, textvariable=recherche).pack(fill="x", padx=8)
        lb = tk.Listbox(fen, width=60, height=14, exportselection=False)
        lb.pack(padx=8, pady=4)
        courant = []

        def remplir(*_):
            lb.delete(0, "end")
            courant.clear()
            mot = recherche.get().lower()
            for texte, d in options:
                if mot in texte.lower():
                    lb.insert("end", texte)
                    courant.append(d)
        recherche.trace_add("write", remplir)
        remplir()

        def ok():
            sel = lb.curselection()
            if not sel:
                return
            lieux.changer_destination(self.projet, arete, courant[sel[0]])
            fen.destroy()
            self.dessiner()
        ttk.Button(fen, text="OK", command=ok).pack(pady=(0, 8))
        lb.bind("<Double-Button-1>", lambda e: ok())


def creer(app, notebook):
    return _Mondes(app, notebook)
