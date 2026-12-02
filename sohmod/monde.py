"""Modifier les lieux du jeu en 3D : ajouter des « décors » (morceaux de modèles du jeu) à une salle.

Un décor = une display list (ou un morceau d'elle) copiée avec ses sommets déplacés/tournés/agrandis, ajoutée à la
commande « mesh » (0x0A) de la salle. S'il est « solide », ses triangles sont aussi ajoutés à la collision de la scène.

Fichier du projet : scenes/<scène>/<salle>/monde.json  =  {"ressource": <salle>, "decors": [ {...}, ... ]}
Un décor : {"id", "nom", "dl", "comp" (n° de morceau ou null), "x", "y", "z", "ry" (degrés), "echelle", "solide"}
"""
import json
import math
import struct
from pathlib import Path

import numpy as np

from . import scenes as S
from . import textures as T
from .archive import CODES, TAILLE_ENTETE, Entete
from .modeles import Modeles, _debut_sommets, crc64

FICHIER = "monde.json"
ETENDUS = {0x20, 0x31, 0x32, 0x33, 0x35, 0x36, 0x38}
INTERDITS = {0xDA: "matrices (squelette)", 0xD8: "matrices (squelette)", 0xDE: "appel à un segment",
             0xFD: "texture choisie pendant le jeu", 0xDB: "segments", 0x35: "branchement", 0x36: "matrices",
             0x38: "matrices"}
VT = np.dtype([("x", "<i2"), ("y", "<i2"), ("z", "<i2"), ("f", "<u2"), ("s", "<i2"), ("t", "<i2"),
               ("r", "u1"), ("g", "u1"), ("b", "u1"), ("a", "u1")])


