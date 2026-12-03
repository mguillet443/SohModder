"""Sous-onglet « 🎙️ Enregistrer un son » (dans 🧰 Outils) : ta voix au micro -> un son du jeu."""
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np

from . import micro, sons

TITRE = "  🎙️ Enregistrer un son  "
L, H = 640, 130
MAX_S = 30


def creer(app, notebook):
    return OngletMicro(app, notebook)


class OngletMicro:
    def __init__(self, app, notebook):
        self.app, self.projet = app, None
        self.x, self.taux = np.zeros(0, np.float32), micro.TAUX
        self.deb, self.fin = 0.0, 1.0       # poignées, en fraction de la durée
        self.rec = None
        self.proc = None
        self.liste = []
        self.tmp = Path(tempfile.gettempdir()) / "sohmod_micro"
        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text=TITRE)
        self.frame = f
        g = ttk.Frame(f)
        g.pack(side="left", fill="both", expand=True)
        ttk.Label(g, text="1. Enregistre-toi (ou ouvre un fichier), 2. coupe le début et la fin, 3. choisis un effet, "
                          "4. choisis le son du jeu à remplacer.", wraplength=700).pack(anchor="w")
        b = ttk.Frame(g)
        b.pack(anchor="w", pady=4)
        self.btn_rec = ttk.Button(b, text="🔴 Enregistrer", command=self.basculer)
        self.btn_rec.pack(side="left")
        ttk.Button(b, text="📂 Ouvrir un fichier…", command=self.ouvrir).pack(side="left", padx=6)
        self.vu = tk.Canvas(b, width=160, height=18, bg="#222", highlightthickness=0)
        self.vu.pack(side="left", padx=8)
        self.lbl = ttk.Label(b, text="")
        self.lbl.pack(side="left")
        self.cv = tk.Canvas(g, width=L, height=H, bg="#1c1c2a", highlightthickness=1, highlightbackground="#888")
        self.cv.pack(anchor="w")
        self.cv.bind("<Button-1>", self.clic)
        self.cv.bind("<B1-Motion>", self.glisser)
        self._poignee = None
        ttk.Label(g, text="Glisse les deux barres vertes (début) et rouge (fin) pour couper.", foreground="#555").pack(anchor="w")
        e = ttk.Frame(g)
        e.pack(anchor="w", pady=6)
        ttk.Label(e, text="Effet :").pack(side="left")
        self.v_effet = tk.StringVar(value=list(micro.EFFETS)[0])
        ttk.Combobox(e, textvariable=self.v_effet, values=list(micro.EFFETS), state="readonly", width=32).pack(side="left", padx=4)
        ttk.Button(e, text="▶️ Écouter", command=self.ecouter).pack(side="left", padx=4)
        ttk.Button(e, text="⏹", width=3, command=self.arreter_lecture).pack(side="left")
        ttk.Button(e, text="💾 Garder en .wav…", command=self.sauver).pack(side="left", padx=8)
        self.lbl_moyen = ttk.Label(g, foreground="#b05a00", wraplength=700)
        self.lbl_moyen.pack(anchor="w")

        d = ttk.LabelFrame(f, text=" Quel son du jeu remplacer ? ", padding=6)
        d.pack(side="left", fill="y", padx=8)
        self.v_q = tk.StringVar()
        en = ttk.Entry(d, textvariable=self.v_q, width=34)
        en.pack(fill="x")
        en.bind("<KeyRelease>", lambda _e: self.filtrer())
        self.lb = tk.Listbox(d, width=36, height=18, activestyle="none", exportselection=False)
        self.lb.pack(fill="y", expand=True, pady=4)
        ttk.Button(d, text="🎵 Remplacer le son du jeu…", command=self.remplacer).pack(fill="x")
        ttk.Label(d, text="(le son prend la hauteur du son d'origine)", foreground="#555").pack(anchor="w")
        self.dessiner()

    def charger(self, projet):
        self.projet = projet
        self.liste = []
        if projet:
            try:
                self.liste = sons.liste(projet.archive)
            except SystemExit:
                pass
        self.filtrer()
        m = micro.Enregistreur.moyen()
        self.lbl_moyen.config(text="" if m else "Pas de micro utilisable ici : installe sounddevice "
                              "(pip install sounddevice) ; tu peux quand même ouvrir un fichier.")

    def filtrer(self):
        q = self.v_q.get().lower().strip()
        self.aff = [(n, c) for n, c in self.liste if q in n.lower()][:600]
        self.lb.delete(0, "end")
        for n, _c in self.aff:
            self.lb.insert("end", n)

    # ------------------------------------------------------------------ enregistrer
    def basculer(self):
        if self.rec is None:
            try:
                self.rec = micro.Enregistreur()
                self.rec.start()
            except Exception as e:  # noqa: BLE001
                self.rec = None
                messagebox.showerror("Micro", str(e))
                return
            self.t0 = 0
            self.btn_rec.config(text="⏹ Arrêter")
            self.tourner()
        else:
            self.terminer()

    def tourner(self):
        if self.rec is None:
            return
        self.t0 += 0.05
        n = min(1.0, self.rec.niveau)
        self.vu.delete("all")
        self.vu.create_rectangle(0, 0, 160 * n, 18, fill="#e33" if n > 0.9 else "#3c3", outline="")
        self.lbl.config(text=f"{self.t0:.1f} s")
        if self.rec.erreur:
            self.terminer()
            messagebox.showwarning("Micro", self.rec.erreur)
            return
        if self.t0 >= MAX_S:
            self.terminer()
            return
        self.frame.after(50, self.tourner)

    def terminer(self):
        x = self.rec.stop()
        self.rec = None
        self.btn_rec.config(text="🔴 Enregistrer")
        self.vu.delete("all")
        if len(x):
            self.definir(x, micro.TAUX)

    def ouvrir(self):
        f = filedialog.askopenfilename(filetypes=[("Sons", "*.wav *.mp3 *.ogg *.flac"), ("Tout", "*")])
        if f:
            try:
                x, sr = micro.lire_audio(f)
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("Ouvrir", f"Son illisible : {e}")
                return
            self.definir(x, sr)

    def definir(self, x, taux):
        self.x, self.taux = x, taux
        fort = np.flatnonzero(np.abs(x) > 0.03 * (np.abs(x).max() or 1))   # poignées placées sur la voix
        n = max(1, len(x))
        self.deb = max(0.0, (fort[0] / n) - 0.01) if len(fort) else 0.0
        self.fin = min(1.0, (fort[-1] / n) + 0.02) if len(fort) else 1.0
        self.lbl.config(text=f"{len(x) / taux:.1f} s")
        self.dessiner()

    # ------------------------------------------------------------------ forme d'onde et poignées
    def dessiner(self):
        c = self.cv
        c.delete("all")
        c.create_line(0, H / 2, L, H / 2, fill="#444")
        if not len(self.x):
            c.create_text(L / 2, H / 2, fill="#888", text="Enregistre-toi ou ouvre un fichier")
            return
        fo = micro.forme_onde(self.x, L)
        m = float(np.abs(self.x).max()) or 1
        for i, (a, b) in enumerate(fo):
            dans = self.deb * L <= i <= self.fin * L
            c.create_line(i, H / 2 - b / m * (H / 2 - 4), i, H / 2 - a / m * (H / 2 - 4) + 1, fill="#6cf" if dans else "#455")
        for fr, col in ((self.deb, "#3d3"), (self.fin, "#e44")):
            c.create_line(fr * L, 0, fr * L, H, fill=col, width=3)

    def clic(self, e):
        self._poignee = "d" if abs(e.x - self.deb * L) <= abs(e.x - self.fin * L) else "f"
        self.glisser(e)

    def glisser(self, e):
        if not len(self.x):
            return
        v = min(1.0, max(0.0, e.x / L))
        if self._poignee == "d":
            self.deb = min(v, self.fin - 0.01)
        else:
            self.fin = max(v, self.deb + 0.01)
        self.dessiner()
        d = len(self.x) / self.taux
        self.lbl.config(text=f"garde {(self.fin - self.deb) * d:.2f} s sur {d:.1f} s")

    # ------------------------------------------------------------------ écouter / garder / remplacer
    def resultat(self):
        if not len(self.x):
            raise ValueError("Enregistre ou ouvre d'abord un son.")
        d = len(self.x) / self.taux
        return micro.traiter(self.x, self.taux, self.deb * d, self.fin * d, self.v_effet.get())

    def ecrire_temp(self):
        y = self.resultat()
        self.tmp.mkdir(parents=True, exist_ok=True)
        f = self.tmp / "essai.wav"
        micro.ecrire_wav(f, y, self.taux)
        return f

    def ecouter(self):
        try:
            self.arreter_lecture()
            self.proc = sons.jouer(self.ecrire_temp())
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Écouter", str(e))

    def arreter_lecture(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        self.proc = None

    def sauver(self):
        try:
            y = self.resultat()
        except ValueError as e:
            messagebox.showinfo("Garder", str(e))
            return
        f = filedialog.asksaveasfilename(defaultextension=".wav", initialfile="ma_voix.wav", filetypes=[("WAV", "*.wav")])
        if f:
            micro.ecrire_wav(f, y, self.taux)
            self.app.dire(f"Enregistré : {f}")

    def remplacer(self):
        if not self.projet:
            return
        sel = self.lb.curselection()
        if not sel:
            messagebox.showinfo("Remplacer", "Choisis d'abord à droite le son du jeu à remplacer.")
            return
        nom, chemin = self.aff[sel[0]]
        try:
            duree = remplacer_son(self.projet, nom, chemin, self.ecrire_temp())
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Remplacer", str(e))
            return
        self.app.dire(f"« {nom} » remplacé par ta voix ({duree:.2f} s). Fabrique le mod pour l'entendre en jeu.")


def remplacer_son(projet, nom, chemin, wav):
    """WAV -> <projet>/sons/<nom>.wav, à la fréquence du son d'origine. -> durée en secondes"""
    return sons.preparer_remplacement(wav, projet.dossier / "sons" / f"{nom}.wav", sons.frequence(projet.archive, chemin))
