"""Un MONDE ENTIER : autant de lieux que tu veux, reliés entre eux (et au jeu d'origine).

COMMENT ÇA MARCHE (tout vérifié dans les sources de SoH)
  SoH n'a PAS de base de données de scènes ni d'entrées (il n'y en a que pour les acteurs : ActorDB). Les tables
  gSceneTable (SCENE_ID_MAX = 0x6E scènes) et gEntranceTable (ENTR_MAX = 0x614 entrées) sont des tableaux de taille fixe
  (soh/src/code/z_scene_table.c) : on ne peut pas y ajouter de ligne. Mais :
   - la scène à charger est choisie par OTRPlay_SpawnScene (soh/soh/z_play_otr.cpp) avec le NOM écrit dans
     gSceneTable[n].sceneFile.fileName -> chemin « scenes/shared/<nom>/<nom> » : c'est un simple char* modifiable ;
   - Play_Init lit gEntranceTable[entrée] = (scène, départ) : tableau modifiable aussi.
  Les lieux du mod sont donc « aiguillés » à l'exécution (fichier généré scripts/lieux_auto.cpp) :
   - 8 emplacements de scènes de test (inutilisés dans le jeu normal) servent de « casiers » : quand Link va dans le lieu X,
     le mod écrit le nom de X dans le casier et fait pointer une entrée d'aiguillage vers lui ;
   - chaque sortie d'un lieu contient un « jeton » (un numéro d'entrée valide du jeu, jamais utilisé tel quel) ; le mod le
     reconnaît (OnGameFrameUpdate) pendant le fondu et le remplace par l'entrée d'aiguillage ;
   - une sortie vers le jeu d'origine contient directement le numéro de l'entrée d'origine (rien à aiguiller).
  Il y a donc autant de lieux que tu veux, mais SEULEMENT 8 lieux « actifs » en même temps ont des drapeaux (coffres ouverts,
  interrupteurs...) séparés : deux lieux qui partagent un casier partagent aussi ces drapeaux.

Fichiers du projet :
  lieux/<nom>/lieu.json     réglages (nom, ambiance, casier, destinations des sorties, place dans le graphe)
  lieux/<nom>/lieu.blend    le décor dans Blender (une collection = une salle)
  lieux/<nom>/export.json   ce que Blender a exporté (créé par Ctrl+S dans Blender)
  lieux/_liens_jeu.json     portes du jeu d'origine qui mènent à un de tes lieux
"""
import json
import math
import re
import shutil
import time
import struct
import unicodedata
from pathlib import Path

from PIL import Image

from . import creation as C
from . import donjons as DJ
from . import lieux_regles as R
from . import paysage_modeles as PM
from . import scenes as S
from . import textures as T
from .archive import CODES, TAILLE_ENTETE, Entete

DOSSIER = "lieux"
PREFIXE = "sohmod_"
BUDGET_TRIANGLES_DL = 1800      # au-delà, la salle est découpée en plusieurs display lists
ALERTE_TRIANGLES_SALLE = 6000
MAX_SORTIES = 31                # 5 bits dans le type de surface
JETON_BASE = 0x5C0              # numéros d'entrée du jeu (< ENTR_MAX = 0x614) utilisés comme « jetons »
ENTREE_PAR_DEFAUT = 0xEE        # Forêt Kokiri

# nom du casier (emplacement) -> constante SCENE_*
CASIERS = {k: "SCENE_" + k.upper() for k in C.EMPLACEMENTS}
# groupes de 4 entrées (ENTR_X_0 à ENTR_X_0_3) qui existent pour l'aiguillage (depth_test n'en a qu'une)
GROUPES_AIGUILLAGE = ["test01", "besitu", "sutaru", "syotes2", "syotes", "sasatest", "testroom"]

# ambiance : (nom affiché, scène modèle, salle modèle, description)
AMBIANCES = {
    "exterieur": ("Forêt (dehors, jour)", "scenes/shared/spot04_scene/spot04_scene", "scenes/shared/spot04_scene/spot04_room_0",
                  "lumière et ciel de la forêt Kokiri"),
    "plaine": ("Grande plaine (dehors)", "scenes/shared/spot00_scene/spot00_scene", "scenes/shared/spot00_scene/spot00_room_0",
               "lumière et ciel de la plaine d'Hyrule"),
    "village": ("Village (dehors)", "scenes/shared/spot01_scene/spot01_scene", "scenes/shared/spot01_scene/spot01_room_0",
                "lumière et ciel du village Cocorico"),
    "interieur": ("Maison (dedans)", "scenes/shared/link_home_scene/link_home_scene",
                  "scenes/shared/link_home_scene/link_home_room_0", "lumière chaude de la maison de Link"),
}
# musique : nom affiché -> numéro de séquence (soh/include/sequence.h) ; None = celle de l'ambiance
MUSIQUES = {
    "Celle de l'ambiance": None, "Forêt Kokiri": 0x3C, "Plaine d'Hyrule": 0x02, "Donjon": 0x18,
    "Village Cocorico (adulte)": 0x19, "Village Cocorico (enfant)": 0x27, "Bourg d'Hyrule": 0x1D,
    "Village Goron": 0x30, "Domaine Zora": 0x50, "Temple du Temps": 0x3A, "Boutique": 0x55, "Caverne Polaire": 0x58,
    "Temple de la Forêt": 0x2C, "Temple du Feu": 0x2A, "Thème de Ganondorf": 0x2E,
}
ID_HOLL_DEFAUT = 0x23           # ACTOR_EN_HOLL
PARAMS_HOLL = 4 << 6            # ENHOLL_H_INVISIBLE : plan invisible de 400 de large qui change de salle


# ====================================================================================== outils
def slug(nom):
    s = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_") or "lieu"


def racine(projet):
    return projet.dossier / DOSSIER


def dossier_lieu(projet, sl):
    return racine(projet) / sl


def _sources(projet):
    return projet.conf.get("sources_soh") or "~/Documents/Zelda/soh"


def charger_tous(projet):
    """-> {slug: dict de lieu.json} (ordre alphabétique)"""
    out = {}
    r = racine(projet)
    if r.is_dir():
        for f in sorted(r.glob("*/lieu.json")):
            try:
                d = json.loads(f.read_text())
            except ValueError:
                continue
            d["slug"] = f.parent.name
            out[f.parent.name] = d
    return out


def enregistrer(projet, lieu):
    d = dossier_lieu(projet, lieu["slug"])
    d.mkdir(parents=True, exist_ok=True)
    (d / "lieu.json").write_text(json.dumps({k: v for k, v in lieu.items() if k != "slug"}, ensure_ascii=False, indent=1))


def exporte(projet, sl):
    f = dossier_lieu(projet, sl) / "export.json"
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text())
    except ValueError:
        return None


def casiers_pris_par_creations(projet):
    """casiers déjà utilisés par « Créer une scène » (onglet Scènes) : on ne les touche pas"""
    pris = set()
    for f in (projet.dossier / "creations").glob("*/config.json") if (projet.dossier / "creations").is_dir() else []:
        try:
            pris.add(json.loads(f.read_text()).get("emplacement", f.parent.name))
        except ValueError:
            pass
    return pris


def casiers_libres(projet):
    pris = casiers_pris_par_creations(projet)
    return [k for k in C.EMPLACEMENTS if k not in pris]


def groupe_aiguillage(projet):
    pris = casiers_pris_par_creations(projet)
    for g in GROUPES_AIGUILLAGE:
        if g not in pris:
            return g
    return None


