"""Outil « 🩺 Vérifier mon mod » : cherche tout ce qui risque de casser le jeu, avant de le lancer."""
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from . import verifier


def creer(app, notebook):
    return OngletVerifier(app, notebook)


class OngletVerifier:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.problemes = {}
        self.en_cours = False
        self._resultat = None

        f = self.cadre = ttk.Frame(notebook, padding=8)
        notebook.add(f, text="  🩺 Vérifier mon mod  ")
        haut = ttk.Frame(f)
        haut.pack(fill="x")
        self.btn = ttk.Button(haut, text="🩺 Vérifier mon mod", command=self.lancer)
        self.btn.pack(side="left")
        self.btn_rep = ttk.Button(haut, text="🔧 Réparer", command=self.reparer, state="disabled")
        self.btn_rep.pack(side="left", padx=6)
        self.btn_tout = ttk.Button(haut, text="🔧 Tout réparer", command=self.tout_reparer, state="disabled")
        self.btn_tout.pack(side="left")
        self.btn_aller = ttk.Button(haut, text="Aller à…", command=self.aller, state="disabled")
        self.btn_aller.pack(side="left", padx=6)
        self.var_cons = tk.BooleanVar(value=True)
        ttk.Checkbutton(haut, text="Montrer les 💡 conseils", variable=self.var_cons, command=self.afficher).pack(side="left", padx=10)
        self.etat = ttk.Label(haut, text="Clique sur « Vérifier » : ça prend de quelques secondes à une minute.")
        self.etat.pack(side="left", padx=8)
        self.barre = ttk.Progressbar(f, mode="indeterminate")

        pan = ttk.PanedWindow(f, orient="vertical")
        pan.pack(fill="both", expand=True, pady=6)
        cl = ttk.Frame(pan)
        self.arbre = ttk.Treeview(cl, columns=("cat", "titre"), show="tree headings", selectmode="browse", height=14)
        self.arbre.heading("#0", text="Gravité")
        self.arbre.heading("cat", text="Domaine")
        self.arbre.heading("titre", text="Problème")
        self.arbre.column("#0", width=90, stretch=False)
        self.arbre.column("cat", width=90, stretch=False)
        self.arbre.column("titre", width=800)
        sb = ttk.Scrollbar(cl, command=self.arbre.yview)
        self.arbre.configure(yscrollcommand=sb.set)
        self.arbre.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.arbre.bind("<<TreeviewSelect>>", lambda _e: self.choisir())
        self.arbre.bind("<Double-1>", lambda _e: self.aller())
        pan.add(cl, weight=3)
        self.txt = tk.Text(pan, height=6, wrap="word", state="disabled", background="#f4f4f4", relief="flat")
        pan.add(self.txt, weight=1)

    def charger(self, projet):
        self.projet = projet
        self.problemes = {}
        self.arbre.delete(*self.arbre.get_children())
        self.etat.config(text="Clique sur « Vérifier » : ça prend de quelques secondes à une minute.")

    # ------------------------------------------------------------
    def lancer(self):
        if not self.projet or self.en_cours:
            return
        self.en_cours = True
        self.btn.config(state="disabled")
        self.barre.pack(fill="x", pady=2, after=self.btn.master)
        self.barre.start(12)
        self._msg = "Vérification…"
        projet = self.projet

        def travail():
            try:
                self._resultat = verifier.diagnostiquer(projet, lambda m: setattr(self, "_msg", m))
            except BaseException as e:  # SystemExit du projet (SoH introuvable...)
                self._resultat = [verifier._p("erreur", "Projet", "Vérification impossible", str(e))]
        t = threading.Thread(target=travail, daemon=True)
        t.start()
        self._attendre(t)

    def _attendre(self, t):
        if t.is_alive():
            self.etat.config(text=self._msg)
            self.cadre.after(200, lambda: self._attendre(t))
            return
        self.barre.stop()
        self.barre.pack_forget()
        self.en_cours = False
        self.btn.config(state="normal")
        self.afficher(self._resultat or [])

    def afficher(self, liste=None):
        if liste is not None and not isinstance(liste, list):
            liste = None
        if liste is not None:
            self.liste = liste
        liste = getattr(self, "liste", [])
        self.arbre.delete(*self.arbre.get_children())
        self.problemes = {}
        for p in liste:
            if p["gravite"] == "conseil" and not self.var_cons.get():
                continue
            iid = self.arbre.insert("", "end", text=verifier.ICONES[p["gravite"]] + (" 🔧" if p["action"] else ""),
                                    values=(p["categorie"], p["titre"]))
            self.problemes[iid] = p
        n = {g: sum(1 for p in liste if p["gravite"] == g) for g in verifier.ORDRE}
        self.etat.config(text=f"❌ {n['erreur']} erreur(s)   ⚠️ {n['avert']} avertissement(s)   💡 {n['conseil']} conseil(s)"
                         + ("   — rien de grave !" if not n["erreur"] and not n["avert"] else ""))
        self.btn_tout.config(state="normal" if any(p["action"] for p in liste) else "disabled")
        self.choisir()

    def courant(self):
        sel = self.arbre.selection()
        return self.problemes.get(sel[0]) if sel else None

    def choisir(self):
        p = self.courant()
        self.txt.config(state="normal")
        self.txt.delete("1.0", "end")
        if p:
            self.txt.insert("end", f"{verifier.ICONES[p['gravite']]} {p['titre']}\n\n{p['detail']}")
            if p["action"]:
                self.txt.insert("end", "\n\n🔧 Je peux réparer ça automatiquement (bouton « Réparer »).")
        self.txt.config(state="disabled")
        self.btn_rep.config(state="normal" if p and p["action"] else "disabled")
        self.btn_aller.config(state="normal" if p and p["onglet"] else "disabled")

    def aller(self):
        p = self.courant()
        if p and p["onglet"]:
            if not self.app._aller(p["onglet"]):
                self.app.notifier(f"Onglet « {p['onglet']} » introuvable.", "erreur")

    def _faire(self, p):
        try:
            return verifier.reparer(self.projet, p)
        except Exception as e:
            self.app.notifier(f"Réparation impossible : {e}", "erreur")
            return None

    def reparer(self):
        p = self.courant()
        if not p or not p["action"]:
            return
        msg = self._faire(p)
        if msg:
            self.app.notifier(f"Réparé : {msg}", "ok")
            self.lancer()

    def tout_reparer(self):
        faisables = [p for p in getattr(self, "liste", []) if p["action"]]
        if not faisables or not messagebox.askyesno("Tout réparer", f"Réparer automatiquement {len(faisables)} problème(s) ?"):
            return
        ok = sum(1 for p in faisables if self._faire(p))
        self.app.notifier(f"{ok} problème(s) réparé(s) sur {len(faisables)}.", "ok")
        self.lancer()
