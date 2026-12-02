"""Créer une scène entière (décor, collisions, départ de Link, acteurs) à partir d'un export Blender.

La scène remplace un des emplacements de scènes de test du jeu (inutilisés dans la version normale),
qui ont déjà leur entrée : on peut donc y aller avec « Lancer en debug ».

Ressources produites (chemins sous scenes/shared/<emplacement>_scene/) :
  <emplacement>_scene          scène (copie des réglages d'une scène modèle : lumière, ciel, musique, caméra)
  <emplacement>_room_0         salle unique : géométrie + acteurs + objets à charger
  ..._DL_n / ..._Vtx_n / ..._Tex_n   display lists, sommets, textures générés
  ..._Collision                collisions (sol/murs)
"""
import json
import math
import struct
from pathlib import Path

from PIL import Image

from . import scenes as S
from . import textures as T
from .archive import CODES, TAILLE_ENTETE, Entete
from .modeles import crc64

# emplacement -> (nom affiché, numéro d'entrée ENTR_<X>_0)
EMPLACEMENTS = {
    "testroom": ("Salle de test (testroom)", 0x024),
    "sasatest": ("Test Sasa (sasatest)", 0x018),
    "besitu": ("Besitu", None),
    "depth_test": ("Depth test", None),
    "syotes": ("Syotes", None),
    "syotes2": ("Syotes 2", None),
    "sutaru": ("Sutaru", None),
    "test01": ("Test 01", None),
}

MODELES_AMBIANCE = {
    "interieur": ("scenes/shared/link_home_scene/link_home_scene", "scenes/shared/link_home_scene/link_home_room_0"),
    "exterieur": ("scenes/shared/spot04_scene/spot04_scene", "scenes/shared/spot04_scene/spot04_room_0"),
}


def entree_emplacement(sources, emplacement):
    """numéro de l'entrée ENTR_<EMPLACEMENT>_0 (lu dans la table des entrées de SoH)"""
    import re
    from . import donnees
    if not donnees.sources_ok(sources):
        return donnees.tables().get("emplacements", {}).get(emplacement, EMPLACEMENTS[emplacement][1])
    t = (Path(sources).expanduser() / "soh/include/tables/entrance_table.h").read_text()
    m = re.search(rf"/\* (0x[0-9A-Fa-f]+) \*/ DEFINE_ENTRANCE\(ENTR_{emplacement.upper()}_0,", t)
    return int(m.group(1), 16) if m else EMPLACEMENTS[emplacement][1]


# ------------------------------------------------------------------ petits encodeurs
def chaine(s):
    b = s.encode()
    return struct.pack("<I", len(b)) + b


def cmd_departs(departs):
    return struct.pack("<iI", 0x00, len(departs)) + b"".join(
        struct.pack("<HhhhhhhH", 0, *(int(round(d[k])) for k in ("x", "y", "z", "rx", "ry", "rz")), 0x0FFF) for d in departs)


def cmd_collision(chemin):
    return struct.pack("<i", 0x03) + chaine(chemin)


def cmd_salles(salles):
    return struct.pack("<ii", 0x04, len(salles)) + b"".join(chaine(s) + struct.pack("<ii", 0, 0) for s in salles)


def cmd_entrees(n):
    return struct.pack("<iI", 0x06, n) + b"".join(struct.pack("<bb", i, 0) for i in range(n))


def cmd_mesh(opa, xlu=""):
    return struct.pack("<ibbb", 0x0A, 0, 0, 1) + struct.pack("<b", 0) + chaine(opa) + chaine(xlu)


def recomposer(data, remplacements, supprimer=()):
    """Reconstruit une ressource Room en remplaçant certaines commandes (id -> octets) et en en supprimant."""
    cmds = S.lire_commandes(data)
    morceaux = []
    for c in cmds:
        if c["id"] in supprimer:
            continue
        morceaux.append(remplacements.get(c["id"], data[c["debut"]:c["fin"]]))
    return data[:TAILLE_ENTETE] + struct.pack("<I", len(morceaux)) + b"".join(morceaux)


# ------------------------------------------------------------------ géométrie -> display lists
def _cc(a, b, c, d, Aa, Ab, Ac, Ad, a1, b1, c1, d1, Aa1, Ab1, Ac1, Ad1):
    w0 = (0xFC << 24) | ((a & 0xF) << 20) | ((c & 0x1F) << 15) | ((Aa & 7) << 12) | ((Ac & 7) << 9) | ((a1 & 0xF) << 5) | (c1 & 0x1F)
    w1 = ((b & 0xF) << 28) | ((b1 & 0xF) << 24) | ((Aa1 & 7) << 21) | ((Ac1 & 7) << 18) | ((d & 7) << 15) | \
         ((Ab & 7) << 12) | ((Ad & 7) << 9) | ((d1 & 7) << 6) | ((Ab1 & 7) << 3) | (Ad1 & 7)
    return w0, w1


