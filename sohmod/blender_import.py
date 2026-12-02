"""Importer un modèle ou une animation venus d'ailleurs (FBX, OBJ, GLB/GLTF, BVH...) : tourne DANS Blender.

Utilisé par blender_soh.py (remplacer un modèle du jeu) et blender_anim.py (animation de type Mixamo).

MODÈLE : import -> remise à l'échelle et à la place du modèle d'origine -> réduction du nombre de triangles
-> matériaux (image de base, sinon couleur unie) -> chaque face est rangée dans le membre du jeu qui doit la porter
(grâce aux poids des os si le modèle est « riggé », sinon membre le plus proche).
ANIMATION : recopie de la pose des os image par image sur les membres du jeu (méthode « pose de référence »).
"""
import math
import os
import re

import bpy
import bmesh
from mathutils import Euler, Matrix, Quaternion, Vector

ECHELLE = 0.01
NOM_IMPORT = "# Import (source)"
EXT_MODELE = (".fbx", ".obj", ".glb", ".gltf", ".dae")
EXT_ANIM = (".fbx", ".bvh", ".glb", ".gltf", ".dae")


class ErreurImport(Exception):
    pass


# ====================================================================================== import d'un fichier
def importer_fichier(chemin):
    """Importe le fichier ; renvoie la liste des objets créés."""
    if not os.path.isfile(chemin):
        raise ErreurImport(f"Fichier introuvable : {chemin}")
    avant = set(bpy.data.objects)
    ext = os.path.splitext(chemin)[1].lower()
    try:
        if ext == ".fbx":
            if hasattr(bpy.ops.import_scene, "fbx"):
                bpy.ops.import_scene.fbx(filepath=chemin)
            else:
                bpy.ops.wm.fbx_import(filepath=chemin)
        elif ext == ".obj":
            if hasattr(bpy.ops.wm, "obj_import"):
                bpy.ops.wm.obj_import(filepath=chemin)
            else:
                bpy.ops.import_scene.obj(filepath=chemin)
        elif ext in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=chemin)
        elif ext == ".dae":
            if not hasattr(bpy.ops.wm, "collada_import"):
                raise ErreurImport("Cette version de Blender ne lit plus les .dae : convertis le fichier en FBX ou GLB.")
            bpy.ops.wm.collada_import(filepath=chemin)
        elif ext == ".bvh":
            bpy.ops.import_anim.bvh(filepath=chemin, update_scene_fps=True, update_scene_duration=True)
        else:
            raise ErreurImport(f"Format « {ext} » non géré (essaie FBX, OBJ, GLB).")
    except ErreurImport:
        raise
    except Exception as e:
        raise ErreurImport(f"Blender n'arrive pas à lire ce fichier : {e}")
    return [o for o in bpy.data.objects if o not in avant]


def _actif(ob):
    try:
        if bpy.context.object and bpy.context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
    except Exception:
        pass
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob


def _supprimer_objets(objs):
    for o in list(objs):
        try:
            data = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if data and data.users == 0:
                (bpy.data.meshes if isinstance(data, bpy.types.Mesh) else bpy.data.armatures).remove(data)
        except Exception:
            pass


# ====================================================================================== rôles des os / des membres
LATERAUX = {"arm", "forearm", "hand", "thigh", "leg", "foot", "toe", "collar", "shoulder"}
PILOTABLES = ("hips", "spine", "head", "arm", "forearm", "hand", "thigh", "leg", "foot")
# si le membre du jeu n'existe pas, on essaie le suivant
REPLI = {"toe": ["foot", "leg", "thigh"], "foot": ["leg", "thigh"], "leg": ["thigh", "foot"],
         "thigh": ["hips", "spine"], "hand": ["forearm", "arm"], "forearm": ["arm", "hand"],
         "arm": ["forearm", "collar", "spine"], "collar": ["spine", "hips", "arm"], "shoulder": ["arm", "spine"],
         "neck": ["head", "spine"], "head": ["neck", "spine"], "coiffe": ["head", "neck"],
         "spine": ["hips", "ctrl_haut"], "hips": ["spine", "ctrl_bas"], "root": ["hips", "spine"],
         "ctrl_haut": ["spine"], "ctrl_bas": ["hips"]}
PREFERE = {"collar": ["spine", "hips"]}  # clavicule Mixamo -> torse plutôt que le petit « col » de Link

_REGLES = (
    ("uppercontrol", "ctrl_haut"), ("lowercontrol", "ctrl_bas"), ("sword", "epee"), ("sheath", "epee"),
    ("toe", "toe"), ("foot", "foot"), ("ankle", "foot"),
    ("upleg", "thigh"), ("thigh", "thigh"), ("upperleg", "thigh"), ("femur", "thigh"),
    ("shin", "leg"), ("calf", "leg"), ("lowerleg", "leg"), ("tibia", "leg"), ("leg", "leg"),
    ("forearm", "forearm"), ("lowerarm", "forearm"), ("lowarm", "forearm"), ("elbow", "forearm"),
    ("shoulder", "shoulder"), ("clavicle", "collar"), ("collar", "collar"),
    ("upperarm", "arm"), ("uparm", "arm"), ("arm", "arm"),
    ("hand", "hand"), ("wrist", "hand"), ("finger", "hand"), ("thumb", "hand"), ("index", "hand"),
    ("middle", "hand"), ("pinky", "hand"), ("palm", "hand"),
    ("neck", "neck"), ("head", "head"), ("skull", "head"), ("hat", "coiffe"), ("hair", "coiffe"),
    ("helmet", "coiffe"), ("spine", "spine"), ("chest", "spine"), ("torso", "spine"), ("abdomen", "spine"),
    ("trunk", "spine"), ("belly", "spine"), ("body", "spine"),
    ("pelvis", "hips"), ("waist", "hips"), ("hips", "hips"), ("hip", "hips"), ("root", "root"), ("tail", "tail"),
)


