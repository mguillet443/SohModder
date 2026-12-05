"""Script lancé DANS Blender par SohModder pour construire un LIEU (un village, une forêt, un donjon...) :

    blender [lieu.blend] --python blender_lieu.py -- --creer config.json        nouveau lieu
    blender lieu.blend --python blender_lieu.py -- --importer-niveau niveau.fbx  importe un niveau complet (FBX/OBJ/GLB)

Règles :
  - chaque COLLECTION de premier niveau = une SALLE (« Salle 1 », « Salle 2 »...). Les collections dont le nom commence
    par # sont ignorées. Une sous-collection nommée « Collision » contient des murs/sols solides invisibles.
  - le NOM DU MATÉRIAU décide du type de sol : herbe, sable, pierre, eau, lave, vide, echelle, escalade, glace, glissant,
    invisible, sans_collision (voir lieux_regles.py). Ou la propriété personnalisée « soh_collision » sur l'objet.
  - « Entrée n » : flèche (propriété soh_depart = n-1) ; « Sortie » : bloc invisible (soh_sortie) vers un autre lieu ou le jeu ;
    « Passage » : flèche entre deux salles (soh_passage), à poser AU SOL dans l'ouverture (l'ouverture fait 4 m de large max).
  - Ctrl+S exporte tout dans export.json (à côté du .blend) : SohModder le lit.
  - ACTEURS : la source unique est export.json (par salle). Quand SohModder (onglets Scènes / Monde 3D) les modifie, il écrit
    « acteurs_source = sohmod » et un horodatage « acteurs_ts » dans export.json. À l'ouverture du lieu, ou au Ctrl+S si
    SohModder les a modifiés pendant que le .blend était ouvert, les figurines d'acteurs de Blender sont REFAITES depuis
    export.json (au lieu d'écraser le travail fait dans SohModder). Sinon Blender écrit « acteurs_source = blender ».
"""
import json
import math
import os
import sys
import time

import bpy
import bmesh
from mathutils import Vector

# --- projet partagé / autre PC : chemins du .blend recalculés depuis son emplacement
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import blender_portable
    blender_portable.reparer_chemins()
except Exception as _e:  # ne jamais empêcher l'ouverture
    print("[SohModder] chemins :", _e)


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lieux_regles as R  # noqa: E402
import blender_import as bi  # noqa: E402
import blender_paysage as PAY  # noqa: E402
import blender_donjon as DON  # noqa: E402

ECHELLE = 0.01  # unités du jeu -> mètres Blender
_ts_vu = None   # dernier « acteurs_ts » d'export.json que ce Blender connaît (le sien, ou celui qu'il a rechargé)
COULEURS = {"herbe": (0.2, 0.55, 0.15), "sable": (0.85, 0.75, 0.45), "pierre": (0.5, 0.5, 0.5), "eau": (0.1, 0.35, 0.8),
            "lave": (0.9, 0.25, 0.05), "vide": (0.05, 0.05, 0.08), "echelle": (0.55, 0.35, 0.15),
            "echelle_haut": (0.65, 0.45, 0.2), "escalade": (0.2, 0.4, 0.2), "glace": (0.6, 0.85, 0.95),
            "glissant": (0.8, 0.5, 0.7), "invisible": (0.7, 0.7, 0.7), "sans_collision": (0.9, 0.9, 0.5), "sol": (0.6, 0.55, 0.45)}


def vers_jeu(p):
    x, y, z = p
    return (x / ECHELLE, z / ECHELLE, -y / ECHELLE)


def config():
    f = bpy.context.scene.get("soh_lieu")
    return json.load(open(f)) if f and os.path.exists(f) else None


def dossier_lieu():
    f = bpy.context.scene.get("soh_lieu")
    return os.path.dirname(f) if f else os.path.dirname(bpy.data.filepath or ".")


# ================================================================================ salles
def _naturel(nom):
    import re
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", nom)]


def salles_collections():
    """-> liste des collections de premier niveau qui sont des salles (la racine seule si aucune sous-collection)"""
    sc = bpy.context.scene
    cols = sorted((c for c in sc.collection.children if not c.name.startswith("#")), key=lambda c: _naturel(c.name))
    return cols or [sc.collection]


def _parents():
    sc = bpy.context.scene
    par = {}

    def rec(c, top):
        for e in c.children:
            par[e.name] = top if top else e
            rec(e, par[e.name])
    rec(sc.collection, None)
    return par


def salle_de(ob, cols, par):
    """index de la salle d'un objet"""
    for c in ob.users_collection:
        top = par.get(c.name, c)
        if top in cols:
            return cols.index(top)
    return 0


def dans_collision(ob):
    return any(c.name.lower().startswith("collision") for c in ob.users_collection)


# ================================================================================ matériaux
def nom_image_sur(img):
    return "".join(ch if ch.isalnum() else "_" for ch in os.path.splitext(img.name)[0])[:40] or "image"


