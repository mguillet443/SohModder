"""Script lancé DANS Blender par SohModder :  blender --python blender_soh.py -- chemin/modele.json

- Construit le modèle du jeu (un objet par membre, avec textures, UV et couleurs).
- Ajoute un onglet « SohModder » dans le panneau latéral (touche N) avec le bouton « Envoyer au mod ».
- Ctrl+S envoie aussi au mod automatiquement.

On peut tout modifier : déplacer, ajouter ou supprimer des sommets/faces, UV, couleurs, images.
Si la géométrie d'un morceau change, sa display list est réécrite en entier (geometrie_libre).
"""
import json
import os
import sys

import bpy
import bmesh

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blender_import as bi  # importer un modèle FBX/OBJ/GLB (même dossier)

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
    if args and args[0] == "--importer":  # modèle déjà ouvert + fichier à importer
        return bpy.context.scene.get("soh_json", "")
    return args[0] if args else bpy.context.scene.get("soh_json", "")


def materiau(m):
    mat = bpy.data.materials.new(m["nom"])
    mat.use_nodes = True
    mat["soh_tex"] = m.get("ressource") or ""
    mat["soh_img_orig"] = m.get("image") or ""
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


def afficher_textures():
    """Vue 3D en mode « Solide + texture » : on voit les textures du jeu tout de suite, sans ralentir."""
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.type == "VIEW_3D":
                for sp in area.spaces:
                    if sp.type == "VIEW_3D":
                        sp.shading.type = "SOLID"
                        sp.shading.color_type = "TEXTURE"
                        sp.clip_end = 2000
    return None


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
        a_bloc = me.attributes.new("soh_bloc", "INT", "FACE")  # bloc d'origine dans la display list (+1)
        for poly, f in zip(me.polygons, obj["faces"]):
            poly.material_index = f[3]
            a_bloc.data[poly.index].value = (f[4] + 1) if len(f) > 4 else 0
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
        ob["soh_nb"] = [len(me.vertices), len(me.polygons)]  # pour savoir si tu as ajouté/supprimé de la géométrie
        bpy.context.scene.collection.objects.link(ob)
    # images de fond pré-calculées (Bourg, ruelles…) : affichées à côté, pour se repérer
    for i, img in enumerate(modele.get("fonds") or []):
        if os.path.exists(img):
            em = bpy.data.objects.new(f"# Vue fixe {i + 1}", None)
            em.empty_display_type = "IMAGE"
            em.data = bpy.data.images.load(img)
            em.empty_display_size = 6
            em.rotation_euler = (math.radians(90), 0, 0)
            em.location = (i * 7 - 10, 30, 3)
            bpy.context.scene.collection.objects.link(em)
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
    blend = os.path.splitext(fichier)[0] + ".blend"
    bpy.ops.wm.save_as_mainfile(filepath=blend)


def _topologie_changee(ob, obj_json):
    me = ob.data
    nb = list(ob.get("soh_nb", [])) or [len(obj_json["sommets"]), len(obj_json["faces"])]
    if [len(me.vertices), len(me.polygons)] != nb:
        return True
    if any(len(p.vertices) != 3 for p in me.polygons):
        return True
    attr = me.attributes.get("soh_ref")
    vals = [d.value for d in attr.data] if attr else []
    return len(set(vals)) != len(vals)


def texture_du_materiau(mat, ressources_mats):
    """-> (ressource de texture du jeu, ou "" ; image à créer si tu as mis ta propre image)"""
    if not mat:
        return "", None
    tex = mat.get("soh_tex") or ressources_mats.get(mat.name.split(".")[0], "")
    n = next((x for x in mat.node_tree.nodes if x.type == "TEX_IMAGE" and x.image), None) if mat.node_tree else None
    image = bpy.path.abspath(n.image.filepath) if n else None
    if tex and image and os.path.basename(image).split(".")[0] != tex.split("/")[-1]:
        return "", image  # autre image que celle du jeu (ou de ton mod) : nouvelle texture
    return tex, (None if tex else image)