def role_de(nom):
    """nom d'un os ou d'un membre -> (rôle, côté) ; rôle None si on ne sait pas. Côté : 'L', 'R' ou None."""
    base = re.split(r"[:|]", nom)[-1]
    base = re.sub(r"^mixamorig\d*[_.]?", "", base, flags=re.I)
    base = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", base)
    jet = [t for t in re.split(r"[^A-Za-z0-9]+", base.lower()) if t]
    cote = "L" if "l" in jet else "R" if "r" in jet else None
    s = "".join(t for t in jet if t not in ("l", "r"))
    for mot in ("limb", "glink", "adult", "child"):
        s = s.replace(mot, "")
    if "left" in s:
        cote, s = "L", s.replace("left", "")
    elif "right" in s:
        cote, s = "R", s.replace("right", "")
    for mot, role in _REGLES:
        if mot in s:
            return role, cote
    return None, cote


def _corriger(items):
    """items : {nom: (rôle, côté)}. Chez Link, « Shoulder » est le haut du bras : on le dit clairement."""
    for cote in ("L", "R"):
        noms = [n for n, (r, c) in items.items() if c == cote]
        roles = {items[n][0] for n in noms}
        if "shoulder" not in roles:
            continue
        if "arm" in roles and "forearm" in roles:
            nouveau = {"shoulder": "collar"}
        elif "forearm" in roles:
            nouveau = {"shoulder": "arm"}
        elif "arm" in roles:
            nouveau = {"shoulder": "arm", "arm": "forearm"}
        else:
            nouveau = {"shoulder": "arm"}
        for n in noms:
            r = items[n][0]
            if r in nouveau:
                items[n] = (nouveau[r], cote)
    return items


def _cle(role, cote):
    return (role, cote if role in LATERAUX else None)


def direction(cle, J):
    """direction « logique » d'un membre/os, calculée de la même façon pour le jeu et pour la source.
    J : {(rôle, côté): position}"""
    r, c = cle

    def g(rr):
        return J.get(_cle(rr, c))
    if r in ("hips", "spine", "neck", "head", "coiffe", "ctrl_haut", "ctrl_bas"):
        a, b = J.get(("hips", None)), J.get(("head", None))
    elif r == "arm":
        a, b = g("arm"), g("forearm") or g("hand")
    elif r == "forearm":
        a, b = g("forearm"), g("hand")
    elif r == "hand":
        a, b = g("forearm") or g("arm"), g("hand")
    elif r == "thigh":
        a, b = g("thigh"), g("leg") or g("foot")
    elif r == "leg":
        a, b = g("leg"), g("foot")
    elif r == "foot":
        a, b = g("leg") or g("thigh"), g("foot")
    else:
        return None
    if a is None or b is None or (b - a).length < 1e-6:
        return None
    return (b - a).normalized()


# ---------------------------------------------------------------------------------------------- squelette source
def _profondeur(b):
    n = 0
    while b.parent:
        b, n = b.parent, n + 1
    return n


