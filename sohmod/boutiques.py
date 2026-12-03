"""Boutiques : changer ce que vend chaque magasin et son prix.

Mécanisme (vérifié dans les sources de SoH, soh/src/overlays/actors/) :
  - ovl_En_Ossan/z_en_ossan.c : le tableau GLOBAL `ShopItem sShopkeeperStores[11][8]` donne, pour chaque boutique
    (EnOssan.actor.params = type de vendeur) et chacune des 8 étagères, l'objet à vendre (SI_xxx, enum de z_en_girla.h).
    Il est lu quand la scène de la boutique charge le vendeur (EnOssan_UpdateShopOfferings / EnOssan_InitXxx).
    Notre script le modifie au démarrage du jeu (RegisterShipInitFunc), AVANT toute boutique : aucun fichier de SoH modifié.
  - ovl_En_GirlA/z_en_girla.c : chaque objet posé sur l'étagère est un acteur EnGirlA dont `basePrice` est le prix payé
    et affiché (copié depuis shopItemEntries[] quand l'objet est prêt). Hook OnActorUpdate sur ACTOR_EN_OSSAN :
    on réécrit basePrice des étagères du vendeur à chaque image. (le Randomizer a ses propres prix : ignoré ici.)
  Choix : tableau + hook plutôt que copie modifiée de z_en_ossan.c / z_en_girla.c (code_acteurs.py), car ça ne bloque pas
  les autres modifications de ces fichiers et ça se compile en 1 petit fichier. Réglages dans <mod>/boutiques.json.
"""
import json
import re
from pathlib import Path

NOM_SCRIPT = "boutiques_auto.cpp"
ENTETE_AUTO = """\
// ============================================================================
//  FICHIER GÉNÉRÉ PAR SOHMODDER (onglet « Boutiques ») : NE PAS MODIFIER À LA MAIN.
// ============================================================================
"""

# type de vendeur (index de sShopkeeperStores) -> nom
BOUTIQUES = [
    (0, "Boutique Kokiri"), (1, "Potions de Kakariko"), (2, "Boutique de nuit (Bombchus)"),
    (3, "Potions du Marché"), (4, "Bazar du Marché (enfant)"), (5, "Bazar de Kakariko"),
    (6, "Boutique de Talon (lait, œuf)"), (7, "Boutique Zora"), (8, "Boutique Goron"),
    (9, "Boutique d'Ingo (vide dans le jeu)"), (10, "Marchand de masques"),
]
NOM_BOUTIQUE = dict(BOUTIQUES)
MASQUES = 10

