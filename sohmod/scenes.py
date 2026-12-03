"""Scènes et salles de SoH : lecture/écriture des listes d'acteurs, géométrie des salles.

Une ressource Room (OROM) = u32 nombre de commandes, puis les commandes à la suite (int32 numéro + données).
Chaque salle a une « couche » principale (enfant de jour) et des couches alternatives (enfant de nuit,
adulte de jour, adulte de nuit, cinématiques) : ce sont d'autres ressources Room (…Set_XXXXXX).
"""
import json
import re
import struct
from pathlib import Path

from .archive import TAILLE_ENTETE

COUCHES = ["Enfant — jour", "Enfant — nuit", "Adulte — jour", "Adulte — nuit"]


class Lecteur:
    def __init__(self, data, k):
        self.d, self.k = data, k

    def lire(self, fmt):
        v = struct.unpack_from("<" + fmt, self.d, self.k)
        self.k += struct.calcsize("<" + fmt)
        return v if len(v) > 1 else v[0]

    def chaine(self):
        n = self.lire("I")
        s = self.d[self.k:self.k + n].decode("utf-8", "replace")
        self.k += n
        return s


def lire_commandes(data):
    """-> liste de dict {id, debut, fin, ...infos utiles} pour chaque commande de la ressource."""
    L = Lecteur(data, TAILLE_ENTETE)
    n = L.lire("I")
    out = []
    for _ in range(n):
        debut = L.k
        cid = L.lire("i") & 0xFF
        c = {"id": cid, "debut": debut}
        if cid in (0x00, 0x01):  # positions de départ / acteurs
            c["acteurs"] = [dict(zip(("id", "x", "y", "z", "rx", "ry", "rz", "params"), L.lire("Hhhhhhh H".replace(" ", ""))))
                            for _ in range(L.lire("I"))]
        elif cid in (0x02, 0x08, 0x19):
            L.lire("b"); L.lire("i")
        elif cid in (0x03, 0x17):
            c["chemin"] = L.chaine()
        elif cid == 0x04:
            c["salles"] = []
            for _ in range(L.lire("i")):
                c["salles"].append(L.chaine())
                L.lire("ii")
        elif cid == 0x05:
            L.lire("bbbB")
        elif cid == 0x06:
            n_ = L.lire("I")
            L.k += 2 * n_
        elif cid == 0x07:
            L.lire("bh")
        elif cid == 0x0A:
            c["dl"] = []
            L.lire("b")
            typ = L.lire("b")
            num = 1 if typ == 1 else L.lire("b")
            for _ in range(num):
                if typ == 0:
                    L.lire("b")
                    c["dl"] += [L.chaine(), L.chaine()]
                elif typ == 2:
                    L.lire("b"); L.lire("hhhh")
                    c["dl"] += [L.chaine(), L.chaine()]
                else:
                    L.lire("B"); L.chaine(); L.chaine()
                    for _ in range(L.lire("I")):
                        L.lire("HB"); L.chaine(); L.lire("IIHHBBHH")
                    L.lire("b")
                    c["dl"] += [L.chaine(), L.chaine()]
            c["dl"] = [x for x in c["dl"] if x]
        elif cid == 0x0B:
            c["objets"] = [L.lire("H") for _ in range(L.lire("I"))]
        elif cid == 0x0C:
            n_ = L.lire("I")
            L.k += 13 * n_
        elif cid == 0x0D:
            for _ in range(L.lire("I")):
                L.chaine()
        elif cid == 0x0E:
            c["portes"] = [L.lire("BBBBhhhhhH") for _ in range(L.lire("I"))]
        elif cid == 0x0F:
            n_ = L.lire("i")
            L.k += 22 * n_
        elif cid in (0x10, 0x15):
            L.lire("bbb")
        elif cid == 0x11:
            L.lire("bbbb")
        elif cid == 0x12:
            L.lire("bb")
        elif cid == 0x13:
            n_ = L.lire("I")
            L.k += 2 * n_
        elif cid == 0x14:
            pass
        elif cid == 0x16:
            L.lire("b")
        elif cid == 0x18:
            c["couches"] = [L.chaine() for _ in range(L.lire("I"))]
        else:
            raise ValueError(f"commande de scène inconnue 0x{cid:02X}")
        c["fin"] = L.k
        out.append(c)
    return out