def nouveau(projet, nom, ambiance=None, modele="vide"):
    """Crée un lieu. `modele` = modèle de départ (paysage_modeles.MODELES) : vide, prairie, lac, foret, village, montagne."""
    if modele not in PM.MODELES:
        modele = "vide"
    ambiance = ambiance or PM.MODELES[modele][1]
    sl = slug(nom)
    base, n = sl, 2
    while (dossier_lieu(projet, sl)).exists():
        sl = f"{base}_{n}"
        n += 1
    libres = casiers_libres(projet)
    if not libres:
        raise ValueError("Les 8 casiers de scènes sont pris par « Créer une scène » : supprime une création d'abord.")
    utilises = {}
    for l in charger_tous(projet).values():
        utilises[l.get("casier")] = utilises.get(l.get("casier"), 0) + 1
    casier = min(libres, key=lambda k: (utilises.get(k, 0), list(C.EMPLACEMENTS).index(k)))
    n_lieux = len(charger_tous(projet))
    lieu = {"slug": sl, "nom": nom, "ambiance": ambiance, "modele": modele, "casier": casier, "heure": None, "musique": None,
            "routes": {}, "pos": [60 + (n_lieux % 4) * 220, 60 + (n_lieux // 4) * 130]}
    enregistrer(projet, lieu)
    return lieu


def dupliquer(projet, sl, nouveau_nom):
    src = dossier_lieu(projet, sl)
    lieu = nouveau(projet, nouveau_nom, charger_tous(projet)[sl].get("ambiance", "exterieur"))
    dest = dossier_lieu(projet, lieu["slug"])
    ancien = charger_tous(projet)[sl]
    for f in src.iterdir():
        if f.name == "lieu.json":
            continue
        if f.is_dir():
            shutil.copytree(f, dest / f.name, dirs_exist_ok=True)
        else:
            shutil.copy(f, dest / f.name)
    lieu.update({k: v for k, v in ancien.items() if k in ("ambiance", "heure", "musique", "routes")})
    lieu["routes"] = dict(lieu.get("routes", {}))
    enregistrer(projet, lieu)
    return lieu


def supprimer(projet, sl):
    d = dossier_lieu(projet, sl)
    if d.is_dir():
        shutil.rmtree(d)
    # les routes qui menaient ici
    for l in charger_tous(projet).values():
        ch = False
        for z, r in list(l.get("routes", {}).items()):
            if r.get("type") == "lieu" and r.get("lieu") == sl:
                del l["routes"][z]
                ch = True
        if ch:
            enregistrer(projet, l)
    f = _fichier_liens(projet)
    liens = [x for x in liens_jeu(projet) if x.get("lieu") != sl]
    if f.exists():
        f.write_text(json.dumps(liens, ensure_ascii=False, indent=1))


def renommer(projet, sl, nouveau_nom):
    """Change seulement le nom affiché (le dossier garde son identifiant : les liens ne cassent pas)."""
    lieu = charger_tous(projet)[sl]
    lieu["nom"] = nouveau_nom
    enregistrer(projet, lieu)
    return lieu


def _fichier_liens(projet):
    return racine(projet) / "_liens_jeu.json"


def liens_jeu(projet):
    f = _fichier_liens(projet)
    if f.exists():
        try:
            return json.loads(f.read_text())
        except ValueError:
            return []
    return []


def enregistrer_liens_jeu(projet, liens):
    racine(projet).mkdir(parents=True, exist_ok=True)
    _fichier_liens(projet).write_text(json.dumps(liens, ensure_ascii=False, indent=1))


# ====================================================================================== le jeu d'origine
def entrees_jeu(sources):
    """-> {numéro d'entrée: (nom ENTR_, SCENE_X ou None)}"""
    f = Path(sources).expanduser() / "soh/include/tables/entrance_table.h"
    out = {}
    if f.exists():
        for num, nom, scene in re.findall(r"/\* (0x[0-9A-Fa-f]+) \*/ DEFINE_ENTRANCE\(ENTR_(\w+),\s*(SCENE_\w+),", f.read_text()):
            out[int(num, 16)] = (nom, scene)
    else:
        from . import donnees
        for e in donnees.tables().get("entrees", []):
            out[int(e[0])] = (str(e[1]), None)
    return out


def noms_entrees_jeu(sources):
    """-> liste (numéro, nom en français) comme le lancement en debug"""
    from . import debug
    return debug.entrees(sources)


def scenes_jeu(sources):
    """-> {dossier de scène (spot04): SCENE_KOKIRI_FOREST}"""
    from . import createur
    try:
        return createur._scenes_sources(sources)[0]
    except OSError:
        return {}


def nom_scene_jeu(sources, scene_const):
    """nom lisible d'une scène du jeu : le nom français d'une entrée favorite sinon le nom technique"""
    from . import debug
    fav = {}
    for num, (nom, sc) in entrees_jeu(sources).items():
        if sc == scene_const and nom in debug.FAVORIS:
            fav[sc] = debug.FAVORIS[nom]
    return fav.get(scene_const) or scene_const.replace("SCENE_", "").replace("_", " ").title()


# ====================================================================================== géométrie -> ressources
def _decouper(tris, budget):
    """Découpe une liste de triangles en morceaux de `budget` triangles maximum, regroupés dans l'espace."""
    if len(tris) <= budget:
        return [tris]
    cs = [[sum(s["pos"][i] for s in t["sommets"]) / 3 for i in range(3)] for t in tris]
    etendues = [max(c[i] for c in cs) - min(c[i] for c in cs) for i in range(3)]
    ax = max((0, 2), key=lambda i: etendues[i]) if max(etendues[0], etendues[2]) >= etendues[1] else 1
    ordre = sorted(range(len(tris)), key=lambda i: cs[i][ax])
    n = math.ceil(len(tris) / budget)
    taille = math.ceil(len(tris) / n)
    return [[tris[i] for i in ordre[k:k + taille]] for k in range(0, len(ordre), taille)]


def _resoudre_image(img, dossier):
    if img and not Path(img).is_absolute():
        img = str(Path(dossier) / img)
    return img if img and Path(img).exists() else None


def ecrire_geometrie(res, pref, r, mats, tris, avert, nom_salle):
    """tris de la salle -> ressources (textures, display lists, sommets). -> liste des chemins de display lists"""
    tex = []
    for i, m in enumerate(mats):
        img = m.get("image")
        if img:
            try:
                w, h, brut = C.preparer_texture(img)
            except Exception as e:  # image illisible
                avert.append(f"{nom_salle} : image « {Path(img).name} » illisible ({e}) : couleur unie à la place")
                tex.append((None, 32, 32, False))
                continue
            chemin = f"{pref}_Tex_{r}_{i}"
            res[chemin] = T.ressource("rgba16", w, h, brut)
            tex.append((chemin, w, h, m.get("transparent", False)))
        else:
            tex.append((None, 32, 32, False))
    morceaux = _decouper(tris, BUDGET_TRIANGLES_DL)
    dls = []
    for k, tris_k in enumerate(morceaux):
        e = C.Ecrivain()
        dl_chemin = f"{pref}_DL_{r}_{k}"
        vtx_chemin = f"{pref}_Vtx_{r}_{k}"
        e.b += bytes([4]) + bytes(7)
        e.cmd_hash(0x33000000, 0xBEEFBEEF, dl_chemin)
        e.cmd(0xE7000000)
        vtx = []
        for mi, (chemin_tex, w, h, coupe) in enumerate(tex):
            t_mat = [t for t in tris_k if t["mat"] == mi]
            if not t_mat:
                continue
            if chemin_tex:
                C.charger_texture(e, chemin_tex, w, h, coupe)
            else:
                e.cmd(0xE7000000)
                e.cmd(0xE3001001, 0)
                e.cmd(0xD7000000, 0)
                e.cmd(*C.CC_SHADE)
                e.cmd(0xE200001C, 0xC8112078)
                e.cmd(0xD9000000, 0x00210405)
            for p in range(0, len(t_mat), 10):
                paquet = t_mat[p:p + 10]
                debut = len(vtx)
                for t in paquet:
                    us = [(s_.get("uv") or (0, 0))[0] for s_ in t["sommets"]]
                    vs = [(s_.get("uv") or (0, 0))[1] for s_ in t["sommets"]]
                    du, dv = math.floor(min(us)), math.floor(min(vs))
                    for s in t["sommets"]:
                        u, v = (s.get("uv") or (0, 0))
                        u, v = u - du, v - dv
                        x, y, z = (max(-32768, min(32767, int(round(c)))) for c in s["pos"])
                        col = [max(0, min(255, int(round(c)))) for c in (s.get("col") or [255, 255, 255, 255])]
                        vtx.append((x, y, z, 0, max(-32768, min(32767, int(round(u * w * 32)))),
                                    max(-32768, min(32767, int(round((1 - v) * h * 32)))), *col))
                n = len(paquet) * 3
                e.cmd_hash(0x32000000 | (n << 12) | (n << 1), debut * 16, vtx_chemin)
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
        res[vtx_chemin] = Entete(CODES["Vertex"]).octets() + struct.pack("<I", len(vtx)) + \
            b"".join(struct.pack("<hhhHhhBBBB", *v) for v in vtx)
        dls.append(dl_chemin)
    return dls, len(morceaux)


def cmd_mesh_multi(dls):
    """commande « mesh » de salle avec plusieurs display lists opaques"""
    b = struct.pack("<ibbb", 0x0A, 0, 0, len(dls))
    for d in dls:
        b += struct.pack("<b", 0) + C.chaine(d) + C.chaine("")
    return b


def cmd_entrees_salles(paires):
    return struct.pack("<iI", 0x06, len(paires)) + b"".join(struct.pack("<bb", s, r) for s, r in paires)


def cmd_transitions(portes):
    """portes = [(salle devant, salle derrière, acteur, x, y, z, rotation, params)]"""
    b = struct.pack("<iI", 0x0E, len(portes))
    for a, c, ident, x, y, z, ry, params in portes:
        b += struct.pack("<BBBBhhhhhH", a & 0xFF, 0, c & 0xFF, 0, ident, x, y, z, ry, params)
    return b


def recomposer_plus(data, remplacements, supprimer=(), ajouts=()):
    """comme creation.recomposer, mais ajoute aussi les commandes qui n'existent pas dans le modèle (avant la fin)"""
    cmds = S.lire_commandes(data)
    presents = {c["id"] for c in cmds}
    morceaux = []
    for c in cmds:
        if c["id"] in supprimer:
            continue
        if c["id"] == 0x14:  # fin : on insère ce qui manque juste avant
            for cid, octets in ajouts:
                if cid not in presents:
                    morceaux.append(octets)
        morceaux.append(remplacements.get(c["id"], data[c["debut"]:c["fin"]]))
    return data[:TAILLE_ENTETE] + struct.pack("<I", len(morceaux)) + b"".join(morceaux)


def _octets_commande(data, cmd):
    return data[cmd["debut"]:cmd["fin"]]


# ------------------------------------------------------------------ zones de sortie
def sol_de_sortie(terrain, zone_tris, pas=5):
    """Une sortie ne se déclenche que quand Link MARCHE sur un sol marqué « sortie » (z_player.c :
    Player_HandleExitsAndVoids n'est appelé qu'avec le sol). Le bloc « Zone de sortie » de Blender ne doit donc
    pas devenir des murs : on pose à sa place une dalle invisible qui épouse le terrain sous son emprise,
    3 unités au-dessus (Link marche dessus). -> triangles (jeu : Y en haut)."""
    import numpy as np
    z = np.asarray(zone_tris, dtype=np.float64).reshape(-1, 3)
    if not len(z):
        return []
    x0, y0, z0 = z.min(0)
    x1, y1, z1 = z.max(0)
    T = np.asarray(terrain, dtype=np.float64).reshape(-1, 3, 3) if terrain else np.zeros((0, 3, 3))

    def hauteur(x, zz):
        """sol le plus haut sous (x, z) dans la hauteur de la zone (lancer de rayon vertical)"""
        if not len(T):
            return None
        a, b, c = T[:, 0], T[:, 1], T[:, 2]
        v0x, v0z = c[:, 0] - a[:, 0], c[:, 2] - a[:, 2]
        v1x, v1z = b[:, 0] - a[:, 0], b[:, 2] - a[:, 2]
        v2x, v2z = x - a[:, 0], zz - a[:, 2]
        d = v0x * v1z - v1x * v0z
        ok = np.abs(d) > 1e-9
        d = np.where(ok, d, 1.0)
        u = (v2x * v1z - v1x * v2z) / d
        v = (v0x * v2z - v2x * v0z) / d
        dedans = ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        if not dedans.any():
            return None
        y = a[:, 1] + u * (c[:, 1] - a[:, 1]) + v * (b[:, 1] - a[:, 1])
        y = y[dedans & (y <= y1 + 50) & (y >= y0 - 200)]
        return float(y.max()) if len(y) else None

    xs = np.linspace(x0, x1, pas + 1)
    zs = np.linspace(z0, z1, pas + 1)
    H = [[hauteur(x, zz) for x in xs] for zz in zs]
    connues = [h for ligne in H for h in ligne if h is not None]
    defaut = max(connues) if connues else y0
    H = [[(h if h is not None else defaut) + 3.0 for h in ligne] for ligne in H]
    tris = []
    for j in range(pas):
        for i in range(pas):
            p00 = (xs[i], H[j][i], zs[j])
            p10 = (xs[i + 1], H[j][i + 1], zs[j])
            p01 = (xs[i], H[j + 1][i], zs[j + 1])
            p11 = (xs[i + 1], H[j + 1][i + 1], zs[j + 1])
            # ordre des sommets : normale vers le HAUT (+Y), comme un sol
            tris.append((p00, p01, p11))
            tris.append((p00, p11, p10))
    return [tuple(tuple(float(c) for c in p) for p in t) for t in tris]


# ------------------------------------------------------------------ collision
# Mémoire de collision du jeu pour nos lieux (scènes de test = taille « normale » de z_bgcheck.c, doublée par SoH) :
# 0x1CC00 × 2 octets, dont une partie fixe ; le reste = « nœuds » (4 octets) qui rangent chaque triangle dans
# chaque case de la grille 16 × 4 × 16 qu'il touche. Si ça déborde, le jeu se bloque (écran gris).
MEM_COLLISION = 0x1CC00 * 2
GRILLE = (16, 4, 16)
FIXE_COLLISION = 16 * 4 * 16 * 6 + 1000 * 4 + 1024 * 16 + 1024 * 6 + 0x1500


def _noeuds_estimes(tris):
    """Nombre de nœuds de collision qu'utilisera le jeu (estimation large : boîte englobante de chaque triangle)."""
    import numpy as np
    if not tris:
        return 0, 1
    t = np.asarray(tris, dtype=np.float64)  # (n, 3, 3)
    mn, mx = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
    taille = np.maximum((mx - mn) / np.array(GRILLE), 1.0)
    a = np.floor((t.min(1) - mn - 2) / taille).clip(0, np.array(GRILLE) - 1)
    b = np.floor((t.max(1) - mn + 2) / taille).clip(0, np.array(GRILLE) - 1)
    cases = ((b - a + 1).prod(1)).sum()
    budget = (MEM_COLLISION - FIXE_COLLISION - len(tris)) // 4
    return int(cases), int(budget)


MAX_SOMMETS_COLLISION = 8000  # les numéros de sommets d'un polygone de collision tiennent sur 13 bits (8191 max)


def _nb_sommets(polys):
    return len({tuple(int(round(c)) for c in p) for _, _, tri in polys for p in tri})


def simplifier_collision(polys, avert, marge=0.8):
    """Si la collision est trop lourde pour le jeu (trop de sommets ou mémoire de collision pleine : écran gris),
    fusionne les sommets proches (par type de sol, pour garder sorties, eau, lave...) jusqu'à ce qu'elle tienne.
    Le décor affiché, lui, garde tous ses détails."""
    import numpy as np
    besoin, budget = _noeuds_estimes([p[2] for p in polys])
    if besoin <= budget * marge and _nb_sommets(polys) <= MAX_SOMMETS_COLLISION:
        return polys
    n0, pas = len(polys), 8.0
    while True:
        out, vus = [], set()
        for cle, sortie, tri in polys:
            q = tuple(tuple(float(v) for v in (np.round(np.asarray(p) / pas) * pas)) for p in tri)
            if len({q[0], q[1], q[2]}) < 3:
                continue
            k = (cle, sortie, tuple(sorted(q)))
            if k in vus:
                continue
            vus.add(k)
            out.append((cle, sortie, q))
        besoin, budget = _noeuds_estimes([p[2] for p in out])
        nv = _nb_sommets(out)
        if (besoin <= budget * marge and nv <= MAX_SOMMETS_COLLISION) or pas > 400:
            break
        pas *= 1.4
    avert.append(f"collision trop lourde pour le jeu : simplifiée de {n0} à {len(out)} triangles, {nv} sommets "
                 f"(sommets fusionnés tous les {pas / 100:.2f} m ; le décor affiché n'est pas touché)"
                 + ("" if besoin <= budget and nv <= 8191 else " — ENCORE TROP LOURDE : enlève la collision des gros objets décoratifs "
                    "(matériau « sans_collision »)"))
    return out


def collision_lieu(archive, scene_modele, polys, boites_eau, avert):
    """polys = [(clé de type, n° de sortie (0 = aucune), (p1, p2, p3))] -> ressource Collision"""
    polys = simplifier_collision(polys, avert)
    sommets, index = [], {}

    def idx(p):
        k = tuple(max(-32768, min(32767, int(round(c)))) for c in p)
        if k not in index:
            index[k] = len(sommets)
            sommets.append(k)
        return index[k]

    cmds = S.lire_commandes(archive.lire(scene_modele))
    modele = archive.lire(next(c["chemin"] for c in cmds if c["id"] == 0x03))
    L = S.Lecteur(modele, TAILLE_ENTETE + 12)
    n = L.lire("i")
    L.k += 6 * n
    n = L.lire("I")
    L.k += 16 * n
    n = L.lire("I")
    types_modele = [L.lire("II") for _ in range(n)]
    debut_cam = L.k
    n = L.lire("I")
    L.k += 8 * n
    n = L.lire("i")
    L.k += 6 * n
    cameras = modele[debut_cam:L.k]
    d1m, d0m = types_modele[0]

    types, num_type = [], {}

    def type_de(cle, sortie):
        k = (cle, sortie)
        if k not in num_type:
            t = R.TYPES[cle]
            d0 = (d0m & 0xFF) | t["d0"] | ((sortie & 0x1F) << 8)
            d1 = (d1m & ~(0xF | 0x30 | 0x8000000)) | t["d1"]
            num_type[k] = len(types)
            types.append((d1, d0))
        return num_type[k]

    polygones = []
    degeneres = 0
    for cle, sortie, tri in polys:
        a, b, c = (idx(p) for p in tri)
        if len({a, b, c}) < 3:
            degeneres += 1
            continue
        pa, pb, pc = sommets[a], sommets[b], sommets[c]
        u = [pb[i] - pa[i] for i in range(3)]
        v = [pc[i] - pa[i] for i in range(3)]
        nn = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        lg = math.sqrt(sum(x * x for x in nn))
        if lg < 1e-6:
            degeneres += 1
            continue
        nn = [x / lg for x in nn]
        dist = -sum(nn[i] * pa[i] for i in range(3))
        polygones.append((type_de(cle, sortie), a, b, c, *(int(round(x * 0x7FFF)) & 0xFFFF for x in nn),
                          int(round(dist)) & 0xFFFF))
    if not types:
        type_de("sol", 0)
    xs = [s_[0] for s_ in sommets] or [0]
    ys = [s_[1] for s_ in sommets] or [0]
    zs = [s_[2] for s_ in sommets] or [0]
    corps = struct.pack("<hhhhhh", min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))
    corps += struct.pack("<i", len(sommets)) + b"".join(struct.pack("<hhh", *s_) for s_ in sommets)
    corps += struct.pack("<I", len(polygones)) + b"".join(struct.pack("<HHHHHHHH", *p) for p in polygones)
    corps += struct.pack("<I", len(types)) + b"".join(struct.pack("<II", *t) for t in types)
    corps += cameras
    # boîtes d'eau : x min, y de la surface, z min, longueur x, longueur z, propriétés (0x3F << 13 = toutes les salles)
    corps += struct.pack("<i", len(boites_eau))
    for b in boites_eau:
        corps += struct.pack("<hhhhhi", *(max(-32768, min(32767, int(round(b[k])))) for k in ("x", "y", "z", "lx", "lz")),
                             0x3F << 13)
    return Entete(CODES["Collision"]).octets() + corps, len(polygones), len(types)


# ====================================================================================== plan des sorties (jetons)
def plan(projet):
    """Calcule, pour tous les lieux, les listes de sorties et les routes à aiguiller.
    -> dict(lieux=[slugs], sorties={slug: [valeur par sortie]}, routes=[...], vanilla={...}, avert=[...])"""
    lieux = charger_tous(projet)
    ordre = sorted(lieux)
    indice = {sl: i for i, sl in enumerate(ordre)}
    exports = {sl: exporte(projet, sl) for sl in ordre}
    sources = _sources(projet)
    out = {"lieux": ordre, "sorties": {}, "routes": [], "vanilla": {}, "avert": [], "zones": {}}

    def entree_valide(sl, e):
        exp = exports.get(sl)
        if not exp:
            return True
        return any(d["index"] == e for d in exp.get("departs", []))

    for sl in ordre:
        exp = exports[sl]
        if not exp:
            continue
        zones = sorted(exp.get("sorties", []), key=lambda z: z["nom"])
        if len(zones) > MAX_SORTIES:
            out["avert"].append(f"« {lieux[sl]['nom']} » : {len(zones)} sorties, le jeu n'en accepte que {MAX_SORTIES}")
            zones = zones[:MAX_SORTIES]
        out["zones"][sl] = [z["nom"] for z in zones]
        valeurs, reels = [], set()
        dests = []
        for z in zones:
            d = lieux[sl].get("routes", {}).get(z["nom"]) or z.get("dest") or {}
            dests.append(d)
            if d.get("type") == "jeu":
                reels.add(int(d.get("entree", ENTREE_PAR_DEFAUT)))
        suivant = JETON_BASE
        for z, d in zip(zones, dests):
            if d.get("type") == "lieu" and d.get("lieu") in lieux:
                while suivant in reels:
                    suivant += 1
                e = int(d.get("entree", 0))
                if not entree_valide(d["lieu"], e):
                    out["avert"].append(f"« {lieux[sl]['nom']} » sortie « {z['nom']} » : le lieu « {lieux[d['lieu']]['nom']} » "
                                        f"n'a pas d'entrée n°{e + 1}")
                    e = 0
                out["routes"].append({"contexte": indice[sl], "jeton": suivant, "lieu": indice[d["lieu"]], "entree": e,
                                      "de": sl, "zone": z["nom"]})
                valeurs.append(suivant)
                suivant += 1
            elif d.get("type") == "jeu":
                valeurs.append(int(d.get("entree", ENTREE_PAR_DEFAUT)))
            else:
                out["avert"].append(f"« {lieux[sl]['nom']} » : la sortie « {z['nom']} » n'a pas de destination "
                                    f"(elle mène à la forêt Kokiri)")
                valeurs.append(ENTREE_PAR_DEFAUT)
        out["sorties"][sl] = valeurs
    # portes du jeu d'origine -> un de nos lieux
    sc = scenes_jeu(sources)
    vus = {}
    for lien in liens_jeu(projet):
        sl = lien.get("lieu")
        if sl not in lieux or lien.get("scene") not in sc:
            if sl not in lieux:
                out["avert"].append(f"porte du jeu ({lien.get('scene')}) vers un lieu supprimé : ignorée")
            continue
        scene = lien["scene"]
        v = vus.setdefault(scene, {"const": sc[scene], "liens": []})
        v["liens"].append(lien)
    for scene, v in vus.items():
        res_scene = _ressource_scene(projet, scene)
        existants = set(S.sorties_scene(projet.archive, res_scene)) if res_scene else set()
        suivant = JETON_BASE
        for lien in sorted(v["liens"], key=lambda x: x["sortie"]):
            while suivant in existants:
                suivant += 1
            e = int(lien.get("entree", 0))
            if not entree_valide(lien["lieu"], e):
                e = 0
            out["routes"].append({"contexte": 1000 + 0, "contexte_const": v["const"], "jeton": suivant,
                                  "lieu": indice[lien["lieu"]], "entree": e, "de": scene, "zone": f"sortie {lien['sortie']}"})
            out["vanilla"].setdefault(scene, {})[int(lien["sortie"])] = suivant
            suivant += 1
    return out


def _ressource_scene(projet, scene):
    salles = S.scenes(projet.archive).get(scene)
    if not salles:
        return None
    r = salles[0].rsplit("/", 1)[0] + f"/{scene}_scene"
    return r if r in projet.archive else None


# ====================================================================================== construction d'un lieu
def construire(projet, lieu, exp, valeurs_sorties, avert):
    """-> dict chemin -> octets pour un lieu"""
    A = projet.archive
    sl = lieu["slug"]
    fn = PREFIXE + sl
    pref = f"scenes/shared/{fn}/{fn}"
    ddir = dossier_lieu(projet, sl)
    sources = _sources(projet)
    amb = AMBIANCES.get(lieu.get("ambiance"), AMBIANCES["exterieur"])
    scene_mod, salle_mod = amb[1], amb[2]
    nom = lieu.get("nom", sl)
    res = {}
    salles = exp.get("salles") or []
    if not salles:
        avert.append(f"« {nom} » : aucune salle exportée")
        return res
    if len(salles) > 120:
        avert.append(f"« {nom} » : {len(salles)} salles (maximum 120)")
        salles = salles[:120]
    num_acteurs, _, _ = S.table_acteurs(sources)
    id_holl = next((k for k, v in num_acteurs.items() if v == "ACTOR_EN_HOLL"), ID_HOLL_DEFAUT)

    # --- géométrie par salle
    modele_salle = A.lire(salle_mod)
    chemins_salles = []
    n_tris_total = 0
    for r, s in enumerate(salles):
        mats = []
        for m in s.get("materiaux", []):
            mats.append({"image": _resoudre_image(m.get("image"), ddir), "transparent": m.get("transparent", False)})
        tris = s.get("triangles", [])
        n_tris_total += len(tris)
        if not tris:
            avert.append(f"« {nom} » {s['nom']} : aucun triangle visible (salle vide)")
        if len(tris) > ALERTE_TRIANGLES_SALLE:
            avert.append(f"« {nom} » {s['nom']} : {len(tris)} triangles : trop pour la console ! Coupe cette salle en plusieurs "
                         f"collections reliées par des « passages » (vise moins de {ALERTE_TRIANGLES_SALLE})")
        if len(mats) > 24:
            avert.append(f"« {nom} » {s['nom']} : {len(mats)} matériaux différents : le jeu aura du mal (vise moins de 24)")
        dls, n_morceaux = ecrire_geometrie(res, pref, r, mats, tris, avert, f"« {nom} » {s['nom']}")
        if n_morceaux > 1:
            avert.append(f"« {nom} » {s['nom']} : {len(tris)} triangles découpés automatiquement en {n_morceaux} display lists")
        acteurs = [a for a in s.get("acteurs", [])]
        objets = S.objets_necessaires(sources, acteurs, [])
        _, _, obj_num = S.table_acteurs(sources)
        for p in exp.get("passages", []):   # une porte de donjon (ex. porte du boss) a besoin de son objet dans les 2 salles
            if r in (p.get("salle_a"), p.get("salle_b")):
                for o in p.get("objets", []):
                    if obj_num.get(o.upper()) is not None and obj_num[o.upper()] not in objets:
                        objets.append(obj_num[o.upper()])
        chemin = f"{pref}_room_{r}"
        res[chemin] = recomposer_plus(modele_salle, {0x0A: cmd_mesh_multi(dls), 0x01: S.acteurs_en_octets(acteurs),
                                                      0x0B: S.objets_en_octets(objets)}, supprimer=(0x18,))
        chemins_salles.append(chemin)

    # --- collision : sol/murs typés, zones de sortie, eau
    polys, boites = [], []
    for g in exp.get("collision", []):
        cle = g["cle"] if g["cle"] in R.TYPES else "sol"
        for t in g["tris"]:
            polys.append((cle, 0, t))
    zones = sorted(exp.get("sorties", []), key=lambda z: z["nom"])[:MAX_SORTIES]
    terrain = [p[2] for p in polys if p[0] not in ("sans_collision", "invisible_eau")]
    for i, z in enumerate(zones):
        for t in sol_de_sortie(terrain, z["triangles"]):
            polys.append(("sol", i + 1, t))
    boites = [dict(b) for b in exp.get("eau", [])]
    if not any(p[0] not in ("sans_collision",) for p in polys):
        avert.append(f"« {nom} » : pas de sol solide ! Link tomberait dans le vide")
    col, n_polys, n_types = collision_lieu(A, scene_mod, polys, boites, avert)
    res[f"{pref}_Collision"] = col

    # --- départs (entrées du lieu)
    departs = sorted(exp.get("departs", []), key=lambda d: d["index"])
    if not departs:
        avert.append(f"« {nom} » : pas d'entrée (« Départ de Link ») : Link apparaîtra en (0,0,0)")
        departs = [{"index": 0, "salle": 0, "x": 0, "y": 0, "z": 0, "ry": 0}]
    dep = [{"x": d["x"], "y": d["y"], "z": d["z"], "rx": 0, "ry": d.get("ry", 0), "rz": 0} for d in departs]
    paires = [(i, min(max(0, int(d.get("salle", 0))), len(salles) - 1)) for i, d in enumerate(departs)]

    # --- passages entre salles
    portes = []
    for p in exp.get("passages", []):
        a, b = int(p["salle_a"]), int(p["salle_b"])
        if not (0 <= a < len(salles) and 0 <= b < len(salles)) or a == b:
            avert.append(f"« {nom} » : le passage « {p.get('nom', '?')} » relie des salles qui n'existent pas ou la même salle")
            continue
        # sides[0] = côté -z local (derrière) = salle A ; sides[1] = côté +z local (devant, là où pointe la flèche) = salle B
        ident, params = id_holl, PARAMS_HOLL
        if p.get("acteur"):     # porte de donjon (Door_Shutter...) à la place du plan invisible
            ident = next((k for k, v in num_acteurs.items() if v == "ACTOR_" + p["acteur"] or v == p["acteur"]), None)
            if ident is None:
                avert.append(f"« {nom} » : l'acteur de porte {p['acteur']} n'existe pas dans cette version de SoH")
                continue
            params = int(p.get("params", 0))
        portes.append((a, b, ident, int(round(p["x"])), int(round(p["y"])), int(round(p["z"])),
                       int(p.get("ry", 0)), params))
    if len(salles) > 1 and not portes:
        avert.append(f"« {nom} » : {len(salles)} salles mais aucun passage : Link ne pourra pas aller de l'une à l'autre")
    reliees = {x for p in portes for x in p[:2]}
    if len(salles) > 1:
        for r in range(len(salles)):
            if r not in reliees:
                avert.append(f"« {nom} » : la salle « {salles[r]['nom']} » n'est reliée à aucune autre par un passage")

    # --- ambiance : heure et musique
    scene = A.lire(scene_mod)
    cmds_mod = S.lire_commandes(scene)
    remplace, ajouts = {}, []
    heure, musique = lieu.get("heure"), lieu.get("musique")
    if heure is not None:
        c10 = next((c for c in cmds_mod if c["id"] == 0x10), None)
        incr = struct.unpack_from("<b", scene, c10["debut"] + 4 + 2)[0] if c10 else 0
        octets = struct.pack("<ibbb", 0x10, int(heure) % 24, 0, incr)
        remplace[0x10] = octets
        ajouts.append((0x10, octets))
    if musique is not None:
        c15 = next((c for c in cmds_mod if c["id"] == 0x15), None)
        rev, nat = (struct.unpack_from("<bb", scene, c15["debut"] + 4) if c15 else (0, 0))
        octets = struct.pack("<ibbb", 0x15, rev, nat, int(musique))
        remplace[0x15] = octets
        ajouts.append((0x15, octets))
    remplace.update({0x04: C.cmd_salles(chemins_salles), 0x03: C.cmd_collision(f"{pref}_Collision"),
                     0x00: C.cmd_departs(dep), 0x06: cmd_entrees_salles(paires),
                     0x13: C.cmd_sorties(list(valeurs_sorties))})
    ajouts.append((0x0E, cmd_transitions(portes)))
    remplace[0x0E] = cmd_transitions(portes)
    res[f"{pref}"] = recomposer_plus(scene, remplace, supprimer=(0x18, 0x0D, 0x17), ajouts=ajouts)
    avert.append(f"lieu « {nom} » : {len(salles)} salle(s), {n_tris_total} triangles, {n_polys} polygones de collision "
                 f"({n_types} types de sol), {len(boites)} boîte(s) d'eau, {len(zones)} sortie(s), {len(portes)} passage(s)")
    return res


# ====================================================================================== lieux construits « à la demande »
_CACHE = {}


def _cle_cache(projet):
    """change dès qu'un export.json / lieu.json / une image d'un lieu, ou les liens avec le jeu, changent"""
    cle = [str(projet.dossier)]
    r = racine(projet)
    fichiers = sorted(r.glob("*/lieu.json")) + sorted(r.glob("*/export.json")) + [_fichier_liens(projet)]
    for d in {f.parent for f in r.glob("*/lieu.json")}:
        fichiers += [f for f in (d / "textures").rglob("*") if f.is_file()] if (d / "textures").is_dir() else []
    for f in fichiers:
        try:
            st = f.stat()
            cle.append((str(f), st.st_mtime_ns, st.st_size))
        except OSError:
            pass
    return tuple(cle)


def lieux_construits(projet):
    """-> {"res": {chemin: octets}, "avert": [...], "plan": plan(projet)} : tous tes lieux fabriqués, gardés en mémoire
    tant que leurs fichiers ne changent pas (sert à la fois à la fabrication et aux onglets Scènes / Monde 3D)."""
    lieux = charger_tous(projet)
    if not lieux:
        return {"res": {}, "avert": [], "plan": None}
    cle = _cle_cache(projet)
    c = _CACHE.get(str(projet.dossier))
    if c and c["cle"] == cle:
        return c
    p = plan(projet)
    avert = [f"⚠ {m}" for m in p["avert"]]
    res = {}
    for sl, lieu in lieux.items():
        exp = exporte(projet, sl)
        if not exp:
            avert.append(f"⚠ lieu « {lieu.get('nom', sl)} » : pas encore exporté depuis Blender (ouvre-le puis Ctrl+S)")
            continue
        res.update(construire(projet, lieu, exp, p["sorties"].get(sl, []), avert))
    c = _CACHE[str(projet.dossier)] = {"cle": cle, "res": res, "avert": avert, "plan": p}
    return c


def archive_vue(projet):
    """L'archive du jeu + les ressources de tes lieux (les lieux se lisent comme ceux du jeu d'origine).
    Sans lieu : simplement l'archive du jeu."""
    c = lieux_construits(projet)
    if not c["res"]:
        return projet.archive
    from .archive_vue import ArchiveVue
    if c.get("vue") is None:
        c["vue"] = ArchiveVue(projet.archive, c["res"])
    return c["vue"]


def construire_lieux(projet, archive, res, avert):
    """Appelé EN PREMIER par Projet.ressources() (avant scènes et Monde 3D, qui modifient ensuite les salles des lieux)."""
    c = lieux_construits(projet)
    res.update(c["res"])
    avert.extend(c["avert"])


# ====================================================================================== acteurs d'un lieu (UNE source : export.json)
def acteurs_salle(projet, sl, r):
    exp = exporte(projet, sl)
    if not exp or not 0 <= r < len(exp.get("salles", [])):
        return []
    return [dict(a) for a in exp["salles"][r].get("acteurs", [])]


def ecrire_acteurs(projet, sl, r, acteurs):
    """Les acteurs d'un lieu vivent dans lieux/<sl>/export.json (par salle). SohModder les modifie là ; Blender
    les recharge à l'ouverture / au Ctrl+S (marqueur « acteurs_source » + « acteurs_ts », voir blender_lieu.py).
    -> True si quelque chose a changé"""
    f = dossier_lieu(projet, sl) / "export.json"
    exp = exporte(projet, sl)
    if exp is None or not 0 <= r < len(exp.get("salles", [])):
        raise ValueError("ce lieu n'a pas encore été exporté depuis Blender (ouvre-le, puis Ctrl+S)")
    propres = []
    for a in acteurs:
        b = {k: int(round(a.get(k, 0))) for k in ("id", "x", "y", "z", "rx", "ry", "rz", "params")}
        if a.get("nom"):
            b["nom"] = a["nom"]
        propres.append(b)
    sans_nom = lambda L: [{k: v for k, v in a.items() if k != "nom"} for a in L]  # noqa: E731
    if sans_nom(exp["salles"][r].get("acteurs", [])) == sans_nom(propres):
        return False
    exp["salles"][r]["acteurs"] = propres
    exp["acteurs_source"] = "sohmod"
    exp["acteurs_ts"] = time.time_ns()
    tmp = f.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(exp))
    tmp.replace(f)
    return True


def noms_lieux(projet):
    """{nom de scène (sohmod_<slug>): nom du lieu}"""
    return {PREFIXE + sl: l.get("nom", sl) for sl, l in charger_tous(projet).items()}


def appliquer_au_mod(projet, archive, res, avert):
    """Appelé par Projet.ressources() APRÈS scènes et Monde 3D : relie les portes du jeu, écrit le C++ d'aiguillage.
    (Les lieux eux-mêmes sont fabriqués avant, par construire_lieux.)"""
    lieux = charger_tous(projet)
    if not lieux:
        return
    p = lieux_construits(projet)["plan"]
    # portes du jeu d'origine
    for scene, sorties in p["vanilla"].items():
        r = _ressource_scene(projet, scene)
        if not r:
            continue
        data = res.get(r) or archive.lire(r)
        actuel = S.sorties_scene(archive, r) if r not in res else _sorties_de(data)
        nouv = list(actuel)
        for k, jeton in sorties.items():
            if 0 <= k < len(nouv):
                nouv[k] = jeton
            else:
                avert.append(f"⚠ porte du jeu : la scène {scene} n'a pas de sortie n°{k}")
        cmds = S.lire_commandes(data)
        morceaux = [S.sorties_en_octets(nouv) if c["id"] == 0x13 else data[c["debut"]:c["fin"]] for c in cmds]
        res[r] = data[:TAILLE_ENTETE] + struct.pack("<I", len(morceaux)) + b"".join(morceaux)
        avert.append(f"porte(s) de {scene} redirigée(s) vers un de tes lieux")
    try:
        generer_cpp(projet, p)
    except OSError as e:
        avert.append(f"⚠ impossible d'écrire le C++ d'aiguillage : {e}")


def _sorties_de(data):
    for c in S.lire_commandes(data):
        if c["id"] == 0x13:
            n = struct.unpack_from("<I", data, c["debut"] + 4)[0]
            return list(struct.unpack_from(f"<{n}H", data, c["debut"] + 8))
    return []


# ====================================================================================== C++ d'aiguillage
def _c(s):
    return json.dumps(s, ensure_ascii=True)


def fichier_cpp(projet):
    return projet.dossier / "scripts" / "lieux_auto.cpp"


def generer_cpp(projet, p=None):
    """Écrit scripts/lieux_auto.cpp (ou le supprime s'il n'y a pas de lieu). -> chemin ou None"""
    f = fichier_cpp(projet)
    lieux = charger_tous(projet)
    if not lieux:
        f.unlink(missing_ok=True)
        return None
    p = p or plan(projet)
    groupe = groupe_aiguillage(projet)
    if groupe is None:
        raise OSError("les 8 emplacements de test sont pris par « Créer une scène » : aucun ne peut servir d'aiguillage")
    defs, routes = [], []
    cases_cles = DJ.indice_cles([sl for sl in p["lieux"] if DJ.lieu_a_des_cles((exporte(projet, sl) or {}).get("briques"))])
    for sl in p["lieux"]:
        casier = lieux[sl].get("casier") or casiers_libres(projet)[0]
        defs.append(f'    {{ {_c(sl)}, {_c(PREFIXE + sl)}, {CASIERS[casier]}, {cases_cles.get(sl, -1)} }},')
    for r in p["routes"]:
        ctx = str(r["contexte"]) if "contexte_const" not in r else f"1000 + {r['contexte_const']}"
        routes.append(f"    {{ {ctx}, 0x{r['jeton']:X}, {r['lieu']}, {r['entree']} }},  // {r['de']} : {r['zone']}")
    casiers_utilises = sorted({CASIERS[lieux[sl].get("casier") or casiers_libres(projet)[0]] for sl in p["lieux"]})
    verifs = "\n".join(f"static_assert({c} < SCENE_ID_MAX, \"Le casier {c} n'existe plus dans cette version de SoH\");"
                       for c in casiers_utilises)
    g = groupe.upper()
    texte = CPP.replace("@@LIEUX@@", "\n".join(defs)).replace("@@ROUTES@@", "\n".join(routes) or "    { -1, -1, 0, 0 },") \
        .replace("@@VERIFS@@", verifs).replace("@@GROUPE@@", f"ENTR_{g}_0").replace("@@GROUPE3@@", f"ENTR_{g}_0_3") \
        .replace("@@JETON_BASE@@", f"0x{JETON_BASE:X}")
    f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists() or f.read_text() != texte:
        f.write_text(texte)
    return f


CPP = r'''// ============================================================================
//  FICHIER GÉNÉRÉ PAR SOHMODDER (onglet « Mes lieux ») : NE PAS MODIFIER À LA MAIN.
//
//  SoH n'a pas de base de données de scènes : gSceneTable et gEntranceTable ont une taille fixe. Pour avoir autant de
//  lieux que tu veux, ce fichier « aiguille » les lieux du mod :
//    - un lieu est dans un « casier » (une des scènes de test du jeu, inutilisées) : on y écrit le nom de la scène à charger
//      (gSceneTable[casier].sceneFile.fileName, lu par OTRPlay_SpawnScene) ;
//    - les sorties d'un lieu contiennent un « jeton » : un numéro d'entrée valide du jeu qui n'est jamais utilisé tel
//      quel. Pendant le fondu, on le remplace par l'entrée d'aiguillage, qu'on fait pointer vers (casier, départ).
// ============================================================================
#include "soh/Enhancements/game-interactor/GameInteractor.h"
#include "soh/Enhancements/game-interactor/GameInteractor_Hooks.h"
#include "soh/ShipInit.hpp"

#include <libultraship/libultraship.h>
#include <nlohmann/json.hpp>

#include <cstring>
#include <filesystem>
#include <fstream>

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
extern PlayState* gPlayState;
}

// ---- ces numéros ne sont pas devinés : si SoH change, la compilation s'arrête ici avec un message clair
@@VERIFS@@
// l'entrée d'aiguillage : 4 entrées de suite (une par « couche » de scène : enfant/adulte, jour/nuit)
static const int ENTREE_AIGUILLAGE = @@GROUPE@@;
static_assert(@@GROUPE3@@ == @@GROUPE@@ + 3, "Le groupe d'entrées d'aiguillage n'a plus 4 entrées de suite");
// les jetons doivent être des numéros d'entrée valides (< ENTR_MAX), avant les entrées spéciales « retour » (grottes...)
static const int JETON_BASE = @@JETON_BASE@@;
static_assert(JETON_BASE + 64 < ENTR_MAX, "Les jetons sortent de la table des entrées");
static_assert(JETON_BASE + 64 < ENTR_RETURN_YOUSEI_IZUMI_YOKO, "Les jetons empiètent sur les entrées « retour »");

struct DefLieu {
    const char* nom;      // identifiant dans le projet
    const char* fichier;  // nom de la scène : scenes/shared/<fichier>/<fichier>
    int casier;           // SCENE_xxx dans lequel il est chargé
    int cles;             // case de gSaveContext.mapIndex (compteur de petites clés / grosse clé du donjon), -1 = aucune
};

struct Route {
    int contexte;  // lieu de départ (0, 1, 2...) ou 1000 + SCENE_xxx pour une porte du jeu d'origine
    int jeton;     // numéro mis dans la liste des sorties
    int lieu;      // lieu d'arrivée
    int entree;    // numéro de l'entrée dans ce lieu (= départ de Link)
};

static const DefLieu gLieux[] = {
@@LIEUX@@
};
static const int gNbLieux = sizeof(gLieux) / sizeof(gLieux[0]);

static const Route gRoutes[] = {
@@ROUTES@@
};
static const int gNbRoutes = sizeof(gRoutes) / sizeof(gRoutes[0]);

static int sLieuDansScene[SCENE_ID_MAX]; // quel lieu est chargé dans chaque casier (-1 = aucun)

static void Aiguiller(int lieu, int entree) {
    if (lieu < 0 || lieu >= gNbLieux) {
        return;
    }
    const DefLieu& l = gLieux[lieu];
    gSceneTable[l.casier].sceneFile.fileName = const_cast<char*>(l.fichier);
    gSceneTable[l.casier].config = SDC_DEFAULT;
    for (int i = 0; i < 4; i++) {
        gEntranceTable[ENTREE_AIGUILLAGE + i].scene = l.casier;
        gEntranceTable[ENTREE_AIGUILLAGE + i].spawn = entree;
    }
    sLieuDansScene[l.casier] = lieu;
    SPDLOG_INFO("[SohModder] aiguillage vers le lieu {} (entrée {})", l.nom, entree);
}

static int ContexteActuel(PlayState* play) {
    int s = play->sceneNum;
    if (s >= 0 && s < SCENE_ID_MAX && sLieuDansScene[s] >= 0) {
        return sLieuDansScene[s];
    }
    return 1000 + s;
}

// ---- fonctions exportées pour les autres scripts générés (quêtes, ennemis, chants d'ocarina...) : « Link est dans TON lieu ? »
// Un lieu du mod n'a pas de numéro de scène à lui (il occupe un casier) : on donne son identifiant (le « slug »).
extern "C" const char* SohMod_LieuDeScene(int sceneNum) {
    if (sceneNum >= 0 && sceneNum < SCENE_ID_MAX && sLieuDansScene[sceneNum] >= 0) {
        return gLieux[sLieuDansScene[sceneNum]].nom;
    }
    return "";
}

// identifiant du lieu du mod où est Link en ce moment, "" s'il est dans un lieu du jeu d'origine
extern "C" const char* SohMod_LieuActuel() {
    return gPlayState != nullptr ? SohMod_LieuDeScene(gPlayState->sceneNum) : "";
}

// numéro d'entrée à donner au jeu (nextEntranceIndex) pour aller dans ce lieu, au départ de Link n° `depart` ; -1 si inconnu
extern "C" int SohMod_EntreeLieu(const char* slug, int depart) {
    for (int i = 0; i < gNbLieux; i++) {
        if (slug != nullptr && strcmp(slug, gLieux[i].nom) == 0) {
            Aiguiller(i, depart);
            return ENTREE_AIGUILLAGE;
        }
    }
    return -1;
}

static void ChaqueImage() {
    PlayState* play = gPlayState;
    if (play == nullptr || play->transitionTrigger != TRANS_TRIGGER_START) {
        return;
    }
    int ctx = ContexteActuel(play);
    for (int i = 0; i < gNbRoutes; i++) {
        if (gRoutes[i].contexte == ctx && gRoutes[i].jeton == play->nextEntranceIndex) {
            Aiguiller(gRoutes[i].lieu, gRoutes[i].entree);
            play->nextEntranceIndex = ENTREE_AIGUILLAGE;
            return;
        }
    }
}

// « Tester ce lieu » dans SohModder : <dossier de SoH>/sohmod_lieu.json = {"lieu": "village", "entree": 0}
// puis lancement en debug avec l'entrée d'aiguillage.
static void LireDemarrage(void* gameState) {
    static bool fait = false;
    if (fait) {
        return;
    }
    fait = true;
    std::string chemin = Ship::Context::LocateFileAcrossAppDirs("sohmod_lieu.json");
    if (!std::filesystem::exists(chemin)) {
        return;
    }
    try {
        std::ifstream f(chemin);
        nlohmann::json cfg = nlohmann::json::parse(f);
        std::string nom = cfg.value("lieu", "");
        for (int i = 0; i < gNbLieux; i++) {
            if (nom == gLieux[i].nom) {
                Aiguiller(i, cfg.value("entree", 0));
            }
        }
    } catch (const std::exception& e) {
        SPDLOG_ERROR("[SohModder] sohmod_lieu.json illisible : {}", e.what());
    }
}

// Donjons de mod : le jeu compte les clés dans dungeonKeys[mapIndex] et ne règle mapIndex que dans ses propres scènes.
// Dans un casier de test il garderait l'ancienne valeur (celle de la forêt, du Temple du Feu...) : on le règle nous-mêmes.
static void ReglerCles(int16_t sceneNum) {
    if (sceneNum < 0 || sceneNum >= SCENE_ID_MAX || sLieuDansScene[sceneNum] < 0) {
        return;
    }
    int cases = gLieux[sLieuDansScene[sceneNum]].cles;
    if (cases >= 0) {
        gSaveContext.mapIndex = cases;
    }
}

static void EnregistrerLieux() {
    for (int i = 0; i < SCENE_ID_MAX; i++) {
        sLieuDansScene[i] = -1;
    }
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnGameFrameUpdate>(ChaqueImage);
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnSceneInit>(ReglerCles);
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnZTitleUpdate>(LireDemarrage);
}
static RegisterShipInitFunc initLieux(EnregistrerLieux);
'''


def entree_aiguillage(projet, sources=None):
    """numéro de l'entrée d'aiguillage (à donner au « lancement en debug »)"""
    g = groupe_aiguillage(projet)
    if g is None:
        return None
    return C.entree_emplacement(sources or _sources(projet), g)


def preparer_test(projet, sl, entree=0):
    """écrit <SoH>/sohmod_lieu.json pour « Tester ce lieu » -> numéro d'entrée à passer au debug"""
    (projet.soh / "sohmod_lieu.json").write_text(json.dumps({"lieu": sl, "entree": int(entree)}))
    return entree_aiguillage(projet)


# ====================================================================================== graphe, vérifications
def graphe(projet):
    """-> {"noeuds": [...], "aretes": [...]} ; les lieux du jeu d'origine reliés apparaissent aussi."""
    sources = _sources(projet)
    lieux = charger_tous(projet)
    jeu = entrees_jeu(sources)
    noeuds, aretes = {}, []
    for sl, l in lieux.items():
        noeuds[f"lieu:{sl}"] = {"id": f"lieu:{sl}", "nom": l.get("nom", sl), "type": "lieu", "slug": sl,
                                "pos": l.get("pos") or [60, 60], "exporte": exporte(projet, sl) is not None}

    def noeud_jeu(entree):
        nom, scene = jeu.get(int(entree), (f"entrée {entree}", None))
        cle = f"jeu:{scene or nom}"
        if cle not in noeuds:
            joli = nom_scene_jeu(sources, scene) if scene else nom.replace("_", " ").title()
            noeuds[cle] = {"id": cle, "nom": joli, "type": "jeu", "scene": scene, "pos": None}
        return cle

    for sl, l in lieux.items():
        exp = exporte(projet, sl) or {}
        for z in sorted(exp.get("sorties", []), key=lambda z: z["nom"]):
            d = l.get("routes", {}).get(z["nom"]) or z.get("dest") or {}
            if d.get("type") == "lieu" and d.get("lieu") in lieux:
                vers = f"lieu:{d['lieu']}"
            elif d.get("type") == "jeu":
                vers = noeud_jeu(d.get("entree", ENTREE_PAR_DEFAUT))
            else:
                vers = None
            aretes.append({"de": f"lieu:{sl}", "vers": vers, "etiquette": z["nom"], "lieu": sl, "zone": z["nom"],
                           "dest": d})
    sc = scenes_jeu(sources)
    inv = {v: k for k, v in sc.items()}
    for lien in liens_jeu(projet):
        if lien.get("lieu") in lieux and lien.get("scene") in sc:
            cle = f"jeu:{sc[lien['scene']]}"
            if cle not in noeuds:
                noeuds[cle] = {"id": cle, "nom": nom_scene_jeu(sources, sc[lien["scene"]]), "type": "jeu",
                               "scene": sc[lien["scene"]], "pos": None}
            aretes.append({"de": cle, "vers": f"lieu:{lien['lieu']}", "etiquette": f"porte {lien['sortie']}",
                           "jeu": lien, "dest": {"type": "lieu", "lieu": lien["lieu"], "entree": lien.get("entree", 0)}})
    return {"noeuds": list(noeuds.values()), "aretes": aretes}


def changer_destination(projet, arete, dest):
    """clic sur une flèche du graphe : nouvelle destination ({"type": "lieu", "lieu": slug, "entree": n} ou
    {"type": "jeu", "entree": numéro})"""
    if arete.get("jeu") is not None:
        liens = liens_jeu(projet)
        for x in liens:
            if x.get("scene") == arete["jeu"]["scene"] and x.get("sortie") == arete["jeu"]["sortie"]:
                if dest.get("type") == "lieu":
                    x["lieu"], x["entree"] = dest["lieu"], dest.get("entree", 0)
                else:
                    liens.remove(x)
                break
        enregistrer_liens_jeu(projet, liens)
        return
    lieu = charger_tous(projet)[arete["lieu"]]
    lieu.setdefault("routes", {})[arete["zone"]] = dest
    enregistrer(projet, lieu)


def entrees_du_lieu(projet, sl):
    """-> liste de noms d'entrées (« Entrée 1 »...) d'après l'export de Blender"""
    exp = exporte(projet, sl) or {}
    return [(d["index"], d.get("nom", f"Entrée {d['index'] + 1}")) for d in sorted(exp.get("departs", []), key=lambda d: d["index"])]


def diagnostiquer(projet):
    """messages clairs sur ce qui ne va pas (liste de textes)"""
    msgs = []
    lieux = charger_tous(projet)
    for sl, l in lieux.items():
        if exporte(projet, sl) is None:
            msgs.append(f"« {l.get('nom', sl)} » : jamais exporté. Ouvre-le dans Blender puis fais Ctrl+S.")
    try:
        p = plan(projet)
        msgs += p["avert"]
    except Exception as e:  # archive absente...
        msgs.append(f"vérification partielle : {e}")
    if lieux and groupe_aiguillage(projet) is None:
        msgs.append("Les 8 emplacements de test sont pris par « Créer une scène » : les lieux ne peuvent pas être reliés.")
    par_casier = {}
    for sl, l in lieux.items():
        par_casier.setdefault(l.get("casier"), []).append(l.get("nom", sl))
    for c, noms in par_casier.items():
        if len(noms) > 1:
            msgs.append(f"« {' », « '.join(noms)} » partagent le même casier ({c}) : leurs coffres, interrupteurs et "
                        f"ennemis vaincus sont mélangés. Normal si tu as plus de {len(C.EMPLACEMENTS)} lieux.")
    return msgs


# ====================================================================================== Blender
def textures_du_jeu(projet):
    """extrait (une fois) les textures des décors du jeu pour les réutiliser -> dossier"""
    d = racine(projet) / "_textures_jeu"
    if d.is_dir() and any(d.glob("*.png")):
        return d
    d.mkdir(parents=True, exist_ok=True)
    A, infos = projet.archive, projet.infos_textures
    for prefixe in ("scenes/shared/spot04_scene/", "scenes/shared/link_home_scene/", "scenes/shared/spot00_scene/"):
        for n in A.noms(prefixe):
            if "_room_" not in n or "Tex" not in n:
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
            T.decoder(fmt, w, h, brut, pal).convert("RGBA").save(d / f"{n.split('/')[-1]}.png")
    return d


def textures_paysage(projet):
    """extrait (une fois) les quelques textures du jeu choisies pour les paysages -> {rôle: chemin du PNG}
    (herbe, terre, pierre, sable, eau, bois, mur, toit, glace) ; un rôle introuvable est simplement absent."""
    d = textures_du_jeu(projet)
    A, infos = projet.archive, projet.infos_textures
    noms = None
    out = {}
    for role, (scene, fin) in PM.TEXTURES.items():
        f = d / f"paysage_{role}.png"
        if not f.exists():
            if noms is None:
                noms = set(A.noms("scenes/shared/"))
            n = f"scenes/shared/{scene}_scene/{scene}_sceneTex_{fin}"
            if n not in noms:
                continue
            fmt, w, h, brut = T.lire_ressource(A.lire(n))
            pal = None
            tl = infos.get(n, {}).get("tlut_chemin")
            if fmt.startswith("ci") and tl in A:
                pal = T.lire_ressource(A.lire(tl))[3]
            T.decoder(fmt, w, h, brut, pal).convert("RGBA").convert("RGB").save(f)
        out[role] = str(f)
    return out


def preparer_blender(projet, sl):
    """écrit lieux/<sl>/config.json lu par blender_lieu.py"""
    from . import debug
    lieu = charger_tous(projet)[sl]
    d = dossier_lieu(projet, sl)
    tex = textures_du_jeu(projet)
    num, _, _ = S.table_acteurs(_sources(projet))
    ids = {v: k for k, v in num.items()}
    presets = [{"nom": n, "id": ids[a], "params": p} for n, a, p in C.PRESETS if a in ids]
    sol = None
    meilleur = -1
    for p in sorted(tex.glob("spot04*.png")):
        full = Image.open(p).convert("RGBA")
        if full.getextrema()[3][0] < 255 or full.width < 32:
            continue
        im = full.convert("RGB").resize((8, 8))
        px = list(im.getdata())
        vert = sum(g - (r + b) / 2 for r, g, b in px) / len(px)
        if vert > meilleur:
            meilleur, sol = vert, str(p)
    dests = [{"nom": f"Jeu : {n.strip('★ ')}", "type": "jeu", "entree": e} for e, n in debug.entrees(_sources(projet))
             if n.startswith("★")]
    for s2, l2 in charger_tous(projet).items():
        if s2 != sl:
            dests.append({"nom": f"Mon lieu : {l2.get('nom', s2)}", "type": "lieu", "lieu": s2, "entree": 0})
    cfg = {"nom": lieu.get("nom", sl), "slug": sl, "dossier": str(d), "presets": presets, "destinations": dests,
           "acteurs_donjon": {n: ids[n] for n in DJ.noms_acteurs() if n in ids},
           "dossier_textures": str(tex), "texture_sol": sol, "textures_paysage": textures_paysage(projet),
           "modele": lieu.get("modele", "vide"),
           "types_collision": {k: v["nom"] for k, v in R.TYPES.items()}}
    d.mkdir(parents=True, exist_ok=True)
    (d / "config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=1))
    return d / "config.json"


def ouvrir_blender(projet, sl, importer=None):
    """lance Blender sur le lieu (le crée s'il n'existe pas encore). `importer` = fichier FBX/OBJ/GLB à importer."""
    import subprocess
    from . import gui
    cfg = preparer_blender(projet, sl)
    d = cfg.parent
    script = str(Path(__file__).resolve().parent / "blender_lieu.py")
    blend = d / "lieu.blend"
    args = [str(blend), "--python", script, "--"] if blend.exists() else ["--python", script, "--", "--creer", str(cfg)]
    if importer:
        copie = d / ("import_" + Path(importer).name)
        if Path(importer).resolve() != copie.resolve():
            shutil.copy(importer, copie)  # Blender (flatpak) voit sûrement le dossier du projet
        args += ["--importer-niveau", str(copie)]
    return subprocess.Popen(gui.commande_blender(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