TEXEL0, SHADE, ZERO_A, ZERO_B, ZERO_C, ZERO_D, AZ = 1, 4, 15, 15, 31, 7, 7
# Comme les décors du jeu : couleur = TEXEL0 * SHADE puis * PRIMITIVE ; alpha = 1 (opaque) ou TEXEL0 (découpé).
# (avec le brouillard, l'alpha des sommets sert au brouillard : il ne faut PAS le multiplier)
PRIM, UN_A = 3, 6
CC_TEX_OPAQUE = _cc(TEXEL0, ZERO_B, SHADE, ZERO_D, AZ, AZ, AZ, UN_A,
                    0, ZERO_B, PRIM, ZERO_D, AZ, AZ, AZ, 0)
CC_TEX_DECOUPE = _cc(TEXEL0, ZERO_B, SHADE, ZERO_D, AZ, AZ, AZ, TEXEL0,
                     0, ZERO_B, PRIM, ZERO_D, AZ, AZ, AZ, 0)
# sans texture : couleur = SHADE
CC_SHADE = _cc(ZERO_A, ZERO_B, ZERO_C, SHADE, AZ, AZ, AZ, 6, ZERO_A, ZERO_B, ZERO_C, SHADE, AZ, AZ, AZ, 6)


class Ecrivain:
    def __init__(self):
        self.b = bytearray()

    def cmd(self, w0, w1=0):
        self.b += struct.pack("<II", w0 & 0xFFFFFFFF, w1 & 0xFFFFFFFF)

    def cmd_hash(self, w0, w1, chemin):
        h = crc64(chemin)
        self.cmd(w0, w1)
        self.cmd(h >> 32, h & 0xFFFFFFFF)


def puissance2(n, maxi):
    p = 8
    while p * 2 <= min(n, maxi):
        p *= 2
    return p


def preparer_texture(png):
    """image -> (largeur, hauteur, octets rgba16) en puissances de 2, ≤ 4 Ko (limite de la mémoire texture N64)"""
    im = Image.open(png).convert("RGBA")
    w, h = puissance2(im.width, 64), puissance2(im.height, 64)
    while w * h * 2 > 4096:
        if w >= h:
            w //= 2
        else:
            h //= 2
    im = im.resize((w, h), Image.LANCZOS)
    return w, h, T.encoder(im, "rgba16")