def roles_os(arm):
    """-> ({nom d'os: clé}, {clé: os principal})"""
    items = _corriger({b.name: role_de(b.name) for b in arm.data.bones})
    par_cle = {}
    for b in arm.data.bones:
        r, c = items[b.name]
        if r is None or (r in LATERAUX and c is None):
            continue
        par_cle.setdefault(_cle(r, c), []).append(b)
    primaires = {}
    for cle, lst in par_cle.items():
        lst.sort(key=_profondeur)
        primaires[cle] = lst[len(lst) // 2] if cle[0] == "spine" else lst[0]
    return {n: _cle(*v) for n, v in items.items() if v[0]}, primaires


def _positions_repos(arm, primaires):
    return {cle: arm.matrix_world @ b.head_local for cle, b in primaires.items()}


def _rot_monde(M):
    return M.to_3x3().normalized()


# ---------------------------------------------------------------------------------------------- squelette du jeu
def _mb(m):
    """matrice du jeu (Y en haut, unités du jeu) -> matrice Blender monde"""
    C = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    M = Matrix(m)
    M.translation = M.translation * ECHELLE
    return C @ M @ C.inverted()


def roles_jeu(noms):
    """noms courts des membres -> ({indice: (rôle, côté)}, {clé: indice du membre qui PILOTE ce rôle})"""
    items = _corriger({str(i): role_de(n) for i, n in enumerate(noms)})
    roles = {int(i): v for i, v in items.items()}
    pilote = {}
    for i in sorted(roles):
        r, c = roles[i]
        if r and not (r in LATERAUX and c is None) and r != "ctrl_haut":
            pilote.setdefault(_cle(r, c), i)
    for i in sorted(roles):  # « UpperControl » (le haut du corps de Link) pilote la colonne
        if roles[i][0] == "ctrl_haut":
            pilote[("spine", None)] = i
    return roles, pilote


# ====================================================================================== pose du modèle importé
def poser_source(arm, J_jeu):
    """Met le squelette importé dans la pose du modèle du jeu (bras le long du corps...) : les membres
    du jeu sont dessinés dans cette pose, il faut que le modèle y soit aussi."""
    _, primaires = roles_os(arm)
    J_src = _positions_repos(arm, primaires)
    MW = arm.matrix_world
    Rw = _rot_monde(MW)
    cibles = {}
    for cle, b in primaires.items():
        if cle[0] not in PILOTABLES:
            continue
        ds, dj = direction(cle, J_src), direction(cle, J_jeu)
        if ds is None or dj is None:
            continue
        S = ds.rotation_difference(dj).to_matrix()
        cibles[b.name] = S @ _rot_monde(MW @ b.matrix_local)
    pose = {}

    def parcourir(b):
        rest = b.matrix_local.to_3x3()
        if b.parent:
            rel, Rp = b.parent.matrix_local.to_3x3().inverted() @ rest, pose[b.parent.name]
        else:
            rel, Rp = rest, Matrix.Identity(3)
        voulu = Rw.inverted() @ cibles[b.name] if b.name in cibles else Rp @ rel
        pose[b.name] = voulu
        pb = arm.pose.bones[b.name]
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (rel.inverted() @ Rp.inverted() @ voulu).to_quaternion()
        for e in b.children:
            parcourir(e)
    for b in arm.data.bones:
        if not b.parent:
            parcourir(b)
    bpy.context.view_layer.update()


def _repos_complet(arm):
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)


# ====================================================================================== matériaux
def _vers_srgb(c):
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055


def _chercher_image(sock, prof=0):
    for l in sock.links:
        n = l.from_node
        if n.type == "TEX_IMAGE" and n.image:
            return n.image
        if prof < 5:
            for e in n.inputs:
                r = _chercher_image(e, prof + 1)
                if r:
                    return r
    return None


def image_du_materiau(mat):
    """-> (image Blender ou None, couleur RGBA linéaire)"""
    couleur = (0.8, 0.8, 0.8, 1.0)
    if mat is None:
        return None, couleur
    if mat.use_nodes and mat.node_tree:
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is not None:
            ent = bsdf.inputs["Base Color"]
            couleur = tuple(ent.default_value)
            img = _chercher_image(ent)
            if img:
                return img, couleur
        else:
            n = next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
            if n:
                return n.image, couleur
    else:
        couleur = tuple(mat.diffuse_color)
    return None, couleur


def _enregistrer_image(img, chemin, max_cote=128):
    """copie PNG de l'image (réduite : le jeu la réduira de toute façon à 64x64 max)"""
    c = img.copy()
    try:
        w, h = c.size
        if w > max_cote or h > max_cote:
            k = max_cote / max(w, h)
            c.scale(max(1, int(w * k)), max(1, int(h * k)))
        c.filepath_raw = chemin
        c.file_format = "PNG"
        c.save()
    finally:
        bpy.data.images.remove(c)


def _image_unie(couleur, chemin):
    im = bpy.data.images.new("tmp_couleur", 8, 8, alpha=True)
    try:
        r, g, b, a = couleur
        im.pixels = [_vers_srgb(r), _vers_srgb(g), _vers_srgb(b), a] * 64
        im.filepath_raw = chemin
        im.file_format = "PNG"
        im.save()
    finally:
        bpy.data.images.remove(im)


def materiau_jeu(nom, chemin_png):
    mat = bpy.data.materials.new(nom)
    mat.use_nodes = True
    mat["soh_tex"] = ""
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(chemin_png)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def preparer_materiaux(me, dossier):
    """chaque matériau du modèle importé -> matériau « jeu » avec une image sur le disque"""
    os.makedirs(dossier, exist_ok=True)
    anciens = list(me.materials) or [None]
    nouveaux = []
    for i, mat in enumerate(anciens):
        img, col = image_du_materiau(mat)
        base = re.sub(r"[^A-Za-z0-9_]+", "_", (mat.name if mat else "matiere"))[:30]
        if img is not None:
            chemin = os.path.join(dossier, f"{i:02d}_{base}.png")
            try:
                _enregistrer_image(img, chemin)
            except Exception:
                img = None
        if img is None:
            code = "".join(f"{int(round(_vers_srgb(c) * 255)):02x}" for c in col[:3])
            chemin = os.path.join(dossier, f"couleur_{code}.png")
            _image_unie(col, chemin)
        nouveaux.append(materiau_jeu(f"Import_{i:02d}_{base}", chemin))
    idx = [p.material_index for p in me.polygons]  # (vider les matériaux remet tout à 0)
    me.materials.clear()
    for m in nouveaux:
        me.materials.append(m)
    for p, i in zip(me.polygons, idx):
        p.material_index = min(i, len(nouveaux) - 1)


# ====================================================================================== modèle du jeu ouvert
def objets_membres():
    return {o.name: o for o in bpy.data.objects if o.type == "MESH" and "soh_matrice" in o}


