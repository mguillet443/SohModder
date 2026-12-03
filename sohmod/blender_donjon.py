"""Section « 🏰 Donjon » du panneau SohModder — Lieu : poser des BRIQUES de donjon (porte à clé, interrupteur + porte...).

Importé par blender_lieu.py (qui enregistre CLASSES). Ne PAS importer blender_lieu ici.
Les numéros de drapeaux sont attribués tout seuls (donjons.attribuer) : pas de collision entre briques.
Chaque élément posé porte : soh_brique (n° de brique, ex. B3), soh_brique_type, soh_elem, soh_fn, soh_sw / soh_coffre /
soh_collect. Les éléments d'une même brique sont reliés par une ligne colorée « #lien B3 » (le # = ignoré à l'export)
et portent le même nom de groupe [B3].
"""
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import donjons as D  # noqa: E402
import blender_paysage as PAY  # noqa: E402


def _salles():
    sc = bpy.context.scene
    import re

    def nat(n):
        return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", n)]
    cols = sorted((c for c in sc.collection.children if not c.name.startswith("#")), key=lambda c: nat(c.name))
    return cols or [sc.collection]


def _briques_posees():
    return [o for o in bpy.context.scene.objects if o.get("soh_brique")]


def _utilises():
    u = {"sw": set(), "coffre": set(), "collect": set()}
    for o in _briques_posees():
        for k in u:
            if o.get("soh_" + k) is not None:
                u[k].add(int(o["soh_" + k]))
    return u


def _id_suivant():
    n = 0
    for o in _briques_posees():
        try:
            n = max(n, int(str(o["soh_brique"]).lstrip("B")))
        except ValueError:
            pass
    return f"B{n + 1}"


def _id_acteur(nom):
    return int((PAY.config() or {}).get("acteurs_donjon", {}).get(nom, -1))


def _materiau(cle, couleur):
    mat = bpy.data.materials.get(cle)
    if mat is None:
        mat = bpy.data.materials.new(cle)
        mat.use_nodes = True
        b = mat.node_tree.nodes.get("Principled BSDF")
        if b:
            b.inputs["Base Color"].default_value = (*couleur, 1)
        mat.diffuse_color = (*couleur, 1)
    return mat


def _echelle(nom, loc, cap, coll, couleur):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= 0.7
        v.co.y *= 0.15
        v.co.z *= 3.0
        v.co.z += 1.5
    me = bpy.data.meshes.new(nom)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(_materiau("echelle", (0.55, 0.35, 0.15)))
    ob = bpy.data.objects.new(nom, me)
    ob.location = loc
    ob.rotation_euler = (0, 0, math.radians(cap))
    coll.objects.link(ob)
    return ob


def _decaler(loc, cap_deg, dx, dy):
    a = math.radians(cap_deg)
    droite = Vector((math.cos(a), math.sin(a), 0))
    avant = Vector((-math.sin(a), math.cos(a), 0))
    return Vector(loc) + droite * dx + avant * dy


def _marquer(ob, ident, brique, cle, attr, couleur):
    e = D.ELEMENTS[cle]
    ob["soh_brique"] = ident
    ob["soh_brique_type"] = brique
    ob["soh_elem"] = cle
    ob["soh_fn"] = e["fn"]
    ob["soh_groupe"] = f"{D.BRIQUES[brique][0]} {ident}"
    for k, v in attr.items():
        ob["soh_" + k] = int(v)
    ob.color = (*couleur, 1.0)
    ob.show_name = True


