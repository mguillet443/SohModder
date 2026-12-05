"""Script lancé DANS Blender par SohModder pour modeler un personnage :

    blender --python blender_perso.py -- --creer dossier/config.json      (nouveau personnage : un cube)
    blender dossier/perso.blend --python blender_perso.py                (réouverture)

Ctrl+S (ou le bouton « Exporter pour le jeu ») écrit perso.json à côté du fichier .blend.
Repères : 1 mètre Blender = 100 unités du jeu ; Link adulte fait environ 0,7 m ; le personnage regarde vers -Y
(la face « de devant » de Blender), ses pieds sont en Z = 0.
"""
import json
import math
import os
import sys

import bpy
import bmesh

ECHELLE_MODELE = 1000.0   # 1 m Blender -> 1000 unités du modèle (l'acteur est affiché à l'échelle 0,1)


def vers_jeu(p):
    x, y, z = p
    return (x * ECHELLE_MODELE, z * ECHELLE_MODELE, -y * ECHELLE_MODELE)


def fichier_json():
    return os.path.join(os.path.dirname(bpy.data.filepath), "perso.json") if bpy.data.filepath else None


def image_du_materiau(mat):
    if mat and mat.use_nodes:
        for n in mat.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                px = n.image.pixels[:][3::4] if (n.image.has_data or n.image.pixels) else []
                transp = bool(len(px)) and min(px) < 0.5
                return bpy.path.abspath(n.image.filepath), transp
    return None, False


def couleur_du_materiau(mat):
    """Couleur de base de la matière (0-255) : sert quand il n'y a pas d'image."""
    try:
        if mat and mat.use_nodes:
            for n in mat.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    c = n.inputs["Base Color"].default_value
                    return [int(max(0, min(1, c[i])) ** (1 / 2.2) * 255) for i in range(3)]
        if mat:
            c = mat.diffuse_color
            return [int(max(0, min(1, c[i])) ** (1 / 2.2) * 255) for i in range(3)]
    except Exception:
        pass
    return [200, 200, 200]


def exporter():
    mats, idx_mat, tris = [], {}, []
    dep = bpy.context.evaluated_depsgraph_get()
    for ob in bpy.data.objects:
        if ob.type != "MESH" or ob.name.startswith("#"):
            continue
        me = ob.evaluated_get(dep).to_mesh()
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        uv = bm.loops.layers.uv.active
        col = bm.loops.layers.color.get("Couleur") or (bm.loops.layers.color.active if bm.loops.layers.color else None)
        for f in bm.faces:
            mat = ob.material_slots[f.material_index].material if ob.material_slots else None
            img, transp = image_du_materiau(mat)
            cle = (img, transp)
            if cle not in idx_mat:
                idx_mat[cle] = len(mats)
                mats.append({"image": img, "transparent": transp, "couleur": couleur_du_materiau(mat)})
            sommets = []
            for l in f.loops:
                p = vers_jeu(ob.matrix_world @ l.vert.co)
                s = {"pos": list(p), "uv": list(l[uv].uv) if uv else [0, 0]}
                if col:
                    s["col"] = [c * 255 for c in l[col]]
                sommets.append(s)
            tris.append({"mat": idx_mat[cle], "sommets": sommets})
        bm.free()
        ob.evaluated_get(dep).to_mesh_clear()
    f = fichier_json()
    if not f:
        return "Enregistre d'abord le fichier (Ctrl+S)."
    json.dump({"materiaux": mats, "triangles": tris}, open(f, "w"))
    msg = f"Personnage exporté : {len(tris)} triangles."
    if len(tris) > 2500:
        msg += f" ⚠ {len(tris)} triangles : c'est beaucoup (vise moins de 1500)."
    if not tris:
        msg += " ⚠ Aucun objet à exporter."
    return msg + " Dans SohModder : « Compiler et jouer »."


def init(fichier_config):
    cfg = json.load(open(fichier_config))
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    # un corps (cube) et une tête : de quoi commencer
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.3))
    corps = bpy.context.active_object
    corps.name = "Corps"
    corps.scale = (0.3, 0.2, 0.4)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.14, location=(0, 0, 0.66), segments=12, ring_count=8)
    tete = bpy.context.active_object
    tete.name = "Tête"
    for ob in (corps, tete):
        mat = bpy.data.materials.new("Matière " + ob.name)
        mat.use_nodes = True
        ob.data.materials.append(mat)
    # repère de la taille de Link (ignoré à l'export : son nom commence par #)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.15, depth=0.7, location=(0.8, 0, 0.35))
    rep = bpy.context.active_object
    rep.name = "# Taille de Link"
    rep.display_type = "WIRE"
    rep.hide_render = True
    bpy.context.scene["soh_perso"] = fichier_config
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.dirname(fichier_config), "perso.blend"))


class SOH_OT_exporter_perso(bpy.types.Operator):
    bl_idname = "soh.exporter_perso"
    bl_label = "Exporter pour le jeu"

    def execute(self, context):
        self.report({"INFO"}, exporter())
        return {"FINISHED"}


class SOH_PT_perso(bpy.types.Panel):
    bl_label = "SohModder — Personnage"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SohModder"

    @classmethod
    def poll(cls, context):
        return bool(context.scene.get("soh_perso"))

    def draw(self, context):
        l = self.layout
        l.label(text="Modèle le personnage autour du centre.")
        l.label(text="Pieds sur le sol (Z = 0), face vers -Y.")
        l.label(text="Le cylindre fil de fer = taille de Link.")
        l.label(text="Texture : matière > Couleur de base > Image.")
        l.operator("soh.exporter_perso", icon="EXPORT")
        l.label(text="(Ctrl+S exporte aussi)")


@bpy.app.handlers.persistent
def apres_sauvegarde(_):
    if bpy.context.scene.get("soh_perso"):
        print("[SohModder]", exporter())


def enregistrer():
    for c in (SOH_OT_exporter_perso, SOH_PT_perso):
        try:
            bpy.utils.register_class(c)
        except ValueError:
            pass
    if apres_sauvegarde not in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.append(apres_sauvegarde)


enregistrer()
_args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if len(_args) >= 2 and _args[0] == "--creer" and not bpy.context.scene.get("soh_perso"):
    init(_args[1])