def _json_modele():
    import json
    f = bpy.context.scene.get("soh_json")
    if not f or not os.path.exists(f):
        raise ErreurImport("Ce fichier Blender n'a pas été ouvert par SohModder (onglet Modèles 3D).")
    return json.load(open(f)), f


def _sauver_originaux(objets):
    """garde les maillages d'origine (pour pouvoir recommencer ou annuler)"""
    sc = bpy.context.scene
    for ob in objets.values():
        if "soh_mesh_orig" not in ob:
            me = ob.data
            me.use_fake_user = True
            ob["soh_mesh_orig"] = "orig_" + ob.name
            ob["soh_nb_orig"] = list(ob.get("soh_nb", [len(me.vertices), len(me.polygons)]))
            me.name = "orig_" + ob.name
    if "soh_bbox_orig" not in sc:
        pts = []
        tris = 0
        for ob in objets.values():
            me = bpy.data.meshes[ob["soh_mesh_orig"]]
            tris += len(me.polygons)
            pts += [ob.matrix_world @ v.co for v in me.vertices]
        if not pts:
            raise ErreurImport("Le modèle d'origine est vide.")
        sc["soh_bbox_orig"] = [min(p[k] for p in pts) for k in range(3)] + [max(p[k] for p in pts) for k in range(3)]
        sc["soh_tris_orig"] = tris


def annuler_import():
    """remet les morceaux d'origine"""
    n = 0
    for ob in objets_membres().values():
        nom = ob.get("soh_mesh_orig")
        if nom and nom in bpy.data.meshes:
            ob.data = bpy.data.meshes[nom]
            ob["soh_nb"] = list(ob.get("soh_nb_orig", [len(ob.data.vertices), len(ob.data.polygons)]))
            n += 1
    _supprimer_objets([o for o in bpy.data.objects if o.name.startswith(NOM_IMPORT)])
    return n


def _membres_jeu():
    """-> liste [{nom, parent, M (matrice monde Blender)}] ou []"""
    modele, _ = _json_modele()
    out = []
    for m in modele.get("membres") or []:
        out.append({"nom": m["nom"], "parent": m["parent"], "M": _mb(m["matrice"])})
    return out


# ---------------------------------------------------------------------------------------------- table os -> membre
_ITEMS = [("AUCUN", "(le plus proche)", "")]


def _items_membres(self, context):
    global _ITEMS
    noms = sorted(o.name for o in bpy.data.objects if o.type == "MESH" and "soh_matrice" in o)
    _ITEMS = [("AUCUN", "(le plus proche)", "")] + [(n, n.replace("Limb", ""), "") for n in noms]
    return _ITEMS


class SOH_PG_corr(bpy.types.PropertyGroup):
    source: bpy.props.StringProperty()
    membre: bpy.props.EnumProperty(items=_items_membres, name="Membre")


def table_defaut(os_roles, tous_noms, noms_obj):
    """{nom d'os: nom de membre ou ""}.  os_roles : {nom d'os: clé}"""
    items = _corriger({n: role_de(n) for n in tous_noms})
    cible = {}
    for n, (r, c) in items.items():
        if n in noms_obj and r and not (r in LATERAUX and c is None):
            cible.setdefault(_cle(r, c), n)
    t = {}
    for os_nom, (r, c) in os_roles.items():
        choix = ""
        for rr in PREFERE.get(r, []) + [r] + REPLI.get(r, []):
            if _cle(rr, c) in cible:
                choix = cible[_cle(rr, c)]
                break
        t[os_nom] = choix
    return t


# ====================================================================================== répartition des faces
def _segments(membres, objets):
    """segment (origine -> fin) de chaque membre, en coordonnées Blender"""
    P = [m["M"].translation.copy() for m in membres]
    enfants = {}
    for i, m in enumerate(membres):
        enfants.setdefault(m["parent"], []).append(i)

    def taille(i):
        return 1 + sum(taille(k) for k in enfants.get(i, []))
    seg = {}
    for i, m in enumerate(membres):
        a = P[i]
        ch = enfants.get(i, [])
        b = None
        if ch:
            b = P[max(ch, key=taille)]
        if b is None or (b - a).length < 1e-6:
            p = m["parent"]
            if p >= 0 and (a - P[p]).length > 1e-6:
                b = a + (a - P[p]) * 0.5
            elif p >= 0:
                fr = [P[k] for k in enfants.get(p, []) if k != i]
                b = sum(fr, Vector()) / len(fr) if fr else a
            else:
                b = a
        seg[m["nom"]] = (a, b)
    return seg


def _dist_segment(p, a, b):
    ab = b - a
    n = ab.length_squared
    t = 0.0 if n < 1e-12 else max(0.0, min(1.0, (p - a).dot(ab) / n))
    return (p - (a + ab * t)).length


