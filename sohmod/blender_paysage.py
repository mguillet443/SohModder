"""PAYSAGES dans le créateur de lieux Blender : modèles de départ (prairie, lac, forêt, village, montagne) et outils
(terrain à collines, lac, rivière, montagne, falaise, bordure du monde, chemin, peinture du sol, éparpiller, lisser, poser au sol).

Importé par blender_lieu.py (qui enregistre les boutons et dessine la section « Paysage » du panneau). Ne PAS importer
blender_lieu ici (il est lancé comme script principal).

Tout se règle en MÈTRES dans Blender (1 m = 100 unités du jeu). Quelques repères :
  - un terrain = une grille de cases de 2 m (propriété soh_terrain) : les outils déplacent ses sommets ;
  - l'EAU = un objet plat dont le matériau s'appelle « eau » (exporté en boîte d'eau : Link nage). Une boîte d'eau est un
    RECTANGLE (la boîte englobante de l'objet) : un lac rond tient en un objet, une rivière est coupée en petits morceaux ;
  - un ACTEUR (arbre, buisson, villageois...) = une petite figurine avec les propriétés soh_acteur / soh_params : seule sa
    position est exportée, pas la figurine ;
  - la lumière est « cuite » dans les couleurs des sommets (calque « Couleur ») : sans ça, les collines seraient plates.
"""
import json
import math
import os
import random
import sys

import bpy
import bmesh
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lieux_regles as R  # noqa: E402
import paysage_modeles as PM  # noqa: E402

PAS_TERRAIN = 2.0        # taille d'une case de terrain (m)
PROFONDEUR_MIN = 1.5     # profondeur d'eau minimale pour nager (m) = 150 unités du jeu
NIVEAU_EAU = 0.3         # la surface de l'eau est 30 cm sous le bord de la rive
LUMIERE = Vector((-0.35, -0.45, 0.82)).normalized()
COULEURS_EXTRA = {"lave": (0.9, 0.25, 0.05), "glissant": (0.8, 0.5, 0.7), "sol": (0.6, 0.55, 0.45), "vide": (0.05, 0.05, 0.08)}


# ================================================================================ outils généraux
def config():
    f = bpy.context.scene.get("soh_lieu")
    return json.load(open(f)) if f and os.path.exists(f) else None


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * t


class Bruit:
    """bruit de valeurs lissé (pas besoin de Blender : même résultat partout, selon la graine)"""

    def __init__(self, graine=1, n=32):
        r = random.Random(int(graine) * 7919 + 13)
        self.n = n
        self.t = [[r.random() * 2 - 1 for _ in range(n)] for _ in range(n)]

    def val(self, x, y):
        xi, yi = math.floor(x), math.floor(y)
        fx, fy = x - xi, y - yi
        u, v = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        n, t = self.n, self.t
        a, b = t[yi % n][xi % n], t[yi % n][(xi + 1) % n]
        c, d = t[(yi + 1) % n][xi % n], t[(yi + 1) % n][(xi + 1) % n]
        return mix(mix(a, b, u), mix(c, d, u), v)

    def fbm(self, x, y, octaves=4, gain=0.5):
        s, amp, f, tot = 0.0, 1.0, 1.0, 0.0
        for _ in range(octaves):
            s += amp * self.val(x * f, y * f)
            tot += amp
            amp *= gain
            f *= 2.03
        return s / tot


def collection_cible(ob=None):
    """collection (= salle) où ranger les nouveaux objets : celle de `ob`, sinon la collection active"""
    sc = bpy.context.scene
    if ob is not None and ob.users_collection:
        return ob.users_collection[0]
    try:
        c = bpy.context.view_layer.active_layer_collection.collection
    except AttributeError:
        c = None
    cols = sorted((c2 for c2 in sc.collection.children if not c2.name.startswith("#")), key=lambda c2: c2.name)
    if c is None or c == sc.collection or c.name.startswith("#") or c.name.lower().startswith("collision"):
        return cols[0] if cols else sc.collection
    return c


def lier(ob, coll):
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    coll.objects.link(ob)


def normaliser(ob):
    """cuit la position/rotation/échelle de l'objet dans son maillage (les outils travaillent en coordonnées du monde)"""
    if ob.type != "MESH" or ob.parent is not None:
        return
    if ob.matrix_world != Matrix.Identity(4):
        ob.data.transform(ob.matrix_world)
        ob.matrix_world = Matrix.Identity(4)
        ob.data.update()


# ================================================================================ matériaux
def materiau(role):
    """matériau texturé (texture du jeu) dont le NOM donne le type de sol : herbe, terre, pierre, sable, eau, glace..."""
    m = bpy.data.materials.get(role)
    if m is not None:
        return m
    m = bpy.data.materials.new(role)
    m.use_nodes = True
    cfg = config() or {}
    chemin = (cfg.get("textures_paysage") or {}).get(role)
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    c = PM.COULEURS.get(role) or COULEURS_EXTRA.get(role) or (0.6, 0.6, 0.6)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*c, 1)
    m.diffuse_color = (*c, 1)
    if chemin and os.path.exists(chemin) and bsdf:
        tex = m.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(chemin, check_existing=True)
        tex.interpolation = "Linear"
        m.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return m


def index_materiau(ob, role):
    m = materiau(role)
    for i, s in enumerate(ob.material_slots):
        if s.material == m:
            return i
    ob.data.materials.append(m)
    return len(ob.data.materials) - 1


def cle_materiau(ob, f_index):
    mats = ob.material_slots
    if mats and f_index < len(mats) and mats[f_index].material:
        return R.cle_collision(mats[f_index].material.name, ob.get("soh_collision"))
    return "sol"


def _mat_figurine(nom, couleur):
    m = bpy.data.materials.get(nom)
    if m is None:
        m = bpy.data.materials.new(nom)
        m.diffuse_color = (*couleur, 1)
        m.use_nodes = True
        b = m.node_tree.nodes.get("Principled BSDF")
        if b:
            b.inputs["Base Color"].default_value = (*couleur, 1)
    return m


# ================================================================================ UV, couleurs, maillages
def uv_planaire(bm, tile):
    """texture « projetée » : dessus = vue du dessus, côtés = le long du mur (la texture ne s'étire pas)"""
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        if abs(n.z) > 0.7 or (n.x == 0 and n.y == 0):
            for l in f.loops:
                l[uv].uv = (l.vert.co.x / tile, l.vert.co.y / tile)
        else:
            h = Vector((n.x, n.y, 0)).normalized()
            tx, ty = -h.y, h.x
            for l in f.loops:
                l[uv].uv = ((l.vert.co.x * tx + l.vert.co.y * ty) / tile, l.vert.co.z / tile)


def colorier_bm(bm, lisse=True):
    """lumière cuite dans le calque de couleurs « Couleur » (le jeu n'a pas de lumière sur ces décors).
    lisse = dégradés (terrain) ; sinon chaque face a sa teinte (rochers, maisons)"""
    bm.normal_update()
    lay = bm.loops.layers.color.get("Couleur") or bm.loops.layers.color.new("Couleur")
    for f in bm.faces:
        for l in f.loops:
            n = l.vert.normal if lisse else f.normal
            k = 0.6 + 0.4 * min(1.0, max(0.0, n.dot(LUMIERE) / 0.9))   # sol plat = 0.93, face au soleil = 1, à l'ombre = 0.6
            l[lay] = (k, k, k, 1.0)


def colorier(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    colorier_bm(bm, True)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def recolorier_tout():
    for ob in bpy.context.scene.objects:
        if ob.type == "MESH" and ob.get("soh_terrain"):
            colorier(ob)


def nouvel_objet(nom, bm, coll, roles, tile=4.0, uv=True, ombre=True, lisse=False):
    """bmesh -> objet de la collection `coll` ; roles = liste des matériaux (index = material_index des faces)"""
    bm.normal_update()
    if uv:
        uv_planaire(bm, tile)
    if ombre:
        colorier_bm(bm, lisse)
    me = bpy.data.meshes.new(nom)
    bm.to_mesh(me)
    bm.free()
    for r in roles:
        me.materials.append(materiau(r))
    ob = bpy.data.objects.new(nom, me)
    coll.objects.link(ob)
    return ob


def grille_quad(bm, p00, p10, p01, p11, nu, nv, mat=0):
    """un quadrilatère découpé en nu × nv cases (sommets soudés plus tard avec remove_doubles)"""
    p00, p10, p01, p11 = (Vector(p) for p in (p00, p10, p01, p11))
    vs = []
    for j in range(nv + 1):
        row = []
        for i in range(nu + 1):
            a, b = i / nu, j / nv
            p = (p00 * (1 - a) + p10 * a) * (1 - b) + (p01 * (1 - a) + p11 * a) * b
            row.append(bm.verts.new(p))
        vs.append(row)
    for j in range(nv):
        for i in range(nu):
            f = bm.faces.new((vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]))
            f.material_index = mat


def orienter_solide(bm, dehors=True):
    """oriente les faces vers l'extérieur d'une forme fermée (ou convexe)"""
    if not bm.verts:
        return
    c = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
    bm.normal_update()
    for f in bm.faces:
        if (f.calc_center_median() - c).dot(f.normal) < 0:
            f.normal_flip()
    bm.normal_update()


def boite(bm, centre, taille, mat=0, nu=1, sans_dessous=True, angle=0.0):
    """boîte (x, y, z du CENTRE de sa face du dessous) ; taille = (largeur x, profondeur y, hauteur z)"""
    cx, cy, cz = centre
    sx, sy, sz = taille
    ca, sa = math.cos(angle), math.sin(angle)

    def P(dx, dy, z):
        return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca, cz + z)

    hx, hy = sx / 2, sy / 2
    n0 = len(bm.faces)
    nx = max(1, int(round(sx / nu))) if nu > 1 else 1
    ny = max(1, int(round(sy / nu))) if nu > 1 else 1
    nz = max(1, int(round(sz / nu))) if nu > 1 else 1
    grille_quad(bm, P(-hx, -hy, 0), P(hx, -hy, 0), P(-hx, -hy, sz), P(hx, -hy, sz), nx, nz, mat)
    grille_quad(bm, P(hx, -hy, 0), P(hx, hy, 0), P(hx, -hy, sz), P(hx, hy, sz), ny, nz, mat)
    grille_quad(bm, P(hx, hy, 0), P(-hx, hy, 0), P(hx, hy, sz), P(-hx, hy, sz), nx, nz, mat)
    grille_quad(bm, P(-hx, hy, 0), P(-hx, -hy, 0), P(-hx, hy, sz), P(-hx, -hy, sz), ny, nz, mat)
    grille_quad(bm, P(-hx, -hy, sz), P(hx, -hy, sz), P(-hx, hy, sz), P(hx, hy, sz), nx, ny, mat)
    if not sans_dessous:
        grille_quad(bm, P(-hx, hy, 0), P(hx, hy, 0), P(-hx, -hy, 0), P(hx, -hy, 0), nx, ny, mat)
    return bm.faces[n0:]


# ================================================================================ le sol : hauteurs et rayons
class Sol:
    """rayons verticaux sur les objets « terrain » (ou, à défaut, sur tous les maillages visibles non sélectionnés)"""

    def __init__(self, objets=None):
        sc = bpy.context.scene
        if objets is None:
            objets = [o for o in sc.objects if o.type == "MESH" and o.get("soh_terrain") and not o.hide_get()]
            if not objets:
                objets = [o for o in sc.objects if o.type == "MESH" and not o.hide_get() and not _est_decor_special(o)]
        verts, tris, self.cles = [], [], []
        for ob in objets:
            me = ob.data
            me.calc_loop_triangles()
            base = len(verts)
            verts += [ob.matrix_world @ v.co for v in me.vertices]
            for t in me.loop_triangles:
                tris.append(tuple(base + i for i in t.vertices))
                self.cles.append(cle_materiau(ob, me.polygons[t.polygon_index].material_index))
        self.zmax = max((v.z for v in verts), default=0.0)
        self.tree = BVHTree.FromPolygons(verts, tris) if tris else None

    def toucher(self, x, y):
        if self.tree is None:
            return None
        loc, nor, idx, _ = self.tree.ray_cast(Vector((x, y, self.zmax + 50)), Vector((0, 0, -1)))
        if loc is None:
            return None
        return loc.z, nor, self.cles[idx]

    def hauteur(self, x, y, defaut=0.0):
        r = self.toucher(x, y)
        return r[0] if r else defaut

    def rayon(self, origine, direction):
        """lancer de rayon quelconque (clic de souris) -> (point touché, normale, type de sol) ou None"""
        if self.tree is None:
            return None
        loc, nor, idx, _ = self.tree.ray_cast(Vector(origine), Vector(direction).normalized())
        if loc is None:
            return None
        return loc, nor, self.cles[idx]


def _est_decor_special(ob):
    return any(ob.get(k) is not None for k in ("soh_acteur", "soh_depart", "soh_passage", "soh_sortie")) or \
        any(m.material and R.cle_collision(m.material.name) in ("eau", "invisible", "sans_collision") for m in ob.material_slots)


def boites_eau():
    """-> [(xmin, xmax, ymin, ymax, z de la surface)] des objets d'eau (comme l'export du lieu)"""
    out = []
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH" or ob.hide_get():
            continue
        if any(m.material and R.cle_collision(m.material.name) == "eau" for m in ob.material_slots):
            pts = [ob.matrix_world @ v.co for v in ob.data.vertices]
            if pts:
                out.append((min(p.x for p in pts), max(p.x for p in pts), min(p.y for p in pts), max(p.y for p in pts),
                            max(p.z for p in pts)))
    return out


def cible_terrain(creer=True, taille=72.0):
    """terrain à modifier : l'objet actif, sinon un objet sélectionné, sinon le terrain du lieu ; un neuf et plat à défaut"""
    ctx = bpy.context
    cand = []
    if ctx.active_object is not None and ctx.active_object.type == "MESH":
        cand.append(ctx.active_object)
    cand += [o for o in ctx.selected_objects if o.type == "MESH" and o not in cand]
    for o in cand:
        if o.get("soh_terrain") or o.name == "Sol":
            return preparer_terrain(o)
    for o in ctx.scene.objects:
        if o.type == "MESH" and o.get("soh_terrain"):
            return preparer_terrain(o)
    o = ctx.scene.objects.get("Sol")
    if o is not None and o.type == "MESH":
        return preparer_terrain(o)
    return terrain_plat(taille) if creer else None


def preparer_terrain(ob):
    """s'assure que l'objet est un terrain utilisable : position cuite, cases d'environ 2 m, couleurs, UV"""
    normaliser(ob)
    ob["soh_terrain"] = 1
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    longueur = sum(e.calc_length() for e in bm.edges) / max(1, len(bm.edges))
    if longueur > PAS_TERRAIN * 1.4:
        k = int(round(longueur / PAS_TERRAIN)) - 1
        bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=max(1, k), use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    if not ob.data.uv_layers or not ob.data.materials:
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        uv_planaire(bm, 5.0)
        bm.to_mesh(ob.data)
        bm.free()
        if not ob.data.materials:
            ob.data.materials.append(materiau("herbe"))
    colorier(ob)
    return ob


def terrain_plat(taille=72.0, coll=None, centre=(0, 0, 0)):
    return creer_terrain("Terrain", taille, int(round(taille / PAS_TERRAIN)), lambda x, y: 0.0, centre, coll)


def creer_terrain(nom, taille, cellules, hfun, centre=(0.0, 0.0, 0.0), coll=None, role="herbe", tile=5.0):
    """grille de cellules × cellules cases ; hfun(x, y) = hauteur (x et y comptés depuis le centre du terrain)"""
    coll = coll or collection_cible()
    cx, cy, cz = centre
    n = cellules
    pas = taille / n
    bm = bmesh.new()
    v = [[bm.verts.new((cx - taille / 2 + i * pas, cy - taille / 2 + j * pas,
                        cz + hfun(-taille / 2 + i * pas, -taille / 2 + j * pas))) for i in range(n + 1)] for j in range(n + 1)]
    for j in range(n):
        for i in range(n):
            bm.faces.new((v[j][i], v[j][i + 1], v[j + 1][i + 1], v[j + 1][i]))
    ob = nouvel_objet(nom, bm, coll, [role], tile, lisse=True)
    ob["soh_terrain"] = 1
    return ob


def sommets(ob):
    return [Vector(v.co) for v in ob.data.vertices]


def ecrire_z(ob, zs):
    for v, z in zip(ob.data.vertices, zs):
        v.co.z = z
    ob.data.update()


def en_bordure(ob):
    """indices des sommets du bord du terrain (arêtes qui n'ont qu'une face)"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    s = {v.index for e in bm.edges if len(e.link_faces) == 1 for v in e.verts}
    bm.free()
    return s


def finir_terrain(ob):
    ob.data.update()
    colorier(ob)


def pentes_auto(ob, seuil_deg=38.0):
    """les cases plus raides que `seuil_deg` deviennent de la roche (herbe/terre/sable seulement)"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    cos_s = math.cos(math.radians(seuil_deg))
    i_roche = index_materiau(ob, "pierre")
    for f in bm.faces:
        if f.normal.z < cos_s and cle_materiau(ob, f.material_index) in ("herbe", "sol", "sable"):
            f.material_index = i_roche
    bm.to_mesh(ob.data)
    bm.free()


# ================================================================================ outils de relief
def collines(taille=72.0, hauteur=3.0, graine=1, coll=None, centre=(0, 0, 0), nom="Terrain", role="herbe"):
    """Terrain à collines : grille de cases de 2 m, bruit fractal, bords à hauteur 0 pour se raccorder"""
    hauteur = max(0.0, min(hauteur, taille * 0.12))
    b = Bruit(graine)
    marge = taille * 0.16

    def h(x, y):
        d = min(taille / 2 - abs(x), taille / 2 - abs(y))
        m = smooth(d / marge)
        n = 0.5 + 0.5 * b.fbm(x / 26.0 + 3.1, y / 26.0 + 7.7, 3)
        n = smooth(n * 1.25 - 0.1)   # étale les collines : plateaux et creux doux
        return hauteur * n * m

    ob = creer_terrain(nom, taille, int(round(taille / PAS_TERRAIN)), h, centre, coll, role)
    return ob


def plateau(ob, centre, r_plat, r_fondu, niveau=None):
    """aplatit le terrain autour de `centre` (clairière, place du village, départ de Link)"""
    cx, cy = centre
    pts = sommets(ob)
    if niveau is None:
        voisins = [p.z for p in pts if math.hypot(p.x - cx, p.y - cy) < r_plat]
        niveau = sum(voisins) / len(voisins) if voisins else Sol([ob]).hauteur(cx, cy)
    bord = en_bordure(ob)
    zs = []
    for i, p in enumerate(pts):
        d = math.hypot(p.x - cx, p.y - cy)
        w = 1.0 - smooth((d - r_plat) / max(0.01, r_fondu - r_plat))
        zs.append(p.z if i in bord else mix(p.z, niveau, w))
    ecrire_z(ob, zs)
    finir_terrain(ob)
    return niveau


def montagne(ob, centre, rayon, hauteur, graine=1, pente_max_deg=38.0):
    """bosse ronde (colline ou montagne) ; la hauteur est limitée pour que Link puisse encore monter (pente ≤ 38°)"""
    h_max = rayon * math.tan(math.radians(pente_max_deg)) / 1.5
    limitee = hauteur > h_max
    hauteur = min(hauteur, h_max)
    b = Bruit(graine)
    cx, cy = centre
    pts = sommets(ob)
    bord = en_bordure(ob)
    zs = []
    for i, p in enumerate(pts):
        d = math.hypot(p.x - cx, p.y - cy)
        t = d / rayon
        if t >= 1.0 or i in bord:
            zs.append(p.z)
            continue
        irreg = 1.0 + 0.22 * b.fbm(p.x / 5.0, p.y / 5.0, 2)
        zs.append(p.z + hauteur * smooth(1.0 - t) * irreg)
    ecrire_z(ob, zs)
    pentes_auto(ob)
    finir_terrain(ob)
    return hauteur, limitee


def _couronne(rayon, graine):
    r = random.Random(graine * 31 + 5)
    p = [r.random() * 6.28 for _ in range(3)]
    return lambda th: rayon * (1 + 0.12 * math.sin(2 * th + p[0]) + 0.08 * math.sin(3 * th + p[1]) + 0.05 * math.sin(5 * th + p[2]))


def creuser_lac(ob, centre, rayon=12.0, profondeur=2.0, graine=1, plage=True, coll=None):
    """Cuvette lisse + surface d'eau au bon niveau. profondeur = hauteur d'eau (au moins 1,5 m pour nager).
    -> (objet eau, niveau de la surface, profondeur, rayon utilisé)"""
    profondeur = max(PROFONDEUR_MIN, profondeur)
    rayon = max(rayon, 2.5 * (profondeur + NIVEAU_EAU))   # rive en pente douce : jamais plus raide que ~40°
    R_th = _couronne(rayon, graine)
    cx, cy = centre
    pts = sommets(ob)
    pres = [p.z for p in pts if math.hypot(p.x - cx, p.y - cy) < rayon * 0.9]
    h0 = sum(pres) / len(pres) if pres else Sol([ob]).hauteur(cx, cy)
    surface = h0 - NIVEAU_EAU
    fond = surface - profondeur
    bord = en_bordure(ob)
    zs, tmin = [], []
    for i, p in enumerate(pts):
        dx, dy = p.x - cx, p.y - cy
        t = math.hypot(dx, dy) / R_th(math.atan2(dy, dx))
        z = p.z
        if i not in bord:
            w = 1.0 - smooth((t - 1.0) / 0.5)
            z = mix(z, h0, w)
            if t < 1.0:
                z = h0 - (h0 - fond) * (1.0 - smooth(t))
        zs.append(z)
    ecrire_z(ob, zs)
    if plage:
        i_sable = index_materiau(ob, "sable")
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        for f in bm.faces:
            c = f.calc_center_median()
            t = math.hypot(c.x - cx, c.y - cy) / R_th(math.atan2(c.y - cy, c.x - cx))
            if t < 1.12 and cle_materiau(ob, f.material_index) != "eau":
                f.material_index = i_sable
        bm.to_mesh(ob.data)
        bm.free()
    finir_terrain(ob)
    # la surface : un disque un peu plus petit que le bord de la cuvette (le bord est caché sous le terrain)
    bm = bmesh.new()
    n = 36
    centre_v = bm.verts.new((cx, cy, surface))
    anneau = [bm.verts.new((cx + 0.88 * R_th(2 * math.pi * k / n) * math.cos(2 * math.pi * k / n),
                            cy + 0.88 * R_th(2 * math.pi * k / n) * math.sin(2 * math.pi * k / n), surface)) for k in range(n)]
    for k in range(n):
        bm.faces.new((centre_v, anneau[k], anneau[(k + 1) % n]))
    eau = nouvel_objet("Eau lac", bm, coll or collection_cible(ob), ["eau"], tile=6.0, ombre=False)
    return eau, surface, profondeur, rayon


def densifier(pts, pas=3.0):
    """polyligne 2D -> points espacés d'environ `pas` mètres"""
    out = [Vector(pts[0][:2])]
    for a, b in zip(pts, pts[1:]):
        a, b = Vector(a[:2]), Vector(b[:2])
        n = max(1, int(math.ceil((b - a).length / pas)))
        for k in range(1, n + 1):
            out.append(a.lerp(b, k / n))
    return out


def proche_ligne(p, ligne):
    """-> (distance, indice du segment, t dans le segment) du point 2D p à une polyligne"""
    meilleur = (1e18, 0, 0.0)
    for i in range(len(ligne) - 1):
        a, b = ligne[i], ligne[i + 1]
        ab = b - a
        l2 = ab.length_squared
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, (p - a).dot(ab) / l2))
        d = (p - (a + ab * t)).length
        if d < meilleur[0]:
            meilleur = (d, i, t)
    return meilleur


def reechantillonner(pts, pas=3.0):
    """polyligne 2D -> points régulièrement espacés de `pas` mètres (un tracé à la souris en a des centaines : on le simplifie)"""
    pts = [Vector(p[:2]) for p in pts]
    if len(pts) < 2:
        return pts
    out, reste = [pts[0]], pas
    for a, b in zip(pts, pts[1:]):
        seg = b - a
        L = seg.length
        if L < 1e-9:
            continue
        d = reste
        while d <= L:
            out.append(a + seg * (d / L))
            d += pas
        reste = d - L
    if (out[-1] - pts[-1]).length > 0.4 * pas:
        out.append(pts[-1])
    else:
        out[-1] = pts[-1]
    return out


def points_spline(ob, sp, pas=3.0):
    """polyligne 2D (monde) d'UN trait (spline) d'une courbe Bézier / poly de Blender"""
    from mathutils import geometry
    pts = []
    if sp.type == "BEZIER":
        bp = sp.bezier_points
        for a, b in zip(bp, bp[1:]):
            pts += [ob.matrix_world @ p for p in geometry.interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, 12)]
        if len(bp) == 1:
            pts.append(ob.matrix_world @ bp[0].co)
    else:
        pts += [ob.matrix_world @ Vector(p.co[:3]) for p in sp.points]
    return reechantillonner([(p.x, p.y) for p in pts], pas) if len(pts) > 1 else []


def points_courbe(ob, pas=3.0):
    """polyligne 2D (monde) suivant une courbe Bézier / poly de Blender (tous ses traits mis bout à bout)"""
    pts = []
    for sp in ob.data.splines:
        pts += [(p.x, p.y) for p in points_spline(ob, sp, pas)]
    return [Vector(p) for p in reechantillonner(pts, pas)] if len(pts) > 1 else []


def creer_riviere(ob, points, largeur=8.0, profondeur=1.8, plage=True, coll=None):
    """Lit creusé le long d'une ligne (liste de points x, y) avec de l'eau. -> liste d'objets d'eau (un par morceau)"""
    profondeur = max(PROFONDEUR_MIN, profondeur)
    # fond plat de 2 m de demi-largeur (au moins un sommet de la grille tombe dedans), puis rive en pente douce (≤ ~35°)
    wf = 2.0
    Lb = max((largeur / 2 - wf) / 0.78, 2.2 * (profondeur + NIVEAU_EAU))
    wh = wf + Lb          # le bord de la cuvette (là où le terrain retrouve son niveau)
    ww = wf + 0.78 * Lb   # la surface de l'eau (là où le terrain passe sous l'eau)
    ech = densifier(points, 3.0)
    sol = Sol([ob])
    h = [sol.hauteur(p.x, p.y) for p in ech]
    # niveau lissé qui ne remonte jamais (la rivière coule vers le bas), puis par morceaux de 4 cases d'eau
    lisse = [sum(h[max(0, i - 2):i + 3]) / len(h[max(0, i - 2):i + 3]) for i in range(len(h))]
    niv, cur = [], 1e9
    for z in lisse:
        cur = min(cur, z)
        niv.append(cur)
    morceaux = []
    pas_m = 4
    for k in range(0, len(ech) - 1, pas_m):
        morceaux.append(range(k, min(len(ech) - 1, k + pas_m) + 1))
    niveau = list(niv)
    for m in morceaux:
        lo = min(niv[i] for i in m)
        for i in m:
            niveau[i] = min(niveau[i], lo)
    B = max(6.0, (profondeur + NIVEAU_EAU) * 3.5)
    pts = sommets(ob)
    bord = en_bordure(ob)
    zs, dist = [], []
    for i, p in enumerate(pts):
        d, s, t = proche_ligne(Vector((p.x, p.y)), ech)
        dist.append(d)
        z = p.z
        if i not in bord and d < wh + B:
            L = mix(niveau[s], niveau[s + 1], t)       # niveau du bord de la rive ici
            fond = L - NIVEAU_EAU - profondeur
            if d < wh:
                z = L - (L - fond) * (1.0 - smooth((d - wf) / Lb))
            else:
                z = mix(L, z, smooth((d - wh) / B))
        zs.append(z)
    ecrire_z(ob, zs)
    if plage:
        i_sable = index_materiau(ob, "sable")
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        for f in bm.faces:
            c = f.calc_center_median()
            if proche_ligne(Vector((c.x, c.y)), ech)[0] < wh * 1.1 and cle_materiau(ob, f.material_index) != "eau":
                f.material_index = i_sable
        bm.to_mesh(ob.data)
        bm.free()
    finir_terrain(ob)
    # l'eau : rubans de 4 cases
    eaux = []
    for n, m in enumerate(morceaux):
        idx = list(m)
        surface = min(niveau[i] for i in idx) - NIVEAU_EAU
        bm = bmesh.new()
        cote = []
        for i in idx:
            a = ech[max(0, i - 1)]
            b = ech[min(len(ech) - 1, i + 1)]
            tg = (b - a).normalized()
            nor = Vector((-tg.y, tg.x))
            cote.append((bm.verts.new((*(ech[i] + nor * ww), surface)), bm.verts.new((*(ech[i] - nor * ww), surface))))
        for (l0, r0), (l1, r1) in zip(cote, cote[1:]):
            bm.faces.new((l0, r0, r1, l1))
        eaux.append(nouvel_objet(f"Eau rivière {n + 1}", bm, coll or collection_cible(ob), ["eau"], tile=6.0, ombre=False))
    return eaux


def falaise(centre_xy, z_sol, longueur=12.0, hauteur=5.0, graine=1, angle=0.0, coll=None):
    """mur rocheux irrégulier (enfoncé de 1 m dans le sol) posé au point donné"""
    b = Bruit(graine)
    epaisseur = 3.0
    bm = bmesh.new()
    boite(bm, (0, 0, -1.0), (longueur, epaisseur, hauteur + 1.0), 0, nu=1.6, sans_dessous=True)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
    for v in bm.verts:
        j = b.fbm(v.co.x / 3.0 + 9, v.co.y / 3.0 + 4, 2)
        k = b.fbm(v.co.x / 3.0 + 2, v.co.z / 3.0 + 7, 2)
        if v.co.z > -0.5:
            v.co.x += 0.45 * j
            v.co.y += 0.45 * k
            if v.co.z > hauteur - 0.3:
                v.co.z += 0.7 * b.fbm(v.co.x / 2.0, v.co.y / 2.0, 2)
    orienter_solide(bm)
    bm.transform(Matrix.Translation((centre_xy[0], centre_xy[1], z_sol)) @ Matrix.Rotation(angle, 4, "Z"))
    return nouvel_objet("Falaise", bm, coll or collection_cible(), ["pierre"], tile=4.0)


def bordure_monde(ob, hauteur=5.0, graine=1):
    """falaises tout autour du terrain (le long de son bord) : Link ne peut plus tomber du monde. -> objet"""
    normaliser(ob)
    ancien = bpy.data.objects.get("Bordure du monde")
    if ancien is not None:
        bpy.data.objects.remove(ancien, do_unlink=True)
    b = Bruit(graine + 100)
    src = bmesh.new()
    src.from_mesh(ob.data)
    src.verts.ensure_lookup_table()
    bords = [e for e in src.edges if len(e.link_faces) == 1]
    sortant = {}
    for e in bords:
        f = e.link_faces[0]
        a, c = e.verts[0].co, e.verts[1].co
        t = (c - a)
        nor = Vector((t.y, -t.x, 0)).normalized()
        if nor.dot(f.calc_center_median() - (a + c) / 2) > 0:
            nor = -nor
        for v in e.verts:
            sortant[v.index] = sortant.get(v.index, Vector()) + nor
    niveaux = [(0.0, 0.0), (0.55, 0.25), (1.0, 0.6)]   # (part de la hauteur, avancée vers l'extérieur)
    bm = bmesh.new()
    cache = {}

    def sommet(v, k):
        if (v.index, k) not in cache:
            o = sortant[v.index].normalized()
            hk, ek = niveaux[k]
            j = 0.8 + 0.45 * (0.5 + 0.5 * b.fbm(v.co.x / 4.0, v.co.y / 4.0, 2))
            p = v.co + o * ek * (0.6 + 0.8 * j) + Vector((0, 0, hauteur * hk * (j if k else 1.0)))
            cache[(v.index, k)] = bm.verts.new(p)
        return cache[(v.index, k)]

    for e in bords:
        va, vb = e.verts
        o = (sortant[va.index] + sortant[vb.index]).normalized()
        for k in range(len(niveaux) - 1):
            f = bm.faces.new((sommet(va, k), sommet(vb, k), sommet(vb, k + 1), sommet(va, k + 1)))
            # la face regarde vers l'intérieur du terrain (c'est là que Link se trouve)
            f.normal_update()
            if f.normal.dot(o) > 0:
                f.normal_flip()
    src.free()
    mur = nouvel_objet("Bordure du monde", bm, collection_cible(ob), ["pierre"], tile=4.0)
    return mur


def peindre_chemin(ob, points, largeur=3.0, role="terre"):
    """colle la texture de terre sur les cases du terrain le long d'une ligne. -> nombre de cases peintes"""
    ligne = densifier(points, 2.0)
    i_mat = index_materiau(ob, role)
    n = 0
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for f in bm.faces:
        c = f.calc_center_median()
        if proche_ligne(Vector((c.x, c.y)), ligne)[0] < largeur / 2 + 0.3 and cle_materiau(ob, f.material_index) != "eau":
            f.material_index = i_mat
            n += 1
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    return n


def lisser(ob, force=0.6, passes=2, seulement_selection=True):
    """adoucit le relief (les sommets du bord restent à leur hauteur). -> nombre de sommets touchés"""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bord = {v.index for e in bm.edges if len(e.link_faces) == 1 for v in e.verts}
    sel = {v.index for f in me.polygons if f.select for v in f.vertices} if seulement_selection else set()
    cibles = (sel or set(range(len(bm.verts)))) - bord
    voisins = {i: [e.other_vert(bm.verts[i]).index for e in bm.verts[i].link_edges] for i in cibles}
    z = [v.co.z for v in bm.verts]
    for _ in range(max(1, int(passes))):
        nz = list(z)
        for i in cibles:
            if voisins[i]:
                nz[i] = z[i] + force * (sum(z[j] for j in voisins[i]) / len(voisins[i]) - z[i])
        z = nz
    bm.free()
    ecrire_z(ob, z)
    finir_terrain(ob)
    return len(cibles)


def peindre_selection(ob, role):
    """donne le matériau `role` (herbe, terre, sable...) aux cases sélectionnées. -> nombre de cases"""
    i = index_materiau(ob, role)
    n = 0
    for p in ob.data.polygons:
        if p.select:
            p.material_index = i
            n += 1
    ob.data.update()
    return n


# ================================================================================ acteurs (figurines)
def _forme(bm, mi, op, **kw):
    n0 = len(bm.faces)
    op(bm, **kw)
    bm.faces.ensure_lookup_table()
    for f in bm.faces[n0:]:
        f.material_index = mi


def _cone(bm, mi, r1, r2, h, z, seg=7):
    _forme(bm, mi, bmesh.ops.create_cone, cap_ends=True, cap_tris=False, segments=seg, radius1=r1, radius2=r2, depth=h,
           matrix=Matrix.Translation((0, 0, z + h / 2)))


def _boule(bm, mi, r, z, ecrase=1.0, seg=7):
    _forme(bm, mi, bmesh.ops.create_uvsphere, u_segments=seg, v_segments=5, radius=r,
           matrix=Matrix.Translation((0, 0, z)) @ Matrix.Diagonal((1, 1, ecrase, 1)))


def _cube(bm, mi, sx, sy, sz, z):
    _forme(bm, mi, bmesh.ops.create_cube, size=1.0, matrix=Matrix.Translation((0, 0, z + sz / 2)) @ Matrix.Diagonal((sx, sy, sz, 1)))


def genre_acteur(nom):
    n = nom.lower()
    for mot, g in (("arbre rond", "arbre_rond"), ("arbre", "arbre"), ("buisson", "buisson"), ("rocher", "rocher"),
                   ("pierre", "caillou"), ("herbe", "herbe"), ("kokiri", "pnj"), ("panneau", "panneau"), ("jarre", "jarre"),
                   ("caisse", "caisse"), ("cocotte", "poule"), ("torche", "torche"), ("coffre", "coffre")):
        if mot in n:
            return g
    return "generique"


def _figurine(genre, taille):
    """maillage partagé d'une figurine (arbre, buisson...) : seulement pour s'y retrouver dans Blender"""
    nom = f"figurine_{genre}_{taille:g}"
    me = bpy.data.meshes.get(nom)
    if me is not None:
        return me
    mats = {"tronc": (0.35, 0.22, 0.1), "feuilles": (0.1, 0.38, 0.1), "roche": (0.5, 0.5, 0.52), "peau": (0.9, 0.7, 0.55),
            "tissu": (0.2, 0.45, 0.7), "bois": (0.55, 0.4, 0.2), "blanc": (0.95, 0.95, 0.9), "herbe": (0.3, 0.6, 0.15)}
    ordre = []

    def m(k):
        if k not in ordre:
            ordre.append(k)
        return ordre.index(k)

    bm = bmesh.new()
    h = taille
    if genre == "arbre":
        _cone(bm, m("tronc"), 0.28 * h / 5, 0.2 * h / 5, 0.35 * h, 0, 6)
        _cone(bm, m("feuilles"), 0.3 * h, 0.03 * h, 0.8 * h, 0.2 * h, 8)
    elif genre == "arbre_rond":
        _cone(bm, m("tronc"), 0.28, 0.2, 0.45 * h, 0, 6)
        _boule(bm, m("feuilles"), 0.32 * h, 0.65 * h, 1.0, 8)
    elif genre == "buisson":
        _boule(bm, m("feuilles"), 0.5 * h, 0.35 * h, 0.75, 7)
    elif genre in ("rocher", "caillou"):
        _boule(bm, m("roche"), 0.5 * h, 0.2 * h, 0.7, 6)
    elif genre == "herbe":
        _cone(bm, m("herbe"), 0.3 * h, 0.05, 0.5 * h, 0, 5)
    elif genre == "pnj":
        _cone(bm, m("tissu"), 0.35, 0.25, 0.9, 0, 7)
        _boule(bm, m("peau"), 0.22, 1.1, 1.0, 6)
    elif genre == "panneau":
        _cube(bm, m("bois"), 0.12, 0.12, 0.9, 0)
        _cube(bm, m("bois"), 0.9, 0.1, 0.5, 0.8)
    elif genre == "jarre":
        _cone(bm, m("bois"), 0.35, 0.22, 0.8, 0, 7)
    elif genre == "caisse":
        _cube(bm, m("bois"), 0.8, 0.8, 0.8, 0)
    elif genre == "poule":
        _boule(bm, m("blanc"), 0.22, 0.25, 1.0, 6)
    else:
        _cube(bm, m("blanc"), 0.6, 0.6, 1.2, 0)
    me = bpy.data.meshes.new(nom)
    bm.to_mesh(me)
    bm.free()
    for k in ordre:
        me.materials.append(_mat_figurine("figurine_" + k, mats[k]))
    return me


TAILLES = {"Arbre": 6.0, "Arbre moyen": 4.5, "Petit arbre": 3.2, "Arbre rond": 4.5, "Gros buisson": 1.6, "Buisson": 1.1,
           "Gros rocher": 2.2, "Pierre": 0.8, "Herbe": 0.8}


def preset(nom):
    cfg = config() or {}
    return next((p for p in cfg.get("presets", []) if p["nom"] == nom), None)


def poser_acteur(nom, x, y, z, cap_deg=0.0, coll=None):
    """pose un acteur du jeu (preset de la liste) ; -> l'objet figurine, ou None si le preset n'existe pas"""
    p = preset(nom)
    if p is None:
        return None
    ob = bpy.data.objects.new(nom, _figurine(genre_acteur(nom), TAILLES.get(nom, 1.0)))
    ob.location = (x, y, z)
    ob.rotation_euler = (0, 0, math.radians(cap_deg))
    ob["soh_acteur"] = int(p["id"])
    ob["soh_params"] = int(p["params"])
    ob["soh_preset"] = nom
    ob["soh_cap"] = float(cap_deg)
    (coll or collection_cible()).objects.link(ob)
    return ob


def acteurs_existants():
    return [o for o in bpy.context.scene.objects if o.get("soh_acteur") is not None]


def departs_existants():
    return [o for o in bpy.context.scene.objects if o.get("soh_depart") is not None]


def ajouter_depart(coll, loc, cap_deg=0.0):
    """flèche « Entrée n » ; cap_deg = direction du regard : 0 = vers +Y (le nord de Blender), 90 = vers -X"""
    sc = bpy.context.scene
    n = 1 + max([int(o["soh_depart"]) for o in sc.objects if o.get("soh_depart") is not None] + [-1])
    dep = bpy.data.objects.new(f"Entrée {n + 1}", None)
    dep.empty_display_type = "SINGLE_ARROW"
    dep.empty_display_size = 0.6
    dep.rotation_euler = (math.radians(-90), 0, math.radians(cap_deg))
    dep["soh_depart"] = n
    dep.location = loc
    coll.objects.link(dep)
    return dep


def eparpiller(cibles, categorie="arbres", nombre=20, graine=1, espace=None, filtre=None, coll=None, zone=None):
    """place `nombre` acteurs au hasard sur les cases (sélectionnées, sinon toutes) des objets `cibles`, posés sur le sol,
    en évitant l'eau, les chemins, la plage, les pentes raides, l'entrée de Link et les autres acteurs.
    zone = contour fermé [(x, y)...] : seulement DANS ce contour. -> (liste d'objets créés, message)"""
    nom_cat, poids = PM.CATEGORIES.get(categorie, PM.CATEGORIES["arbres"])
    poids = [(n, w) for n, w in poids if preset(n) is not None]
    if not poids:
        return [], "Aucun acteur de ce genre n'est disponible dans ce lieu."
    rnd = random.Random(int(graine) * 977 + 3)
    tris = []
    for ob in cibles:
        me = ob.data
        me.calc_loop_triangles()
        sel = {p.index for p in me.polygons if p.select}
        for t in me.loop_triangles:
            if sel and t.polygon_index not in sel:
                continue
            ps = [ob.matrix_world @ me.vertices[i].co for i in t.vertices]
            nor = (ps[1] - ps[0]).cross(ps[2] - ps[0])
            aire = nor.length / 2
            if aire < 1e-6:
                continue
            if zone is not None:
                cg = (ps[0] + ps[1] + ps[2]) / 3
                if dist_signee(cg.x, cg.y, zone) < -3.0:
                    continue
            tris.append((ps, nor.normalized(), aire, cle_materiau(ob, me.polygons[t.polygon_index].material_index),
                         ob.material_slots[me.polygons[t.polygon_index].material_index].material.name
                         if ob.material_slots else ""))
    if not tris:
        return [], "Rien à couvrir : sélectionne un terrain (ou des cases)."
    cum, tot = [], 0.0
    for t in tris:
        tot += t[2]
        cum.append(tot)
    eaux = boites_eau()
    deja = [(o.location.x, o.location.y) for o in acteurs_existants()]
    departs = [(o.location.x, o.location.y) for o in departs_existants()]
    interdit = {"arbres": ("terre", "sable", "pierre", "eau"), "buissons": ("terre", "sable", "pierre", "eau"),
                "herbe": ("terre", "pierre", "eau", "sable"), "rochers": ("terre", "eau"),
                "mixte": ("terre", "sable", "pierre", "eau")}.get(categorie, ("terre", "eau"))
    import bisect
    crees, essais = [], 0
    coll = coll or collection_cible(cibles[0])
    while len(crees) < nombre and essais < nombre * (400 if zone is not None else 60):
        essais += 1
        k = min(bisect.bisect_left(cum, rnd.random() * tot), len(tris) - 1)
        ps, nor, _, cle, nom_mat = tris[k]
        if nor.z < 0.82:
            continue
        if cle in interdit or nom_mat.lower().split(".")[0] in interdit:
            continue
        a, b = rnd.random(), rnd.random()
        if a + b > 1:
            a, b = 1 - a, 1 - b
        p = ps[0] + (ps[1] - ps[0]) * a + (ps[2] - ps[0]) * b
        if any(x0 - 1.5 < p.x < x1 + 1.5 and y0 - 1.5 < p.y < y1 + 1.5 and p.z < zs + 0.5 for x0, x1, y0, y1, zs in eaux):
            continue
        nom = rnd.choices([n for n, _ in poids], weights=[w for _, w in poids])[0]
        dmin = espace if espace is not None else max(1.4, TAILLES.get(nom, 1.0) * 0.55)
        if any(math.hypot(p.x - x, p.y - y) < max(dmin, 4.0) for x, y in departs):
            continue
        if any(math.hypot(p.x - x, p.y - y) < dmin for x, y in deja):
            continue
        if filtre is not None and not filtre(p.x, p.y):
            continue
        if zone is not None and not dans_polygone(p.x, p.y, zone):
            continue
        ob = poser_acteur(nom, p.x, p.y, p.z, rnd.uniform(0, 360), coll)
        if ob is None:
            continue
        crees.append(ob)
        deja.append((p.x, p.y))
    msg = f"{len(crees)} acteur(s) posé(s) ({nom_cat.lower()})"
    if len(crees) < nombre:
        msg += f" sur {nombre} demandés : plus de place libre (eau, chemin, pentes et espacement évités)"
    return crees, msg


def resynchroniser_acteurs():
    """après un changement de relief : les acteurs qui se retrouvent dans l'eau sont supprimés, les autres sont reposés au sol.
    -> (nombre supprimés, nombre reposés)"""
    acteurs = acteurs_existants()
    if not acteurs:
        return 0, 0
    sol = Sol()
    eaux = boites_eau()
    sup = rep = 0
    for ob in acteurs:
        r = sol.toucher(ob.location.x, ob.location.y)
        if r is None:
            continue
        x, y = ob.location.x, ob.location.y
        if any(x0 < x < x1 and y0 < y < y1 and r[0] < zs + 0.15 for x0, x1, y0, y1, zs in eaux):
            bpy.data.objects.remove(ob, do_unlink=True)
            sup += 1
        elif abs(ob.location.z - r[0]) > 0.02:
            ob.location.z = r[0]
            rep += 1
    return sup, rep


def poser_au_sol(objets, decalage=0.0):
    """pose les objets sur le terrain en dessous d'eux. -> nombre d'objets posés"""
    sel = set(objets)
    sol = Sol([o for o in bpy.context.scene.objects if o.type == "MESH" and o.get("soh_terrain") and o not in sel] or
              [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_get() and o not in sel
               and not _est_decor_special(o)])
    n = 0
    for ob in objets:
        if ob.parent is not None:
            continue
        r = sol.toucher(ob.location.x, ob.location.y)
        if r is None:
            continue
        z = r[0]
        if ob.type == "MESH" and ob.get("soh_acteur") is None and ob.data.vertices:
            bas = min((ob.matrix_world @ v.co).z for v in ob.data.vertices)
            ob.location.z += z - bas + decalage
        else:
            ob.location.z = z + decalage
        n += 1
    bpy.context.view_layer.update()
    return n


# ================================================================================ budget de triangles
def salles_top():
    sc = bpy.context.scene
    import re

    def nat(nom):
        return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", nom)]
    return sorted((c for c in sc.collection.children if not c.name.startswith("#")), key=lambda c: nat(c.name)) or [sc.collection]


def triangles_par_salle():
    """-> [(nom de la salle, nombre de triangles visibles)] comme le comptera l'export"""
    cols = salles_top()
    par = {}

    def rec(c, top):
        for e in c.children:
            par[e.name] = top or e
            rec(e, par[e.name])
    rec(bpy.context.scene.collection, None)
    res = {c.name: 0 for c in cols}
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH" or ob.name.startswith("#") or ob.hide_get() or _marque_non_dessin(ob):
            continue
        top = None
        for c in ob.users_collection:
            t = par.get(c.name, c)
            if t in cols:
                top = t
                break
        if top is None or any(c.name.lower().startswith("collision") for c in ob.users_collection):
            continue
        me = ob.data
        invis = {i for i, s in enumerate(ob.material_slots) if s.material and not R.TYPES[R.cle_collision(s.material.name)]["visible"]}
        if invis:
            n = sum(len(p.vertices) - 2 for p in me.polygons if p.material_index not in invis)
        else:
            n = sum(len(p.vertices) - 2 for p in me.polygons)
        res[top.name if top.name in res else cols[0].name] += n
    return [(c.name if c != bpy.context.scene.collection else "Salle 1", res.get(c.name, 0)) for c in cols]


def _marque_non_dessin(ob):
    return any(ob.get(k) is not None for k in ("soh_acteur", "soh_depart", "soh_passage", "soh_sortie"))


# ================================================================================ modèles de départ
def _salle1():
    sc = bpy.context.scene
    cols = salles_top()
    return cols[0] if cols[0] != sc.collection else sc.collection


def _depart(sol, x, y, cap_deg, coll):
    """flèche d'entrée de Link, posée sur le sol (un peu au-dessus : il tombe de 2 cm)"""
    z = sol.hauteur(x, y)
    return ajouter_depart(coll, (x, y, z + 0.03), cap_deg)


def _chemin_lisse(pts, taille_pas=2.0):
    return densifier(pts, taille_pas)


def modele_prairie(coll, graine=3):
    ter = collines(72.0, 5.0, graine, coll, nom="Prairie")
    plateau(ter, (0, -26), 6.0, 13.0, 0.0)
    chemin = [(0, -30), (4, -18), (-4, -6), (-6, 6), (4, 16), (8, 26), (8, 33)]
    plateau_chemin(ter, chemin)
    pentes_auto(ter)
    peindre_chemin(ter, chemin, 3.6)
    bordure_monde(ter, 5.0, graine)
    sol = Sol([ter])
    _depart(sol, 0, -27, 0, coll)
    sp = sol.hauteur(3.5, -22)
    poser_acteur("Panneau", 3.5, -22, sp, 200, coll)
    ligne = _chemin_lisse(chemin)

    def hors_chemin(x, y):
        return proche_ligne(Vector((x, y)), ligne)[0] > 4.0
    eparpiller([ter], "arbres", 16, graine, filtre=hors_chemin, coll=coll)
    eparpiller([ter], "buissons", 14, graine + 1, filtre=hors_chemin, coll=coll)
    eparpiller([ter], "rochers", 7, graine + 2, filtre=hors_chemin, coll=coll)
    eparpiller([ter], "herbe", 14, graine + 3, filtre=hors_chemin, coll=coll)
    return ter


def plateau_chemin(ter, chemin, largeur=5.0):
    """adoucit le terrain le long d'un chemin : pas de bosse brutale, pente douce pour marcher"""
    lig = densifier(chemin, 2.0)
    pts = sommets(ter)
    sol = Sol([ter])
    h = [sol.hauteur(p.x, p.y) for p in lig]
    lisse = [sum(h[max(0, i - 4):i + 5]) / len(h[max(0, i - 4):i + 5]) for i in range(len(h))]
    bord = en_bordure(ter)
    zs = []
    for i, p in enumerate(pts):
        d, s, t = proche_ligne(Vector((p.x, p.y)), lig)
        w = 1.0 - smooth((d - largeur / 2) / 5.0)
        zs.append(p.z if i in bord else mix(p.z, mix(lisse[s], lisse[s + 1], t), w))
    ecrire_z(ter, zs)
    finir_terrain(ter)


def modele_lac(coll, graine=5):
    ter = collines(72.0, 3.4, graine, coll, nom="Rives du lac")
    plateau(ter, (0, -27), 7.0, 14.0, 0.0)
    eau, surface, prof, rayon = creuser_lac(ter, (0, 6), 14.0, 2.2, graine, True, coll)
    # petite île au milieu : un monticule qui dépasse de l'eau
    ilot(ter, (3.0, 9.0), 2.2, 9.5, surface + 0.7)
    peindre_disque(ter, (3.0, 9.0), 4.5, "herbe")
    peindre_disque(ter, (3.0, 9.0), 6.2, "sable", sauf=("herbe",))
    chemin = [(0, -31), (0, -22), (-3, -14)]
    peindre_chemin(ter, chemin, 3.2)
    bordure_monde(ter, 5.0, graine)
    sol = Sol([ter])
    _depart(sol, 0, -28, 0, coll)
    # ponton : planches sur le bord sud du lac, qui avance dans l'eau
    h0 = surface + NIVEAU_EAU
    ponton(coll, (0.0, 6 - rayon * 0.9 + 4.0), 2.0, 9.0, h0 + 0.12)
    # rochers autour du lac (bord de l'eau), buissons et arbres plus loin
    def pres_du_lac(x, y):
        d = math.hypot(x, y - 6)
        return rayon * 0.95 < d < rayon * 1.9
    eparpiller([ter], "rochers", 8, graine, filtre=pres_du_lac, coll=coll)
    eparpiller([ter], "herbe", 16, graine + 1, filtre=pres_du_lac, coll=coll)
    eparpiller([ter], "buissons", 10, graine + 2, filtre=lambda x, y: math.hypot(x, y - 6) > rayon * 1.3, coll=coll)
    eparpiller([ter], "arbres", 14, graine + 3, filtre=lambda x, y: math.hypot(x, y - 6) > rayon * 1.5, coll=coll)
    poser_acteur("Panneau", 4.0, -22.5, sol.hauteur(4.0, -22.5), 180, coll)
    return ter


def ilot(ob, centre, r_plat, r_fondu, niveau):
    """monticule (île) : le terrain monte jusqu'à `niveau` autour de `centre`"""
    cx, cy = centre
    pts = sommets(ob)
    bord = en_bordure(ob)
    zs = []
    for i, p in enumerate(pts):
        d = math.hypot(p.x - cx, p.y - cy)
        w = smooth((r_fondu - d) / max(0.01, r_fondu - r_plat))
        zs.append(p.z if i in bord else max(p.z, mix(p.z, niveau, w)) if w > 0 else p.z)
    ecrire_z(ob, zs)
    finir_terrain(ob)


def peindre_disque(ob, centre, rayon, role, sauf=()):
    i = index_materiau(ob, role)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for f in bm.faces:
        c = f.calc_center_median()
        if math.hypot(c.x - centre[0], c.y - centre[1]) < rayon and cle_materiau(ob, f.material_index) not in sauf:
            f.material_index = i
    bm.to_mesh(ob.data)
    bm.free()


def ponton(coll, debut, largeur, longueur, z_dessus, graine=1):
    """ponton en planches : de `debut` vers +Y ; le dessus est à z_dessus (un peu au-dessus de la rive)"""
    bm = bmesh.new()
    x, y = debut
    boite(bm, (x, y + longueur / 2, z_dessus - 0.2), (largeur, longueur, 0.2), 0, nu=1.0)
    for k in range(0, int(longueur) + 1, 3):     # piliers qui plongent dans l'eau
        for s in (-1, 1):
            boite(bm, (x + s * (largeur / 2 - 0.15), y + k, z_dessus - 2.5), (0.25, 0.25, 2.5), 0)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
    ob = nouvel_objet("Ponton", bm, coll, ["bois"], tile=2.0)
    return ob


def modele_foret(coll, graine=11):
    ter = collines(72.0, 5.0, graine, coll, nom="Sous-bois", role="herbe_foret")
    plateau(ter, (0, 0), 8.0, 15.0)                 # la clairière
    plateau(ter, (0, -27), 5.0, 11.0, 0.0)          # l'entrée
    chemin = [(0, -31), (-3, -20), (3, -10), (0, -3)]
    plateau_chemin(ter, chemin)
    pentes_auto(ter)
    peindre_chemin(ter, chemin, 3.2)
    peindre_disque(ter, (0, 0), 6.0, "terre")
    bordure_monde(ter, 6.0, graine)
    sol = Sol([ter])
    _depart(sol, 0, -28, 0, coll)
    ligne = _chemin_lisse(chemin)

    def en_foret(x, y):
        return math.hypot(x, y) > 9.5 and proche_ligne(Vector((x, y)), ligne)[0] > 3.2
    eparpiller([ter], "arbres", 46, graine, espace=3.2, filtre=en_foret, coll=coll)
    eparpiller([ter], "buissons", 16, graine + 1, filtre=en_foret, coll=coll)
    eparpiller([ter], "rochers", 8, graine + 2, filtre=en_foret, coll=coll)
    eparpiller([ter], "herbe", 14, graine + 3, filtre=lambda x, y: math.hypot(x, y) > 7.5, coll=coll)
    # la clairière : des souches (blocs de bois) en rond autour d'un feu de camp (pierres)
    rnd = random.Random(graine)
    bm = bmesh.new()
    zc = sol.hauteur(0, 0)
    for k in range(6):
        a = k * 2 * math.pi / 6 + 0.3
        x, y = 4.2 * math.cos(a), 4.2 * math.sin(a)
        souche(bm, (x, y, sol.hauteur(x, y) - 0.1), 0.55 + 0.15 * rnd.random(), 0.6 + 0.2 * rnd.random())
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
    nouvel_objet("Souches", bm, coll, ["bois"], tile=1.5)
    for k in range(4):
        a = k * math.pi / 2
        poser_acteur("Pierre", 1.2 * math.cos(a), 1.2 * math.sin(a), sol.hauteur(1.2 * math.cos(a), 1.2 * math.sin(a)), 0, coll)
    poser_acteur("Torche allumée", 0, 0, zc, 0, coll)
    poser_acteur("Panneau", 3.0, -24.0, sol.hauteur(3.0, -24.0), 200, coll)
    return ter


def souche(bm, centre, rayon, hauteur, seg=7):
    cx, cy, cz = centre
    n0 = len(bm.faces)
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=rayon * 1.12, radius2=rayon, depth=hauteur + 0.4,
                          matrix=Matrix.Translation((cx, cy, cz + (hauteur + 0.4) / 2)))
    bm.faces.ensure_lookup_table()
    for f in list(bm.faces)[n0:]:
        if f.normal.z < -0.9:        # pas de dessous
            bm.faces.remove(f)


def maison(coll, centre, largeur, profondeur, hauteur, angle, nom="Maison", z_base=None, sol=None):
    """maison en blocs : murs crépis, toit en pente, porte en bois (devant = côté -Y avant rotation)"""
    cx, cy = centre
    ang = math.radians(angle)
    z0 = z_base if z_base is not None else min(sol.hauteur(cx + dx, cy + dy) for dx in (-largeur / 2, largeur / 2)
                                                for dy in (-profondeur / 2, profondeur / 2))
    bm = bmesh.new()
    boite(bm, (cx, cy, z0 - 0.6), (largeur, profondeur, hauteur + 0.6), 0, nu=1.0, angle=ang)
    # toit : prisme couché (deux pans + deux pignons), un peu plus large que les murs
    ca, sa = math.cos(ang), math.sin(ang)

    def P(dx, dy, dz):
        return bm.verts.new((cx + dx * ca - dy * sa, cy + dx * sa + dy * ca, z0 + hauteur + dz))
    hx, hy = largeur / 2 + 0.5, profondeur / 2 + 0.5
    hr = 1.6
    a, b, c, d = P(-hx, -hy, 0), P(hx, -hy, 0), P(hx, hy, 0), P(-hx, hy, 0)
    e, f = P(-hx, 0, hr), P(hx, 0, hr)
    n0 = len(bm.faces)
    for fa in (bm.faces.new((a, b, f, e)), bm.faces.new((c, d, e, f)), bm.faces.new((b, c, f)), bm.faces.new((d, a, e))):
        fa.material_index = 1
    toit = list(bm.faces)[n0:]
    pivot = Vector((cx, cy, z0 + hauteur + hr / 3))
    for fa in toit:
        if (fa.calc_center_median() - pivot).dot(fa.normal) < 0:
            fa.normal_flip()
    # porte
    dp = profondeur / 2 + 0.05
    boite(bm, (cx + dp * sa, cy - dp * ca, z0), (1.2, 0.1, 2.1), 2, angle=ang)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
    bm.faces.ensure_lookup_table()
    orienter_pieces(bm)
    ob = nouvel_objet(nom, bm, coll, ["mur", "toit", "bois"], tile=3.0)
    return ob


def orienter_pieces(bm):
    """oriente vers l'extérieur les faces du corps de la maison (les pans de toit sont déjà bons)"""
    corps = [f for f in bm.faces if f.material_index == 0]
    if not corps:
        return
    c = sum((f.calc_center_median() for f in corps), Vector()) / len(corps)
    for f in corps:
        if (f.calc_center_median() - c).dot(f.normal) < 0:
            f.normal_flip()


def cloture(coll, p1, p2, sol, nom="Clôture"):
    """planche de clôture entre deux points (posée sur le sol)"""
    a, b = Vector(p1), Vector(p2)
    longueur = (b - a).length
    ang = math.atan2(b.y - a.y, b.x - a.x)
    m = (a + b) / 2
    z = min(sol.hauteur(a.x, a.y), sol.hauteur(b.x, b.y), sol.hauteur(m.x, m.y))
    bm = bmesh.new()
    boite(bm, (m.x, m.y, z - 0.2), (longueur, 0.12, 1.2), 0, nu=1.0, angle=ang)
    for q, aa in ((a, ang), (b, ang)):
        boite(bm, (q.x, q.y, z - 0.2), (0.25, 0.25, 1.45), 0, angle=aa)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
    bm.faces.ensure_lookup_table()
    return bm


def modele_village(coll, graine=21):
    ter = collines(64.0, 1.2, graine, coll, nom="Village")
    plateau(ter, (0, 0), 24.0, 32.0, 0.0)              # tout le centre est plat
    pts = sommets(ter)
    # place pavée au centre
    peindre_disque(ter, (0, 0), 7.5, "pierre")
    chemins = [[(0, -31), (0, -7.5)], [(0, 7.5), (0, 31)], [(-31, 2), (-7.5, 2)], [(7.5, 2), (31, 2)],
               [(-8, 8), (-17, 14)], [(8, 8), (17, 14)]]
    for c in chemins:
        peindre_chemin(ter, c, 3.4)
    bordure_monde(ter, 5.0, graine)
    sol = Sol([ter])
    _depart(sol, 0, -27, 0, coll)
    # puits au centre
    bm = bmesh.new()
    n0 = len(bm.faces)
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8, radius1=1.4, radius2=1.4, depth=1.1,
                          matrix=Matrix.Translation((0, 0, 0.45)))
    for f in list(bm.faces)[n0:]:
        f.material_index = 0
    nouvel_objet("Puits", bm, coll, ["pierre"], tile=2.0)
    # maisons autour de la place
    for (x, y, w, d, h, a) in [(-14, -12, 6, 5, 3, 0), (14, -12, 7, 5, 3.2, 0), (-16, 14, 6, 5, 3, 180), (16, 16, 6.5, 5, 3.4, 180),
                               (-26, 0, 5, 6, 3, 270)]:
        maison(coll, (x, y), w, d, h, a, nom="Maison", sol=sol)
    # clôtures le long du chemin d'entrée
    for p1, p2 in [((-5, -26), (-5, -17)), ((5, -26), (5, -17)), ((-5, -15), (-5, -9.5)), ((5, -15), (5, -9.5))]:
        bmc = cloture(coll, p1, p2, sol)
        nouvel_objet("Clôture", bmc, coll, ["bois"], tile=2.0)
    # acteurs : jarres, caisses, villageois, cocottes, panneau
    for x, y in [(-11.2, -9.6), (-10.2, -9.9), (17.8, -9.4), (-19.5, 11.5), (19.5, 18.5)]:
        poser_acteur("Jarre", x, y, sol.hauteur(x, y), 0, coll)
    for x, y in [(-10.6, -9.2), (18.8, -9.6), (-12.9, 11.6)]:
        poser_acteur("Caisse", x, y, sol.hauteur(x, y), 15, coll)
    for x, y, a in [(-3, -3, 40), (4.5, 3, 200), (1, 10, 90), (-6, 5, 300)]:
        poser_acteur("Kokiri", x, y, sol.hauteur(x, y), a, coll)
    for x, y in [(-18, -6), (12, 9), (-8, 18)]:
        poser_acteur("Cocotte", x, y, sol.hauteur(x, y), 0, coll)
    poser_acteur("Panneau", 2.5, -24, sol.hauteur(2.5, -24), 200, coll)
    ligne = [Vector(p) for c in chemins for p in c]

    def loin_des_maisons(x, y):
        return math.hypot(x, y) > 10 and all(proche_ligne(Vector((x, y)), densifier(c, 2.0))[0] > 4 for c in chemins)
    eparpiller([ter], "arbres", 12, graine, filtre=lambda x, y: loin_des_maisons(x, y) and
               min(math.hypot(x - mx, y - my) for mx, my in ((-14, -12), (14, -12), (-16, 14), (16, 16), (-26, 0))) > 8, coll=coll)
    eparpiller([ter], "buissons", 10, graine + 1, filtre=lambda x, y: loin_des_maisons(x, y) and
               min(math.hypot(x - mx, y - my) for mx, my in ((-14, -12), (14, -12), (-16, 14), (16, 16), (-26, 0))) > 6, coll=coll)
    return ter


