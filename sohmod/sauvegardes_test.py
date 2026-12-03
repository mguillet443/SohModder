"""Sauvegardes de test pour SoH : on part d'une vraie sauvegarde (fichier .sav JSON de SaveManager.cpp)
et on modifie les champs de sections.base.data."""
import copy
import json
import shutil
import time
from pathlib import Path

# bits utiles (z64item.h / z64save.h)
EPEE_KOKIRI, EPEE_MASTER, EPEE_BIGGORON = 0x1, 0x2, 0x4
BOUCLIER_DEKU, BOUCLIER_HYLIEN, BOUCLIER_MIROIR = 0x10, 0x20, 0x40
TUNIQUE_KOKIRI, TUNIQUE_GORON, TUNIQUE_ZORA = 0x100, 0x200, 0x400
BOTTES_KOKIRI, BOTTES_FER, BOTTES_AEROBOTTES = 0x1000, 0x2000, 0x4000
# objets (emplacements de inventory.items, 24 cases) -> id de l'objet
OBJETS_ADULTE = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 8, 8: 9, 9: 10, 10: 12, 11: 13, 12: 14, 13: 15,
                 14: 16, 15: 17, 16: 18, 17: 19, 18: 20, 19: 21}
SORTS = {"debut": "Début du jeu (Link enfant, rien dans les poches)",
         "mojo": "Après l'Arbre Mojo (Link enfant, épée Kokiri, bouclier Mojo, Émeraude Kokiri)",
         "adulte": "Link adulte avec l'Épée de Légende, arc, grappin, 10 cœurs",
         "fin": "Fin du jeu : tout débloqué (20 cœurs, tous les objets, médaillons, chansons)"}
ENTREE_FORET, ENTREE_TEMPLE = 0x00EE, 0x0053
TEXTE_NOM = [183, 197, 216, 216, 204, 205, 201, 217]  # "Link" ? (codage de SoH : on garde celui du modèle)


def nom_en_codes(nom):
    """Codage des noms de fichier d'OoT : A-Z = 0xAB.., a-z = 0xC5.., 0-9 = 0x00.. (le reste -> espace 0xDF)."""
    out = []
    for c in nom[:8]:
        if c.isdigit():
            out.append(ord(c) - 48)
        elif "A" <= c <= "Z":
            out.append(0xAB + ord(c) - 65)
        elif "a" <= c <= "z":
            out.append(0xC5 + ord(c) - 97)
        else:
            out.append(0xDF)
    return out + [0xDF] * (8 - len(out))


def fichier_sav(dossier_save, emplacement):
    return Path(dossier_save) / f"file{emplacement}.sav"


def charger_modele(dossier_save, projet=None):
    """Une vraie sauvegarde sert de modèle (la structure vient de SoH lui-même)."""
    cands = []
    if projet is not None:
        cands += sorted((Path(projet.dossier) / "sauvegardes").glob("*.sav"))
    cands += [fichier_sav(dossier_save, i) for i in (1, 2, 3)]
    for c in cands:
        if c.exists():
            try:
                d = json.loads(c.read_text(encoding="utf-8"))
                if "sections" in d and "base" in d["sections"]:
                    return d
            except ValueError:
                pass
    raise FileNotFoundError("Il faut au moins une sauvegarde existante comme modèle : crée une partie dans SoH puis recommence.")


def _vide(b):
    n = len(b["inventory"]["items"])
    b["inventory"]["items"] = [255] * n
    b["inventory"]["ammo"] = [0] * len(b["inventory"]["ammo"])
    b["inventory"]["questItems"] = 0
    b["inventory"]["upgrades"] = 0
    b["inventory"]["equipment"] = 0x1100
    b["equips"] = {"buttonItems": [255] * 8, "cButtonSlots": [255] * 7, "equipment": 0x1100}
    for k in ("eventChkInf", "infTable", "itemGetInf", "randomizerInf", "gsFlags"):
        b[k] = [0] * len(b[k])
    b["health"] = b["healthCapacity"] = 48
    b["magic"] = b["magicLevel"] = 0
    b["isMagicAcquired"] = b["isDoubleMagicAcquired"] = 0
    b["rupees"] = 0
    b["linkAge"] = 1
    b["entranceIndex"] = 0x00BB
    b["dayTime"] = 0x8000
    b["totalDays"] = 0