def repartir(garder=False):
    """range chaque face du modèle importé dans le membre du jeu qui doit la porter"""
    sc = bpy.context.scene
    imp = bpy.data.objects.get(NOM_IMPORT)
    if imp is None:
        raise ErreurImport("Importe d'abord un modèle.")
    objets = objets_membres()
    me = imp.data
    membres = _membres_jeu()
    noms_obj = set(objets)
    table = {c.source: ("" if c.membre == "AUCUN" else c.membre) for c in sc.soh_corr}
    seg = _segments(membres, objets) if membres else {}
    groupes = {vg.index: table.get(vg.name, "") for vg in imp.vertex_groups}
    parent_de = {m["nom"]: (membres[m["parent"]]["nom"] if m["parent"] >= 0 else None) for m in membres}

    def avec_objet(nom):
        while nom is not None and nom not in noms_obj:
            nom = parent_de.get(nom)
        return nom
    pv = []
    for v in me.vertices:
        d = {}
        for g in v.groups:
            m = groupes.get(g.group)
            if m and g.weight > 0:
                d[m] = d.get(m, 0.0) + g.weight
        pv.append(d)
    unique = next(iter(objets)) if len(objets) == 1 else None
    par_membre = {n: [] for n in objets}
    nb_poids = nb_proche = 0
    for p in me.polygons:
        if unique:
            par_membre[unique].append(p)
            continue
        tot = {}
        for vi in p.vertices:
            for m, w in pv[vi].items():
                tot[m] = tot.get(m, 0.0) + w
        choix = max(tot, key=tot.get) if tot else None
        if choix:
            nb_poids += 1
        else:
            c = Vector((0, 0, 0))
            for vi in p.vertices:
                c += me.vertices[vi].co
            c /= len(p.vertices)
            if seg:
                choix = min((n for n in seg if n in noms_obj), key=lambda n: _dist_segment(c, *seg[n]), default=None)
            nb_proche += 1
            if choix is None:
                choix = min(objets.values(), key=lambda o: (o.matrix_world.translation - c).length).name
        choix = avec_objet(choix) or next(iter(objets))
        par_membre[choix].append(p)
    # normales lissées calculées sur tout le modèle (pas de couture visible entre membres)
    try:
        cnorm = [n.vector.copy() for n in me.corner_normals]
    except Exception:
        cnorm = None
    uv = me.uv_layers.active
    for nom, ob in objets.items():
        polys = par_membre[nom]
        if garder and not polys:
            continue
        orig = bpy.data.meshes[ob["soh_mesh_orig"]]
        inv = ob.matrix_world.inverted()
        rot = inv.to_3x3()
        index, verts, faces, uvs, nrm, mats = {}, [], [], [], [], []
        for p in polys:
            f = []
            for vi in p.vertices:
                if vi not in index:
                    index[vi] = len(verts)
                    verts.append(inv @ me.vertices[vi].co)
                f.append(index[vi])
            faces.append(f)
            mats.append(p.material_index)
            for li in p.loop_indices:
                uvs.append(tuple(uv.data[li].uv) if uv else (0.0, 0.0))
                nrm.append((rot @ cnorm[li]).normalized() if cnorm else Vector((0, 0, 1)))
        nm = bpy.data.meshes.new(nom)
        nm.from_pydata(verts, [], faces)
        nm.update()
        for m in me.materials:
            nm.materials.append(m)
        for pp, mi in zip(nm.polygons, mats):
            pp.material_index = mi
        nuv = nm.uv_layers.new(name="UV")
        for li, u in enumerate(uvs):
            nuv.data[li].uv = u
        try:
            nm.shade_smooth()
        except Exception:
            pass
        if cnorm and nrm:
            try:
                nm.normals_split_custom_set(nrm)
            except Exception:
                pass
        if garder:
            nm = _fusionner(ob, orig, nm)
        ob.data = nm
        ob["soh_nb"] = [-1, -1]  # « la géométrie a changé » (même si les nombres sont identiques)
    sc["soh_repartition"] = [nb_poids, nb_proche]
    return nb_poids, nb_proche, {n: len(p) for n, p in par_membre.items()}


def _fusionner(ob, orig, nouveau):
    """mode « garder le modèle d'origine » : l'ancien maillage + les nouvelles faces"""
    a = bpy.data.objects.new("tmp_a", orig.copy())
    b = bpy.data.objects.new("tmp_b", nouveau)
    for o in (a, b):
        o.matrix_world = ob.matrix_world
        bpy.context.scene.collection.objects.link(o)
    n0 = len(a.data.vertices)
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    a.select_set(True)
    b.select_set(True)
    bpy.context.view_layer.objects.active = a
    bpy.ops.object.join()
    me = a.data
    me.name = ob.name
    at = me.attributes.get("soh_ref")
    if at is not None:
        for i in range(n0, len(me.vertices)):
            at.data[i].value = -1  # sommets neufs : pas d'équivalent dans le jeu
    bpy.data.objects.remove(a, do_unlink=True)
    return me