def acteurs_en_octets(acteurs):
    b = struct.pack("<iI", 0x01, len(acteurs))
    for a in acteurs:
        b += struct.pack("<HhhhhhhH", int(a["id"]) & 0xFFFF, *(max(-32768, min(32767, int(round(a[k]))))
                                                              for k in ("x", "y", "z", "rx", "ry", "rz")),
                         int(a["params"]) & 0xFFFF)
    return b


def objets_en_octets(objets):
    return struct.pack("<iI", 0x0B, len(objets)) + b"".join(struct.pack("<H", o) for o in objets)


def remplacer(data, acteurs=None, objets=None):
    """Réécrit une ressource Room avec une nouvelle liste d'acteurs (et d'objets à charger)."""
    cmds = lire_commandes(data)
    morceaux, n = [], 0
    vus = set()
    for c in cmds:
        brut = data[c["debut"]:c["fin"]]
        if c["id"] == 0x01 and acteurs is not None:
            brut = acteurs_en_octets(acteurs)
            vus.add(0x01)
        elif c["id"] == 0x0B and objets is not None:
            brut = objets_en_octets(objets)
            vus.add(0x0B)
        elif c["id"] == 0x14:  # fin : on ajoute avant elle ce qui manquait
            if acteurs is not None and 0x01 not in vus and acteurs:
                morceaux.append(acteurs_en_octets(acteurs)); n += 1
            if objets is not None and 0x0B not in vus and objets:
                morceaux.append(objets_en_octets(objets)); n += 1
        morceaux.append(brut)
        n += 1
    return data[:TAILLE_ENTETE] + struct.pack("<I", n) + b"".join(morceaux)


# ------------------------------------------------------------------ noms
_TABLES = {}


def table_acteurs(sources):
    """numéro -> nom (EN_KO...), et nom -> objet (OBJECT_KM1...) lu dans les sources des acteurs."""
    if "acteurs" not in _TABLES:
        from . import donnees
        if not donnees.sources_ok(sources):
            t = donnees.tables()
            num = {int(k): v for k, v in t.get("acteurs", {}).items() if v != "SOHMOD_PERSO"}
            from . import createur
            num[createur.id_acteur(None)] = "SOHMOD_PERSO"  # l'acteur des personnages créés (onglet Créer un personnage)
            _TABLES["acteurs"] = (num, t.get("objet_acteur", {}), t.get("objets", {}))
            return _TABLES["acteurs"]
        src = Path(sources).expanduser()
        t = (src / "soh/include/tables/actor_table.h").read_text()
        num = {int(a, 16): b for a, b in re.findall(r"/\* (0x[0-9A-Fa-f]+) \*/\s*DEFINE_ACTOR\w*\(\s*\w+,\s*ACTOR_(\w+)", t)}
        objets = {}
        for f in (src / "soh/src/overlays/actors").rglob("z_*.c"):
            m = re.search(r"ActorInit\s+\w+\s*=\s*\{\s*ACTOR_(\w+)\s*,\s*\w+\s*,\s*[^,]+,\s*OBJECT_(\w+)", f.read_text(errors="replace"))
            if m:
                objets[m.group(1)] = m.group(2)
        ot = (src / "soh/include/tables/object_table.h").read_text()
        obj_num = {b: int(a, 16) for a, b in re.findall(r"/\* (0x[0-9A-Fa-f]+) \*/\s*DEFINE_OBJECT\w*\(\s*\w+,\s*OBJECT_(\w+)", ot)}
        from . import createur
        num[createur.id_acteur(sources)] = "SOHMOD_PERSO"  # l'acteur des personnages créés (onglet Créer un personnage)
        _TABLES["acteurs"] = (num, objets, obj_num)
    return _TABLES["acteurs"]


