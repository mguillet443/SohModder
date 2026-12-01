"""Script lancé DANS Blender par SohModder :  blender --python blender_soh.py -- chemin/modele.json

- Construit le modèle du jeu (un objet par membre, avec textures, UV et couleurs).
- Ajoute un onglet « SohModder » dans le panneau latéral (touche N) avec le bouton « Envoyer au mod ».
- Ctrl+S envoie aussi au mod automatiquement.

Règle : on peut DÉPLACER les sommets, les UV et les couleurs, mais pas en ajouter ni en supprimer
(les sommets ajoutés sont ignorés).
"""
import json
import os
import sys

import bpy
import bmesh

ECHELLE = 0.01  # unités du jeu -> mètres Blender


def vers_blender(p):
    x, y, z = p
    return (x * ECHELLE, -z * ECHELLE, y * ECHELLE)


def vers_jeu(p):
    x, y, z = p
    return (x / ECHELLE, z / ECHELLE, -y / ECHELLE)


def matrice_blender(m):
    """matrice du jeu (Y en haut, unités du jeu) -> matrice Blender (Z en haut, mètres)"""
    from mathutils import Matrix
    C = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    M = Matrix(m)
    M.translation = M.translation * ECHELLE
    return C @ M @ C.inverted()


def chemin_json():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return args[0] if args else bpy.context.scene.get("soh_json", "")


def materiau(m):
    mat = bpy.data.materials.new(m["nom"])
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if m.get("image") and os.path.exists(m["image"]):
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(m["image"])
        tex.interpolation = "Closest"  # pixels nets, comme sur N64
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        try:
            mat.surface_render_method = "DITHERED"
        except AttributeError:
            pass
    return mat


import math


def creer_acteur(coll, a, i):
    em = bpy.data.objects.new(f"{i:03d} {a.get('nom', a['id'])}", None)
    em.empty_display_type = "SINGLE_ARROW" if a.get("porte") else "ARROWS"
    em.empty_display_size = 0.35
    em.location = vers_blender((a["x"], a["y"], a["z"]))
    em.rotation_euler = (a["rx"] * math.pi / 32768, -a["rz"] * math.pi / 32768, a["ry"] * math.pi / 32768)
    em["soh_id"] = a["id"]
    em["soh_params"] = a["params"]
    em["soh_nom"] = a.get("nom", "")
    em.show_name = True
    coll.objects.link(em)
    return em


def acteurs_actuels():
    out = []
    for ob in sorted(bpy.data.objects, key=lambda o: o.name):
        if ob.type != "EMPTY" or "soh_id" not in ob:
            continue
        x, y, z = vers_jeu(ob.matrix_world.translation)
        r = ob.matrix_world.to_euler()
        ang = lambda v: int(round(v / math.pi * 32768)) & 0xFFFF
        s16 = lambda v: v - 0x10000 if v >= 0x8000 else v
        out.append({"id": int(ob["soh_id"]), "x": x, "y": y, "z": z, "rx": s16(ang(r.x)), "ry": s16(ang(r.z)),
                    "rz": s16(ang(-r.y)), "params": int(ob["soh_params"]) & 0xFFFF})
    return out


def construire(fichier):
    modele = json.load(open(fichier))
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    mats = [materiau(m) for m in modele["materiaux"]]
    refs = []
    for obj in modele["objets"]:
        me = bpy.data.meshes.new(obj["nom"])
        verts = [vers_blender(s["pos"]) for s in obj["sommets"]]
        faces = [f[:3] for f in obj["faces"]]
        me.from_pydata(verts, [], faces)
        for m in mats:
            me.materials.append(m)
        for poly, f in zip(me.polygons, obj["faces"]):
            poly.material_index = f[3]
        uv = me.uv_layers.new(name="UV")
        for loop in me.loops:
            u, v = obj["sommets"][loop.vertex_index]["uv"]
            uv.data[loop.index].uv = (u, v)
        attr = me.attributes.new("soh_ref", "INT", "POINT")
        for i, s in enumerate(obj["sommets"]):
            attr.data[i].value = len(refs)
            refs.append(s["ref"])
        a_col = me.attributes.new("soh_col", "INT", "POINT")  # 1 = ce sommet a une vraie couleur (sinon c'est une normale)
        for i, s in enumerate(obj["sommets"]):
            a_col.data[i].value = 1 if s["col"] else 0
        if any(s["col"] for s in obj["sommets"]):
            col = me.color_attributes.new("Couleur", "BYTE_COLOR", "POINT")
            for i, s in enumerate(obj["sommets"]):
                c = s["col"] or [255, 255, 255, 255]
                col.data[i].color = [v / 255 for v in c]
        ob = bpy.data.objects.new(obj["nom"], me)
        mb = matrice_blender(obj["matrice"])
        ob.matrix_world = mb
        ob["soh_matrice"] = [list(r) for r in mb]
        bpy.context.scene.collection.objects.link(ob)
    # acteurs (éditeur de scène) : un repère par acteur, qu'on déplace / duplique / supprime
    if modele.get("acteurs") is not None:
        coll = bpy.data.collections.new("Acteurs")
        bpy.context.scene.collection.children.link(coll)
        for i, a in enumerate(modele["acteurs"]):
            creer_acteur(coll, a, i)
    sc = bpy.context.scene
    sc["soh_json"] = fichier
    sc["soh_refs"] = json.dumps(refs)
    sc["soh_tailles"] = json.dumps([m["taille"] for m in modele["materiaux"]])
    for zone in bpy.context.screen.areas if bpy.context.screen else []:
        if zone.type == "VIEW_3D":
            zone.spaces[0].shading.type = "MATERIAL"
    blend = os.path.splitext(fichier)[0] + ".blend"
    bpy.ops.wm.save_as_mainfile(filepath=blend)


