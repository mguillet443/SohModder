"""Ciel et lumière d'un lieu : éclairage (commande de scène 0x0F), ciel (0x11, 0x12), heure figée (0x10).

Format (soh/resource/importer/scenecommand/*Factory.cpp), chaque commande = int32 numéro puis :
  0x0F  int32 n, puis n réglages de 22 octets : ambiante RVB (3 u8), lumière 1 direction (3 s8) + couleur (3 u8),
        lumière 2 direction (3 s8) + couleur (3 u8), brouillard couleur (3 u8), début s16 (10 bits bas = distance,
        6 bits hauts = vitesse de fondu), fin u16.  Plusieurs réglages = moments de la journée (aube, jour, soir, nuit…).
  0x10  hour s8, minute s8, vitesse du temps s8 (0 = heure figée)
  0x11  inconnu s8, ciel s8, météo s8, intérieur s8
  0x12  ciel désactivé s8, soleil/lune désactivés s8

Stockage : <projet>/ambiances.json
  {"scenes": {"spot04": {"mode": "look"|"moments", "look": {...}, "moments": [réglage, ...],
                         "ciel": {"skybox": 1, "meteo": 0, "interieur": 0, "sans_astres": false} | null,
                         "heure": {"h": 18, "min": 0} | null, "preset": "Crépuscule"}}}
Mode « look » : une ambiance appliquée à tous les moments de la scène (mélangée avec l'éclairage d'origine).
Mode « moments » : chaque réglage est écrit tel quel (les autres versions de la scène : le moment de même numéro).
"""
import json
import re
import struct
from pathlib import Path

from .archive import TAILLE_ENTETE
from . import scenes as S

FICHIER = "ambiances.json"
CLES = ("amb", "d1", "c1", "d2", "c2", "fog")
NOMS_MOMENTS = ["Réglage"]

CIELS = {0: "Aucun ciel (fond uni)", 1: "Ciel normal (jour/nuit selon l'heure)", 29: "Ciel nuageux (forêt)",
         3: "Coucher de soleil couvert", 2: "Ciel du bazar", 5: "Carte (cinématique)"}


# ------------------------------------------------------------------ lecture / écriture des octets
def lire_reglages(data, cmd):
    n = struct.unpack_from("<i", data, cmd["debut"] + 4)[0]
    out = []
    for i in range(n):
        v = struct.unpack_from("<3B3b3B3b3B3BhH", data, cmd["debut"] + 8 + 22 * i)
        out.append({"amb": list(v[0:3]), "d1": list(v[3:6]), "c1": list(v[6:9]), "d2": list(v[9:12]),
                    "c2": list(v[12:15]), "fog": list(v[15:18]), "near": v[18] & 0x3FF, "fondu": (v[18] & 0xFC00) >> 10,
                    "far": v[19]})
    return out


def _c(v):
    return max(0, min(255, int(round(v))))


def reglages_en_octets(regl):
    b = struct.pack("<ii", 0x0F, len(regl))
    for r in regl:
        near = (int(r["near"]) & 0x3FF) | ((int(r.get("fondu", 0)) & 0x3F) << 10)
        near = near - 0x10000 if near >= 0x8000 else near
        d = [max(-128, min(127, int(x))) for x in r["d1"] + r["d2"]]
        b += struct.pack("<3B3b3B3b3B3BhH", *[_c(x) for x in r["amb"]], *d[0:3], *[_c(x) for x in r["c1"]], *d[3:6],
                         *[_c(x) for x in r["c2"]], *[_c(x) for x in r["fog"]], near, max(0, min(65535, int(r["far"]))))
    return b


def ciel_en_octets(c, orig=(0, 1, 0, 0)):
    unk, sky, meteo, interieur = orig
    return struct.pack("<ibbbb", 0x11, unk, c.get("skybox", sky) if c.get("skybox") is not None else sky,
                       c.get("meteo") if c.get("meteo") is not None else meteo,
                       c.get("interieur") if c.get("interieur") is not None else interieur)


def heure_en_octets(h, minute):
    return struct.pack("<ibbb", 0x10, int(h) % 24, int(minute) % 60, 0)