NOMS_FR = {
    "SOHMOD_PERSO": "Personnage créé (SohModder) : les params = son numéro",
    "EN_BOX": "Coffre", "EN_KUSA": "Herbe", "OBJ_TSUBO": "Jarre", "EN_ITEM00": "Objet au sol (rubis, cœur…)",
    "EN_KO": "Kokiri", "EN_MD": "Mido", "EN_SA": "Saria", "EN_OWL": "Hibou (Kaepora)", "EN_SW": "Skulltula",
    "EN_ST": "Skulltula géante", "EN_DEKUBABA": "Mojo Baba", "EN_DEKUNUTS": "Peste Mojo", "EN_OKUTA": "Octorok",
    "EN_TITE": "Araknon", "EN_TEST": "Stalfos", "EN_ZF": "Lézalfos", "EN_FIREFLY": "Saigneur (chauve-souris)",
    "EN_WOOD02": "Arbre", "OBJ_BOMBIWA": "Rocher (bombe)", "EN_ISHI": "Pierre", "EN_NIW": "Cocotte",
    "EN_HY": "Habitant d'Hyrule", "EN_HEISHI1": "Garde", "EN_HEISHI2": "Garde", "EN_GO": "Goron",
    "EN_GO2": "Goron", "EN_ZO": "Zora", "EN_GE1": "Gerudo", "EN_ELF": "Fée", "EN_WONDER_TALK2": "Message (zone)",
    "EN_KANBAN": "Panneau", "EN_A_OBJ": "Panneau / objet simple", "DOOR_SHUTTER": "Porte (barreaux)",
    "EN_DOOR": "Porte", "DOOR_WARP1": "Téléporteur bleu", "EN_RIVER_SOUND": "Son d'ambiance",
    "EN_BUTTE": "Papillon", "EN_FISH": "Poisson", "OBJ_SYOKUDAI": "Torche", "EN_GS": "Pierre à potins",
    "EN_TORCH2": "Link sombre", "EN_SKB": "Stalenfant", "EN_RD": "ReDead / Gibdo", "EN_PO_SISTERS": "Sœurs Spectre",
    "EN_FD": "Volvagia", "BOSS_GOMA": "Gohma", "EN_TK": "Dampé", "EN_MA1": "Malon", "EN_TA": "Talon",
    "EN_DU": "Darunia", "EN_RU1": "Ruto", "EN_NB": "Nabooru", "EN_ZL4": "Zelda (enfant)", "EN_XC": "Sheik",
    "EN_HORSE": "Épona", "EN_COW": "Vache", "EN_DOG": "Chien", "EN_CROW": "Corbeau", "OBJ_KIBAKO": "Caisse",
    "OBJ_KIBAKO2": "Grosse caisse", "EN_POH": "Esprit", "EN_BOM": "Bombe", "EN_BOMBF": "Fleur bombe",
}


def nom_acteur(sources, ident):
    num, _, _ = table_acteurs(sources)
    nom = num.get(ident, f"0x{ident:04X}")
    fr = NOMS_FR.get(nom)
    return f"{fr} ({nom})" if fr else nom


# ------------------------------------------------------------------ scènes disponibles
LIEU_SALLE = re.compile(r"scenes/[^/]+/(sohmod_\w+)/\1_room_(\d+)$")


def lieu_de(ressource):
    """salle d'un lieu créé dans « Mes lieux » : scenes/shared/sohmod_<slug>/sohmod_<slug>_room_<n> -> (slug, n) ; sinon None"""
    m = LIEU_SALLE.match(ressource)
    return (m.group(1)[len("sohmod_"):], int(m.group(2))) if m else None