def poser_brique(brique, loc, cap_deg=0.0, coll=None, derriere=None):
    """Pose tous les éléments d'une brique, reliés par les mêmes numéros. -> (liste d'objets, message)"""
    nom_b, _aide, elems = D.BRIQUES[brique]
    coll = coll or PAY.collection_cible()
    attr = D.attribuer(brique, _utilises())
    ident = _id_suivant()
    objs = []
    # le sol sous le curseur : les figurines sont posées à la hauteur donnée
    for cle, dx, dy in elems:
        e = D.ELEMENTS[cle]
        pos = _decaler(loc, cap_deg, dx, dy)
        nom = f"{D.nom_element(cle, attr)} [{ident}]"
        if e.get("kind") == "porte":
            ob = bpy.data.objects.new(nom, None)
            ob.empty_display_type = "SINGLE_ARROW"
            ob.empty_display_size = 1.2
            ob.rotation_euler = (math.radians(-90), 0, math.radians(cap_deg))
            ob["soh_passage"] = 1
            ob["soh_salle_a"] = derriere or next((c.name for c in _salles() if c != coll), coll.name)
            ob["soh_salle_b"] = coll.name
            ob["soh_porte_acteur"] = e["acteur"]
            ob["soh_porte_params"] = D.params_element(cle, attr)
            ob["soh_porte_objets"] = ",".join(e.get("objets", []))
            ob.location = pos
            coll.objects.link(ob)
        elif e.get("kind") == "echelle":
            ob = _echelle(nom, pos, cap_deg, coll, e["couleur"])
        else:
            genre = e.get("genre", "generique")
            ob = bpy.data.objects.new(nom, PAY._figurine(genre, PAY.TAILLES.get(nom, 1.0)))
            ob.location = pos
            ob.rotation_euler = (0, 0, math.radians(cap_deg))
            idx = _id_acteur(e["acteur"])
            if idx < 0:
                bpy.data.objects.remove(ob)
                raise ValueError(f"l'acteur {e['acteur']} est inconnu de cette version de SoH")
            ob["soh_acteur"] = idx
            ob["soh_params"] = D.params_element(cle, attr)
            ob["soh_cap"] = float(cap_deg)
            rz = D.rz_element(cle, attr)
            if rz:
                ob["soh_rz"] = rz
            coll.objects.link(ob)
        _marquer(ob, ident, brique, cle, {k: v for k, v in attr.items() if k in e["besoin"]}, e["couleur"])
        objs.append(ob)
    maj_liens()
    msg = f"« {nom_b} » posée ({ident})" + (" : drapeaux " + ", ".join(f"{k} {v}" for k, v in attr.items()) if attr else "")
    return objs, msg


def maj_liens():
    """redessine une ligne colorée entre les éléments de chaque brique (objets « #lien Bn », ignorés à l'export)"""
    for o in [o for o in bpy.context.scene.objects if o.get("soh_lien")]:
        bpy.data.objects.remove(o, do_unlink=True)
    groupes = {}
    for o in _briques_posees():
        groupes.setdefault(o["soh_brique"], []).append(o)
    for ident, L in groupes.items():
        if len(L) < 2:
            continue
        L.sort(key=lambda o: o.name)
        c0 = L[0].matrix_world.translation.copy() + Vector((0, 0, 0.8))
        pts = [c0] + [o.matrix_world.translation.copy() + Vector((0, 0, 0.8)) for o in L[1:]]
        me = bpy.data.meshes.new(f"#lien {ident}")
        me.from_pydata([tuple(p) for p in pts], [(0, i) for i in range(1, len(pts))], [])
        lien = bpy.data.objects.new(f"#lien {ident}", me)
        lien.display_type = "WIRE"
        lien.show_in_front = True
        lien.hide_render = True
        lien.color = tuple(L[0].color)
        lien["soh_lien"] = ident
        (L[0].users_collection[0] if L[0].users_collection else bpy.context.scene.collection).objects.link(lien)


def lister(salle_de, cols, par):
    """liste des briques posées pour export.json (une entrée par élément)"""
    noms = [c.name for c in cols]
    out = []
    for o in _briques_posees():
        if o.name.startswith("#"):
            continue
        s = salle_de(o, cols, par)
        loc = o.matrix_world.translation
        b = {"id": str(o["soh_brique"]), "brique": str(o.get("soh_brique_type", "")), "elem": str(o.get("soh_elem", "")),
             "fn": str(o.get("soh_fn", "")), "nom": o.name.split(" [")[0], "salle": s,
             "x": round(loc.x * 100), "y": round(loc.z * 100), "z": round(-loc.y * 100)}
        for k in ("sw", "coffre", "collect"):
            if o.get("soh_" + k) is not None:
                b[k] = int(o["soh_" + k])
        if o.get("soh_passage"):
            a = o.get("soh_salle_a", "")
            b["salle_b"] = noms.index(a) if a in noms else None
            b["salle"] = noms.index(o.get("soh_salle_b", "")) if o.get("soh_salle_b", "") in noms else s
        out.append(b)
    return out