def modele_montagne(coll, graine=8):
    taille, n = 64.0, 36
    b = Bruit(graine)
    axe = lambda y: 8.0 * math.sin(y / 11.0)            # le canyon serpente du sud (y = -30) au nord (y = +30)
    chemin = [(axe(y), y) for y in range(-31, 32, 2)]
    lig = densifier(chemin, 1.5)
    long_cum = [0.0]
    for a, c in zip(lig, lig[1:]):
        long_cum.append(long_cum[-1] + (c - a).length)
    total = long_cum[-1]

    def h(x, y):
        d, i, t = proche_ligne(Vector((x, y)), lig)
        s = (long_cum[i] + t * (long_cum[i + 1] - long_cum[i])) / total
        # fond du canyon : monte doucement de 0 à 6 m (le sentier), puis plateau en haut
        fond = 6.4 * smooth(s * 1.15 - 0.05)
        demi = 5.5 - 1.0 * s
        mur = smooth((d - demi) / 3.2)                     # falaise : ~9 m en 3 m
        haut = 9.5 + 3.0 * b.fbm(x / 9 + 2, y / 9 + 5, 3)
        return fond + mur * (haut + 0.5 * b.fbm(x / 3 + 8, y / 3, 2))
    ter = creer_terrain("Canyon", taille, n, h, (0, 0, 0), coll, "pierre")
    # la plateforme en hauteur au bout du sentier : un grand rond bien plat
    bout = chemin[-5]
    plateau(ter, bout, 6.5, 9.5, Sol([ter]).hauteur(*bout))
    # le fond du canyon en sable, le sentier en terre, le haut des plateaux en herbe, la roche sur les pentes raides
    bm = bmesh.new()
    bm.from_mesh(ter.data)
    bm.normal_update()
    i_sable, i_terre, i_herbe, i_pierre = (index_materiau(ter, r) for r in ("sable", "terre", "herbe", "pierre"))
    for f in bm.faces:
        c = f.calc_center_median()
        d = proche_ligne(Vector((c.x, c.y)), lig)[0]
        if f.normal.z > 0.72:
            f.material_index = i_terre if d < 1.9 else (i_sable if d < 6.5 else i_herbe)
        else:
            f.material_index = i_pierre
    bm.to_mesh(ter.data)
    bm.free()
    finir_terrain(ter)
    # plateforme en hauteur tout au bout du sentier
    bordure_monde(ter, 5.0, graine)
    sol = Sol([ter])
    _depart(sol, chemin[0][0], chemin[0][1] + 2.0, 0, coll)
    fin = chemin[-4]
    poser_acteur("Panneau", chemin[2][0] + 3.0, chemin[2][1], sol.hauteur(chemin[2][0] + 3.0, chemin[2][1]), 160, coll)

    def sur_fond(x, y):
        return proche_ligne(Vector((x, y)), lig)[0] > 2.6
    # quelques rochers dans le canyon (hors du sentier) et des arbres tout en haut
    eparpiller([ter], "rochers", 14, graine, filtre=lambda x, y: sur_fond(x, y) and proche_ligne(Vector((x, y)), lig)[0] < 6, coll=coll)
    eparpiller([ter], "arbres", 14, graine + 1, filtre=lambda x, y: proche_ligne(Vector((x, y)), lig)[0] > 9, coll=coll)
    eparpiller([ter], "buissons", 10, graine + 2, filtre=lambda x, y: proche_ligne(Vector((x, y)), lig)[0] > 7, coll=coll)
    poser_acteur("Coffre (quart de cœur)", fin[0] + 1.5, fin[1] + 0.5, sol.hauteur(fin[0] + 1.5, fin[1] + 0.5), 180, coll)
    return ter


MODELE_FONCTIONS = {"prairie": modele_prairie, "lac": modele_lac, "foret": modele_foret, "village": modele_village,
                    "montagne": modele_montagne}


def vider_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for me in list(bpy.data.meshes):
        if me.users == 0:
            bpy.data.meshes.remove(me)


def construire_modele(cle, coll=None):
    """construit le modèle de départ `cle` dans la salle `coll` (la scène doit être vide). -> message"""
    fn = MODELE_FONCTIONS.get(cle)
    if fn is None:
        return "Modèle inconnu."
    coll = coll or _salle1()
    fn(coll)
    n = sum(t for _, t in triangles_par_salle())
    return f"Modèle « {PM.MODELES[cle][0]} » construit : {n} triangles."


# ================================================================================ tracés et zones dessinés à la souris
# (tout ce bloc se teste sans interface : les opérateurs modaux plus bas ne font que récolter les points du tracé)
def aire_signee(c):
    return 0.5 * sum(c[i][0] * c[(i + 1) % len(c)][1] - c[(i + 1) % len(c)][0] * c[i][1] for i in range(len(c)))


def dans_polygone(x, y, c):
    dedans, j = False, len(c) - 1
    for i in range(len(c)):
        xi, yi = c[i]
        xj, yj = c[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            dedans = not dedans
        j = i
    return dedans


def dist_contour(x, y, c):
    """distance du point au bord du contour fermé"""
    best = 1e18
    for i in range(len(c)):
        ax, ay = c[i]
        bx, by = c[(i + 1) % len(c)]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / l2))
        d = (x - ax - dx * t) ** 2 + (y - ay - dy * t) ** 2
        if d < best:
            best = d
    return math.sqrt(best)


def dist_signee(x, y, c):
    """> 0 dans le contour (distance au bord), < 0 dehors"""
    d = dist_contour(x, y, c)
    return d if dans_polygone(x, y, c) else -d


def boite_contour(c):
    xs, ys = [p[0] for p in c], [p[1] for p in c]
    return min(xs), max(xs), min(ys), max(ys)


def centre_contour(c):
    x0, x1, y0, y1 = boite_contour(c)
    return (x0 + x1) / 2, (y0 + y1) / 2


def rayon_interieur(c):
    """plus grande distance au bord à l'intérieur du contour (= rayon du plus gros cercle qui y tient)"""
    x0, x1, y0, y1 = boite_contour(c)
    pas = max(1.0, max(x1 - x0, y1 - y0) / 70.0)
    best, y = 0.0, y0
    while y <= y1:
        x = x0
        while x <= x1:
            if dans_polygone(x, y, c):
                best = max(best, dist_contour(x, y, c))
            x += pas
        y += pas
    return best


def contour_propre(pts, pas=2.0):
    """points d'un tracé à la souris -> contour FERMÉ lissé, un point tous les `pas` m ; [] s'il est trop petit (< 12 m²)"""
    q = []
    for a in pts:
        a = (float(a[0]), float(a[1]))
        if not q or math.hypot(a[0] - q[-1][0], a[1] - q[-1][1]) > 0.05:
            q.append(a)
    if len(q) > 1 and math.hypot(q[0][0] - q[-1][0], q[0][1] - q[-1][1]) < 0.05:
        q.pop()
    if len(q) < 3 or abs(aire_signee(q)) < 12.0:
        return []
    c = [(p.x, p.y) for p in reechantillonner(q + [q[0]], pas)]
    if len(c) > 1 and math.hypot(c[0][0] - c[-1][0], c[0][1] - c[-1][1]) < 0.5 * pas:
        c.pop()
    for _ in range(2):    # adoucit les tremblements de la main (moyenne 1-2-1)
        c = [((c[i - 1][0] + 2 * c[i][0] + c[(i + 1) % len(c)][0]) / 4, (c[i - 1][1] + 2 * c[i][1] + c[(i + 1) % len(c)][1]) / 4)
             for i in range(len(c))]
    return c if len(c) >= 3 and abs(aire_signee(c)) >= 12.0 else []


def decaler_contour(c, delta):
    """contour décalé de `delta` m vers l'extérieur (négatif = vers l'intérieur)"""
    n = len(c)
    sens = 1.0 if aire_signee(c) > 0 else -1.0
    out = []
    for i in range(n):
        a, b = c[i - 1], c[(i + 1) % n]
        tx, ty = b[0] - a[0], b[1] - a[1]
        L = math.hypot(tx, ty) or 1.0
        out.append((c[i][0] + sens * ty / L * delta, c[i][1] - sens * tx / L * delta))
    return out


def _soulever_autour(pts, zs, bord, c, h_cible, marge=4.0):
    """relève (en douceur) les sommets plus bas que h_cible dans la boîte du contour : une boîte d'eau est un rectangle"""
    x0, x1, y0, y1 = boite_contour(c)
    n = 0
    for i, p in enumerate(pts):
        if i in bord or zs[i] >= h_cible:
            continue
        dx = max(x0 - p.x, 0.0, p.x - x1)
        dy = max(y0 - p.y, 0.0, p.y - y1)
        d = math.hypot(dx, dy)
        if d < marge and not dans_polygone(p.x, p.y, c):
            zs[i] += (h_cible - zs[i]) * (1.0 - smooth(d / marge))
            n += 1
    return n


def _coef_rive(prof_tot):
    """c tel que smooth(c) = NIVEAU_EAU / prof_tot : où (en part de la pente) la cuvette passe sous l'eau"""
    cible = NIVEAU_EAU / prof_tot
    lo, hi = 0.0, 1.0
    for _ in range(30):
        m = (lo + hi) / 2
        if smooth(m) < cible:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


def creuser_lac_zone(ob, contour, profondeur=2.0, coll=None):
    """Lac qui suit un CONTOUR dessiné : profondeur selon la distance au bord, rive en pente douce (~30°), au moins 1,5 m d'eau
    au centre, l'eau commence au contour dessiné. Un lac trop étroit est élargi. -> (objet eau, niveau, profondeur, élargi ?)"""
    profondeur = max(PROFONDEUR_MIN, profondeur)
    prof_tot = profondeur + NIVEAU_EAU
    Lb = 2.5 * prof_tot                      # largeur de la pente de la rive
    c_rive = _coef_rive(prof_tot)
    rin = rayon_interieur(contour)
    decal = max(c_rive * Lb, Lb + 1.5 - rin)   # le contour dessiné est dilaté de (decal - c_rive*Lb) si le lac est trop étroit
    elargi = decal - c_rive * Lb > 0.3
    F = max(5.0, 0.8 * Lb)                   # largeur de la rive qui rejoint le terrain d'origine
    pts = sommets(ob)
    dedans = [p for p in pts if dist_signee(p.x, p.y, contour) > 0]
    cx, cy = centre_contour(contour)
    h0 = sum(p.z for p in dedans) / len(dedans) if dedans else Sol([ob]).hauteur(cx, cy)
    surface = h0 - NIVEAU_EAU
    fond = surface - profondeur
    bord = en_bordure(ob)
    zs, es = [], []
    for i, p in enumerate(pts):
        e = dist_signee(p.x, p.y, contour) + decal
        es.append(e)
        z = p.z
        if i not in bord:
            if e > 0:
                z = h0 - (h0 - fond) * smooth(e / Lb)
            elif e > -F:
                z = mix(z, h0, 1.0 - smooth(-e / F))
        zs.append(z)
    # la surface de l'eau : le contour dilaté, juste assez grand pour que son bord se cache sous la rive
    eau_c = decaler_contour(contour, decal - 0.5 * c_rive * Lb)
    _soulever_autour(pts, zs, bord, eau_c, h0 + 0.02)
    ecrire_z(ob, zs)
    i_sable = index_materiau(ob, "sable")
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for f in bm.faces:
        ce = f.calc_center_median()
        if dist_signee(ce.x, ce.y, contour) + decal > -2.0 and cle_materiau(ob, f.material_index) != "eau":
            f.material_index = i_sable
    bm.to_mesh(ob.data)
    bm.free()
    finir_terrain(ob)
    bm = bmesh.new()
    liste = eau_c if aire_signee(eau_c) > 0 else eau_c[::-1]
    vs = [bm.verts.new((x, y, surface)) for x, y in liste]
    try:
        bm.faces.new(vs)
        bmesh.ops.triangulate(bm, faces=list(bm.faces), ngon_method="EAR_CLIP")
    except ValueError:
        for f in list(bm.faces):
            bm.faces.remove(f)
        m = bm.verts.new((*centre_contour(liste), surface))
        for k in range(len(vs)):
            bm.faces.new((m, vs[k], vs[(k + 1) % len(vs)]))
    eau = nouvel_objet("Eau lac", bm, coll or collection_cible(ob), ["eau"], tile=6.0, ombre=False)
    return eau, surface, profondeur, elargi


def montagne_zone(ob, contour, hauteur=6.0, graine=1, pente_max_deg=34.0):
    """relief qui suit une ZONE : le terrain monte depuis le bord (pente <= ~38°) jusqu'à un sommet / plateau.
    -> (hauteur réelle, limitée ?)"""
    t = math.tan(math.radians(pente_max_deg))
    rin = rayon_interieur(contour)
    larg = 1.5 * hauteur / t              # largeur de pente nécessaire
    limitee = larg > rin
    if limitee:
        larg = max(rin, 1.0)
        hauteur = larg * t / 1.5
    b = Bruit(graine)
    pts = sommets(ob)
    bord = en_bordure(ob)
    zs = []
    for i, p in enumerate(pts):
        sd = dist_signee(p.x, p.y, contour)
        if sd <= 0 or i in bord:
            zs.append(p.z)
            continue
        irreg = 1.0 + 0.1 * b.fbm(p.x / 6.0, p.y / 6.0, 2)
        zs.append(p.z + hauteur * smooth(sd / larg) * irreg)
    ecrire_z(ob, zs)
    pentes_auto(ob)
    finir_terrain(ob)
    return hauteur, limitee


def aplanir_zone(ob, contour, niveau=None):
    """met la zone à plat (hauteur moyenne) avec une rive douce autour : place de village, clairière. -> niveau"""
    pts = sommets(ob)
    sds = [dist_signee(p.x, p.y, contour) for p in pts]
    dedans = [p.z for p, s in zip(pts, sds) if s > 0]
    cx, cy = centre_contour(contour)
    if niveau is None:
        niveau = sum(dedans) / len(dedans) if dedans else Sol([ob]).hauteur(cx, cy)
    ecart = max([abs(p.z - niveau) for p, s in zip(pts, sds) if s > -12] + [0.0])
    F = min(20.0, max(5.0, 2.2 * ecart))
    bord = en_bordure(ob)
    zs = []
    for i, (p, s) in enumerate(zip(pts, sds)):
        if i in bord or s <= -F:
            zs.append(p.z)
        else:
            zs.append(mix(p.z, niveau, 1.0 - smooth(-s / F)) if s <= 0 else niveau)
    ecrire_z(ob, zs)
    finir_terrain(ob)
    return niveau


def peindre_zone(ob, contour, role):
    """donne le type de sol `role` à toutes les cases dont le centre est dans le contour. -> nombre de cases"""
    i_mat = index_materiau(ob, role)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    n = 0
    for f in bm.faces:
        c = f.calc_center_median()
        if dist_signee(c.x, c.y, contour) > -0.7 and (role == "eau" or cle_materiau(ob, f.material_index) != "eau"):
            f.material_index = i_mat
            n += 1
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    return n


def aire_zone(contour):
    return abs(aire_signee(contour))


def falaise_ligne(points, hauteur=5.0, graine=1, coll=None, sol=None):
    """mur rocheux qui suit un tracé : une suite de blocs irréguliers (enfoncés dans le sol) en UN seul objet"""
    ech = reechantillonner(points, 3.5)
    if len(ech) < 2:
        return None
    sol = sol or Sol()
    b = Bruit(graine)
    bm = bmesh.new()
    for a, c in zip(ech, ech[1:]):
        L = (c - a).length
        ang = math.atan2(c.y - a.y, c.x - a.x)
        m = (a + c) / 2
        zs = [sol.hauteur(*p) for p in (a, c, m)]
        z0, z1 = min(zs), max(zs)
        n0 = len(bm.faces)
        boite(bm, (m.x, m.y, z0 - 1.0), (L + 0.9, 2.8, hauteur + 1.0 + (z1 - z0)), 0, nu=2.6, sans_dessous=True, angle=ang)
        pieces = list(bm.faces)[n0:]
        cen = sum((f.calc_center_median() for f in pieces), Vector()) / len(pieces)
        bm.normal_update()
        for f in pieces:
            if (f.calc_center_median() - cen).dot(f.normal) < 0:
                f.normal_flip()
        for v in {v for f in pieces for v in f.verts}:
            if v.co.z > z0 - 0.5:
                v.co.x += 0.4 * b.fbm(v.co.x / 3.0 + 9, v.co.y / 3.0 + 4, 2)
                v.co.y += 0.4 * b.fbm(v.co.x / 3.0 + 2, v.co.z / 3.0 + 7, 2)
                if v.co.z > z0 + hauteur + (z1 - z0) - 0.3:
                    v.co.z += 0.6 * b.fbm(v.co.x / 2.0, v.co.y / 2.0, 2)
    return nouvel_objet("Falaise", bm, coll or collection_cible(), ["pierre"], tile=4.0)


# ---------------------------------------------------------------------------------------------- générer (appelé à « Entrée »)
TRACES = [("riviere", "Rivière", "Creuse un lit avec de l'eau le long du tracé"),
          ("chemin", "Chemin", "Peint une bande de terre le long du tracé"),
          ("falaises", "Ligne de falaises", "Un mur rocheux qui suit le tracé")]
ZONES = [("lac", "Lac", "Une cuvette pleine d'eau qui a la forme dessinée"),
         ("montagne", "Montagne / plateau", "Le terrain monte à l'intérieur de la zone"),
         ("foret", "Forêt", "Des arbres (ou buissons, rochers) dans la zone"),
         ("sol", "Type de sol", "Peint herbe, sable, pierre, glace, lave... dans la zone"),
         ("aplanir", "Aplanir", "Met la zone à plat (place de village)")]
CLICS = [("lac", "Lac rond", "Un lac rond"), ("colline", "Colline", "Une bosse ronde"), ("falaise", "Falaise", "Un mur rocheux"),
         ("rocher", "Rocher", ""), ("arbre", "Arbre", ""), ("buisson", "Buisson", ""), ("coffre", "Coffre", ""),
         ("panneau", "Panneau", ""), ("villageois", "Villageois", ""), ("depart", "Départ de Link", "Là où Link apparaît")]
NOMS_TRACES = {k: n for k, n, _ in TRACES}
NOMS_ZONES = {k: n for k, n, _ in ZONES}
NOMS_CLICS = {k: n for k, n, _ in CLICS}

REGLAGES = {"largeur": 6.0, "profondeur": 2.0, "hauteur": 6.0, "graine": 1, "nombre": 0, "categorie": "arbres", "sol": "sable"}


def _reglages(r=None):
    d = dict(REGLAGES)
    d.update(r or {})
    return d


def generer_trace(type_, traits, reglages=None, ter=None):
    """génère l'élément `type_` (riviere, chemin, falaises) le long de chaque tracé (liste de points x, y). -> message"""
    r = _reglages(reglages)
    traits = [t for t in traits if len(t) >= 2 and sum((Vector(a) - Vector(b)).length for a, b in zip(t, t[1:])) >= 3.0]
    if not traits:
        return "Le tracé est vide (ou trop court) : rien n'a été fait."
    ter = ter or cible_terrain()
    n = 0
    if type_ == "riviere":
        for t in traits:
            n += len(creer_riviere(ter, t, max(4.0, r["largeur"]), max(PROFONDEUR_MIN, r["profondeur"])))
        resynchroniser_acteurs()
        return f"Rivière creusée le long du tracé ({n} morceaux d'eau)."
    if type_ == "chemin":
        for t in traits:
            n += peindre_chemin(ter, t, max(1.0, r["largeur"]))
        return f"Chemin peint le long du tracé ({n} cases de terre)."
    if type_ == "falaises":
        for k, t in enumerate(traits):
            ob = falaise_ligne(t, max(2.0, r["hauteur"]), r["graine"] + k, collection_cible(ter), Sol([ter]))
            n += len(ob.data.polygons) * 2 if ob else 0
        return f"Ligne de falaises posée ({n} triangles environ)."
    return "Type de tracé inconnu."


def generer_zone(type_, contours, reglages=None, ter=None):
    """génère l'élément `type_` (lac, montagne, foret, sol, aplanir) dans chaque zone dessinée (liste de points x, y). -> message"""
    r = _reglages(reglages)
    zones = [c for c in (contour_propre(z) for z in contours) if c]
    if not zones:
        return "La zone est vide (ou trop petite) : rien n'a été fait."
    ter = ter or cible_terrain()
    msg = []
    for k, c in enumerate(zones):
        if type_ == "lac":
            eau, surface, prof, elargi = creuser_lac_zone(ter, c, r["profondeur"])
            msg.append(f"Lac creusé : {prof:.1f} m d'eau" + (" (zone trop étroite : lac élargi pour pouvoir nager)" if elargi else ""))
        elif type_ == "montagne":
            h, limitee = montagne_zone(ter, c, r["hauteur"], r["graine"] + k)
            msg.append(f"Relief de {h:.1f} m" + (" (hauteur limitée : la pente doit rester praticable, dessine une zone plus large)" if limitee else ""))
        elif type_ == "foret":
            nb = int(r["nombre"]) or max(3, min(120, int(aire_zone(c) / 35)))
            crees, m = eparpiller([ter], r["categorie"], nb, r["graine"] + k, zone=c)
            msg.append(m)
        elif type_ == "sol":
            msg.append(f"{peindre_zone(ter, c, r['sol'])} cases peintes en « {r['sol']} »")
        elif type_ == "aplanir":
            msg.append(f"Zone aplanie à {aplanir_zone(ter, c):.1f} m de hauteur")
        else:
            return "Type de zone inconnu."
    if type_ in ("lac", "montagne", "aplanir"):
        resynchroniser_acteurs()
    return " ; ".join(msg) + "."


# ---------------------------------------------------------------------------------------------- placer au clic
def preset_clic(cle, taille=1.0):
    """nom du preset d'acteur pour un élément à placer au clic (la taille choisit entre petit et grand)"""
    return {"rocher": "Pierre" if taille < 1.0 else "Gros rocher", "buisson": "Buisson" if taille < 1.4 else "Gros buisson",
            "arbre": "Petit arbre" if taille < 0.7 else ("Arbre moyen" if taille < 1.4 else "Arbre"), "coffre": "Coffre (rubis bleu)",
            "panneau": "Panneau", "villageois": "Kokiri"}.get(cle)


def placer_element(cle, x, y, taille=1.0, cap_deg=0.0, graine=1, ter=None):
    """pose UN élément (lac, colline, falaise, arbre, coffre, départ de Link...) à l'endroit x, y du terrain. -> message"""
    ter = ter or cible_terrain()
    coll = collection_cible(ter)
    if cle == "lac":
        eau, surface, prof, rayon = creuser_lac(ter, (x, y), max(5.0, 8.0 * taille), 2.0, graine)
        resynchroniser_acteurs()
        return f"Lac posé ({prof:.1f} m d'eau)."
    if cle == "colline":
        h, limitee = montagne(ter, (x, y), max(4.0, 10.0 * taille), 4.0 * taille, graine)
        resynchroniser_acteurs()
        return f"Colline de {h:.1f} m posée."
    sol = Sol([ter])
    z = sol.hauteur(x, y)
    if cle == "falaise":
        falaise((x, y), z, max(3.0, 10.0 * taille), 5.0, graine, math.radians(cap_deg), coll)
        return "Falaise posée."
    if cle == "depart":
        ajouter_depart(coll, (x, y, z + 0.03), cap_deg)
        return "Départ de Link posé."
    nom = preset_clic(cle, taille)
    if nom is None or poser_acteur(nom, x, y, z, cap_deg, coll) is None:
        return f"« {NOMS_CLICS.get(cle, cle)} » n'est pas disponible dans ce lieu."
    return f"{nom} posé."


class Instantane:
    """photo du terrain et des acteurs : pour le Ctrl+Z du mode « placer au clic »"""

    def __init__(self, ter):
        self.ter = ter.name
        self.noms = {o.name for o in bpy.context.scene.objects}
        self.zs = [v.co.z for v in ter.data.vertices]
        self.mats = [p.material_index for p in ter.data.polygons]
        self.acteurs = {o.name: (o.get("soh_preset"), tuple(o.location), float(o.get("soh_cap", 0.0)),
                                 o.users_collection[0].name if o.users_collection else None) for o in acteurs_existants()}

    def restaurer(self):
        for o in list(bpy.context.scene.objects):
            if o.name not in self.noms:
                bpy.data.objects.remove(o, do_unlink=True)
        ter = bpy.data.objects.get(self.ter)
        if ter is not None and len(ter.data.vertices) == len(self.zs):
            ecrire_z(ter, self.zs)
            for p, m in zip(ter.data.polygons, self.mats):
                p.material_index = m
            finir_terrain(ter)
        presents = {o.name for o in bpy.context.scene.objects}
        for nom, (preset_, loc, cap, coll) in self.acteurs.items():
            if nom not in presents and preset_:
                poser_acteur(preset_, *loc, cap, bpy.data.collections.get(coll) if coll else None)
            elif nom in presents:
                bpy.data.objects[nom].location = loc


# ================================================================================ boutons « dessiner » (opérateurs modaux)
def _declarer_proprietes():
    """réglages du panneau (gardés dans la fenêtre Blender, pas dans le fichier)"""
    P, WM = bpy.props, bpy.types.WindowManager
    WM.soh_pay_trace = P.EnumProperty(name="Tracé", items=TRACES, default="riviere")
    WM.soh_pay_zone = P.EnumProperty(name="Zone", items=ZONES, default="lac")
    WM.soh_pay_clic = P.EnumProperty(name="Élément", items=CLICS, default="arbre")
    WM.soh_pay_largeur_riv = P.FloatProperty(name="Largeur de la rivière (m)", default=8.0, min=4.0, max=30.0)
    WM.soh_pay_largeur_chemin = P.FloatProperty(name="Largeur du chemin (m)", default=3.2, min=1.0, max=12.0)
    WM.soh_pay_profondeur = P.FloatProperty(name="Profondeur de l'eau (m, 1,5 mini)", default=2.0, min=1.5, max=6.0)
    WM.soh_pay_hauteur = P.FloatProperty(name="Hauteur (m)", default=6.0, min=2.0, max=25.0)
    WM.soh_pay_graine = P.IntProperty(name="Graine au hasard", default=1, min=0, max=9999)
    WM.soh_pay_nombre = P.IntProperty(name="Nombre d'arbres (0 = selon la taille)", default=0, min=0, max=150)
    WM.soh_pay_categorie = P.EnumProperty(name="Quoi", items=[(k, v[0], "") for k, v in PM.CATEGORIES.items()], default="arbres")
    WM.soh_pay_sol = P.EnumProperty(name="Type de sol", items=[(k, n, a) for k, n, a in PM.PEINTURE], default="sable")
    WM.soh_pay_taille = P.FloatProperty(name="Taille", default=1.0, min=0.3, max=4.0)
    WM.soh_pay_curseur = P.BoolProperty(name="Outils au curseur 3D", default=False)


try:
    _declarer_proprietes()
except Exception as _e:   # pragma: no cover
    print("[SohModder] réglages du paysage :", _e)


def reglages_panneau(type_=""):
    """réglages choisis dans le panneau -> dict pour generer_trace / generer_zone"""
    wm = bpy.context.window_manager
    return {"largeur": wm.soh_pay_largeur_chemin if type_ == "chemin" else wm.soh_pay_largeur_riv, "profondeur": wm.soh_pay_profondeur,
            "hauteur": wm.soh_pay_hauteur, "graine": wm.soh_pay_graine, "nombre": wm.soh_pay_nombre,
            "categorie": wm.soh_pay_categorie, "sol": wm.soh_pay_sol}


def _undo(message):
    """un pas d'annulation (Ctrl+Z) avec un nom clair"""
    try:
        bpy.ops.ed.undo_push(message=message)
    except Exception:
        pass


VERBES = {"riviere": ("de la rivière", "creuser"), "chemin": ("du chemin", "peindre"), "falaises": ("de la ligne de falaises", "poser le mur"),
          "lac": ("du lac", "creuser"), "montagne": ("de la montagne", "soulever"), "foret": ("de la forêt", "planter"),
          "sol": ("de la zone à peindre", "peindre"), "aplanir": ("de la zone à aplanir", "aplanir")}


def _dessiner_texte(etat):
    """message affiché en gros en haut de la vue 3D pendant le dessin"""
    try:
        import blf
        if bpy.context.area is None or bpy.context.area.as_pointer() != etat["ptr"]:
            return
        reg = bpy.context.region
        # en BAS de la vue, centré : en haut il passerait sous la barre d'outils (texte illisible)
        blf.size(0, 20)
        larg, _ = blf.dimensions(0, etat["texte"])
        blf.enable(0, blf.SHADOW)
        blf.shadow(0, 5, 0.0, 0.0, 0.0, 0.9)
        blf.shadow_offset(0, 2, -2)
        blf.color(0, 1.0, 0.9, 0.3, 1.0)
        blf.position(0, max(16, (reg.width - larg) / 2), 36, 0)
        blf.draw(0, etat["texte"])
        blf.disable(0, blf.SHADOW)
    except Exception:
        pass


class _ModalPaysage(bpy.types.Operator):
    """base des outils « dessiner » : la vue 3D reste utilisable (on peut tourner, zoomer), seuls Entrée, Échap et Ctrl+Z sont pris"""
    bl_options = {"REGISTER"}
    mode = ""

    # ---- ouverture
    def invoke(self, context, event):
        area = context.area
        if area is None or area.type != "VIEW_3D":
            self.report({"WARNING"}, "Lance cet outil depuis la vue 3D de Blender (panneau SohModder).")
            return {"CANCELLED"}
        self.area = area
        self.region = next((r for r in area.regions if r.type == "WINDOW"), context.region)
        self.rv3d = area.spaces.active.region_3d
        self.courbe = self.vue = self.tool_settings = None
        self.etat = {"texte": "", "ptr": area.as_pointer()}
        self.mode_clics = False
        self.points_clic = []
        self.handler = None
        if context.mode != "OBJECT":
            try:
                bpy.ops.object.mode_set(mode="OBJECT")
            except Exception:
                pass
        self.sel = [o.name for o in context.selected_objects]
        self.actif = context.view_layer.objects.active.name if context.view_layer.objects.active else None
        ter = cible_terrain()
        self.nom_ter = ter.name
        try:
            if self.mode != "clic":
                self._preparer_dessin(context, ter)
            self._message(context, self._texte_debut())
            self.handler = bpy.types.SpaceView3D.draw_handler_add(_dessiner_texte, (self.etat,), "WINDOW", "POST_PIXEL")
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._nettoyer(context)
            self.report({"ERROR"}, f"Impossible de lancer le dessin : {e}")
            return {"CANCELLED"}
        context.window_manager.modal_handler_add(self)
        area.tag_redraw()
        return {"RUNNING_MODAL"}

    def _avec_vue(self, context):
        return context.temp_override(window=context.window, area=self.area, region=self.region)

    def _message(self, context, texte):
        self.etat["texte"] = texte
        try:
            self.area.header_text_set(texte)
            context.workspace.status_text_set(texte)
        except Exception:
            pass
        self.area.tag_redraw()

    def _texte_debut(self):
        return ""

    # ---- préparation du dessin : vue de dessus, courbe vide, outil « dessiner »
    def _preparer_dessin(self, context, ter):
        rv = self.rv3d
        self.vue = (rv.view_perspective, rv.view_location.copy(), rv.view_rotation.copy(), rv.view_distance)
        for o in context.selected_objects:
            o.select_set(False)
        ter.select_set(True)
        context.view_layer.objects.active = ter
        with self._avec_vue(context):
            bpy.ops.view3d.view_axis(type="TOP")
            bpy.ops.view3d.view_selected(use_all_regions=False)
        rv.view_perspective = "ORTHO"
        ter.select_set(False)
        cu = bpy.data.curves.new("Tracé SohModder", "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth = 0.12
        ob = bpy.data.objects.new("Tracé SohModder", cu)
        ob.show_in_front = True
        collection_cible(ter).objects.link(ob)
        self.courbe = ob.name
        context.view_layer.objects.active = ob
        ob.select_set(True)
        self.mode_clics = True
        try:
            with self._avec_vue(context):
                bpy.ops.object.mode_set(mode="EDIT")
                bpy.ops.wm.tool_set_by_id(name="builtin.draw")
            outil = context.workspace.tools.from_space_view3d_mode("EDIT_CURVE", create=False)
            if outil is None or outil.idname != "builtin.draw":
                raise RuntimeError("outil de dessin indisponible")
            ps = context.tool_settings.curve_paint_settings
            self.tool_settings = (ps.depth_mode, ps.curve_type, ps.surface_plane)
            ps.depth_mode = "SURFACE"
            ps.surface_plane = "VIEW"
            ps.curve_type = "BEZIER"
            self.mode_clics = False
        except Exception as e:
            print("[SohModder] outil de dessin indisponible, repli sur les clics :", e)
            try:
                if context.mode != "OBJECT":
                    bpy.ops.object.mode_set(mode="OBJECT")
            except Exception:
                pass
            self.mode_clics = True

    # ---- événements
    def modal(self, context, event):
        try:
            return self._modal(context, event)
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._nettoyer(context)
            self.report({"ERROR"}, f"Erreur pendant le dessin : {e}")
            return {"CANCELLED"}

    def _sur_interface(self, event):
        for r in self.area.regions:
            if r.type in ("UI", "TOOLS", "HEADER", "TOOL_HEADER", "NAVIGATION_BAR", "TOOL_PROPS") and r.width > 1 and r.height > 1:
                if r.x <= event.mouse_x < r.x + r.width and r.y <= event.mouse_y < r.y + r.height:
                    return True
        return False

    def _dans_vue(self, event):
        r = self.region
        return r.x <= event.mouse_x < r.x + r.width and r.y <= event.mouse_y < r.y + r.height and not self._sur_interface(event)

    def _rayon(self, event):
        from bpy_extras import view3d_utils
        r = self.region
        p = (event.mouse_x - r.x, event.mouse_y - r.y)
        o = view3d_utils.region_2d_to_origin_3d(r, self.rv3d, p)
        d = view3d_utils.region_2d_to_vector_3d(r, self.rv3d, p)
        ter = bpy.data.objects.get(self.nom_ter)
        return Sol([ter]).rayon(o, d)

    def _modal(self, context, event):
        pressed = event.value == "PRESS"
        if event.type in ("RET", "NUMPAD_ENTER") and pressed:
            return self._valider(context)
        if event.type == "ESC" and pressed:
            return self._valider(context) if self.mode == "clic" else self._annuler(context)
        if event.type == "Z" and pressed and (event.ctrl or event.oskey) and not event.shift:
            self._annuler_dernier(context)
            return {"RUNNING_MODAL"}
        if self.mode == "clic":
            return self._evenement_clic(context, event)
        if getattr(self, "mode_clics", False) and event.type == "LEFTMOUSE" and pressed and self._dans_vue(event):
            r = self._rayon(event)
            if r is not None:
                self._ajouter_point(context, r[0])
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}

    # ---- repli : les clics posent les points d'un tracé
    def _ajouter_point(self, context, loc):
        ob = bpy.data.objects[self.courbe]
        cu = ob.data
        self.points_clic.append((loc.x, loc.y, loc.z + 0.2))
        self._refaire_courbe(cu)

    def _refaire_courbe(self, cu):
        while cu.splines:
            cu.splines.remove(cu.splines[0])
        if self.points_clic:
            sp = cu.splines.new("POLY")
            sp.points.add(len(self.points_clic) - 1)
            for p, (x, y, z) in zip(sp.points, self.points_clic):
                p.co = (x, y, z, 1.0)
        self.area.tag_redraw()

    def _annuler_dernier(self, context):
        ob = bpy.data.objects.get(self.courbe) if self.courbe else None
        if ob is None:
            return
        if getattr(self, "mode_clics", False):
            if self.points_clic:
                self.points_clic.pop()
                self._refaire_courbe(ob.data)
            return
        # mode Édition : on retire le dernier trait (il faut passer par le mode Objet pour modifier la courbe)
        with self._avec_vue(context):
            bpy.ops.object.mode_set(mode="OBJECT")
            if ob.data.splines:
                ob.data.splines.remove(ob.data.splines[-1])
            bpy.ops.object.mode_set(mode="EDIT")

    # ---- fin
    def _quitter_edition(self, context):
        if context.mode != "OBJECT":
            try:
                with self._avec_vue(context):
                    bpy.ops.object.mode_set(mode="OBJECT")
            except Exception:
                pass

    def _recolter(self, context):
        """-> liste de tracés (listes de points x, y) lus sur la courbe dessinée"""
        ob = bpy.data.objects.get(self.courbe) if self.courbe else None
        if ob is None:
            return []
        self._quitter_edition(context)
        pas = 1.0 if self.mode == "zone" else 3.0
        return [t for t in (points_spline(ob, sp, pas) for sp in ob.data.splines) if len(t) >= 2]

    def _nettoyer(self, context):
        if self.handler is not None:
            try:
                bpy.types.SpaceView3D.draw_handler_remove(self.handler, "WINDOW")
            except Exception:
                pass
            self.handler = None
        try:
            self.area.header_text_set(None)
            context.workspace.status_text_set(None)
        except Exception:
            pass
        self._quitter_edition(context)
        if self.tool_settings:
            ps = context.tool_settings.curve_paint_settings
            ps.depth_mode, ps.curve_type, ps.surface_plane = self.tool_settings
            self.tool_settings = None
        if self.vue:
            rv = self.rv3d
            rv.view_perspective, rv.view_location, rv.view_rotation, rv.view_distance = self.vue
            self.vue = None
        if self.courbe:
            ob = bpy.data.objects.get(self.courbe)
            if ob is not None:
                cu = ob.data
                bpy.data.objects.remove(ob, do_unlink=True)
                bpy.data.curves.remove(cu)
            self.courbe = None
        for o in context.view_layer.objects:
            if o.select_get():
                o.select_set(False)
        for n in self.sel:
            if n in bpy.data.objects:
                bpy.data.objects[n].select_set(True)
        if self.actif in bpy.data.objects:
            context.view_layer.objects.active = bpy.data.objects[self.actif]
        self.area.tag_redraw()

    def _annuler(self, context):
        self._nettoyer(context)
        self.report({"INFO"}, "Dessin annulé : rien n'a été changé.")
        return {"CANCELLED"}

    def _valider(self, context):
        traits = self._recolter(context)
        self._nettoyer(context)
        if not traits:
            self.report({"WARNING"}, "Le tracé est vide : dessine d'abord avec la souris (clic gauche maintenu), puis Entrée. Rien n'a été fait.")
            return {"CANCELLED"}
        _undo("Fin du dessin")
        ter = bpy.data.objects.get(self.nom_ter)
        msg, nom = self._generer(traits, ter)
        _undo(nom)
        self.report({"INFO"}, msg + "  [" + _resume_budget() + "]")
        return {"FINISHED"}


class SOH_OT_dessiner_trace(_ModalPaysage):
    bl_idname = "soh.dessiner_trace"
    bl_label = "Dessiner le tracé"
    bl_description = ("Dessine à la souris, vue de dessus, le tracé d'une rivière, d'un chemin ou d'une ligne de falaises. "
                      "Entrée = générer, Échap = annuler, Ctrl+Z = effacer le dernier trait")
    mode = "trace"
    type: bpy.props.EnumProperty(name="Quoi", items=TRACES, default="riviere")

    def _texte_debut(self):
        de, verbe = VERBES[self.type]
        if self.mode_clics:
            return (f"Clique sur le terrain pour poser les points du tracé {de}  |  Entrée = {verbe}  |  Échap = annuler  |  "
                    "Ctrl+Z = enlever le dernier point")
        return (f"Dessine le tracé {de} (clic gauche maintenu)  |  Entrée = {verbe}  |  Échap = annuler  |  "
                "Ctrl+Z = effacer le dernier trait")

    def _generer(self, traits, ter):
        msg = generer_trace(self.type, traits, reglages_panneau(self.type), ter)
        return msg, f"{NOMS_TRACES[self.type]} dessinée"


class SOH_OT_dessiner_zone(_ModalPaysage):
    bl_idname = "soh.dessiner_zone"
    bl_label = "Dessiner la zone"
    bl_description = ("Dessine à la souris, vue de dessus, le contour d'un lac, d'une montagne, d'une forêt, d'une zone de sol à peindre "
                      "ou d'une place à aplanir. Entrée = générer, Échap = annuler, Ctrl+Z = effacer le dernier contour")
    mode = "zone"
    type: bpy.props.EnumProperty(name="Quoi", items=ZONES, default="lac")

    def _texte_debut(self):
        de, verbe = VERBES[self.type]
        if self.mode_clics:
            return (f"Clique sur le terrain pour poser les points du contour {de} (il se ferme tout seul)  |  Entrée = {verbe}  |  "
                    "Échap = annuler  |  Ctrl+Z = enlever le dernier point")
        return (f"Dessine le contour {de} (clic gauche maintenu, reviens près du départ : il se ferme tout seul)  |  Entrée = {verbe}  |  "
                "Échap = annuler  |  Ctrl+Z = effacer le dernier contour")

    def _generer(self, traits, ter):
        msg = generer_zone(self.type, traits, reglages_panneau(self.type), ter)
        return msg, f"{NOMS_ZONES[self.type]} dessiné"


class SOH_OT_placer_clic(_ModalPaysage):
    bl_idname = "soh.placer_clic"
    bl_label = "Cliquer pour placer"
    bl_description = ("Choisis un élément, puis chaque clic gauche sur le terrain le pose à cet endroit. Ctrl+molette ou [ ] = taille, "
                      "R = tourner, Ctrl+Z = annuler le dernier, Entrée ou Échap = fin")
    mode = "clic"
    type: bpy.props.EnumProperty(name="Quoi", items=CLICS, default="arbre")

    def invoke(self, context, event):
        self.taille = max(0.3, min(4.0, context.window_manager.soh_pay_taille))
        self.cap = 0.0
        self.pile = []
        self.graine = context.window_manager.soh_pay_graine
        r = super().invoke(context, event)
        return r

    def _texte_debut(self):
        return (f"Clic gauche = poser : {NOMS_CLICS[self.type]}  |  Ctrl+molette ou [ ] = taille ({self.taille:.1f})  |  R = tourner ({self.cap:.0f}°)  |  "
                f"Ctrl+Z = annuler le dernier  |  Entrée ou Échap = fin  ({len(self.pile)} posé(s))")

    def _evenement_clic(self, context, event):
        pressed = event.value == "PRESS"
        if event.type == "LEFTMOUSE" and pressed and self._dans_vue(event):
            r = self._rayon(event)
            if r is None:
                self.report({"WARNING"}, "Pas de terrain à cet endroit : clique sur le sol.")
                return {"RUNNING_MODAL"}
            ter = bpy.data.objects.get(self.nom_ter)
            snap = Instantane(ter)
            self.graine += 1
            msg = placer_element(self.type, r[0].x, r[0].y, self.taille, self.cap, self.graine, ter)
            self.pile.append(snap)
            self._message(context, self._texte_debut())
            self.report({"INFO"}, msg)
            return {"RUNNING_MODAL"}
        changement = 0
        if event.type in ("WHEELUPMOUSE", "WHEELDOWNMOUSE") and event.ctrl:
            changement = 1 if event.type == "WHEELUPMOUSE" else -1
        elif event.type in ("RIGHT_BRACKET", "LEFT_BRACKET") and pressed:
            changement = 1 if event.type == "RIGHT_BRACKET" else -1
        if changement and self._dans_vue(event):
            self.taille = max(0.3, min(4.0, self.taille * (1.15 if changement > 0 else 1 / 1.15)))
            self._message(context, self._texte_debut())
            return {"RUNNING_MODAL"}
        if event.type == "R" and pressed:
            self.cap = (self.cap + (-30.0 if event.shift else 30.0)) % 360
            self._message(context, self._texte_debut())
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}

    def _annuler_dernier(self, context):
        if self.pile:
            self.pile.pop().restaurer()
            self._message(context, self._texte_debut())

    def _valider(self, context):
        n = len(self.pile)
        self._nettoyer(context)
        if n:
            _undo(f"{NOMS_CLICS[self.type]} posé(s) au clic")
        self.report({"INFO"}, f"{n} élément(s) posé(s).  [" + _resume_budget() + "]")
        return {"FINISHED"}


# ================================================================================ boutons Blender
def _curseur():
    return bpy.context.scene.cursor.location.copy()


def _sortir_edition():
    """les outils travaillent hors du mode édition ; renvoie True s'il faut y retourner après"""
    if bpy.context.mode == "EDIT_MESH":
        bpy.ops.object.mode_set(mode="OBJECT")
        return True
    return False


def _revenir_edition(ancien):
    if ancien and bpy.context.object is not None:
        bpy.ops.object.mode_set(mode="EDIT")


def _resume_budget():
    t = triangles_par_salle()
    return " ; ".join(f"{n} : {k} triangles" for n, k in t)


def _items_presets(self, context):
    global _CACHE_PRESETS
    cfg = config() or {}
    _CACHE_PRESETS = [(p["nom"], p["nom"], "") for p in cfg.get("presets", [])] or [("-", "(aucun acteur)", "")]
    return _CACHE_PRESETS


_CACHE_PRESETS = []


class _Outil(bpy.types.Operator):
    """base : une boîte de réglages, puis l'action (les outils sont aussi appelables sans boîte : bpy.ops.soh.xxx())"""
    bl_options = {"REGISTER", "UNDO"}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def fin(self, msg, niveau="INFO"):
        self.report({niveau}, msg + "  [" + _resume_budget() + "]")
        return {"FINISHED"}


class SOH_OT_terrain_collines(_Outil):
    bl_idname = "soh.terrain_collines"
    bl_label = "Terrain à collines"
    bl_description = "Crée un terrain de collines douces au curseur 3D (bords à hauteur 0 pour se raccorder aux autres terrains)"
    taille: bpy.props.FloatProperty(name="Taille (m)", default=72.0, min=20.0, max=100.0)
    hauteur: bpy.props.FloatProperty(name="Hauteur des collines (m)", default=3.0, min=0.0, max=12.0)
    graine: bpy.props.IntProperty(name="Graine au hasard", default=1, min=0, max=9999)

    def execute(self, context):
        ancien = _sortir_edition()
        c = _curseur()
        ob = collines(self.taille, self.hauteur, self.graine, collection_cible(), (c.x, c.y, c.z))
        for o in context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        _revenir_edition(ancien)
        return self.fin(f"Terrain de {self.taille:.0f} m créé ({len(ob.data.polygons) * 2} triangles).")


class SOH_OT_lac(_Outil):
    bl_idname = "soh.creuser_lac"
    bl_label = "Creuser un lac"
    bl_description = "Creuse une cuvette lisse au curseur 3D dans le terrain sélectionné (ou un terrain neuf) et pose l'eau : Link peut nager"
    rayon: bpy.props.FloatProperty(name="Rayon (m)", default=12.0, min=5.0, max=40.0)
    profondeur: bpy.props.FloatProperty(name="Profondeur de l'eau (m, 1,5 mini pour nager)", default=2.0, min=1.5, max=6.0)
    graine: bpy.props.IntProperty(name="Graine (forme de la rive)", default=1, min=0, max=9999)

    def execute(self, context):
        ancien = _sortir_edition()
        ter = cible_terrain()
        c = _curseur()
        eau, surface, prof, rayon = creuser_lac(ter, (c.x, c.y), self.rayon, self.profondeur, self.graine)
        resynchroniser_acteurs()
        _revenir_edition(ancien)
        extra = f" (rayon porté à {rayon:.1f} m : la rive doit rester en pente douce)" if rayon > self.rayon + 0.05 else ""
        return self.fin(f"Lac creusé : eau de {prof:.1f} m de profondeur.{extra}")