# ================================================================== lecture d'une display list « à plat »
class Plat:
    """Display list dépliée (sous-listes incluses) : commandes + sommets + triangles."""

    def __init__(self):
        self.ops = []        # ("raw", octets) | ("vtx", n, fin, premier, lit) | ("tri", (a, b, c) bruts, n° triangle)
        self.verts = []      # (x, y, z, flag, s, t, r, g, b, a)
        self.tris = []       # (texture, (i, j, k) indices dans verts, éclairé)
        self.ok, self.raison = True, ""
        self._comps = None

    @staticmethod
    def _est_ci(A, tex):
        fmt = struct.unpack_from("<I", A.lire(tex), TAILLE_ENTETE)[0]
        return fmt in (3, 4)

    # -- construction
    def _marche(self, M, dl, actifs, etat):
        A = M.A
        if dl in actifs or dl not in A:
            self.ok, self.raison = False, "display list introuvable"
            return False
        actifs = actifs | {dl}
        data = A.lire(dl)
        k = TAILLE_ENTETE + 1
        while k % 8:
            k += 1
        while k + 8 <= len(data) and self.ok:
            w0, w1 = struct.unpack_from("<II", data, k)
            op = w0 >> 24
            n = 16 if op in ETENDUS else 8
            brut = data[k:k + n]
            suite = struct.unpack_from("<II", data, k + 8) if n == 16 else None
            k += n
            if op in INTERDITS:
                if (etat["tolerant"] == 1 and op == 0xDE) or (etat["tolerant"] is True and op in (0xDA, 0xD8, 0xDE, 0xFD, 0xDB)):
                    if op == 0xFD:
                        etat["tex_prec"], etat["tex"], etat["depuis_image"] = etat["tex"], None, False
                    continue  # pour AFFICHER un lieu, on ignore ce qu'on ne sait pas dessiner
                self.ok, self.raison = False, INTERDITS[op]
                return False
            if op == 0xDF:
                return True
            if op in (0x33, 0x03):
                continue
            if op == 0x31 and suite:
                sous = M.par_hash.get((suite[0] << 32) | suite[1])
                if not sous:
                    self.ok, self.raison = False, "sous-liste introuvable"
                    return False
                self._marche(M, sous, actifs, etat)
                if (w0 >> 16) & 1:
                    return True
                continue
            if op == 0x32 and suite:
                nb, fin = (w0 >> 12) & 0xFF, (w0 >> 1) & 0x7F
                chemin = M.par_hash.get((suite[0] << 32) | suite[1])
                if not chemin or chemin not in A:
                    self.ok, self.raison = False, "sommets introuvables"
                    return False
                arr = etat["cache"].get(chemin)
                if arr is None:
                    d = A.lire(chemin)
                    deb, cnt = _debut_sommets(d)
                    arr = etat["cache"][chemin] = np.frombuffer(d, VT, cnt, deb)
                base = w1 // 16
                part = arr[base:base + nb].tolist()
                premier = len(self.verts)
                self.verts += part
                for i in range(len(part)):
                    if 0 <= fin - nb + i < 64:
                        etat["tampon"][fin - nb + i] = premier + i
                self.ops.append(("vtx", len(part), fin, premier, etat["eclaire"]))
                continue
            if op == 0x20 and suite:
                etat["derniere"] = M.par_hash.get((suite[0] << 32) | suite[1])
                if etat["depuis_image"] or etat["tex"] is None:
                    etat["tex_prec"], etat["tex"] = etat["tex"], etat["derniere"]
                    etat["depuis_image"] = False
            elif op == 0xF0:  # chargement d'une palette : l'image chargée juste avant était la palette
                etat["tlut"] = etat["derniere"]
                etat["tex"] = etat["tex_prec"]
            elif op == 0xD9:
                if (~w0 & 0xFFFFFF) & 0x00020000:
                    etat["eclaire"] = False
                if w1 & 0x00020000:
                    etat["eclaire"] = True
            elif op in (0x05, 0x06, 0x07):
                tris = [((w0 >> 16) & 0xFF, (w0 >> 8) & 0xFF, w0 & 0xFF)]
                if op != 0x05:
                    tris.append(((w1 >> 16) & 0xFF, (w1 >> 8) & 0xFF, w1 & 0xFF))
                etat["depuis_image"] = True
                for t in tris:
                    g = [etat["tampon"][i // 2] for i in t]
                    if all(x is not None for x in g):
                        self.ops.append(("tri", t, len(self.tris)))
                        tex = etat["tex"]
                        if tex and etat["tlut"] and tex in M.A and etat["tlut"] != tex and self._est_ci(M.A, tex):
                            tex = f"{tex}@{etat['tlut']}"
                        self.tris.append((tex, tuple(g), etat["eclaire"]))
                continue
            self.ops.append(("raw", brut))
        return True

    @staticmethod
    def depuis(M, dls, cache=None, tolerant=1):
        """tolerant : 1 = on ignore seulement les appels à des segments (eau animée…) ; True = affichage : on ignore
        tout ce qu'on ne sait pas dessiner ; 0 = refuser"""
        p = Plat()
        etat = {"tolerant": tolerant, "cache": cache if cache is not None else {}, "tampon": [None] * 64, "tex": None, "tex_prec": None, "tlut": None, "derniere": None,
                "eclaire": True, "depuis_image": True}
        for dl in ([dls] if isinstance(dls, str) else dls):
            if not p._marche(M, dl, frozenset(), etat):
                break
        if not p.tris and p.ok:
            p.ok, p.raison = False, "aucun triangle"
        return p

    # -- géométrie
    def positions(self, filtre=None):
        """tableau (n, 3, 3) des triangles (float32) ; filtre = liste d'indices de triangles"""
        v = np.array([(x[0], x[1], x[2]) for x in self.verts], dtype=np.float32).reshape(-1, 3)
        idx = np.array([t[1] for t in self.tris], dtype=np.int64).reshape(-1, 3)
        if filtre is not None:
            idx = idx[np.asarray(list(filtre), dtype=np.int64)]
        return v[idx]

    def composantes(self):
        """Morceaux séparés (triangles qui partagent des sommets), du plus gros au plus petit... dans l'ordre
        stable du 1er triangle. -> liste de listes d'indices de triangles"""
        if self._comps is not None:
            return self._comps
        parent = list(range(len(self.tris)))

        def trouve(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        vu = {}
        for i, (_, g, _) in enumerate(self.tris):
            for j in g:
                v = self.verts[j]
                cle = (v[0], v[1], v[2])
                if cle in vu:
                    a, b = trouve(i), trouve(vu[cle])
                    if a != b:
                        parent[max(a, b)] = min(a, b)
                else:
                    vu[cle] = i
        groupes = {}
        for i in range(len(self.tris)):
            groupes.setdefault(trouve(i), []).append(i)
        self._comps = [groupes[k] for k in sorted(groupes)]
        return self._comps

    def origine(self, filtre=None):
        """point d'accroche d'un décor : centre du dessous (x, y mini, z)"""
        p = self.positions(filtre).reshape(-1, 3)
        if not len(p):
            return (0.0, 0.0, 0.0)
        mn, mx = p.min(0), p.max(0)
        return (float((mn[0] + mx[0]) / 2), float(mn[1]), float((mn[2] + mx[2]) / 2))


def matrice_rot_y(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float64)


# ================================================================== fabrication d'un décor
def fabriquer_dl(plat, filtre, origine, pos, ry, echelle, nom_dl, nom_vtx):
    """-> (octets de la display list, octets des sommets, triangles transformés (n,3,3))
    On garde TOUS les réglages de rendu de la display list d'origine ; seuls les sommets sont remplacés."""
    gardes = None if filtre is None else set(filtre)
    utilises = set()
    for op in plat.ops:
        if op[0] == "tri" and (gardes is None or op[2] in gardes):
            utilises.add(plat.tris[op[2]][1])
    R = matrice_rot_y(ry)
    o = np.array(origine, dtype=np.float64)
    t = np.array(pos, dtype=np.float64)
    sommets = []
    e = bytearray(Entete(CODES["DisplayList"]).octets() + bytes([4]) + bytes(7))

    def cmd(w0, w1=0):
        e.extend(struct.pack("<II", w0 & 0xFFFFFFFF, w1 & 0xFFFFFFFF))

    def cmd_hash(w0, w1, chemin):
        h = crc64(chemin)
        cmd(w0, w1)
        cmd(h >> 32, h & 0xFFFFFFFF)

    cmd_hash(0x33000000, 0xBEEFBEEF, nom_dl)
    # sommets utilisés par chaque chargement (index globaux)
    tous = set()
    for g in utilises:
        tous.update(g)
    for op in plat.ops:
        if op[0] == "raw":
            e.extend(op[1])
        elif op[0] == "vtx":
            _, n, fin, premier, lit = op
            if gardes is not None and not any(premier <= j < premier + n for j in tous):
                continue
            base = len(sommets)
            for j in range(n):
                x, y, z, f, s, tt, r, g, b, a = plat.verts[premier + j]
                p = t + echelle * (R @ (np.array((x, y, z), dtype=np.float64) - o))
                if lit:
                    nrm = R @ np.array([(c - 256 if c > 127 else c) for c in (r, g, b)], dtype=np.float64)
                    r, g, b = (int(round(max(-127, min(127, c)))) & 0xFF for c in nrm)
                sommets.append((max(-32768, min(32767, int(round(p[0])))), max(-32768, min(32767, int(round(p[1])))),
                                max(-32768, min(32767, int(round(p[2])))), f, s, tt, r, g, b, a))
            cmd_hash(0x32000000 | (n << 12) | (fin << 1), base * 16, nom_vtx)
        else:  # triangle
            if gardes is None or op[2] in gardes:
                a, b, c = op[1]
                cmd(0x05000000 | (a << 16) | (b << 8) | c)
    cmd(0xE7000000)
    cmd(0xDF000000)
    vtx = Entete(CODES["Vertex"]).octets() + struct.pack("<I", len(sommets)) + \
        b"".join(struct.pack("<hhhHhhBBBB", *v) for v in sommets)
    pts = plat.positions(filtre).astype(np.float64)
    tr = t + echelle * ((pts.reshape(-1, 3) - o) @ R.T)
    return bytes(e), vtx, tr.reshape(-1, 3, 3)


# ================================================================== commande mesh (0x0A)
def lire_mesh(data, cmd):
    """-> (donnée, type, [entrées]) ; entrée = {"pos": (x,y,z,rayon) ou None, "opa": str, "xlu": str}"""
    L = S.Lecteur(data, cmd["debut"] + 4)
    donnee = L.lire("b")
    typ = L.lire("b")
    if typ == 1:
        return donnee, typ, []
    num = L.lire("b")
    entrees = []
    for _ in range(num):
        poly = L.lire("b")
        pos = L.lire("hhhh") if typ == 2 else None
        entrees.append({"poly": poly, "pos": tuple(pos) if pos else None, "opa": L.chaine(), "xlu": L.chaine()})
    return donnee, typ, entrees


def mesh_en_octets(donnee, typ, entrees):
    def ch(s):
        b = s.encode()
        return struct.pack("<I", len(b)) + b

    b = struct.pack("<ibbb", 0x0A, donnee, typ, len(entrees))
    for en in entrees:
        b += struct.pack("<b", en.get("poly", 0))
        if typ == 2:
            b += struct.pack("<hhhh", *en["pos"])
        b += ch(en["opa"]) + ch(en["xlu"])
    return b


# ================================================================== collision
def lire_collision(data):
    """-> dict(bornes, sommets [(x,y,z)], polys [8 valeurs], types [(a,b)], reste = octets (caméras + eau))"""
    L = S.Lecteur(data, TAILLE_ENTETE)
    bornes = L.lire("hhhhhh")
    n = L.lire("i")
    sommets = [L.lire("hhh") for _ in range(n)]
    n = L.lire("I")
    polys = [list(L.lire("HHHHHHHH")) for _ in range(n)]
    n = L.lire("I")
    types = [L.lire("II") for _ in range(n)]
    return {"entete": data[:TAILLE_ENTETE], "bornes": bornes, "sommets": sommets, "polys": polys, "types": types,
            "reste": data[L.k:]}


def collision_en_octets(c):
    xs = [s[0] for s in c["sommets"]] + [c["bornes"][0], c["bornes"][3]]
    ys = [s[1] for s in c["sommets"]] + [c["bornes"][1], c["bornes"][4]]
    zs = [s[2] for s in c["sommets"]] + [c["bornes"][2], c["bornes"][5]]
    corps = struct.pack("<hhhhhh", min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))
    corps += struct.pack("<i", len(c["sommets"])) + b"".join(struct.pack("<hhh", *s) for s in c["sommets"])
    corps += struct.pack("<I", len(c["polys"])) + b"".join(struct.pack("<HHHHHHHH", *p) for p in c["polys"])
    corps += struct.pack("<I", len(c["types"])) + b"".join(struct.pack("<II", *t) for t in c["types"])
    return c["entete"] + corps + c["reste"]


def triangles_collision(c):
    """(n, 3, 3) float32 des polygones d'une collision lue"""
    if not c["polys"]:
        return np.zeros((0, 3, 3), np.float32)
    v = np.array(c["sommets"], dtype=np.float32).reshape(-1, 3)
    p = np.array([q[1:4] for q in c["polys"]], dtype=np.int64) & 0x1FFF
    p = np.minimum(p, max(0, len(v) - 1))
    return v[p]


def ajouter_a_collision(c, tris, type_sol):
    """ajoute des triangles (n,3,3) à la collision lue. -> nombre de polygones ajoutés"""
    index = {}
    for i, s in enumerate(c["sommets"]):
        index.setdefault(tuple(s), i)
    ajoutes = 0
    for t in tris:
        pts = [tuple(int(round(float(v))) for v in p) for p in t]
        if any(abs(v) > 32767 for p in pts for v in p):
            continue
        ids = []
        for p in pts:
            if p not in index:
                if len(c["sommets"]) >= 8190:  # un polygone ne sait désigner que 13 bits de sommets
                    break
                index[p] = len(c["sommets"])
                c["sommets"].append(p)
            ids.append(index.get(p))
        if len(ids) < 3 or len(set(ids)) < 3:
            continue
        pa, pb, pc = (np.array(c["sommets"][i], dtype=np.float64) for i in ids)
        nrm = np.cross(pb - pa, pc - pa)
        lg = float(np.linalg.norm(nrm))
        if lg < 1e-6:
            continue
        nrm /= lg
        dist = -float(nrm @ pa)
        c["polys"].append([type_sol, ids[0], ids[1], ids[2], *(int(round(x * 0x7FFF)) & 0xFFFF for x in nrm),
                           int(round(dist)) & 0xFFFF])
        ajoutes += 1
    return ajoutes


class Sol:
    """Triangles pour lancer des rayons (tomber au sol, placer à la souris)."""

    def __init__(self, tris):
        self.t = np.asarray(tris, dtype=np.float64).reshape(-1, 3, 3)
        if len(self.t):
            self.mn, self.mx = self.t.min((0, 1)), self.t.max((0, 1))
        else:
            self.mn = self.mx = np.zeros(3)

    def hauteurs(self, x, z):
        """toutes les hauteurs du sol (et des plafonds) au-dessus du point (x, z), triées"""
        t = self.t
        if not len(t):
            return []
        m = (t[:, :, 0].min(1) <= x) & (t[:, :, 0].max(1) >= x) & (t[:, :, 2].min(1) <= z) & (t[:, :, 2].max(1) >= z)
        t = t[m]
        if not len(t):
            return []
        a, b, c = t[:, 0], t[:, 1], t[:, 2]
        d = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
        ok = np.abs(d) > 1e-9
        d = np.where(ok, d, 1)
        l1 = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / d
        l2 = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / d
        l3 = 1 - l1 - l2
        dedans = ok & (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
        y = l1 * a[:, 1] + l2 * b[:, 1] + l3 * c[:, 1]
        return sorted(float(v) for v in y[dedans])

    def sol_sous(self, x, y, z, marge=40):
        """hauteur du sol sous (x,y,z) : le plus haut ≤ y+marge, sinon le plus haut de tous ; None si rien"""
        h = self.hauteurs(x, z)
        if not h:
            return None
        sous = [v for v in h if v <= y + marge]
        return sous[-1] if sous else h[0]

    def rayon(self, o, d):
        """distance du premier triangle touché par le rayon (Möller-Trumbore), ou None"""
        t = self.t
        if not len(t):
            return None
        o, d = np.asarray(o, np.float64), np.asarray(d, np.float64)
        a, b, c = t[:, 0], t[:, 1], t[:, 2]
        e1, e2 = b - a, c - a
        p = np.cross(d, e2)
        det = (e1 * p).sum(1)
        ok = np.abs(det) > 1e-9
        det = np.where(ok, det, 1)
        s = o - a
        u = (s * p).sum(1) / det
        q = np.cross(s, e1)
        v = (q * d).sum(1) / det
        tt = (e2 * q).sum(1) / det
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (tt > 1e-3)
        return float(tt[hit].min()) if hit.any() else None


# ================================================================== dans un projet de mod
def dossier_monde(projet, salle):
    return S.dossier_couche(projet, salle)


def lire_monde(projet, salle):
    f = dossier_monde(projet, salle) / FICHIER
    if f.exists():
        try:
            return json.loads(f.read_text()).get("decors", [])
        except (ValueError, OSError):
            return []
    return []


def ecrire_monde(projet, salle, decors):
    d = dossier_monde(projet, salle)
    f = d / FICHIER
    if not decors:
        if f.exists():
            f.unlink()
        return
    d.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"ressource": salle, "decors": decors}, ensure_ascii=False, indent=1))