# SI_xxx -> (nom français, prix d'origine), dans l'ordre de l'enum EnGirlAShopItem
SI = {
    "SI_DEKU_NUTS_5": ("Noix Mojo ×5", 15), "SI_ARROWS_30": ("Flèches ×30", 60), "SI_ARROWS_50": ("Flèches ×50", 90),
    "SI_BOMBS_5_R25": ("Bombes ×5", 25), "SI_DEKU_NUTS_10": ("Noix Mojo ×10", 30), "SI_DEKU_STICK": ("Bâton Mojo", 10),
    "SI_BOMBS_10": ("Bombes ×10", 50), "SI_FISH": ("Poisson", 200), "SI_RED_POTION_R30": ("Potion rouge", 30),
    "SI_GREEN_POTION": ("Potion verte", 30), "SI_BLUE_POTION": ("Potion bleue", 60),
    "SI_LONGSWORD": ("Épée de Biggoron (couteau)", 1000), "SI_HYLIAN_SHIELD": ("Bouclier Hylien", 80),
    "SI_DEKU_SHIELD": ("Bouclier Mojo", 40), "SI_GORON_TUNIC": ("Tunique Goron", 200),
    "SI_ZORA_TUNIC": ("Tunique Zora", 300), "SI_RECOVERY_HEART": ("Cœur de vie", 10),
    "SI_MILK_BOTTLE": ("Lait de Lon Lon", 100), "SI_WEIRD_EGG": ("Œuf étrange", 100),
    "SI_BOMBCHU_10_1": ("Bombchus ×10", 100), "SI_BOMBCHU_20_1": ("Bombchus ×20", 180),
    "SI_DEKU_SEEDS_30": ("Graines ×30", 30), "SI_KEATON_MASK": ("Masque de Keaton", 0),
    "SI_SPOOKY_MASK": ("Masque effrayant", 0), "SI_SKULL_MASK": ("Masque de Skull Kid", 0),
    "SI_BUNNY_HOOD": ("Capuche de lapin", 0), "SI_MASK_OF_TRUTH": ("Masque de Vérité", 0),
    "SI_ZORA_MASK": ("Masque Zora", 0), "SI_GORON_MASK": ("Masque Goron", 0), "SI_GERUDO_MASK": ("Masque Gerudo", 0),
    "SI_BLUE_FIRE": ("Flamme bleue", 300), "SI_BUGS": ("Insectes", 50), "SI_BIG_POE": ("Grand Poe", 50),
    "SI_POE": ("Poe", 30), "SI_FAIRY": ("Fée", 50), "SI_ARROWS_10": ("Flèches ×10", 20), "SI_BOMBS_20": ("Bombes ×20", 80),
    "SI_BOMBS_30": ("Bombes ×30", 120), "SI_BOMBS_5_R35": ("Bombes ×5 (35)", 35),
    "SI_RED_POTION_R40": ("Potion rouge (40)", 40), "SI_RED_POTION_R50": ("Potion rouge (50)", 50),
}
MASQUES_SI = [k for k in SI if k.endswith(("_MASK", "BUNNY_HOOD")) or k in ("SI_KEATON_MASK", "SI_MASK_OF_TRUTH")]
VIDES = ("SI_19", "SI_20")
# Slots (dans EnOssan.shelfSlots) : 0 = bas droite ... 7 = haut gauche (voir z_en_ossan.h)
NOM_SLOT = ["bas droite (près)", "haut droite (près)", "bas droite (loin)", "haut droite (loin)",
            "bas gauche (près)", "haut gauche (près)", "bas gauche (loin)", "haut gauche (loin)"]

# Contenu d'origine (sShopkeeperStores de z_en_ossan.c, ordre des 8 étagères)
ORIGINE = {
    0: ["SI_DEKU_SHIELD", "SI_DEKU_NUTS_5", "SI_DEKU_NUTS_10", "SI_DEKU_STICK", "SI_DEKU_SEEDS_30", "SI_ARROWS_10",
        "SI_ARROWS_30", "SI_RECOVERY_HEART"],
    1: ["SI_GREEN_POTION", "SI_BLUE_FIRE", "SI_RED_POTION_R30", "SI_FAIRY", "SI_DEKU_NUTS_5", "SI_BUGS", "SI_POE", "SI_FISH"],
    2: ["SI_BOMBCHU_10_1", "SI_BOMBCHU_10_1", "SI_BOMBCHU_10_1", "SI_BOMBCHU_10_1", "SI_BOMBCHU_20_1", "SI_BOMBCHU_20_1",
        "SI_BOMBCHU_20_1", "SI_BOMBCHU_20_1"],
    3: ["SI_GREEN_POTION", "SI_BLUE_FIRE", "SI_RED_POTION_R30", "SI_FAIRY", "SI_DEKU_NUTS_5", "SI_BUGS", "SI_POE", "SI_FISH"],
    4: ["SI_HYLIAN_SHIELD", "SI_BOMBS_5_R35", "SI_DEKU_NUTS_5", "SI_RECOVERY_HEART", "SI_ARROWS_10", "SI_ARROWS_50",
        "SI_DEKU_STICK", "SI_ARROWS_30"],
    5: ["SI_HYLIAN_SHIELD", "SI_BOMBS_5_R25", "SI_DEKU_NUTS_5", "SI_RECOVERY_HEART", "SI_ARROWS_10", "SI_ARROWS_50",
        "SI_DEKU_STICK", "SI_ARROWS_30"],
    6: ["SI_MILK_BOTTLE", "SI_DEKU_NUTS_5", "SI_DEKU_NUTS_10", "SI_RECOVERY_HEART", "SI_WEIRD_EGG", "SI_DEKU_STICK",
        "SI_RECOVERY_HEART", "SI_RECOVERY_HEART"],
    7: ["SI_ZORA_TUNIC", "SI_ARROWS_10", "SI_RECOVERY_HEART", "SI_ARROWS_30", "SI_DEKU_NUTS_5", "SI_ARROWS_50", "SI_FISH",
        "SI_RED_POTION_R50"],
    8: ["SI_BOMBS_5_R25", "SI_BOMBS_10", "SI_BOMBS_20", "SI_BOMBS_30", "SI_GORON_TUNIC", "SI_RECOVERY_HEART",
        "SI_RED_POTION_R40", "SI_RECOVERY_HEART"],
    9: ["SI_19"] * 4 + ["SI_20"] * 4,
    10: ["SI_GERUDO_MASK", "SI_ZORA_MASK", "SI_MASK_OF_TRUTH", "SI_GORON_MASK", "SI_SKULL_MASK", "SI_KEATON_MASK",
         "SI_BUNNY_HOOD", "SI_SPOOKY_MASK"],
}
# le prix de tout ce qui n'est pas dans SI avec un prix connu : prix d'origine d'un objet
PRIX_ORIGINE = {k: v[1] for k, v in SI.items()}
PRIX_ORIGINE.update({"SI_19": 10000, "SI_20": 10000})


