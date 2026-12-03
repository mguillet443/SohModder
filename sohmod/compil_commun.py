"""Bas de page commun aux onglets Objets / Boutiques / Ennemis : Enregistrer, Compiler, Compiler et jouer + sortie."""
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from . import donnees as donnees_jeu, scripts


class BasDePage:
    def __init__(self, onglet, parent, titre, enregistrer):
        """onglet : doit avoir .app, .frame, .projet ; enregistrer() -> bool"""
        self.o = onglet
        self.titre = titre
        self.enregistrer = enregistrer
        self.en_cours = False
        b = ttk.Frame(parent)
        b.pack(anchor="w", pady=(8, 0))
        ttk.Button(b, text="💾 Enregistrer", command=self.enregistrer).pack(side="left")
        self.btn_compiler = ttk.Button(b, text="🔨 Compiler", command=lambda: self.compiler(False))
        self.btn_compiler.pack(side="left", padx=4)
        self.btn_jouer = ttk.Button(b, text="▶️  Compiler et jouer", command=lambda: self.compiler(True))
        self.btn_jouer.pack(side="left")
        self.sortie = tk.Text(parent, height=5, font=("DejaVu Sans Mono", 10), bg="#f4f4f4")
        self.sortie.pack(fill="x", pady=(6, 0))

    def actif(self, oui):
        for w in (self.btn_compiler, self.btn_jouer):
            w.state(["!disabled"] if oui else ["disabled"])

    def ecrire(self, ligne):
        self.o.frame.after(0, lambda: (self.sortie.insert("end", ligne + "\n"), self.sortie.see("end")))

    def compiler(self, jouer):
        projet = getattr(self.o, "projet", None)
        if not projet or self.en_cours:
            return
        if not donnees_jeu.sources_ok(projet.conf.get("sources_soh")):
            messagebox.showinfo(self.titre, "Ces réglages sont compilés dans SoH : il faut les sources de SoH "
                                "(sources_soh dans sohmod.toml).")
            return
        if not self.enregistrer():
            return
        self.sortie.delete("1.0", "end")
        self.en_cours = True

        def travail():
            ok = False
            try:
                ok, _ = scripts.compiler(projet, self.ecrire)
            except Exception as e:
                self.ecrire(f"❌ {e}")
            self.en_cours = False
            if ok and jouer:
                self.o.frame.after(0, lambda: self.o.app.lancer(True, True))

        threading.Thread(target=travail, daemon=True).start()