# ====================================================================================== importer un modèle
def importer_modele(chemin, tourner=0, budget=0, garder=False, taille=1.0):
    """Remplace le modèle du jeu ouvert par le modèle du fichier. -> texte pour l'utilisateur"""
    import numpy as np
    sc = bpy.context.scene
    modele, fj = _json_modele()
    objets = objets_membres()
    if not objets:
        raise ErreurImport("Aucun morceau du jeu à remplacer dans ce fichier.")
    _sauver_originaux(objets)
    _supprimer_objets([o for o in bpy.data.objects if o.name.startswith(NOM_IMPORT)])
    bbox = list(sc["soh_bbox_orig"])
    tris_orig = int(sc.get("soh_tris_orig", 600))
    membres = _membres_jeu()
    squelette = len(objets) > 1 or bool(membres)

    nouveaux = importer_fichier(chemin)
    arms = [o for o in nouveaux if o.type == "ARMATURE"]
    # (on ignore les formes d'os de glTF et tout ce qui est caché)
    formes = {pb.custom_shape for o in arms for pb in o.pose.bones if pb.custom_shape}
    meshes = [o for o in nouveaux if o.type == "MESH" and len(o.data.polygons) > 0 and o not in formes
              and o.visible_get()]
    if not meshes:
        _supprimer_objets(nouveaux)
        raise ErreurImport("Ce fichier ne contient pas de modèle 3D (seulement un squelette ou une animation ?).")
    if tourner:
        R = Matrix.Rotation(math.radians(tourner), 4, "Z")
        for o in nouveaux:
            if o.parent is None:
                o.matrix_world = R @ o.matrix_world
        bpy.context.view_layer.update()

    # ---- squelette source : repos, puis pose du jeu
    arm = None
    for m in meshes:
        for md in m.modifiers:
            if md.type == "ARMATURE" and md.object:
                arm = md.object
    if arm is None and arms:
        arm = arms[0]
    pose_appliquee = False
    table = {}
    if arm is not None:
        os_roles, _ = roles_os(arm)
        if membres:
            table = table_defaut(os_roles, [m["nom"] for m in membres], set(objets))
        if arm.animation_data:
            arm.animation_data_clear()
        arm.data.pose_position = "POSE"
        _repos_complet(arm)
        bpy.context.view_layer.update()
        if membres:
            roles, pilote = roles_jeu([m["nom"] for m in membres])
            J_jeu = {cle: membres[i]["M"].translation.copy() for cle, i in pilote.items()}
            try:
                poser_source(arm, J_jeu)
                pose_appliquee = True
            except Exception as e:
                print("[SohModder] pose de référence impossible :", e)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()

    # ---- maillage unique, en coordonnées monde
    copies = []
    for o in meshes:
        ev = o.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
        me.transform(o.matrix_world)
        if o.matrix_world.determinant() < 0:
            me.flip_normals()
        c = bpy.data.objects.new(NOM_IMPORT, me)
        bpy.context.scene.collection.objects.link(c)
        for vg in o.vertex_groups:
            c.vertex_groups.new(name=vg.name)
        copies.append(c)
    _supprimer_objets(nouveaux)
    if len(copies) > 1:
        _actif(copies[0])
        for c in copies:
            c.select_set(True)
        bpy.ops.object.join()
    imp = copies[0]
    imp.name = NOM_IMPORT
    me = imp.data
    # triangulation, sommets seuls en moins
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(me)
    bm.free()
    if not me.uv_layers:
        me.uv_layers.new(name="UV")

    # ---- taille et place
    co = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    mn, mx = co.min(axis=0), co.max(axis=0)
    o_mn, o_mx = np.array(bbox[:3]), np.array(bbox[3:])
    if squelette:
        k = (o_mx[2] - o_mn[2]) / max(mx[2] - mn[2], 1e-9)
        cible_c = np.array([(o_mn[0] + o_mx[0]) / 2, (o_mn[1] + o_mx[1]) / 2, o_mn[2]])
        src_c = np.array([(mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, mn[2]])
    else:
        # un objet (épée...) : la plus grande dimension se met sur la plus grande dimension de l'original
        a_n, a_o = int(np.argmax(mx - mn)), int(np.argmax(o_mx - o_mn))
        if a_n != a_o:
            axe = ({0, 1, 2} - {a_n, a_o}).pop()
            ang = math.pi / 2 if (a_n, a_o) in ((0, 1), (1, 2), (2, 0)) else -math.pi / 2
            R = Matrix.Rotation(ang, 3, "XYZ"[axe]).to_4x4()
            me.transform(R)
            me.vertices.foreach_get("co", co.reshape(-1))
            co = co.reshape(-1, 3)
            mn, mx = co.min(axis=0), co.max(axis=0)
        k = (o_mx - o_mn).max() / max((mx - mn).max(), 1e-9)
        cible_c, src_c = (o_mn + o_mx) / 2, (mn + mx) / 2
    k *= float(taille)
    T = Matrix.Translation(Vector(cible_c.tolist())) @ Matrix.Scale(k, 4) @ Matrix.Translation(Vector((-src_c).tolist()))
    me.transform(T)
    # ---- moins de triangles
    n = len(me.polygons)
    if not budget:
        budget = int(min(3000, max(200, round(1.5 * tris_orig))))
    if n > budget:
        _actif(imp)
        md = imp.modifiers.new("Reduire", "DECIMATE")
        md.decimate_type = "COLLAPSE"
        md.ratio = max(0.01, budget / n)
        md.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=md.name)
        me = imp.data
    try:
        me.shade_smooth()
    except Exception:
        pass
    preparer_materiaux(me, os.path.join(os.path.dirname(fj), "import_textures"))
    imp.hide_select = True
    imp.hide_set(True)

    # ---- table os -> membres, puis répartition
    sc.soh_corr.clear()
    for nom, mb in sorted(table.items()):
        it = sc.soh_corr.add()
        it.name, it.source = nom, nom
        it.membre = mb or "AUCUN"
    nb_poids, nb_proche, nb_faces = repartir(garder)
    return resume_import(n, len(me.polygons), pose_appliquee, nb_poids, nb_proche, nb_faces)


