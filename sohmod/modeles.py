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
    return {"dl": dl or dl2, "pos": (tx, ty, tz), "enfant": ienf, "frere": ifrere}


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
                for t in tris:
                    sommets = [tampon[i // 2] for i in t]
                    if all(sommets):
                        sortie.append((texture, sommets, eclaire))
        return sortie

    # ---------------------------------------------------------------- export
    def exporter(self, ressource, dossier):
        """Écrit <dossier>/modele.json (+ textures PNG) pour Blender. ressource = Skeleton ou DisplayList."""
        dossier = Path(dossier)
        dossier.mkdir(parents=True, exist_ok=True)
        e = self.A.entete(ressource)
        parties = []  # (nom, position, display list)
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
        else:
            parties.append((ressource.split("/")[-1], [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], ressource))

        return self.exporter_parties(parties, dossier, {"ressource": ressource})

    def exporter_parties(self, parties, dossier, extra):
        """parties = [(nom, matrice 4x4, display list)] -> modele.json pour Blender"""
        dossier = Path(dossier)
        dossier.mkdir(parents=True, exist_ok=True)
        cache_sommets, mats, objets = {}, {}, []
        mats_dl = [m for _, m, _ in parties]  # matrice n = n-ième membre qui a un modèle (ordre de dessin)
        for nom, matrice, dl in parties:
            matrice_obj = matrice
            tris = self.triangles(dl)
            if not tris:
                continue
            index, sommets, faces = {}, [], []
            for tex, refs, eclaire in tris:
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
                                        "col": None if eclaire else v[6:10], "conv": conv})
                    f.append(index[ref])
                if len(f) == 3:
                    faces.append(f + [mats[tex]["id"]])
            objets.append({"nom": nom, "matrice": matrice, "sommets": sommets, "faces": faces})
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
        return modifs
