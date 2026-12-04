"""SohModder — interface graphique (aucune commande à taper).

Onglets :
  Textures : chercher une texture du jeu, la voir, la modifier dans ton logiciel de dessin, l'annuler.
  Textes   : chercher un dialogue, le réécrire avec aperçu de la bulle, l'enregistrer.
  Sons     : écouter les bruitages/voix/instruments, les remplacer par un WAV/MP3/OGG/FLAC.
  Jouer    : vérifier, fabriquer le mod, lancer SoH.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from . import debug, interface, lieux, lieux_communs, scenes, scripts, textes, textures
from .projet import LANGUES, Projet

ICI = Path(__file__).resolve().parent.parent
DOCS = ICI / "docs"
SOH_DEFAUT = Path.home() / "Documents/Zelda/soh/build-cmake/soh"
SOURCES_DEFAUT = Path.home() / "Documents/Zelda/soh"
REGLAGES = Path.home() / ".config/sohmod/dernier_projet"

COULEURS_TK = {"DEFAULT": "#ffffff", "RED": "#ff5050", "BLUE": "#6070ff", "LIGHTBLUE": "#64c8ff",
               "PURPLE": "#d070ff", "YELLOW": "#ffe050", "BLACK": "#202020", "ADJUSTABLE": "#ff9030"}
LARGEUR_LIGNE = 32
LIGNES_PAR_BULLE = 4


def ouvrir(chemin):
    subprocess.Popen(["xdg-open", str(chemin)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def ouvrir_tutos():
    """Transforme les tutos (docs/*.md) en pages web et ouvre le sommaire dans le navigateur."""
    try:
        import markdown
    except ImportError:
        return ouvrir(DOCS / "README.md")
    sortie = Path.home() / ".cache/sohmod/tutos"
    sortie.mkdir(parents=True, exist_ok=True)
    style = ("<style>body{font-family:sans-serif;max-width:860px;margin:2em auto;padding:0 1em;line-height:1.55}"
             "code{background:#eee;padding:1px 4px;border-radius:3px}pre{background:#1c1c28;color:#eee;padding:12px;"
             "border-radius:6px;overflow:auto}pre code{background:none}table{border-collapse:collapse}"
             "td,th{border:1px solid #ccc;padding:4px 8px}blockquote{border-left:4px solid #6a6;margin:0;padding-left:1em}"
             "</style>")
    for md in DOCS.glob("*.md"):
        html = markdown.markdown(md.read_text(), extensions=["tables", "fenced_code"])
        html = re.sub(r'href="([^"#]+)\.md', r'href="\1.html', html)
        (sortie / (md.stem + ".html")).write_text(f"<!doctype html><meta charset=utf-8><title>{md.stem}</title>{style}{html}")
    ouvrir(sortie / "README.html")


def commande_blender(args):
    """Blender installé normalement (Linux/Windows), sinon en flatpak."""
    b = shutil.which("blender")
    if not b and sys.platform.startswith("win"):
        import glob
        trouves = sorted(glob.glob(r"C:\Program Files\Blender Foundation\Blender*\blender.exe"))
        b = trouves[-1] if trouves else None
    if b:
        return [b] + args
    if shutil.which("flatpak"):
        return ["flatpak", "run", "org.blender.Blender"] + args
    raise FileNotFoundError("Blender introuvable : installe-le depuis blender.org")


def damier(w, h, case=8):
    im = Image.new("RGBA", (w, h), (90, 90, 90, 255))
    px = im.load()
    for y in range(h):
        for x in range(w):
            if (x // case + y // case) % 2:
                px[x, y] = (130, 130, 130, 255)
    return im


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("SohModder — modifier Ship of Harkinian")
        self._reglages = interface.lire_reglages()
        larg, haut = 1400, 880
        try:
            larg, haut = (int(v) for v in str(self._reglages.get("fenetre", "")).split("x"))
        except ValueError:
            pass
        larg = max(900, min(larg, self.winfo_screenwidth()))
        haut = max(600, min(haut, self.winfo_screenheight()))
        self.geometry(f"{larg}x{haut}")
        self.sombre = bool(self._reglages.get("sombre", False))
        self.taille = max(interface.TAILLE_MIN, min(interface.TAILLE_MAX,
                                                    int(self._reglages.get("police", interface.TAILLE_DEFAUT))))
        self.projet = None
        self._images = []
        self._pret = False
        self.notifs = interface.Notifications(self)
        interface.appliquer_theme(self, self.sombre, self.taille)
        from .interface import installer_selecteur_natif
        installer_selecteur_natif(self)  # fenêtres de fichiers du bureau (Linux) au lieu de celles de Tk
        self._construire()
        self._raccourcis()
        dernier = REGLAGES.read_text().strip() if REGLAGES.exists() else ""
        if dernier and (Path(dernier) / "sohmod.toml").exists():
            self.charger(dernier)
        else:
            self.after(300, self.accueil)
        self._aller_texte(self._reglages.get("onglet", ""))
        self._pret = True
        self.protocol("WM_DELETE_WINDOW", self._fermer)

    # ================================================================ structure
    def _construire(self):
        haut = ttk.Frame(self, padding=(8, 6))
        haut.pack(fill="x")
        ttk.Button(haut, text="Nouveau mod…", command=self.nouveau).pack(side="left")
        ttk.Button(haut, text="Ouvrir un mod…", command=self.ouvrir_projet).pack(side="left", padx=4)
        ttk.Button(haut, text="Dossier du mod", command=lambda: self.projet and ouvrir(self.projet.dossier)).pack(side="left")
        self.lbl_projet = ttk.Label(haut, text="Aucun mod ouvert", font=("TkDefaultFont", 11, "bold"))
        self.lbl_projet.pack(side="left", padx=12)
        ttk.Button(haut, text="📖 Tutos et aide", command=ouvrir_tutos).pack(side="right")
        b = ttk.Button(haut, text="🔍 Rechercher  Ctrl+K", command=self.palette)
        b.pack(side="right", padx=6)
        interface.InfoBulle(b, "Cherche un onglet, une texture, un dialogue, une scène, un modèle, un son ou une action.")
        for texte, cmd, tip in (("A+", lambda: self.changer_police(1), "Police plus grande (Ctrl + molette)"),
                                ("A-", lambda: self.changer_police(-1), "Police plus petite (Ctrl + molette)"),
                                ("🌙", self.basculer_theme, "Mode clair / mode sombre"),
                                ("⌨️", lambda: interface.fenetre_raccourcis(self), "Raccourcis clavier")):
            bt = ttk.Button(haut, text=texte, width=3, command=cmd, style="Barre.TButton")
            bt.pack(side="right", padx=1)
            interface.InfoBulle(bt, tip)
            if texte == "🌙":
                self.btn_theme = bt

        # barre d'état (en bas) : icône + message ; clic = derniers messages
        bas = ttk.Frame(self)
        bas.pack(fill="x", side="bottom")
        ttk.Separator(bas).pack(fill="x")
        self.statut = ttk.Label(bas, text="", anchor="w", padding=(10, 4), cursor="hand2")
        self.statut.pack(side="left", fill="x", expand=True)
        self.statut.bind("<Button-1>", lambda _e: self.notifs.montrer_historique(self.statut))
        interface.InfoBulle(self.statut, "Clique pour voir les derniers messages.")
        ttk.Label(bas, text="F1 aide · Ctrl+K recherche · F5 jouer", foreground="#888", padding=(10, 4)).pack(side="right")

        corps = ttk.Frame(self)
        corps.pack(fill="both", expand=True)
        self.onglets = ttk.Notebook(corps, style="Cache.TNotebook")
        self._onglet_textures()
        self._onglet_textes()
        self._onglet_modeles()
        self._onglet_scenes()
        self._onglet_sons()
        self._onglet_scripts()
        self._onglet_jouer()
        self._onglets_extra()
        # la barre latérale se construit APRÈS tous les onglets : elle les range par catégorie
        self.barre = interface.BarreLaterale(corps, self, self.onglets)
        self.barre.pack(side="left", fill="y")
        self.onglets.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.onglets.bind("<<NotebookTabChanged>>", self._onglet_change, add="+")
        interface.decorer(self)
        interface.recolorer(self)

    def _onglet_change(self, _e=None):
        try:
            cadre = self.nametowidget(self.onglets.select())
        except (tk.TclError, KeyError):
            return
        interface.decorer(cadre)
        interface.recolorer(self, cadre)
        if self._pret:
            self._sauver_reglages()
            if cadre is getattr(self, "_f_scenes", None):
                self._rafraichir_scenes()

    # ---- messages
    def dire(self, msg):
        msg = str(msg)
        if not msg.startswith(("✅", "❌", "⚠", "🔹", "🔄", "⏳")):
            bas = msg.lower()
            icone = "⚠️" if any(m in bas for m in ("erreur", "introuvable", "impossible", "échec")) else "🔹"
            msg = f"{icone} {msg}"
        self.notifs.noter(msg.split(" ", 1)[0], msg.split(" ", 1)[-1])
        self.statut.config(text=msg)
        self.update_idletasks()

    def notifier(self, msg, type="info"):
        """Message non bloquant en bas à droite (info, ok, erreur) ; apparaît aussi dans la barre d'état."""
        ic = {"info": "🔹", "ok": "✅", "erreur": "❌"}.get(type, "🔹")
        self.notifs.noter(ic, str(msg))
        self.statut.config(text=f"{ic} {msg}")
        self.notifs.toast(str(msg), type)

    # ---- réglages, thème, police
    def _sauver_reglages(self):
        try:
            self._reglages.update(fenetre=f"{self.winfo_width()}x{self.winfo_height()}", sombre=self.sombre,
                                  police=self.taille,
                                  onglet=" ".join(self.onglets.tab(self.onglets.select(), "text").split()))
        except tk.TclError:
            return
        interface.ecrire_reglages(self._reglages)

    def _fermer(self):
        self._sauver_reglages()
        self.destroy()

    def _rhabiller(self):
        interface.appliquer_theme(self, self.sombre, self.taille)
        self.barre.habiller()
        self.btn_theme.config(text="☀️" if self.sombre else "🌙")
        self._sauver_reglages()

    def basculer_theme(self):
        self.sombre = not self.sombre
        self._rhabiller()
        self.notifier("Mode sombre" if self.sombre else "Mode clair", "info")

    def changer_police(self, delta):
        t = max(interface.TAILLE_MIN, min(interface.TAILLE_MAX, self.taille + delta))
        if t != self.taille:
            self.taille = t
            self._rhabiller()
        return "break"

    # ---- raccourcis clavier
    def _raccourcis(self):
        def sur_projet(f):
            return lambda _e=None: (f(), "break")[1]
        liaisons = {
            "<F5>": lambda: self.lancer(True, True),
            "<Control-b>": lambda: self.lancer(True, False),
            "<Control-o>": self.ouvrir_projet,
            "<Control-k>": self.palette,
            "<F1>": ouvrir_tutos,
            "<Control-Tab>": lambda: self._onglet_voisin(1),
            "<Control-ISO_Left_Tab>": lambda: self._onglet_voisin(-1),
            "<Control-equal>": lambda: self.changer_police(1),
            "<Control-plus>": lambda: self.changer_police(1),
            "<Control-minus>": lambda: self.changer_police(-1),
            "<Control-Button-4>": lambda: self.changer_police(1),
            "<Control-Button-5>": lambda: self.changer_police(-1),
            "<Control-MouseWheel>": None,
        }
        for n in range(1, 10):
            liaisons[f"<Control-Key-{n}>"] = lambda n=n: self.barre.aller_categorie(n)
        for seq, f in liaisons.items():
            if f is None:
                self.bind_all(seq, lambda e: self.changer_police(1 if e.delta > 0 else -1))
                continue
            self.bind_all(seq, sur_projet(f))
            if seq in ("<Control-b>", "<Control-o>", "<Control-k>"):  # les champs de saisie les utilisent aussi
                for classe in ("Text", "Entry", "TEntry", "TCombobox", "Listbox"):
                    self.bind_class(classe, seq, sur_projet(f))

    def _onglet_voisin(self, d):
        ordre = [t for _, ons in self.barre.categories for t, _ in ons]
        if ordre:
            i = ordre.index(self.onglets.select()) if self.onglets.select() in ordre else 0
            self.onglets.select(ordre[(i + d) % len(ordre)])

    def _aller_texte(self, texte):
        """Ouvre l'onglet dont le titre contient `texte` (insensible aux espaces) ; renvoie True si trouvé."""
        texte = " ".join(str(texte).split())
        if not texte:
            return False
        for t in self.onglets.tabs():
            if " ".join(self.onglets.tab(t, "text").split()) == texte:
                self.onglets.select(t)
                return True
        return False

    def _aller(self, motif):
        for t in self.onglets.tabs():
            if motif in self.onglets.tab(t, "text"):
                self.onglets.select(t)
                return True
        return False

    # ---- palette de commandes (Ctrl+K)
    def palette(self):
        if getattr(self, "_palette_fen", None) is not None:
            try:
                if self._palette_fen.winfo_exists():
                    self._palette_fen.lift()
                    self._palette_fen.champ.focus_force()
                    return
            except tk.TclError:
                pass
        self._palette_fen = interface.Palette(self)

    def _actions_palette(self):
        return [
            ("▶️", "Fabriquer et jouer", lambda: self.lancer(True, True)),
            ("📦", "Fabriquer le mod (sans jouer)", lambda: self.lancer(True, False)),
            ("🔍", "Vérifier mon mod", lambda: self.lancer(False, False)),
            ("📂", "Ouvrir le dossier du mod", lambda: self.projet and ouvrir(self.projet.dossier)),
            ("📁", "Ouvrir le dossier mods de SoH", lambda: self.projet and ouvrir(self.projet.soh / "mods")),
            ("📖", "Tutos et aide", ouvrir_tutos),
            ("📂", "Ouvrir un mod…", self.ouvrir_projet),
            ("✨", "Nouveau mod…", self.nouveau),
            ("⌨️", "Raccourcis clavier", lambda: interface.fenetre_raccourcis(self)),
            ("🌙", "Basculer mode clair / sombre", self.basculer_theme),
            ("🔠", "Police plus grande", lambda: self.changer_police(1)),
            ("🔡", "Police plus petite", lambda: self.changer_police(-1)),
        ]

    def _index_palette(self):
        """Listes de recherche (construites une fois par mod / langue)."""
        cle = (id(self.projet), self.var_langue.get(), len(getattr(self, "_msgs_mod", {})))
        if getattr(self, "_pal_cle", None) != cle:
            dial = []
            for ident in sorted(set(self._msgs_jeu) | set(self._msgs_mod)):
                try:
                    t = re.sub(r"\{[^}]*\}", "", self._texte(ident).replace("{NAME}", "Link")).replace("\n", " ")
                except Exception:
                    continue
                dial.append((f"{ident:04X}  {t[:70]}", ident))
            self._pal_dial = dial
            self._pal_cle = cle
        return self._pal_dial

    def palette_resultats(self, q):
        """Liste de (icône, texte, genre, action) triée par pertinence."""
        def note(texte):
            if not q:
                return 50
            s = interface._score(q, texte)
            if s is None and " " not in q:
                s = interface._sous_suite(q, texte)
            return None if s is None else s + 20
        res = []
        for _titre, onglets in self.barre.categories:
            for tab, texte in onglets:
                s = note(texte)
                if s is not None:
                    res.append((s, "➜", texte, "onglet", lambda t=tab: self.onglets.select(t)))
        for ic, nom, f in self._actions_palette():
            s = note(nom)
            if s is not None:
                res.append((s - (0 if q else 30), ic, nom, "action", f))
        if q and self.projet and len(q) >= 2:
            from . import noms
            ch = interface.chercher_dans
            qd = q[2:] if q.startswith("0x") else q
            res += ch(q, [(n, n) for n in getattr(self, "_liste_textures", [])], "texture", "🎨", self._pal_texture)
            res += ch(qd, self._index_palette(), "dialogue", "💬", self._pal_dialogue)
            res += ch(q, [(n, n) for n in getattr(self, "_noms_scenes", {})], "scène", "🗺️", self._pal_scene)
            res += ch(q, [(noms.nom_ressource_complet(n), n) for n in getattr(self, "_liste_modeles", [])], "modèle 3D", "🧊", self._pal_modele)
            res += ch(q, [(n, n) for n, _c in getattr(self, "_liste_sons_jeu", [])], "son", "🔊", self._pal_son)
        res.sort(key=lambda r: -r[0])
        return [r[1:] for r in res]

    def _selectionner(self, liste, i):
        liste.selection_clear(0, "end")
        liste.selection_set(i)
        liste.activate(i)
        liste.see(i)

    def _pal_texture(self, nom):
        self._aller("Textures")
        self.var_tex.set(nom)
        self.var_modifiees.set(False)
        self.filtrer_textures()
        if nom in self._tex_affichees:
            self._selectionner(self.liste_tex, self._tex_affichees.index(nom))
            self.voir_texture()

    def _pal_dialogue(self, ident):
        self._aller("Textes")
        self.var_txt.set(f"{ident:04X}")
        self.var_txt_modif.set(False)
        self.filtrer_textes()
        if ident in self._txt_affiches:
            self._selectionner(self.liste_txt, self._txt_affiches.index(ident))
            self.voir_texte()

    def _pal_scene(self, nom):
        self._aller("Scènes")
        self.var_scene.set(nom)
        self.choisir_scene()

    def _pal_modele(self, nom):
        self._aller("Modèles 3D")
        self.var_mod3d.set(nom)
        self.filtrer_modeles()
        if nom in self._mod3d:
            self._selectionner(self.liste_mod3d, self._mod3d.index(nom))

    def _pal_son(self, nom):
        self._aller("Sons")
        self.var_son.set(nom)
        self.var_sons_modif.set(False)
        self.filtrer_sons()
        noms = [n for n, _c in self._sons]
        if nom in noms:
            self._selectionner(self.liste_sons, noms.index(nom))
            self.voir_son()

    # Onglets en modules séparés : sohmod/onglet_<nom>.py avec creer(app, notebook) -> objet ayant charger(projet).
    # Attribut facultatif POSITION (index de l'onglet, ex. 0 = en premier).
    ONGLETS_EXTRA = ("accueil", "animations", "musiques", "personnages", "createur", "monde3d", "mondes", "quetes", "donjons", "objets", "boutiques", "ennemis", "dialogues", "ocarina", "ambiance", "code", "explorateur", "equipe", "reglages_soh", "journal")

    # Petits outils : sous-onglets de l'onglet « 🧰 Outils » (même contrat : sohmod/onglet_<nom>.py, creer(app, notebook)
    # reçoit alors le notebook INTERNE de l'onglet Outils).
    ONGLETS_OUTILS = ("verifier", "revue", "sauvegardes_test", "filtres", "micro", "partage", "sauvegarde", "menus", "coffres")

    def _onglets_extra(self):
        import importlib
        self._extra = []
        cadre = ttk.Frame(self.onglets, padding=4)
        self.outils = ttk.Notebook(cadre)
        self.outils.pack(fill="both", expand=True)
        n_outils = 0
        for nom in self.ONGLETS_OUTILS:
            try:
                mod = importlib.import_module(f".onglet_{nom}", __package__)
            except ModuleNotFoundError as e:
                if f"onglet_{nom}" in str(e):
                    continue
                raise
            self._extra.append((nom, mod.creer(self, self.outils)))
            n_outils += 1
        if n_outils:
            self.onglets.add(cadre, text="🧰 Outils")
        for nom in self.ONGLETS_EXTRA:
            try:
                mod = importlib.import_module(f".onglet_{nom}", __package__)
            except ModuleNotFoundError as e:
                if f"onglet_{nom}" in str(e):
                    continue
                raise
            n_avant = len(self.onglets.tabs())
            obj = mod.creer(self, self.onglets)
            pos = getattr(mod, "POSITION", None)
            if pos is not None and len(self.onglets.tabs()) > n_avant:
                self.onglets.insert(pos, self.onglets.tabs()[-1])
            self._extra.append((nom, obj))
        for t in self.onglets.tabs():  # étiquettes compactes : 14 onglets doivent tenir
            self.onglets.tab(t, text=" ".join(self.onglets.tab(t, "text").split()))
        for t in self.onglets.tabs():  # « Jouer » toujours en dernier
            if "Jouer" in self.onglets.tab(t, "text"):
                self.onglets.insert("end", t)

    def _charger_extra(self):
        for nom, obj in getattr(self, "_extra", []):
            try:
                obj.charger(self.projet)
            except Exception as e:  # un onglet en panne ne doit pas bloquer les autres
                import traceback
                traceback.print_exc()
                self.dire(f"Onglet {nom} : {e}")

    # ================================================================ projet
    def accueil(self):
        if messagebox.askyesno("Bienvenue !", "Aucun mod ouvert.\n\nCréer un nouveau mod maintenant ?\n"
                               "(Non = ouvrir un mod existant)"):
            self.nouveau()
        else:
            self.ouvrir_projet()

    def nouveau(self):
        d = filedialog.askdirectory(title="Où créer le mod ? (choisis ou crée un dossier vide)",
                                    initialdir=str(Path.home()))
        if not d:
            return
        soh = SOH_DEFAUT
        if not any((soh / n).exists() for n in ("soh.elf", "soh.exe", "oot.o2r")):
            s = filedialog.askdirectory(title="Où est Ship of Harkinian ? (le dossier de soh.exe / soh.elf et oot.o2r)")
            if not s:
                return
            soh = Path(s)
        Projet.creer(d, soh, str(SOURCES_DEFAUT) if (SOURCES_DEFAUT / "soh").is_dir() else "")
        self.charger(d)

    def ouvrir_projet(self):
        d = filedialog.askdirectory(title="Choisis le dossier du mod (celui qui contient sohmod.toml)")
        if d:
            self.charger(d)

    def charger(self, d):
        try:
            self.projet = Projet(d)
            if not (self.projet.soh / "oot.o2r").exists():
                # projet partagé (git) ouvert sur un autre PC : chacun indique son propre SoH
                messagebox.showinfo("Où est Ship of Harkinian ?", (
                    "Sur ce PC, SohModder ne sait pas encore où est Ship of Harkinian pour ce mod.\n\n"
                    "Choisis le dossier qui contient soh.exe / soh.elf et oot.o2r (lance SoH une fois avec ta ROM "
                    "s'il n'y a pas encore d'oot.o2r)."))
                s = filedialog.askdirectory(title="Dossier du programme Ship of Harkinian (soh.exe, soh.elf ou .AppImage)",
                                            initialdir=str(SOH_DEFAUT if SOH_DEFAUT.is_dir() else Path.home()))
                if not s:
                    return
                self.projet.regler_local(s, str(SOURCES_DEFAUT) if (SOURCES_DEFAUT / "soh").is_dir() else "")
            _ = self.projet.archive
        except SystemExit as e:
            messagebox.showerror("Problème", str(e))
            return
        REGLAGES.parent.mkdir(parents=True, exist_ok=True)
        REGLAGES.write_text(str(self.projet.dossier))
        self.lbl_projet.config(text=f"Mod : {self.projet.conf['nom']}")
        self.title(f"SohModder — {self.projet.conf['nom']}")
        self.dire("Chargement de la liste des textures…")
        self._liste_textures = sorted(n for n in self.projet.infos_textures if n in self.projet.archive) or \
            [n for n in self.projet.archive.noms() if n.startswith(("textures/", "objects/", "scenes/"))
             and "Tex" in n.split("/")[-1]]
        self.filtrer_textures()
        self.charger_textes()
        self._liste_modeles = sorted(n for n in self.projet.archive.noms() if n.startswith("objects/")
                                     and (n.endswith("Skel") or n.endswith("DL")))
        from . import noms
        self._liste_modeles.sort(key=lambda n: (not n.endswith("Skel"), noms.nom_ressource(n).lower()))
        self.filtrer_modeles()
        self.lister_scripts()
        self.filtrer_sons()
        self.charger_scenes()
        if any((self.projet.dossier / "creations").glob("*/config.json")):
            self._bouton_tester()
        self._entrees_jeu = debug.entrees(self.projet.conf.get("sources_soh") or SOURCES_DEFAUT)
        self.filtrer_entrees()
        self._charger_extra()
        interface.decorer(self)
        interface.recolorer(self)
        self.dire(f"✅ {len(self._liste_textures)} textures, {len(self._msgs_jeu)} dialogues. Prêt.")

    # ================================================================ TEXTURES
    def _onglet_textures(self):
        f = ttk.Frame(self.onglets, padding=6)
        self.onglets.add(f, text="  🎨 Textures  ")
        gauche = ttk.Frame(f)
        gauche.pack(side="left", fill="y")
        ttk.Label(gauche, text="Chercher (ex. link_boy, Eyes, title, do_action) :").pack(anchor="w")
        self.var_tex = tk.StringVar()
        e = ttk.Entry(gauche, textvariable=self.var_tex, width=48)
        e.pack(fill="x")
        e.bind("<KeyRelease>", lambda _e: self.filtrer_textures())
        self.var_modifiees = tk.BooleanVar()
        ttk.Checkbutton(gauche, text="seulement mes textures modifiées", variable=self.var_modifiees,
                        command=self.filtrer_textures).pack(anchor="w")
        self.liste_tex = tk.Listbox(gauche, width=60, height=30, activestyle="none")
        self.liste_tex.pack(fill="y", expand=True, pady=4)
        self.liste_tex.bind("<<ListboxSelect>>", lambda _e: self.voir_texture())

        droite = ttk.Frame(f, padding=(10, 0))
        droite.pack(side="left", fill="both", expand=True)
        self.lbl_tex = ttk.Label(droite, text="Choisis une texture à gauche.", wraplength=520)
        self.lbl_tex.pack(anchor="w")
        apercus = ttk.Frame(droite)
        apercus.pack(anchor="w", pady=6)
        ttk.Label(apercus, text="Jeu d'origine").grid(row=0, column=0)
        ttk.Label(apercus, text="Ton mod").grid(row=0, column=1)
        self.img_orig = ttk.Label(apercus)
        self.img_orig.grid(row=1, column=0, padx=6)
        self.img_mod = ttk.Label(apercus)
        self.img_mod.grid(row=1, column=1, padx=6)
        b = ttk.Frame(droite)
        b.pack(anchor="w", pady=6)
        ttk.Button(b, text="✏️  Modifier cette texture", command=self.modifier_texture).pack(side="left")
        ttk.Button(b, text="🔄 Recharger l'aperçu", command=self.voir_texture).pack(side="left", padx=4)
        ttk.Button(b, text="↩️  Annuler ma modif", command=self.annuler_texture).pack(side="left")
        b = ttk.Frame(droite)
        b.pack(anchor="w")
        ttk.Button(b, text="📥 Importer une image (n'importe quelle taille)…", command=self.importer_image).pack(side="left")
        ttk.Button(b, text="🧊 Voir sur le modèle 3D", command=self.voir_sur_modele).pack(side="left", padx=4)
        self.var_remplir = tk.BooleanVar(value=True)
        ttk.Checkbutton(droite, text="garder les proportions de l'image (recadre ce qui dépasse ; sinon étire)",
                        variable=self.var_remplir).pack(anchor="w", pady=(4, 0))
        ttk.Label(droite, wraplength=520, foreground="#555", text=(
            "« Importer une image » : prends n'importe quel PNG/JPG (photo, dessin…), SohModder le met à la bonne taille "
            "et dans le bon format tout seul (palette, gris…).\n"
            "« Voir sur le modèle 3D » : ouvre dans Blender le modèle qui porte cette texture. Blender affiche TES textures "
            "et se met à jour tout seul chaque fois que tu enregistres ton dessin.\n\n"
            "« Modifier » copie la texture dans ton mod et l'ouvre dans ton logiciel de dessin. "
            "Dessine, enregistre (même nom, même taille), puis « Recharger l'aperçu ». "
            "Les textures grises (formats i/ia) sont colorisées par le jeu : dessine en niveaux de gris.")
        ).pack(anchor="w", pady=8)

    def _png_mod(self, nom):
        for fmt in textures.NUMEROS:
            p = self.projet.dossier / "textures" / f"{nom}.{fmt}.png"
            if p.exists():
                return p
        return None

    def filtrer_textures(self):
        if not self.projet:
            return
        q = self.var_tex.get().lower().split()
        mod = {p.relative_to(self.projet.dossier / "textures").as_posix().rsplit(".", 2)[0]
               for p in (self.projet.dossier / "textures").rglob("*.png")}
        self._tex_affichees = [n for n in self._liste_textures if all(w in n.lower() for w in q)
                               and (not self.var_modifiees.get() or n in mod)][:3000]
        self.liste_tex.delete(0, "end")
        for n in self._tex_affichees:
            self.liste_tex.insert("end", ("★ " if n in mod else "   ") + n)

    def _decoder(self, nom):
        A = self.projet.archive
        if nom not in A:  # texture d'un de tes lieux (pas dans oot.o2r)
            A = self.projet.archive_vue
        fmt, w, h, brut = textures.lire_ressource(A.lire(nom))
        pal = None
        tlut = self.projet.infos_textures.get(nom, {}).get("tlut_chemin")
        if fmt.startswith("ci") and tlut in A:
            pal = textures.lire_ressource(A.lire(tlut))[3]
        return fmt, w, h, textures.decoder(fmt, w, h, brut, pal)

    def _vignette(self, im):
        z = max(1, min(8, 256 // max(im.width, im.height)))
        im = im.convert("RGBA").resize((im.width * z, im.height * z), Image.NEAREST)
        fond = damier(im.width, im.height)
        fond.alpha_composite(im)
        ph = ImageTk.PhotoImage(fond)
        self._images.append(ph)
        self._images = self._images[-6:]
        return ph

    def texture_choisie(self):
        sel = self.liste_tex.curselection()
        return self._tex_affichees[sel[0]] if sel else None

    def voir_texture(self):
        nom = self.texture_choisie()
        if not nom:
            return
        fmt, w, h, im = self._decoder(nom)
        self.img_orig.config(image=self._vignette(im))
        p = self._png_mod(nom)
        self.img_mod.config(image=self._vignette(Image.open(p)) if p else "", text="" if p else "(pas modifiée)")
        self.lbl_tex.config(text=f"{nom}\nformat {fmt} — {w}×{h} pixels" + (f"\nfichier : {p}" if p else ""))

    def modifier_texture(self):
        nom = self.texture_choisie()
        if not nom:
            return
        p = self._png_mod(nom)
        if not p:
            fmt, w, h, im = self._decoder(nom)
            p = self.projet.dossier / "textures" / f"{nom}.{fmt}.png"
            textures.sauver_png(im, p)
            self.filtrer_textures()
        ouvrir(p)
        self.dire(f"Ouvert : {p.name} — enregistre-le puis clique « Recharger l'aperçu ».")
        self.voir_texture()

    def annuler_texture(self):
        nom = self.texture_choisie()
        p = nom and self._png_mod(nom)
        if p and messagebox.askyesno("Annuler", f"Supprimer ta version de {p.name} ?"):
            p.unlink()
            self.filtrer_textures()
            self.voir_texture()

    def importer_image(self):
        nom = self.texture_choisie()
        if not nom:
            messagebox.showinfo("Importer", "Choisis d'abord à gauche la texture à remplacer.")
            return
        f = filedialog.askopenfilename(title="Image à mettre à la place",
                                       filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp *.gif"), ("Tout", "*")])
        if not f:
            return
        try:
            dest, fmt, w, h = self.projet.importer_image(nom, f, self.var_remplir.get())
        except Exception as e:
            messagebox.showerror("Importer", f"Image illisible : {e}")
            return
        self.filtrer_textures()
        self.voir_texture()
        gris = " (en gris : le jeu la colorise)" if fmt.startswith("i") else ""
        self.dire(f"Image importée : {w}×{h}, format {fmt}{gris}.")

    def _modele_de_texture(self, nom):
        """Trouve le modèle (squelette de préférence) qui utilise cette texture."""
        import struct
        from .modeles import crc64
        parts = nom.split("/")
        if parts[0] != "objects" or len(parts) < 3:
            return None
        h = crc64(nom)
        motif = struct.pack("<II", h >> 32, h & 0xFFFFFFFF)
        A = self.projet.archive
        noms = A.noms(f"objects/{parts[1]}/")
        dls = [n for n in noms if n.endswith("DL") and motif in A.lire(n)]
        if not dls:
            return None
        skels = sorted(n for n in noms if n.endswith("Skel"))
        return skels[0] if skels else dls[0]

    def voir_sur_modele(self):
        nom = self.texture_choisie()
        if not nom:
            return
        m = self._modele_de_texture(nom)
        if not m:
            messagebox.showinfo("Voir en 3D", "Je ne trouve pas de modèle 3D qui utilise cette texture.\n"
                                "(Textures de décor : ouvre la scène en 3D depuis l'onglet Scènes, "
                                "Blender y affiche aussi tes textures.)")
            return
        self.ouvrir_blender(m)
        self.dire(f"Ouverture de {m.split('/')[-1]} dans Blender — tes textures s'y mettent à jour à chaque enregistrement.")

    # ================================================================ TEXTES
    def _onglet_textes(self):
        f = ttk.Frame(self.onglets, padding=6)
        self.onglets.add(f, text="  💬 Textes  ")
        gauche = ttk.Frame(f)
        gauche.pack(side="left", fill="y")
        l = ttk.Frame(gauche)
        l.pack(fill="x")
        ttk.Label(l, text="Langue :").pack(side="left")
        self.var_langue = tk.StringVar(value="fra")
        cb = ttk.Combobox(l, textvariable=self.var_langue, values=list(LANGUES), width=5, state="readonly")
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda _e: self.charger_textes())
        ttk.Label(gauche, text="Chercher (mots du dialogue ou numéro, ex. 1000) :").pack(anchor="w", pady=(6, 0))
        self.var_txt = tk.StringVar()
        e = ttk.Entry(gauche, textvariable=self.var_txt, width=48)
        e.pack(fill="x")
        e.bind("<KeyRelease>", lambda _e: self.filtrer_textes())
        self.var_txt_modif = tk.BooleanVar()
        ttk.Checkbutton(gauche, text="seulement mes textes modifiés", variable=self.var_txt_modif,
                        command=self.filtrer_textes).pack(anchor="w")
        self.liste_txt = tk.Listbox(gauche, width=60, height=30, activestyle="none")
        self.liste_txt.pack(fill="y", expand=True, pady=4)
        self.liste_txt.bind("<<ListboxSelect>>", lambda _e: self.voir_texte())

        droite = ttk.Frame(f, padding=(10, 0))
        droite.pack(side="left", fill="both", expand=True)
        self.lbl_txt = ttk.Label(droite, text="Choisis un dialogue à gauche.")
        self.lbl_txt.pack(anchor="w")
        outils = ttk.Frame(droite)
        outils.pack(anchor="w", pady=3)
        for nom, val in (("Rouge", "{COLOR:RED}"), ("Bleu clair", "{COLOR:LIGHTBLUE}"), ("Jaune", "{COLOR:YELLOW}"),
                         ("Normal", "{COLOR:DEFAULT}"), ("Nom du joueur", "{NAME}"), ("Nouvelle bulle", "{BOX_BREAK}\n"),
                         ("[A]", "[A]"), ("[B]", "[B]"), ("[Z]", "[Z]"), ("[C-Up]", "[C-Up]")):
            ttk.Button(outils, text=nom, width=len(nom) + 1,
                       command=lambda v=val: (self.editeur.insert("insert", v), self.apercu_texte())).pack(side="left")
        self.editeur = tk.Text(droite, height=10, width=70, font=("DejaVu Sans Mono", 11), undo=True, wrap="none")
        self.editeur.pack(fill="x")
        self.editeur.bind("<KeyRelease>", lambda _e: self.apercu_texte())
        b = ttk.Frame(droite)
        b.pack(anchor="w", pady=4)
        ttk.Button(b, text="💾 Enregistrer dans mon mod", command=self.enregistrer_texte).pack(side="left")
        ttk.Button(b, text="↩️  Remettre le texte du jeu", command=self.annuler_texte).pack(side="left", padx=4)
        ttk.Label(droite, text="Aperçu (bulles de 4 lignes × 32 caractères environ) :").pack(anchor="w", pady=(8, 0))
        self.apercu = tk.Text(droite, height=14, width=46, bg="#1c1c28", fg="white", font=("DejaVu Sans Mono", 12),
                              state="disabled", relief="flat", padx=10, pady=8)
        self.apercu.pack(anchor="w")
        for c, col in COULEURS_TK.items():
            self.apercu.tag_config(c, foreground=col)
        self.apercu.tag_config("code", foreground="#888888")
        self.apercu.tag_config("trop", background="#702020")
        self.apercu.tag_config("sep", foreground="#555577")
        self.lbl_avert = ttk.Label(droite, foreground="#b00000", wraplength=520)
        self.lbl_avert.pack(anchor="w")

    def _fichier_textes(self):
        return self.projet.dossier / "textes" / f"{self.var_langue.get()}.txt"

    def charger_textes(self):
        if not self.projet:
            return
        lg = LANGUES[self.var_langue.get()]
        self._msgs_jeu = {m[0]: m for m in textes.lire_ressource(self.projet.archive.lire(f"text/{lg}/{lg}"))}
        f = self._fichier_textes()
        self._msgs_mod = {m[0]: m for m in textes.depuis_fichier(f.read_text())} if f.exists() else {}
        self._lisible = {}
        self.filtrer_textes()

    def _texte(self, ident):
        m = self._msgs_mod.get(ident) or self._msgs_jeu[ident]
        return textes.decoder_message(m[3])

    def filtrer_textes(self):
        if not self.projet:
            return
        q = self.var_txt.get().lower().strip()
        self._txt_affiches = []
        self.liste_txt.delete(0, "end")
        for ident in sorted(set(self._msgs_jeu) | set(self._msgs_mod)):
            if self.var_txt_modif.get() and ident not in self._msgs_mod:
                continue
            t = self._texte(ident)
            propre = re.sub(r"\{[^}]*\}", "", t.replace("{NAME}", "Link")).replace("\n", " ")
            if q and q not in propre.lower() and q not in f"{ident:04x}" and q not in f"0x{ident:04x}":
                continue
            self._txt_affiches.append(ident)
            self.liste_txt.insert("end", f"{'★' if ident in self._msgs_mod else ' '} {ident:04X}  {propre[:55]}")

    def texte_choisi(self):
        sel = self.liste_txt.curselection()
        return self._txt_affiches[sel[0]] if sel else None

    def voir_texte(self):
        ident = self.texte_choisi()
        if ident is None:
            return
        self._ident = ident
        self.lbl_txt.config(text=f"Dialogue 0x{ident:04X}" + ("  (modifié ★)" if ident in self._msgs_mod else ""))
        self.editeur.delete("1.0", "end")
        self.editeur.insert("1.0", self._texte(ident))
        self.editeur.edit_reset()
        self.apercu_texte()

    def apercu_texte(self):
        t = self.editeur.get("1.0", "end-1c")
        ap = self.apercu
        ap.config(state="normal")
        ap.delete("1.0", "end")
        avert = []
        try:
            textes.encoder_message(t)
        except textes.ErreurTexte as e:
            avert.append(str(e).split(" : ", 1)[-1])
        bulles = re.split(r"\{BOX_BREAK(?:_DELAYED:[^}]*)?\}\n?", t)
        couleur = "DEFAULT"
        for k, bulle in enumerate(bulles):
            if k:
                ap.insert("end", "─" * 34 + "\n", "sep")
            lignes = bulle.split("\n")
            if len(lignes) > LIGNES_PAR_BULLE:
                avert.append(f"bulle {k + 1} : {len(lignes)} lignes (4 maximum, le reste sera coupé)")
            for ligne in lignes:
                visible = 0
                for m in re.finditer(r"\{([A-Z_0-9]+)(?::([^}]*))?\}|(\[[A-Za-z-]+\])|(.)", ligne):
                    nom, arg, bouton, car = m.groups()
                    if nom == "COLOR":
                        couleur = arg if arg in COULEURS_TK else "DEFAULT"
                    elif nom == "NAME":
                        ap.insert("end", "Link", couleur)
                        visible += 4
                    elif nom:
                        pass
                    else:
                        s = bouton or car
                        visible += 1
                        ap.insert("end", s, (couleur, "trop") if visible > LARGEUR_LIGNE else couleur)
                ap.insert("end", "\n")
                if visible > LARGEUR_LIGNE + 3:
                    avert.append(f"une ligne fait {visible} caractères (≈32 maximum) : coupe-la avec Entrée")
        ap.config(state="disabled")
        self.lbl_avert.config(text="\n".join(dict.fromkeys(avert)))

    def _sauver_fichier_mod(self):
        f = self._fichier_textes()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(textes.vers_fichier([self._msgs_mod[i] for i in sorted(self._msgs_mod)]))

    def enregistrer_texte(self):
        ident = getattr(self, "_ident", None)
        if ident is None:
            return
        try:
            b = textes.encoder_message(self.editeur.get("1.0", "end-1c"), ident)
        except textes.ErreurTexte as e:
            messagebox.showerror("Texte invalide", str(e))
            return
        _, typ, pos, _ = self._msgs_jeu.get(ident, (ident, 0, 0, b""))
        self._msgs_mod[ident] = (ident, typ, pos, b)
        self._sauver_fichier_mod()
        self.filtrer_textes()
        self.dire(f"Dialogue 0x{ident:04X} enregistré dans {self._fichier_textes().name}.")

    def annuler_texte(self):
        ident = getattr(self, "_ident", None)
        if ident in self._msgs_mod and messagebox.askyesno("Annuler", f"Remettre le texte d'origine de 0x{ident:04X} ?"):
            del self._msgs_mod[ident]
            self._sauver_fichier_mod()
            self.filtrer_textes()
            self.voir_texte()

    # ================================================================ MODÈLES 3D
    def _onglet_modeles(self):
        f = ttk.Frame(self.onglets, padding=6)
        self.onglets.add(f, text="  🧊 Modèles 3D  ")
        gauche = ttk.Frame(f)
        gauche.pack(side="left", fill="y")
        ttk.Label(gauche, text="Chercher (ex. épée, arbre, Link, Saria, gLinkAdult) :").pack(anchor="w")
        self.var_mod3d = tk.StringVar()
        e = ttk.Entry(gauche, textvariable=self.var_mod3d, width=48)
        e.pack(fill="x")
        e.bind("<KeyRelease>", lambda _e: self.filtrer_modeles())
        self.liste_mod3d = tk.Listbox(gauche, width=60, height=30, activestyle="none")
        self.liste_mod3d.pack(fill="y", expand=True, pady=4)
        droite = ttk.Frame(f, padding=(10, 0))
        droite.pack(side="left", fill="both", expand=True)
        ttk.Label(droite, wraplength=520, text=(
            "Les noms en « …Skel » sont des personnages complets (squelette : tous les membres, posés comme dans le jeu). "
            "Les noms en « …DL » sont des morceaux de modèle (une épée, un objet, une partie de décor).")).pack(anchor="w")
        b = ttk.Frame(droite)
        b.pack(anchor="w", pady=10)
        ttk.Button(b, text="🧊 Ouvrir dans Blender", command=self.ouvrir_blender).pack(side="left")
        ttk.Button(b, text="↩️  Annuler mes modifs 3D", command=self.annuler_modele).pack(side="left", padx=4)

        def remplacer_modele():
            from . import importer_modele
            importer_modele.remplacer(self)
        ttk.Button(b, text="📥 Remplacer par un modèle (FBX/OBJ/GLB)…", command=remplacer_modele).pack(side="left", padx=4)
        ttk.Label(droite, wraplength=520, foreground="#555", text=(
            "Dans Blender : Tab pour passer en mode Édition, puis déplace, agrandis, déforme les sommets "
            "(G, S, R), change les UV ou peins les couleurs. Ctrl+S envoie les changements au mod "
            "(ou bouton « Envoyer au mod » dans l'onglet SohModder, touche N).\n\n"
            "Tu peux tout faire : déplacer, ajouter (E pour extruder, subdiviser…), supprimer, changer les UV "
            "ou mettre ta propre image sur un matériau. Les morceaux dont tu changes la géométrie sont redessinés "
            "en entier ; ils restent attachés à leur membre et suivent donc les animations du jeu.\n"
            "Les zones blanches sont colorées par le jeu (tunique, etc.).\n\n"
            "📥 Modèle tout fait (Mixamo, Sketchfab...) : choisis le modèle du jeu à remplacer, clique le bouton, "
            "choisis ton fichier FBX / OBJ / GLB. Blender s'ouvre avec le nouveau modèle, à la bonne taille, "
            "rangé sur les membres du jeu. Attention : les textures sont réduites à 64×64 maximum (limite de la N64) "
            "et les jointures deviennent rigides (chaque morceau suit un seul membre). Détails : docs/08-modeles-3d.md.")
        ).pack(anchor="w")
        self.lbl_mod3d = ttk.Label(droite, wraplength=520)
        self.lbl_mod3d.pack(anchor="w", pady=10)

    def _dossier_modele(self, nom):
        parts = nom.split("/")
        return self.projet.dossier / "modeles" / parts[1] / parts[-1]

    def filtrer_modeles(self):
        if not self.projet:
            return
        q = self.var_mod3d.get().lower().split()
        from . import noms
        self._mod3d = [n for n in self._liste_modeles if noms.correspond_souple(n, q)][:3000]
        self.liste_mod3d.delete(0, "end")
        for n in self._mod3d:
            modif = (self._dossier_modele(n) / "modele.modif.json").exists()
            self.liste_mod3d.insert("end", ("★ " if modif else "   ") + noms.nom_ressource_complet(n))

    def modele_choisi(self):
        sel = self.liste_mod3d.curselection()
        return self._mod3d[sel[0]] if sel else None

    def ouvrir_blender(self, nom=None):
        nom = nom or self.modele_choisi()
        if not nom:
            return
        d = self._dossier_modele(nom)
        blend = d / "modele.blend"
        script = str(Path(__file__).resolve().parent / "blender_soh.py")
        if blend.exists():
            j = d / "modele.json"
            if not (d / "textures").is_dir() or (j.exists() and '"dl"' not in j.read_text()[:200000]):
                # textures du jeu absentes (projet récupéré par git : elles ne sont pas partagées) ou ancienne version
                # modèle ouvert avec une ancienne version : on complète ses infos pour la géométrie libre
                from .modeles import Modeles
                Modeles(self.projet.archive, self.projet.infos_textures).exporter(nom, d)
            args = [str(blend), "--python", script]
        else:
            self.dire("Extraction du modèle…")
            from .modeles import Modeles
            json_f, n = Modeles(self.projet.archive, self.projet.infos_textures).exporter(nom, d)
            if n == 0:
                messagebox.showinfo("Rien à afficher", "Ce modèle ne contient pas de sommets lisibles.")
                return
            args = ["--python", script, "--", str(json_f)]
        try:
            subprocess.Popen(commande_blender(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except FileNotFoundError as e:
            messagebox.showerror("Blender", str(e))
            return
        self.lbl_mod3d.config(text=f"Ouvert dans Blender : {nom}\nDossier : {d}")
        self.dire("Blender s'ouvre… (quelques secondes)")
        self.after(4000, self.filtrer_modeles)

    def annuler_modele(self):
        nom = self.modele_choisi()
        if nom and messagebox.askyesno("Annuler", f"Supprimer tes modifications 3D de {nom.split('/')[-1]} ?"):
            shutil.rmtree(self._dossier_modele(nom), ignore_errors=True)
            self.filtrer_modeles()

    # ================================================================ SONS
    def _onglet_sons(self):
        f = ttk.Frame(self.onglets, padding=6)
        self.onglets.add(f, text="  🔊 Sons  ")
        gauche = ttk.Frame(f)
        gauche.pack(side="left", fill="y")
        ttk.Label(gauche, text="Chercher (ex. Adult Link, Navi, Chicken, Door, Sword) :").pack(anchor="w")
        self.var_son = tk.StringVar()
        e = ttk.Entry(gauche, textvariable=self.var_son, width=48)
        e.pack(fill="x")
        e.bind("<KeyRelease>", lambda _e: self.filtrer_sons())
        self.var_sons_modif = tk.BooleanVar()
        ttk.Checkbutton(gauche, text="seulement mes sons remplacés", variable=self.var_sons_modif,
                        command=self.filtrer_sons).pack(anchor="w")
        self.liste_sons = tk.Listbox(gauche, width=60, height=30, activestyle="none")
        self.liste_sons.pack(fill="y", expand=True, pady=4)
        self.liste_sons.bind("<<ListboxSelect>>", lambda _e: self.voir_son())
        self.liste_sons.bind("<Double-1>", lambda _e: self.ecouter_son(False))
        droite = ttk.Frame(f, padding=(10, 0))
        droite.pack(side="left", fill="both", expand=True)
        self.lbl_son = ttk.Label(droite, text="Choisis un son à gauche (double-clic pour l'écouter).", wraplength=520)
        self.lbl_son.pack(anchor="w")
        b = ttk.Frame(droite)
        b.pack(anchor="w", pady=8)
        ttk.Button(b, text="▶️ Écouter l'original", command=lambda: self.ecouter_son(False)).pack(side="left")
        ttk.Button(b, text="▶️ Écouter le mien", command=lambda: self.ecouter_son(True)).pack(side="left", padx=4)
        b = ttk.Frame(droite)
        b.pack(anchor="w")
        ttk.Button(b, text="🎵 Remplacer par un fichier…", command=self.remplacer_son).pack(side="left")
        ttk.Button(b, text="💾 Exporter l'original en WAV…", command=self.exporter_son).pack(side="left", padx=4)
        ttk.Button(b, text="↩️  Remettre l'original", command=self.annuler_son).pack(side="left")
        ttk.Label(droite, wraplength=520, foreground="#555", text=(
            "Ce sont tous les bruitages, cris, voix et instruments du jeu (449). "
            "« Remplacer » accepte WAV, MP3, OGG ou FLAC : SohModder le convertit tout seul "
            "(mono, bonne fréquence, volume réglé) et le range dans le dossier sons/ de ton mod.\n\n"
            "Astuce : garde une durée proche de l'original pour les bruitages courts. "
            "Les instruments servent aux musiques : en remplacer un change toutes les musiques qui l'utilisent !")
        ).pack(anchor="w", pady=10)

    def filtrer_sons(self):
        if not self.projet:
            return
        from . import sons
        if not hasattr(self, "_liste_sons_jeu") or self._sons_de is not self.projet:
            self._liste_sons_jeu, self._sons_de = sons.liste(self.projet.archive), self.projet
        q = self.var_son.get().lower().split()
        d = self.projet.dossier / "sons"
        mod = {p.stem for p in d.glob("*.wav")} if d.is_dir() else set()
        self._sons = [(n, c) for n, c in self._liste_sons_jeu if all(w in n.lower() for w in q)
                      and (not self.var_sons_modif.get() or n in mod)]
        self.liste_sons.delete(0, "end")
        for n, _ in self._sons:
            self.liste_sons.insert("end", ("★ " if n in mod else "   ") + n)

    def son_choisi(self):
        sel = self.liste_sons.curselection()
        return self._sons[sel[0]] if sel else (None, None)

    def _wav_mod(self, nom):
        return self.projet.dossier / "sons" / f"{nom}.wav"

    def voir_son(self):
        from . import sons
        nom, chemin = self.son_choisi()
        if not nom:
            return
        hz = sons.frequence(self.projet.archive, chemin)
        txt = f"{nom}\nfréquence d'origine : {hz} Hz"
        w = self._wav_mod(nom)
        if w.exists():
            import wave
            with wave.open(str(w)) as x:
                txt += f"\n★ remplacé par ton son ({x.getnframes() / x.getframerate():.2f} s)"
        self.lbl_son.config(text=txt)

    def ecouter_son(self, le_mien):
        from . import sons
        nom, chemin = self.son_choisi()
        if not nom:
            return
        try:
            if le_mien:
                f = self._wav_mod(nom)
                if not f.exists():
                    self.dire("Tu n'as pas encore remplacé ce son.")
                    return
            else:
                f = Path(self.projet.dossier / "original" / "sons" / f"{nom}.wav")
                f.parent.mkdir(parents=True, exist_ok=True)
                sons.exporter_wav(self.projet.archive, chemin, f)
            sons.jouer(f)
        except Exception as e:
            messagebox.showerror("Écouter", str(e))

    def exporter_son(self):
        from . import sons
        nom, chemin = self.son_choisi()
        if not nom:
            return
        f = filedialog.asksaveasfilename(defaultextension=".wav", initialfile=f"{nom}.wav", filetypes=[("WAV", "*.wav")])
        if f:
            sons.exporter_wav(self.projet.archive, chemin, f)
            self.dire(f"Exporté : {f}")

    def remplacer_son(self):
        from . import sons
        nom, chemin = self.son_choisi()
        if not nom:
            messagebox.showinfo("Remplacer", "Choisis d'abord à gauche le son à remplacer.")
            return
        f = filedialog.askopenfilename(title=f"Son à mettre à la place de « {nom} »",
                                       filetypes=[("Sons", "*.wav *.mp3 *.ogg *.flac"), ("Tout", "*")])
        if not f:
            return
        try:
            duree = sons.preparer_remplacement(f, self._wav_mod(nom), sons.frequence(self.projet.archive, chemin))
        except Exception as e:
            messagebox.showerror("Remplacer", f"Son illisible : {e}")
            return
        self.filtrer_sons()
        self.dire(f"« {nom} » remplacé ({duree:.2f} s). Fabrique le mod pour l'entendre en jeu.")

    def annuler_son(self):
        nom, _ = self.son_choisi()
        w = nom and self._wav_mod(nom)
        if w and w.exists() and messagebox.askyesno("Remettre l'original", f"Supprimer ton son pour « {nom} » ?"):
            w.unlink()
            self.filtrer_sons()

    # ================================================================ SCÈNES / MAP
    COULEURS_CAT = {"EN_BOX": "#f0c000", "EN_ITEM00": "#f0e060", "OBJ_TSUBO": "#c08040", "EN_KUSA": "#40a040"}

    def _onglet_scenes(self):
        f = ttk.Frame(self.onglets, padding=6)
        self._f_scenes = f
        self.onglets.add(f, text="  🗺️ Scènes  ")
        haut = ttk.Frame(f)
        haut.pack(fill="x")
        ttk.Label(haut, text="Lieu :").pack(side="left")
        self.var_scene = tk.StringVar()
        self.cb_scene = ttk.Combobox(haut, textvariable=self.var_scene, width=38)
        self.cb_scene.pack(side="left")
        from .interface import combobox_cherchable
        combobox_cherchable(self.cb_scene, lambda: list(getattr(self, "_noms_scenes", {})), self.choisir_scene,
                            extra=lambda v: self._noms_scenes.get(v, ""))
        ttk.Label(haut, text="  Salle :").pack(side="left")
        self.var_salle = tk.StringVar()
        self.cb_salle = ttk.Combobox(haut, textvariable=self.var_salle, width=8, state="readonly")
        self.cb_salle.pack(side="left")
        self.cb_salle.bind("<<ComboboxSelected>>", lambda _e: self.choisir_salle())
        ttk.Label(haut, text="  Version :").pack(side="left")
        self.var_couche = tk.StringVar()
        self.cb_couche = ttk.Combobox(haut, textvariable=self.var_couche, width=18, state="readonly")
        self.cb_couche.pack(side="left")
        self.cb_couche.bind("<<ComboboxSelected>>", lambda _e: self.choisir_couche())
        ttk.Button(haut, text="🧊 Ouvrir en 3D (Blender)", command=self.scene_blender).pack(side="left", padx=6)
        ttk.Button(haut, text="↩️  Remettre d'origine", command=self.scene_annuler).pack(side="left")
        ttk.Button(haut, text="✨ Créer une nouvelle scène…", command=self.creer_scene).pack(side="right")
        ttk.Button(haut, text="🚪 Sorties du lieu…", command=self.sorties_lieu).pack(side="right", padx=4)

        bas = ttk.Frame(f)
        bas.pack(fill="both", expand=True, pady=6)
        self.carte = tk.Canvas(bas, width=600, height=560, bg="#1b1e24", highlightthickness=0)
        self.carte.pack(side="left", fill="both", expand=True)
        self.carte.bind("<Button-1>", self.carte_clic)
        self.carte.bind("<B1-Motion>", self.carte_glisser)
        self.carte.bind("<ButtonRelease-1>", lambda _e: self.carte_lacher())
        self.carte.bind("<Button-4>", lambda e: self.carte_zoom(1.2, e))
        self.carte.bind("<Button-5>", lambda e: self.carte_zoom(1 / 1.2, e))
        self.carte.bind("<MouseWheel>", lambda e: self.carte_zoom(1.2 if e.delta > 0 else 1 / 1.2, e))
        self.carte.bind("<Button-3>", lambda e: setattr(self, "_pan", (e.x, e.y)))
        self.carte.bind("<B3-Motion>", self.carte_pan)
        self.carte.bind("<Configure>", lambda _e: self.dessiner_carte())

        droite = ttk.Frame(bas, padding=(8, 0))
        droite.pack(side="left", fill="y")
        self.liste_act = tk.Listbox(droite, width=46, height=7, activestyle="none", exportselection=False)
        self.liste_act.pack(fill="x")
        self.liste_act.bind("<<ListboxSelect>>", lambda _e: self.choisir_acteur(self.liste_act.curselection()[0]
                                                                                 if self.liste_act.curselection() else None))
        form = ttk.LabelFrame(droite, text=" Acteur sélectionné ", padding=6)
        form.pack(fill="x", pady=6)
        self.var_act = {k: tk.StringVar() for k in ("type", "x", "y", "z", "rot", "params")}
        ttk.Label(form, text="Quoi :").grid(row=0, column=0, sticky="w")
        self.cb_type = ttk.Combobox(form, textvariable=self.var_act["type"], width=36)
        self.cb_type.grid(row=0, column=1, columnspan=3, sticky="w")
        self.cb_type.bind("<KeyRelease>", self._filtrer_types)
        for i, (k, t) in enumerate((("x", "X"), ("y", "Hauteur (Y)"), ("z", "Z"))):
            ttk.Label(form, text=t).grid(row=1 + i, column=0, sticky="w")
            ttk.Entry(form, textvariable=self.var_act[k], width=10).grid(row=1 + i, column=1, sticky="w")
        ttk.Label(form, text="Rotation (°)").grid(row=4, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.var_act["rot"], width=10).grid(row=4, column=1, sticky="w")
        ttk.Label(form, text="Paramètres").grid(row=5, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.var_act["params"], width=10).grid(row=5, column=1, sticky="w")
        ttk.Label(form, foreground="#777", text="(0x…, change la variante :\ncontenu d'un coffre, type de Kokiri…)").grid(
            row=5, column=2, columnspan=2, sticky="w")
        ttk.Button(form, text="✔ Appliquer", command=self.appliquer_acteur).grid(row=6, column=0, columnspan=2, sticky="w", pady=4)
        self.details = ttk.LabelFrame(droite, text=" Détails ", padding=6)
        self.details.pack(fill="x")
        # coffre
        self.cadre_coffre = ttk.Frame(self.details)
        ttk.Label(self.cadre_coffre, text="Contenu :").grid(row=0, column=0, sticky="w")
        self.var_contenu = tk.StringVar()
        self.cb_contenu = ttk.Combobox(self.cadre_coffre, textvariable=self.var_contenu, width=34, state="readonly")
        self.cb_contenu.grid(row=0, column=1, sticky="w")
        ttk.Label(self.cadre_coffre, text="Type :").grid(row=1, column=0, sticky="w")
        self.var_type_coffre = tk.StringVar()
        self.cb_type_coffre = ttk.Combobox(self.cadre_coffre, textvariable=self.var_type_coffre, width=34, state="readonly",
                                           values=[f"{v} [{k}]" for k, v in scenes.TYPES_COFFRE.items()])
        self.cb_type_coffre.grid(row=1, column=1, sticky="w")
        ttk.Label(self.cadre_coffre, text="N° (0-31) :").grid(row=2, column=0, sticky="w")
        self.var_drapeau = tk.StringVar()
        ttk.Spinbox(self.cadre_coffre, from_=0, to=31, textvariable=self.var_drapeau, width=5).grid(row=2, column=1, sticky="w")
        ttk.Label(self.cadre_coffre, foreground="#777", text="(chaque coffre d'une scène doit avoir un n° différent,\n"
                  "sinon en ouvrir un « ouvre » aussi l'autre)").grid(row=3, column=0, columnspan=2, sticky="w")
        # dialogues
        self.cadre_dlg = ttk.Frame(self.details)
        ttk.Label(self.cadre_dlg, text="Ce que ce personnage peut dire (double-clic pour modifier) :").pack(anchor="w")
        self.liste_dlg = tk.Listbox(self.cadre_dlg, width=46, height=4, activestyle="none")
        self.liste_dlg.pack(fill="x")
        self.liste_dlg.bind("<Double-Button-1>", lambda _e: self.modifier_dialogue_acteur())
        ttk.Button(self.cadre_dlg, text="✏️ Modifier ce dialogue", command=self.modifier_dialogue_acteur).pack(anchor="w", pady=2)
        self.lbl_rien = ttk.Label(self.details, foreground="#777", text="Rien de plus à régler pour cet acteur.")
        b = ttk.Frame(droite)
        b.pack(fill="x", pady=(6, 0))
        ttk.Button(b, text="➕ Dupliquer", command=self.dupliquer_acteur).pack(side="left")
        ttk.Button(b, text="🗑️ Supprimer", command=self.supprimer_acteur).pack(side="left", padx=4)
        ttk.Button(droite, text="💾 Enregistrer la scène dans mon mod", command=self.enregistrer_scene).pack(fill="x", pady=8)
        ttk.Label(droite, foreground="#555", wraplength=330, text=(
            "Carte vue du dessus : clic = choisir, glisser = déplacer, molette = zoom, clic droit glissé = se déplacer. "
            "Points : jaune = coffres/objets, bleu = personnages, rouge = ennemis, gris = autres.")).pack(anchor="w")
        self._acteurs, self._tris2d, self._sel, self._vue = [], [], None, None

    def _archive_vue(self):
        """archive du jeu + tes lieux (« Mes lieux ») : les lieux se lisent comme ceux du jeu"""
        return self.projet.archive_vue

    def charger_scenes(self):
        self._vue_scenes = self._archive_vue()
        self._scenes = scenes.scenes(self._vue_scenes)
        self._noms_scenes = scenes.liste_scenes(self.projet, self._scenes)
        self.cb_scene["values"] = list(self._noms_scenes)
        num, _, _ = scenes.table_acteurs(self._sources())
        self._types = sorted(f"{nom} — {scenes.NOMS_FR.get(nom, '')}".rstrip(" —") + f" [0x{i:04X}]" for i, nom in num.items())
        self.cb_type["values"] = self._types

    def _rafraichir_scenes(self):
        """un lieu a été créé / exporté depuis Blender / modifié dans le Monde 3D : on relit la liste et la salle affichée"""
        try:
            if self._archive_vue() is getattr(self, "_vue_scenes", None):
                return
        except Exception:
            return
        courante = self._noms_scenes.get(self.var_scene.get())
        self.charger_scenes()
        if courante in self._scenes:
            self.var_scene.set(next(n for n, s in self._noms_scenes.items() if s == courante))
            salle = self.var_salle.get()
            self.choisir_scene()
            if salle.isdigit() and int(salle) < len(self._salles):
                self.cb_salle.current(int(salle))
                self.choisir_salle()

    def _sources(self):
        return self.projet.conf.get("sources_soh") or (str(SOURCES_DEFAUT) if (SOURCES_DEFAUT / "soh").is_dir() else "")

    def _filtrer_types(self, _e=None):
        q = self.var_act["type"].get().lower()
        self.cb_type["values"] = [t for t in self._types if q in t.lower()] or self._types

    def choisir_scene(self):
        s = self._noms_scenes.get(self.var_scene.get())
        if not s:
            return
        self._salles = self._scenes[s]
        self.cb_salle["values"] = [str(i) for i in range(len(self._salles))]
        self.cb_salle.current(0)
        self.choisir_salle()

    def choisir_salle(self):
        salle = self._salles[int(self.var_salle.get())]
        A = self._archive_vue()
        if scenes.lieu_de(salle):  # un lieu à toi n'a qu'une version (pas d'enfant/adulte, jour/nuit)
            self._couches = [("Une seule version (ton lieu)", salle)]
        else:
            self._couches = [c for c in scenes.couches(A, salle) if c[1] in A]
        self.cb_couche["values"] = [c[0] for c in self._couches]
        self.cb_couche.current(0)
        self.choisir_couche()

    def choisir_couche(self):
        self._ressource = self._couches[self.cb_couche.current()][1]
        A = self._archive_vue()
        acteurs, _, dls = scenes.contenu(A, self._ressource)
        # un lieu à toi : les acteurs sont DÉJÀ dans la ressource (construite depuis lieux/<lieu>/export.json)
        modif = None if scenes.lieu_de(self._ressource) else scenes.acteurs_du_mod(
            scenes.dossier_couche(self.projet, self._ressource))
        self._acteurs = [dict(a) for a in (modif if modif is not None else acteurs)]
        self.dire("Lecture de la géométrie de la salle…")
        from .modeles import Modeles, lire_sommets
        M = Modeles(A)
        cache, tris = {}, []
        for dl in dls:
            for _t in M.triangles(dl):
                refs = _t[1]
                pts = []
                for chemin, i, _m in refs:
                    if chemin not in cache:
                        cache[chemin] = lire_sommets(A.lire(chemin))
                    v = cache[chemin][i]
                    pts.append((v[0], v[1], v[2]))
                tris.append(pts)
        self._tris2d = tris
        xs = [p[0] for t in tris for p in t] + [a["x"] for a in self._acteurs] or [0]
        zs = [p[2] for t in tris for p in t] + [a["z"] for a in self._acteurs] or [0]
        self._vue = [min(xs), min(zs), max(xs) - min(xs) or 1, max(zs) - min(zs) or 1]
        self._sel = None
        self.lister_acteurs()
        self.dessiner_carte()
        self.dire(f"{len(self._acteurs)} acteurs, {len(tris)} triangles." + (" (version modifiée ★)" if modif else ""))

    def _nom(self, a):
        return scenes.nom_acteur(self._sources(), a["id"])

    def lister_acteurs(self):
        self.liste_act.delete(0, "end")
        for i, a in enumerate(self._acteurs):
            self.liste_act.insert("end", f"{i:3d}  {self._nom(a)}")
        if self._sel is not None and self._sel < len(self._acteurs):
            self.liste_act.selection_set(self._sel)
            self.liste_act.see(self._sel)

    # --- carte
    def _ecran(self, x, z):
        w, h = self.carte.winfo_width(), self.carte.winfo_height()
        x0, z0, dx, dz = self._vue
        e = min((w - 40) / dx, (h - 40) / dz)
        return 20 + (x - x0) * e, 20 + (z - z0) * e

    def _monde(self, px, pz):
        w, h = self.carte.winfo_width(), self.carte.winfo_height()
        x0, z0, dx, dz = self._vue
        e = min((w - 40) / dx, (h - 40) / dz)
        return (px - 20) / e + x0, (pz - 20) / e + z0

    def dessiner_carte(self):
        c = self.carte
        c.delete("all")
        if not self._vue:
            c.create_text(300, 280, text="Choisis un lieu en haut", fill="#888")
            return
        ys = [p[1] for t in self._tris2d for p in t] or [0]
        ymin, ymax = min(ys), max(ys) or 1
        for t in self._tris2d[:12000]:
            pts = [v for p in t for v in self._ecran(p[0], p[2])]
            hauteur = (sum(p[1] for p in t) / 3 - ymin) / ((ymax - ymin) or 1)
            g = int(45 + 70 * hauteur)
            c.create_polygon(*pts, fill=f"#{g:02x}{g + 8:02x}{g:02x}", outline="")
        num, _, _ = scenes.table_acteurs(self._sources())
        for i, a in enumerate(self._acteurs):
            x, y = self._ecran(a["x"], a["z"])
            nom = num.get(a["id"], "")
            col = self.COULEURS_CAT.get(nom) or ("#ff5050" if nom.startswith(("EN_", "BOSS_")) and nom in
                                                    ("EN_SW", "EN_ST", "EN_DEKUBABA", "EN_OKUTA", "EN_TITE", "EN_TEST",
                                                     "EN_ZF", "EN_FIREFLY", "EN_SKB", "EN_RD", "EN_DODONGO", "EN_PEEHAT",
                                                     "EN_WALLMAS", "EN_BILI", "EN_BB", "EN_TP", "EN_KAREBABA")
                                                    else "#60a0ff" if nom in scenes.NOMS_FR or nom.startswith("EN_") else "#999")
            r = 7 if i == self._sel else 4
            c.create_oval(x - r, y - r, x + r, y + r, fill=col, outline="white" if i == self._sel else "")
            if i == self._sel:
                ang = a["ry"] * 3.14159 / 32768
                import math
                c.create_line(x, y, x + 14 * math.sin(ang), y + 14 * math.cos(ang), fill="white", width=2)
                c.create_text(x + 10, y - 10, text=self._nom(a), fill="white", anchor="w")

    def carte_clic(self, e):
        best, dmin = None, 12
        for i, a in enumerate(self._acteurs):
            x, y = self._ecran(a["x"], a["z"])
            d = ((x - e.x) ** 2 + (y - e.y) ** 2) ** 0.5
            if d < dmin:
                best, dmin = i, d
        self._glisse = best is not None
        if best is not None:
            self.choisir_acteur(best)

    def carte_glisser(self, e):
        if self._sel is None or not getattr(self, "_glisse", False):
            return
        x, z = self._monde(e.x, e.y)
        self._acteurs[self._sel]["x"], self._acteurs[self._sel]["z"] = round(x), round(z)
        self.var_act["x"].set(str(round(x)))
        self.var_act["z"].set(str(round(z)))
        self.dessiner_carte()

    def carte_lacher(self):
        self._glisse = False

    def carte_zoom(self, f, e):
        if not self._vue:
            return
        mx, mz = self._monde(e.x, e.y)
        x0, z0, dx, dz = self._vue
        self._vue = [mx - (mx - x0) / f, mz - (mz - z0) / f, dx / f, dz / f]
        self.dessiner_carte()

    def carte_pan(self, e):
        if not self._vue:
            return
        ax, az = self._monde(*self._pan)
        bx, bz = self._monde(e.x, e.y)
        self._vue[0] -= bx - ax
        self._vue[1] -= bz - az
        self._pan = (e.x, e.y)
        self.dessiner_carte()

    # --- édition
    def choisir_acteur(self, i):
        self._sel = i
        if i is None:
            return
        a = self._acteurs[i]
        num, _, _ = scenes.table_acteurs(self._sources())
        nom = num.get(a["id"], "")
        self.var_act["type"].set(f"{nom} — {scenes.NOMS_FR.get(nom, '')}".rstrip(" —") + f" [0x{a['id']:04X}]")
        for k in ("x", "y", "z"):
            self.var_act[k].set(str(round(a[k])))
        self.var_act["rot"].set(str(round((a["ry"] & 0xFFFF) * 360 / 65536)))
        self.var_act["params"].set(f"0x{a['params']:04X}")
        self.remplir_details(nom, a)
        self.lister_acteurs()
        self.dessiner_carte()

    def remplir_details(self, nom, a):
        for w in (self.cadre_coffre, self.cadre_dlg, self.lbl_rien):
            w.pack_forget()
        if nom == "EN_BOX":
            gi = scenes.objets_a_donner(self._sources())
            self.cb_contenu["values"] = [n for _, n in gi]
            item = (a["params"] >> 5) & 0x7F
            self.var_contenu.set(next((n for i, n in gi if i == item), f"[0x{item:02X}]"))
            t = (a["params"] >> 12) & 0xF
            self.var_type_coffre.set(f"{scenes.TYPES_COFFRE.get(t, 'Type ' + str(t))} [{t}]")
            self.var_drapeau.set(str(a["params"] & 0x1F))
            self.cadre_coffre.pack(fill="x")
            return
        ids = set(self._msgs_jeu) | set(self._msgs_mod) if hasattr(self, "_msgs_jeu") else set()
        dlg = scenes.dialogues_acteur(self._sources(), nom, ids) if nom else []
        self._dlg_acteur = dlg
        if dlg:
            self.liste_dlg.delete(0, "end")
            for i in dlg:
                t = re.sub(r"\{[^}]*\}", "", self._texte(i).replace("{NAME}", "Link")).replace("\n", " ")
                self.liste_dlg.insert("end", f"{'★' if i in self._msgs_mod else ' '} {i:04X}  {t[:44]}")
            self.cadre_dlg.pack(fill="x")
        else:
            self.lbl_rien.pack(anchor="w")

    def modifier_dialogue_acteur(self):
        sel = self.liste_dlg.curselection()
        if not sel:
            return
        ident = self._dlg_acteur[sel[0]]
        self.onglets.select(1)  # onglet Textes
        self.var_txt.set(f"{ident:04x}")
        self.var_txt_modif.set(False)
        self.filtrer_textes()
        if ident in self._txt_affiches:
            k = self._txt_affiches.index(ident)
            self.liste_txt.selection_clear(0, "end")
            self.liste_txt.selection_set(k)
            self.liste_txt.see(k)
            self.voir_texte()
        self.dire(f"Dialogue 0x{ident:04X} : modifie-le puis « Enregistrer dans mon mod », et reviens à l'onglet Scènes.")

    def appliquer_acteur(self):
        if self._sel is None:
            return
        a = self._acteurs[self._sel]
        try:
            m = re.search(r"\[0x([0-9A-Fa-f]+)\]", self.var_act["type"].get())
            if m:
                a["id"] = int(m.group(1), 16)
            for k in ("x", "y", "z"):
                a[k] = int(float(self.var_act[k].get()))
            ry = round(float(self.var_act["rot"].get()) * 65536 / 360) & 0xFFFF
            a["ry"] = ry - 0x10000 if ry >= 0x8000 else ry
            a["params"] = int(self.var_act["params"].get(), 0) & 0xFFFF
            if scenes.table_acteurs(self._sources())[0].get(a["id"]) == "EN_BOX" and self.var_contenu.get():
                item = int(re.search(r"\[0x([0-9A-Fa-f]+)\]", self.var_contenu.get()).group(1), 16)
                typ = int(re.search(r"\[(\d+)\]", self.var_type_coffre.get()).group(1))
                a["params"] = (typ << 12) | (item << 5) | (int(self.var_drapeau.get()) & 0x1F)
                self.var_act["params"].set(f"0x{a['params']:04X}")
        except ValueError as e:
            messagebox.showerror("Valeur invalide", str(e))
            return
        self.lister_acteurs()
        self.dessiner_carte()

    def dupliquer_acteur(self):
        if self._sel is None:
            if not self._vue:
                return
            x0, z0, dx, dz = self._vue
            self._acteurs.append({"id": 0x000A, "x": x0 + dx / 2, "y": 0, "z": z0 + dz / 2, "rx": 0, "ry": 0, "rz": 0,
                                  "params": 0})
        else:
            a = dict(self._acteurs[self._sel])
            a["x"] += 40
            a["z"] += 40
            self._acteurs.append(a)
        self.choisir_acteur(len(self._acteurs) - 1)

    def supprimer_acteur(self):
        if self._sel is not None:
            del self._acteurs[self._sel]
            self._sel = None
            self.lister_acteurs()
            self.dessiner_carte()

    def enregistrer_scene(self):
        if not getattr(self, "_ressource", None):
            return
        lieu = scenes.lieu_de(self._ressource)
        if lieu:  # ton lieu : les acteurs sont rangés dans lieux/<lieu>/export.json (la source unique, Blender la relit)
            try:
                lieux.ecrire_acteurs(self.projet, lieu[0], lieu[1], [dict(a, nom=self._nom(a)) for a in self._acteurs])
            except ValueError as e:
                messagebox.showinfo("Lieu", str(e))
                return
            self.dire(f"Lieu enregistré ({len(self._acteurs)} acteurs). Si ce lieu est ouvert dans Blender, "
                      "ferme-le et rouvre-le pour retrouver les acteurs. Jouer > Fabriquer pour tester.")
            return
        d = scenes.dossier_couche(self.projet, self._ressource)
        d.mkdir(parents=True, exist_ok=True)
        (d / "couche.json").write_text(json.dumps({"ressource": self._ressource}))
        (d / "acteurs.json").write_text(json.dumps({"acteurs": self._acteurs}))
        self.dire(f"Scène enregistrée ({len(self._acteurs)} acteurs). Va dans Jouer > Fabriquer pour tester.")

    def scene_annuler(self):
        if getattr(self, "_ressource", None) and scenes.lieu_de(self._ressource):
            self.choisir_couche()  # relit le lieu : abandonne ce qui n'est pas enregistré
            self.dire("Changements non enregistrés abandonnés (les acteurs d'un lieu à toi viennent de Blender / de ton dernier enregistrement).")
            return
        if getattr(self, "_ressource", None) and messagebox.askyesno("Remettre d'origine",
                                                                     "Effacer tes modifications de cette version de la salle ?"):
            shutil.rmtree(scenes.dossier_couche(self.projet, self._ressource), ignore_errors=True)
            self.choisir_couche()

    # --- sorties d'un lieu
    def _noms_entrees(self):
        from . import creation
        noms = {e: n.strip("★ ") for e, n in debug.entrees(self._sources())}
        for d in (self.projet.dossier / "creations").glob("*/config.json"):
            cfg = json.loads(d.read_text())
            e = creation.entree_emplacement(self._sources(), cfg["emplacement"])
            noms[e] = f"✨ Ma scène : {cfg['nom']}"
        return noms

    def sorties_lieu(self):
        if not getattr(self, "_ressource", None):
            messagebox.showinfo("Choisis un lieu", "Choisis d'abord un lieu en haut.")
            return
        if scenes.lieu_de(self._ressource):
            messagebox.showinfo("Sorties du lieu", "Les sorties de ton lieu se règlent dans l'onglet « Mes lieux » (graphe : "
                                "clique sur une flèche pour changer où elle mène).")
            return
        scene = scenes.fichier_scene(self._ressource)
        f = scenes.dossier_couche(self.projet, scene).parent / "_scene" / "sorties.json"
        f = self.projet.dossier / "scenes" / scene.split("/")[-2] / "_scene" / "sorties.json"
        sorties = json.loads(f.read_text())["sorties"] if f.exists() else scenes.sorties_scene(self.projet.archive, scene)
        orig = scenes.sorties_scene(self.projet.archive, scene)
        noms = self._noms_entrees()
        choix = sorted(set(noms.values()), key=lambda n: (not n.startswith("✨"), n))
        par_nom = {v: k for k, v in noms.items()}
        fen = tk.Toplevel(self)
        fen.title("Sorties du lieu")
        fen.transient(self)
        ttk.Label(fen, padding=8, wraplength=520, text=(
            "Chaque ligne est une sortie de ce lieu (une porte, un chemin, un trou…), avec l'endroit où elle mène. "
            "Change la destination pour envoyer Link ailleurs, par exemple dans ta scène créée ✨.")).pack()
        cadre = ttk.Frame(fen, padding=8)
        cadre.pack()
        variables = []
        for i, e in enumerate(sorties):
            ttk.Label(cadre, text=f"Sortie {i + 1} (à l'origine : {noms.get(orig[i] if i < len(orig) else e, hex(e))})").grid(
                row=i, column=0, sticky="w")
            v = tk.StringVar(value=noms.get(e, f"0x{e:03X}"))
            ttk.Combobox(cadre, textvariable=v, values=choix, width=40).grid(row=i, column=1, sticky="w", padx=6)
            variables.append(v)

        def enregistrer():
            nouv = []
            for v, e in zip(variables, sorties):
                t = v.get()
                nouv.append(par_nom.get(t, int(t, 0) if t.startswith("0x") else e))
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"ressource": scene, "sorties": nouv}))
            fen.destroy()
            self.dire("Sorties enregistrées. Fabriquer et jouer pour essayer.")

        b = ttk.Frame(fen, padding=8)
        b.pack()
        ttk.Button(b, text="💾 Enregistrer", command=enregistrer).pack(side="left")
        ttk.Button(b, text="↩️ Remettre d'origine", command=lambda: (f.unlink() if f.exists() else None, fen.destroy())).pack(
            side="left", padx=6)

    # --- création de scènes (Blender)
    def creer_scene(self):
        from . import creation
        fen = tk.Toplevel(self)
        fen.title("Créer une scène")
        fen.transient(self)
        ttk.Label(fen, padding=10, wraplength=460, text=(
            "Ta scène remplace une salle de test inutilisée du jeu. Tu la construis dans Blender (sol, murs, "
            "escaliers, textures du jeu, coffres, ennemis…), puis tu la testes en un clic.")).pack()
        f = ttk.Frame(fen, padding=10)
        f.pack()
        ttk.Label(f, text="Nom :").grid(row=0, column=0, sticky="w")
        v_nom = tk.StringVar(value="Ma scène")
        ttk.Entry(f, textvariable=v_nom, width=30).grid(row=0, column=1, sticky="w")
        ttk.Label(f, text="Emplacement :").grid(row=1, column=0, sticky="w")
        existants = {p.name for p in (self.projet.dossier / "creations").glob("*") if (p / "config.json").exists()}
        choix = [f"{k}{' (déjà utilisée : la rouvrir)' if k in existants else ''}" for k in creation.EMPLACEMENTS]
        v_emp = tk.StringVar(value=choix[0])
        ttk.Combobox(f, textvariable=v_emp, values=choix, state="readonly", width=40).grid(row=1, column=1, sticky="w")
        ttk.Label(f, text="Ambiance :").grid(row=2, column=0, sticky="w")
        v_amb = tk.StringVar(value="exterieur")
        ttk.Radiobutton(f, text="Extérieur (ciel, lumière de la forêt)", value="exterieur", variable=v_amb).grid(row=2, column=1, sticky="w")
        ttk.Radiobutton(f, text="Intérieur (lumière de maison)", value="interieur", variable=v_amb).grid(row=3, column=1, sticky="w")

        def go():
            emp = v_emp.get().split()[0]
            d = self.projet.dossier / "creations" / emp
            fen.destroy()
            if not (d / "config.json").exists():
                self.dire("Préparation de la scène (textures du jeu à disposition)…")
                creation.preparer(self.projet, emp, v_nom.get(), v_amb.get())
            self._creation = emp
            self.ouvrir_creation(emp)

        ttk.Button(fen, text="✨ Créer et ouvrir dans Blender", command=go).pack(pady=8)

    def ouvrir_creation(self, emp):
        d = self.projet.dossier / "creations" / emp
        script = str(Path(__file__).resolve().parent / "blender_soh.py")
        blend = d / "scene.blend"
        args = [str(blend), "--python", script] if blend.exists() else ["--python", script, "--", "--creer", str(d / "config.json")]
        try:
            subprocess.Popen(commande_blender(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except FileNotFoundError as e:
            messagebox.showerror("Blender", str(e))
            return
        self.dire("Blender s'ouvre : onglet « SohModder » à droite (touche N). Ctrl+S, puis « Tester ma scène ».")
        self._bouton_tester()

    def _bouton_tester(self):
        if getattr(self, "_btn_tester", None):
            return
        haut = self.cb_scene.master
        self._btn_tester = ttk.Button(haut, text="▶️ Tester ma scène", command=self.tester_creation)
        self._btn_tester.pack(side="right", padx=4)

    def tester_creation(self):
        from . import creation
        emps = [p.name for p in (self.projet.dossier / "creations").glob("*") if (p / "creation.json").exists()]
        if not emps:
            messagebox.showinfo("Pas encore exportée", "Dans Blender, fais Ctrl+S (ou « Exporter pour le jeu ») d'abord.")
            return
        emp = getattr(self, "_creation", None) if getattr(self, "_creation", None) in emps else emps[0]
        entree = creation.entree_emplacement(self._sources(), emp)
        debug.preparer(self.projet.soh, entree, self.var_age.get(), debug.NIVEAUX.index(self.var_niveau.get()), 12, True)
        self.onglets.select(5)
        self.lancer(True, True, garder_debug=True)
        self.log(f"🐞 Démarrage dans ta scène « {emp} »")

    def scene_blender(self):
        if not getattr(self, "_ressource", None):
            return
        self.enregistrer_scene()
        if scenes.lieu_de(self._ressource):  # ton lieu : on l'ouvre comme dans « Mes lieux »
            try:
                lieux.ouvrir_blender(self.projet, scenes.lieu_de(self._ressource)[0])
            except FileNotFoundError as e:
                messagebox.showerror("Blender", str(e))
                return
            self.dire("Blender s'ouvre avec ton lieu. Ctrl+S exporte, puis reviens ici.")
            return
        d = scenes.dossier_couche(self.projet, self._ressource)
        blend = d / "modele.blend"
        script = str(Path(__file__).resolve().parent / "blender_soh.py")
        ancien = d / "modele.json"
        if blend.exists() and ancien.exists() and "fonds" not in json.loads(ancien.read_text()):
            # export d'une ancienne version de SohModder (sans textures ni images de fond) : on le refait
            # (les acteurs sont gardés dans acteurs.json, la géométrie modifiée dans modele.modif.json)
            blend.unlink()
        if blend.exists():
            j = d / "modele.json"
            if not (d / "textures").is_dir() or (j.exists() and '"dl"' not in j.read_text()[:200000]):
                # textures du jeu absentes (projet récupéré par git : elles ne sont pas partagées) ou ancienne version
                # modèle ouvert avec une ancienne version : on complète ses infos pour la géométrie libre
                from .modeles import Modeles
                Modeles(self.projet.archive, self.projet.infos_textures).exporter(nom, d)
            args = [str(blend), "--python", script]
        else:
            from .modeles import Modeles
            _, _, dls = scenes.contenu(self.projet.archive, self._ressource)
            ident = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
            acteurs = [dict(a, nom=self._nom(a)) for a in self._acteurs]
            M = Modeles(self.projet.archive, self.projet.infos_textures)
            vues = scenes.exporter_fonds(self.projet.archive, self._ressource, d)
            json_f, _ = M.exporter_parties([(dl.split("/")[-1], ident, dl) for dl in dls], d,
                                           {"ressource": self._ressource, "acteurs": acteurs, "fonds": vues})
            if vues:
                messagebox.showinfo("Lieu en image fixe", (
                    "Ce lieu est une image pré-calculée, comme sur N64 (le Bourg, les ruelles, certains intérieurs…) : "
                    "en 3D il n'y a que le sol invisible, sans texture.\n\nLes images de fond sont affichées dans Blender "
                    "à côté de la carte pour te repérer. Tu peux quand même déplacer, ajouter et supprimer les acteurs."))
            args = ["--python", script, "--", str(json_f)]
        try:
            subprocess.Popen(commande_blender(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except FileNotFoundError as e:
            messagebox.showerror("Blender", str(e))
            return
        self.dire("Blender s'ouvre avec la salle… Déplace les repères (acteurs), Ctrl+S, puis reviens ici.")

    # ================================================================ SCRIPTS (mini IDE)
    def _onglet_scripts(self):
        f = ttk.Frame(self.onglets, padding=6)
        self.onglets.add(f, text="  📜 Scripts  ")
        gauche = ttk.Frame(f)
        gauche.pack(side="left", fill="y")
        ttk.Label(gauche, text="Mes scripts :").pack(anchor="w")
        self.liste_scr = tk.Listbox(gauche, width=30, height=14, activestyle="none")
        self.liste_scr.pack(fill="y")
        self.liste_scr.bind("<<ListboxSelect>>", lambda _e: self.ouvrir_script())
        ttk.Label(gauche, text="Nouveau script à partir d'un modèle :").pack(anchor="w", pady=(10, 0))
        self.var_modele_scr = tk.StringVar(value=list(scripts.MODELES)[0])
        ttk.Combobox(gauche, textvariable=self.var_modele_scr, values=list(scripts.MODELES), state="readonly",
                     width=30).pack(anchor="w")
        ttk.Button(gauche, text="➕ Créer", command=self.nouveau_script).pack(anchor="w", pady=2)
        ttk.Button(gauche, text="🗑️  Supprimer le script", command=self.supprimer_script).pack(anchor="w", pady=(16, 0))

        droite = ttk.Frame(f, padding=(10, 0))
        droite.pack(side="left", fill="both", expand=True)
        b = ttk.Frame(droite)
        b.pack(anchor="w")
        ttk.Button(b, text="💾 Enregistrer (Ctrl+S)", command=self.enregistrer_script).pack(side="left")
        ttk.Button(b, text="🔨 Compiler", command=lambda: self.compiler_scripts(False)).pack(side="left", padx=4)
        ttk.Button(b, text="▶️  Compiler et jouer", command=lambda: self.compiler_scripts(True)).pack(side="left")
        self.lbl_scr = ttk.Label(droite, text="Crée ou choisis un script à gauche.")
        self.lbl_scr.pack(anchor="w", pady=2)
        cadre = ttk.Frame(droite)
        cadre.pack(fill="both", expand=True)
        self.num_lignes = tk.Text(cadre, width=4, font=("DejaVu Sans Mono", 11), bg="#eee", fg="#888",
                                  state="disabled", relief="flat")
        self.num_lignes.pack(side="left", fill="y")
        self.ide = tk.Text(cadre, font=("DejaVu Sans Mono", 11), undo=True, wrap="none", bg="#1e1e24", fg="#e6e6e6",
                           insertbackground="white", tabs=("1c",))
        self.ide.pack(side="left", fill="both", expand=True)
        for tag, col in (("mot", "#ff7ab2"), ("type", "#5dd8ff"), ("com", "#7f8c98"), ("chaine", "#fc6a5d"),
                         ("nombre", "#d9c97c"), ("jeu", "#a5e075"), ("erreur", None)):
            self.ide.tag_config(tag, foreground=col) if col else self.ide.tag_config(tag, background="#702020")
        self.ide.bind("<KeyRelease>", lambda _e: self.colorer())
        self.ide.bind("<Control-s>", lambda _e: (self.enregistrer_script(), "break")[1])
        self.sortie_scr = tk.Text(droite, height=9, font=("DejaVu Sans Mono", 10), bg="#f4f4f4")
        self.sortie_scr.pack(fill="x", pady=(6, 0))
        self.sortie_scr.bind("<Double-Button-1>", self.aller_erreur)
        ttk.Label(droite, foreground="#555", text="Double-clic sur une erreur pour aller à la ligne.").pack(anchor="w")
        self._script = None

    def _dossier_scripts(self):
        return self.projet.dossier / "scripts"

    def lister_scripts(self):
        self.liste_scr.delete(0, "end")
        self._scripts = sorted(self._dossier_scripts().glob("*.cpp")) if self.projet else []
        if self.projet:  # les scripts des personnages créés (onglet « Créer un personnage »)
            self._scripts += sorted((self.projet.dossier / "personnages_crees").glob("*.cpp"))
        for p in self._scripts:
            self.liste_scr.insert("end", ("🧙 " if p.parent.name == "personnages_crees" else "") + p.name)

    def nouveau_script(self):
        if not self.projet:
            return
        f = scripts.creer_depuis_modele(self._dossier_scripts(), self.var_modele_scr.get())
        self.lister_scripts()
        i = self._scripts.index(f)
        self.liste_scr.selection_clear(0, "end")
        self.liste_scr.selection_set(i)
        self.ouvrir_script()

    def ouvrir_script(self):
        sel = self.liste_scr.curselection()
        if not sel:
            return
        if self._script:
            self.enregistrer_script()
        self._script = self._scripts[sel[0]]
        self.ide.delete("1.0", "end")
        self.ide.insert("1.0", self._script.read_text())
        self.ide.edit_reset()
        self.lbl_scr.config(text=f"📄 {self._script.name}")
        self.colorer()

    def enregistrer_script(self):
        if self._script:
            self._script.write_text(self.ide.get("1.0", "end-1c"))
            self.dire(f"{self._script.name} enregistré.")

    def supprimer_script(self):
        if self._script and messagebox.askyesno("Supprimer", f"Supprimer {self._script.name} ?"):
            self._script.unlink()
            self._script = None
            self.ide.delete("1.0", "end")
            self.lister_scripts()

    MOTS = r"\b(if|else|for|while|return|static|const|void|struct|extern|switch|case|break|continue|true|false|NULL|nullptr|sizeof|auto)\b"
    TYPES_C = r"\b(int|bool|float|double|char|u8|u16|u32|s8|s16|s32|f32|int8_t|int16_t|int32_t|uint8_t|uint16_t|uint32_t|Actor|Player|PlayState|GetItemEntry)\b"
    JEU = r"\b(gSaveContext|gPlayState|GameInteractor|RegisterShipInitFunc|Rupees_ChangeBy|Health_ChangeBy|Magic_Fill|Item_Give|Message_StartTextbox|GET_PLAYER|Actor_Kill|Player_PlaySfx|SCENE_\w+|ACTOR_\w+|ITEM_\w+|NA_SE_\w+)\b"

    def colorer(self):
        t = self.ide.get("1.0", "end-1c")
        for tag in ("mot", "type", "com", "chaine", "nombre", "jeu"):
            self.ide.tag_remove(tag, "1.0", "end")
        for motif, tag in ((self.MOTS, "mot"), (self.TYPES_C, "type"), (self.JEU, "jeu"),
                           (r"\b(0x[0-9A-Fa-f]+|\d+)\b", "nombre"), (r'"[^"\n]*"', "chaine"),
                           (r"//[^\n]*|/\*.*?\*/|#\w+", "com")):
            for m in re.finditer(motif, t, re.S):
                self.ide.tag_add(tag, f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        n = t.count("\n") + 1
        self.num_lignes.config(state="normal")
        self.num_lignes.delete("1.0", "end")
        self.num_lignes.insert("1.0", "\n".join(str(i) for i in range(1, n + 1)))
        self.num_lignes.config(state="disabled")

    def compiler_scripts(self, jouer):
        if not self.projet:
            return
        from . import donnees
        if not donnees.sources_ok(self.projet.conf.get("sources_soh")):
            messagebox.showinfo("Scripts", (
                "Les scripts sont compilés dans SoH : il faut les sources de SoH (Shipwright) sur ton PC et "
                "savoir les compiler. Indique leur dossier dans sohmod.toml (sources_soh = ...).\n\n"
                "Tout le reste (textures, textes, modèles, scènes) marche sans."))
            return
        self.enregistrer_script()
        self.sortie_scr.delete("1.0", "end")
        self.ide.tag_remove("erreur", "1.0", "end")
        self._erreurs = []

        def ecrire(l):
            self.after(0, lambda: (self.sortie_scr.insert("end", l + "\n"), self.sortie_scr.see("end")))

        def travail():
            try:
                ok, erreurs = scripts.compiler(self.projet, ecrire)
            except Exception as e:
                ecrire(f"❌ {e}")
                return
            self._erreurs = erreurs
            self.after(0, self._marquer_erreurs)
            if ok and jouer:
                self.after(0, lambda: self.lancer(True, True))

        threading.Thread(target=travail, daemon=True).start()

    def _marquer_erreurs(self):
        for f, ligne, _ in self._erreurs:
            if self._script and f == self._script:
                self.ide.tag_add("erreur", f"{ligne}.0", f"{ligne}.end")

    def aller_erreur(self, _e):
        ligne = self.sortie_scr.get("insert linestart", "insert lineend")
        m = re.match(r"❌ (\S+), ligne (\d+)", ligne)
        if not m:
            return
        for i, p in enumerate(self._scripts):
            if p.name == m.group(1):
                self.liste_scr.selection_clear(0, "end")
                self.liste_scr.selection_set(i)
                self.ouvrir_script()
                self.ide.see(f"{m.group(2)}.0")
                self.ide.mark_set("insert", f"{m.group(2)}.0")
                self.ide.focus_set()
                self._marquer_erreurs()

    # ================================================================ JOUER
    def _onglet_jouer(self):
        f = ttk.Frame(self.onglets, padding=12)
        self.onglets.add(f, text="  ▶️  Jouer  ")
        b = ttk.Frame(f)
        b.pack(anchor="w")
        ttk.Button(b, text="🔍 Vérifier mon mod", command=lambda: self.lancer(False, False)).pack(side="left")
        ttk.Button(b, text="📦 Fabriquer le mod", command=lambda: self.lancer(True, False)).pack(side="left", padx=6)
        ttk.Button(b, text="▶️  Fabriquer et jouer", command=lambda: self.lancer(True, True)).pack(side="left")
        ttk.Button(b, text="📁 Dossier mods de SoH",
                   command=lambda: self.projet and ouvrir(self.projet.soh / "mods")).pack(side="left", padx=6)
        ttk.Label(f, foreground="#555", wraplength=900, text=(
            "« Fabriquer » crée <nom du mod>.o2r et le copie dans le dossier mods de SoH. "
            "Pour partager ton mod, envoie simplement ce fichier .o2r : la personne le met dans son dossier mods.")
        ).pack(anchor="w", pady=8)
        # ---- lancement en debug
        dbg = ttk.LabelFrame(f, text="  🐞 Lancer en debug : démarrer directement quelque part  ", padding=8)
        dbg.pack(fill="x", pady=6)
        g = ttk.Frame(dbg)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="Où ? (★ = lieux principaux, tape pour chercher)").pack(anchor="w")
        self.var_entree = tk.StringVar()
        e = ttk.Entry(g, textvariable=self.var_entree, width=44)
        e.pack(anchor="w")
        e.bind("<KeyRelease>", lambda _e: self.filtrer_entrees())
        self.liste_entrees = tk.Listbox(g, width=50, height=8, activestyle="none", exportselection=False)
        self.liste_entrees.pack(anchor="w")
        self.liste_entrees.bind("<Map>", lambda _e: self.filtrer_entrees())   # tes lieux ont pu changer depuis tout à l'heure
        d = ttk.Frame(dbg, padding=(16, 0))
        d.pack(side="left", fill="y")
        ttk.Label(d, text="Âge :").grid(row=0, column=0, sticky="w")
        self.var_age = tk.StringVar(value="enfant")
        ttk.Radiobutton(d, text="Enfant", value="enfant", variable=self.var_age).grid(row=0, column=1, sticky="w")
        ttk.Radiobutton(d, text="Adulte", value="adulte", variable=self.var_age).grid(row=0, column=2, sticky="w")
        ttk.Label(d, text="Avancement :").grid(row=1, column=0, sticky="w", pady=6)
        self.var_niveau = tk.StringVar(value=debug.NIVEAUX[1])
        ttk.Combobox(d, textvariable=self.var_niveau, values=debug.NIVEAUX, state="readonly", width=46).grid(
            row=1, column=1, columnspan=2, sticky="w")
        ttk.Label(d, text="Heure :").grid(row=2, column=0, sticky="w")
        self.var_heure = tk.IntVar(value=12)
        ttk.Scale(d, from_=0, to=23, variable=self.var_heure, orient="horizontal", length=200,
                  command=lambda v: self.lbl_heure.config(text=f"{int(float(v))} h")).grid(row=2, column=1, sticky="w")
        self.lbl_heure = ttk.Label(d, text="12 h")
        self.lbl_heure.grid(row=2, column=2, sticky="w")
        self.var_outils = tk.BooleanVar(value=True)
        ttk.Checkbutton(d, text="Activer les outils de développement de SoH (menu Developer Tools)",
                        variable=self.var_outils).grid(row=3, column=0, columnspan=3, sticky="w", pady=4)
        ttk.Button(d, text="🐞 Fabriquer et lancer en debug", command=self.lancer_debug).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=6)
        ttk.Label(d, foreground="#555", wraplength=430, text=(
            "Partie temporaire : rien n'est sauvegardé. L'avancement donne les objets et quelques étapes de "
            "l'histoire, pas tous les événements.")).grid(row=5, column=0, columnspan=3, sticky="w")
        self.journal = tk.Text(f, height=12, font=("DejaVu Sans Mono", 10), bg="#f4f4f4")
        self.journal.pack(fill="both", expand=True)

    def filtrer_entrees(self):
        q = self.var_entree.get().lower().split()
        # tes lieux de « Mes lieux » en tête (🗺️), puis ceux du jeu
        tout = (lieux_communs.paires_entrees(self.projet) if self.projet else []) + getattr(self, "_entrees_jeu", [])
        self._entrees_aff = [e for e in tout if all(w in e[1].lower() for w in q)][:400]
        self.liste_entrees.delete(0, "end")
        for num, nom in self._entrees_aff:
            self.liste_entrees.insert("end", nom)
        if self._entrees_aff:
            self.liste_entrees.selection_set(0)

    def lancer_debug(self):
        if not self.projet:
            return
        sel = self.liste_entrees.curselection()
        if not sel:
            messagebox.showinfo("Où ?", "Choisis un lieu dans la liste.")
            return
        num, nom = self._entrees_aff[sel[0]]
        if not debug.module_present(self.projet):
            messagebox.showwarning("Lancement en debug", debug.MESSAGE_SANS_MODULE)
        niveau = debug.NIVEAUX.index(self.var_niveau.get())
        try:   # entrée du jeu, ou aiguillage vers ton lieu (sohmod_lieu.json + entrée d'aiguillage)
            _, avert = lieux_communs.preparer_lancement(self.projet, num, self.var_age.get(), niveau, int(self.var_heure.get()),
                                                        self.var_outils.get())
        except (ValueError, OSError) as ex:
            messagebox.showinfo("Où ?", str(ex))
            return
        if avert:
            messagebox.showinfo("Il faut recompiler SoH", avert)
        self.lancer(True, True, garder_debug=True)
        self.log(f"🐞 Démarrage : {nom.strip('★ ')} — {self.var_age.get()} — {self.var_niveau.get()} — {int(self.var_heure.get())} h")

    def log(self, s):
        self.journal.insert("end", s + "\n")
        self.journal.see("end")

    def lancer(self, fabriquer, jouer, garder_debug=False):
        if not self.projet:
            return
        if jouer and not garder_debug:
            debug.annuler(self.projet.soh)  # lancement normal : écran titre habituel
        self.journal.delete("1.0", "end")
        try:
            if fabriquer:
                sortie, n, avert = self.projet.empaqueter()
            else:
                res, avert = self.projet.ressources()
                n, sortie = len(res), None
        except Exception as e:  # message clair plutôt qu'un plantage
            self.log(f"❌ Erreur : {e}")
            return
        for a in avert:
            self.log(f"⚠️  {a}")
        self.log(f"✅ {n} éléments modifiés" + (f" → {sortie.name} installé dans {self.projet.soh / 'mods'}" if sortie else " — tout est bon."))
        if jouer:
            self.log("▶️  Lancement de SoH…")
            env = dict(os.environ)
            libs = Path.home() / ".local/sohdeps/root/usr/lib/x86_64-linux-gnu"
            if libs.is_dir():
                env["LD_LIBRARY_PATH"] = f"{libs}:{env.get('LD_LIBRARY_PATH', '')}"
            try:
                self.projet.lancer_soh()
            except FileNotFoundError as e:
                self.log(f"❌ {e}")


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