def geometrie_libre(modele, refs):
    """-> {display list: {"tris": [...], "mtx_propre": n, "dl_loin": ...}} pour les objets dont la géométrie a changé"""
    from mathutils import Matrix
    out = {}
    par_nom = {o["nom"]: o for o in modele["objets"]}
    ressources_mats = {m["nom"]: m.get("ressource", "") for m in modele.get("materiaux", [])}
    ref_info = {}
    for o in modele["objets"]:
        for so in o["sommets"]:
            ref_info[tuple(so["ref"])] = (o["nom"], so)
    for ob in bpy.data.objects:
        if ob.type != "MESH" or "soh_matrice" not in ob:
            continue
        obj = par_nom.get(ob.data.name) or par_nom.get(ob.name.split(".")[0])
        if not obj or not obj.get("dl") or not _topologie_changee(ob, obj):
            continue
        me = ob.data
        inv = Matrix([list(r) for r in ob["soh_matrice"]]).inverted()
        vers_local = inv @ ob.matrix_world
        rot = vers_local.to_3x3().inverted().transposed()  # pour les normales
        me.calc_loop_triangles()
        a_ref, a_col, a_bloc = (me.attributes.get(n) for n in ("soh_ref", "soh_col", "soh_bloc"))
        col = me.color_attributes.get("Couleur")
        uv = me.uv_layers.active
        try:
            normales = [c.vector for c in me.corner_normals]
        except AttributeError:
            normales = None
        tris = []
        for lt in me.loop_triangles:
            mat = me.materials[lt.material_index] if lt.material_index < len(me.materials) else None
            tex, image = texture_du_materiau(mat, ressources_mats)
            sommets = []
            for li, vi in zip(lt.loops, lt.vertices):
                v = me.vertices[vi]
                local = vers_local @ v.co
                pos = list(vers_jeu(local))
                r = a_ref.data[vi].value if a_ref else -1
                info = ref_info.get(tuple(refs[r])) if 0 <= r < len(refs) else None
                mtx = None
                if info and info[0] == obj["nom"] and info[1].get("conv"):
                    mtx = info[1].get("mtx")
                    c = info[1]["conv"]
                    pos = [sum(c[i][j] * (pos + [1])[j] for j in range(4)) for i in range(3)]
                s = {"pos": pos, "uv": list(uv.data[li].uv) if uv else [0, 0], "mtx": mtx}
                if a_col and a_col.data[vi].value and col:
                    s["col"] = [round(x * 255) for x in col.data[vi].color]
                else:
                    nb = rot @ (normales[li] if normales else v.normal)
                    nb.normalize()
                    s["nrm"] = [nb.x, nb.z, -nb.y]  # Blender (Z en haut) -> jeu (Y en haut)
                    if mtx is not None:
                        c = info[1]["conv"]
                        s["nrm"] = [sum(c[i][j] * s["nrm"][j] for j in range(3)) for i in range(3)]
                sommets.append(s)
            tris.append({"tex": tex, "image": image,
                         "bloc": (a_bloc.data[lt.polygon_index].value - 1) if a_bloc else -1, "sommets": sommets})
        out[obj["dl"]] = {"tris": tris, "mtx_propre": obj.get("mtx_propre"), "dl_loin": obj.get("dl_loin")}
    return out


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
    # morceaux dont tu as changé la géométrie (sommets/faces ajoutés ou supprimés) : envoyés en entier
    libres = geometrie_libre(json.load(open(fichier)), refs)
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
    dl_libres = {o["dl"] for o in json.load(open(fichier))["objets"] if o.get("dl") in libres}
    refs_libres = {tuple(so["ref"]) for o in json.load(open(fichier))["objets"] if o.get("dl") in dl_libres
                   for so in o["sommets"]}
    sommets = {k: v for k, v in sommets.items() if change(v) and k not in refs_libres}
    sortie = os.path.splitext(fichier)[0] + ".modif.json"
    if not sommets and not libres:
        if os.path.exists(sortie):
            os.remove(sortie)
        return "Géométrie inchangée." + msg_acteurs
    json.dump({"materiaux": [{"taille": t} for t in tailles], "sommets": list(sommets.values()), "libres": libres},
              open(sortie, "w"))
    msg = f"{len(sommets)} sommets modifiés envoyés au mod."
    if libres:
        msg += f" {len(libres)} morceau(x) redessiné(s) en entier ({sum(len(l['tris']) for l in libres.values())} triangles)."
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
        bi.dessiner_import_modele(l, context)
        b = l.box()
        for t in ("1. Modifie le modèle (mode Édition : Tab)", "   déplace, agrandis, déforme...",
                  "   ajoute (E, subdiviser), supprime : tout marche",
                  "2. Ctrl+S ou « Envoyer au mod »", "3. Dans SohModder : Fabriquer et jouer",
                  "Chaque morceau suit son membre dans les animations."):
            b.label(text=t)


