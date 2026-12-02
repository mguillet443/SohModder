"""Onglet « Animations » : choisir un personnage et une animation, l'ouvrir dans Blender."""
import shutil
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import animations as an

LINK_EN_PREMIER = ["objects/object_link_boy/gLinkAdultSkel", "objects/object_link_child/gLinkChildSkel"]
NOMS_LINK = {LINK_EN_PREMIER[0]: "Link adulte", LINK_EN_PREMIER[1]: "Link enfant"}


class OngletAnimations:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self._squelettes, self._animations, self._tous_sq, self._toutes_anim = [], [], [], []
        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text="  🎬 Animations  ")
        g = ttk.Frame(f)
        g.pack(side="left", fill="y")
        ttk.Label(g, text="1. Personnage (ex. Link, ganon, dog) :").pack(anchor="w")
        self.var_sq = tk.StringVar()
        e = ttk.Entry(g, textvariable=self.var_sq, width=40)
        e.pack(fill="x")
        e.bind("<KeyRelease>", lambda _e: self.filtrer_squelettes())
        self.liste_sq = tk.Listbox(g, width=44, height=30, activestyle="none", exportselection=False)
        self.liste_sq.pack(fill="y", expand=True, pady=4)
        self.liste_sq.bind("<<ListboxSelect>>", lambda _e: self.choisir_squelette())
        m = ttk.Frame(f)
        m.pack(side="left", fill="y", padx=10)
        ttk.Label(m, text="2. Animation (★ = modifiée dans ton mod) :").pack(anchor="w")
        self.var_an = tk.StringVar()
        e = ttk.Entry(m, textvariable=self.var_an, width=40)
        e.pack(fill="x")
        e.bind("<KeyRelease>", lambda _e: self.filtrer_animations())
        self.liste_an = tk.Listbox(m, width=44, height=30, activestyle="none", exportselection=False)
        self.liste_an.pack(fill="y", expand=True, pady=4)
        d = ttk.Frame(f, padding=(10, 0))
        d.pack(side="left", fill="both", expand=True)
        b = ttk.Frame(d)
        b.pack(anchor="w", pady=10)
        ttk.Button(b, text="🎬 Ouvrir dans Blender", command=self.ouvrir_blender).pack(side="left")
        ttk.Button(b, text="↩️ Annuler ma modif", command=self.annuler).pack(side="left", padx=4)
        ttk.Button(b, text="💃 Remplacer par une animation Mixamo…", command=self.importer_mixamo).pack(side="left", padx=4)
        ttk.Label(d, wraplength=480, foreground="#555", text=(
            "Dans Blender : clique sur le squelette, Ctrl+Tab pour le mode Pose, clique un os, R pour le tourner, "
            "I pour insérer une image clé. Ctrl+S envoie l'animation au mod.\n\n"
            "Attention : une animation modifiée change pour TOUS les personnages qui l'utilisent "
            "(par exemple, la marche de Link sert tout le temps).\n"
            "Ensuite : Fabriquer et jouer.\n\n"
            "💃 Animation Mixamo : télécharge une animation sur mixamo.com (format FBX, 30 fps), choisis une animation "
            "du jeu à remplacer (ex. la marche de Link), puis clique le bouton. Les mouvements sont recopiés sur "
            "les membres du personnage (recalculés à 20 images par seconde). Détails : docs/15-animations.md.")).pack(anchor="w")
        self.lbl = ttk.Label(d, wraplength=480)
        self.lbl.pack(anchor="w", pady=10)

    # ------------------------------------------------------------ données
    def charger(self, projet):
        self.projet = projet
        self._tous_sq, self._toutes_anim = [], []
        if projet:
            A = projet.archive
            autres = []
            for n in A.noms("Skel"):
                if n in LINK_EN_PREMIER or not n.startswith("objects/"):
                    continue
                e = A.entete(n)
                if e and e.nom_type == "Skeleton":
                    autres.append(n)
            self._tous_sq = [n for n in LINK_EN_PREMIER if n in A] + autres
        self.var_sq.set("")
        self.filtrer_squelettes()
        self.liste_an.delete(0, "end")

    def _nom_sq(self, n):
        if n in NOMS_LINK:
            return NOMS_LINK[n]
        from . import noms
        if noms.a_un_nom(n):
            return f"{noms.nom_objet(n.split('/')[1])} — {n.split('/')[-1]}"
        return n.split("/")[-1]

    def filtrer_squelettes(self):
        q = self.var_sq.get().lower().split()
        from . import noms
        self._squelettes = [n for n in self._tous_sq if noms.correspond_souple(n + " " + self._nom_sq(n), q)]
        self.liste_sq.delete(0, "end")
        for n in self._squelettes:
            self.liste_sq.insert("end", f"{self._nom_sq(n)}   ({n.split('/')[1]})")

    def squelette(self):
        s = self.liste_sq.curselection()
        return self._squelettes[s[0]] if s else None

    def animation(self):
        s = self.liste_an.curselection()
        return self._animations[s[0]] if s else None

    def choisir_squelette(self):
        sq = self.squelette()
        if not sq or not self.projet:
            return
        self.app.dire("Recherche des animations…")
        try:
            self._toutes_anim = an.liste_animations(self.projet.archive, sq)
        except Exception as e:
            self._toutes_anim = []
            self.app.dire(f"Impossible de lire ce personnage : {e}")
            return
        self.var_an.set("")
        self.filtrer_animations()
        self.app.dire(f"{len(self._toutes_anim)} animations pour ce personnage.")

    def _modifiee(self, sq, a):
        return (an.dossier_animation(self.projet, sq, a) / "anim.modif.json").exists()

    def filtrer_animations(self):
        sq = self.squelette()
        q = self.var_an.get().lower().split()
        from . import noms
        self._animations = [a for a in self._toutes_anim if noms.correspond_souple(a, q)][:3000]
        self.liste_an.delete(0, "end")
        for a in self._animations:
            self.liste_an.insert("end", ("★ " if sq and self._modifiee(sq, a) else "   ") + noms.nom_ressource(a))

    # ------------------------------------------------------------ actions
    def importer_mixamo(self):
        sq, a = self.squelette(), self.animation()
        if not sq or not a:
            messagebox.showinfo("Animations", "Choisis d'abord un personnage, puis l'animation du jeu à remplacer.")
            return
        f = filedialog.askopenfilename(title="Animation Mixamo (FBX, BVH ou GLB)", filetypes=[
            ("Animations", "*.fbx *.bvh *.glb *.gltf"), ("Tous les fichiers", "*.*")])
        if not f:
            return
        d = an.dossier_animation(self.projet, sq, a)
        d.mkdir(parents=True, exist_ok=True)
        copie = d / ("import_" + Path(f).name)  # Blender (flatpak) voit sûrement le dossier du projet
        try:
            shutil.copyfile(f, copie)
        except OSError as e:
            messagebox.showerror("Animations", f"Impossible de copier le fichier : {e}")
            return
        self.ouvrir_blender(["--importer-anim", str(copie)])

    def ouvrir_blender(self, extra=None):
        extra = extra or []
        sq, a = self.squelette(), self.animation()
        if not sq or not a:
            messagebox.showinfo("Animations", "Choisis un personnage, puis une animation.")
            return
        from .gui import commande_blender
        d = an.dossier_animation(self.projet, sq, a)
        script = str(Path(__file__).resolve().parent / "blender_anim.py")
        blend = d / "anim.blend"
        if blend.exists():
            if not (d / "textures").is_dir():  # projet récupéré par git : on ré-extrait les textures du jeu
                try:
                    an.exporter_pour_blender(self.projet, sq, a, d)
                except Exception:
                    pass
            args = [str(blend), "--python", script] + (["--"] + extra if extra else [])
        else:
            self.app.dire("Extraction de l'animation…")
            try:
                j = an.exporter_pour_blender(self.projet, sq, a, d)
            except Exception as e:
                messagebox.showerror("Animations", f"Extraction impossible : {e}")
                return
            args = ["--python", script, "--", str(j)] + extra
        try:
            subprocess.Popen(commande_blender(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except FileNotFoundError as e:
            messagebox.showerror("Blender", str(e))
            return
        self.lbl.config(text=f"Ouvert dans Blender : {a.split('/')[-1]}\nDossier : {d}")
        self.app.dire("Blender s'ouvre… (quelques secondes)")
        self.app.after(4000, self.filtrer_animations)

    def annuler(self):
        sq, a = self.squelette(), self.animation()
        if not sq or not a:
            return
        if messagebox.askyesno("Annuler", f"Supprimer ta modification de {a.split('/')[-1]} ?"):
            shutil.rmtree(an.dossier_animation(self.projet, sq, a), ignore_errors=True)
            self.filtrer_animations()


def creer(app, notebook):
    return OngletAnimations(app, notebook)