def charger_texture(e, chemin, w, h, coupe):
    """séquence de chargement d'une texture rgba16 (copiée des salles du jeu)"""
    line = max(1, w * 2 // 8)
    texels = w * h
    dxt = (2048 + line - 1) // line
    masks, maskt = int(math.log2(w)), int(math.log2(h))
    e.cmd(0xE7000000)                                           # pipe sync
    e.cmd(0xE3001001, 0)                                        # 1 cycle
    e.cmd(0xD7000002, 0xFFFFFFFF)                               # textures activées, échelle 1
    e.cmd_hash(0x20100000, 0, chemin)                           # SETTIMG rgba16 (par hash du chemin)
    e.cmd(0xF5100000, (7 << 24) | (maskt << 14) | (masks << 4))  # tuile de chargement
    e.cmd(0xE6000000)                                           # load sync
    e.cmd(0xF3000000, (7 << 24) | ((texels - 1) << 12) | dxt)   # LOADBLOCK
    e.cmd(0xE7000000)
    e.cmd(0xF5100000 | (line << 9), (maskt << 14) | (masks << 4))  # tuile de rendu
    e.cmd(0xF2000000, (((w - 1) << 2) << 12) | ((h - 1) << 2))  # taille
    e.cmd(*(CC_TEX_DECOUPE if coupe else CC_TEX_OPAQUE))
    e.cmd(0xE200001C, 0xC8113078 if coupe else 0xC8112078)      # rendu opaque (ou découpé si transparent)
    e.cmd(0xD9000000, 0x00210405)                               # zbuffer, shade, lisse, cull back, brouillard
    e.cmd(0xFA000000, 0xFFFFFFFF)                               # couleur primitive blanche


def construire(creation, base, archive, sources, dossier_mod):
    """creation = dict exporté par Blender. -> dict chemin -> octets"""
    res = {}
    pref = f"scenes/shared/{base}_scene/{base}"
    scene_mod, salle_mod = MODELES_AMBIANCE.get(creation.get("ambiance", "exterieur"), MODELES_AMBIANCE["exterieur"])

    # --- textures (une par matériau)
    mats = []
    for i, m in enumerate(creation["materiaux"]):
        img = m.get("image")
        if img and not Path(img).is_absolute():
            img = str(Path(dossier_mod) / img)
        if img and Path(img).exists():
            w, h, brut = preparer_texture(img)
            chemin = f"{pref}_Tex_{i}"
            res[chemin] = T.ressource("rgba16", w, h, brut)
            mats.append((chemin, w, h, m.get("transparent", False)))
        else:
            mats.append((None, 32, 32, False))

    # --- sommets + display list (paquets de 32 sommets max)
    e = Ecrivain()
    dl_chemin = f"{pref}_DL_0"
    e.b += bytes([4]) + bytes(7)  # code F3DEX2 + alignement
    e.cmd_hash(0x33000000, 0xBEEFBEEF, dl_chemin)  # marqueur
    e.cmd(0xE7000000)
    vtx_tous, k = [], 0
    for mi, (tex, w, h, coupe) in enumerate(mats):
        tris = [t for t in creation["triangles"] if t["mat"] == mi]
        if not tris:
            continue
        if tex:
            charger_texture(e, tex, w, h, coupe)
        else:
            e.cmd(0xE7000000)
            e.cmd(0xE3001001, 0)
            e.cmd(0xD7000000, 0)
            e.cmd(*CC_SHADE)
            e.cmd(0xE200001C, 0xC8112078)
            e.cmd(0xD9000000, 0x00210405)
        # paquets : 10 triangles = 30 sommets (sommets non partagés : simple et sûr)
        for p in range(0, len(tris), 10):
            paquet = tris[p:p + 10]
            debut = len(vtx_tous)
            for t in paquet:
                # la texture se répète : on ramène les UV du triangle près de 0 (sinon dépassement des s16 du jeu)
                us = [(s_.get("uv") or (0, 0))[0] for s_ in t["sommets"]]
                vs = [(s_.get("uv") or (0, 0))[1] for s_ in t["sommets"]]
                du, dv = math.floor(min(us)), math.floor(min(vs))
                for s in t["sommets"]:
                    s = dict(s, uv=[(s.get("uv") or (0, 0))[0] - du, (s.get("uv") or (0, 0))[1] - dv])
                    x, y, z = (max(-32768, min(32767, int(round(c)))) for c in s["pos"])
                    u, v = s.get("uv") or (0, 0)
                    col = [max(0, min(255, int(round(c)))) for c in (s.get("col") or [255, 255, 255, 255])]
                    vtx_tous.append((x, y, z, 0, max(-32768, min(32767, int(round(u * w * 32)))),
                                     max(-32768, min(32767, int(round((1 - v) * h * 32)))), *col))
            n = len(paquet) * 3
            e.cmd_hash(0x32000000 | (n << 12) | (n << 1), debut * 16, f"{pref}_Vtx_0")
            for j in range(0, len(paquet), 2):
                a = (j * 3 * 2 << 16) | ((j * 3 + 1) * 2 << 8) | ((j * 3 + 2) * 2)
                if j + 1 < len(paquet):
                    b = ((j * 3 + 3) * 2 << 16) | ((j * 3 + 4) * 2 << 8) | ((j * 3 + 5) * 2)
                    e.cmd(0x06000000 | a, b)
                else:
                    e.cmd(0x05000000 | a, 0)
    e.cmd(0xE7000000)
    e.cmd(0xDF000000)
    res[dl_chemin] = Entete(CODES["DisplayList"]).octets() + bytes(e.b)
    res[f"{pref}_Vtx_0"] = Entete(CODES["Vertex"]).octets() + struct.pack("<I", len(vtx_tous)) + \
        b"".join(struct.pack("<hhhHhhBBBB", *v) for v in vtx_tous)

    # --- collisions
    col_chemin = f"{pref}_Collision"
    entrees_sortie, zones = [], []
    for z in creation.get("sorties", []):
        if z["entree"] not in entrees_sortie:
            entrees_sortie.append(z["entree"])
        zones.append((entrees_sortie.index(z["entree"]) + 1, z["triangles"]))
    res[col_chemin] = collision(creation["collision"], archive, scene_mod, zones[:31])

    # --- salle
    salle = archive.lire(salle_mod)
    acteurs = creation.get("acteurs", [])
    _, objets_mod, _ = S.contenu(archive, salle_mod)
    objets = S.objets_necessaires(sources, acteurs, [])
    res[f"{pref}_room_0"] = recomposer(salle, {0x0A: cmd_mesh(dl_chemin), 0x01: S.acteurs_en_octets(acteurs),
                                              0x0B: S.objets_en_octets(objets)}, supprimer=(0x18,))
    # --- scène
    scene = archive.lire(scene_mod)
    departs = creation.get("departs") or [{"x": 0, "y": 0, "z": 0, "rx": 0, "ry": 0, "rz": 0}]
    res[f"{pref}_scene"] = recomposer(scene, {0x04: cmd_salles([f"{pref}_room_0"]), 0x03: cmd_collision(col_chemin),
                                              0x00: cmd_departs(departs), 0x06: cmd_entrees(len(departs)),
                                              0x13: cmd_sorties(entrees_sortie)},
                                      supprimer=(0x18, 0x0D, 0x0E, 0x17))
    return res


def collision(tris, archive, scene_modele, sorties=()):
    """Ressource de collision : nos triangles + types de sol / caméras copiés de la scène modèle.
    sorties = [(n° de sortie 1..31, triangles)] : zones qui envoient Link vers une autre entrée."""
    sommets, index = [], {}

    def idx(p):
        k = tuple(int(round(c)) for c in p)
        if k not in index:
            index[k] = len(sommets)
            sommets.append(k)
        return index[k]

    polys = []

    def ajouter(t, type_sol):
        a, b, c = (idx(p) for p in t)
        if len({a, b, c}) < 3:
            return
        pa, pb, pc = sommets[a], sommets[b], sommets[c]
        u = [pb[i] - pa[i] for i in range(3)]
        v = [pc[i] - pa[i] for i in range(3)]
        n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        lg = math.sqrt(sum(x * x for x in n))
        if lg < 1e-6:
            return
        n = [x / lg for x in n]
        dist = -sum(n[i] * pa[i] for i in range(3))
        polys.append((type_sol, a, b, c, *(int(round(x * 0x7FFF)) & 0xFFFF for x in n), int(round(dist)) & 0xFFFF))

    for t in tris:
        ajouter(t, 0)
    # fin copiée du modèle : types de sol, caméras
    cmds = S.lire_commandes(archive.lire(scene_modele))
    modele = archive.lire(next(c["chemin"] for c in cmds if c["id"] == 0x03))
    L = S.Lecteur(modele, TAILLE_ENTETE + 12)
    n = L.lire("i")
    L.k += 6 * n
    n = L.lire("I")
    L.k += 16 * n
    n = L.lire("I")
    types = [L.lire("II") for _ in range(n)]  # (data[1], data[0]) dans l'ordre du fichier
    debut_cam = L.k
    n = L.lire("I")
    L.k += 8 * n
    n = L.lire("i")
    L.k += 6 * n
    cameras = modele[debut_cam:L.k]
    d1, d0 = types[0]
    for num, tris_sortie in sorties:
        types.append((d1, (d0 & ~0x1F00) | ((num & 0x1F) << 8)))  # même sol, avec le n° de sortie
        for t in tris_sortie:
            ajouter(t, len(types) - 1)
    xs = [s_[0] for s_ in sommets] or [0]
    ys = [s_[1] for s_ in sommets] or [0]
    zs = [s_[2] for s_ in sommets] or [0]
    corps = struct.pack("<hhhhhh", min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))
    corps += struct.pack("<i", len(sommets)) + b"".join(struct.pack("<hhh", *s_) for s_ in sommets)
    corps += struct.pack("<I", len(polys)) + b"".join(struct.pack("<HHHHHHHH", *p) for p in polys)
    corps += struct.pack("<I", len(types)) + b"".join(struct.pack("<II", *t) for t in types)
    corps += cameras + struct.pack("<i", 0)  # pas d'eau
    return Entete(CODES["Collision"]).octets() + corps