def preparer_image(img, dossier, cache):
    """image Blender -> (chemin relatif d'un PNG réduit, transparente ?)"""
    if img.name in cache:
        return cache[img.name]
    os.makedirs(os.path.join(dossier, "textures"), exist_ok=True)
    rel = f"textures/{nom_image_sur(img)}.png"
    chemin = os.path.join(dossier, rel)
    transp = False
    try:
        c = img.copy()
        try:
            w, h = c.size
            if w > 128 or h > 128:  # réduction automatique : le jeu n'affichera de toute façon que 64x64 au maximum
                k = 128 / max(w, h)
                c.scale(max(1, int(w * k)), max(1, int(h * k)))
            px = c.pixels[:][3::4]
            transp = bool(len(px)) and min(px) < 0.5
            c.filepath_raw = chemin
            c.file_format = "PNG"
            c.save()
        finally:
            bpy.data.images.remove(c)
    except Exception as e:  # image sans données (fichier manquant)
        print("[SohModder] image illisible :", img.name, e)
        cache[img.name] = (None, False)
        return cache[img.name]
    cache[img.name] = (rel, transp)
    return cache[img.name]


def image_matiere(mat, dossier, cache):
    """matériau Blender -> (chemin d'image relatif ou None, transparent)"""
    img, couleur = bi.image_du_materiau(mat)
    if img is not None:
        return preparer_image(img, dossier, cache)
    if mat is None:
        return None, False
    cle = "couleur:" + mat.name
    if cle not in cache:
        os.makedirs(os.path.join(dossier, "textures"), exist_ok=True)
        rel = f"textures/couleur_{''.join(ch if ch.isalnum() else '_' for ch in mat.name)[:30]}.png"
        try:
            bi._image_unie(couleur, os.path.join(dossier, rel))
            cache[cle] = (rel, False)
        except Exception:
            cache[cle] = (None, False)
    return cache[cle]


def coins_image_vide(ob):
    """Empty « Image » (image de référence) -> 4 coins (monde Blender) + UV, dans l'ordre bas-gauche, bas-droite,
    haut-droite, haut-gauche (même calcul que l'affichage de Blender : le grand côté vaut empty_display_size)"""
    w, h = ob.data.size[:] if ob.data.size[0] and ob.data.size[1] else (1, 1)
    ax, ay = (1.0, h / w) if w >= h else (w / h, 1.0)
    t = ob.empty_display_size
    ox, oy = ob.empty_image_offset[:]
    coins = []
    for u, v in ((0, 0), (1, 0), (1, 1), (0, 1)):
        p = Vector(((ox + u) * ax * t, (oy + v) * ay * t, 0))
        coins.append((ob.matrix_world @ p, (u, v)))
    return coins


def materiau_type(cle):
    """matériau coloré portant le nom du type de sol (créé au besoin)"""
    nom = cle
    mat = bpy.data.materials.get(nom)
    if mat is None:
        mat = bpy.data.materials.new(nom)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        c = COULEURS.get(cle, (0.6, 0.6, 0.6))
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (*c, 1)
        mat.diffuse_color = (*c, 1)
    return mat


# ================================================================================ export
def _tri_pts(ob, f):
    return [list(vers_jeu(ob.matrix_world @ l.vert.co)) for l in f.loops]