def choix_possibles(boutique):
    """Objets qu'on peut mettre sur une étagère de cette boutique."""
    if boutique == MASQUES:
        return list(MASQUES_SI)
    if boutique == 9:
        return [k for k in SI if k not in MASQUES_SI]
    return [k for k in SI if k not in MASQUES_SI]


def nom_si(si):
    return SI[si][0] if si in SI else ("(vide)" if si in VIDES else si)


# ------------------------------------------------------------------ lecture / écriture
def fichier_json(projet):
    return Path(projet.dossier) / "boutiques.json"


def fichier_script(projet):
    return Path(projet.dossier) / "scripts" / NOM_SCRIPT


def charger(projet):
    """-> {boutique(int): {slot(int): {"objet": SI_xxx ou None, "prix": int ou None}}}"""
    try:
        d = json.loads(fichier_json(projet).read_text()) if fichier_json(projet).exists() else {}
    except (OSError, ValueError):
        d = {}
    out = {}
    for b, slots in (d.get("boutiques") or {}).items():
        try:
            b = int(b)
        except ValueError:
            continue
        if b not in NOM_BOUTIQUE or not isinstance(slots, dict):
            continue
        for s, r in slots.items():
            try:
                s = int(s)
            except ValueError:
                continue
            if not (0 <= s < 8) or not isinstance(r, dict):
                continue
            objet = r.get("objet") if r.get("objet") in choix_possibles(b) else None
            prix = r.get("prix")
            prix = max(0, min(999, int(prix))) if isinstance(prix, (int, float)) else None
            if objet == ORIGINE[b][s]:
                objet = None
            if objet or prix is not None:
                out.setdefault(b, {})[s] = {"objet": objet, "prix": prix}
    return out


def enregistrer(projet, donnees):
    propre = {"boutiques": {str(b): {str(s): r for s, r in slots.items() if r.get("objet") or r.get("prix") is not None}
                            for b, slots in donnees.items() if slots}}
    fichier_json(projet).write_text(json.dumps(propre, indent=2, ensure_ascii=False))
    return generer_script(projet)


