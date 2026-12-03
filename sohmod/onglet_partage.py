"""Outil « 📦 Paquet joueur » : un zip prêt à donner aux joueurs."""
import tkinter as tk
from tkinter import filedialog, ttk

from . import partage as P


def creer(app, notebook):
    return OngletPartage(app, notebook)


class OngletPartage:
    def __init__(self, app, notebook):
        self.app, self.projet = app, None
        f = ttk.Frame(notebook, padding=8)
        notebook.add(f, text="  📦 Paquet joueur  ")
        ttk.Label(f, wraplength=800, justify="left", text=(
            "Fabrique un zip pour les joueurs : ton mod (.o2r), un LISEZMOI en français, les réglages conseillés "
            "(ceux de l'onglet ⚙️ Réglages de SoH marqués « imposer ») et des captures d'écran.")).pack(anchor="w")
        g = ttk.Frame(f)
        g.pack(anchor="w", pady=6, fill="x")
        self.v = {k: tk.StringVar() for k in ("titre", "auteur", "version")}
        for i, (k, t) in enumerate((("titre", "Titre"), ("auteur", "Auteur"), ("version", "Version"))):
            ttk.Label(g, text=t + " :").grid(row=i, column=0, sticky="w")
            ttk.Entry(g, textvariable=self.v[k], width=40).grid(row=i, column=1, sticky="w", pady=1)
        ttk.Label(f, text="Description :").pack(anchor="w")
        self.desc = tk.Text(f, height=5, width=80)
        self.desc.pack(anchor="w")
        ttk.Label(f, text="Captures d'écran :").pack(anchor="w", pady=(6, 0))
        self.lb = tk.Listbox(f, height=4, width=80)
        self.lb.pack(anchor="w")
        r = ttk.Frame(f)
        r.pack(anchor="w", pady=2)
        ttk.Button(r, text="➕ Ajouter…", command=self.ajouter).pack(side="left")
        ttk.Button(r, text="➖ Retirer", command=lambda: [self.lb.delete(i) for i in reversed(self.lb.curselection())]).pack(side="left", padx=4)
        ttk.Button(f, text="📦 Fabriquer le paquet joueur", command=self.fabriquer).pack(anchor="w", pady=8)
        self.lbl = ttk.Label(f, wraplength=800, justify="left")
        self.lbl.pack(anchor="w")

    def charger(self, projet):
        self.projet = projet
        fi = P.charger_fiche(projet)
        for k in self.v:
            self.v[k].set(fi[k])
        self.desc.delete("1.0", "end")
        self.desc.insert("1.0", fi["description"])
        self.lb.delete(0, "end")
        for c in fi["captures"]:
            self.lb.insert("end", c)

    def ajouter(self):
        for p in filedialog.askopenfilenames(title="Captures", filetypes=[("Images", "*.png *.jpg *.jpeg"), ("Tout", "*")]):
            self.lb.insert("end", p)

    def fiche(self):
        fi = {k: v.get() for k, v in self.v.items()}
        fi["description"] = self.desc.get("1.0", "end").strip()
        fi["captures"] = list(self.lb.get(0, "end"))
        return fi

    def fabriquer(self):
        if not self.projet:
            return
        fi = self.fiche()
        P.sauver_fiche(self.projet, fi)
        try:
            zp = P.fabriquer_paquet(self.projet, fi)
        except Exception as e:
            self.app.notifier(f"Impossible : {e}", "erreur")
            return
        self.lbl.config(text=f"✅ {zp}")
        self.app.notifier(f"Paquet prêt : {zp.name}", "ok")