def scenes(archive):
    """-> {nom de scène: [ressources des salles]}"""
    out = {}
    for n in archive.noms("scenes/"):
        m = re.match(r"scenes/[^/]+/(\w+)_scene/\1_room_(\d+)$", n) or LIEU_SALLE.match(n)  # lieux du jeu et lieux du mod
        if m:
            out.setdefault(m.group(1), []).append(n)
    for k in out:
        out[k].sort(key=lambda s: int(s.rsplit("_", 1)[1]))
    return dict(sorted(out.items()))


def couches(archive, salle):
    """-> liste (nom affiché, ressource) des couches de la salle (enfant jour/nuit, adulte jour/nuit, cinématiques)"""
    cmds = lire_commandes(archive.lire(salle))
    out = [(COUCHES[0], salle)]
    for c in cmds:
        if c["id"] == 0x18:
            for i, chemin in enumerate(c["couches"]):
                if chemin:
                    nom = COUCHES[i + 1] if i + 1 < len(COUCHES) else f"Cinématique {i - 2}"
                    out.append((nom, chemin.replace("__OTR__", "")))
    return out


def contenu(archive, ressource):
    """acteurs, objets, display lists (géométrie) d'une couche de salle"""
    cmds = lire_commandes(archive.lire(ressource))
    acteurs, objets, dls = [], [], []
    for c in cmds:
        acteurs = c.get("acteurs", acteurs) if c["id"] == 0x01 else acteurs
        objets = c.get("objets", objets)
        dls += c.get("dl", [])
    if not dls and "Set_" in ressource:  # les couches alternatives réutilisent la géométrie de la salle
        base = re.sub(r"Set_[0-9A-F]+$", "", ressource)
        if base in archive:
            for c in lire_commandes(archive.lire(base)):
                dls += c.get("dl", [])
    return acteurs, objets, dls


# ------------------------------------------------------------------ dans un projet de mod
def dossier_couche(projet, ressource):
    """mod/scenes/<scène>/<couche>/"""
    parties = ressource.split("/")
    return projet.dossier / "scenes" / parties[-2] / parties[-1]


def acteurs_du_mod(dossier):
    """La version la plus récente des acteurs : éditeur de SohModder (acteurs.json) ou Blender (acteurs.blender.json)."""
    cands = [f for f in (dossier / "acteurs.json", dossier / "acteurs.blender.json") if f.exists()]
    if not cands:
        return None
    f = max(cands, key=lambda p: p.stat().st_mtime)
    return json.loads(f.read_text())["acteurs"]


def objets_necessaires(sources, acteurs, objets):
    """Ajoute à la liste d'objets de la salle ceux dont les acteurs ont besoin (sinon ils n'apparaissent pas)."""
    num, obj_acteur, obj_num = table_acteurs(sources)
    out = list(objets)
    for a in acteurs:
        o = obj_acteur.get(num.get(a["id"], ""))
        if o and not o.startswith("GAMEPLAY_") and o in obj_num and obj_num[o] not in out:
            out.append(obj_num[o])
        # briques de donjon : certains acteurs (interrupteur, bloc) dessinent avec gameplay_dangeon_keep
        from . import donjons as DJ
        for sup in DJ.objets_supplementaires(num.get(a["id"], ""), a.get("params", 0)):
            if sup in obj_num and obj_num[sup] not in out:
                out.append(obj_num[sup])
    return out