def contenu(donnees, b, s):
    """-> (objet SI_xxx affiché, prix affiché, prix modifié ?)"""
    r = donnees.get(b, {}).get(s, {})
    objet = r.get("objet") or ORIGINE[b][s]
    prix = r.get("prix")
    return objet, (prix if prix is not None else PRIX_ORIGINE.get(objet, 0)), prix is not None


# ------------------------------------------------------------------ génération du C++
def generer_texte(donnees):
    from . import scripts
    if not donnees:
        return None
    out = [ENTETE_AUTO, scripts.ENTETE.format(titre="Boutiques (généré)").rstrip("\n"),
           '#include "overlays/actors/ovl_En_Ossan/z_en_ossan.h"', "",
           "// sShopkeeperStores est un tableau global de z_en_ossan.c : [boutique][étagère] = { objet SI_xxx, x, y, z }.",
           "struct ArticleBoutique {",
           "    s16 objet;",
           "    s16 x, y, z;",
           "};",
           'extern "C" ArticleBoutique sShopkeeperStores[][8];', ""]
    prix = []
    chg = []
    for b in sorted(donnees):
        for s in sorted(donnees[b]):
            r = donnees[b][s]
            if r.get("objet"):
                chg.append(f"    sShopkeeperStores[{b}][{s}].objet = {r['objet']}; // {NOM_BOUTIQUE[b]}, étagère {s} : "
                           f"{nom_si(r['objet'])}")
            if r.get("prix") is not None:
                obj = r.get("objet") or ORIGINE[b][s]
                prix.append((b, s, obj, int(r["prix"])))
    out += ["// Change ce que vend chaque boutique, une fois pour toutes au démarrage du jeu.",
            "static void Enregistrer() {"] + chg
    if prix:
        out += ["    GameInteractor::Instance->RegisterGameHookForID<GameInteractor::OnActorUpdate>"
                "(ACTOR_EN_OSSAN, PrixBoutique);"]
    out += ["}", ""]
    if prix:
        corps = ["// Prix : on réécrit EnGirlA.basePrice (prix payé ET affiché) de chaque article du vendeur.",
                 "static void PrixBoutique(void* acteur) {",
                 "    EnOssan* v = (EnOssan*)acteur;",
                 "    EnGirlA* a;"]
        for b, s, obj, p in prix:
            corps += [f"    a = v->shelfSlots[{s}];",
                      f"    if (v->actor.params == {b} && a != NULL && a->isInitialized && a->actor.params == {obj}) {{",
                      f"        a->basePrice = {p}; // {NOM_BOUTIQUE[b]}, étagère {s} : {nom_si(obj)}", "    }"]
        corps += ["}", ""]
        i = out.index("// Change ce que vend chaque boutique, une fois pour toutes au démarrage du jeu.")
        out[i:i] = corps
    out += ["static RegisterShipInitFunc init(Enregistrer);", ""]
    return "\n".join(out)


def generer_script(projet):
    f = fichier_script(projet)
    texte = generer_texte(charger(projet))
    if texte is None:
        if f.exists():
            f.unlink()
        return None
    f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists() or f.read_text() != texte:
        f.write_text(texte)
    return f


def script_deploye(projet):
    src = projet.conf.get("sources_soh")
    if not src:
        return None
    nom = re.sub(r"\W", "_", projet.conf["nom"])
    return Path(src).expanduser() / "soh/soh/Enhancements/sohmod" / nom / NOM_SCRIPT


def a_recompiler(projet):
    f = fichier_script(projet)
    if not f.exists():
        return False
    d = script_deploye(projet)
    return d is None or not d.exists() or d.read_bytes() != f.read_bytes()


def appliquer_au_mod(projet, archive, res, avert):
    generer_script(projet)
    if not charger(projet):
        return
    from . import donnees as d
    if not d.sources_ok(projet.conf.get("sources_soh")):
        avert.append("boutiques : elles ont besoin des sources de SoH (sources_soh dans sohmod.toml)")
    elif a_recompiler(projet):
        avert.append("boutiques : il faut recompiler (onglet Scripts)")
