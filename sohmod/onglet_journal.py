"""Onglet « 📋 Journal et captures » : le journal de SoH en direct, expliqué en français, captures de la fenêtre du jeu,
et « Refabriquer et relancer au même endroit »."""
import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from . import debug, journal, lieux_communs

MAX_LIGNES = 4000


def creer(app, notebook):
    return OngletJournal(app, notebook)


class OngletJournal:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.suivi = None
        self.vignettes = []
        self.lignes = []      # dicts affichables (déjà analysés)
        self.affichees = {}   # iid -> dict
        self._boucle = None

        f = self.cadre = ttk.Frame(notebook, padding=6)
        notebook.add(f, text="  📋 Journal et captures  ")

        haut = ttk.Frame(f)
        haut.pack(fill="x")
        self.var_suivre = tk.BooleanVar(value=True)
        ttk.Checkbutton(haut, text="Suivre en direct", variable=self.var_suivre).pack(side="left")
        self.var_niveau = tk.StringVar(value="Problèmes (avertissements + erreurs)")
        cb = ttk.Combobox(haut, textvariable=self.var_niveau, state="readonly", width=34,
                          values=["Tout", "Problèmes (avertissements + erreurs)", "Erreurs seulement"])
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda _e: self.rafraichir())
        self.var_bruit = tk.BooleanVar(value=True)
        ttk.Checkbutton(haut, text="Cacher le bruit habituel", variable=self.var_bruit, command=self.rafraichir).pack(side="left")
        self.var_partie = tk.BooleanVar(value=True)
        ttk.Checkbutton(haut, text="Dernière partie seulement", variable=self.var_partie, command=self.recharger).pack(side="left", padx=6)
        self.var_q = tk.StringVar()
        e = ttk.Entry(haut, textvariable=self.var_q, width=22)
        e.pack(side="left", padx=4)
        e.bind("<KeyRelease>", lambda _e: self.rafraichir())
        ttk.Label(haut, text="🔎").pack(side="left")
        ttk.Button(haut, text="Ouvrir le fichier", command=self.ouvrir_fichier).pack(side="right")
        ttk.Button(haut, text="Recharger", command=self.recharger).pack(side="right", padx=4)

        # --- actions
        act = ttk.Frame(f)
        act.pack(fill="x", pady=(6, 2))
        ttk.Button(act, text="📸 Capture du jeu", command=self.capture).pack(side="left")
        ttk.Button(act, text="🔄 Refabriquer et relancer au même endroit", command=self.relancer).pack(side="left", padx=8)
        ttk.Button(act, text="ℹ️ Rechargement à chaud : pourquoi pas ?", command=self.expliquer_rechargement).pack(side="left")
        self.etat = ttk.Label(act, text="", foreground="#555")
        self.etat.pack(side="left", padx=10)

        pan = ttk.PanedWindow(f, orient="vertical")
        pan.pack(fill="both", expand=True, pady=4)

        # --- liste des lignes
        cadre_l = ttk.Frame(pan)
        self.arbre = ttk.Treeview(cadre_l, columns=("heure", "niveau", "msg"), show="headings", height=14, selectmode="browse")
        for c, t, w in (("heure", "Heure", 90), ("niveau", "Niveau", 80), ("msg", "Message", 900)):
            self.arbre.heading(c, text=t)
            self.arbre.column(c, width=w, stretch=(c == "msg"))
        sb = ttk.Scrollbar(cadre_l, command=self.arbre.yview)
        self.arbre.configure(yscrollcommand=sb.set)
        self.arbre.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.arbre.tag_configure("erreur", foreground="#b00020")
        self.arbre.tag_configure("avert", foreground="#a05a00")
        self.arbre.tag_configure("expl", background="#fff4d6")
        self.arbre.bind("<<TreeviewSelect>>", lambda _e: self.choisir())
        pan.add(cadre_l, weight=3)

        # --- explication
        bas = ttk.Frame(pan)
        self.lbl_titre = ttk.Label(bas, text="Clique sur une ligne pour avoir l'explication.", font=("TkDefaultFont", 11, "bold"))
        self.lbl_titre.pack(anchor="w")
        self.txt = tk.Text(bas, height=5, wrap="word", state="disabled", background="#f4f4f4", relief="flat")
        self.txt.pack(fill="x")
        self.btn_aller = ttk.Button(bas, text="Aller à…", command=self.aller)
        self.btn_aller.pack(anchor="w", pady=3)
        self.btn_aller.pack_forget()
        self.cible = None

        ttk.Label(bas, text="📷 Captures (double-clic : ouvrir)").pack(anchor="w", pady=(6, 0))
        self.galerie = tk.Canvas(bas, height=110, highlightthickness=0)
        sbg = ttk.Scrollbar(bas, orient="horizontal", command=self.galerie.xview)
        self.galerie.configure(xscrollcommand=sbg.set)
        self.galerie.pack(fill="x")
        sbg.pack(fill="x")
        pan.add(bas, weight=1)

    # ------------------------------------------------------------ projet
    def charger(self, projet):
        self.projet = projet
        self.recharger()
        self.galerie_maj()
        if self._boucle is None:
            self._boucle = self.cadre.after(700, self._tic)

    def _fichier(self):
        return journal.chemin_log(self.projet.soh) if self.projet else None

    def recharger(self):
        if not self.projet:
            return
        f = self._fichier()
        self.lignes = []
        if not f.exists():
            self.suivi = None
            self.etat.config(text="Pas encore de journal : lance le jeu une première fois.")
            self.rafraichir()
            return
        brutes, _ = journal.lire_fin(f, derniere_partie=self.var_partie.get())
        for l in brutes:
            self._ajouter(l)
        self.suivi = journal.Suivi(f)
        self.etat.config(text=f"{f.name}")
        self.rafraichir()

    def _ajouter(self, texte):
        d = journal.analyser(texte)
        if d is None:
            if self.lignes and texte.strip():  # suite d'un message sur plusieurs lignes
                self.lignes[-1]["msg"] += " ⏎ " + texte.strip()
            return None
        d["expl"] = journal.expliquer(d["msg"], self.projet)
        self.lignes.append(d)
        if len(self.lignes) > MAX_LIGNES * 2:
            del self.lignes[:MAX_LIGNES]
        return d

    def _tic(self):
        self._boucle = self.cadre.after(700, self._tic)
        if not self.projet or not self.var_suivre.get() or not self.cadre.winfo_ismapped():
            return
        f = self._fichier()
        if self.suivi is None:
            if f.exists():
                self.recharger()
            return
        nouvelles, recommence = self.suivi.nouveau()
        if recommence:
            self.lignes = []
            self.arbre.delete(*self.arbre.get_children())
            self.affichees.clear()
        for l in nouvelles:
            d = self._ajouter(l)
            if d and self._passe(d):
                self._inserer(d)
                self.arbre.yview_moveto(1)

    # ------------------------------------------------------------ affichage
    def _passe(self, d):
        niv = self.var_niveau.get()
        if niv.startswith("Erreurs") and d["niveau"] < 3:
            return False
        if niv.startswith("Problèmes") and d["niveau"] < 2:
            return False
        if self.var_bruit.get() and journal.BRUIT.search(d["msg"]):
            return False
        q = self.var_q.get().strip().lower()
        return not q or q in d["msg"].lower()

    def _inserer(self, d):
        tags = ["erreur"] if d["niveau"] >= 3 else ["avert"] if d["niveau"] == 2 else []
        if d["expl"]:
            tags.append("expl")
        icone = "❌" if d["niveau"] >= 3 else "⚠️" if d["niveau"] == 2 else "🔹"
        iid = self.arbre.insert("", "end", values=(d["heure"], f"{icone} {d['nom']}", ("💡 " if d["expl"] else "") + d["msg"]), tags=tags)
        self.affichees[iid] = d
        kids = self.arbre.get_children()
        if len(kids) > MAX_LIGNES:
            for k in kids[:len(kids) - MAX_LIGNES]:
                self.arbre.delete(k)
                self.affichees.pop(k, None)

    def rafraichir(self):
        self.arbre.delete(*self.arbre.get_children())
        self.affichees.clear()
        for d in self.lignes:
            if self._passe(d):
                self._inserer(d)
        self.arbre.yview_moveto(1)
        n_err = sum(1 for d in self.lignes if d["niveau"] >= 3)
        n_av = sum(1 for d in self.lignes if d["niveau"] == 2 and not journal.BRUIT.search(d["msg"]))
        self.etat.config(text=f"{len(self.lignes)} lignes — {n_err} erreur(s), {n_av} avertissement(s)")

    def choisir(self):
        sel = self.arbre.selection()
        d = self.affichees.get(sel[0]) if sel else None
        if not d:
            return
        e = d["expl"]
        self.txt.config(state="normal")
        self.txt.delete("1.0", "end")
        if e:
            self.lbl_titre.config(text="💡 " + e["titre"])
            self.txt.insert("end", e["texte"] + "\n\n")
            self.cible = e["onglet"]
        else:
            self.lbl_titre.config(text="Message du jeu")
            if journal.BRUIT.search(d["msg"]):
                self.txt.insert("end", "Rien d'inquiétant : SoH écrit ça à chaque démarrage.\n\n")
            elif d["niveau"] >= 2:
                self.txt.insert("end", "Je ne connais pas encore ce message. S'il apparaît juste après une modif, "
                                "défais-la pour voir ; sinon copie la ligne pour la demander.\n\n")
            self.cible = None
        self.txt.insert("end", f"Source : {d['source']}\n{d['msg']}")
        self.txt.config(state="disabled")
        if self.cible:
            self.btn_aller.config(text=f"Aller à « {self.cible} »")
            self.btn_aller.pack(anchor="w", pady=3, after=self.txt)
        else:
            self.btn_aller.pack_forget()

    def aller(self):
        if not self.cible:
            return
        if not self.app._aller(self.cible):  # onglets de la barre ; « Outils » = sous-onglets
            self.app.notifier(f"Je ne trouve pas l'onglet « {self.cible} ».", "erreur")

    def ouvrir_fichier(self):
        f = self._fichier()
        if not f or not f.exists():
            self.app.notifier("Pas encore de journal.", "info")
            return
        _ouvrir(f)

    # ------------------------------------------------------------ captures
    def capture(self):
        if not self.projet:
            return
        dest = journal.nouveau_nom_capture(self.projet)
        try:
            journal.capturer_fenetre_jeu(dest)
        except RuntimeError as e:
            messagebox.showinfo("Capture", str(e))
            return
        self.app.notifier(f"Capture rangée dans captures/{dest.name}", "ok")
        self.galerie_maj()

    def galerie_maj(self):
        self.galerie.delete("all")
        self.vignettes = []
        if not self.projet:
            return
        x = 4
        for p in journal.captures(self.projet)[:60]:
            try:
                im = Image.open(p)
                im.thumbnail((170, 96))
                ph = ImageTk.PhotoImage(im)
            except Exception:
                continue
            self.vignettes.append(ph)
            it = self.galerie.create_image(x, 4, image=ph, anchor="nw")
            self.galerie.tag_bind(it, "<Double-Button-1>", lambda _e, p=p: _ouvrir(p))
            x += ph.width() + 8
        self.galerie.configure(scrollregion=(0, 0, x, 104))

    # ------------------------------------------------------------ rechargement à chaud
    def expliquer_rechargement(self):
        messagebox.showinfo("Rechargement à chaud", journal.EXPLICATION_RECHARGEMENT)

    def relancer(self):
        if not self.projet:
            return
        cfg = journal.derniere_config_debug(self.projet.soh)
        if not cfg:
            messagebox.showinfo("Au même endroit", "Je ne sais pas encore où te remettre : lance d'abord une fois le jeu depuis l'onglet "
                                "« Jouer » avec « 🐞 Lancer en debug » (choisis le lieu), ensuite ce bouton le refera tout seul.")
            return
        if not debug.module_present(self.projet):
            messagebox.showwarning("Au même endroit", "Ton SoH n'a pas le module de lancement en debug de SohModder : "
                                   "je ne peux pas te remettre au même endroit (le jeu se lancera à l'écran titre).")
        n = len(journal.processus_soh())
        if n and not messagebox.askyesno("Fermer le jeu ?", "SoH tourne. Je le ferme (sans sauvegarder), je refabrique le mod "
                                         "et je relance au même endroit. D'accord ?"):
            return
        if n:
            journal.arreter_soh()
        try:   # (un lieu de « Mes lieux » : on refait aussi sohmod_lieu.json)
            _, avert = lieux_communs.relancer_config(self.projet, cfg)
        except (ValueError, OSError) as ex:
            messagebox.showinfo("Au même endroit", str(ex))
            return
        if avert:
            messagebox.showinfo("Il faut recompiler SoH", avert)
        self.app.lancer(True, True, garder_debug=True)
        self.etat.config(text="Relancé : le journal se remplit dans quelques secondes.")


def _ouvrir(chemin):
    try:
        if sys.platform == "win32":
            os.startfile(str(chemin))
        else:
            subprocess.Popen(["xdg-open", str(chemin)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass
