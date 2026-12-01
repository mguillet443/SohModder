"""Animations des personnages (SoH) <-> Blender.

Deux formats d'animation dans le jeu :
  - type 0 (« normale », presque tous les personnages) : pistes de valeurs s16 + table d'index ;
  - type 1 (Link) : l'animation pointe vers une ressource « PlayerAnim » (misc/link_animetion/...) qui contient
    les valeurs image par image (+ une valeur de visage par image).
Une animation = pour chaque image : position de la racine (x, y, z) puis une rotation (rx, ry, rz) par membre.
Angles : s16, 0x10000 = 360 degrés.
"""
import json
import struct
from pathlib import Path

from .archive import TAILLE_ENTETE
from .modeles import lire_squelette, lire_membre, Modeles

LINK = {"objects/object_link_boy/gLinkAdultSkel", "objects/object_link_child/gLinkChildSkel"}
PREFIXE_LINK = "objects/gameplay_keep/gPlayerAnim_"


def _s16(v):
    return v - 0x10000 if v >= 0x8000 else v


def _u16(v):
    return int(v) & 0xFFFF


def _chaine(data, k):
    (n,) = struct.unpack_from("<I", data, k)
    return data[k + 4:k + 4 + n].decode("utf-8", "replace"), k + 4 + n


def est_link(squelette):
    return squelette in LINK


# ------------------------------------------------------------------ lecture
def type_animation(data):
    return struct.unpack_from("<I", data, TAILLE_ENTETE)[0]


def _nb_articulations(data):
    """nombre d'entrées de la table d'index d'une animation de type 0 (= membres + 1), sinon None"""
    try:
        if type_animation(data) != 0:
            return None
        k = TAILLE_ENTETE + 6
        (n,) = struct.unpack_from("<I", data, k)
        k += 4 + 2 * n
        (m,) = struct.unpack_from("<I", data, k)
        return m
    except struct.error:
        return None


