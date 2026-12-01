"""Onglet « Mon mod » : le tableau de bord du projet.

Résumé de ce que le mod change, boutons pour fabriquer/jouer et petit guide pour commencer.
Rien ici ne lit l'archive du jeu : tout se compte dans les fichiers du projet, donc c'est rapide.
"""
import json
import re
import tkinter as tk
from tkinter import ttk

from .gui import ouvrir, ouvrir_tutos

POSITION = 0  # premier onglet

# (clé, icône, libellé, mot à chercher dans le titre de l'onglet à ouvrir avec « Voir »)
LIGNES = [
    ("textures", "🎨", "Textures", "Textures"),
    ("textes", "💬", "Dialogues", "Textes"),
    ("modeles", "🧊", "Modèles 3D modifiés", "Modèles 3D"),
    ("scenes", "🗺️", "Scènes modifiées", "Scènes"),
    ("creations", "🛠️", "Créations", "Scènes"),
    ("sons", "🔊", "Sons remplacés", "Sons"),
    ("animations", "🎬", "Animations", "Animations"),
    ("musiques", "🎵", "Musiques", "Musiques"),
    ("personnages", "🧑", "Personnages réglés", "Personnages"),
    ("scripts", "📜", "Scripts", "Scripts"),
]

IDEES = [
    "Change une image du jeu : onglet 🎨 Textures. Choisis-la, puis importe ta propre image.",
    "Change un dialogue : onglet 💬 Textes. Clique sur un message et écris le tien.",
    "Fabrique puis joue : clique sur 🎮 Fabriquer et jouer pour tester ton mod tout de suite.",
    "Avance petit à petit : change une seule chose, teste, puis recommence. "
    "Si ça casse, tu sauras ce qui a cassé.",
]


def _glob(dossier, sous, motif):
    p = dossier / sous
    return [f for f in p.glob(motif) if f.is_file()] if p.is_dir() else []


def _entrees(f):
    """Nombre d'entrées d'un fichier JSON (liste ou dictionnaire) ; 1 si le fichier existe mais n'est pas une liste."""
    if not f.is_file():
        return 0
    try:
        data = json.loads(f.read_text())
    except (OSError, ValueError):
        return 1
    return len(data) if isinstance(data, (list, dict)) else 1


def _compter(d):
    scenes = d / "scenes"
    nb_scenes = 0
    if scenes.is_dir():
        nb_scenes = sum(1 for s in scenes.iterdir() if s.is_dir() and any(x.is_file() for x in s.rglob("*")))
    nb_dialogues = 0
    for f in _glob(d, "textes", "*.txt"):
        nb_dialogues += len(re.findall(r"^=== 0x", f.read_text(errors="ignore"), re.M))
    return {
        "textures": len(_glob(d, "textures", "**/*.png")),
        "textes": nb_dialogues,
        "modeles": len(_glob(d, "modeles", "**/modele.modif.json")),
        "scenes": nb_scenes,
        "creations": len(_glob(d, "creations", "*/config.json")),
        "sons": len(_glob(d, "sons", "*.wav")),
        "animations": len(_glob(d, "animations", "**/anim.modif.json")),
        "musiques": _entrees(d / "musiques" / "musiques.json"),
        "personnages": _entrees(d / "personnages.json"),
        "scripts": len(_glob(d, "scripts", "*.cpp")),
    }


class _Accueil:
    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook
        self.projet = None
        self.cadre = ttk.Frame(notebook, padding=16)
        notebook.add(self.cadre, text="  🏠 Mon mod  ")
        c = self.cadre

        self.var_titre = tk.StringVar(value="Mon mod")
        ttk.Label(c, textvariable=self.var_titre, font=("TkDefaultFont", 18, "bold")).pack(anchor="w")
        self.var_info = tk.StringVar(value="")
        ttk.Label(c, textvariable=self.var_info, wraplength=760, justify="left").pack(anchor="w", pady=(4, 10))

        # résumé chiffré, une ligne par type de contenu
        resume = ttk.LabelFrame(c, text="Ce que ton mod change", padding=10)
        resume.pack(fill="x")
        self.vars = {}
        for cle, icone, libelle, mot in LIGNES:
            ligne = ttk.Frame(resume)
            ligne.pack(fill="x", pady=2)
            ttk.Label(ligne, text=icone, width=3).pack(side="left")
            var = tk.StringVar(value=libelle)
            self.vars[cle] = (var, libelle)
            ttk.Label(ligne, textvariable=var, anchor="w").pack(side="left", fill="x", expand=True)
            ttk.Button(ligne, text="Voir", command=lambda m=mot: self._voir(m)).pack(side="right")

        b = ttk.Frame(c)
        b.pack(fill="x", pady=(10, 12))
        ttk.Button(b, text="🔄 Actualiser", command=lambda: self.charger(self.app.projet)).pack(side="left")

        gros = ttk.Frame(c)
        gros.pack(fill="x", pady=(0, 12))
        self.btn_jouer = tk.Button(gros, text="🎮 Fabriquer et jouer", font=("TkDefaultFont", 14, "bold"),
                                   padx=20, pady=10, command=lambda: self.app.lancer(True, True))
        self.btn_jouer.pack(side="left", padx=(0, 10))
        tk.Button(gros, text="📂 Ouvrir le dossier du mod", font=("TkDefaultFont", 14, "bold"),
                  padx=20, pady=10, command=self._ouvrir_dossier).pack(side="left")

        idees = ttk.LabelFrame(c, text="Par où commencer ?", padding=10)
        idees.pack(fill="x")
        for texte in IDEES:
            ttk.Label(idees, text="• " + texte, wraplength=740, justify="left").pack(anchor="w", pady=2)
        ttk.Button(idees, text="📖 Voir les tutos", command=ouvrir_tutos).pack(anchor="w", pady=(8, 0))

    def charger(self, projet):
        self.projet = projet
        if projet is None:
            self.var_titre.set("Mon mod")
            self.var_info.set("Aucun mod ouvert. Clique sur « Nouveau mod… » ou « Ouvrir un mod… » "
                              "en haut de la fenêtre pour commencer.")
            for var, libelle in self.vars.values():
                var.set(libelle)
            self.btn_jouer.config(state="disabled")
            return
        self.var_titre.set(f"Mon mod : {projet.conf.get('nom', projet.dossier.name)}")
        self.var_info.set(f"Dossier : {projet.dossier}")
        n = _compter(projet.dossier)
        for cle, _icone, libelle, _mot in LIGNES:
            var, _ = self.vars[cle]
            var.set(f"{libelle} : {n[cle]}")
        self.btn_jouer.config(state="normal")

    def _voir(self, mot):
        for t in self.notebook.tabs():
            if mot in self.notebook.tab(t, "text"):
                self.notebook.select(t)
                return
        self.app.dire(f"Onglet « {mot} » introuvable.")

    def _ouvrir_dossier(self):
        if self.projet:
            ouvrir(self.projet.dossier)


def creer(app, notebook):
    return _Accueil(app, notebook)