def appliquer_au_mod(projet, archive, res, avert):
    """Pour chaque couche modifiée : réécrit la ressource Room (acteurs + objets) et applique la géométrie."""
    racine = projet.dossier / "scenes"
    if not racine.is_dir():
        return
    appliquer_sorties(projet, archive, res, avert)
    sources = projet.conf.get("sources_soh") or "~/Documents/Zelda/soh"
    for info in sorted(racine.rglob("couche.json")):
        d = info.parent
        ressource = json.loads(info.read_text())["ressource"]
        if ressource not in archive:
            continue
        acteurs = acteurs_du_mod(d)
        if acteurs is not None:
            orig = archive.lire(ressource)
            a0, o0, _ = contenu(archive, ressource)
            pareil = len(a0) == len(acteurs) and all(
                all(round(x[k]) == round(y[k]) for k in ("id", "x", "y", "z", "rx", "ry", "rz", "params"))
                for x, y in zip(a0, acteurs))
            if not pareil:
                objets = objets_necessaires(sources, acteurs, o0)
                res[ressource] = remplacer(res.get(ressource, orig), acteurs, objets if objets != o0 else None)
                avert.append(f"scène {d.parent.name}/{d.name} : {len(acteurs)} acteurs"
                             + (f" (+{len(objets) - len(o0)} objet(s) chargé(s))" if len(objets) > len(o0) else ""))
        geo = d / "modele.modif.json"
        if geo.exists():
            from .modeles import Modeles
            n = Modeles(archive).appliquer(geo, res)
            avert.append(f"scène {d.parent.name}/{d.name} : géométrie, {n} sommets")


NOMS_SCENES = {
    "link_home": "Maison de Link", "spot04": "Forêt Kokiri", "kokiri_shop": "Boutique Kokiri",
    "kokiri_home": "Maison de Saria / Kokiris", "spot10": "Bois Perdus", "spot05": "Bosquet Sacré",
    "ydan": "Arbre Mojo (donjon)", "ydan_boss": "Arbre Mojo : boss", "spot00": "Plaine d'Hyrule",
    "spot20": "Ranch Lon Lon", "market_day": "Bourg d'Hyrule (jour)", "market_night": "Bourg d'Hyrule (nuit)",
    "entra": "Entrée du Bourg", "shrine": "Devant le Temple du Temps", "tokinoma": "Temple du Temps",
    "spot15": "Château d'Hyrule", "nakaniwa": "Jardin du château", "spot01": "Village Cocorico",
    "kakariko": "Maisons de Cocorico", "spot02": "Cimetière", "spot16": "Chemin du Mont du Péril",
    "golon": "Village Goron", "ddan": "Caverne Dodongo", "ddan_boss": "Caverne Dodongo : boss",
    "spot17": "Cratère du Mont du Péril", "spot03": "Rivière Zora", "spot07": "Domaine Zora",
    "spot08": "Fontaine Zora", "bdan": "Ventre de Jabu-Jabu", "spot06": "Lac Hylia",
    "spot09": "Vallée Gerudo", "spot12": "Forteresse Gerudo", "spot13": "Désert hanté",
    "spot11": "Colosse du désert", "Bmori1": "Temple de la Forêt", "HIDAN": "Temple du Feu",
    "MIZUsin": "Temple de l'Eau", "HAKAdan": "Temple de l'Ombre", "jyasinzou": "Temple de l'Esprit",
    "ice_doukutu": "Caverne Polaire", "HAKAdanCH": "Puits", "ganontika": "Château de Ganon",
    "ganon": "Tour de Ganon", "kenjyanoma": "Sanctuaire des Sages", "turibori": "Étang de pêche",
    "daiyousei_izumi": "Fontaine de Grande Fée", "men": "Gymnase Gerudo",
}


def nom_scene(s, noms_lieux=None):
    """nom affiché d'une scène ; `noms_lieux` = {sohmod_<slug>: nom} (lieux.noms_lieux) pour tes lieux"""
    if s.startswith("sohmod_"):
        return f"🗺️ {(noms_lieux or {}).get(s, s[len('sohmod_'):])} (mon lieu)"
    return f"{NOMS_SCENES[s]} ({s})" if s in NOMS_SCENES else s


def liste_scenes(projet, scenes_dispo):
    """{nom affiché: scène} : tes lieux en tête, puis les lieux connus du jeu, puis les autres"""
    from . import lieux
    nl = lieux.noms_lieux(projet)
    noms = sorted(scenes_dispo, key=lambda s: (not s.startswith("sohmod_"), s not in NOMS_SCENES, nom_scene(s, nl).lower()))
    return {nom_scene(s, nl): s for s in noms}


