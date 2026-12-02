"""Onglet « 🎼 Musiques » : changer un instrument dans UNE musique, ou remplacer toute une musique par un fichier."""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import midi, musiques, sons

FICHIERS_AUDIO = [("Sons", "*.wav *.mp3 *.ogg *.flac"), ("Tout", "*")]


def creer(app, notebook):
    return OngletMusiques(app, notebook)


class OngletMusiques:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.liste = []          # [(numéro, nom, chemin)] affichées
        self.toutes = []
        self.entrees = {}        # id de ligne du tableau -> (numéro de banque, Entree)
        self.tmp = Path(__import__("tempfile").gettempdir()) / "sohmod_musiques"

        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text="  🎼 Musiques  ")
        gauche = ttk.Frame(f)
        gauche.pack(side="left", fill="y")
        ttk.Label(gauche, text="Chercher une musique (ex. Kokiri, Ganon, Zora) :").pack(anchor="w")
        self.var_q = tk.StringVar()
        e = ttk.Entry(gauche, textvariable=self.var_q, width=40)
        e.pack(fill="x")
        e.bind("<KeyRelease>", lambda _e: self.filtrer())
        self.var_modif = tk.BooleanVar()
        ttk.Checkbutton(gauche, text="seulement mes musiques modifiées", variable=self.var_modif,
                        command=self.filtrer).pack(anchor="w")
        self.lb = tk.Listbox(gauche, width=44, height=30, activestyle="none", exportselection=False)
        self.lb.pack(fill="y", expand=True, pady=4)
        self.lb.bind("<<ListboxSelect>>", lambda _e: self.choisir())

        droite = ttk.Frame(f, padding=(10, 0))
        droite.pack(side="left", fill="both", expand=True)
        self.lbl_titre = ttk.Label(droite, text="Choisis une musique à gauche.", font=("", 11, "bold"))
        self.lbl_titre.pack(anchor="w")
        self.lbl_info = ttk.Label(droite, wraplength=620, justify="left")
        self.lbl_info.pack(anchor="w", pady=(0, 4))

        cadre = ttk.Frame(droite)
        cadre.pack(fill="both", expand=True)
        cols = ("role", "son", "etat")
        self.arbre = ttk.Treeview(cadre, columns=cols, show="tree headings", height=14, selectmode="browse")
        self.arbre.heading("#0", text="Banque / rôle")
        self.arbre.heading("role", text="Rôle")
        self.arbre.heading("son", text="Son utilisé")
        self.arbre.heading("etat", text="Mon remplacement")
        self.arbre.column("#0", width=170)
        self.arbre.column("role", width=190)
        self.arbre.column("son", width=190)
        self.arbre.column("etat", width=150)
        self.arbre.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(cadre, command=self.arbre.yview)
        sb.pack(side="left", fill="y")
        self.arbre.config(yscrollcommand=sb.set)
        self.arbre.bind("<<TreeviewSelect>>", lambda _e: self.voir_entree())
        self.arbre.bind("<Double-1>", lambda _e: self.ecouter(False))

        self.lbl_avert = ttk.Label(droite, wraplength=620, justify="left", foreground="#b05a00")
        self.lbl_avert.pack(anchor="w", pady=4)
        b = ttk.Frame(droite)
        b.pack(anchor="w", pady=2)
        ttk.Button(b, text="▶️ Écouter l'original", command=lambda: self.ecouter(False)).pack(side="left")
        ttk.Button(b, text="▶️ Écouter le mien", command=lambda: self.ecouter(True)).pack(side="left", padx=4)
        b = ttk.Frame(droite)
        b.pack(anchor="w", pady=2)
        ttk.Button(b, text="🎵 Remplacer pour cette musique seulement…", command=self.remplacer).pack(side="left")
        ttk.Button(b, text="↩️  Remettre", command=self.remettre).pack(side="left", padx=4)

        ttk.Separator(droite).pack(fill="x", pady=8)
        self.lbl_entiere = ttk.Label(droite, wraplength=620, justify="left")
        self.lbl_entiere.pack(anchor="w")
        b = ttk.Frame(droite)
        b.pack(anchor="w", pady=4)
        self.var_boucle = tk.BooleanVar(value=True)
        ttk.Button(b, text="📀 Remplacer toute la musique par un fichier…", command=self.remplacer_tout).pack(side="left")
        ttk.Checkbutton(b, text="la musique tourne en boucle", variable=self.var_boucle).pack(side="left", padx=8)
        ttk.Button(b, text="↩️  Remettre la musique", command=self.remettre_tout).pack(side="left")
        ttk.Button(b, text="▶️ Écouter mon fichier", command=self.ecouter_tout).pack(side="left", padx=4)
        b = ttk.Frame(droite)
        b.pack(anchor="w", pady=2)
        ttk.Button(b, text="🎹 Remplacer par un fichier MIDI…", command=self.remplacer_midi).pack(side="left")
        ttk.Button(b, text="▶️ Écouter mon MIDI (avec les sons du jeu)", command=self.ecouter_midi).pack(side="left", padx=4)
        ttk.Label(droite, wraplength=620, foreground="#555", text=(
            "Un MIDI est converti en vraie musique du jeu : elle joue avec les instruments d'Ocarina of Time "
            "(flûte, harpe, cordes, percussions...), pas avec un enregistrement.")).pack(anchor="w")
        ttk.Label(droite, wraplength=620, foreground="#555", text=(
            "Astuce : un instrument remplacé joue TOUTES les notes que la musique lui donne : prends un son court "
            "et net (une note de flûte, un « ding »...). Pour « Remplacer toute la musique », la musique devient ton "
            "fichier tel quel (comme un CD) : elle ne suit plus l'action du jeu.")).pack(anchor="w", pady=6)

    # ------------------------------------------------------------------ données
    def charger(self, projet):
        self.projet = projet
        self.toutes = musiques.liste_musiques(projet.archive)
        self.filtrer()

    def _modifiees(self):
        d = musiques.charger(self.projet)
        return ({r["musique"] for r in d["instruments"]} | {m["musique"] for m in d["musiques"]}
                | {m["musique"] for m in d.get("midis", [])})

    def filtrer(self):
        if not self.projet:
            return
        q = self.var_q.get().lower().split()
        mod = self._modifiees()
        self.liste = [m for m in self.toutes if all(w in m[1].lower() or w in f"{m[0]:03d}" for w in q)
                      and (not self.var_modif.get() or m[0] in mod)]
        self.lb.delete(0, "end")
        for num, nom, _ in self.liste:
            self.lb.insert("end", ("★ " if num in mod else "   ") + f"{num:03d}  {nom}")

    def _musique(self):
        sel = self.lb.curselection()
        return self.liste[sel[0]] if sel else None

    def _entree(self):
        sel = self.arbre.selection()
        return self.entrees.get(sel[0]) if sel else None

    # ------------------------------------------------------------------ affichage
    def choisir(self):
        m = self._musique()
        if not m:
            return
        num, nom, chemin = m
        a = self.projet.archive
        self.lbl_titre.config(text=f"{nom}  (n°{num})")
        self.arbre.delete(*self.arbre.get_children())
        self.entrees = {}
        try:
            bq = musiques.banques(a, chemin)
        except Exception as e:
            self.lbl_info.config(text=f"Impossible de lire cette musique : {e}")
            return
        remp = {(r["banque"], r["type"], r["index"], r["partie"]): r for r in musiques.charger(self.projet)["instruments"]
                if r["musique"] == num}
        entiere = musiques.musique_remplacee(self.projet, num)
        for idx, nom_b, chemin_b in bq:
            noeud = self.arbre.insert("", "end", text=f"Banque {idx} : {nom_b}", open=True)
            for e in musiques.instruments(a, idx):
                r = remp.get((idx, e.type, e.index, e.partie))
                etat = ("★ " + r["source"]) if r else ""
                if e.partage_banque:
                    etat = (etat + "  " if etat else "") + f"(partagé x{e.partage_banque + 1})"
                iid = self.arbre.insert(noeud, "end", text="", values=(e.role, e.nom_son, etat))
                self.entrees[iid] = (idx, e)
        self.lbl_info.config(text=(
            "Cette musique utilise " + ("la banque d'instruments " if len(bq) == 1 else "les banques d'instruments ")
            + ", ".join(f"{i} ({n})" for i, n, _ in bq) + ". Choisis un instrument, une percussion ou un effet."))
        if entiere:
            self.lbl_entiere.config(text=f"★ Cette musique est remplacée par « {entiere['source']} » ({entiere['duree']} s)."
                                         " Les changements d'instruments ci-dessus sont alors ignorés.")
        else:
            self.lbl_entiere.config(text="Ou remplace la musique entière par ton propre morceau :")
        self.lbl_avert.config(text="")

    def voir_entree(self):
        m, x = self._musique(), self._entree()
        if not m or not x:
            self.lbl_avert.config(text="")
            return
        idx, e = x
        txt = []
        autres = musiques.autres_musiques(self.projet.archive, idx, m[0])
        if e.partage_banque:
            txt.append(f"⚠ Ce son sert à {e.partage_banque + 1} endroits de cette banque (par ex. notes graves et aiguës "
                       "du même instrument) : remplace-les un par un pour tout changer.")
        if autres:
            noms = {n: nm for n, nm, _ in self.toutes}
            exemple = ", ".join(noms.get(n, str(n)) for n in autres[:4]) + ("…" if len(autres) > 4 else "")
            txt.append(f"✔ Cette banque est aussi utilisée par {len(autres)} autre(s) musique(s) ({exemple}) : "
                       "elles ne changeront PAS, seul « %s » sera modifié." % m[1])
        if musiques.musique_remplacee(self.projet, m[0]):
            txt.append("⚠ Cette musique est remplacée en entier : ce changement sera ignoré.")
        self.lbl_avert.config(text="\n".join(txt))

    # ------------------------------------------------------------------ actions
    def ecouter(self, mien):
        m, x = self._musique(), self._entree()
        if not m or not x:
            self.app.dire("Choisis d'abord un instrument dans la liste.")
            return
        idx, e = x
        try:
            if mien:
                r = musiques.remplacement_instrument(self.projet, m[0], idx, e.cle)
                if not r:
                    self.app.dire("Tu n'as pas encore remplacé ce son.")
                    return
                sons.jouer(self.projet.dossier / "musiques" / r["fichier"])
            else:
                self.app.dire("Décodage du son…")
                musiques.jouer_apercu(self.projet.archive, e, self.tmp)
                self.app.dire(f"▶ {e.nom_son}")
        except Exception as ex:
            messagebox.showerror("Écouter", str(ex))

    def remplacer(self):
        m, x = self._musique(), self._entree()
        if not m or not x:
            self.app.dire("Choisis d'abord un instrument dans la liste.")
            return
        idx, e = x
        f = filedialog.askopenfilename(title=f"Ton son pour « {e.nom_son} » (musique {m[1]} seulement)",
                                       filetypes=FICHIERS_AUDIO)
        if not f:
            return
        try:
            duree = musiques.remplacer_instrument(self.projet, self.projet.archive, m[0], idx, e, f)
        except Exception as ex:
            messagebox.showerror("Remplacer", f"Impossible de lire ce fichier : {ex}")
            return
        self.app.dire(f"{e.role} remplacé dans « {m[1]} » ({duree:.1f} s). Fabrique le mod pour l'entendre.")
        self._rafraichir()

    def remettre(self):
        m, x = self._musique(), self._entree()
        if not m or not x:
            return
        musiques.remettre_instrument(self.projet, m[0], x[0], x[1].cle)
        self.app.dire("Son d'origine remis.")
        self._rafraichir()

    def remplacer_tout(self):
        m = self._musique()
        if not m:
            self.app.dire("Choisis d'abord une musique.")
            return
        f = filedialog.askopenfilename(title=f"Ton morceau à la place de « {m[1]} »", filetypes=FICHIERS_AUDIO)
        if not f:
            return
        self.app.dire("Conversion du morceau…")
        try:
            duree = musiques.remplacer_musique(self.projet, m[0], f, boucle=self.var_boucle.get())
        except Exception as ex:
            messagebox.showerror("Remplacer", f"Impossible de lire ce fichier : {ex}")
            return
        msg = f"« {m[1]} » est remplacée par ton morceau ({duree:.0f} s). Fabrique le mod pour l'entendre."
        if duree > 360:
            msg += " Attention : plus de 6 minutes, ça prend beaucoup de mémoire."
        self.app.dire(msg)
        self._rafraichir()

    def remplacer_midi(self):
        m = self._musique()
        if not m:
            self.app.dire("Choisis d'abord une musique.")
            return
        f = filedialog.askopenfilename(title=f"Ton MIDI à la place de « {m[1]} »",
                                       filetypes=[("MIDI", "*.mid *.midi"), ("Tout", "*")])
        if not f:
            return
        self.app.dire("Conversion du MIDI…")
        try:
            comp = midi.remplacer_musique(self.projet, self.projet.archive, m[0], f, {"boucle": self.var_boucle.get()})
        except Exception as ex:
            messagebox.showerror("MIDI", f"Impossible de convertir ce fichier : {ex}")
            return
        i = comp.infos
        msg = (f"« {m[1]} » est remplacée par ton MIDI ({i['duree']:.0f} s, {i['notes']} notes, {i['canaux']} canaux). "
               "Fabrique le mod pour l'entendre.")
        if comp.avert:
            msg += " Attention : " + " ".join(comp.avert)
        self.app.dire(msg)
        self._rafraichir()

    def ecouter_midi(self):
        m = self._musique()
        r = m and midi.midi_de(self.projet, m[0])
        if not r:
            self.app.dire("Tu n'as pas encore remplacé cette musique par un MIDI.")
            return
        self.app.dire("Préparation de l'aperçu…")
        try:
            wav = self.projet.dossier / "musiques" / f"apercu_midi_{m[0]:03d}.wav"
            midi.jouer_apercu(self.projet.archive, self.projet.dossier / "musiques" / r["fichier"], wav, r["reglages"])
        except Exception as ex:
            messagebox.showerror("Écouter", str(ex))
            return
        self.app.dire("Aperçu approximatif : en jeu, ce sont les vrais instruments du jeu.")

    def remettre_tout(self):
        m = self._musique()
        if m:
            musiques.remettre_musique(self.projet, m[0])
            midi.remettre(self.projet, m[0])
            self.app.dire("Musique d'origine remise.")
            self._rafraichir()

    def ecouter_tout(self):
        m = self._musique()
        r = m and musiques.musique_remplacee(self.projet, m[0])
        if not r:
            self.app.dire("Tu n'as pas encore remplacé cette musique.")
            return
        try:
            sons.jouer(self.projet.dossier / "musiques" / r["fichiers"][0])
        except Exception as ex:
            messagebox.showerror("Écouter", str(ex))

    def _rafraichir(self):
        sel = self.lb.curselection()
        self.filtrer()
        if sel:
            self.lb.selection_set(sel[0])
        self.choisir()
