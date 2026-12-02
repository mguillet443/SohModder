"""Bouton « Remplacer par un modèle (FBX/OBJ/GLB) » de l'onglet Modèles 3D : ouvre Blender sur le modèle choisi
et lui demande d'importer le fichier (le travail est fait par blender_import.py, dans Blender)."""
import shutil
import subprocess
from pathlib import Path
from tkinter import filedialog, messagebox

from .modeles import Modeles


def remplacer(app):
    nom = app.modele_choisi()
    if not nom:
        messagebox.showinfo("Modèles 3D", "Choisis d'abord, dans la liste, le modèle du jeu à remplacer\n"
                            "(un personnage « …Skel » ou un objet « …DL »).")
        return
    f = filedialog.askopenfilename(title="Modèle à importer (FBX, OBJ, GLB)", filetypes=[
        ("Modèles 3D", "*.fbx *.obj *.glb *.gltf *.dae"), ("Tous les fichiers", "*.*")])
    if not f:
        return
    from .gui import commande_blender
    d = app._dossier_modele(nom)
    d.mkdir(parents=True, exist_ok=True)
    # copie dans le dossier du projet : Blender (flatpak) est sûr de le voir, et les textures du fichier suivent
    source = Path(f)
    copie = d / ("import_" + source.name)
    try:
        shutil.copyfile(source, copie)
        if source.suffix.lower() == ".obj":
            for ext in (".mtl",):
                mtl = source.with_suffix(ext)
                if mtl.exists():
                    shutil.copyfile(mtl, d / ("import_" + mtl.name))
                    texte = copie.read_text(errors="replace").replace(mtl.name, "import_" + mtl.name)
                    copie.write_text(texte)
    except OSError as e:
        messagebox.showerror("Modèles 3D", f"Impossible de copier le fichier : {e}")
        return
    A = app.projet.archive
    script = str(Path(__file__).resolve().parent / "blender_soh.py")
    j, blend = d / "modele.json", d / "modele.blend"
    e = A.entete(nom)
    squelette = bool(e and e.nom_type == "Skeleton")
    try:
        if not blend.exists() or not j.exists() or (squelette and '"membres"' not in j.read_text()):
            app.dire("Extraction du modèle…")
            j, n = Modeles(A, app.projet.infos_textures).exporter(nom, d)
            if n == 0:
                messagebox.showinfo("Rien à remplacer", "Ce modèle ne contient pas de sommets lisibles.")
                return
        args = ([str(blend), "--python", script, "--", "--importer", str(copie)] if blend.exists() else
                ["--python", script, "--", str(j), "--importer", str(copie)])
        subprocess.Popen(commande_blender(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError as err:
        messagebox.showerror("Blender", str(err))
        return
    except Exception as err:
        messagebox.showerror("Modèles 3D", f"Impossible : {err}")
        return
    app.lbl_mod3d.config(text=f"Import dans Blender : {Path(f).name} -> {nom.split('/')[-1]}\nDossier : {d}")
    app.dire("Blender s'ouvre et importe le modèle… (quelques secondes). Ctrl+S dans Blender pour envoyer.")
    app.after(4000, app.filtrer_modeles)