def reecrire(data, remplace, ajouts):
    """remplace {id: octets}, ajouts {id: octets} (ajoutés avant la fin s'ils manquent)"""
    cmds = S.lire_commandes(data)
    presents = {c["id"] for c in cmds}
    out = []
    for c in cmds:
        if c["id"] == 0x14:
            out += [o for i, o in ajouts.items() if i not in presents]
        out.append(remplace.get(c["id"], data[c["debut"]:c["fin"]]))
    return data[:TAILLE_ENTETE] + struct.pack("<I", len(out)) + b"".join(out)


# ------------------------------------------------------------------ préréglages (look appliqué à tous les moments)
def _look(amb, c1, c2, fog, mix, near=None, far=None, ciel=None, heure=None, texte=""):
    return {"look": {"amb": amb, "c1": c1, "c2": c2, "fog": fog, "mix": mix, "near": near, "far": far},
            "ciel": ciel, "heure": heure, "texte": texte}


PRESETS = {
    "Crépuscule": _look([110, 70, 80], [255, 140, 70], [90, 60, 120], [230, 120, 80], 80, 900, 4200,
                        {"skybox": 1}, {"h": 18, "min": 0}, "Soleil bas, tout est orangé. Heure figée à 18 h."),
    "Nuit d'orage": _look([30, 35, 60], [90, 100, 150], [30, 30, 70], [25, 28, 45], 85, 850, 3000,
                          {"skybox": 1}, {"h": 0, "min": 0}, "Sombre et bleuté, brouillard proche. Minuit figé."),
    "Brume": _look([150, 155, 160], [190, 195, 200], [150, 150, 160], [200, 205, 210], 70, 600, 2600,
                   None, None, "Un brouillard épais gris clair : on voit à peine au loin."),
    "Désert brûlant": _look([190, 150, 90], [255, 210, 120], [220, 160, 80], [240, 200, 140], 75, 950, 6500,
                            {"skybox": 1}, {"h": 12, "min": 0}, "Lumière jaune écrasante, midi figé."),
    "Grotte": _look([40, 45, 55], [90, 100, 110], [40, 40, 60], [10, 12, 20], 85, 700, 2200,
                    {"skybox": 0}, None, "Sombre, froid, plus de ciel."),
    "Monde des ombres (violet/noir)": _look([70, 30, 100], [150, 60, 200], [60, 20, 90], [20, 5, 35], 95, 800, 3200,
                                            {"skybox": 0, "sans_astres": True}, None,
                                            "Violet et noir, pas de ciel ni de soleil."),
}


def appliquer_look(regl, look):
    """réglages d'origine -> réglages teintés par le look"""
    m = look.get("mix", 80) / 100.0
    out = []
    for r in regl:
        n = json.loads(json.dumps(r))
        for cle in ("amb", "c1", "c2", "fog"):
            n[cle] = [r[cle][i] * (1 - m) + look[cle][i] * m for i in range(3)]
        if look.get("near") is not None:
            n["near"] = int(r["near"] * (1 - m) + look["near"] * m)
        if look.get("far") is not None:
            n["far"] = int(r["far"] * (1 - m) + look["far"] * m)
        out.append(n)
    return out


def reglages_finaux(cfg, regl, indice_couche=0):
    """réglages à écrire pour une couche de scène (liste d'origine `regl`)"""
    if cfg.get("mode") == "moments" and cfg.get("moments"):
        mo = cfg["moments"]
        if indice_couche == 0:
            return mo
        return [mo[min(i, len(mo) - 1)] for i in range(len(regl))]
    return appliquer_look(regl, cfg["look"]) if cfg.get("look") else regl


# ------------------------------------------------------------------ stockage
def fichier(projet):
    return projet.dossier / FICHIER


def charger_ambiances(projet):
    f = fichier(projet)
    if f.exists():
        try:
            return json.loads(f.read_text()).get("scenes", {})
        except ValueError:
            return {}
    return {}


def enregistrer_ambiances(projet, scenes):
    f = fichier(projet)
    if not scenes:
        f.unlink(missing_ok=True)
        return
    f.write_text(json.dumps({"scenes": scenes}, indent=1, ensure_ascii=False))