# ======================================================================== APERÇU DES TEXTURES DU MOD
_VUES = {}  # chemin d'image -> date de modification déjà affichée


def racine_projet():
    sc = bpy.context.scene
    f = sc.get("soh_json") or sc.get("soh_creation") or bpy.data.filepath
    p = os.path.dirname(os.path.abspath(f)) if f else ""
    while p and p != os.path.dirname(p):
        if os.path.exists(os.path.join(p, "sohmod.toml")):
            return p
        p = os.path.dirname(p)
    return None


def index_textures_mod(racine):
    """{chemin de ressource: png, nom court: png} pour les textures de textures/ du projet."""
    base = os.path.join(racine, "textures")
    par_chemin, par_nom = {}, {}
    for dp, _, fs in os.walk(base):
        for f in fs:
            if f.endswith(".png") and f.count(".") >= 2:
                court = f.rsplit(".", 2)[0]
                rel = os.path.relpath(os.path.join(dp, court), base).replace(os.sep, "/")
                par_chemin[rel] = par_nom[court] = os.path.join(dp, f)
    return par_chemin, par_nom


def textures_mod(forcer=False):
    """Met sur le modèle les textures de TON mod (et revient à l'original si tu la supprimes).
    Appelé toutes les 1,5 s : dessine dans GIMP/Krita, enregistre, Blender se met à jour."""
    try:
        sc = bpy.context.scene
        racine = racine_projet()
        if not racine:
            return 1.5
        actif = getattr(sc, "soh_apercu_mod", True)
        par_chemin, par_nom = index_textures_mod(racine) if actif else ({}, {})
        for mat in bpy.data.materials:
            if not mat.node_tree:
                continue
            noeud = next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"), None)
            if not noeud:
                continue
            if not mat.get("soh_img_orig") and noeud.image:
                mat["soh_img_orig"] = bpy.path.abspath(noeud.image.filepath)
            orig = mat.get("soh_img_orig", "")
            court = os.path.splitext(os.path.basename(orig))[0]
            cible = par_chemin.get(mat.get("soh_tex", "")) or par_nom.get(court) or orig
            if not cible or not os.path.exists(cible):
                continue
            date = os.path.getmtime(cible)
            actuelle = bpy.path.abspath(noeud.image.filepath) if noeud.image else ""
            if os.path.abspath(actuelle) != os.path.abspath(cible):
                noeud.image = bpy.data.images.load(cible, check_existing=True)
                noeud.image.reload()
                _VUES[cible] = date
            elif forcer or _VUES.get(cible) != date:
                noeud.image.reload()
                _VUES[cible] = date
    except Exception as e:  # ne jamais casser Blender pour un aperçu
        print("[SohModder] aperçu textures :", e)
    return 1.5


class SOH_OT_textures_mod(bpy.types.Operator):
    bl_idname = "soh.textures_mod"
    bl_label = "Recharger mes textures"
    bl_description = "Réaffiche les textures de ton mod (dossier textures/) sur le modèle"

    def execute(self, context):
        textures_mod(forcer=True)
        return {"FINISHED"}


def dessiner_apercu(l, context):
    b = l.box()
    b.label(text="Textures", icon="TEXTURE")
    b.prop(context.scene, "soh_apercu_mod", text="Voir les textures de mon mod")
    b.operator("soh.textures_mod", icon="FILE_REFRESH")
    b.label(text="(mise à jour auto quand tu enregistres ton dessin)")


@bpy.app.handlers.persistent
def apres_sauvegarde(_):
    if bpy.context.scene.get("soh_json"):
        print("[SohModder]", envoyer())


def enregistrer():
    bpy.types.Scene.soh_apercu_mod = bpy.props.BoolProperty(
        name="Textures du mod", default=True, update=lambda s, c: textures_mod(forcer=True))
    bi.enregistrer_modele()
    for c in (SOH_OT_envoyer, SOH_OT_textures_mod, SOH_PT_panneau):
        try:
            bpy.utils.register_class(c)
        except ValueError:
            pass
    if apres_sauvegarde not in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.append(apres_sauvegarde)


# --- projet partagé / autre PC : chemins du .blend recalculés depuis son emplacement
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import blender_portable
    blender_portable.reparer_chemins()