def _nom_collision(archive, salle):
    scene = S.fichier_scene(salle)
    if scene not in archive:
        return None
    for c in S.lire_commandes(archive.lire(scene)):
        if c["id"] == 0x03:
            return c["chemin"]
    return None


def appliquer_au_mod(projet, archive, res, avert):
    """Pour chaque salle qui a des décors : ajoute leurs display lists à la salle (et à la collision si solides)."""
    racine = projet.dossier / "scenes"
    if not racine.is_dir():
        return
    fichiers = sorted(racine.rglob(FICHIER))
    if not fichiers:
        return
    from .archive_vue import ArchiveVue
    vue = ArchiveVue(archive, res)   # le jeu + ce qui est déjà fabriqué (les lieux de « Mes lieux » y sont déjà)
    M = Modeles(vue)
    cache_plat, cache_vtx = {}, {}
    for f in fichiers:
        info = json.loads(f.read_text())
        salle, decors = info["ressource"], info.get("decors", [])
        if not decors or salle not in vue:
            continue
        base = vue.lire(salle)
        cmds = S.lire_commandes(base)
        cm = next((c for c in cmds if c["id"] == 0x0A), None)
        if cm is None:
            avert.append(f"monde 3D {salle.split('/')[-1]} : cette salle n'a pas de géométrie, décors ignorés")
            continue
        donnee, typ, entrees = lire_mesh(base, cm)
        if typ == 1:
            avert.append(f"monde 3D {salle.split('/')[-1]} : cette salle est faite d'images de fond "
                         f"(pas de décors possibles), {len(decors)} décor(s) ignoré(s)")
            continue
        col_nom = _nom_collision(vue, salle)
        col = None
        sol = None
        nb_col = 0
        faits = 0
        for k, d in enumerate(decors):
            cle = d["dl"]
            if cle not in cache_plat:
                cache_plat[cle] = Plat.depuis(M, d["dl"], cache_vtx)
            plat = cache_plat[cle]
            if not plat.ok:
                avert.append(f"décor « {d.get('nom', d['dl'])} » ignoré : {plat.raison}")
                continue
            filtre = None
            if d.get("comp") is not None:
                comps = plat.composantes()
                if d["comp"] >= len(comps):
                    avert.append(f"décor « {d.get('nom', '')} » ignoré : morceau introuvable")
                    continue
                filtre = comps[d["comp"]]
            origine = plat.origine(filtre)
            nom = f"{salle}_sohmod_{d.get('id', k)}"
            dl, vtx, tris = fabriquer_dl(plat, filtre, origine, (d["x"], d["y"], d["z"]), d.get("ry", 0),
                                         d.get("echelle", 1.0), nom + "_DL", nom + "_Vtx")
            res[nom + "_DL"] = dl
            res[nom + "_Vtx"] = vtx
            centre = (tris.reshape(-1, 3).min(0) + tris.reshape(-1, 3).max(0)) / 2
            rayon = float(np.linalg.norm(tris.reshape(-1, 3) - centre, axis=1).max()) + 1
            en = {"pos": (int(round(centre[0])), int(round(centre[1])), int(round(centre[2])),
                          min(32767, int(math.ceil(rayon)))) if typ == 2 else None,
                  "opa": nom + "_DL", "xlu": ""}
            entrees.append(en)
            faits += 1
            if d.get("solide", True) and col_nom:
                if col is None:
                    col = lire_collision(vue.lire(col_nom))
                    sol = Sol(triangles_collision(col))
                h = sol.sol_sous(d["x"], d["y"] + 20, d["z"], 200)
                type_sol = 0
                if h is not None and col["polys"]:
                    type_sol = _type_sol_proche(col, sol, d["x"], d["z"], h)
                nb_col += ajouter_a_collision(col, tris, type_sol)
        if not faits:
            continue
        res[salle] = _remplacer_cmd(base, 0x0A, mesh_en_octets(donnee, typ, entrees))
        if col is not None and nb_col:
            res[col_nom] = collision_en_octets(col)
        avert.append(f"monde 3D {salle.split('/')[-1]} : {faits} décor(s)"
                     + (f", {nb_col} polygone(s) de collision ajoutés" if nb_col else ""))