# ------------------------------------------------------------------ ressources d'une scène
def ressources_scene(archive, scene):
    """[chemin principal, chemins des autres versions (nuit, adulte…)] ; [] si la scène n'existe pas"""
    if scene.startswith("sohmod_"):
        cands = [n for n in archive.noms(f"scenes/shared/{scene}/") if n == f"scenes/shared/{scene}/{scene}"]
        return cands
    salles = S.scenes(archive).get(scene)
    if not salles:
        return []
    r = salles[0].rsplit("/", 1)[0] + f"/{scene}_scene"
    if r not in archive:
        return []
    out = [r]
    for c in S.lire_commandes(archive.lire(r)):
        if c["id"] == 0x18:
            out += [x.replace("__OTR__", "") for x in c["couches"] if x]
    return out


def lire_scene(archive, scene, data=None):
    """-> {"regl": [...], "ciel": (unk, sky, meteo, int) | None, "heure": (h, min, incr) | None} de la couche principale"""
    r = ressources_scene(archive, scene)
    if not r:
        return None
    d = data if data is not None else archive.lire(r[0])
    out = {"regl": [], "ciel": None, "heure": None, "ressource": r[0]}
    for c in S.lire_commandes(d):
        if c["id"] == 0x0F:
            out["regl"] = lire_reglages(d, c)
        elif c["id"] == 0x11:
            out["ciel"] = struct.unpack_from("<4b", d, c["debut"] + 4)
        elif c["id"] == 0x10:
            out["heure"] = struct.unpack_from("<3b", d, c["debut"] + 4)
    return out


def appliquer_a_ressource(data, cfg, indice_couche):
    cmds = S.lire_commandes(data)
    regl = next((lire_reglages(data, c) for c in cmds if c["id"] == 0x0F), [])
    remplace, ajouts = {}, {}
    if regl:
        remplace[0x0F] = reglages_en_octets(reglages_finaux(cfg, regl, indice_couche))
    ciel = cfg.get("ciel")
    if ciel:
        c11 = next((c for c in cmds if c["id"] == 0x11), None)
        orig = struct.unpack_from("<4b", data, c11["debut"] + 4) if c11 else (0, 1, 0, 0)
        remplace[0x11] = ajouts[0x11] = ciel_en_octets(ciel, orig)
        if ciel.get("sans_astres") is not None:
            remplace[0x12] = ajouts[0x12] = struct.pack("<ibb", 0x12, 1 if ciel.get("sans_ciel_tout") else 0,
                                                       1 if ciel["sans_astres"] else 0)
    h = cfg.get("heure")
    if h:
        remplace[0x10] = ajouts[0x10] = heure_en_octets(h["h"], h.get("min", 0))
    return reecrire(data, remplace, ajouts)


def appliquer_au_mod(projet, archive, res, avert):
    amb = charger_ambiances(projet)
    for scene, cfg in sorted(amb.items()):
        try:
            rs = ressources_scene(archive, scene)
            if not rs and scene.startswith("sohmod_"):
                rs = [k for k in res if k == f"scenes/shared/{scene}/{scene}"]
            if not rs:
                avert.append(f"ambiance de « {scene} » : cette scène n'existe plus, ignorée")
                continue
            for i, r in enumerate(rs):
                base = res.get(r)
                if base is None:
                    base = archive.lire(r)
                res[r] = appliquer_a_ressource(base, cfg, i)
            avert.append(f"ambiance « {cfg.get('preset') or 'perso'} » sur {scene} ({len(rs)} version(s))")
        except Exception as e:  # une ambiance cassée ne bloque pas la fabrication
            avert.append(f"ambiance de « {scene} » : {e}")


# ------------------------------------------------------------------ aperçu
def couleurs_apercu(r):
    """réglage -> (haut du ciel, horizon, soleil) approximatifs, pour le dégradé de l'aperçu"""
    fog, amb, c1 = r["fog"], r["amb"], r["c1"]
    haut = [fog[i] * 0.45 + amb[i] * 0.35 + c1[i] * 0.2 for i in range(3)]
    haut = [x * 0.75 for x in haut]
    return tuple(_c(x) for x in haut), tuple(_c(x) for x in fog), tuple(_c(x) for x in c1)
