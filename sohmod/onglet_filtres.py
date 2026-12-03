"""Sous-onglet « 🎨 Filtres de textures » (dans 🧰 Outils) : un effet sur toute une série de textures d'un coup."""
import threading
import tkinter as tk
from tkinter import colorchooser, messagebox, ttk

from PIL import Image, ImageTk

from . import filtres as F
from . import scenes

TITRE = "  🎨 Filtres de textures  "
MODES = [("Tout le jeu (long !)", "tout"), ("Un lieu", "lieu"), ("Un personnage ou un objet", "objet"),
         ("Une recherche dans les noms", "recherche")]
TUILE = 76


def creer(app, notebook):
    return OngletFiltres(app, notebook)


class OngletFiltres:
    def __init__(self, app, notebook):
        self.app, self.projet = app, None
        self.noms, self.ech, self.imgs = [], [], []
        self.annuler_flag = False
        self.occupe = False
        self._apres = None
        self.voile = [255, 130, 50]
        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text=TITRE)
        self.frame = f
        ttk.Label(f, wraplength=1000, justify="left", text=(
            "Change l'ambiance de beaucoup de textures d'un coup (tout un lieu, tout Link…). Tes textures dessinées "
            "à la main ne sont pas touchées, sauf si tu coches la case. Tu peux annuler chaque filtre.")).pack(anchor="w")
        corps = ttk.Frame(f)
        corps.pack(fill="both", expand=True, pady=4)
        g = ttk.LabelFrame(corps, text=" 1. Quelles textures ? ", padding=6)
        g.pack(side="left", fill="y")
        self.v_mode = tk.StringVar(value="objet")
        for txt, v in MODES:
            ttk.Radiobutton(g, text=txt, value=v, variable=self.v_mode, command=self.maj_mode).pack(anchor="w")
        self.v_val = tk.StringVar()
        self.cb = ttk.Combobox(g, textvariable=self.v_val, width=36)
        self.cb.pack(fill="x", pady=4)
        self.cb.bind("<Return>", lambda _e: self.chercher())
        self.cb.bind("<<ComboboxSelected>>", lambda _e: self.chercher())
        ttk.Button(g, text="🔎 Chercher les textures", command=self.chercher).pack(fill="x")
        self.lbl_n = ttk.Label(g, text="", wraplength=260, foreground="#555")
        self.lbl_n.pack(anchor="w", pady=4)
        self.v_ecraser = tk.BooleanVar()
        ttk.Checkbutton(g, text="Aussi les textures que j'ai déjà\nmodifiées (le filtre se met par-dessus)",
                        variable=self.v_ecraser).pack(anchor="w", pady=6)

        m = ttk.LabelFrame(corps, text=" 2. Quel effet ? ", padding=6)
        m.pack(side="left", fill="y", padx=8)
        pr = ttk.Frame(m)
        pr.pack(fill="x")
        for i, nom in enumerate(F.PRESETS):
            ttk.Button(pr, text=nom, command=lambda n=nom: self.preset(n)).grid(row=i // 2, column=i % 2, sticky="we", padx=1, pady=1)
        self.sc = {}
        for cle, txt, a, b in (("lum", "Luminosité", -100, 100), ("contraste", "Contraste", -100, 100),
                               ("sat", "Saturation (couleurs)", -100, 100), ("teinte", "Teinte (tourne les couleurs)", -180, 180),
                               ("sepia", "Sépia (%)", 0, 100), ("voile_pct", "Voile coloré (%)", 0, 100)):
            fr = ttk.Frame(m)
            fr.pack(fill="x")
            ttk.Label(fr, text=txt, width=26).pack(side="left")
            s = tk.Scale(fr, from_=a, to=b, orient="horizontal", length=170, command=lambda _v: self.demander_apercu())
            s.pack(side="left")
            self.sc[cle] = s
        fr = ttk.Frame(m)
        fr.pack(fill="x", pady=2)
        ttk.Label(fr, text="Couleur du voile :").pack(side="left")
        self.b_voile = tk.Button(fr, width=6, bg="#ff8232", command=self.choisir_voile)
        self.b_voile.pack(side="left", padx=4)
        self.v_inv = tk.BooleanVar()
        ttk.Checkbutton(fr, text="Inverser", variable=self.v_inv, command=self.demander_apercu).pack(side="left", padx=8)
        ttk.Label(fr, text="Pixels plus gros :").pack(side="left")
        self.v_pix = tk.StringVar(value="1")
        pc = ttk.Combobox(fr, textvariable=self.v_pix, values=["1", "2", "3", "4", "6"], width=3, state="readonly")
        pc.pack(side="left")
        pc.bind("<<ComboboxSelected>>", lambda _e: self.demander_apercu())

        d = ttk.LabelFrame(corps, text=" 3. Avant / après (6 exemples) ", padding=6)
        d.pack(side="left", fill="both", expand=True)
        self.cv = tk.Canvas(d, width=3 * (2 * TUILE + 20), height=2 * (TUILE + 28), highlightthickness=0)
        self.cv.pack()
        b = ttk.Frame(d)
        b.pack(anchor="w", pady=6)
        self.btn = ttk.Button(b, text="✅ Appliquer à toutes ces textures", command=self.appliquer)
        self.btn.pack(side="left")
        self.btn_stop = ttk.Button(b, text="Arrêter", command=lambda: setattr(self, "annuler_flag", True))
        self.btn_stop.pack(side="left", padx=6)
        self.barre = ttk.Progressbar(d, length=420)
        self.barre.pack(anchor="w")
        self.lbl_etat = ttk.Label(d, wraplength=500, justify="left")
        self.lbl_etat.pack(anchor="w")

        j = ttk.LabelFrame(f, text=" Mes filtres (tu peux les annuler) ", padding=6)
        j.pack(fill="x")
        self.lb = tk.Listbox(j, height=4, activestyle="none", exportselection=False)
        self.lb.pack(side="left", fill="x", expand=True)
        ttk.Button(j, text="↩️  Annuler ce filtre", command=self.annuler_filtre).pack(side="left", padx=6)
        self.maj_mode()

    # ------------------------------------------------------------------ choix
    def charger(self, projet):
        self.projet = projet
        self.noms, self.ech = [], []
        self.maj_mode()
        self.maj_journal()

    def maj_mode(self):
        if not self.projet:
            return
        m = self.v_mode.get()
        try:
            A = self.projet.archive_vue
            if m == "lieu":
                self.lieux = scenes.liste_scenes(self.projet, scenes.scenes(A))
                self.cb.config(values=list(self.lieux), state="readonly")
            elif m == "objet":
                obj = sorted({n.split("/")[1] for n in A.noms("objects/") if n.count("/") >= 2})
                self.cb.config(values=obj, state="normal")
            else:
                self.cb.config(values=[], state="normal" if m == "recherche" else "disabled")
        except SystemExit:
            return
        self.v_val.set("")

    def chercher(self):
        if not self.projet or self.occupe:
            return
        m, v = self.v_mode.get(), self.v_val.get().strip()
        if m == "lieu":
            v = getattr(self, "lieux", {}).get(v, v)
        if m != "tout" and not v:
            self.lbl_n.config(text="Choisis ou écris quelque chose d'abord.")
            return
        self.lbl_n.config(text="Recherche en cours…")
        self.occupe = True

        def tache():
            try:
                noms = F.choisir(self.projet, m, v)
                ech = F.echantillons(noms, self.projet, 6) if noms else []
            except Exception as e:  # noqa: BLE001
                noms, ech = [], []
                self.frame.after(0, lambda: self.lbl_n.config(text=f"Erreur : {e}"))
            self.frame.after(0, lambda: self.fin_recherche(noms, ech))
        threading.Thread(target=tache, daemon=True).start()

    def fin_recherche(self, noms, ech):
        self.occupe = False
        self.noms, self.ech = noms, ech
        self.lbl_n.config(text=f"{len(noms)} texture(s) trouvée(s)." if noms else "Aucune texture trouvée.")
        self.demander_apercu()

    # ------------------------------------------------------------------ effet
    def params(self):
        p = F.params(**{k: int(s.get()) for k, s in self.sc.items()})
        p["voile"] = list(self.voile)
        p["inverser"] = bool(self.v_inv.get())
        p["pixel"] = int(self.v_pix.get())
        return p

    def preset(self, nom):
        p = {**F.PARAMS0, **F.PRESETS[nom]}
        for k, s in self.sc.items():
            s.set(p[k])
        self.voile = list(p["voile"])
        self.b_voile.config(bg="#%02x%02x%02x" % tuple(self.voile))
        self.v_inv.set(p["inverser"])
        self.v_pix.set(str(p["pixel"]))
        self.demander_apercu()

    def choisir_voile(self):
        _rgb, h = colorchooser.askcolor(color="#%02x%02x%02x" % tuple(self.voile))
        if h:
            self.voile = [int(h[i:i + 2], 16) for i in (1, 3, 5)]
            self.b_voile.config(bg=h)
            if not self.sc["voile_pct"].get():
                self.sc["voile_pct"].set(35)
            self.demander_apercu()

    def demander_apercu(self):
        if self._apres:
            self.frame.after_cancel(self._apres)
        self._apres = self.frame.after(150, self.apercu)

    def apercu(self):
        self._apres = None
        self.cv.delete("all")
        self.imgs = []
        if not self.projet:
            return
        p = self.params()
        for i, nom in enumerate(self.ech):
            x0, y0 = (i % 3) * (2 * TUILE + 20) + 4, (i // 3) * (TUILE + 28)
            try:
                av, ap = F.apercu(self.projet, nom, p)
            except Exception as e:  # noqa: BLE001
                self.cv.create_text(x0, y0, anchor="nw", text=f"{nom.split('/')[-1]}\n{e}")
                continue
            for k, im in enumerate((av, ap)):
                r = min(TUILE / im.width, TUILE / im.height)
                t = im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))), Image.NEAREST)
                fond = Image.new("RGBA", t.size, (170, 170, 170, 255))
                fond.alpha_composite(t)
                ph = ImageTk.PhotoImage(fond)
                self.imgs.append(ph)
                self.cv.create_image(x0 + k * (TUILE + 6), y0 + 14, anchor="nw", image=ph)
            self.cv.create_text(x0, y0, anchor="nw", text=nom.split("/")[-1][:28], font=("", 8))

    # ------------------------------------------------------------------ appliquer / annuler
    def appliquer(self):
        if not self.projet or self.occupe:
            return
        if not self.noms:
            messagebox.showinfo("Filtres", "Cherche d'abord les textures (étape 1).")
            return
        p = self.params()
        if F.est_neutre(p):
            messagebox.showinfo("Filtres", "Aucun effet choisi : bouge un curseur ou prends un préréglage.")
            return
        if len(self.noms) > 300 and not messagebox.askyesno(
                "Filtres", f"{len(self.noms)} textures vont être créées dans ton mod. Continuer ?"):
            return
        titre = f"{F.resume(p)} sur {self.v_val.get() or 'tout le jeu'}"
        self.occupe, self.annuler_flag = True, False
        self.barre.config(maximum=len(self.noms), value=0)
        noms, ecraser = list(self.noms), self.v_ecraser.get()

        def prog(i, n, nom):
            self.frame.after(0, lambda: (self.barre.config(value=i), self.lbl_etat.config(text=f"{i}/{n} : {nom.split('/')[-1]}")))

        def tache():
            try:
                r = F.appliquer(self.projet, noms, p, titre, ecraser, prog, lambda: self.annuler_flag)
                self.frame.after(0, lambda: self.fin(r))
            except Exception as e:  # noqa: BLE001
                self.frame.after(0, lambda: (setattr(self, "occupe", False), self.lbl_etat.config(text=f"Erreur : {e}")))
        threading.Thread(target=tache, daemon=True).start()

    def fin(self, r):
        self.occupe = False
        self.barre.config(value=self.barre["maximum"])
        txt = f"{r['faites']} texture(s) créée(s)"
        if r["liees"]:
            txt += f" (dont {r['liees']} filtrées avec elles car elles partagent la même palette de couleurs)"
        mains = sum(1 for _n, why in r["sautees"] if "à la main" in why or "retouchée" in why)
        if mains:
            txt += f". {mains} laissée(s) telles quelles car modifiées par toi"
        self.lbl_etat.config(text=txt + ". Fabrique le mod pour les voir en jeu.")
        self.maj_journal()
        self.app.dire(txt + ".")

    def maj_journal(self):
        self.lb.delete(0, "end")
        self.journal = F.charger_journal(self.projet) if self.projet else []
        for f in self.journal:
            self.lb.insert("end", f"{f['date']} — {f['nom']} ({len(f['textures'])} textures)")

    def annuler_filtre(self):
        sel = self.lb.curselection()
        if not sel:
            messagebox.showinfo("Filtres", "Choisis un filtre dans la liste.")
            return
        f = self.journal[sel[0]]
        if not messagebox.askyesno("Annuler ce filtre", f"Retirer les {len(f['textures'])} textures de « {f['nom']} » ?"):
            return
        n, gardees = F.annuler_filtre(self.projet, f["id"])
        self.maj_journal()
        txt = f"{n} texture(s) retirée(s)."
        if gardees:
            txt += f" {len(gardees)} gardée(s) car tu les as retouchées depuis."
        self.lbl_etat.config(text=txt)
        self.app.dire(txt)