def _remplacer_cmd(data, cid, octets):
    from .creation import recomposer
    return recomposer(data, {cid: octets})


def _type_sol_proche(col, sol, x, z, h):
    """type de sol du polygone le plus proche (en hauteur) sous le point ; 0 si inconnu"""
    v = np.array(col["sommets"], dtype=np.float64).reshape(-1, 3)
    p = np.array(col["polys"], dtype=np.int64).reshape(-1, 8)
    idx = np.minimum(p[:, 1:4] & 0x1FFF, len(v) - 1)
    t = v[idx]
    m = (t[:, :, 0].min(1) - 1 <= x) & (t[:, :, 0].max(1) + 1 >= x) & (t[:, :, 2].min(1) - 1 <= z) & \
        (t[:, :, 2].max(1) + 1 >= z)
    if not m.any():
        return 0
    cand = np.nonzero(m)[0]
    d = np.abs(t[cand][:, :, 1].mean(1) - h)
    return int(p[cand[int(d.argmin())], 0])


# ================================================================== bibliothèque de décors
def liste_decors(archive, cache_dir=None):
    """Toutes les display lists d'objets du jeu utilisables comme décor : [{dl, objet, nom, tris}]
    (résultat gardé dans ~/.cache/sohmod/ : le premier calcul prend quelques secondes)"""
    cache_dir = Path(cache_dir or Path.home() / ".cache/sohmod")
    zs = archive.zips[0].filename if archive.zips else "x"
    try:
        st = Path(zs).stat()
        cle = f"{st.st_size}_{int(st.st_mtime)}"
    except OSError:
        cle = "x"
    f = cache_dir / f"decors_{cle}.json"
    if f.exists():
        try:
            return json.loads(f.read_text())
        except ValueError:
            pass
    out = []
    for n in archive.noms("objects/"):
        nom = n.split("/")[-1]
        if "Limb" in nom or "Skin" in nom or "Skel" in nom or nom.endswith(("Anim", "Tex")):
            continue
        data = archive.lire(n)
        e = Entete.lire(data[:TAILLE_ENTETE])
        if not e or e.nom_type != "DisplayList":
            continue
        k, tris, mauvais = TAILLE_ENTETE + 1, 0, False
        while k % 8:
            k += 1
        while k + 8 <= len(data):
            w0 = struct.unpack_from("<I", data, k)[0]
            op = w0 >> 24
            k += 16 if op in ETENDUS else 8
            if op in INTERDITS:
                mauvais = True
                break
            tris += 1 if op == 0x05 else 2 if op in (0x06, 0x07) else 0
            if op == 0xDF:
                break
        if not mauvais and tris >= 6:
            out.append({"dl": n, "objet": n.split("/")[1], "nom": nom, "tris": tris})
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(out))
    except OSError:
        pass
    return out