def lire_animation(archive, chemin, nb_membres):
    data = archive.lire(chemin)
    typ = type_animation(data)
    k = TAILLE_ENTETE + 4
    if typ == 0:
        (fc,) = struct.unpack_from("<h", data, k)
        k += 2
        (n,) = struct.unpack_from("<I", data, k)
        vals = struct.unpack_from(f"<{n}H", data, k + 4)
        k += 4 + 2 * n
        (m,) = struct.unpack_from("<I", data, k)
        idx = [struct.unpack_from("<HHH", data, k + 4 + 6 * i) for i in range(m)]
        k += 4 + 6 * m
        (smax,) = struct.unpack_from("<h", data, k)

        def val(i, f):
            return _s16(vals[i if i < smax else i + f])

        images = []
        for f in range(fc):
            images.append([[val(i, f) for i in t] for t in idx[:nb_membres + 1]])
        return {"type": 0, "images": images}
    if typ == 1:
        (fc,) = struct.unpack_from("<h", data, k)
        k += 2
        cd, k = _chaine(data, k)
        cd = cd.replace("__OTR__", "")
        d = archive.lire(cd)
        (n,) = struct.unpack_from("<I", d, TAILLE_ENTETE)
        v = struct.unpack_from(f"<{n}h", d, TAILLE_ENTETE + 4)
        pas = (nb_membres + 1) * 3 + 1
        images, visage = [], []
        for f in range(min(fc, n // pas)):
            b = v[f * pas:(f + 1) * pas]
            images.append([list(b[i:i + 3]) for i in range(0, pas - 1, 3)])
            visage.append(b[pas - 1])
        return {"type": 1, "images": images, "visage": visage, "donnees": cd}
    raise ValueError(f"type d'animation {typ} non géré")


# ------------------------------------------------------------------ écriture
def ecrire_animation(archive, chemin, anim, nb_membres):
    """-> {chemin de ressource: octets} (1 ressource pour le type 0, 2 pour le type 1 : en-tête + données)"""
    data = archive.lire(chemin)
    entete = data[:TAILLE_ENTETE]
    images = anim["images"]
    fc = len(images)
    typ = type_animation(data)
    if typ == 0:
        k = TAILLE_ENTETE + 6
        (n,) = struct.unpack_from("<I", data, k)
        k += 4 + 2 * n
        (m,) = struct.unpack_from("<I", data, k)
        # une piste = (image 0..fc-1) de chaque axe de chaque entrée
        pistes = [[_u16(images[f][j][a]) for f in range(fc)] for j in range(nb_membres + 1) for a in range(3)]
        statiques, positions, dynamiques = [], {}, []
        for i, p in enumerate(pistes):
            if len(set(p)) == 1:
                positions[i] = ("s", len(statiques))
                statiques.append(p[0])
            else:
                positions[i] = ("d", len(dynamiques))
                dynamiques.append(p)
        smax = len(statiques)
        frame_data = statiques + [x for p in dynamiques for x in p]
        index = []
        for i in range(len(pistes)):
            t, o = positions[i]
            index.append(o if t == "s" else smax + o * fc)
        # entrées au-delà des membres (ne devrait pas arriver) : on garde 0
        table = [tuple(index[j * 3:j * 3 + 3]) if j * 3 < len(index) else (0, 0, 0) for j in range(m)]
        out = entete + struct.pack("<I", 0) + struct.pack("<h", fc) + struct.pack("<I", len(frame_data))
        out += struct.pack(f"<{len(frame_data)}H", *frame_data)
        out += struct.pack("<I", len(table)) + b"".join(struct.pack("<HHH", *t) for t in table)
        out += struct.pack("<h", smax)
        return {chemin: out}
    if typ == 1:
        _, k = _chaine(data, TAILLE_ENTETE + 6)
        cd = anim.get("donnees") or _chaine(data, TAILLE_ENTETE + 6)[0].replace("__OTR__", "")
        orig = archive.lire(cd)
        vals = []
        visage = anim.get("visage") or []
        for f in range(fc):
            for j in range(nb_membres + 1):
                vals += [_s16(_u16(c)) for c in images[f][j]]
            vals.append(_s16(_u16(visage[f] if f < len(visage) else 0)))
        d = orig[:TAILLE_ENTETE] + struct.pack("<I", len(vals)) + struct.pack(f"<{len(vals)}h", *vals)
        # en-tête : u32 type, s16 nombre d'images, chaîne, puis la fin d'origine
        h = bytearray(data)
        struct.pack_into("<h", h, TAILLE_ENTETE + 4, fc)
        return {chemin: bytes(h), cd: d}
    raise ValueError(f"type d'animation {typ} non géré")


# ------------------------------------------------------------------ liste
def _perso(squelette):
    racine = squelette.split("/")[-1]
    for p in ("g", "object_"):
        if racine.startswith(p):
            racine = racine[len(p):]
    return racine.replace("Skel", "")


def liste_animations(archive, squelette):
    """animations qui vont avec ce squelette (même nombre de membres)"""
    nb = len(lire_squelette(archive.lire(squelette)))
    if est_link(squelette) or (nb == 21 and "Link" in squelette.split("/")[-1]):  # Link, Dark Link
        return [n for n in archive.noms(PREFIXE_LINK) if n.startswith(PREFIXE_LINK)]
    objet = squelette.rsplit("/", 1)[0]
    cands = [n for n in archive.noms(objet) if "Anim" in n.split("/")[-1]]
    perso = _perso(squelette)
    if len(perso) >= 4:
        cands += [n for n in archive.noms(perso) if "Anim" in n.split("/")[-1]]
    out = []
    for n in dict.fromkeys(cands):
        e = archive.entete(n)
        if not e or e.nom_type != "Animation":
            continue
        m = _nb_articulations(archive.lire(n))
        if m == nb + 1:
            out.append(n)
    return sorted(out)


# ------------------------------------------------------------------ export vers Blender
def hierarchie(archive, squelette):
    """-> liste de membres {"nom", "parent" (-1 = racine), "pos"} dans l'ordre du squelette"""
    chemins = lire_squelette(archive.lire(squelette))
    infos = [lire_membre(archive.lire(m)) if m in archive else None for m in chemins]
    parents = [-1] * len(infos)

    def parcourir(i, parent):
        while i != 0xFF and i < len(infos) and infos[i]:
            parents[i] = parent
            parcourir(infos[i]["enfant"], i)
            i = infos[i]["frere"]

    parcourir(0, -1)
    return [{"nom": c.split("/")[-1], "parent": parents[i],
             "pos": list(infos[i]["pos"]) if infos[i] else [0, 0, 0]} for i, c in enumerate(chemins)]


def dossier_animation(projet, squelette, animation):
    return Path(projet.dossier) / "animations" / squelette.split("/")[1] / animation.split("/")[-1]


def exporter_pour_blender(projet, squelette, animation, dossier):
    """écrit modele.json (géométrie) et anim.json (os + images) ; renvoie le chemin de anim.json"""
    dossier = Path(dossier)
    A = projet.archive
    Modeles(A, projet.infos_textures).exporter(squelette, dossier)
    membres = hierarchie(A, squelette)
    anim = lire_animation(A, animation, len(membres))
    # animation déjà modifiée dans le mod : on repart de celle-ci
    modif = dossier / "anim.modif.json"
    anim_j = {"squelette": squelette, "animation": animation, "type": anim["type"], "nb_images": len(anim["images"]),
              "membres": membres, "images": anim["images"], "visage": anim.get("visage"),
              "donnees": anim.get("donnees"), "modele": str(dossier / "modele.json")}
    if modif.exists():
        try:
            m = json.loads(modif.read_text())
            anim_j["images"], anim_j["nb_images"] = m["images"], len(m["images"])
            if anim.get("visage") is not None:
                v = m.get("visage") or []
                anim_j["visage"] = (v + [v[-1] if v else 0] * len(m["images"]))[:len(m["images"])]
        except (ValueError, KeyError):
            pass
    (dossier / "anim.json").write_text(json.dumps(anim_j))
    return dossier / "anim.json"


# ------------------------------------------------------------------ retour dans le mod
def appliquer_au_mod(projet, archive, res, avert):
    base = Path(projet.dossier) / "animations"
    for f in sorted(base.rglob("anim.modif.json")):
        try:
            m = json.loads(f.read_text())
            nb = m.get("nb_membres") or len(json.loads((f.parent / "anim.json").read_text())["membres"])
            anim = {"images": m["images"], "visage": m.get("visage"), "donnees": m.get("donnees")}
            res.update(ecrire_animation(archive, m["animation"], anim, nb))
            avert.append(f"animation {m['animation'].split('/')[-1]} : {len(m['images'])} images")
        except Exception as e:  # une animation abîmée ne doit pas bloquer tout le mod
            avert.append(f"animation {f.parent.name} ignorée : {e}")