def exporter():
    cfg = config() or {}
    dossier = dossier_lieu()
    cols = salles_collections()
    par = _parents()
    dep = bpy.context.evaluated_depsgraph_get()
    cache_img = {}
    salles = [{"nom": c.name if c != bpy.context.scene.collection else "Salle 1", "materiaux": [], "triangles": [], "acteurs": []}
              for c in cols]
    idx_mat = [dict() for _ in cols]
    groupes = {}  # (salle, clé) -> triangles de collision
    eau, departs, sorties, passages = [], [], [], []
    avert = []
    nb_cle = {}
    from mathutils import Vector

    def cap(ob):
        if ob.get("soh_cap") is not None:  # figurine d'acteur : cap en degrés (0 = regarde vers +Y)
            a = math.radians(float(ob["soh_cap"]))
            f = Vector((-math.sin(a), math.cos(a), 0))
        else:
            f = ob.matrix_world.to_3x3() @ Vector((0, 0, 1))  # la flèche = direction du regard
        yaw = int(round(math.atan2(f.x, -f.y) / math.pi * 32768))
        return (yaw + 32768) % 65536 - 32768

    for ob in bpy.context.scene.objects:
        if ob.name.startswith("#") or ob.hide_get() and ob.type == "MESH" and not ob.get("soh_sortie"):
            continue
        s = salle_de(ob, cols, par)
        if ob.get("soh_depart") is not None:
            x, y, z = vers_jeu(ob.matrix_world.translation)
            departs.append({"index": int(ob["soh_depart"]), "nom": ob.name, "salle": s, "x": x, "y": y, "z": z, "ry": cap(ob)})
        elif ob.get("soh_passage"):
            x, y, z = vers_jeu(ob.matrix_world.translation)
            noms = [c.name for c in cols]
            a = ob.get("soh_salle_a", "")
            b = ob.get("soh_salle_b", "")
            if a not in noms or b not in noms:
                avert.append(f"le passage « {ob.name} » relie des salles inconnues ({a} / {b})")
                continue
            passages.append({"nom": ob.name, "salle_a": noms.index(a), "salle_b": noms.index(b), "x": x, "y": y, "z": z,
                             "ry": cap(ob), **DON.infos_porte(ob)})  # porte de donjon : acteur + params en plus
        elif ob.get("soh_acteur") is not None:
            x, y, z = vers_jeu(ob.matrix_world.translation)
            salles[s]["acteurs"].append({"id": int(ob["soh_acteur"]), "x": x, "y": y, "z": z, "rx": int(ob.get("soh_rx", 0)),
                                         "ry": cap(ob), "rz": int(ob.get("soh_rz", 0)), "params": int(ob.get("soh_params", 0)),
                                         "nom": ob.name.split(".")[0]})
        elif ob.type == "MESH" and ob.get("soh_sortie") is not None:
            me = ob.evaluated_get(dep).to_mesh()
            me.calc_loop_triangles()
            tz = [[list(vers_jeu(ob.matrix_world @ me.vertices[i].co)) for i in t.vertices] for t in me.loop_triangles]
            ob.evaluated_get(dep).to_mesh_clear()
            dest = {}
            if ob.get("soh_dest_lieu"):
                dest = {"type": "lieu", "lieu": ob["soh_dest_lieu"], "entree": int(ob.get("soh_dest_entree", 0))}
            elif ob.get("soh_dest_jeu") is not None:
                dest = {"type": "jeu", "entree": int(ob["soh_dest_jeu"])}
            sorties.append({"nom": str(ob["soh_sortie"]), "salle": s, "dest": dest, "triangles": tz})
        elif ob.type == "EMPTY" and ob.empty_display_type == "IMAGE":
            # image de référence : exportée comme un panneau plat texturé (visible, sans collision)
            if ob.hide_get():
                continue
            if ob.data is None:
                avert.append(f"l'image « {ob.name} » n'a pas d'image chargée : ignorée")
                continue
            img, transp = preparer_image(ob.data, dossier, cache_img)
            if img is None:
                avert.append(f"l'image « {ob.name} » ({ob.data.name}) est illisible (fichier introuvable ?) : ignorée")
                continue
            transp = transp and ob.use_empty_image_alpha
            k = (img, transp)
            if k not in idx_mat[s]:
                idx_mat[s][k] = len(salles[s]["materiaux"])
                salles[s]["materiaux"].append({"image": img, "transparent": transp, "nom": ob.data.name})
            c = [{"pos": list(vers_jeu(p)), "uv": list(uv)} for p, uv in coins_image_vide(ob)]
            faces = [(0, 1, 2), (0, 2, 3)]
            if ob.empty_image_side == "DOUBLE_SIDED":  # le jeu ne dessine que l'avant des faces : on ajoute le dos
                faces += [(0, 2, 1), (0, 3, 2)]
            for f in faces:
                salles[s]["triangles"].append({"mat": idx_mat[s][k], "sommets": [dict(c[i]) for i in f]})
            if not any("images de référence" in a for a in avert):
                avert.append("images de référence exportées en panneau dans le jeu (mets « # » devant le nom d'une image "
                             "pour qu'elle reste seulement dans Blender)")
        elif ob.type == "MESH":
            me = ob.evaluated_get(dep).to_mesh()
            bm = bmesh.new()
            bm.from_mesh(me)
            bmesh.ops.triangulate(bm, faces=bm.faces)
            uv = bm.loops.layers.uv.active
            col = bm.loops.layers.color.get("Couleur") or (bm.loops.layers.color.active if bm.loops.layers.color else None)
            col_obj = dans_collision(ob)
            boites = {}
            for f in bm.faces:
                mat = ob.material_slots[f.material_index].material if ob.material_slots and f.material_index < len(ob.material_slots) else None
                cle = R.cle_collision(mat.name if mat else "", ob.get("soh_collision"))
                if col_obj and cle == "sol":
                    cle = "invisible"
                t = R.TYPES[cle]
                nb_cle[cle] = nb_cle.get(cle, 0) + 1
                pts = _tri_pts(ob, f)
                if t["collision"]:
                    groupes.setdefault((s, cle), []).append(pts)
                if cle == "eau":
                    b = boites.setdefault(0, [1e12, -1e12, 1e12, -1e12, -1e12])
                    for p in pts:
                        b[0], b[1] = min(b[0], p[0]), max(b[1], p[0])
                        b[2], b[3] = min(b[2], p[2]), max(b[3], p[2])
                        b[4] = max(b[4], p[1])
                if not t["visible"]:
                    continue
                img, transp = image_matiere(mat, dossier, cache_img)
                k = (img, transp)
                if k not in idx_mat[s]:
                    idx_mat[s][k] = len(salles[s]["materiaux"])
                    salles[s]["materiaux"].append({"image": img, "transparent": transp, "nom": mat.name if mat else "?"})
                sommets = []
                for l in f.loops:
                    p = vers_jeu(ob.matrix_world @ l.vert.co)
                    sv = {"pos": list(p), "uv": list(l[uv].uv) if uv else [0, 0]}
                    if col:
                        sv["col"] = [c * 255 for c in l[col]]
                    sommets.append(sv)
                salles[s]["triangles"].append({"mat": idx_mat[s][k], "sommets": sommets})
            for b in boites.values():
                eau.append({"x": b[0], "y": b[4], "z": b[2], "lx": b[1] - b[0], "lz": b[3] - b[2]})
            bm.free()
            ob.evaluated_get(dep).to_mesh_clear()
    collision = [{"cle": cle, "salle": s, "tris": tris} for (s, cle), tris in sorted(groupes.items())]
    noms_zones = [z["nom"] for z in sorties]
    for n in set(noms_zones):
        if noms_zones.count(n) > 1:
            avert.append(f"deux sorties s'appellent « {n} » : donne-leur des noms différents")
    sorties.sort(key=lambda z: z["nom"])
    out = {"nom": cfg.get("nom", ""), "slug": cfg.get("slug", ""), "salles": salles, "collision": collision, "eau": eau,
           "departs": sorted(departs, key=lambda d: d["index"]), "sorties": sorties, "passages": passages,
           "types_vus": nb_cle, "briques": DON.lister(salle_de, cols, par)}
    # --- acteurs : export.json est la source unique ; si SohModder l'a modifié depuis que ce Blender l'a lu, il gagne
    global _ts_vu
    ancien = _lire_export(dossier)
    externe = bool(ancien) and ancien.get("acteurs_source") == "sohmod" and ancien.get("acteurs_ts") != _ts_vu
    if externe:
        try:  # on garde une copie de ce que Blender avait, au cas où
            json.dump([sl["acteurs"] for sl in salles], open(os.path.join(dossier, "acteurs_blender_avant.json"), "w"))
        except OSError:
            pass
        for r, sl in enumerate(salles):
            if r < len(ancien.get("salles", [])):
                sl["acteurs"] = ancien["salles"][r].get("acteurs", [])
        out["acteurs_source"], out["acteurs_ts"] = "sohmod", ancien.get("acteurs_ts")
    elif ancien and ancien.get("acteurs_source") == "sohmod" and _acteurs_egaux(ancien, salles):
        out["acteurs_source"], out["acteurs_ts"] = "sohmod", ancien.get("acteurs_ts")   # rien changé côté Blender
    else:
        out["acteurs_source"], out["acteurs_ts"] = "blender", time.time_ns()
    _ts_vu = out["acteurs_ts"]
    json.dump(out, open(os.path.join(dossier, "export.json"), "w"))
    if externe:
        resynchroniser_acteurs(out)
    n_tris = sum(len(s["triangles"]) for s in salles)
    if not departs:
        avert.append("pas d'entrée (« Départ de Link ») : ajoute-en une")
    for s in salles:
        if len(s["triangles"]) > 6000:
            avert.append(f"{s['nom']} : {len(s['triangles'])} triangles, c'est trop (vise moins de 4000, ou coupe en salles)")
    if len(salles) > 1 and not passages:
        avert.append("plusieurs salles mais aucun passage pour aller de l'une à l'autre")
    resume = ", ".join(f"{n} {k}" for k, n in sorted(nb_cle.items()) if k != "sol")
    if externe:
        avert.append("les acteurs ont été modifiés dans SohModder : ils remplacent ceux de Blender (copie : "
                     "acteurs_blender_avant.json) ; enregistre à nouveau (Ctrl+S) pour garder les figurines à jour")
    return (f"Lieu exporté : {len(salles)} salle(s), {n_tris} triangles, {len(eau)} boîte(s) d'eau, {len(departs)} entrée(s), "
            f"{len(sorties)} sortie(s), {len(passages)} passage(s)." + (f" Types : {resume}." if resume else "") +
            (" ⚠ " + " ; ".join(avert) if avert else "") + " Dans SohModder : « Tester ce lieu ».")