except Exception as _e:  # ne jamais empêcher l'ouverture
    print("[SohModder] chemins :", _e)
enregistrer()
f = chemin_json()
if f and f.endswith(".json") and not bpy.context.scene.get("soh_json"):
    construire(f)
if "--" in sys.argv:
    bi.importer_au_demarrage(sys.argv[sys.argv.index("--") + 1:])


# ======================================================================== MODE CRÉATION DE SCÈNE
def config_creation():
    sc = bpy.context.scene
    f = sc.get("soh_creation")
    return json.load(open(f)) if f and os.path.exists(f) else None


def init_creation(fichier_config):
    """Nouvelle scène vide : un sol, le départ de Link, un repère à la taille de Link."""
    cfg = json.load(open(fichier_config))
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    sc = bpy.context.scene
    sc["soh_creation"] = fichier_config
    # sol de 40 m x 40 m (4000 unités du jeu) avec la première texture d'herbe/terre
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
    sol = bpy.context.active_object
    sol.name = "Sol"
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.subdivide(number_cuts=7)
    bpy.ops.object.mode_set(mode="OBJECT")
    if cfg.get("texture_sol"):
        appliquer_image(sol, cfg["texture_sol"], repetitions=16)
    # départ de Link
    dep = bpy.data.objects.new("Départ de Link", None)
    dep.empty_display_type = "SINGLE_ARROW"
    dep.empty_display_size = 0.6
    dep.rotation_euler = (math.radians(-90), 0, 0)  # la flèche indique la direction du regard
    dep["soh_depart"] = True
    sc.collection.objects.link(dep)
    ajouter_repere_link()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.dirname(fichier_config), "scene.blend"))


def ajouter_repere_link():
    """Cylindre fil de fer de la taille de Link adulte (~0,6 m) : ignoré à l'export (nom commençant par #)."""
    if "# Taille de Link" in bpy.data.objects:
        return
    bpy.ops.mesh.primitive_cylinder_add(radius=0.15, depth=0.6, location=(0.8, 0, 0.3))
    ob = bpy.context.active_object
    ob.name = "# Taille de Link"
    ob.display_type = "WIRE"
    ob.hide_render = True


def appliquer_image(ob, image, repetitions=1):
    mat = bpy.data.materials.new(os.path.splitext(os.path.basename(image))[0])
    mat.use_nodes = True
    nt = mat.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(image, check_existing=True)
    tex.interpolation = "Closest"
    bsdf = nt.nodes.get("Principled BSDF")
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    if not ob.data.uv_layers:
        ob.data.uv_layers.new(name="UV")
    # UV « projection du dessus » mises à l'échelle : la texture se répète proprement
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.cube_project(cube_size=max(0.01, 40 / max(1, repetitions)) if repetitions > 1 else 2.0)
    bpy.ops.object.mode_set(mode="OBJECT")


def image_du_materiau(mat):
    if mat and mat.use_nodes:
        for n in mat.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                px = n.image.pixels[:][3::4] if n.image.has_data or n.image.pixels else []
                transp = bool(len(px)) and min(px) < 0.5
                return bpy.path.abspath(n.image.filepath), transp
    return None, False


