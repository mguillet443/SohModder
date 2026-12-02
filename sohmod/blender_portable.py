"""Rend les fichiers .blend de SohModder « portables » (projet partagé par git, autre PC, dossier déplacé).

Un .blend garde des chemins ABSOLUS (vers modele.json, anim.json, config.json, images...). Rouvert ailleurs, ces
chemins sont faux. À l'ouverture, on les recalcule à partir de l'endroit où est le .blend.
"""
import os

import bpy

CLES = ("soh_json", "soh_creation", "soh_anim", "soh_lieu")


def reparer_chemins():
    blend = bpy.data.filepath
    if not blend:
        return 0
    ici = os.path.dirname(blend)
    n = 0
    for sc in bpy.data.scenes:
        for cle in CLES:
            v = sc.get(cle)
            if isinstance(v, str) and v and (not os.path.exists(v) or os.path.dirname(os.path.abspath(v)) != ici):
                cand = os.path.join(ici, os.path.basename(v))
                if os.path.exists(cand) and cand != v:
                    sc[cle] = cand
                    n += 1
    for img in bpy.data.images:
        p = bpy.path.abspath(img.filepath) if img.filepath else ""
        if p and not os.path.exists(p):
            nom = os.path.basename(p)
            for cand in (os.path.join(ici, "textures", nom), os.path.join(ici, nom)):
                if os.path.exists(cand):
                    img.filepath = cand
                    try:
                        img.reload()
                    except RuntimeError:
                        pass
                    n += 1
                    break
    for mat in bpy.data.materials:
        orig = mat.get("soh_img_orig")
        if isinstance(orig, str) and orig and not os.path.exists(orig):
            cand = os.path.join(ici, "textures", os.path.basename(orig))
            if os.path.exists(cand):
                mat["soh_img_orig"] = cand
    if n:
        print(f"[SohModder] {n} chemin(s) remis à jour pour ce PC")
    return n