# ================================================================================ acteurs : synchronisation avec export.json
def _lire_export(dossier):
    try:
        return json.load(open(os.path.join(dossier, "export.json")))
    except (OSError, ValueError):
        return None


def _acteurs_egaux(ancien, salles):
    cles = ("id", "x", "y", "z", "ry", "params")
    a = [[tuple(round(x.get(k, 0)) for k in cles) for x in sl.get("acteurs", [])] for sl in ancien.get("salles", [])]
    b = [[tuple(round(x.get(k, 0)) for k in cles) for x in sl["acteurs"]] for sl in salles]
    return a == b


def resynchroniser_acteurs(exp):
    """Refait toutes les figurines d'acteurs de Blender d'après export.json (une collection = une salle)."""
    for ob in [o for o in bpy.context.scene.objects if o.get("soh_acteur") is not None]:
        bpy.data.objects.remove(ob, do_unlink=True)
    cols = salles_collections()
    presets = (config() or {}).get("presets", [])
    n = 0
    for r, sl in enumerate(exp.get("salles", [])):
        coll = cols[min(r, len(cols) - 1)]
        for a in sl.get("acteurs", []):
            pre = next((p for p in presets if p["id"] == a["id"] and p["params"] == a["params"]), None) or \
                next((p for p in presets if p["id"] == a["id"]), None)
            nom = (pre or {}).get("nom") or str(a.get("nom") or f"Acteur 0x{a['id']:04X}").split(" (")[0]
            ob = bpy.data.objects.new(nom, PAY._figurine(PAY.genre_acteur(nom), PAY.TAILLES.get(nom, 1.0)))
            ob.location = (a["x"] * ECHELLE, -a["z"] * ECHELLE, a["y"] * ECHELLE)
            deg = (a.get("ry", 0) + 32768) / 32768 * 180
            deg = (deg + 180) % 360 - 180
            ob.rotation_euler = (0, 0, math.radians(deg))
            ob["soh_acteur"] = int(a["id"])
            ob["soh_params"] = int(a["params"])
            ob["soh_cap"] = float(deg)
            if a.get("rx"):
                ob["soh_rx"] = int(a["rx"])
            if a.get("rz"):
                ob["soh_rz"] = int(a["rz"])
            coll.objects.link(ob)
            n += 1
    return n