def construire(modele, kind, nom="Link"):
    d = copy.deepcopy(modele)
    b = d["sections"]["base"]["data"]
    _vide(b)
    b["playerName"] = nom_en_codes(nom)
    if kind == "debut":
        return d
    if kind == "mojo":
        b["entranceIndex"] = ENTREE_FORET
        b["savedSceneNum"] = 0x55
        b["inventory"]["questItems"] = 1 << 18  # Émeraude Kokiri
        b["eventChkInf"][0] = 0x1 | 0x4 | 0x80  # a vu Zelda/Navi, boutique Kokiri, Arbre Mojo vaincu
        b["inventory"]["equipment"] = 0x1100 | EPEE_KOKIRI | BOUCLIER_DEKU
        b["equips"]["equipment"] = b["inventory"]["equipment"]
        b["inventory"]["items"][6] = 6  # lance-pierre
        b["inventory"]["ammo"][6] = 30
        b["equips"]["buttonItems"][:2] = [0x3B, 6]
        b["equips"]["cButtonSlots"][0] = 6
        b["rupees"] = 40
        b["magic"] = 0
        return d
    # adulte et fin
    b["linkAge"] = 0
    b["entranceIndex"] = ENTREE_TEMPLE
    b["savedSceneNum"] = 0x43
    for slot, item in OBJETS_ADULTE.items():
        b["inventory"]["items"][slot] = item
    b["inventory"]["items"][18] = 20  # bouteille vide
    for i in (0, 1, 2, 3, 6, 8):
        b["inventory"]["ammo"][i] = 30
    b["inventory"]["equipment"] = 0x1100 | EPEE_MASTER | BOUCLIER_HYLIEN | TUNIQUE_KOKIRI
    b["equips"]["equipment"] = b["inventory"]["equipment"]
    b["equips"]["buttonItems"][:2] = [0x3C, 3]
    b["equips"]["cButtonSlots"][0] = 3
    b["isMagicAcquired"] = 1
    b["magic"] = 48
    b["magicLevel"] = 1
    b["rupees"] = 500
    b["inventory"]["upgrades"] = (1 << 3) | (1 << 12) | 1  # sac de bombes, bourse, carquois
    b["health"] = b["healthCapacity"] = 16 * 10
    b["inventory"]["questItems"] = (1 << 18) | (1 << 19) | (1 << 20)
    b["eventChkInf"][0] = 0x1 | 0x4 | 0x80
    if kind == "adulte":
        return d
    # fin du jeu
    b["inventory"]["equipment"] = 0x7777
    b["equips"]["equipment"] = 0x1000 | 0x400 | 0x200 | EPEE_MASTER | BOUCLIER_MIROIR | 0x1
    for slot in range(len(b["inventory"]["items"])):
        if slot <= 19:
            b["inventory"]["items"][slot] = OBJETS_ADULTE.get(slot, 255)
    b["inventory"]["items"][18] = 20
    b["inventory"]["ammo"] = [50] * len(b["inventory"]["ammo"])
    b["inventory"]["upgrades"] = (3 << 0) | (3 << 3) | (3 << 6) | (2 << 9) | (3 << 12) | (3 << 14)
    b["health"] = b["healthCapacity"] = 16 * 20
    b["isDoubleMagicAcquired"] = 1
    b["isDoubleDefenseAcquired"] = 1
    b["inventory"]["defenseHearts"] = 20
    b["magic"] = 96
    b["magicLevel"] = 2
    b["rupees"] = 999
    b["inventory"]["questItems"] = 0x3FFFFF | (1 << 22)  # médaillons, chansons, pierres, gerudo
    b["inventory"]["gsTokens"] = 100
    b["eventChkInf"] = [0xFFFF] * len(b["eventChkInf"])
    b["itemGetInf"] = [0xFFFF] * len(b["itemGetInf"])
    b["inventory"]["dungeonItems"] = [7] * len(b["inventory"]["dungeonItems"])
    b["inventory"]["dungeonKeys"] = [8] * len(b["inventory"]["dungeonKeys"])
    return d


def installer(donnees, dossier_save, emplacement):
    """Écrit file<N>.sav (copie de secours de l'ancien dans Save/secours_sohmod/). Renvoie le fichier de secours ou None."""
    dossier = Path(dossier_save)
    dossier.mkdir(parents=True, exist_ok=True)
    dest = fichier_sav(dossier, emplacement)
    secours = None
    if dest.exists():
        sd = dossier / "secours_sohmod"
        sd.mkdir(exist_ok=True)
        secours = sd / time.strftime(f"{dest.name}.%Y%m%d-%H%M%S.bak")
        shutil.copy2(dest, secours)
    json.dump(donnees, open(dest, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return secours


def mes_parties(projet):
    return sorted((Path(projet.dossier) / "sauvegardes").glob("*.sav"))


def garder_ma_partie(projet, source, nom):
    dest = Path(projet.dossier) / "sauvegardes"
    dest.mkdir(exist_ok=True)
    cible = dest / (nom.strip().replace("/", "_") + ".sav")
    shutil.copy2(source, cible)
    return cible


def valide(fichier):
    d = json.loads(Path(fichier).read_text(encoding="utf-8"))
    return "base" in d["sections"] and "health" in d["sections"]["base"]["data"]
