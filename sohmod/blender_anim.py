"""Script lancé DANS Blender par SohModder :  blender --python blender_anim.py -- dossier/anim.json

- Construit le squelette du personnage (une armature, un os par membre) et ses morceaux 3D (collés aux os).
- Pose les images clés de l'animation du jeu : tu les modifies avec le mode Pose.
- Ajoute un onglet « SohModder » (touche N) avec le bouton « Envoyer l'animation au mod ». Ctrl+S envoie aussi.

Dans l'armature on est en coordonnées du jeu (Y en haut, unités du jeu) : l'objet armature porte la conversion
  Scale(0.01) @ RotationX(90°)  (identique à vers_blender : (x, y, z) -> (x*0.01, -z*0.01, y*0.01)).
Chaque os a une rotation de repos nulle : pose = parent @ T(position) @ Rz Ry Rx, comme dans le jeu
(Euler Blender « XYZ » = Rz @ Ry @ Rx).
"""
import json
import math
import os
import sys

import bpy

# --- projet partagé / autre PC : chemins du .blend recalculés depuis son emplacement
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import blender_portable
    blender_portable.reparer_chemins()
except Exception as _e:  # ne jamais empêcher l'ouverture
    print("[SohModder] chemins :", _e)


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blender_import as bi  # importer une animation Mixamo (même dossier)

ECHELLE = 0.01
LONGUEUR_OS = 8.0  # unités du jeu (juste pour l'affichage)
FPS = 20
CLE_JSON = "soh_anim_json"


def vers_blender(p):
    x, y, z = p
    return (x * ECHELLE, -z * ECHELLE, y * ECHELLE)


def conversion():
    from mathutils import Matrix
    return Matrix.Scale(ECHELLE, 4) @ Matrix.Rotation(math.radians(90), 4, "X")


def s16_vers_rad(v):
    return v * math.pi / 32768


def rad_vers_s16(a):
    v = int(round(a / math.pi * 32768)) & 0xFFFF
    return v - 0x10000 if v >= 0x8000 else v


def materiau(m):
    mat = bpy.data.materials.new(m["nom"])
    mat.use_nodes = True
    mat["soh_tex"] = m.get("ressource") or ""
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


def afficher_textures():
    """Vue 3D en mode « Solide + texture »."""
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.type == "VIEW_3D":
                for sp in area.spaces:
                    if sp.type == "VIEW_3D":
                        sp.shading.type = "SOLID"
                        sp.shading.color_type = "TEXTURE"
                        sp.clip_end = 2000
    return None


def chemin_json():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if args and args[0] == "--importer-anim":  # animation déjà ouverte + fichier à importer
        return bpy.context.scene.get(CLE_JSON, "")
    return args[0] if args else bpy.context.scene.get(CLE_JSON, "")


# ---------------------------------------------------------------------------------------------- construction
def positions_repos(membres):
    """position de repos cumulée (somme des positions des parents) de chaque membre, en unités du jeu"""
    cum = []
    for m in membres:
        p = m["pos"]
        if m["parent"] >= 0:
            q = cum[m["parent"]]
            p = [p[0] + q[0], p[1] + q[1], p[2] + q[2]]
        cum.append(list(p))
    return cum


def noms_os(membres):
    vus, noms = {}, []
    for m in membres:
        n = m["nom"]
        vus[n] = vus.get(n, 0) + 1
        noms.append(n if vus[n] == 1 else f"{n}.{vus[n]:03d}")
    return noms


