"""Onglet « 🎵 Chants d'ocarina » : inventer un chant de 3 à 8 notes, son effet et où il marche."""
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

from . import ocarina, quetes, scripts, sons

TITRE = "  🎵 Chants d'ocarina  "
COULEUR_GRAVITE = {"erreur": "#b00020", "attention": "#a05a00", "info": "#444"}


class OngletOcarina:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.d = {"chants": []}
        self.cur = None
        self._maj = False
        self._compile = False
        self._lieux = []            # [(constante, libellé)]
        self._proc = None
        self._ctx = None
        self.sources_ok = False

        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text=TITRE)
        self.frame = f
        self.lbl_info = ttk.Label(f, wraplength=1150, justify="left")
        self.lbl_info.pack(anchor="w", fill="x")
        corps = ttk.Frame(f)
        corps.pack(fill="both", expand=True, pady=4)

        g = ttk.Frame(corps)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="Mes chants :").pack(anchor="w")
        self.liste = tk.Listbox(g, width=22, height=12, activestyle="none", exportselection=False)
        self.liste.pack(fill="y")
        self.liste.bind("<<ListboxSelect>>", lambda _e: self.choisir())
        ttk.Button(g, text="➕ Nouveau chant", command=self.nouveau).pack(fill="x", pady=(6, 0))
        ttk.Button(g, text="✏️  Renommer", command=self.renommer).pack(fill="x", pady=2)
        ttk.Button(g, text="🗑️  Supprimer", command=self.supprimer).pack(fill="x")

        m = ttk.Frame(corps, padding=(10, 0))
        m.pack(side="left", fill="both", expand=True)
        self.f_notes = ttk.LabelFrame(m, text=" 1. Les notes (3 à 8) ", padding=6)
        self.f_notes.pack(fill="x")
        self.cv = tk.Canvas(self.f_notes, width=560, height=110, bg="#f4ead0", highlightthickness=1,
                            highlightbackground="#999")
        self.cv.pack(anchor="w")
        kb = ttk.Frame(self.f_notes)
        kb.pack(anchor="w", pady=4)
        for i, nom in enumerate(ocarina.NOTES):
            tk.Button(kb, text=nom, width=4, height=2, bg=ocarina.COULEURS[i], font=("TkDefaultFont", 12, "bold"),
                      command=lambda i=i: self.ajouter_note(i)).pack(side="left", padx=2)
        ttk.Button(kb, text="⌫", width=3, command=self.retirer_note).pack(side="left", padx=(12, 2))
        ttk.Button(kb, text="🧹 Effacer", command=self.effacer).pack(side="left")
        self.btn_ecouter = ttk.Button(kb, text="▶️ Écouter", command=self.ecouter)
        self.btn_ecouter.pack(side="left", padx=12)
        ttk.Label(self.f_notes, foreground="#555", wraplength=620,
                  text="Clique sur les boutons dans l'ordre où Link les jouera (A, C-bas, C-droite, C-gauche, C-haut). "
                       "Le son est celui de la vraie ocarina du jeu.").pack(anchor="w")

        self.f_lieu = ttk.LabelFrame(m, text=" 2. Où ça marche ", padding=6)
        self.f_lieu.pack(fill="x", pady=(6, 0))
        self.v_partout = tk.BooleanVar(value=True)
        ttk.Radiobutton(self.f_lieu, text="Partout", value=True, variable=self.v_partout,
                        command=self.changer_lieux).grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(self.f_lieu, text="Seulement dans ces lieux (Ctrl pour en choisir plusieurs) :", value=False,
                        variable=self.v_partout, command=self.changer_lieux).grid(row=0, column=1, sticky="w")
        self.v_rech = tk.StringVar()
        self.v_rech.trace_add("write", lambda *_: self.remplir_lieux())
        ttk.Entry(self.f_lieu, textvariable=self.v_rech, width=18).grid(row=1, column=0, sticky="nw")
        cl = ttk.Frame(self.f_lieu)
        cl.grid(row=1, column=1, sticky="w")
        self.lb_lieux = tk.Listbox(cl, height=5, width=46, selectmode="extended", exportselection=False, activestyle="none")
        sb = ttk.Scrollbar(cl, command=self.lb_lieux.yview)
        self.lb_lieux.config(yscrollcommand=sb.set)
        self.lb_lieux.pack(side="left")
        sb.pack(side="left", fill="y")
        self.lb_lieux.bind("<<ListboxSelect>>", lambda _e: self.changer_lieux())
        self.v_une = tk.BooleanVar()
        ttk.Checkbutton(self.f_lieu, text="Une seule fois (ensuite le chant ne marche plus)", variable=self.v_une,
                        command=self.changer_une).grid(row=2, column=0, columnspan=2, sticky="w")

        self.f_eff = ttk.LabelFrame(m, text=" 3. Ce qui se passe ", padding=6)
        self.f_eff.pack(fill="both", expand=True, pady=(6, 0))
        self.lb_eff = tk.Listbox(self.f_eff, height=5, width=70, activestyle="none", exportselection=False)
        self.lb_eff.pack(side="left", fill="x", expand=True)
        bt = ttk.Frame(self.f_eff)
        bt.pack(side="left", padx=4)
        ttk.Button(bt, text="➕ Ajouter un effet", command=self.ajouter_effet).pack(fill="x")
        ttk.Button(bt, text="➖ Retirer", command=self.retirer_effet).pack(fill="x", pady=2)

        r = ttk.Frame(corps)
        r.pack(side="left", fill="y")
        ttk.Label(r, text="Vérifications :").pack(anchor="w")
        self.t_verif = tk.Text(r, width=44, height=14, wrap="word", state="disabled", bg="#fbfbf7")
        self.t_verif.pack(fill="y")
        for g_, c in COULEUR_GRAVITE.items():
            self.t_verif.tag_config(g_, foreground=c)
        ttk.Label(r, foreground="#555", wraplength=330, justify="left",
                  text="Comment ça marche : le jeu a 12 chants figés dans son code. Le tien est reconnu pendant que Link joue "
                       "librement, et son effet arrive quand il range l'ocarina (B).").pack(anchor="w", pady=4)

        b = ttk.Frame(f)
        b.pack(fill="x")
        ttk.Button(b, text="⚙️ Générer (C++)", command=self.generer).pack(side="left")
        ttk.Button(b, text="🔨 Compiler", command=self.compiler).pack(side="left", padx=4)
        self.sortie = tk.Text(f, height=4, bg="#111", fg="#ddd")
        self.sortie.pack(fill="x", pady=(4, 0))

    # ------------------------------------------------------------------ chargement
    def _contexte(self):
        if self._ctx is None:
            self._ctx = quetes.Contexte(self.projet)
        return self._ctx

    def charger(self, projet):
        self.projet = projet
        self._ctx = None
        self.cur = None
        if not projet:
            return
        from . import donnees as donnees_jeu
        self.sources_ok = donnees_jeu.sources_ok(projet.conf.get("sources_soh"))
        self.lbl_info.config(
            foreground="" if self.sources_ok else "#a03000",
            text=("Invente un nouveau chant : une suite de 3 à 8 notes, ce qu'il déclenche (une fée, la nuit, un passage qui "
                  "s'ouvre...) et où il marche. Il faut compiler SoH pour l'avoir en jeu."
                  + ("" if self.sources_ok else "\n⚠️ Compiler demande les sources de SoH (sources_soh dans sohmod.toml).")))
        self.d = ocarina.charger(projet)
        try:
            self._lieux = self._contexte().lieux()
        except Exception:
            self._lieux = []
        self.remplir_lieux()
        self.liste.delete(0, "end")
        for c in self.d["chants"]:
            self.liste.insert("end", c["nom"])
        if self.d["chants"]:
            self.liste.selection_set(0)
        self.choisir()

    def sauver(self):
        if self.projet and not self._maj:
            ocarina.enregistrer(self.projet, self.d)

    def remplir_lieux(self):
        mot = self.v_rech.get().lower()
        sel = set(self.cur["lieux"]) if self.cur else set()
        self._affiches = [(c, n) for c, n in self._lieux if mot in n.lower() or c in sel]
        self.lb_lieux.delete(0, "end")
        for i, (c, n) in enumerate(self._affiches):
            self.lb_lieux.insert("end", n)
            if c in sel:
                self.lb_lieux.selection_set(i)

    def choisir(self):
        sel = self.liste.curselection()
        self.cur = self.d["chants"][sel[0]] if sel and self.d["chants"] else None
        self._maj = True
        if self.cur:
            self.v_partout.set(not self.cur["lieux"])
            self.v_une.set(bool(self.cur.get("une_fois")))
        self.remplir_lieux()
        self._maj = False
        self.afficher()

    def afficher(self):
        self.dessiner_portee()
        self.lb_eff.delete(0, "end")
        if self.cur:
            for e in self.cur["effets"]:
                self.lb_eff.insert("end", ocarina.resume_effet(e))
        self.verifier()

    # ------------------------------------------------------------------ liste des chants
    def nouveau(self):
        if not self.projet:
            return
        nom = simpledialog.askstring("Nouveau chant", "Nom du chant :", parent=self.frame, initialvalue="Mon chant")
        if not nom:
            return
        self.d["chants"].append(ocarina.nouveau_chant(nom))
        self.sauver()
        self.liste.insert("end", nom)
        self.liste.selection_clear(0, "end")
        self.liste.selection_set("end")
        self.choisir()

    def renommer(self):
        if not self.cur:
            return
        nom = simpledialog.askstring("Renommer", "Nouveau nom :", parent=self.frame, initialvalue=self.cur["nom"])
        if nom:
            i = self.liste.curselection()[0]
            self.cur["nom"] = nom
            self.liste.delete(i)
            self.liste.insert(i, nom)
            self.liste.selection_set(i)
            self.sauver()

    def supprimer(self):
        if self.cur and messagebox.askyesno("Supprimer", f"Supprimer « {self.cur['nom']} » ?", parent=self.frame):
            i = self.liste.curselection()[0]
            del self.d["chants"][i]
            self.liste.delete(i)
            self.sauver()
            if self.d["chants"]:
                self.liste.selection_set(min(i, len(self.d["chants"]) - 1))
            self.choisir()

    # ------------------------------------------------------------------ les notes
    def dessiner_portee(self):
        cv = self.cv
        cv.delete("all")
        for i in range(5):  # les 5 lignes : de C↑ (haut) à A (bas)
            y = 20 + i * 18
            cv.create_line(10, y, 550, y, fill="#8a7a50")
            cv.create_text(2, y, text=ocarina.NOTES[4 - i], anchor="w", fill="#8a7a50", font=("TkDefaultFont", 7))
        if not self.cur:
            return
        notes = self.cur["notes"]
        for k, b in enumerate(notes):
            x = 60 + k * 62
            y = 20 + (4 - b) * 18
            cv.create_oval(x - 12, y - 12, x + 12, y + 12, fill=ocarina.COULEURS[b], outline="#333", width=2)
            cv.create_text(x, y, text=ocarina.NOTES[b], font=("TkDefaultFont", 9, "bold"))
            cv.create_text(x, 98, text=str(k + 1), fill="#777", font=("TkDefaultFont", 8))
        n = len(notes)
        cv.create_text(548, 100, anchor="e", text=f"{n} note(s)", fill="#a00000" if not ocarina.MIN_NOTES <= n <= ocarina.MAX_NOTES else "#555")

    def ajouter_note(self, b):
        if not self.cur:
            return
        if len(self.cur["notes"]) >= ocarina.MAX_NOTES:
            self.app.dire(f"Un chant a {ocarina.MAX_NOTES} notes au maximum.")
            return
        self.cur["notes"].append(b)
        self.sauver()
        self.afficher()
        self.jouer([b])

    def retirer_note(self):
        if self.cur and self.cur["notes"]:
            self.cur["notes"].pop()
            self.sauver()
            self.afficher()

    def effacer(self):
        if self.cur:
            self.cur["notes"] = []
            self.sauver()
            self.afficher()

    def jouer(self, notes):
        """Joue une mélodie avec l'ocarina du jeu (fabriquée en arrière-plan)."""
        if not self.projet:
            return
        projet = self.projet

        def travail():
            try:
                try:
                    archive = projet.archive
                except SystemExit:
                    archive = None
                x = ocarina.melodie(archive, notes, 0.42 if len(notes) > 1 else 0.3)
                f = Path(tempfile.gettempdir()) / "sohmodder_chant.wav"
                ocarina.ecrire_wav(x, f)
                if self._proc and self._proc.poll() is None:
                    self._proc.terminate()
                self._proc = sons.jouer(f)
            except Exception as e:
                self.frame.after(0, lambda: self.app.dire(f"Son impossible : {e}"))

        threading.Thread(target=travail, daemon=True).start()

    def ecouter(self):
        if self.cur and self.cur["notes"]:
            self.jouer(list(self.cur["notes"]))

    # ------------------------------------------------------------------ lieux
    def changer_lieux(self):
        if not self.cur or self._maj:
            return
        if self.v_partout.get():
            self.cur["lieux"] = []
        else:
            vus = {self._affiches[i][0] for i in self.lb_lieux.curselection()}
            cache = [c for c in self.cur["lieux"] if c not in {a for a, _ in self._affiches}]
            self.cur["lieux"] = cache + [c for c, _ in self._affiches if c in vus]
        self.sauver()
        self.verifier()

    def changer_une(self):
        if self.cur and not self._maj:
            self.cur["une_fois"] = self.v_une.get()
            self.sauver()

    # ------------------------------------------------------------------ effets
    def ajouter_effet(self):
        if not self.cur:
            return
        fen = tk.Toplevel(self.frame)
        fen.title("Ajouter un effet")
        fen.transient(self.frame.winfo_toplevel())
        cles = list(ocarina.EFFETS)
        cb = ttk.Combobox(fen, values=[ocarina.EFFETS[k][0] for k in cles], state="readonly", width=50)
        cb.current(0)
        cb.pack(padx=10, pady=8)
        zone = ttk.Frame(fen)
        zone.pack(padx=10, fill="x")
        ctx = self._contexte()
        etat = {}

        def maj(_e=None):
            for w in zone.winfo_children():
                w.destroy()
            genre = ocarina.EFFETS[cles[cb.current()]][1]
            etat["genre"] = genre
            if genre == "acteur":
                ttk.Label(zone, text="Quoi :").pack(anchor="w")
                w = ttk.Combobox(zone, values=[n for n, _, _ in quetes.ACTEURS], state="readonly", width=30)
                w.set("Fée")
            elif genre == "heure":
                ttk.Label(zone, text="Heure (0 à 23) ou moment :").pack(anchor="w")
                w = ttk.Combobox(zone, values=[f"{n} ({h} h)" for n, h in ocarina.HEURES.items()], width=24)
                w.set("Nuit (22 h)")
            elif genre == "drapeau":
                ttk.Label(zone, text="Nom du drapeau (le même que dans les Quêtes ou les Dialogues) :").pack(anchor="w")
                noms = sorted(quetes.charger(self.projet).get("drapeaux", {}))
                w = ttk.Combobox(zone, values=noms, width=36)
            elif genre == "entree":
                ttk.Label(zone, text="Où :").pack(anchor="w")
                etat["liste"] = ctx.entrees()
                w = ttk.Combobox(zone, values=[n for _, n in etat["liste"]], state="readonly", width=44)
                if etat["liste"]:
                    w.current(0)
            elif genre == "son":
                ttk.Label(zone, text="Son :").pack(anchor="w")
                w = ttk.Combobox(zone, values=[n for n, _ in quetes.SONS], state="readonly", width=36)
                w.current(0)
            elif genre == "texte":
                ttk.Label(zone, text="Ce que dit la bulle :").pack(anchor="w")
                w = tk.Text(zone, width=44, height=3)
            else:
                ttk.Label(zone, text="(rien à régler)").pack(anchor="w")
                w = None
            if w is not None:
                w.pack()
            etat["w"] = w

        cb.bind("<<ComboboxSelected>>", maj)
        maj()

        def ok():
            t = cles[cb.current()]
            e = ocarina.nouvel_effet(t)
            e = {"type": t}
            w, g = etat["w"], etat["genre"]
            if g == "acteur":
                e["acteur"] = w.get()
            elif g == "heure":
                import re
                v = w.get()
                m = re.search(r"\((\d+) h\)", v) or re.match(r"\s*(\d+)", v)
                if not m:
                    messagebox.showinfo("Heure", "Écris une heure entre 0 et 23.", parent=fen)
                    return
                e["heure"] = int(m.group(1)) % 24
            elif g == "drapeau":
                if not w.get().strip():
                    messagebox.showinfo("Drapeau", "Donne un nom au drapeau.", parent=fen)
                    return
                e["drapeau"] = w.get().strip()
            elif g == "entree":
                if not etat.get("liste"):
                    return
                e["entree"] = etat["liste"][w.current()][0]
            elif g == "son":
                e["son"] = dict(quetes.SONS)[w.get()]
            elif g == "texte":
                e["texte"] = w.get("1.0", "end-1c").strip() or "..."
            self.cur["effets"].append(e)
            fen.destroy()
            self.sauver()
            self.afficher()

        ttk.Button(fen, text="Ajouter", command=ok).pack(pady=8)

    def retirer_effet(self):
        sel = self.lb_eff.curselection()
        if self.cur and sel:
            del self.cur["effets"][sel[0]]
            self.sauver()
            self.afficher()

    # ------------------------------------------------------------------ vérifier, générer, compiler
    def verifier(self):
        t = self.t_verif
        t.config(state="normal")
        t.delete("1.0", "end")
        v = ocarina.verifier(self.d) if self.projet else []
        if self.cur:
            v = [x for x in v if f"« {self.cur['nom']} »" in x[1]]
        if not v:
            t.insert("end", "✅ Rien à signaler." if self.cur else "", "info")
        for g, txt in v:
            t.insert("end", {"erreur": "❌ ", "attention": "⚠️ ", "info": "ℹ️ "}[g] + txt + "\n\n", g)
        t.config(state="disabled")

    def ecrire(self, ligne):
        self.frame.after(0, lambda: (self.sortie.insert("end", ligne + "\n"), self.sortie.see("end")))

    def generer(self):
        if not self.projet:
            return
        try:
            ecrits, av = ocarina.generer(self.projet, self.d)
            self.d = ocarina.charger(self.projet)
        except Exception as e:
            messagebox.showerror("Chants", str(e), parent=self.frame)
            return
        self.ecrire("✅ Fichiers écrits : " + ", ".join(f.name for f in ecrits) if ecrits else "Rien à écrire.")
        for a in av:
            self.ecrire("⚠️ " + a)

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
    return OngletOcarina(app, notebook)