def exporter_creation():
    cfg = config_creation()
    if not cfg:
        return "Ce fichier n'est pas une création SohModder."
    import bmesh
    mats, idx_mat, tris, collision = [], {}, [], []
    a_collection = "Collision" in bpy.data.collections
    sorties = []
    for ob in bpy.data.objects:
        if ob.type == "MESH" and ob.get("soh_sortie") is not None:
            dep = bpy.context.evaluated_depsgraph_get()
            me = ob.evaluated_get(dep).to_mesh()
            me.calc_loop_triangles()
            tz = [[list(vers_jeu(ob.matrix_world @ me.vertices[i].co)) for i in t.vertices] for t in me.loop_triangles]
            sorties.append({"entree": int(ob["soh_sortie"]), "nom": ob.get("soh_destination", ""), "triangles": tz})
            ob.evaluated_get(dep).to_mesh_clear()
    for ob in bpy.data.objects:
        if ob.type != "MESH" or ob.name.startswith("#") or ob.get("soh_sortie") is not None:
            continue
        dep = bpy.context.evaluated_depsgraph_get()
        me = ob.evaluated_get(dep).to_mesh()
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        uv = bm.loops.layers.uv.active
        col = bm.loops.layers.color.get("Couleur") or (bm.loops.layers.color.active if bm.loops.layers.color else None)
        dans_collision = ob.users_collection and any(c.name == "Collision" for c in ob.users_collection)
        visible = not dans_collision
        solide = dans_collision or (not a_collection and ob.get("soh_collision", True))
        for f in bm.faces:
            pts = [vers_jeu(ob.matrix_world @ l.vert.co) for l in f.loops]
            if solide:
                collision.append([list(p) for p in pts])
            if not visible:
                continue
            mat = ob.material_slots[f.material_index].material if ob.material_slots else None
            img, transp = image_du_materiau(mat)
            cle = (img, transp)
            if cle not in idx_mat:
                idx_mat[cle] = len(mats)
                mats.append({"image": img, "transparent": transp})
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
    departs = []
    for ob in bpy.data.objects:
        if ob.get("soh_depart"):
            x, y, z = vers_jeu(ob.matrix_world.translation)
            from mathutils import Vector
            f = ob.matrix_world.to_3x3() @ Vector((0, 0, 1))  # la flèche = direction du regard
            yaw = int(round(math.atan2(f.x, -f.y) / math.pi * 32768))
            yaw = (yaw + 32768) % 65536 - 32768
            departs.append({"x": x, "y": y, "z": z, "rx": 0, "ry": yaw, "rz": 0})
    out = dict(cfg, materiaux=mats, triangles=tris, collision=collision, departs=departs, acteurs=acteurs_actuels(),
               sorties=sorties)
    json.dump(out, open(os.path.join(os.path.dirname(sc_creation()), "creation.json"), "w"))
    avert = []
    if len(tris) > 6000:
        avert.append(f"{len(tris)} triangles : c'est beaucoup pour le jeu (vise moins de 4000)")
    if not departs:
        avert.append("pas de départ de Link : il apparaîtra en (0,0,0)")
    return f"Scène exportée : {len(tris)} triangles, {len(collision)} pour les collisions, {len(out['acteurs'])} acteurs, " \
        f"{len(sorties)} sortie(s)." + \
        (" ⚠ " + " ; ".join(avert) if avert else "") + " Dans SohModder : « Tester ma scène »."


def sc_creation():
    return bpy.context.scene.get("soh_creation")


class SOH_OT_ajouter_acteur(bpy.types.Operator):
    bl_idname = "soh.ajouter_acteur"
    bl_label = "Ajouter"
    bl_description = "Ajoute l'acteur choisi à l'emplacement du curseur 3D"

    def execute(self, context):
        cfg = config_creation()
        choix = context.scene.soh_preset
        p = next((p for p in cfg.get("presets", []) if p["nom"] == choix), None)
        if not p:
            return {"CANCELLED"}
        coll = bpy.data.collections.get("Acteurs") or bpy.data.collections.new("Acteurs")
        if coll.name not in context.scene.collection.children:
            context.scene.collection.children.link(coll)
        loc = context.scene.cursor.location
        a = {"id": p["id"], "params": p["params"], "nom": p["nom"], "x": 0, "y": 0, "z": 0, "rx": 0, "ry": 0, "rz": 0}
        em = creer_acteur(coll, a, len(coll.objects))
        em.location = loc
        return {"FINISHED"}


def presets_items(self, context):
    cfg = config_creation()
    return [(p["nom"], p["nom"], "") for p in (cfg or {}).get("presets", [])] or [("-", "-", "")]


class SOH_OT_depart_ici(bpy.types.Operator):
    bl_idname = "soh.depart_ici"
    bl_label = "Départ de Link ici"
    bl_description = "Déplace le départ de Link au curseur 3D"

    def execute(self, context):
        for ob in bpy.data.objects:
            if ob.get("soh_depart"):
                ob.location = context.scene.cursor.location
        return {"FINISHED"}