def synchroniser_a_l_ouverture():
    """lieu.blend ouvert : si SohModder a modifié les acteurs depuis le dernier Ctrl+S, on les recharge"""
    global _ts_vu
    exp = _lire_export(dossier_lieu())
    if not exp:
        return
    if exp.get("acteurs_source") == "sohmod":
        n = resynchroniser_acteurs(exp)
        print(f"[SohModder] {n} acteur(s) rechargés depuis SohModder (export.json) : Ctrl+S pour les garder.")
    _ts_vu = exp.get("acteurs_ts")


# ================================================================================ création / import
def _lier(ob, coll):
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    coll.objects.link(ob)


def nouvelle_salle(nom=None):
    sc = bpy.context.scene
    n = len([c for c in sc.collection.children if not c.name.startswith("#")]) + 1
    c = bpy.data.collections.new(nom or f"Salle {n}")
    sc.collection.children.link(c)
    return c


def ajouter_entree(coll, loc=(0, 0, 0)):
    sc = bpy.context.scene
    n = 1 + max([int(o["soh_depart"]) for o in sc.objects if o.get("soh_depart") is not None] + [-1])
    dep = bpy.data.objects.new(f"Entrée {n + 1}", None)
    dep.empty_display_type = "SINGLE_ARROW"
    dep.empty_display_size = 0.6
    dep.rotation_euler = (math.radians(-90), 0, 0)
    dep["soh_depart"] = n
    dep.location = loc
    coll.objects.link(dep)
    return dep


def init_lieu(fichier_config):
    cfg = json.load(open(fichier_config))
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    sc = bpy.context.scene
    sc["soh_lieu"] = fichier_config
    salle = nouvelle_salle("Salle 1")
    if cfg.get("modele", "vide") in PAY.MODELE_FONCTIONS:   # modèle de départ : paysage prêt à jouer
        print("[SohModder]", PAY.construire_modele(cfg["modele"], salle))
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.dirname(fichier_config), "lieu.blend"))
        return
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
    sol = bpy.context.active_object
    sol.name = "Sol"
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.subdivide(number_cuts=7)
    bpy.ops.object.mode_set(mode="OBJECT")
    if cfg.get("texture_sol"):
        appliquer_image(sol, cfg["texture_sol"], 16)
    _lier(sol, salle)
    ajouter_entree(salle, (0, -3, 0))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.dirname(fichier_config), "lieu.blend"))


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
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.cube_project(cube_size=max(0.01, 40 / max(1, repetitions)) if repetitions > 1 else 2.0)
    bpy.ops.object.mode_set(mode="OBJECT")