def vraie_taille_texture(archive, tex):
    try:
        fmt, w, h, _ = T.lire_ressource(archive.lire(tex.split("@")[0]))
        return w, h
    except Exception:
        return 32, 32


# ================================================================== maillage pour l'affichage (sans OpenGL)
LUMIERE = np.array([0.3, 0.8, 0.5]) / np.linalg.norm([0.3, 0.8, 0.5])


def construire_maillage(plat, taille_tex, filtre=None, origine=(0.0, 0.0, 0.0)):
    """Triangles d'une display list à plat -> {"lots": [(texture, positions, uv, couleurs)], "mn", "mx"}
    (un lot par texture ; les décors éclairés reçoivent un faux éclairage selon leurs normales)."""
    V = np.array(plat.verts, dtype=np.float64).reshape(-1, 10)
    ids = list(range(len(plat.tris))) if filtre is None else list(filtre)
    groupes = {}
    for i in ids:
        groupes.setdefault(plat.tris[i][0], []).append(i)
    o = np.asarray(origine, dtype=np.float64)
    lots, tout = [], []
    for tex, liste in groupes.items():
        idx = np.array([plat.tris[i][1] for i in liste], dtype=np.int64)       # (m, 3)
        lit = np.array([plat.tris[i][2] for i in liste], dtype=bool)
        v = V[idx]                                                              # (m, 3, 10)
        pos = (v[:, :, 0:3] - o).astype(np.float32)
        w, h = taille_tex(tex)
        uv = np.stack([v[:, :, 4] / 32 / w, v[:, :, 5] / 32 / h], -1).astype(np.float32)
        rgb = v[:, :, 6:9] / 255.0
        nrm = ((v[:, :, 6:9] + 128) % 256) - 128
        nrm = nrm / 127.0
        eclairage = 0.55 + 0.45 * np.clip(nrm @ LUMIERE, 0, 1)
        rgb = np.where(lit[:, None, None], eclairage[:, :, None] * np.ones(3), rgb)
        col = np.concatenate([np.clip(rgb * 255, 0, 255), np.full(rgb.shape[:2] + (1,), 255)], -1).astype(np.uint8)
        lots.append((tex, pos.reshape(-1, 3), uv.reshape(-1, 2), col.reshape(-1, 4)))
        tout.append(pos.reshape(-1, 3))
    if tout:
        t = np.concatenate(tout)
        mn, mx = t.min(0), t.max(0)
    else:
        mn = mx = np.zeros(3)
    return {"lots": lots, "mn": mn, "mx": mx}


