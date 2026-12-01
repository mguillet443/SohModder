"""SohModder — interface graphique (aucune commande à taper).

Onglets :
  Textures : chercher une texture du jeu, la voir, la modifier dans ton logiciel de dessin, l'annuler.
  Textes   : chercher un dialogue, le réécrire avec aperçu de la bulle, l'enregistrer.
  Jouer    : vérifier, fabriquer le mod, lancer SoH.
"""
import io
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

from . import debug, scripts, textes, textures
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
        self.geometry("1150x720")
        self.projet = None
        self._images = []
        self._construire()
        dernier = REGLAGES.read_text().strip() if REGLAGES.exists() else ""
        if dernier and (Path(dernier) / "sohmod.toml").exists():
            self.charger(dernier)
        else:
            self.after(300, self.accueil)

    # ================================================================ structure
    def _construire(self):
        haut = ttk.Frame(self, padding=6)
        haut.pack(fill="x")
        ttk.Button(haut, text="Nouveau mod…", command=self.nouveau).pack(side="left")
        ttk.Button(haut, text="Ouvrir un mod…", command=self.ouvrir_projet).pack(side="left", padx=4)
        ttk.Button(haut, text="Dossier du mod", command=lambda: self.projet and ouvrir(self.projet.dossier)).pack(side="left")
        self.lbl_projet = ttk.Label(haut, text="Aucun mod ouvert", font=("TkDefaultFont", 10, "bold"))
        self.lbl_projet.pack(side="left", padx=12)
        ttk.Button(haut, text="📖 Tutos et aide", command=ouvrir_tutos).pack(side="right")

        self.onglets = ttk.Notebook(self)
        self.onglets.pack(fill="both", expand=True)
        self._onglet_textures()
        self._onglet_textes()
        self._onglet_modeles()
        self._onglet_scripts()
        self._onglet_jouer()

        self.statut = ttk.Label(self, text="", relief="sunken", anchor="w", padding=3)
        self.statut.pack(fill="x", side="bottom")

    def dire(self, msg):
        self.statut.config(text=msg)
        self.update_idletasks()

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
        if not (soh / "soh.elf").exists():
            s = filedialog.askdirectory(title="Où est Ship of Harkinian ? (le dossier qui contient soh.elf)")
            if not s:
                return
            soh = Path(s)
        Projet.creer(d, soh, str(SOURCES_DEFAUT) if SOURCES_DEFAUT.is_dir() else "")
        self.charger(d)

    def ouvrir_projet(self):
        d = filedialog.askdirectory(title="Choisis le dossier du mod (celui qui contient sohmod.toml)")
        if d:
            self.charger(d)

    def charger(self, d):
        try:
            self.projet = Projet(d)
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
        self._liste_modeles.sort(key=lambda n: (not n.endswith("Skel"), n))
        self.filtrer_modeles()
        self.lister_scripts()
        self._entrees = debug.entrees(self.projet.conf.get("sources_soh") or SOURCES_DEFAUT)
        self.filtrer_entrees()
        self.dire(f"{len(self._liste_textures)} textures, {len(self._msgs_jeu)} dialogues. Prêt.")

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
        ttk.Label(droite, wraplength=520, foreground="#555", text=(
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
            propre = re.sub(r"\{[^}]*\}", "", t).replace("\n", " ")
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
        ttk.Label(gauche, text="Chercher (ex. link_boy, zl4, owl, sa) :").pack(anchor="w")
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
        ttk.Label(droite, wraplength=520, foreground="#555", text=(
            "Dans Blender : Tab pour passer en mode Édition, puis déplace, agrandis, déforme les sommets "
            "(G, S, R), change les UV ou peins les couleurs. Ctrl+S envoie les changements au mod "
            "(ou bouton « Envoyer au mod » dans l'onglet SohModder, touche N).\n\n"
            "⚠️ On peut modifier les sommets existants, mais pas en ajouter ni en supprimer : "
            "garde le même nombre de sommets. Les zones blanches sont colorées par le jeu (tunique, etc.).")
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
        self._mod3d = [n for n in self._liste_modeles if all(w in n.lower() for w in q)][:3000]
        self.liste_mod3d.delete(0, "end")
        for n in self._mod3d:
            modif = (self._dossier_modele(n) / "modele.modif.json").exists()
            self.liste_mod3d.insert("end", ("★ " if modif else "   ") + n)

    def modele_choisi(self):
        sel = self.liste_mod3d.curselection()
        return self._mod3d[sel[0]] if sel else None

    def ouvrir_blender(self):
        nom = self.modele_choisi()
        if not nom:
            return
        d = self._dossier_modele(nom)
        blend = d / "modele.blend"
        script = str(Path(__file__).resolve().parent / "blender_soh.py")
        if blend.exists():
            args = [str(blend), "--python", script]
        else:
            self.dire("Extraction du modèle…")
            from .modeles import Modeles
            json_f, n = Modeles(self.projet.archive, self.projet.infos_textures).exporter(nom, d)
            if n == 0:
                messagebox.showinfo("Rien à afficher", "Ce modèle ne contient pas de sommets lisibles.")
                return
            args = ["--python", script, "--", str(json_f)]
        blender = shutil.which("blender")
        cmd = [blender] + args if blender else ["flatpak", "run", "org.blender.Blender"] + args
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.lbl_mod3d.config(text=f"Ouvert dans Blender : {nom}\nDossier : {d}")
        self.dire("Blender s'ouvre… (quelques secondes)")
        self.after(4000, self.filtrer_modeles)

    def annuler_modele(self):
        nom = self.modele_choisi()
        if nom and messagebox.askyesno("Annuler", f"Supprimer tes modifications 3D de {nom.split('/')[-1]} ?"):
            shutil.rmtree(self._dossier_modele(nom), ignore_errors=True)
            self.filtrer_modeles()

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
        for p in self._scripts:
            self.liste_scr.insert("end", p.name)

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
        self._entrees_aff = [e for e in self._entrees if all(w in e[1].lower() for w in q)][:400]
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
        niveau = debug.NIVEAUX.index(self.var_niveau.get())
        debug.preparer(self.projet.soh, num, self.var_age.get(), niveau, int(self.var_heure.get()), self.var_outils.get())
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
            threading.Thread(target=lambda: subprocess.run(["./soh.elf"], cwd=self.projet.soh, env=env,
                                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
                             daemon=True).start()


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