def infos_porte(ob):
    """champs ajoutés au passage exporté quand c'est une porte de donjon"""
    if ob.get("soh_porte_acteur") is None:
        return {}
    return {"acteur": str(ob["soh_porte_acteur"]), "params": int(ob.get("soh_porte_params", 0)),
            "objets": [x for x in str(ob.get("soh_porte_objets", "")).split(",") if x]}


# ================================================================================ boutons
def _items_briques(self, context):
    return [(k, v[0], v[1]) for k, v in D.BRIQUES.items()]


def _items_derriere(self, context):
    return [(c.name, c.name, "") for c in _salles()]


def _a_une_porte(brique):
    return any(D.ELEMENTS[c].get("kind") == "porte" for c, _x, _y in D.BRIQUES[brique][2])


def _curseur_sol(context):
    c = context.scene.cursor.location.copy()
    try:
        c.z = PAY.Sol().hauteur(c.x, c.y, c.z)
    except Exception:
        pass
    return c


class SOH_OT_donjon_poser(bpy.types.Operator):
    bl_idname = "soh.donjon_poser"
    bl_label = "Poser au curseur 3D"
    bl_description = "Pose la brique choisie au curseur 3D"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        wm = context.window_manager
        try:
            _objs, msg = poser_brique(wm.soh_don_brique, _curseur_sol(context), 0.0, PAY.collection_cible(), wm.soh_don_derriere)
        except ValueError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class SOH_OT_donjon_clic(bpy.types.Operator):
    bl_idname = "soh.donjon_clic"
    bl_label = "Poser au clic"
    bl_description = "Chaque clic gauche pose la brique choisie. R = tourner, Entrée ou Échap = fin"

    def invoke(self, context, event):
        area = context.area
        if area is None or area.type != "VIEW_3D":
            self.report({"WARNING"}, "Lance cet outil depuis la vue 3D.")
            return {"CANCELLED"}
        self.area = area
        self.region = next((r for r in area.regions if r.type == "WINDOW"), context.region)
        self.rv3d = area.spaces.active.region_3d
        self.cap = 0.0
        self.n = 0
        self._msg(context)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _msg(self, context):
        t = (f"Clic gauche = poser « {D.BRIQUES[context.window_manager.soh_don_brique][0]} »  |  R = tourner ({self.cap:.0f}°)  |  "
             f"Entrée ou Échap = fin  ({self.n} posée(s))")
        try:
            context.workspace.status_text_set(t)
            self.area.header_text_set(t)
        except Exception:
            pass

    def _fin(self, context):
        try:
            context.workspace.status_text_set(None)
            self.area.header_text_set(None)
        except Exception:
            pass

    def _dans_vue(self, event):
        r = self.region
        if not (r.x <= event.mouse_x < r.x + r.width and r.y <= event.mouse_y < r.y + r.height):
            return False
        for g in self.area.regions:
            if g.type in ("UI", "TOOLS", "HEADER", "TOOL_HEADER", "NAVIGATION_BAR", "TOOL_PROPS") and g.width > 1 and g.height > 1:
                if g.x <= event.mouse_x < g.x + g.width and g.y <= event.mouse_y < g.y + g.height:
                    return False
        return True

    def _point(self, context, event):
        from bpy_extras import view3d_utils
        p = (event.mouse_x - self.region.x, event.mouse_y - self.region.y)
        o = view3d_utils.region_2d_to_origin_3d(self.region, self.rv3d, p)
        d = view3d_utils.region_2d_to_vector_3d(self.region, self.rv3d, p)
        hit, loc, _n, _i, _ob, _m = context.scene.ray_cast(context.evaluated_depsgraph_get(), o, d)
        if hit:
            return loc
        if abs(d.z) > 1e-6:  # sinon : le plan horizontal du curseur
            t = (context.scene.cursor.location.z - o.z) / d.z
            if t > 0:
                return o + d * t
        return None

    def modal(self, context, event):
        pressed = event.value == "PRESS"
        if event.type in ("ESC", "RET", "NUMPAD_ENTER") and pressed:
            self._fin(context)
            return {"FINISHED"}
        if event.type == "RIGHTMOUSE" and pressed and self._dans_vue(event):
            self._fin(context)
            return {"CANCELLED"}
        if event.type == "R" and pressed:
            self.cap = (self.cap + (-45.0 if event.shift else 45.0)) % 360
            self._msg(context)
            return {"RUNNING_MODAL"}
        if event.type == "LEFTMOUSE" and pressed and self._dans_vue(event):
            p = self._point(context, event)
            if p is None:
                self.report({"WARNING"}, "Pas de sol à cet endroit.")
                return {"RUNNING_MODAL"}
            wm = context.window_manager
            try:
                _o, msg = poser_brique(wm.soh_don_brique, p, self.cap, PAY.collection_cible(), wm.soh_don_derriere)
            except ValueError as e:
                self.report({"ERROR"}, str(e))
                return {"RUNNING_MODAL"}
            self.n += 1
            bpy.ops.ed.undo_push(message="Brique de donjon")
            self.report({"INFO"}, msg)
            self._msg(context)
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}