def cmd_sorties(entrees):
    return struct.pack("<iI", 0x13, len(entrees)) + b"".join(struct.pack("<H", e & 0xFFFF) for e in entrees)


def appliquer_au_mod(projet, archive, res, avert):
    racine = projet.dossier / "creations"
    if not racine.is_dir():
        return
    sources = projet.conf.get("sources_soh") or "~/Documents/Zelda/soh"
    for f in sorted(racine.glob("*/creation.json")):
        c = json.loads(f.read_text())
        base = c.get("emplacement", f.parent.name)
        r = construire(c, base, archive, sources, f.parent)
        res.update(r)
        avert.append(f"scène créée « {c.get('nom', base)} » ({base}) : {len(c['triangles'])} triangles, "
                     f"{len(c.get('acteurs', []))} acteurs")


PRESETS = [  # (nom affiché, acteur, paramètres)
    ("Coffre (rubis bleu)", "EN_BOX", 0x5000 | (0x4D << 5)), ("Coffre (quart de cœur)", "EN_BOX", 0x5000 | (0x3E << 5) | 1),
    ("Grand coffre (grappin)", "EN_BOX", 0x0000 | (0x08 << 5) | 2), ("Herbe", "EN_KUSA", 0x0000),
    ("Jarre", "OBJ_TSUBO", 0x0000), ("Caisse", "OBJ_KIBAKO", 0x0000), ("Pierre", "EN_ISHI", 0x0000),
    ("Arbre", "EN_WOOD02", 0x0000), ("Torche allumée", "OBJ_SYOKUDAI", 0x2000), ("Cocotte", "EN_NIW", 0x0000),
    ("Papillon", "EN_BUTTE", 0x0000), ("Kokiri", "EN_KO", 0xFF00), ("Panneau", "EN_KANBAN", 0x0300),
    ("Rubis vert au sol", "EN_ITEM00", 0x0000), ("Cœur au sol", "EN_ITEM00", 0x0003), ("Fée", "EN_ELF", 0x0002),
    ("Skulltula", "EN_SW", 0x0000), ("Mojo Baba", "EN_DEKUBABA", 0x0000), ("Octorok", "EN_OKUTA", 0x0000),
    ("Araknon", "EN_TITE", 0xFFFF), ("Stalenfant", "EN_SKB", 0x0000), ("Lézalfos", "EN_ZF", 0xFFFF),
    ("Stalfos", "EN_TEST", 0x0000),
    ("Arbre moyen", "EN_WOOD02", 0x0001), ("Petit arbre", "EN_WOOD02", 0x0002), ("Arbre rond", "EN_WOOD02", 0x0005),
    ("Buisson", "EN_WOOD02", 0x000B), ("Gros buisson", "EN_WOOD02", 0x000C), ("Gros rocher", "EN_ISHI", 0x0001),
]


