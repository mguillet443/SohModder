"""Modèles 3D de SoH <-> Blender.

Ce qu'on sait faire (sans casser le jeu) : modifier les SOMMETS existants d'un modèle
(position, coordonnées de texture, couleur). On ne peut pas (encore) ajouter ou supprimer
des triangles : le jeu dessine ses modèles avec des listes de commandes N64 qu'on ne réécrit pas.

Ressources lues :
  Skeleton (OSKL) -> liste de membres (OSLB) -> display list (ODLT) de chaque membre -> sommets (OVTX)
  DisplayList : commandes F3DEX2 + commandes SoH qui désignent les autres ressources par un hash CRC64 de leur chemin.
  Vertex : u32 nombre, puis par sommet : x y z (s16), flag (u16), s t (s16), r g b a ou normale (u8 x4).
"""
import json
import struct
from pathlib import Path

from .archive import CODES, TAILLE_ENTETE, Entete
from . import textures

# ------------------------------------------------------------------ CRC64 (comme libultraship StrHash64)
_POLY = 0x42F0E1EBA9EA3693
_TABLE = []
for _i in range(256):
    _c = _i << 56
    for _ in range(8):
        _c = ((_c << 1) ^ _POLY) if _c & (1 << 63) else (_c << 1)
    _TABLE.append(_c & 0xFFFFFFFFFFFFFFFF)


def crc64(texte):
    crc = 0xFFFFFFFFFFFFFFFF
    for b in texte.encode():
        crc = _TABLE[((crc >> 56) ^ b) & 0xFF] ^ ((crc << 8) & 0xFFFFFFFFFFFFFFFF)
    return crc  # (pas d'inversion finale, comme CRC64() de libultraship)


# ------------------------------------------------------------------ lecture des ressources
def _chaine(data, k):
    (n,) = struct.unpack_from("<I", data, k)
    return data[k + 4:k + 4 + n].decode("utf-8", "replace"), k + 4 + n


def _debut_sommets(data):
    """Les sommets sont soit une ressource Vertex (u32 nombre), soit un Array (u32 type, u32 nombre)."""
    e = Entete.lire(data[:TAILLE_ENTETE])
    if e and e.nom_type == "Array":
        _, n = struct.unpack_from("<II", data, TAILLE_ENTETE)
        return TAILLE_ENTETE + 8, n
    (n,) = struct.unpack_from("<I", data, TAILLE_ENTETE)
    return TAILLE_ENTETE + 4, n


def lire_sommets(data):
    k, n = _debut_sommets(data)
    out = []
    for _ in range(n):
        out.append(list(struct.unpack_from("<hhhHhhBBBB", data, k)))
        k += 16
    return out


def ecrire_sommets(sommets, original):
    """Réécrit les sommets en gardant l'en-tête (Vertex ou Array) de la ressource d'origine."""
    k, n = _debut_sommets(original)
    return original[:k] + b"".join(struct.pack("<hhhHhhBBBB", *v) for v in sommets) + original[k + 16 * n:]


def lire_membre(data):
    k = TAILLE_ENTETE
    k += 2
    _, k = _chaine(data, k)                     # skinDList
    k += 2                                      # skinVtxCnt
    (nmod,) = struct.unpack_from("<I", data, k)
    k += 4
    for _ in range(nmod):
        k += 2
        (nv,) = struct.unpack_from("<i", data, k)
        k += 4 + nv * 10
        (nt,) = struct.unpack_from("<i", data, k)
        k += 4 + nt * 8
    _, k = _chaine(data, k)                     # skinDList2
    k += 12 + 6                                 # legTrans, rot
    enfant, k = _chaine(data, k)
    frere, k = _chaine(data, k)
    dl, k = _chaine(data, k)
    dl2, k = _chaine(data, k)
    tx, ty, tz = struct.unpack_from("<hhh", data, k)
    k += 6
    ienf, ifrere = struct.unpack_from("<BB", data, k)
    return {"dl": dl or dl2, "dl_loin": dl2 if dl and dl2 and dl2 != dl else None,
            "pos": (tx, ty, tz), "enfant": ienf, "frere": ifrere}