def envoyer():
    sc = bpy.context.scene
    fichier = sc.get("soh_json")
    if not fichier:
        return "Ce fichier n'a pas été ouvert par SohModder."
    msg_acteurs = ""
    if json.load(open(fichier)).get("acteurs") is not None:
        acteurs = acteurs_actuels()
        json.dump({"acteurs": acteurs}, open(os.path.join(os.path.dirname(fichier), "acteurs.blender.json"), "w"))
        msg_acteurs = f" {len(acteurs)} acteurs envoyés."
    refs = json.loads(sc["soh_refs"])
    tailles = json.loads(sc["soh_tailles"])
    sommets, ignores = {}, 0
    for ob in bpy.data.objects:
        if ob.type != "MESH" or "soh_ref" not in ob.data.attributes:
            continue
        me = ob.data
        from mathutils import Matrix
        inv = Matrix([list(r) for r in ob["soh_matrice"]]).inverted()
        attr = me.attributes["soh_ref"]
        uv = me.uv_layers.active
        col = me.color_attributes.get("Couleur")
        uv_de, mat_de = {}, {}
        for poly in me.polygons:
            for li in poly.loop_indices:
                vi = me.loops[li].vertex_index
                uv_de.setdefault(vi, tuple(uv.data[li].uv) if uv else None)
                mat_de.setdefault(vi, poly.material_index)
        nb_origine = len([r for r in refs])
        for v in me.vertices:
            r = attr.data[v.index].value
            if r < 0 or r >= nb_origine or v.index >= len(attr.data):
                ignores += 1
                continue
            local = inv @ (ob.matrix_world @ v.co)  # position dans le repère d'origine du membre
            jeu = vers_jeu(local)
            s = {"ref": refs[r], "pos": list(jeu),
                 "uv": list(uv_de[v.index]) if uv_de.get(v.index) else None, "mat": mat_de.get(v.index)}
            a_col = me.attributes.get("soh_col")
            if col and a_col and a_col.data[v.index].value:
                s["col"] = [round(c * 255) for c in col.data[v.index].color]
            sommets[tuple(refs[r])] = s
    # on ne garde que les sommets vraiment modifiés
    orig = {}
    for o in json.load(open(fichier))["objets"]:
        for so in o["sommets"]:
            orig[tuple(so["ref"])] = so
    def change(s):
        o = orig.get(tuple(s["ref"]))
        if o is None:
            return False
        if any(abs(a - b) > 0.5 for a, b in zip(s["pos"], o["pos"])):
            return True
        if s.get("uv") and any(abs(a - b) > 1e-4 for a, b in zip(s["uv"], o["uv"])):
            return True
        return bool(s.get("col") and o.get("col") and any(abs(a - b) > 1 for a, b in zip(s["col"], o["col"])))
    sommets = {k: v for k, v in sommets.items() if change(v)}
    sortie = os.path.splitext(fichier)[0] + ".modif.json"
    if not sommets:
        if os.path.exists(sortie):
            os.remove(sortie)
        return "Géométrie inchangée." + msg_acteurs
    json.dump({"materiaux": [{"taille": t} for t in tailles], "sommets": list(sommets.values())}, open(sortie, "w"))
    msg = f"{len(sommets)} sommets modifiés envoyés au mod."
    if ignores:
        msg += f" {ignores} sommets ajoutés ignorés (on ne peut que déplacer les sommets existants)."
    return msg + msg_acteurs + " Clique « Fabriquer » dans SohModder."


class SOH_OT_envoyer(bpy.types.Operator):
    bl_idname = "soh.envoyer"
    bl_label = "Envoyer au mod"
    bl_description = "Enregistre tes modifications pour SohModder"

    def execute(self, context):
        self.report({"INFO"}, envoyer())
        return {"FINISHED"}


class SOH_PT_panneau(bpy.types.Panel):
    bl_label = "SohModder"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SohModder"

    def draw(self, context):
        l = self.layout
        l.operator("soh.envoyer", icon="EXPORT")
        b = l.box()
        for t in ("1. Modifie le modèle (mode Édition : Tab)", "   déplace, agrandis, déforme...",
                  "2. Ctrl+S ou « Envoyer au mod »", "3. Dans SohModder : Fabriquer et jouer",
                  "Ne pas ajouter/supprimer de sommets."):
            b.label(text=t)


@bpy.app.handlers.persistent
def apres_sauvegarde(_):
    if bpy.context.scene.get("soh_json"):
        print("[SohModder]", envoyer())


def enregistrer():
    for c in (SOH_OT_envoyer, SOH_PT_panneau):
        try:
            bpy.utils.register_class(c)
        except ValueError:
            pass
    if apres_sauvegarde not in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.append(apres_sauvegarde)


enregistrer()
f = chemin_json()
if f and f.endswith(".json") and not bpy.context.scene.get("soh_json"):
    construire(f)