def importer_niveau(chemin, echelle=1.0):
    """Importe un niveau complet (FBX/OBJ/GLB). Les collections du fichier (sinon les groupes d'objets) deviennent des salles."""
    sc = bpy.context.scene
    avant_cols = set(sc.collection.children)
    try:
        objs = bi.importer_fichier(chemin)
    except bi.ErreurImport as e:
        return f"IMPORT IMPOSSIBLE : {e}"
    meshes = [o for o in objs if o.type == "MESH"]
    if not meshes:
        return "IMPORT : le fichier ne contient aucun objet 3D (maillage)."
    if echelle != 1.0:
        for o in objs:
            if o.parent is None:
                o.scale = (o.scale[0] * echelle, o.scale[1] * echelle, o.scale[2] * echelle)
        bpy.context.view_layer.update()
    nouvelles = [c for c in sc.collection.children if c not in avant_cols and any(o.type == "MESH" for o in c.all_objects)]
    pieces = {}
    if nouvelles:
        for c in nouvelles:
            pieces[c.name] = [o for o in c.all_objects if o.type == "MESH"]
    else:
        for o in objs:
            if o.parent is None and o.type == "EMPTY":
                desc = [d for d in o.children_recursive if d.type == "MESH"]
                if desc:
                    pieces[o.name] = desc
        deja = {id(o) for v in pieces.values() for o in v}
        reste = [o for o in meshes if id(o) not in deja]
        if reste:
            pieces.setdefault("Salle 1", []).extend(reste)
    # on range : une collection de premier niveau par salle
    for c in nouvelles:
        sc.collection.children.unlink(c)
    existantes = [c for c in sc.collection.children if not c.name.startswith("#")]
    sol_depart = bpy.data.objects.get("Sol")  # le sol du lieu neuf ne sert plus : le niveau importé a le sien
    if sol_depart is not None and sol_depart.type == "MESH":
        bpy.data.objects.remove(sol_depart, do_unlink=True)
    vides = [c for c in existantes if not any(o.type == "MESH" for o in c.all_objects)]  # salle vide du lieu neuf : on la réutilise
    for nom, liste in sorted(pieces.items(), key=lambda kv: _naturel(kv[0])):
        nom_salle = nom if nom.lower().startswith("salle") else f"Salle {len(existantes) + 1} ({nom})"
        if vides:
            coll = vides.pop(0)
            coll.name = nom if nom.lower().startswith("salle") else f"Salle {existantes.index(coll) + 1} ({nom})"
        else:
            coll = bpy.data.collections.new(nom_salle)
            sc.collection.children.link(coll)
            existantes.append(coll)
        for o in liste:
            _lier(o, coll)
    # les objets vides parents (groupes) ne servent plus
    for o in objs:
        if o.type == "EMPTY" and not o.users_collection:
            continue
        if o.type == "EMPTY" and not o.get("soh_depart"):
            o.name = "# " + o.name
    # une entrée au milieu du premier sol trouvé
    if not any(o.get("soh_depart") is not None for o in sc.objects):
        dep = bpy.context.evaluated_depsgraph_get()
        bb = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        cx = sum(p.x for p in bb) / len(bb)
        cy = sum(p.y for p in bb) / len(bb)
        zmax = max(p.z for p in bb)
        ok, loc, _n, _i, _o, _m = sc.ray_cast(dep, Vector((cx, cy, zmax + 1)), Vector((0, 0, -1)))
        z = loc.z if ok else min(p.z for p in bb)
        ajouter_entree(existantes[0] if existantes else sc.collection, (cx, cy, z + 0.02))
    texte = f"Niveau importé : {len(meshes)} objets en {len(pieces)} salle(s). Renomme les MATÉRIAUX (herbe, eau, lave...) " \
            f"pour choisir les types de sol, puis Ctrl+S."
    print("[SohModder]", texte)
    sc["soh_message"] = texte
    return texte


# ================================================================================ boutons Blender
_DESTS = []        # gardé en mémoire : Blender exige que la liste d'un menu dynamique reste référencée
_DESTS_ITEMS = []


def toutes_destinations():
    """Mes lieux (lus EN DIRECT dans le dossier du mod : un lieu créé après l'ouverture de Blender apparaît aussi)
    en premier, puis les lieux du jeu."""
    cfg = config() or {}
    ici = os.path.basename(dossier_lieu())
    racine = os.path.dirname(dossier_lieu())
    mes = []
    try:
        for d in sorted(os.listdir(racine)):
            f = os.path.join(racine, d, "lieu.json")
            if d != ici and os.path.exists(f):
                try:
                    nom = json.load(open(f)).get("nom", d)
                except (OSError, ValueError):
                    nom = d
                mes.append({"nom": f"Mon lieu : {nom}", "type": "lieu", "lieu": d, "entree": 0})
    except OSError:
        pass
    vus = {m["lieu"] for m in mes}
    autres = [x for x in cfg.get("destinations", []) if x.get("type") != "lieu" or x.get("lieu") not in vus]
    lieux_cfg = [x for x in autres if x.get("type") == "lieu" and x.get("lieu") != ici]
    jeu = [x for x in autres if x.get("type") != "lieu"]
    return mes + lieux_cfg + jeu


def destinations_items(self, context):
    global _DESTS, _DESTS_ITEMS
    _DESTS = toutes_destinations()
    _DESTS_ITEMS = [(str(i), ("» " if d.get("type") == "lieu" else "") + d["nom"], "") for i, d in enumerate(_DESTS)]
    return _DESTS_ITEMS or [("0", "(aucune)", "")]


def salles_items(self, context):
    return [(c.name, c.name, "") for c in salles_collections()] or [("Salle 1", "Salle 1", "")]


def types_items(self, context):
    return [(k, v["nom"], v["aide"]) for k, v in R.TYPES.items()]