def lire_squelette(data):
    k = TAILLE_ENTETE + 2 + 8 + 1
    (n,) = struct.unpack_from("<I", data, k)
    k += 4
    membres = []
    for _ in range(n):
        c, k = _chaine(data, k)
        membres.append(c)
    return membres


# ------------------------------------------------------------------ pose (première image d'une animation)
import math


def _mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _trans_rot_zyx(pos, rot):
    """Comme Matrix_TranslateRotateZYX du jeu : translation, puis rotations Z, Y, X (angles N64 : 0x10000 = 360°)."""
    ax, ay, az = (r * math.pi / 32768 for r in rot)
    cx, sx, cy, sy, cz, sz = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay), math.cos(az), math.sin(az)
    rz = [[cz, -sz, 0, 0], [sz, cz, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
    ry = [[cy, 0, sy, 0], [0, 1, 0, 0], [-sy, 0, cy, 0], [0, 0, 0, 1]]
    rx = [[1, 0, 0, 0], [0, cx, -sx, 0], [0, sx, cx, 0], [0, 0, 0, 1]]
    t = [[1, 0, 0, pos[0]], [0, 1, 0, pos[1]], [0, 0, 1, pos[2]], [0, 0, 0, 1]]
    return _mat_mul(_mat_mul(_mat_mul(t, rz), ry), rx)


def _inverse(m):
    """inverse d'une matrice 4x4 de transformation rigide (rotation + translation)"""
    r = [[m[j][i] for j in range(3)] for i in range(3)]
    t = [-sum(r[i][k] * m[k][3] for k in range(3)) for i in range(3)]
    return [r[0] + [t[0]], r[1] + [t[1]], r[2] + [t[2]], [0, 0, 0, 1]]


def _appliquer(m, p):
    return [sum(m[i][k] * p[k] for k in range(3)) + m[i][3] for i in range(3)]


def _s16(v):
    return v - 0x10000 if v >= 0x8000 else v


def pose_animation(data, archive, nb_membres):
    """jointTable de la 1re image : [position de la racine, rotation membre 0, rotation membre 1, ...]"""
    (typ,) = struct.unpack_from("<I", data, TAILLE_ENTETE)
    k = TAILLE_ENTETE + 4
    if typ == 1:  # animation de Link : pointe vers des données "PlayerAnimation" (s16 à la suite)
        k += 2
        chemin, k = _chaine(data, k)
        chemin = chemin.replace("__OTR__", "")
        if chemin not in archive:
            return None
        d = archive.lire(chemin)
        (n,) = struct.unpack_from("<I", d, TAILLE_ENTETE)
        vals = struct.unpack_from(f"<{min(n, (nb_membres + 1) * 3)}h", d, TAILLE_ENTETE + 4)
        return [vals[i:i + 3] for i in range(0, len(vals) - 2, 3)]
    if typ != 0:
        return None
    k += 2
    (nv,) = struct.unpack_from("<I", data, k)
    vals = struct.unpack_from(f"<{nv}H", data, k + 4)
    k += 4 + 2 * nv
    (ni,) = struct.unpack_from("<I", data, k)
    idx = [struct.unpack_from("<HHH", data, k + 4 + 6 * i) for i in range(ni)]
    return [tuple(_s16(vals[j]) if j < nv else 0 for j in t) for t in idx]


GEOMETRIE = {0x01, 0x32, 0x05, 0x06, 0x07, 0x02, 0x03}  # sommets, triangles, modif/cull de sommets


class Modeles:
    def __init__(self, archive, infos_textures=None):
        self.A = archive
        self.infos = infos_textures or {}
        self._hash = None

    @property
    def par_hash(self):
        if self._hash is None:
            self._hash = {crc64(n): n for n in self.A.noms()}
        return self._hash

    def texture_dynamique(self, dl, segment):
        """Yeux (segment 8) et bouche (segment 9) choisis par le jeu : on montre la version « ouverte » / n°1
        de l'objet, pour voir le visage (et tes textures de visage) dans Blender."""
        parts = dl.split("/")
        if len(parts) < 3 or segment not in (8, 9):
            return None
        cle = (parts[1], segment)
        if not hasattr(self, "_dyn"):
            self._dyn = {}
        if cle not in self._dyn:
            noms = [n for n in self.A.noms(f"{parts[0]}/{parts[1]}/") if n.endswith("Tex")]
            mot, pref = ("eye", ("open", "1")) if segment == 8 else ("mouth", ("1", "closed", "normal"))
            cands = [n for n in noms if mot in n.split("/")[-1].lower()]
            adulte = "adult" in dl.lower()
            cands.sort(key=lambda n: (("adult" in n.lower()) != adulte,
                                      not any(p in n.split("/")[-1].lower() for p in pref), n))
            self._dyn[cle] = cands[0] if cands else None
        return self._dyn[cle]

    def triangles(self, dl, sortie=None, vu=None):
        """Parcourt une display list (et celles qu'elle appelle). -> liste de triangles
        (texture, [(chemin_sommets, index) x3], éclairé?)."""
        sortie = [] if sortie is None else sortie
        vu = set() if vu is None else vu
        if dl in vu or dl not in self.A:
            return sortie
        vu.add(dl)
        data = self.A.lire(dl)
        k = TAILLE_ENTETE + 1
        while k % 8:
            k += 1
        tampon = [None] * 64
        texture, texture_prec, eclaire = None, None, True
        tris_depuis_image = True
        bloc, en_geo = 0, False  # bloc = morceau « réglages de rendu + triangles » de la display list
        matrice = None
        etendus = {0x20, 0x31, 0x32, 0x33, 0x35, 0x36, 0x38}
        while k + 8 <= len(data):
            w0, w1 = struct.unpack_from("<II", data, k)
            k += 8
            op = w0 >> 24
            suite = None
            if op in etendus:
                suite = struct.unpack_from("<II", data, k)
                k += 8
            if op == 0xDF:  # G_ENDDL
                break
            if en_geo and op not in GEOMETRIE and not (op == 0xDA and (w1 >> 24) == 0x0D):
                bloc, en_geo = bloc + 1, False
            if op == 0xDA and (w1 >> 24) == 0x0D:  # G_MTX : matrice d'un membre (squelettes « flex »)
                matrice = ((w1 - 1) & 0xFFFFFF) // 0x40 if w1 & 1 else (w1 & 0xFFFFFF) // 0x40
            if op == 0x32 and suite:  # G_VTX_OTR_HASH
                n = (w0 >> 12) & 0xFF
                fin = ((w0 >> 1) & 0x7F)
                v0 = fin - n
                chemin = self.par_hash.get((suite[0] << 32) | suite[1])
                base = w1 // 16
                for i in range(n):
                    if 0 <= v0 + i < 64:
                        tampon[v0 + i] = (chemin, base + i, matrice)
            elif op == 0x20 and suite:  # G_SETTIMG_OTR_HASH
                if tris_depuis_image or texture is None:  # 1re texture du matériau = TEXEL0
                    texture_prec, texture = texture, self.par_hash.get((suite[0] << 32) | suite[1])
                    tris_depuis_image = False
            elif op == 0xFD:  # G_SETTIMG classique : texture choisie pendant le jeu (yeux, bouche...)
                texture_prec, texture = texture, self.texture_dynamique(dl, w1 >> 24)
                tris_depuis_image = False
            elif op == 0xF0:  # G_LOADTLUT : l'image chargée était la palette, pas la texture
                texture = texture_prec
            elif op == 0x31 and suite:  # G_DL_OTR_HASH
                self.triangles(self.par_hash.get((suite[0] << 32) | suite[1]), sortie, vu)
                if (w0 >> 16) & 1:
                    break
            elif op == 0xD9:  # G_GEOMETRYMODE : w0 = bits à effacer (inversés), w1 = bits à mettre
                if (~w0 & 0xFFFFFF) & 0x00020000:
                    eclaire = False
                if w1 & 0x00020000:
                    eclaire = True
            elif op in (0x05, 0x06, 0x07):  # G_TRI1, G_TRI2, G_QUAD
                tris = [((w0 >> 16) & 0xFF, (w0 >> 8) & 0xFF, w0 & 0xFF)]
                if op != 0x05:
                    tris.append(((w1 >> 16) & 0xFF, (w1 >> 8) & 0xFF, w1 & 0xFF))
                tris_depuis_image = True
                en_geo = True
                for t in tris:
                    sommets = [tampon[i // 2] for i in t]
                    if all(sommets):
                        sortie.append((texture, sommets, eclaire, (dl, bloc)))
        return sortie

    # ---------------------------------------------------------------- export
    def exporter(self, ressource, dossier):
        """Écrit <dossier>/modele.json (+ textures PNG) pour Blender. ressource = Skeleton ou DisplayList."""
        dossier = Path(dossier)
        dossier.mkdir(parents=True, exist_ok=True)
        e = self.A.entete(ressource)
        parties = []  # (nom, position, display list)
        self._loin = {}
        if e and e.nom_type == "Skeleton":
            membres = lire_squelette(self.A.lire(ressource))
            infos = [lire_membre(self.A.lire(m)) if m in self.A else None for m in membres]
            pose = self._trouver_pose(ressource, len(membres))
            mats = [None] * len(infos)

            def placer(i, parent):
                while i != 0xFF and i < len(infos) and infos[i]:
                    p = infos[i]["pos"]
                    rot = pose[i + 1] if pose and i + 1 < len(pose) else (0, 0, 0)
                    if i == 0 and pose:
                        p = pose[0]  # la racine est placée par l'animation
                    mats[i] = _mat_mul(parent, _trans_rot_zyx(p, rot))
                    placer(infos[i]["enfant"], mats[i])
                    i = infos[i]["frere"]

            placer(0, [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])
            for m, info, mt in zip(membres, infos, mats):
                if info and info["dl"]:
                    parties.append((m.split("/")[-1], mt or [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], info["dl"]))
                    if info.get("dl_loin"):
                        self._loin[info["dl"]] = info["dl_loin"]
            # tous les membres (même sans modèle) : hiérarchie + pose, pour répartir un modèle importé sur les membres
            parents = [-1] * len(infos)

            def descendre(i, p):
                while i != 0xFF and i < len(infos) and infos[i]:
                    parents[i] = p
                    descendre(infos[i]["enfant"], i)
                    i = infos[i]["frere"]

            descendre(0, -1)
            extra_membres = [{"nom": m.split("/")[-1], "parent": parents[i], "matrice": mats[i]}
                             for i, m in enumerate(membres) if infos[i] and mats[i]]
            # (les parents sont des indices dans cette liste : on les convertit)
            vers = {i: k for k, i in enumerate(i for i in range(len(membres)) if infos[i] and mats[i])}
            for k, i in enumerate(i for i in range(len(membres)) if infos[i] and mats[i]):
                extra_membres[k]["parent"] = vers.get(parents[i], -1)
            return self.exporter_parties(parties, dossier, {"ressource": ressource, "membres": extra_membres})
        else:
            parties.append((ressource.split("/")[-1], [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], ressource))

        return self.exporter_parties(parties, dossier, {"ressource": ressource})

    def exporter_parties(self, parties, dossier, extra):
        """parties = [(nom, matrice 4x4, display list)] -> modele.json pour Blender"""
        dossier = Path(dossier)
        dossier.mkdir(parents=True, exist_ok=True)
        cache_sommets, mats, objets = {}, {}, []
        mats_dl = [m for _, m, _ in parties]  # matrice n = n-ième membre qui a un modèle (ordre de dessin)
        for num, (nom, matrice, dl) in enumerate(parties):
            matrice_obj = matrice
            tris = self.triangles(dl)
            if not tris:
                continue
            index, sommets, faces = {}, [], []
            for tex, refs, eclaire, (dl_source, bloc) in tris:
                if tex not in mats:
                    mats[tex] = self._exporter_texture(tex, dossier, len(mats))
                f = []
                for ref3 in refs:
                    ref = ref3[:2]
                    if ref not in index:
                        chemin, i = ref
                        if chemin not in cache_sommets:
                            cache_sommets[chemin] = lire_sommets(self.A.lire(chemin)) if chemin in self.A else []
                        vs = cache_sommets[chemin]
                        if i >= len(vs):
                            break
                        v = vs[i]
                        tw, th = mats[tex]["taille"]
                        index[ref] = len(sommets)
                        pos, conv = list(v[0:3]), None
                        k = ref3[2]
                        if k is not None and k < len(mats_dl) and mats_dl[k] is not matrice_obj:
                            # sommet de jonction : placé par la matrice d'un autre membre
                            vers_obj = _mat_mul(_inverse(matrice_obj), mats_dl[k])
                            pos = _appliquer(vers_obj, pos)
                            conv = _mat_mul(_inverse(mats_dl[k]), matrice_obj)  # pour revenir aux coordonnées du jeu
                        sommets.append({"ref": [chemin, i], "pos": pos, "uv": [v[4] / 32 / tw, 1 - v[5] / 32 / th],
                                        "col": None if eclaire else v[6:10], "conv": conv,
                                        "mtx": k if conv is not None else None})
                    f.append(index[ref])
                if len(f) == 3:
                    faces.append(f + [mats[tex]["id"], bloc if dl_source == dl else -1])
            objets.append({"nom": nom, "matrice": matrice, "sommets": sommets, "faces": faces, "dl": dl,
                           "dl_loin": getattr(self, "_loin", {}).get(dl), "mtx_propre": num})
        modele = dict(extra, objets=objets, materiaux=sorted(mats.values(), key=lambda m: m["id"]))
        (dossier / "modele.json").write_text(json.dumps(modele))
        return dossier / "modele.json", sum(len(o["sommets"]) for o in objets)

    PREFERES = ("idle", "wait", "stand", "neutral", "normal", "float", "talk")

    def _trouver_pose(self, squelette, nb_membres):
        """Cherche une animation « au repos » qui va avec ce squelette (même nombre d'articulations),
        pour poser le modèle comme en jeu (sans animation, les membres sont en vrac)."""
        objet = squelette.rsplit("/", 1)[0]
        racine = squelette.split("/")[-1]
        for prefixe in ("g", "object_"):
            if racine.startswith(prefixe):
                racine = racine[len(prefixe):]
        perso = racine.replace("Skel", "")
        candidats = []
        if "link_boy" in objet or "link_child" in objet:
            candidats.append("objects/gameplay_keep/gPlayerAnim_link_normal_wait")
        else:
            # animations du même objet, des objets « frères » (object_ganon_anime1...) et celles qui portent le nom du perso
            for n in self.A.noms(objet):
                if "Anim" in n.split("/")[-1]:
                    candidats.append(n)
            if len(perso) >= 4:
                candidats += [n for n in self.A.noms(perso) if "Anim" in n.split("/")[-1]]

            def rang(n):
                nom = n.split("/")[-1].lower()
                for i, mot in enumerate(self.PREFERES):
                    if mot in nom:
                        return (0, i, nom)
                return (1, 0, nom)

            candidats = sorted(dict.fromkeys(candidats), key=rang)
        for c in candidats[:200]:
            if c not in self.A:
                continue
            try:
                p = pose_animation(self.A.lire(c), self.A, nb_membres)
            except (struct.error, UnicodeDecodeError):
                continue
            if p and len(p) == nb_membres + 1:
                self.pose_choisie = c
                return p
        self.pose_choisie = None
        return None

    def _exporter_texture(self, tex, dossier, n):
        mat = {"id": n, "nom": "sans_texture" if not tex else tex.split("/")[-1], "image": None, "taille": [32, 32],
               "ressource": tex or ""}
        if tex and tex in self.A:
            fmt, w, h, brut = textures.lire_ressource(self.A.lire(tex))
            pal = None
            tlut = self.infos.get(tex, {}).get("tlut_chemin")
            if fmt.startswith("ci") and tlut in self.A:
                pal = textures.lire_ressource(self.A.lire(tlut))[3]
            png = dossier / "textures" / (tex.split("/")[-1] + ".png")
            png.parent.mkdir(exist_ok=True)
            textures.decoder(fmt, w, h, brut, pal).convert("RGBA").save(png)
            mat.update(image=str(png), taille=[w, h])
        return mat

    # ---------------------------------------------------------------- import
    def appliquer(self, fichier_modif, ressources):
        """Lit le JSON écrit par Blender et met à jour les ressources Vertex (dict chemin -> octets)."""
        m = json.loads(Path(fichier_modif).read_text())
        conv = {}
        orig = Path(fichier_modif).with_name("modele.json")
        if orig.exists():
            for o in json.loads(orig.read_text())["objets"]:
                for so in o["sommets"]:
                    if so.get("conv"):
                        conv[tuple(so["ref"])] = so["conv"]
        tailles = {i: tuple(mat["taille"]) for i, mat in enumerate(m.get("materiaux", []))}
        modifs = 0
        for s in m["sommets"]:
            chemin, i = s["ref"]
            if chemin not in ressources:
                if chemin not in self.A:
                    continue
                ressources[chemin] = self.A.lire(chemin)
            vs = lire_sommets(ressources[chemin])
            if i >= len(vs):
                continue
            v = vs[i]
            pos = s["pos"]
            if tuple(s["ref"]) in conv:
                pos = _appliquer(conv[tuple(s["ref"])], pos)
            x, y, z = (max(-32768, min(32767, round(c))) for c in pos)
            v[0:3] = [x, y, z]
            if s.get("uv") and s.get("mat") in tailles:
                tw, th = tailles[s["mat"]]
                v[4] = max(-32768, min(32767, round(s["uv"][0] * tw * 32)))
                v[5] = max(-32768, min(32767, round((1 - s["uv"][1]) * th * 32)))
            if s.get("col") is not None:
                v[6:10] = [max(0, min(255, round(c))) for c in s["col"]]
            ressources[chemin] = ecrire_sommets(vs, ressources[chemin])
            modifs += 1
        # morceaux redessinés (sommets ajoutés/supprimés) : display list réécrite
        self.redessines = 0
        for dl, libre in m.get("libres", {}).items():
            if dl in self.A:
                regenerer_dl(self, dl, libre, ressources)
                self.redessines += 1
        return modifs


# ======================================================================== géométrie libre
def _commandes(data):
    """display list SoH -> [(op, w0, w1, suite, octets bruts)], début des commandes"""
    k = TAILLE_ENTETE + 1
    while k % 8:
        k += 1
    debut, out = k, []
    etendus = {0x20, 0x31, 0x32, 0x33, 0x35, 0x36, 0x38}
    while k + 8 <= len(data):
        w0, w1 = struct.unpack_from("<II", data, k)
        op = w0 >> 24
        n = 16 if op in etendus else 8
        suite = struct.unpack_from("<II", data, k + 8) if n == 16 else None
        out.append((op, w0, w1, suite, data[k:k + n]))
        k += n
        if op == 0xDF:
            break
    return out, debut


def regenerer_dl(M, dl, libre, res):
    """Réécrit entièrement une display list à partir de triangles venus de Blender (sommets ajoutés/supprimés).
    On garde les réglages de rendu d'origine (textures, couleurs, éclairage, tunique...) bloc par bloc,
    seule la géométrie est remplacée. libre = {"tris": [...], "mtx_propre": n ou None}"""
    from .creation import charger_texture, preparer_texture, Ecrivain
    A = M.A
    data = A.lire(dl)
    cmds, debut = _commandes(data)
    # 1. découpe en blocs « réglages + géométrie », avec la texture/l'éclairage de chaque bloc (comme triangles())
    blocs = [{"etat": bytearray(), "tex": None, "eclaire": None, "geo": False}]
    texture, texture_prec, eclaire, depuis_image = None, None, True, True
    for op, w0, w1, suite, brut in cmds:
        if op == 0xDF:
            break
        geo = op in GEOMETRIE or (op == 0xDA and (w1 >> 24) == 0x0D)
        if geo:
            if op in (0x05, 0x06, 0x07):
                b = blocs[-1]
                if not b["geo"]:
                    b.update(tex=texture, eclaire=eclaire, geo=True)
                depuis_image = True
            continue
        if blocs[-1]["geo"]:
            blocs.append({"etat": bytearray(), "tex": None, "eclaire": None, "geo": False})
        if op == 0x31 and suite:
            sous = M.par_hash.get((suite[0] << 32) | suite[1])
            if sous and M.triangles(sous):
                continue  # sa géométrie fait partie de nos triangles : on n'appelle plus l'ancienne
        if op == 0x20 and suite:
            if depuis_image or texture is None:
                texture_prec, texture = texture, M.par_hash.get((suite[0] << 32) | suite[1])
                depuis_image = False
        elif op == 0xFD:
            texture_prec, texture = texture, M.texture_dynamique(dl, w1 >> 24)
            depuis_image = False
        elif op == 0xF0:
            texture = texture_prec
        elif op == 0xD9:
            if (~w0 & 0xFFFFFF) & 0x00020000:
                eclaire = False
            if w1 & 0x00020000:
                eclaire = True
        blocs[-1]["etat"] += brut

    # 2. chaque triangle retourne dans son bloc d'origine (ou un bloc avec la même texture, ou un bloc neuf)
    par_bloc, neufs = {}, {}
    for t in libre["tris"]:
        b = t.get("bloc", -1)
        if not (0 <= b < len(blocs) and blocs[b]["geo"]):
            b = None
            if not t.get("image"):  # une image venue de Blender donne toujours une texture neuve
                b = next((i for i, x in enumerate(blocs) if x["geo"] and x["tex"] == (t.get("tex") or None)
                          and x["eclaire"] == (t["sommets"][0].get("col") is None)), None)
                if b is None:
                    b = next((i for i, x in enumerate(blocs) if x["geo"] and x["tex"] == (t.get("tex") or None)), None)
        if b is None:
            neufs.setdefault(t.get("image") or t.get("tex") or "", []).append(t)
        else:
            par_bloc.setdefault(b, []).append(t)

    taille_tex = {}

    def taille(tex):
        if tex not in taille_tex:
            taille_tex[tex] = tuple(textures.lire_ressource(A.lire(tex))[1:3]) if tex and tex in A else (32, 32)
        return taille_tex[tex]

    vtx_chemin = f"{dl}_sohmod_Vtx"
    sommets_tous = []
    propre = libre.get("mtx_propre")
    flex = any(s.get("mtx") is not None for t in libre["tris"] for s in t["sommets"])
    e = Ecrivain()
    etat = {"mtx": propre}

    def geometrie(tris, tw, th, eclaire):
        def cle(s):
            return (tuple(round(c) for c in s["pos"]), tuple(round(c, 5) for c in (s.get("uv") or (0, 0))),
                    tuple(s.get("col") or ()), tuple(round(c, 3) for c in (s.get("nrm") or ())), s.get("mtx"))

        def vider(paquet):
            uniques = {}
            for t in paquet:
                for s in t["sommets"]:
                    uniques.setdefault(cle(s), s)
            groupes = {}
            for k, s in uniques.items():
                groupes.setdefault(s.get("mtx") if flex else None, []).append(k)
            ordre = sorted(groupes, key=lambda m: (m is None or m == propre, m if m is not None else -1))
            place, slot = {}, 0
            for m in ordre:
                cles = groupes[m]
                cible = propre if m is None else m
                if flex and cible is not None and etat["mtx"] != cible:
                    e.cmd(0xDA380003, 0x0D000000 + cible * 0x40 + 1)
                    etat["mtx"] = cible
                depart = len(sommets_tous)
                for k in cles:
                    s = uniques[k]
                    x, y, z = (max(-32768, min(32767, int(round(c)))) for c in s["pos"])
                    u, v = s.get("uv") or (0, 0)
                    su = max(-32768, min(32767, int(round(u * tw * 32))))
                    sv = max(-32768, min(32767, int(round((1 - v) * th * 32))))
                    if eclaire:
                        n = s.get("nrm") or (0, 1, 0)
                        c4 = [int(round(max(-1, min(1, c)) * 127)) & 0xFF for c in n] + [255]
                    else:
                        c4 = [max(0, min(255, int(round(c)))) for c in (s.get("col") or (255, 255, 255, 255))]
                    sommets_tous.append((x, y, z, 0, su, sv, *c4))
                    place[k] = slot
                    slot += 1
                nb = len(cles)
                v0 = slot - nb
                e.cmd_hash(0x32000000 | (nb << 12) | ((v0 + nb) << 1), depart * 16, vtx_chemin)
            idx = [[place[cle(s)] * 2 for s in t["sommets"]] for t in paquet]
            for j in range(0, len(idx), 2):
                a = (idx[j][0] << 16) | (idx[j][1] << 8) | idx[j][2]
                if j + 1 < len(idx):
                    b = (idx[j + 1][0] << 16) | (idx[j + 1][1] << 8) | idx[j + 1][2]
                    e.cmd(0x06000000 | a, b)
                else:
                    e.cmd(0x05000000 | a, 0)

        paquet, vus = [], set()
        for t in tris:
            nouveaux = {cle(s) for s in t["sommets"]} - vus
            if len(vus) + len(nouveaux) > 32:
                vider(paquet)
                paquet, vus = [], set()
                nouveaux = {cle(s) for s in t["sommets"]}
            paquet.append(t)
            vus |= nouveaux
        if paquet:
            vider(paquet)

    for i, b in enumerate(blocs):
        e.b += b["etat"]
        if i in par_bloc:
            tw, th = taille(b["tex"])
            geometrie(par_bloc[i], tw, th, bool(b["eclaire"]))
    # textures ajoutées dans Blender (nouvelle image) : bloc neuf, rgba16
    for n, (cle_tex, tris) in enumerate(neufs.items()):
        eclaire = tris[0]["sommets"][0].get("col") is None
        img = tris[0].get("image")
        if img and Path(img).exists():
            w, h, brut = preparer_texture(img)
            chemin = f"{dl}_sohmod_Tex_{n}"
            res[chemin] = textures.ressource("rgba16", w, h, brut)
            charger_texture(e, chemin, w, h, False)
        else:
            from .creation import CC_SHADE
            w, h = taille(tris[0].get("tex"))
            e.cmd(0xE7000000)
            e.cmd(0xE3001001, 0)
            e.cmd(0xD7000000, 0)
            e.cmd(*CC_SHADE)
            e.cmd(0xE200001C, 0xC8112078)
        e.cmd(0xD9000000, 0x00230405 if eclaire else 0x00210405)
        geometrie(tris, w, h, eclaire)
    if flex and propre is not None and etat["mtx"] != propre:
        e.cmd(0xDA380003, 0x0D000000 + propre * 0x40 + 1)
    e.cmd(0xE7000000)
    e.cmd(0xDF000000)
    octets = data[:debut] + bytes(e.b)
    res[dl] = octets
    if libre.get("dl_loin"):
        res[libre["dl_loin"]] = octets  # version « de loin » (LOD) : la même, sinon l'ancien modèle revient au loin
    res[vtx_chemin] = Entete(CODES["Vertex"]).octets() + struct.pack("<I", len(sommets_tous)) + \
        b"".join(struct.pack("<hhhHhhBBBB", *v) for v in sommets_tous)
    return len(libre["tris"]), len(sommets_tous)