class SOH_OT_riviere(_Outil):
    bl_idname = "soh.riviere"
    bl_label = "Rivière"
    bl_description = ("Creuse un lit de rivière avec de l'eau le long de la courbe Bézier sélectionnée (Ajouter > Courbe > Bézier), "
                      "ou en ligne droite par défaut")
    largeur: bpy.props.FloatProperty(name="Largeur (m)", default=8.0, min=4.0, max=30.0)
    profondeur: bpy.props.FloatProperty(name="Profondeur de l'eau (m, 1,5 mini)", default=1.8, min=1.5, max=6.0)

    def execute(self, context):
        ancien = _sortir_edition()
        courbe = next((o for o in context.selected_objects if o.type == "CURVE"), None)
        ter = cible_terrain()
        if courbe is not None:
            pts = points_courbe(courbe)
        else:
            c = _curseur()
            xs = [v.x for v in sommets(ter)]
            pts = [(min(xs), c.y), (max(xs), c.y)]
        if len(pts) < 2:
            self.report({"WARNING"}, "La courbe n'a pas assez de points.")
            return {"CANCELLED"}
        eaux = creer_riviere(ter, pts, self.largeur, self.profondeur)
        resynchroniser_acteurs()
        _revenir_edition(ancien)
        return self.fin(f"Rivière creusée ({len(eaux)} morceaux d'eau).")


class SOH_OT_montagne(_Outil):
    bl_idname = "soh.montagne"
    bl_label = "Montagne / colline"
    bl_description = "Fait une bosse ronde au curseur 3D dans le terrain sélectionné (la pente reste praticable)"
    rayon: bpy.props.FloatProperty(name="Rayon (m)", default=14.0, min=4.0, max=40.0)
    hauteur: bpy.props.FloatProperty(name="Hauteur (m)", default=6.0, min=0.5, max=25.0)
    graine: bpy.props.IntProperty(name="Graine (forme)", default=1, min=0, max=9999)

    def execute(self, context):
        ancien = _sortir_edition()
        ter = cible_terrain()
        c = _curseur()
        h, limitee = montagne(ter, (c.x, c.y), self.rayon, self.hauteur, self.graine)
        resynchroniser_acteurs()
        _revenir_edition(ancien)
        extra = f" (hauteur limitée à {h:.1f} m : au-delà Link glisserait ; élargis la montagne pour monter plus haut)" if limitee else ""
        return self.fin(f"Bosse de {h:.1f} m.{extra}")


class SOH_OT_falaise(_Outil):
    bl_idname = "soh.falaise"
    bl_label = "Falaise"
    bl_description = "Pose un mur rocheux irrégulier au curseur 3D (enfoncé dans le sol)"
    longueur: bpy.props.FloatProperty(name="Longueur (m)", default=12.0, min=3.0, max=60.0)
    hauteur: bpy.props.FloatProperty(name="Hauteur (m)", default=5.0, min=2.0, max=20.0)
    graine: bpy.props.IntProperty(name="Graine (forme)", default=1, min=0, max=9999)
    angle: bpy.props.FloatProperty(name="Angle (degrés)", default=0.0, min=-360.0, max=360.0)

    def execute(self, context):
        c = _curseur()
        z = Sol().hauteur(c.x, c.y, c.z)
        ob = falaise((c.x, c.y), z, self.longueur, self.hauteur, self.graine, math.radians(self.angle))
        return self.fin(f"Falaise posée ({len(ob.data.polygons) * 2} triangles environ).")


class SOH_OT_bordure(_Outil):
    bl_idname = "soh.bordure_monde"
    bl_label = "Bordure du monde"
    bl_description = "Entoure le terrain de falaises : Link ne peut plus tomber du bord du monde"
    hauteur: bpy.props.FloatProperty(name="Hauteur des falaises (m)", default=5.0, min=3.0, max=15.0)
    graine: bpy.props.IntProperty(name="Graine (forme)", default=1, min=0, max=9999)

    def execute(self, context):
        ancien = _sortir_edition()
        ter = cible_terrain(creer=False)
        if ter is None:
            self.report({"WARNING"}, "Pas de terrain : crée d'abord un « Terrain à collines ».")
            return {"CANCELLED"}
        bordure_monde(ter, self.hauteur, self.graine)
        _revenir_edition(ancien)
        return self.fin("Falaises posées tout autour du terrain.")


class SOH_OT_chemin(_Outil):
    bl_idname = "soh.chemin"
    bl_label = "Chemin"
    bl_description = ("Peint une bande de terre sur le terrain : le long de la courbe sélectionnée, ou entre les 2 objets sélectionnés, "
                      "sinon de l'entrée de Link au curseur 3D")
    largeur: bpy.props.FloatProperty(name="Largeur (m)", default=3.2, min=1.0, max=12.0)

    def execute(self, context):
        ancien = _sortir_edition()
        sel = list(context.selected_objects)
        courbe = next((o for o in sel if o.type == "CURVE"), None)
        ter = cible_terrain()
        if courbe is not None:
            pts = points_courbe(courbe, 2.0)
        else:
            autres = sorted((o for o in sel if o is not ter and o.type in ("EMPTY", "MESH") and not o.get("soh_terrain")),
                            key=lambda o: o.name)
            c = _curseur()
            if len(autres) >= 2:
                pts = [(o.location.x, o.location.y) for o in autres[:2]]
            else:
                dep = departs_existants()
                a = (dep[0].location.x, dep[0].location.y) if dep else (c.x, c.y)
                b = (c.x, c.y)
                pts = [a, b] if math.hypot(a[0] - b[0], a[1] - b[1]) > 3.0 else [b, (b[0], b[1] + 25.0)]
        n = peindre_chemin(ter, pts, self.largeur)
        _revenir_edition(ancien)
        return self.fin(f"Chemin peint ({n} cases de terre).")


class SOH_OT_peindre_sol(_Outil):
    bl_idname = "soh.peindre_sol"
    bl_label = "Peindre le type de sol"
    bl_description = "Les cases sélectionnées (mode Édition, clic sur les faces) prennent la texture ET le comportement : herbe, sable, pierre, glace..."
    type: bpy.props.EnumProperty(name="Type de sol", items=[(k, n, a) for k, n, a in PM.PEINTURE])

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        ancien = _sortir_edition()
        n = 0
        for ob in context.selected_objects:
            if ob.type == "MESH":
                n += peindre_selection(ob, self.type)
        _revenir_edition(ancien)
        if n == 0:
            self.report({"WARNING"}, "Aucune case sélectionnée : passe en mode Édition (Tab), choisis des faces, puis reclique.")
            return {"CANCELLED"}
        return self.fin(f"{n} cases peintes en « {self.type} ».")


class SOH_OT_eparpiller(_Outil):
    bl_idname = "soh.eparpiller"
    bl_label = "Éparpiller des acteurs"
    bl_description = ("Pose au hasard des arbres, buissons, rochers ou touffes d'herbe sur le terrain sélectionné (ou sur les cases "
                      "sélectionnées), posés sur le sol et loin de l'eau, des chemins et de l'entrée de Link")
    categorie: bpy.props.EnumProperty(name="Quoi", items=[(k, v[0], "") for k, v in PM.CATEGORIES.items()], default="arbres")
    nombre: bpy.props.IntProperty(name="Combien", default=20, min=1, max=150)
    graine: bpy.props.IntProperty(name="Graine au hasard", default=1, min=0, max=9999)

    def execute(self, context):
        ancien = _sortir_edition()
        cibles = [o for o in context.selected_objects if o.type == "MESH" and (o.get("soh_terrain") or o.name == "Sol")]
        if not cibles:
            t = cible_terrain(creer=False)
            cibles = [t] if t is not None else []
        if not cibles:
            self.report({"WARNING"}, "Pas de terrain : sélectionne-en un.")
            return {"CANCELLED"}
        crees, msg = eparpiller(cibles, self.categorie, self.nombre, self.graine)
        _revenir_edition(ancien)
        return self.fin(msg + ".")


class SOH_OT_lisser(_Outil):
    bl_idname = "soh.lisser_relief"
    bl_label = "Lisser"
    bl_description = "Adoucit le relief des cases sélectionnées (sinon de tout le terrain)"
    force: bpy.props.FloatProperty(name="Force", default=0.6, min=0.05, max=1.0)
    passes: bpy.props.IntProperty(name="Passes", default=2, min=1, max=10)

    def execute(self, context):
        ancien = _sortir_edition()
        ter = cible_terrain(creer=False)
        if ter is None:
            self.report({"WARNING"}, "Pas de terrain.")
            return {"CANCELLED"}
        n = lisser(ter, self.force, self.passes)
        resynchroniser_acteurs()
        _revenir_edition(ancien)
        return self.fin(f"{n} points adoucis.")


class SOH_OT_poser_sol(bpy.types.Operator):
    bl_idname = "soh.poser_au_sol"
    bl_label = "Poser au sol"
    bl_description = "Pose les objets et acteurs sélectionnés sur le terrain juste en dessous d'eux"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        n = poser_au_sol([o for o in context.selected_objects if not o.get("soh_terrain")])
        self.report({"INFO"}, f"{n} objet(s) posé(s) au sol.")
        return {"FINISHED"}


class SOH_OT_acteur_lieu(_Outil):
    bl_idname = "soh.acteur_lieu"
    bl_label = "Ajouter un acteur"
    bl_description = "Ajoute un arbre, un coffre, un villageois... au curseur 3D (posé sur le sol)"
    quoi: bpy.props.EnumProperty(name="Acteur", items=_items_presets)

    def execute(self, context):
        c = _curseur()
        z = Sol().hauteur(c.x, c.y, c.z)
        ob = poser_acteur(self.quoi, c.x, c.y, z, 0.0, collection_cible())
        if ob is None:
            self.report({"WARNING"}, "Acteur inconnu.")
            return {"CANCELLED"}
        return {"FINISHED"}


class SOH_OT_modele(bpy.types.Operator):
    bl_idname = "soh.appliquer_modele"
    bl_label = "Remplacer par un modèle de départ"
    bl_description = "ATTENTION : efface tout le lieu et le remplace par un paysage prêt à jouer (Prairie, Lac, Forêt, Village, Montagne)"
    bl_options = {"REGISTER", "UNDO"}
    modele: bpy.props.EnumProperty(name="Modèle", items=[(k, v[0], v[2]) for k, v in PM.MODELES.items() if k != "vide"],
                                   default="prairie")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        self.layout.label(text="Tout le contenu du lieu sera EFFACÉ (Ctrl+Z pour annuler).", icon="ERROR")
        self.layout.prop(self, "modele")
        self.layout.label(text=PM.MODELES[self.modele][2])

    def execute(self, context):
        if context.mode == "EDIT_MESH":
            bpy.ops.object.mode_set(mode="OBJECT")
        vider_scene()
        coll = _salle1()
        msg = construire_modele(self.modele, coll)
        self.report({"INFO"}, msg + "  Ctrl+S pour exporter.")
        return {"FINISHED"}


CLASSES = (SOH_OT_terrain_collines, SOH_OT_lac, SOH_OT_riviere, SOH_OT_montagne, SOH_OT_falaise, SOH_OT_bordure, SOH_OT_chemin,
           SOH_OT_peindre_sol, SOH_OT_eparpiller, SOH_OT_lisser, SOH_OT_poser_sol, SOH_OT_acteur_lieu, SOH_OT_modele,
           SOH_OT_dessiner_trace, SOH_OT_dessiner_zone, SOH_OT_placer_clic)


def dessiner(layout):
    """section « Paysage » du panneau SohModder — Lieu"""
    wm = bpy.context.window_manager
    b = layout.box()
    b.label(text="Paysage", icon="WORLD")
    # budget de triangles en direct
    for nom, n in triangles_par_salle():
        r = b.row()
        if n > PM.SEUIL_ROUGE:
            r.alert = True
            r.label(text=f"{nom} : {n} triangles (TROP : coupe en salles)", icon="CANCEL")
        elif n > PM.SEUIL_VERT:
            r.label(text=f"{nom} : {n} triangles (limite proche)", icon="ERROR")
        else:
            r.label(text=f"{nom} : {n} triangles", icon="CHECKMARK")
    b.label(text=f"(vise moins de {PM.BUDGET_TRIANGLES} par salle)")

    # --- Tracés : rivière, chemin, falaises
    t = b.box()
    t.label(text="Tracés : dessine une ligne", icon="CURVE_PATH")
    t.prop(wm, "soh_pay_trace", text="")
    k = wm.soh_pay_trace
    if k == "riviere":
        t.prop(wm, "soh_pay_largeur_riv")
        t.prop(wm, "soh_pay_profondeur")
    elif k == "chemin":
        t.prop(wm, "soh_pay_largeur_chemin")
    else:
        t.prop(wm, "soh_pay_hauteur")
    r = t.row()
    r.scale_y = 1.6
    r.operator("soh.dessiner_trace", text="Dessiner le tracé", icon="GREASEPENCIL").type = k

    # --- Zones : lac, montagne, forêt, sol, aplanir
    z = b.box()
    z.label(text="Zones : dessine un contour", icon="MESH_CIRCLE")
    z.prop(wm, "soh_pay_zone", text="")
    k = wm.soh_pay_zone
    if k == "lac":
        z.prop(wm, "soh_pay_profondeur")
    elif k == "montagne":
        z.prop(wm, "soh_pay_hauteur")
    elif k == "foret":
        z.prop(wm, "soh_pay_categorie")
        z.prop(wm, "soh_pay_nombre")
    elif k == "sol":
        z.prop(wm, "soh_pay_sol")
    r = z.row()
    r.scale_y = 1.6
    r.operator("soh.dessiner_zone", text="Dessiner la zone", icon="GREASEPENCIL").type = k

    # --- Placer au clic
    c = b.box()
    c.label(text="Placer au clic : un clic = un élément", icon="PIVOT_CURSOR")
    c.prop(wm, "soh_pay_clic", text="")
    c.prop(wm, "soh_pay_taille")
    r = c.row()
    r.scale_y = 1.6
    r.operator("soh.placer_clic", text="Cliquer pour placer", icon="RESTRICT_SELECT_OFF").type = wm.soh_pay_clic
    b.prop(wm, "soh_pay_graine")

    # --- les autres outils : au curseur 3D / à la sélection
    f = b.box()
    f.prop(wm, "soh_pay_curseur", icon="TRIA_DOWN" if wm.soh_pay_curseur else "TRIA_RIGHT", emboss=False)
    if wm.soh_pay_curseur:
        c = f.column(align=True)
        c.label(text="Relief (au curseur 3D) :")
        c.operator("soh.terrain_collines", icon="MESH_GRID")
        c.operator("soh.montagne", icon="LIGHT_AREA")
        c.operator("soh.falaise", icon="MOD_BUILD")
        c.operator("soh.bordure_monde", icon="SELECT_EXTEND")
        c.operator("soh.lisser_relief", icon="MOD_SMOOTH")
        c = f.column(align=True)
        c.label(text="Eau (au curseur / courbe sélectionnée) :")
        c.operator("soh.creuser_lac", icon="MATFLUID")
        c.operator("soh.riviere", icon="CURVE_BEZCURVE")
        c = f.column(align=True)
        c.label(text="Sol et décor :")
        c.operator("soh.chemin", icon="IPO_LINEAR")
        c.operator("soh.peindre_sol", icon="BRUSH_DATA")
        c.operator("soh.eparpiller", icon="OUTLINER_OB_POINTCLOUD")
        c.operator("soh.acteur_lieu", icon="ADD")
        c.operator("soh.poser_au_sol", icon="TRIA_DOWN_BAR")
    b.operator("soh.appliquer_modele", icon="FILE_REFRESH")