class SOH_OT_forme(bpy.types.Operator):
    bl_idname = "soh.forme"
    bl_label = "Forme"
    forme: bpy.props.StringProperty()

    def execute(self, context):
        loc = context.scene.cursor.location.copy()
        if self.forme == "sol":
            bpy.ops.mesh.primitive_plane_add(size=6, location=loc)
        elif self.forme == "mur":
            bpy.ops.mesh.primitive_cube_add(size=1, location=(loc.x, loc.y, loc.z + 1.5))
            bpy.context.active_object.scale = (4, 0.3, 3)
        elif self.forme == "plateforme":
            bpy.ops.mesh.primitive_cube_add(size=1, location=(loc.x, loc.y, loc.z + 0.5))
            bpy.context.active_object.scale = (2, 2, 1)
        elif self.forme == "escalier":
            import bmesh
            from mathutils import Matrix
            me = bpy.data.meshes.new("Escalier")
            bm = bmesh.new()
            for i in range(8):  # 8 marches de 20 cm : Link les monte en marchant
                bmesh.ops.create_cube(bm, size=1, matrix=Matrix.LocRotScale((0, i * 0.4, (i + 1) * 0.1), None,
                                                                            (2, 0.4, (i + 1) * 0.2)))
            bm.to_mesh(me)
            bm.free()
            ob = bpy.data.objects.new("Escalier", me)
            context.scene.collection.objects.link(ob)
            ob.location = loc
        elif self.forme == "rampe":
            bpy.ops.mesh.primitive_plane_add(size=1, location=loc)
            ob = bpy.context.active_object
            ob.scale = (2, 4, 1)
            ob.rotation_euler = (math.radians(20), 0, 0)
        return {"FINISHED"}


class SOH_OT_eclairage(bpy.types.Operator):
    bl_idname = "soh.eclairage"
    bl_label = "Éclairage automatique"
    bl_description = "Calcule les couleurs des sommets (soleil + ombre douce), comme les décors du jeu"

    def execute(self, context):
        from mathutils import Vector
        soleil = Vector((0.4, -0.3, 0.85)).normalized()
        for ob in bpy.data.objects:
            if ob.type != "MESH" or ob.name.startswith("#"):
                continue
            me = ob.data
            col = me.color_attributes.get("Couleur") or me.color_attributes.new("Couleur", "BYTE_COLOR", "CORNER")
            rot = ob.matrix_world.to_3x3()
            for poly in me.polygons:
                n = (rot @ poly.normal).normalized()
                lum = 0.45 + 0.55 * max(0.0, n.dot(soleil))
                hauteur = (ob.matrix_world @ poly.center).z
                lum *= min(1.0, 0.8 + 0.05 * hauteur)
                for li in poly.loop_indices:
                    if col.domain == "CORNER":
                        col.data[li].color = (lum, lum, lum * 0.95, 1)
            me.update()
        return {"FINISHED"}


class SOH_OT_texture(bpy.types.Operator):
    bl_idname = "soh.texture"
    bl_label = "Texture du jeu…"
    bl_description = "Applique une image (textures du jeu proposées) à l'objet sélectionné"
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.png", options={"HIDDEN"})

    def invoke(self, context, event):
        cfg = config_creation()
        if cfg and cfg.get("dossier_textures"):
            self.filepath = cfg["dossier_textures"] + "/"
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        for ob in context.selected_objects:
            if ob.type == "MESH":
                appliquer_image(ob, self.filepath, repetitions=4)
        return {"FINISHED"}


def destinations_items(self, context):
    cfg = config_creation()
    return [(str(d["entree"]), d["nom"], "") for d in (cfg or {}).get("destinations", [])] or [("238", "Forêt Kokiri", "")]