# ------------------------------------------------------------------ détails par type d'acteur
TYPES_COFFRE = {
    0: "Grand coffre", 1: "Grand coffre (apparaît quand la salle est vidée)", 2: "Grand coffre décoré (clé du boss)",
    3: "Grand coffre (tombe quand un interrupteur est activé)", 5: "Petit coffre",
    7: "Petit coffre (apparaît quand la salle est vidée)", 8: "Petit coffre (tombe avec un interrupteur)",
    11: "Grand coffre (apparaît avec un interrupteur)",
}

OBJETS_FR = {
    "BOMBS_5": "5 bombes", "DEKU_NUTS_5": "5 noix Mojo", "BOMBCHUS_10": "10 missiles teigneux", "BOW": "Arc",
    "SLINGSHOT": "Lance-pierre", "BOOMERANG": "Boomerang", "HOOKSHOT": "Grappin", "LONGSHOT": "Super grappin",
    "MAGIC_BEAN": "Haricot magique", "HEART_PIECE": "Quart de cœur", "HEART_CONTAINER": "Réceptacle de cœur",
    "RUPEE_GREEN": "Rubis vert (1)", "RUPEE_BLUE": "Rubis bleu (5)", "RUPEE_RED": "Rubis rouge (20)",
    "RUPEE_PURPLE": "Rubis pourpre (50)", "RUPEE_GOLD": "Rubis d'or (200)", "KEY_SMALL": "Petite clé",
    "KEY_BOSS": "Clé du boss", "MAP": "Carte", "COMPASS": "Boussole", "SWORD_KOKIRI": "Épée Kokiri",
    "SHIELD_DEKU": "Bouclier Mojo", "SHIELD_HYLIAN": "Bouclier hylien", "SHIELD_MIRROR": "Bouclier miroir",
    "BOTTLE_EMPTY": "Flacon vide", "LENS_OF_TRUTH": "Monocle de vérité", "HAMMER": "Masse des titans",
    "BOOTS_IRON": "Bottes de plomb", "BOOTS_HOVER": "Bottes des airs", "TUNIC_GORON": "Tunique Goron",
    "TUNIC_ZORA": "Tunique Zora", "ARROW_FIRE": "Flèche de feu", "ARROW_ICE": "Flèche de glace",
    "ARROW_LIGHT": "Flèche de lumière", "DINS_FIRE": "Feu de Din", "FARORES_WIND": "Vent de Farore",
    "NAYRUS_LOVE": "Amour de Nayru", "OCARINA_FAIRY": "Ocarina des fées", "OCARINA_OF_TIME": "Ocarina du temps",
    "GOLD_SKULLTULA_TOKEN": "Symbole de Skulltula d'or", "ICE_TRAP": "Piège de glace", "WALLET_ADULT": "Grande bourse",
}


def objets_a_donner(sources):
    """[(numéro GI, nom affiché)] lu dans z64item.h"""
    if "gi" not in _TABLES:
        from . import donnees
        if not donnees.sources_ok(sources):
            _TABLES["gi"] = [tuple(x) for x in donnees.tables().get("objets_a_donner", [])]
            return _TABLES["gi"]
        t = (Path(sources).expanduser() / "soh/include/z64item.h").read_text()
        debut = t.index("GI_NONE")
        bloc = t[debut:t.index("}", debut)]
        out = []
        for num, nom in re.findall(r"/\* (0x[0-9A-Fa-f]+) \*/\s*GI_(\w+)", bloc):
            i = int(num, 16)
            if i == 0 or i > 0x7F or nom.startswith(("MAX", "NONE")):
                continue
            out.append((i, f"{OBJETS_FR.get(nom, nom.replace('_', ' ').title())} [0x{i:02X}]"))
        _TABLES["gi"] = out
    return _TABLES["gi"]