def construire(fichier):
    from mathutils import Matrix, Vector
    anim = json.load(open(fichier))
    membres = anim["membres"]
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    sc = bpy.context.scene
    noms = noms_os(membres)
    repos = positions_repos(membres)

    # ---- armature
    arm_data = bpy.data.armatures.new("Squelette")
    arm = bpy.data.objects.new("Squelette", arm_data)
    sc.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = []
    for i, m in enumerate(membres):
        b = arm_data.edit_bones.new(noms[i])
        h = Vector(repos[i])
        b.head = h
        b.tail = h + Vector((0, LONGUEUR_OS, 0))
        b.roll = 0
        if m["parent"] >= 0:
            b.parent = eb[m["parent"]]
        eb.append(b)
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.matrix_world = conversion()
    arm.show_in_front = True
    arm_data.display_type = "OCTAHEDRAL"
    arm["soh_repos"] = json.dumps(repos)

    # ---- morceaux 3D, collés à leur os
    conv = conversion()
    modele = json.load(open(anim["modele"])) if os.path.exists(anim.get("modele", "")) else {"objets": [], "materiaux": []}
    mats = [materiau(m) for m in modele["materiaux"]]
    par_nom = {n: i for i, n in enumerate(m["nom"] for m in membres)}
    for obj in modele["objets"]:
        i = par_nom.get(obj["nom"])
        if i is None:
            continue
        me = bpy.data.meshes.new(obj["nom"])
        me.from_pydata([vers_blender(s["pos"]) for s in obj["sommets"]], [], [f[:3] for f in obj["faces"]])
        for m in mats:
            me.materials.append(m)
        for poly, f in zip(me.polygons, obj["faces"]):
            poly.material_index = f[3]
        uv = me.uv_layers.new(name="UV")
        for loop in me.loops:
            uv.data[loop.index].uv = tuple(obj["sommets"][loop.vertex_index]["uv"])
        if any(s["col"] for s in obj["sommets"]):
            col = me.color_attributes.new("Couleur", "BYTE_COLOR", "POINT")
            for k, s in enumerate(obj["sommets"]):
                col.data[k].color = [v / 255 for v in (s["col"] or [255, 255, 255, 255])]
        ob = bpy.data.objects.new(obj["nom"], me)
        sc.collection.objects.link(ob)
        ob.parent = arm
        ob.parent_type = "BONE"
        ob.parent_bone = noms[i]
        # le parent « os » est la QUEUE de l'os : on recule de L, puis on annule la conversion de l'armature
        ob.matrix_parent_inverse = Matrix.Translation((0, -LONGUEUR_OS, 0)) @ conv.inverted()
        ob.matrix_basis = Matrix.Identity(4)
        ob.hide_select = True  # on anime, on ne déforme pas ici (ça se fait dans « modèles 3D »)

    # ---- animation
    sc["soh_anim_json"] = fichier
    sc.render.fps = FPS
    appliquer_images(arm, noms, repos, anim["images"])
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    try:
        bpy.ops.object.mode_set(mode="POSE")
    except Exception:
        pass
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.dirname(fichier), "anim.blend"))
    return arm


def appliquer_images(arm, noms, repos, images):
    """une image clé (interpolation linéaire) par image de l'animation"""
    sc = bpy.context.scene
    try:
        bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    except Exception:
        pass
    sc.frame_start = 0
    sc.frame_end = max(0, len(images) - 1)
    arm.animation_data_create()
    # angles « déroulés » : pas de saut de 360° entre deux images (sinon Blender ferait un tour complet)
    prec = {}
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
    for f, img in enumerate(images):
        for i, nom in enumerate(noms):
            pb = arm.pose.bones[nom]
            rot = []
            for a in range(3):
                v = s16_vers_rad(img[i + 1][a])
                p = prec.get((i, a))
                if p is not None:
                    while v - p > math.pi:
                        v -= 2 * math.pi
                    while v - p < -math.pi:
                        v += 2 * math.pi
                prec[(i, a)] = v
                rot.append(v)
            pb.rotation_euler = rot
            pb.keyframe_insert("rotation_euler", frame=f)
            if i == 0:
                pb.location = [img[0][k] - repos[0][k] for k in range(3)]
                pb.keyframe_insert("location", frame=f)
    sc.frame_set(0)


# ---------------------------------------------------------------------------------------------- export
def lire_images(arm, noms, repos, n):
    sc = bpy.context.scene
    images = []
    for f in range(n):
        sc.frame_set(f)
        img = []
        r = arm.pose.bones[noms[0]].location
        img.append([int(round(repos[0][k] + r[k])) for k in range(3)])
        for nom in noms:
            pb = arm.pose.bones[nom]
            e = pb.rotation_euler if pb.rotation_mode == "XYZ" else pb.matrix_basis.to_euler("XYZ")
            img.append([rad_vers_s16(e.x), rad_vers_s16(e.y), rad_vers_s16(e.z)])
        images.append(img)
    return images


def _different(a, b):
    if len(a) != len(b):
        return True
    for ia, ib in zip(a, b):
        for ja, jb in zip(ia, ib):
            for k, (x, y) in enumerate(zip(ja, jb)):
                d = abs(x - y)
                if ja is ia[0]:  # position
                    if d > 0:
                        return True
                elif min(d, 0x10000 - d) > 2:  # rotation : ~0,03 degré
                    return True
    return False


def envoyer():
    sc = bpy.context.scene
    fichier = sc.get(CLE_JSON)
    if not fichier or not os.path.exists(fichier):
        return "Ce fichier n'a pas été ouvert par SohModder."
    anim = json.load(open(fichier))
    arm = bpy.data.objects.get("Squelette")
    if arm is None:
        return "Squelette introuvable."
    noms = noms_os(anim["membres"])
    repos = json.loads(arm["soh_repos"])
    n = sc.frame_end - sc.frame_start + 1
    sc.frame_set(sc.frame_start)
    images = lire_images(arm, noms, repos, n)
    sortie = os.path.join(os.path.dirname(fichier), "anim.modif.json")
    if not _different(images, anim["images"]):
        return "Animation inchangée."
    visage = anim.get("visage")
    if visage is not None:
        visage = (list(visage) + [visage[-1] if visage else 0] * n)[:n]
    json.dump({"animation": anim["animation"], "type": anim["type"], "nb_membres": len(noms),
               "donnees": anim.get("donnees"), "images": images, "visage": visage}, open(sortie, "w"))
    return f"Animation envoyée au mod ({n} images). Clique « Fabriquer » dans SohModder."