def presets_items(self, context):
    cfg = config() or {}
    return [(str(i), p["nom"], "") for i, p in enumerate(cfg.get("presets", []))] or [("0", "(aucun)", "")]


def collection_active(context):
    c = context.view_layer.active_layer_collection.collection
    return c if c != context.scene.collection or not context.scene.collection.children else salles_collections()[0]


class SOH_OT_salle(bpy.types.Operator):
    bl_idname = "soh.nouvelle_salle"
    bl_label = "Nouvelle salle"
    bl_description = "Ajoute une collection = une salle de plus dans ce lieu"

    def execute(self, context):
        c = nouvelle_salle()
        self.report({"INFO"}, f"« {c.name} » créée : mets-y tes objets (glisse-les dans cette collection)")
        return {"FINISHED"}


class SOH_OT_entree(bpy.types.Operator):
    bl_idname = "soh.nouvelle_entree"
    bl_label = "Entrée (départ de Link)"
    bl_description = "Un endroit où Link peut arriver, au curseur 3D. La flèche = sa direction"

    def execute(self, context):
        ajouter_entree(collection_active(context), context.scene.cursor.location.copy())
        return {"FINISHED"}


class SOH_OT_passage(bpy.types.Operator):
    bl_idname = "soh.passage"
    bl_label = "Passage entre salles"
    bl_description = "Flèche au sol dans l'ouverture entre deux salles : elle pointe vers la salle B. Largeur de l'ouverture : 4 m maximum"
    salle_a: bpy.props.EnumProperty(name="De", items=salles_items)
    salle_b: bpy.props.EnumProperty(name="Vers", items=salles_items)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        ob = bpy.data.objects.new(f"Passage {self.salle_a} → {self.salle_b}", None)
        ob.empty_display_type = "SINGLE_ARROW"
        ob.empty_display_size = 1.0
        ob.rotation_euler = (math.radians(-90), 0, 0)
        ob["soh_passage"] = 1
        ob["soh_salle_a"] = self.salle_a
        ob["soh_salle_b"] = self.salle_b
        ob.location = context.scene.cursor.location
        collection_active(context).objects.link(ob)
        return {"FINISHED"}


class SOH_OT_sortie(bpy.types.Operator):
    bl_idname = "soh.sortie_lieu"
    bl_label = "Zone de sortie"
    bl_description = "Bloc invisible : Link qui marche dedans part vers la destination choisie"
    dest: bpy.props.EnumProperty(name="Vers", items=destinations_items)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        cfg = config() or {}
        dests = _DESTS or toutes_destinations() or [{"nom": "?", "type": "jeu", "entree": 238}]
        d = dests[min(int(self.dest), len(dests) - 1)]
        loc = context.scene.cursor.location
        bpy.ops.mesh.primitive_cube_add(size=1, location=(loc.x, loc.y, loc.z + 1))
        z = context.active_object
        z.scale = (2, 2, 2)
        n = 1 + len([o for o in context.scene.objects if o.get("soh_sortie") is not None])
        z.name = f"Sortie {n} → {d['nom']}"
        z["soh_sortie"] = f"Sortie {n}"
        if d["type"] == "lieu":
            z["soh_dest_lieu"] = d["lieu"]
            z["soh_dest_entree"] = d.get("entree", 0)
        else:
            z["soh_dest_jeu"] = d["entree"]
        z.display_type = "WIRE"
        z.show_name = True
        z.hide_render = True
        _lier(z, collection_active(context))
        return {"FINISHED"}


class SOH_OT_type_sol(bpy.types.Operator):
    bl_idname = "soh.type_sol"
    bl_label = "Appliquer le type de sol"
    bl_description = "Donne aux objets sélectionnés un matériau dont le nom choisit le type de sol (herbe, eau, lave...)"
    type: bpy.props.EnumProperty(name="Type", items=types_items)

    def execute(self, context):
        mat = materiau_type(self.type)
        for ob in context.selected_objects:
            if ob.type == "MESH":
                ob.data.materials.clear()
                ob.data.materials.append(mat)
        return {"FINISHED"}


class SOH_OT_forme(bpy.types.Operator):
    bl_idname = "soh.forme_lieu"
    bl_label = "Forme"
    forme: bpy.props.EnumProperty(items=[("sol", "Sol", ""), ("mur", "Mur", ""), ("bloc", "Bloc", ""), ("escalier", "Escalier", "")])

    def execute(self, context):
        loc = context.scene.cursor.location
        if self.forme == "sol":
            bpy.ops.mesh.primitive_plane_add(size=10, location=loc)
        elif self.forme == "mur":
            bpy.ops.mesh.primitive_cube_add(size=1, location=(loc.x, loc.y, loc.z + 1.5))
            context.active_object.scale = (6, 0.3, 3)
        elif self.forme == "bloc":
            bpy.ops.mesh.primitive_cube_add(size=1, location=(loc.x, loc.y, loc.z + 0.5))
            context.active_object.scale = (2, 2, 1)
        else:
            me = bpy.data.meshes.new("Escalier")
            bm = bmesh.new()
            from mathutils import Matrix
            for i in range(8):
                bmesh.ops.create_cube(bm, size=1, matrix=Matrix.LocRotScale((0, i * 0.35, 0.1 * (i + 1)), None, (2, 0.35, 0.2 * (i + 1))))
            bm.to_mesh(me)
            bm.free()
            ob = bpy.data.objects.new("Escalier", me)
            context.scene.collection.objects.link(ob)
            ob.location = loc
            context.view_layer.objects.active = ob
        _lier(context.active_object, collection_active(context))
        return {"FINISHED"}