def creer_zone(context, loc, taille, nom_dest, entree):
    """Bloc invisible : quand Link entre dedans, il part vers l'entrée choisie."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    z = bpy.context.active_object
    z.scale = taille
    z.name = f"Sortie → {nom_dest}"
    z["soh_sortie"] = entree
    z["soh_destination"] = nom_dest
    z.display_type = "WIRE"
    z.show_name = True
    z.hide_render = True
    coll = bpy.data.collections.get("Sorties") or bpy.data.collections.new("Sorties")
    if coll.name not in context.scene.collection.children:
        context.scene.collection.children.link(coll)
    for c in list(z.users_collection):
        c.objects.unlink(z)
    coll.objects.link(z)
    return z


class SOH_OT_sortie(bpy.types.Operator):
    bl_idname = "soh.sortie"
    bl_label = "Zone de sortie"
    bl_description = "Bloc invisible au curseur : Link qui marche dedans part vers la destination choisie"
    porte: bpy.props.BoolProperty(default=False)

    def execute(self, context):
        sc = context.scene
        entree = int(sc.soh_destination)
        nom = next((n for k, n, _ in destinations_items(None, context) if k == sc.soh_destination), "?")
        loc = sc.cursor.location.copy()
        if self.porte:
            # encadrement de porte (visible, solide) + zone de sortie dans l'ouverture
            import bmesh
            from mathutils import Matrix
            me = bpy.data.meshes.new("Porte")
            bm = bmesh.new()
            for m in (Matrix.LocRotScale((-0.75, 0, 1.25), None, (0.3, 0.4, 2.5)),
                      Matrix.LocRotScale((0.75, 0, 1.25), None, (0.3, 0.4, 2.5)),
                      Matrix.LocRotScale((0, 0, 2.65), None, (1.8, 0.4, 0.3))):
                bmesh.ops.create_cube(bm, size=1, matrix=m)
            bm.to_mesh(me)
            bm.free()
            ob = bpy.data.objects.new(f"Porte → {nom}", me)
            sc.collection.objects.link(ob)
            ob.location = loc
            creer_zone(context, (loc.x, loc.y + 0.3, loc.z + 1.2), (1.2, 0.3, 2.4), nom, entree)
        else:
            creer_zone(context, (loc.x, loc.y, loc.z + 1), (2, 2, 2), nom, entree)
        return {"FINISHED"}


class SOH_OT_exporter(bpy.types.Operator):
    bl_idname = "soh.exporter_creation"
    bl_label = "Exporter pour le jeu"

    def execute(self, context):
        self.report({"INFO"}, exporter_creation())
        return {"FINISHED"}


class SOH_PT_creation(bpy.types.Panel):
    bl_label = "SohModder — Création de scène"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SohModder"

    @classmethod
    def poll(cls, context):
        return bool(context.scene.get("soh_creation"))

    def draw(self, context):
        l = self.layout
        b = l.box()
        b.label(text="Décor (au curseur 3D)", icon="MESH_GRID")
        r = b.row(align=True)
        for f, t in (("sol", "Sol"), ("mur", "Mur"), ("plateforme", "Bloc")):
            r.operator("soh.forme", text=t).forme = f
        r = b.row(align=True)
        for f, t in (("escalier", "Escalier"), ("rampe", "Rampe")):
            r.operator("soh.forme", text=t).forme = f
        b.operator("soh.texture", icon="IMAGE_DATA")
        b.operator("soh.eclairage", icon="LIGHT_SUN")
        b = l.box()
        b.label(text="Acteurs", icon="OUTLINER_OB_EMPTY")
        b.prop(context.scene, "soh_preset", text="")
        b.operator("soh.ajouter_acteur", icon="ADD")
        b.operator("soh.depart_ici", icon="ARMATURE_DATA")
        b = l.box()
        b.label(text="Sorties vers d'autres lieux", icon="FORWARD")
        b.prop(context.scene, "soh_destination", text="Vers")
        r = b.row(align=True)
        r.operator("soh.sortie", text="Zone de sortie").porte = False
        r.operator("soh.sortie", text="Porte").porte = True
        b = l.box()
        b.operator("soh.exporter_creation", icon="EXPORT")
        b.label(text="(Ctrl+S exporte aussi)")
        b.label(text="Collision : tout le décor est solide,")
        b.label(text="sauf si tu crées une collection « Collision ».")
        dessiner_apercu(l, context)


def enregistrer_creation():
    bpy.types.Scene.soh_preset = bpy.props.EnumProperty(name="Acteur", items=presets_items)
    bpy.types.Scene.soh_destination = bpy.props.EnumProperty(name="Destination", items=destinations_items)
    for c in (SOH_OT_sortie, SOH_OT_ajouter_acteur, SOH_OT_depart_ici, SOH_OT_forme, SOH_OT_eclairage, SOH_OT_texture,
              SOH_OT_exporter, SOH_PT_creation):
        try:
            bpy.utils.register_class(c)
        except ValueError:
            pass


@bpy.app.handlers.persistent
def apres_sauvegarde_creation(_):
    if bpy.context.scene.get("soh_creation"):
        print("[SohModder]", exporter_creation())


enregistrer_creation()
if apres_sauvegarde_creation not in bpy.app.handlers.save_post:
    bpy.app.handlers.save_post.append(apres_sauvegarde_creation)
_args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if len(_args) >= 2 and _args[0] == "--creer" and not bpy.context.scene.get("soh_creation"):
    init_creation(_args[1])


if not bpy.app.background:
    bpy.app.timers.register(afficher_textures, first_interval=1.0)
    if not bpy.app.timers.is_registered(textures_mod):
        bpy.app.timers.register(textures_mod, first_interval=2.0, persistent=True)