def resume_import(avant, apres, pose, nb_poids, nb_proche, nb_faces):
    t = f"Modèle importé : {avant} -> {apres} triangles."
    if nb_poids:
        t += f" {nb_poids} faces rangées grâce aux os"
        t += " (pose du jeu appliquée)." if pose else "."
    if nb_proche:
        t += f" {nb_proche} faces rangées dans le membre le plus proche."
    return t + " Ctrl+S pour envoyer au mod."


# ====================================================================================== boutons Blender (modèle)
class SOH_OT_importer_modele(bpy.types.Operator):
    bl_idname = "soh.importer_modele"
    bl_label = "📥 Importer un modèle (FBX/OBJ/GLB)…"
    bl_description = "Remplace le modèle du jeu par un modèle tout fait (Mixamo, Sketchfab...)"

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.fbx;*.obj;*.glb;*.gltf;*.dae", options={"HIDDEN"})
    tourner: bpy.props.EnumProperty(name="Tourner de", default="0", items=[
        ("0", "0 (rien)", ""), ("90", "90°", ""), ("180", "180° (il est à l'envers)", ""), ("270", "270°", "")])
    budget: bpy.props.IntProperty(name="Triangles max (0 = automatique)", default=0, min=0, max=3000)
    garder: bpy.props.BoolProperty(name="Garder le modèle d'origine (n'enlève rien)", default=False)
    taille: bpy.props.FloatProperty(name="Taille ×", default=1.0, min=0.1, max=10.0)

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            msg = importer_modele(self.filepath, int(self.tourner), self.budget, self.garder, self.taille)
            context.scene["soh_garder"] = bool(self.garder)
        except ErreurImport as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class SOH_OT_repartir_modele(bpy.types.Operator):
    bl_idname = "soh.repartir_modele"
    bl_label = "Ranger de nouveau les faces"
    bl_description = "Refait la répartition du modèle importé sur les membres, avec la table ci-dessus"

    def execute(self, context):
        try:
            a, b, _ = repartir(bool(context.scene.get("soh_garder")))
        except ErreurImport as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, f"{a} faces rangées grâce aux os, {b} dans le membre le plus proche.")
        return {"FINISHED"}


class SOH_OT_annuler_import(bpy.types.Operator):
    bl_idname = "soh.annuler_import"
    bl_label = "Remettre le modèle d'origine"
    bl_description = "Annule l'import : les morceaux d'origine du jeu reviennent"

    def execute(self, context):
        n = annuler_import()
        context.scene.soh_corr.clear()
        self.report({"INFO"}, f"{n} morceaux d'origine remis.")
        return {"FINISHED"}