class SOH_OT_importer(bpy.types.Operator):
    bl_idname = "soh.importer_niveau"
    bl_label = "Importer un niveau (FBX / OBJ / GLB)"
    bl_description = "Importe un niveau complet : chaque collection (ou groupe) devient une salle"
    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    echelle: bpy.props.FloatProperty(name="Échelle", default=1.0, min=0.0001, soft_max=100)

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        self.report({"INFO"}, importer_niveau(self.filepath, self.echelle))
        return {"FINISHED"}


class SOH_OT_exporter(bpy.types.Operator):
    bl_idname = "soh.exporter_lieu"
    bl_label = "Exporter pour le jeu"

    def execute(self, context):
        self.report({"INFO"}, exporter())
        return {"FINISHED"}


class SOH_PT_lieu(bpy.types.Panel):
    bl_label = "SohModder — Lieu"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SohModder"

    @classmethod
    def poll(cls, context):
        return bool(context.scene.get("soh_lieu"))

    def draw(self, context):
        l = self.layout
        b = l.box()
        b.label(text="Salles (collections)", icon="OUTLINER_COLLECTION")
        b.operator("soh.nouvelle_salle", icon="ADD")
        b.operator("soh.passage", icon="FORWARD")
        b = l.box()
        b.label(text="Décor (au curseur 3D)", icon="MESH_GRID")
        r = b.row(align=True)
        for f, t in (("sol", "Sol"), ("mur", "Mur"), ("bloc", "Bloc"), ("escalier", "Escalier")):
            r.operator("soh.forme_lieu", text=t).forme = f
        b.operator("soh.type_sol", icon="MATERIAL")
        PAY.dessiner(l)
        b = l.box()
        b.label(text="Entrées et sorties", icon="ARMATURE_DATA")
        b.operator("soh.nouvelle_entree")
        b.operator("soh.sortie_lieu", icon="FORWARD")
        b = l.box()
        b.operator("soh.importer_niveau", icon="IMPORT")
        b.operator("soh.exporter_lieu", icon="EXPORT")
        b.label(text="(Ctrl+S exporte aussi)")
        b.label(text="Nom du matériau = type de sol :")
        b.label(text="herbe, eau, lave, vide, echelle, glace...")


CLASSES = (SOH_OT_salle, SOH_OT_entree, SOH_OT_passage, SOH_OT_sortie, SOH_OT_type_sol, SOH_OT_forme, SOH_OT_importer,
           SOH_OT_exporter, SOH_PT_lieu) + PAY.CLASSES + DON.CLASSES


def enregistrer():
    for c in CLASSES:
        try:
            bpy.utils.register_class(c)
        except ValueError:
            pass
    try:
        DON.enregistrer_proprietes()
    except Exception as e:  # déjà enregistrées
        print("[SohModder] donjon :", e)


@bpy.app.handlers.persistent
def apres_sauvegarde(_):
    if bpy.context.scene.get("soh_lieu"):
        print("[SohModder]", exporter())


def demarrer():
    enregistrer()
    if apres_sauvegarde not in bpy.app.handlers.save_post:
        bpy.app.handlers.save_post.append(apres_sauvegarde)
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--creer" in args and not bpy.context.scene.get("soh_lieu"):
        init_lieu(args[args.index("--creer") + 1])
    if not bpy.context.scene.get("soh_lieu") and bpy.data.filepath:  # lieu.blend rouvert : retrouver la config
        f = os.path.join(os.path.dirname(bpy.data.filepath), "config.json")
        if os.path.exists(f):
            bpy.context.scene["soh_lieu"] = f
    if bpy.context.scene.get("soh_lieu") and "--creer" not in args and "--importer-niveau" not in args:
        try:
            synchroniser_a_l_ouverture()
        except Exception as e:  # ne jamais empêcher l'ouverture
            print("[SohModder] synchro des acteurs :", e)
    if "--importer-niveau" in args:
        i = args.index("--importer-niveau")
        opt = dict(a.split("=", 1) for a in args[i + 2:] if "=" in a)
        msg = importer_niveau(args[i + 1], float(opt.get("echelle", 1)))
        if bpy.data.filepath:
            bpy.ops.wm.save_mainfile()


if __name__ == "__main__" or "--python" in " ".join(sys.argv):
    demarrer()
