"""Onglet « 🧬 Code des objets » : lire et modifier le vrai code C d'un objet / personnage du jeu."""
import re
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from . import code_acteurs as C
from . import scenes


def creer(app, notebook):
    return OngletCode(app, notebook)


class OngletCode:
    def __init__(self, app, notebook):
        self.app, self.projet, self.rel, self._acteurs, self._fichiers = app, None, None, [], []
        self._erreurs, self._minuterie = [], None
        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text="  🧬 Code des objets  ")
        self.cadre = f
        self.lbl_info = ttk.Label(f, wraplength=1100, foreground="#555", text=(
            "Ici tu modifies le VRAI code d'un objet ou d'un personnage du jeu (en langage C) : coffre, cocotte, "
            "Mido, un ennemi, Link lui-même… Ta version est rangée dans ton mod (dossier code/) ; l'original n'est "
            "jamais perdu (« Remettre l'original »). Il faut les sources de SoH et compiler (1 à 3 min)."))
        self.lbl_info.pack(anchor="w")

        corps = ttk.Frame(f)
        corps.pack(fill="both", expand=True, pady=4)
        # ---- gauche : objets et fichiers
        g = ttk.Frame(corps)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="Objet / personnage (★ = modifié) :").pack(anchor="w")
        self.var_q = tk.StringVar()
        e = ttk.Entry(g, textvariable=self.var_q, width=34)
        e.pack(fill="x")
        e.bind("<KeyRelease>", lambda _e: self.filtrer())
        self.liste = tk.Listbox(g, width=40, height=22, activestyle="none", exportselection=False)
        self.liste.pack(fill="y", expand=True, pady=2)
        self.liste.bind("<<ListboxSelect>>", lambda _e: self.choisir_acteur())
        ttk.Label(g, text="Ses fichiers :").pack(anchor="w", pady=(6, 0))
        self.liste_f = tk.Listbox(g, width=40, height=5, activestyle="none", exportselection=False)
        self.liste_f.pack(fill="x")
        self.liste_f.bind("<<ListboxSelect>>", lambda _e: self.ouvrir())

        # ---- droite : éditeur
        d = ttk.Frame(corps, padding=(8, 0))
        d.pack(side="left", fill="both", expand=True)
        b = ttk.Frame(d)
        b.pack(fill="x")
        ttk.Button(b, text="💾 Enregistrer (Ctrl+S)", command=self.enregistrer).pack(side="left")
        ttk.Button(b, text="🔍 Comparer avec l'original", command=self.comparer).pack(side="left", padx=3)
        ttk.Button(b, text="↩️ Remettre l'original", command=self.remettre).pack(side="left")
        ttk.Button(b, text="🔨 Compiler", command=lambda: self.compiler(False)).pack(side="left", padx=(12, 3))
        ttk.Button(b, text="▶️ Compiler et jouer", command=lambda: self.compiler(True)).pack(side="left")
        b2 = ttk.Frame(d)
        b2.pack(fill="x", pady=3)
        ttk.Label(b2, text="Aller à la fonction :").pack(side="left")
        self.var_fn = tk.StringVar()
        self.cb_fn = ttk.Combobox(b2, textvariable=self.var_fn, state="readonly", width=34)
        self.cb_fn.pack(side="left", padx=3)
        self.cb_fn.bind("<<ComboboxSelected>>", lambda _e: self.aller_fonction())
        ttk.Label(b2, text="   Chercher (Ctrl+F, Entrée = suivant) :").pack(side="left")
        self.var_cherche = tk.StringVar()
        self.e_cherche = ttk.Entry(b2, textvariable=self.var_cherche, width=24)
        self.e_cherche.pack(side="left", padx=3)
        self.e_cherche.bind("<Return>", lambda _e: self.chercher())
        self.lbl = ttk.Label(d, text="Choisis un objet à gauche.")
        self.lbl.pack(anchor="w")

        zone = ttk.Frame(d)
        zone.pack(fill="both", expand=True)
        police = ("DejaVu Sans Mono", 11)
        self.num = tk.Text(zone, width=6, font=police, bg="#eee", fg="#888", state="disabled", relief="flat")
        self.num.pack(side="left", fill="y")
        self.ide = tk.Text(zone, font=police, undo=True, wrap="none", bg="#1e1e24", fg="#e6e6e6",
                           insertbackground="white", tabs=("1c",))
        self.ide.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(zone, command=self._defiler)
        sb.pack(side="left", fill="y")
        self.sb = sb
        self.ide.config(yscrollcommand=self._sur_defilement)
        for tag, col in (("mot", "#ff7ab2"), ("type", "#5dd8ff"), ("com", "#7f8c98"), ("chaine", "#fc6a5d"),
                         ("nombre", "#d9c97c"), ("jeu", "#a5e075")):
            self.ide.tag_config(tag, foreground=col)
        self.ide.tag_config("erreur", background="#702020")
        self.ide.tag_config("trouve", background="#5a5a20")
        self.ide.bind("<KeyRelease>", lambda _e: self._plus_tard())
        self.ide.bind("<Control-s>", lambda _e: (self.enregistrer(), "break")[1])
        self.ide.bind("<Control-f>", lambda _e: (self.e_cherche.focus_set(), "break")[1])
        self.sortie = tk.Text(d, height=7, font=("DejaVu Sans Mono", 10), bg="#f4f4f4")
        self.sortie.pack(fill="x", pady=(4, 0))
        self.sortie.bind("<Double-Button-1>", self.aller_erreur)

    # ------------------------------------------------------------------ chargement
    def _sources(self):
        from . import donnees
        src = self.projet.conf.get("sources_soh") if self.projet else ""
        return src if donnees.sources_ok(src) else None

    def charger(self, projet):
        self.projet = projet
        if not self._sources():
            self.lbl.config(text="⚠️ Les sources de SoH ne sont pas indiquées (sources_soh dans sohmod.toml) : "
                                 "cet onglet en a besoin.")
            self.liste.delete(0, "end")
            return
        src = self._sources()
        num, _, _ = scenes.table_acteurs(src)
        self._tous = []
        for n, enum, nom, fichiers in C.liste_acteurs(src):
            court = enum[len("ACTOR_"):]
            fr = scenes.NOMS_FR.get(court)
            self._tous.append((f"{fr} ({court})" if fr else court, n, fichiers))
        self._tous.sort(key=lambda t: (not scenes.NOMS_FR.get(t[0].split("(")[-1].rstrip(")")), t[0].lower()))
        self.filtrer()

    def filtrer(self):
        if not self.projet or not self._sources():
            return
        q = self.var_q.get().lower().split()
        mod = set(C.modifies(self.projet))
        self._acteurs = [t for t in self._tous if all(w in (t[0] + " " + " ".join(t[2])).lower() for w in q)]
        self.liste.delete(0, "end")
        for nom, _, fichiers in self._acteurs:
            self.liste.insert("end", ("★ " if any(f in mod for f in fichiers) else "   ") + nom)

    def choisir_acteur(self):
        sel = self.liste.curselection()
        if not sel:
            return
        self._fichiers = self._acteurs[sel[0]][2]
        mod = set(C.modifies(self.projet))
        self.liste_f.delete(0, "end")
        for r in self._fichiers:
            self.liste_f.insert("end", ("★ " if r in mod else "   ") + r.split("/")[-1])
        principal = next((i for i, r in enumerate(self._fichiers) if r.endswith((".c", ".cpp"))), 0)
        self.liste_f.selection_clear(0, "end")
        self.liste_f.selection_set(principal)
        self.ouvrir()

    def ouvrir(self):
        sel = self.liste_f.curselection()
        if not sel:
            return
        if self.rel:
            self.enregistrer(silencieux=True)
        self.rel = self._fichiers[sel[0]]
        texte = C.lire(self.projet, self._sources(), self.rel)
        self.ide.delete("1.0", "end")
        self.ide.insert("1.0", texte)
        self.ide.edit_reset()
        self.ide.edit_modified(False)
        self._fns = C.fonctions(texte)
        self.cb_fn.config(values=[f"{n}  (ligne {l})" for n, l in self._fns])
        self._etat()
        self._numeros()
        self.colorer()

    def _etat(self):
        modif = self.rel in set(C.modifies(self.projet))
        self.lbl.config(text=f"📄 {self.rel}   " + ("★ modifié dans ton mod" if modif else "(original)"))

    # ------------------------------------------------------------------ édition
    def enregistrer(self, silencieux=False):
        if not self.rel or not self.projet:
            return
        if silencieux and not self.ide.edit_modified():
            return
        change = C.enregistrer(self.projet, self._sources(), self.rel, self.ide.get("1.0", "end-1c"))
        self.ide.edit_modified(False)
        self._etat()
        if not silencieux:
            self.app.dire(f"{self.rel.split('/')[-1]} : " + ("ta version est enregistrée dans le mod."
                                                            if change else "identique à l'original (rien à garder)."))
        self.filtrer()

    def remettre(self):
        if self.rel and messagebox.askyesno("Remettre l'original",
                                            f"Oublier tes changements dans {self.rel.split('/')[-1]} ?"):
            C.remettre(self.projet, self.rel)
            self.ide.edit_modified(False)
            sel = self.liste_f.curselection()
            self.rel = None
            if sel:
                self.liste_f.selection_set(sel[0])
            self.ouvrir()
            self.filtrer()
            self.app.dire("Original remis. Recompile pour que le jeu revienne à la normale.")

    def comparer(self):
        if not self.rel:
            return
        self.enregistrer(silencieux=True)
        diff = C.differences(self.projet, self._sources(), self.rel) or "Aucune différence avec l'original."
        w = tk.Toplevel(self.cadre)
        w.title(f"Différences — {self.rel.split('/')[-1]}")
        t = tk.Text(w, font=("DejaVu Sans Mono", 10), width=110, height=40, wrap="none")
        t.pack(fill="both", expand=True)
        t.tag_config("plus", foreground="#1a7f1a")
        t.tag_config("moins", foreground="#b02020")
        for ligne in diff.splitlines(True):
            t.insert("end", ligne, "plus" if ligne.startswith("+") else "moins" if ligne.startswith("-") else "")

    def aller_fonction(self):
        i = self.cb_fn.current()
        if i >= 0:
            self._aller(self._fns[i][1])

    def _aller(self, ligne):
        self.ide.see(f"{ligne}.0")
        self.ide.mark_set("insert", f"{ligne}.0")
        self.ide.focus_set()
        self._plus_tard()

    def chercher(self):
        mot = self.var_cherche.get()
        if not mot:
            return
        self.ide.tag_remove("trouve", "1.0", "end")
        pos = self.ide.search(mot, "insert+1c", nocase=True, stopindex="end") or \
            self.ide.search(mot, "1.0", nocase=True, stopindex="end")
        if pos:
            self.ide.tag_add("trouve", pos, f"{pos}+{len(mot)}c")
            self.ide.mark_set("insert", pos)
            self.ide.see(pos)
            self._plus_tard()

    # ------------------------------------------------------------------ affichage (rapide même pour z_player.c)
    def _defiler(self, *args):
        self.ide.yview(*args)
        self.num.yview(*args)
        self._plus_tard()

    def _sur_defilement(self, a, b):
        self.sb.set(a, b)
        self.num.yview_moveto(a)
        self._plus_tard()

    def _numeros(self):
        n = int(self.ide.index("end-1c").split(".")[0])
        self.num.config(state="normal")
        self.num.delete("1.0", "end")
        self.num.insert("1.0", "\n".join(str(i) for i in range(1, n + 1)))
        self.num.config(state="disabled")

    def _plus_tard(self):
        if self._minuterie:
            self.cadre.after_cancel(self._minuterie)
        self._minuterie = self.cadre.after(120, self.colorer)

    def colorer(self):
        """Colore seulement ce qui est visible (+ une marge) : fluide même sur 15 000 lignes."""
        self._minuterie = None
        haut = int(self.ide.index("@0,0").split(".")[0])
        bas = int(self.ide.index(f"@0,{max(1, self.ide.winfo_height())}").split(".")[0])
        debut, fin = f"{max(1, haut - 80)}.0", f"{bas + 80}.end"
        t = self.ide.get(debut, fin)
        for tag in ("mot", "type", "com", "chaine", "nombre", "jeu"):
            self.ide.tag_remove(tag, debut, fin)
        App = type(self.app)
        for motif, tag in ((getattr(App, "MOTS", r"\b(if|else|for|while|return|static|const|void|struct)\b"), "mot"),
                           (getattr(App, "TYPES_C", r"\b(int|f32|s16|u8|u16|s32)\b"), "type"),
                           (getattr(App, "JEU", r"\b(ACTOR_\w+)\b") + r"|\b(\w+_\w+)(?=\()", "jeu"),
                           (r"\b(0x[0-9A-Fa-f]+|\d+(\.\d+)?f?)\b", "nombre"), (r'"[^"\n]*"', "chaine"),
                           (r"//[^\n]*|/\*.*?\*/|^\s*#\s*\w+", "com")):
            for m in re.finditer(motif, t, re.S | re.M):
                self.ide.tag_add(tag, f"{debut}+{m.start()}c", f"{debut}+{m.end()}c")
        if self.ide.edit_modified() and int(self.ide.index("end-1c").split(".")[0]) != \
                int(self.num.index("end-1c").split(".")[0]):
            self._numeros()

    # ------------------------------------------------------------------ compilation
    def compiler(self, jouer):
        if not self.projet or not self._sources():
            messagebox.showinfo("Compiler", "Il faut les sources de SoH (sources_soh dans sohmod.toml).")
            return
        self.enregistrer(silencieux=True)
        from . import scripts
        self.sortie.delete("1.0", "end")
        self.ide.tag_remove("erreur", "1.0", "end")

        def ecrire(l):
            self.cadre.after(0, lambda: (self.sortie.insert("end", l + "\n"), self.sortie.see("end")))

        def travail():
            try:
                ok, erreurs = scripts.compiler(self.projet, ecrire)
            except Exception as e:
                ecrire(f"❌ {e}")
                return
            self._erreurs = erreurs
            self.cadre.after(0, self._marquer)
            if ok and jouer and hasattr(self.app, "lancer"):
                self.cadre.after(0, lambda: self.app.lancer(True, True))

        threading.Thread(target=travail, daemon=True).start()

    def _marquer(self):
        for f, ligne, _ in self._erreurs:
            if self.rel and str(f).replace("\\", "/").endswith(self.rel):
                self.ide.tag_add("erreur", f"{ligne}.0", f"{ligne}.end")

    def aller_erreur(self, _e):
        ligne = self.sortie.get("insert linestart", "insert lineend")
        m = re.match(r"❌ (\S+), ligne (\d+)", ligne)
        if m and self.rel and self.rel.endswith(m.group(1)):
            self._aller(int(m.group(2)))
            self._marquer()