def importer_animation(chemin, sur_place=True):
    """Recopie une animation Mixamo (FBX, BVH, GLB) sur le squelette du jeu."""
    sc = bpy.context.scene
    fichier = sc.get(CLE_JSON)
    if not fichier or not os.path.exists(fichier):
        raise bi.ErreurImport("Ce fichier n'a pas été ouvert par SohModder (onglet Animations).")
    anim = json.load(open(fichier))
    arm = bpy.data.objects.get("Squelette")
    if arm is None:
        raise bi.ErreurImport("Squelette introuvable.")
    noms = noms_os(anim["membres"])
    repos = json.loads(arm["soh_repos"])
    images, msg = bi.retarget(chemin, arm, anim["membres"], noms, repos, sur_place)
    arm.animation_data_clear()
    appliquer_images(arm, noms, repos, images)
    sc.render.fps = FPS
    sc.render.fps_base = 1.0
    return msg + " Ctrl+S pour envoyer au mod."


class SOH_OT_importer_anim(bpy.types.Operator):
    bl_idname = "soh.importer_anim"
    bl_label = "💃 Importer une animation (Mixamo FBX, BVH, GLB)…"
    bl_description = "Remplace l'animation par une animation Mixamo (ou tout FBX/BVH/GLB avec un squelette)"

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.fbx;*.bvh;*.glb;*.gltf", options={"HIDDEN"})
    sur_place: bpy.props.BoolProperty(name="Sur place (le jeu déplace le personnage)", default=True)

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            msg = importer_animation(self.filepath, self.sur_place)
        except bi.ErreurImport as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class SOH_OT_envoyer_anim(bpy.types.Operator):
    bl_idname = "soh.envoyer_anim"
    bl_label = "Envoyer l'animation au mod"
    bl_description = "Enregistre l'animation pour SohModder"

    def execute(self, context):
        self.report({"INFO"}, envoyer())
        return {"FINISHED"}


class SOH_PT_anim(bpy.types.Panel):
    bl_label = "SohModder — Animation"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SohModder"

    @classmethod
    def poll(cls, context):
        return bool(context.scene.get(CLE_JSON))

    def draw(self, context):
        l = self.layout
        l.operator("soh.envoyer_anim", icon="EXPORT")
        b0 = l.box()
        b0.operator("soh.importer_anim")
        b0.label(text="Mixamo : télécharge en FBX (30 fps).")
        b0.label(text="Les images sont recalculées à 20 im/s.")
        b = l.box()
        for t in ("1. Clique sur le squelette, puis", "   Ctrl+Tab : mode Pose",
                  "2. Choisis une image (barre du bas)", "3. Clique un os, R pour le tourner",
                  "   (R X, R Y, R Z : un seul axe)", "4. I : insérer une image clé",
                  "   (ou clic droit sur la valeur)", "5. Durée : change « Fin » en bas",
                  "   (le jeu tourne à 20 images/s)", "6. Ctrl+S ou « Envoyer »",
                  "7. Dans SohModder : Fabriquer et jouer"):
            b.label(text=t)
        b.label(text="Attention : cette animation sert à")
        b.label(text="TOUS les personnages qui l'utilisent.")


@bpy.app.handlers.persistent
def apres_sauvegarde(_):
    if bpy.context.scene.get(CLE_JSON):
        print("[SohModder]", envoyer())


def enregistrer():
    for c in (SOH_OT_envoyer_anim, SOH_OT_importer_anim, SOH_PT_anim):
        try:
            bpy.utils.register_class(c)
        except ValueError:
            pass
    if apres_sauvegarde not in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.append(apres_sauvegarde)


def principal():
    enregistrer()
    f = chemin_json()
    if f and f.endswith(".json") and not bpy.context.scene.get(CLE_JSON):
        construire(f)
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--importer-anim" in args:
        i = args.index("--importer-anim")
        opt = dict(a.split("=", 1) for a in args[i + 2:] if "=" in a)
        try:
            msg = importer_animation(args[i + 1], opt.get("sur_place", "1") == "1")
        except bi.ErreurImport as e:
            msg = f"IMPORT IMPOSSIBLE : {e}"
        print("[SohModder]", msg)
    if not bpy.app.background:
        bpy.app.timers.register(afficher_textures, first_interval=1.0)


if __name__ == "__main__":
    principal()