class SOH_UL_corr(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.label(text=item.source.split(":")[-1])
        row.prop(item, "membre", text="")


def dessiner_import_modele(l, context):
    """bloc « importer un modèle » du panneau SohModder"""
    if not objets_membres():
        return
    b = l.box()
    b.label(text="Modèle tout fait", icon="IMPORT")
    b.operator("soh.importer_modele")
    for t in ("Textures réduites à 64x64 max (N64).", "Les jointures deviennent rigides :",
              "chaque morceau suit UN seul membre."):
        b.label(text=t)
    sc = context.scene
    if len(sc.soh_corr):
        b.label(text="Os du modèle -> membre du jeu :")
        b.template_list("SOH_UL_corr", "", sc, "soh_corr", sc, "soh_corr_idx", rows=8)
        b.operator("soh.repartir_modele", icon="FILE_REFRESH")
    if any("soh_mesh_orig" in o for o in objets_membres().values()):
        b.operator("soh.annuler_import", icon="LOOP_BACK")


def enregistrer_modele():
    for c in (SOH_PG_corr, SOH_OT_importer_modele, SOH_OT_repartir_modele, SOH_OT_annuler_import, SOH_UL_corr):
        try:
            bpy.utils.register_class(c)
        except ValueError:
            pass
    bpy.types.Scene.soh_corr = bpy.props.CollectionProperty(type=SOH_PG_corr)
    bpy.types.Scene.soh_corr_idx = bpy.props.IntProperty()


def importer_au_demarrage(args):
    """arguments après « -- » : --importer fichier [tourner=90] [budget=900] [garder=1] [taille=1.2]"""
    if "--importer" not in args:
        return None
    i = args.index("--importer")
    chemin = args[i + 1]
    opt = dict(a.split("=", 1) for a in args[i + 2:] if "=" in a)
    try:
        msg = importer_modele(chemin, int(opt.get("tourner", 0)), int(opt.get("budget", 0)),
                              opt.get("garder", "0") == "1", float(opt.get("taille", 1)))
        bpy.context.scene["soh_garder"] = opt.get("garder", "0") == "1"
    except ErreurImport as e:
        msg = f"IMPORT IMPOSSIBLE : {e}"
    print("[SohModder]", msg)
    bpy.context.scene["soh_message"] = msg
    return msg


# ====================================================================================== animation importée
def _euler_s16(a):
    v = int(round(a / math.pi * 32768)) & 0xFFFF
    return v - 0x10000 if v >= 0x8000 else v


def retarget(chemin, arm, membres, noms, repos, sur_place=True, fps_source=0):
    """Recopie l'animation du fichier sur le squelette du jeu (arm) : méthode « pose de référence ».
    -> (images [[pos], [rot]...] à 20 images/s, message)"""
    sc = bpy.context.scene
    n_m = len(membres)
    sc.frame_set(sc.frame_start)
    bpy.context.view_layer.update()
    MW = arm.matrix_world
    Rw = _rot_monde(MW)
    Wref, Pos, rot0 = [], [], []
    for nom in noms:
        pb = arm.pose.bones[nom]
        Wref.append(_rot_monde(MW @ pb.matrix))
        Pos.append(MW @ pb.head)
        rot0.append(Euler(tuple(pb.rotation_euler), "XYZ"))
    loc0 = Vector(arm.pose.bones[noms[0]].location)

    fps_avant = sc.render.fps / sc.render.fps_base
    nouveaux = importer_fichier(chemin)
    fps_apres = sc.render.fps / sc.render.fps_base
    srcs = [o for o in nouveaux if o.type == "ARMATURE"]
    if not srcs:
        _supprimer_objets(nouveaux)
        raise ErreurImport("Ce fichier ne contient pas de squelette animé.")
    src = max(srcs, key=lambda o: len(o.data.bones))
    _supprimer_objets([o for o in nouveaux if o.type != "ARMATURE"])
    ad = src.animation_data
    act = ad.action if ad else None
    if act is None and ad and ad.nla_tracks:
        for t in ad.nla_tracks:
            for st in t.strips:
                if act is None:
                    act = st.action
        ad.action = act
    if act is None:
        _supprimer_objets(nouveaux)
        raise ErreurImport("Ce fichier ne contient pas d'animation (pas d'images clés sur le squelette).")
    # vitesse du fichier : l'importateur la met dans la scène ; sinon (FBX) on suppose 30 images/s comme Mixamo
    fps = fps_source or fps_apres
    f0, f1 = act.frame_range
    duree = max(0.0, (f1 - f0) / fps)

    roles, pilote = roles_jeu([m["nom"] for m in membres])
    os_roles, prim = roles_os(src)
    J_jeu = {cle: Pos[i] for cle, i in pilote.items()}
    h_jeu = max(J_jeu[("hips", None)].z if ("hips", None) in J_jeu else Pos[0].z, 1e-6)  # hauteur des hanches du jeu
    J_src = _positions_repos(src, prim)
    MWs = src.matrix_world
    pil = {}  # indice de membre -> (os source, C_i, inverse du repos source)
    for cle, i in pilote.items():
        if cle[0] not in PILOTABLES or cle not in prim:
            continue
        ds, dj = direction(cle, J_src), direction(cle, J_jeu)
        if ds is None or dj is None:
            continue
        S = dj.rotation_difference(ds).to_matrix()
        b = prim[cle]
        pil[i] = (b.name, S @ Wref[i], _rot_monde(MWs @ b.matrix_local).inverted())
    if not pil:
        _supprimer_objets(nouveaux)
        raise ErreurImport("Je ne reconnais pas les os de ce squelette (hanches, bras, jambes...). "
                           "Les animations Mixamo marchent.")
    hips = prim.get(("hips", None))
    sol = min(min((MWs @ b.head_local).z, (MWs @ b.tail_local).z) for b in src.data.bones)
    h_src = max((MWs @ hips.head_local).z - sol, 1e-6) if hips else 1.0
    hips_repos = MWs @ hips.head_local if hips else Vector()
    echelle = h_jeu / h_src
    Mi = MW.inverted().to_3x3()

    n = max(1, int(round(duree * 20)) + 1)
    images = []
    prec = list(rot0)
    for k in range(n):
        t = min(k / 20.0, duree)
        fr = f0 + t * fps
        fi = int(math.floor(fr))
        sc.frame_set(fi, subframe=fr - fi)
        bpy.context.view_layer.update()
        W = [None] * n_m
        img = [None]
        rots = []
        delta = Vector()
        if hips:
            delta = (MWs @ src.pose.bones[hips.name].matrix).translation - hips_repos
            if sur_place:
                delta.x = delta.y = 0.0
        loc = loc0 + Mi @ (delta * echelle)
        img[0] = [int(round(repos[0][a] + loc[a])) for a in range(3)]
        for i in range(n_m):
            p = membres[i]["parent"]
            Wp = W[p] if p >= 0 else Rw
            if i in pil:
                nom_os, C, inv_rep = pil[i]
                Wj = _rot_monde(MWs @ src.pose.bones[nom_os].matrix)
                W[i] = Wj @ inv_rep @ C
            else:
                W[i] = Wp @ rot0[i].to_matrix()
            e = (Wp.inverted() @ W[i]).to_euler("XYZ", prec[i])
            prec[i] = e
            img.append([_euler_s16(e.x), _euler_s16(e.y), _euler_s16(e.z)])
        images.append(img)
    _supprimer_objets(nouveaux)
    for a in list(bpy.data.actions):
        if a.users == 0:
            bpy.data.actions.remove(a)
    return images, (f"Animation importée : {duree:.1f} s, {n} images à 20 par seconde, "
                    f"{len(pil)} membres recopiés" + (" (sur place)." if sur_place else "."))