def preparer(projet, emplacement, nom, ambiance):
    """Crée mod/creations/<emplacement>/ : réglages, textures du jeu à disposition, liste d'acteurs prêts à poser."""
    from .modeles import Modeles
    A = projet.archive
    sources = projet.conf.get("sources_soh") or "~/Documents/Zelda/soh"
    d = projet.dossier / "creations" / emplacement
    tex_dir = d / "textures_jeu"
    tex_dir.mkdir(parents=True, exist_ok=True)
    # textures des décors du jeu (forêt Kokiri, maison de Link, Plaine d'Hyrule) pour les réutiliser
    infos = projet.infos_textures
    for prefixe in ("scenes/shared/spot04_scene/", "scenes/shared/link_home_scene/", "scenes/shared/spot00_scene/"):
        for n in A.noms(prefixe):
            if not n.split("/")[-1].startswith(tuple(f"{s}_room_" for s in ("spot04", "link_home", "spot00"))) or "Tex" not in n:
                continue
            e = A.entete(n)
            if not e or e.nom_type != "Texture":
                continue
            fmt, w, h, brut = T.lire_ressource(A.lire(n))
            if w < 16 or h < 16:
                continue
            pal = None
            tl = infos.get(n, {}).get("tlut_chemin")
            if fmt.startswith("ci") and tl in A:
                pal = T.lire_ressource(A.lire(tl))[3]
            T.decoder(fmt, w, h, brut, pal).convert("RGBA").save(tex_dir / f"{n.split('/')[-1]}.png")
    num, _, _ = S.table_acteurs(sources)
    ids = {v: k for k, v in num.items()}
    presets = [{"nom": n, "id": ids[a], "params": p} for n, a, p in PRESETS if a in ids]
    # une texture de sol par défaut : la plus « verte » des textures de la forêt
    sol = None
    meilleur = -1
    for p in sorted(tex_dir.glob("spot04*.png")):
        full = Image.open(p).convert("RGBA")
        if full.getextrema()[3][0] < 255 or full.width < 32:
            continue  # on veut une texture de sol opaque
        im = full.convert("RGB").resize((8, 8))
        px = list(im.getdata())
        vert = sum(g - (r + b) / 2 for r, g, b in px) / len(px)
        if vert > meilleur:
            meilleur, sol = vert, str(p)
    from . import debug
    destinations = [{"nom": n.strip("★ "), "entree": e} for e, n in debug.entrees(sources) if n.startswith("★")]
    cfg = {"nom": nom, "emplacement": emplacement, "ambiance": ambiance, "presets": presets,
           "destinations": destinations,
           "dossier_textures": str(tex_dir), "texture_sol": sol}
    (d / "config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=1))
    return d / "config.json"