class SOH_OT_donjon_liens(bpy.types.Operator):
    bl_idname = "soh.donjon_liens"
    bl_label = "Mettre à jour les liens"
    bl_description = "Redessine les lignes qui relient les éléments d'une même brique"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        maj_liens()
        return {"FINISHED"}


class SOH_PT_donjon(bpy.types.Panel):
    bl_label = "🏰 Donjon"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SohModder"

    @classmethod
    def poll(cls, context):
        return bool(context.scene.get("soh_lieu"))

    def draw(self, context):
        l = self.layout
        wm = context.window_manager
        b = l.box()
        b.label(text="Briques de donjon", icon="HOME")
        b.prop(wm, "soh_don_brique", text="")
        if wm.soh_don_brique in D.BRIQUES:
            for ligne in _decouper(D.BRIQUES[wm.soh_don_brique][1], 44):
                b.label(text=ligne)
            if _a_une_porte(wm.soh_don_brique):
                b.prop(wm, "soh_don_derriere", text="Salle derrière")
        r = b.row()
        r.scale_y = 1.6
        r.operator("soh.donjon_clic", icon="RESTRICT_SELECT_OFF")
        b.operator("soh.donjon_poser", icon="PIVOT_CURSOR")
        b.operator("soh.donjon_liens", icon="LINKED")
        posees = {}
        for o in _briques_posees():
            posees.setdefault(o["soh_brique"], o.get("soh_groupe", o["soh_brique"]))
        if posees:
            c = b.column(align=True)
            c.label(text=f"{len(posees)} brique(s) posée(s) :")
            for k in sorted(posees, key=lambda s: int(s[1:]) if s[1:].isdigit() else 0):
                c.label(text=str(posees[k]))
        b.label(text="Les numéros de drapeaux sont automatiques.")
        b.label(text="Onglet « Donjons » : énigmes et vérifications.")


def _decouper(texte, n):
    mots, ligne, out = texte.split(), "", []
    for m in mots:
        if len(ligne) + len(m) + 1 > n:
            out.append(ligne)
            ligne = m
        else:
            ligne = (ligne + " " + m).strip()
    return out + ([ligne] if ligne else [])


CLASSES = (SOH_OT_donjon_poser, SOH_OT_donjon_clic, SOH_OT_donjon_liens, SOH_PT_donjon)


def enregistrer_proprietes():
    bpy.types.WindowManager.soh_don_brique = bpy.props.EnumProperty(name="Brique", items=_items_briques)
    bpy.types.WindowManager.soh_don_derriere = bpy.props.EnumProperty(name="Salle derrière la porte", items=_items_derriere)