def dialogues_bruts(sources, nom_acteur):
    """Numéros 0x.... trouvés dans les lignes « de texte » du code de l'acteur (non filtrés)."""
    src = Path(sources).expanduser() / "soh/src/overlays/actors"
    dossiers = [d for d in src.iterdir() if d.is_dir() and d.name.lower() == "ovl_" + nom_acteur.lower()]
    trouves = []
    for d in dossiers:
        for f in sorted(d.glob("*.c")):
            for ligne in f.read_text(errors="replace").splitlines():
                if not re.search(r"textId|text|Message|return 0x|case 0x|msg|\{ *0x|, *0x", ligne, re.I):
                    continue
                for m in re.finditer(r"\b0x([0-9A-Fa-f]{4})\b", ligne):
                    v = int(m.group(1), 16)
                    if 0x0100 <= v < 0x8000 and v & 0xFF and v not in trouves:
                        trouves.append(v)
    return sorted(trouves)


def dialogues_acteur(sources, nom_acteur, ids_existants):
    """Dialogues que le code de l'acteur peut afficher (et qui existent dans le jeu)."""
    from . import donnees
    cle = ("dlg", nom_acteur)
    if cle not in _TABLES:
        if donnees.sources_ok(sources):
            _TABLES[cle] = dialogues_bruts(sources, nom_acteur)
        else:
            _TABLES[cle] = donnees.tables().get("dialogues", {}).get(nom_acteur, [])
    return [v for v in _TABLES[cle] if v in ids_existants]


def fonds(archive, ressource):
    """Images de fond pré-calculées d'une salle (Bourg, ruelles, intérieurs…) : liste de chemins de ressources."""
    base = re.sub(r"Set_[0-9A-F]+$", "", ressource)
    return [n for n in archive.noms(base + "Background_") if n.startswith(base + "Background_")]


def exporter_fonds(archive, ressource, dossier):
    out = []
    for i, n in enumerate(fonds(archive, ressource)):
        d = archive.lire(n)
        taille = struct.unpack_from("<I", d, TAILLE_ENTETE)[0]
        f = Path(dossier) / "fonds" / f"vue_{i}.jpg"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(d[TAILLE_ENTETE + 4:TAILLE_ENTETE + 4 + taille])
        out.append(str(f))
    return out


# ------------------------------------------------------------------ sorties d'un lieu (où mènent ses portes/chemins)
def fichier_scene(ressource_salle):
    """scenes/shared/spot04_scene/spot04_room_0 -> scenes/shared/spot04_scene/spot04_scene"""
    d = ressource_salle.rsplit("/", 1)[0]
    return f"{d}/{d.rsplit('/', 1)[1]}"


def sorties_scene(archive, scene):
    for c in lire_commandes(archive.lire(scene)):
        if c["id"] == 0x13:
            d = archive.lire(scene)
            n = struct.unpack_from("<I", d, c["debut"] + 4)[0]
            return list(struct.unpack_from(f"<{n}H", d, c["debut"] + 8))
    return []


def sorties_en_octets(entrees):
    return struct.pack("<iI", 0x13, len(entrees)) + b"".join(struct.pack("<H", e & 0xFFFF) for e in entrees)


def appliquer_sorties(projet, archive, res, avert):
    for f in sorted((projet.dossier / "scenes").glob("*/_scene/sorties.json")):
        info = json.loads(f.read_text())
        scene = info["ressource"]
        if scene not in archive:
            continue
        orig = archive.lire(scene)
        nouv = info["sorties"]
        if nouv == sorties_scene(archive, scene):
            continue
        cmds = lire_commandes(orig)
        morceaux = [sorties_en_octets(nouv) if c["id"] == 0x13 else orig[c["debut"]:c["fin"]] for c in cmds]
        res[scene] = orig[:TAILLE_ENTETE] + struct.pack("<I", len(morceaux)) + b"".join(morceaux)
        avert.append(f"sorties de {f.parent.parent.name} redirigées")