# ================================================================== décors « favoris » triés à la main
# (nom, display list, morceau de la display list ou None, échelle conseillée : les modèles d'objets du jeu sont
# dessinés en grand puis réduits par l'acteur, donc on les réduit ici aussi)
_O = "objects/"
_S = "scenes/shared/"
FAVORIS = [dict(nom=n, dl=dl, comp=c, echelle=e) for n, dl, c, e in [
    ("Maison au toit vert (Cocorico)", _O + "object_spot01_matoya/gKakarikoShootingGalleryDL", None, 0.08),
    ("Maison en chantier (Cocorico)", _O + "object_spot01_matoyab/gKakarikoConstructionSiteDL", None, 0.06),
    ("Grande tente", _O + "object_spot09_obj/gCarpentersTentDL", None, 0.06),
    ("Entrée de tente", _O + "object_spot09_obj/gCarpentersTentEntranceDL", None, 0.1),
    ("Pont de bois (vallée)", _O + "object_spot09_obj/gValleyBridgeChildDL", None, 0.5),
    ("Pont réparé (vallée)", _O + "object_spot09_obj/gValleyRepairedBridgeDL", None, 0.5),
    ("Arche du puits", _O + "object_spot01_objects/gKakarikoWellArchDL", None, 0.1),
    ("Ailes du moulin", _O + "object_spot01_objects/gKakarikoWindmillSailsDL", None, 0.03),
    ("Pierre à potins", _O + "object_gs/gGossipStoneDL", None, 0.1),
    ("Gros rocher rond", _O + "object_goroiwa/gRollingRockDL", None, 0.1),
    ("Grande caisse en bois", _O + "object_kibako2/gLargeCrateDL", None, 0.1),
    ("Caisse de lait", _O + "object_spot15_obj/gLonLonMilkCrateDL", None, 0.1),
    ("Bloc de pierre (petit)", _O + "object_pu_box/gBlockSmallDL", None, 0.01),
    ("Bloc de pierre (moyen)", _O + "object_pu_box/gBlockMediumDL", None, 0.01),
    ("Bloc de pierre (haut)", _O + "object_pu_box/gBlockTallDL", None, 0.01),
    ("Bloc de pierre (très haut)", _O + "object_pu_box/gBlockTallestDL", None, 0.01),
    ("Bloc du Temps", _O + "object_timeblock/gSongOfTimeBlockDL", None, 1.0),
    ("Torche dorée", _O + "object_syokudai/gGoldenTorchDL", None, 1.0),
    ("Torche en bois", _O + "object_syokudai/gWoodenTorchDL", None, 1.0),
    ("Fagots de torche", _O + "object_syokudai/gTimedTorchDL", None, 1.0),
    ("Jarre décorée", _O + "object_tsubo/object_tsubo_DL_0017C0", None, 0.2),
    ("Statue Goron", _O + "object_spot18_obj/gGoronCityStatueDL", None, 0.1),
    ("Grand vase Goron", _O + "object_spot18_obj/gGoronCityVaseDL", None, 0.05),
    ("Barrière de ranch", _O + "object_umajump/gJumpableHorseFenceDL", None, 0.05),
    ("Rocher de la caverne", _O + "object_spot16_obj/gDodongosCavernRockDL", None, 0.2),
    ("Iceberg", _O + "object_spot08_obj/gZorasFountainIcebergDL", None, 0.05),
    ("Rampe de glace", _O + "object_spot08_obj/gZorasFountainIceRampDL", None, 0.03),
    ("Plateforme à haricot", _O + "object_mamenoki/gMagicBeanPlatformDL", None, 0.1),
    ("Pierre tombale", _O + "object_haka/gGravestoneStoneDL", None, 0.1),
    ("Pont-levis (plancher)", _O + "object_spot00_objects/gHyruleFieldCastleDrawbridgeDL", None, 1.0),
    ("Mât de drapeau", _O + "object_hata/gFlagpolePoleDL", None, 0.015),
    ("Plateforme de téléportation", _O + "object_mjin_oka/gOcarinaWarpPadDL", None, 1.0),
    ("Poteau du grappin", _O + "object_d_hsblock/gHookshotPostDL", None, 0.1),
    ("Étagères en bois", _O + "object_shop_dungen/gShopDungenWoodenShelvesDL", None, 1.0),
    ("Bouche de l'Arbre Mojo", _O + "object_spot04_objects/gDekuTreeMouthDL", None, 1.0),
    ("Quart de cœur", _O + "object_gi_hearts/gGiHeartPieceDL", None, 1.0),
    ("Souche d'arbre", _S + "spot04_scene/spot04_room_0DL_007A20", 0, 1.0),
    ("Souche cassée", _S + "spot04_scene/spot04_room_0DL_00A080", 0, 1.0),
    ("Rocher moussu", _S + "spot04_scene/spot04_room_0DL_008638", 0, 1.0),
    ("Rocher en Y", _S + "spot04_scene/spot04_room_0DL_008ED8", 0, 1.0),
    ("Gros rocher plat", _S + "spot04_scene/spot04_room_0DL_009740", 0, 1.0),
    ("Haie touffue", _S + "spot04_scene/spot04_room_0DL_0055C0", 4, 1.0),
    ("Gros tronc d'arbre", _S + "spot04_scene/spot04_room_1DL_004218", 6, 1.0),
    ("Haie ronde", _S + "spot04_scene/spot04_room_1DL_004218", 7, 1.0),
    ("Tour de pierre", _S + "spot01_scene/spot01_room_0DL_009A70", 2, 1.0),
]]
