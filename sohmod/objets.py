"""Objets : changer un objet du jeu (nom/description, icône, modèle 3D) et créer des « variantes » de comportement.

Les réglages sont dans <mod>/objets.json. Le C++ est généré dans <mod>/scripts/objets_auto.cpp (ne pas modifier).

Mécanismes vérifiés dans les sources de SoH :
  texte du message d'obtention  -> le message `textId` de la table getItemTable (soh/soh/OTRGlobals.cpp, VanillaItemTable_Init),
                                   remplacé dans la ressource texte du mod (aucun C++, aucune compilation)
  icône du menu                 -> textures textures/icon_item_static/gItemIcon*Tex (Projet.importer_image)
  modèle 3D tenu / obtenu       -> objet OBJECT_GI_* de la même table (onglet « Modèles 3D »)
  comportements (C++) :
    reception     : hook OnItemReceive (GameInteractor), GetItemEntry.itemId == ITEM_xxx
    arme_degats   : hook ShouldActorUpdate (avant l'update de chaque ennemi) : Actor.colChkInfo.damage multiplié
                    quand Link frappe (Player.meleeWeaponState) avec l'arme Player.heldItemAction
    arme_butin    : hook OnEnemyDefeat + Player.heldItemAction
    boomerang     : hook OnActorUpdate sur ACTOR_EN_BOOM, EnBoom.collider.base.atFlags & AT_HIT (cible : ->at)
    bombe         : hook OnActorUpdate sur ACTOR_EN_BOM (explosion, params == BOMB_EXPLOSION), même principe
"""
import json
import re
from pathlib import Path

NOM_SCRIPT = "objets_auto.cpp"
ENTETE_AUTO = """\
// ============================================================================
//  FICHIER GÉNÉRÉ PAR SOHMODDER (onglet « Objets ») : NE PAS MODIFIER À LA MAIN.
//  Il est réécrit à chaque enregistrement. Pour changer un réglage, utilise l'onglet.
// ============================================================================
"""

# (clé, nom français, ITEM_xxx, textId du message d'obtention, texture d'icône ou None, objet 3D)
OBJETS = [
    ("bombe", "Bombes", "ITEM_BOMBS_5", 0x32, "gItemIconBombTex", "OBJECT_GI_BOMB_1"),
    ("bombchu", "Missiles (Bombchus)", "ITEM_BOMBCHU", 0x33, "gItemIconBombchuTex", "OBJECT_GI_BOMB_2"),
    ("arc", "Arc des fées", "ITEM_BOW", 0x31, "gItemIconBowTex", "OBJECT_GI_BOW"),
    ("lance_pierre", "Lance-pierre", "ITEM_SLINGSHOT", 0x30, None, "OBJECT_GI_PACHINKO"),
    ("boomerang", "Boomerang", "ITEM_BOOMERANG", 0x35, "gItemIconBoomerangTex", "OBJECT_GI_BOOMERANG"),
    ("noix", "Noix Mojo", "ITEM_NUTS_5", 0x34, "gItemIconDekuNutTex", "OBJECT_GI_NUTS"),
    ("baton", "Bâton Mojo", "ITEM_STICK", 0x37, "gItemIconDekuStickTex", "OBJECT_GI_STICK"),
    ("epee_kokiri", "Épée Kokiri", "ITEM_SWORD_KOKIRI", 0xA4, None, "OBJECT_GI_SWORD_1"),
    ("epee_geante", "Épée de Biggoron", "ITEM_SWORD_BGS", 0x4B, None, "OBJECT_GI_LONGSWORD"),
    ("coeur", "Cœur de vie", "ITEM_HEART", 0x55, None, "OBJECT_GI_HEART"),
    ("rubis_vert", "Rubis vert", "ITEM_RUPEE_GREEN", 0x6F, None, "OBJECT_GI_RUPY"),
    ("rubis_bleu", "Rubis bleu", "ITEM_RUPEE_BLUE", 0xCC, None, "OBJECT_GI_RUPY"),
    ("rubis_rouge", "Rubis rouge", "ITEM_RUPEE_RED", 0xF0, None, "OBJECT_GI_RUPY"),
    ("grappin", "Grappin", "ITEM_HOOKSHOT", 0x36, "gItemIconHookshotTex", "OBJECT_GI_HOOKSHOT"),
    ("marteau", "Masse des Gorons", "ITEM_HAMMER", 0x38, "gItemIconHammerTex", "OBJECT_GI_HAMMER"),
    ("ocarina", "Ocarina des fées", "ITEM_OCARINA_FAIRY", 0x4A, "gItemIconOcarinaFairyTex", "OBJECT_GI_OCARINA_0"),
    ("monocle", "Monocle de Vérité", "ITEM_LENS", 0x39, "gItemIconLensOfTruthTex", "OBJECT_GI_GLASSES"),
    ("bouclier_mojo", "Bouclier Mojo", "ITEM_SHIELD_DEKU", 0x4C, None, "OBJECT_GI_SHIELD_1"),
    ("bouclier_hylien", "Bouclier Hylien", "ITEM_SHIELD_HYLIAN", 0x4D, None, "OBJECT_GI_SHIELD_2"),
    ("tunique_goron", "Tunique Goron", "ITEM_TUNIC_GORON", 0x50, None, "OBJECT_GI_CLOTHES"),
    ("tunique_zora", "Tunique Zora", "ITEM_TUNIC_ZORA", 0x51, None, "OBJECT_GI_CLOTHES"),
    ("potion_rouge", "Potion rouge", "ITEM_POTION_RED", 0x43, "gItemIconBottlePotionRedTex", "OBJECT_GI_LIQUID"),
    ("potion_verte", "Potion verte", "ITEM_POTION_GREEN", 0x44, "gItemIconBottlePotionGreenTex", "OBJECT_GI_LIQUID"),
    ("potion_bleue", "Potion bleue", "ITEM_POTION_BLUE", 0x45, "gItemIconBottlePotionBlueTex", "OBJECT_GI_LIQUID"),
    ("lait", "Lait de Lon Lon", "ITEM_MILK_BOTTLE", 0x98, "gItemIconBottleMilkFullTex", "OBJECT_GI_MILK"),
    ("bouteille", "Bouteille vide", "ITEM_BOTTLE", 0x42, "gItemIconBottleEmptyTex", "OBJECT_GI_BOTTLE"),
    ("poisson", "Poisson", "ITEM_FISH", 0x47, "gItemIconBottleFishTex", "OBJECT_GI_FISH"),
    ("masque_keaton", "Masque de Keaton", "ITEM_MASK_KEATON", 0x12, "gItemIconMaskKeatonTex", "OBJECT_GI_KI_TAN_MASK"),
]
PAR_CLE = {o[0]: o for o in OBJETS}
PAR_ITEM = {o[2]: o for o in OBJETS}

ARMES = {  # clé -> (nom, PLAYER_IA_xxx)
    "epee_kokiri": ("Épée Kokiri", "PLAYER_IA_SWORD_KOKIRI"),
    "epee_maitresse": ("Épée de Légende", "PLAYER_IA_SWORD_MASTER"),
    "epee_geante": ("Épée de Biggoron", "PLAYER_IA_SWORD_BIGGORON"),
    "marteau": ("Masse des Gorons", "PLAYER_IA_HAMMER"),
    "baton": ("Bâton Mojo", "PLAYER_IA_DEKU_STICK"),
}

# effet -> (nom, code C++ avec {n}, unité)
EFFETS = {
    "rubis": ("Rubis", "Rupees_ChangeBy({n});", "rubis"),
    "coeurs": ("Cœurs de vie", "if (gPlayState != NULL) { Health_ChangeBy(gPlayState, {n} * 0x10); }", "cœur(s)"),
    "magie": ("Magie", "if (gSaveContext.magicLevel > 0) { gSaveContext.magic = (s8)MIN(gSaveContext.magicCapacity, "
              "gSaveContext.magic + {n}); }", "points de magie"),
    "bombes": ("Bombes", "Inventory_ChangeAmmo(ITEM_BOMB, {n});", "bombe(s)"),
    "fleches": ("Flèches", "Inventory_ChangeAmmo(ITEM_BOW, {n});", "flèche(s)"),
    "graines": ("Graines du lance-pierre", "Inventory_ChangeAmmo(ITEM_SLINGSHOT, {n});", "graine(s)"),
}

# modèle de comportement -> (titre, description, paramètres [(nom, type, défaut)])
MODELES = {
    "reception": ("Quand je reçois cet objet…",
                  "À chaque fois que Link obtient l'objet choisi (coffre, cadeau, boutique, ramassage), il gagne en plus l'effet.",
                  ["objet", "effet", "quantite"]),
    "arme_degats": ("Cette arme fait plus de dégâts",
                    "Quand Link frappe avec l'arme choisie, les dégâts reçus par les ennemis sont multipliés.",
                    ["arme", "multiplicateur"]),
    "arme_butin": ("Cette arme rapporte quelque chose",
                   "Chaque ennemi vaincu pendant que Link tient l'arme choisie donne l'effet.",
                   ["arme", "effet", "quantite"]),
    "boomerang": ("Le boomerang rapporte quelque chose",
                  "Chaque fois que le boomerang touche un ennemi, Link gagne l'effet.",
                  ["effet", "quantite"]),
    "bombe": ("Les bombes rapportent quelque chose",
              "Chaque fois qu'une explosion de bombe touche un ennemi, Link gagne l'effet.",
              ["effet", "quantite"]),
}
DEFAUTS = {"objet": "bombe", "effet": "coeurs", "quantite": 1, "arme": "epee_kokiri", "multiplicateur": 2}
LIMITES = {"quantite": (1, 99), "multiplicateur": (2, 10)}


# ------------------------------------------------------------------ lecture / écriture
def fichier_json(projet):
    return Path(projet.dossier) / "objets.json"


def fichier_script(projet):
    return Path(projet.dossier) / "scripts" / NOM_SCRIPT


def charger(projet):
    """-> {"textes": {clé: {"nom", "texte"}}, "comportements": [ {modele, ...} ]}"""
    try:
        d = json.loads(fichier_json(projet).read_text()) if fichier_json(projet).exists() else {}
    except (OSError, ValueError):
        d = {}
    textes = {k: v for k, v in (d.get("textes") or {}).items() if k in PAR_CLE and isinstance(v, dict)}
    comps = [c for c in (d.get("comportements") or []) if isinstance(c, dict) and c.get("modele") in MODELES]
    return {"textes": textes, "comportements": [normaliser(c) for c in comps]}


def normaliser(c):
    out = {"modele": c["modele"]}
    for p in MODELES[c["modele"]][2]:
        v = c.get(p, DEFAUTS[p])
        if p in LIMITES:
            try:
                v = max(LIMITES[p][0], min(LIMITES[p][1], int(v)))
            except (TypeError, ValueError):
                v = DEFAUTS[p]
        elif p == "objet" and v not in PAR_CLE:
            v = DEFAUTS[p]
        elif p == "arme" and v not in ARMES:
            v = DEFAUTS[p]
        elif p == "effet" and v not in EFFETS:
            v = DEFAUTS[p]
        out[p] = v
    return out


def enregistrer(projet, donnees):
    propre = {"textes": {k: v for k, v in donnees["textes"].items() if (v.get("texte") or "").strip()},
              "comportements": donnees["comportements"]}
    fichier_json(projet).write_text(json.dumps(propre, indent=2, ensure_ascii=False))
    return generer_script(projet)


def resume(c):
    """Phrase française décrivant un comportement."""
    m = c["modele"]
    q = c.get("quantite", 1)
    eff = EFFETS.get(c.get("effet"), ("", "", ""))
    gain = f"+{q} {eff[2]}" if eff[0] else ""
    if m == "reception":
        return f"Quand je reçois « {PAR_CLE[c['objet']][1]} » : {gain}"
    if m == "arme_degats":
        return f"{ARMES[c['arme']][0]} : dégâts ×{c['multiplicateur']}"
    if m == "arme_butin":
        return f"Ennemi vaincu avec {ARMES[c['arme']][0]} : {gain}"
    if m == "boomerang":
        return f"Le boomerang touche un ennemi : {gain}"
    return f"Une bombe touche un ennemi : {gain}"


# ------------------------------------------------------------------ génération du C++
def _effet(c, indent="    "):
    return indent + EFFETS[c["effet"]][1].replace("{n}", str(int(c["quantite"])))


def generer_texte(donnees):
    from . import scripts
    comps = donnees["comportements"]
    if not comps:
        return None
    out = [ENTETE_AUTO, scripts.ENTETE.format(titre="Variantes d'objets (généré)").rstrip("\n"),
           '#include "overlays/actors/ovl_En_Boom/z_en_boom.h"',
           '#include "overlays/actors/ovl_En_Bom/z_en_bom.h"', "#include <unordered_map>", ""]
    reg = []
    types = [c["modele"] for c in comps]
    if "reception" in types:
        out += ["// ---------------------------------------------------------------- objets reçus",
                "// OnItemReceive : appelé à chaque objet obtenu. itemEntry.itemId vaut ITEM_xxx.",
                "static void Reception(GetItemEntry itemEntry) {"]
        for c in comps:
            if c["modele"] == "reception":
                o = PAR_CLE[c["objet"]]
                out += [f"    if (itemEntry.itemId == {o[2]}) {{ // {o[1]}", _effet(c, "        "), "    }"]
        out += ["}", ""]
        reg.append("    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnItemReceive>(Reception);")
    if "arme_degats" in types:
        out += ["// ---------------------------------------------------------------- armes plus fortes",
                "// ShouldActorUpdate est appelé juste AVANT la mise à jour de chaque acteur : à ce moment,",
                "// colChkInfo.damage contient les dégâts que l'acteur vient de recevoir (voir CollisionCheck_ApplyDamage).",
                "static void ArmesDegats(void* acteur, bool* resultat) {",
                "    Actor* a = (Actor*)acteur;",
                "    if (gPlayState == NULL || a->category != ACTORCAT_ENEMY || a->colChkInfo.damage == 0) {",
                "        return;",
                "    }",
                "    static std::unordered_map<Actor*, u32> dejaFait; // un seul calcul par image et par ennemi",
                "    u32 image = gPlayState->gameplayFrames;",
                "    if (dejaFait[a] == image + 1) {",
                "        return;",
                "    }",
                "    dejaFait[a] = image + 1;",
                "    Player* link = GET_PLAYER(gPlayState);",
                "    if (link == NULL || link->meleeWeaponState == 0) {",
                "        return; // Link n'est pas en train de frapper",
                "    }"]
        for c in comps:
            if c["modele"] == "arme_degats":
                n = ARMES[c["arme"]]
                out += [f"    if (link->heldItemAction == {n[1]}) {{ // {n[0]}",
                        f"        int degats = a->colChkInfo.damage * {int(c['multiplicateur'])};",
                        "        a->colChkInfo.damage = degats > 255 ? 255 : degats;", "    }"]
        out += ["}", ""]
        reg.append("    GameInteractor::Instance->RegisterGameHook<GameInteractor::ShouldActorUpdate>(ArmesDegats);")
    if "arme_butin" in types:
        out += ["// ---------------------------------------------------------------- butin selon l'arme",
                "static void ArmesButin(void* acteur) {",
                "    if (gPlayState == NULL) {",
                "        return;",
                "    }",
                "    Player* link = GET_PLAYER(gPlayState);"]
        for c in comps:
            if c["modele"] == "arme_butin":
                n = ARMES[c["arme"]]
                out += [f"    if (link != NULL && link->heldItemAction == {n[1]}) {{ // {n[0]}", _effet(c, "        "), "    }"]
        out += ["}", ""]
        reg.append("    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnEnemyDefeat>(ArmesButin);")
    for modele, ident, st, cast, col in (("boomerang", "ACTOR_EN_BOOM", "Boomerang", "EnBoom", "collider.base"),
                                         ("bombe", "ACTOR_EN_BOM", "Bombe", "EnBom", "explosionCollider.base")):
        if modele not in types:
            continue
        cs = [c for c in comps if c["modele"] == modele]
        quand = ("// Le boomerang : son collider d'attaque (AT) touche quelque chose -> flag AT_HIT, cible dans ->at."
                 if modele == "boomerang" else
                 "// Une bombe qui explose (params == BOMB_EXPLOSION) : son collider d'explosion touche -> AT_HIT.")
        out += [f"// ---------------------------------------------------------------- {st.lower()}", quand,
                f"static void {st}_Maj(void* acteur) {{",
                f"    {cast}* e = ({cast}*)acteur;"]
        if modele == "bombe":
            out += ["    if (e->actor.params != BOMB_EXPLOSION) {", "        return;", "    }"]
        out += [f"    static {cast}* dernier = nullptr; // un seul gain par lancer / explosion",
                "    static u32 derniereImage = 0;",
                f"    bool touche = (e->{col}.atFlags & AT_HIT) && e->{col}.at != NULL &&",
                f"                  e->{col}.at->category == ACTORCAT_ENEMY;",
                "    u32 image = gPlayState != NULL ? gPlayState->gameplayFrames : 0;",
                "    if (touche && (dernier != e || image - derniereImage > 60)) {",
                "        dernier = e;",
                "        derniereImage = image;"]
        out += [_effet(c, "        ") for c in cs]
        out += ["    }", "}", ""]
        reg.append(f"    GameInteractor::Instance->RegisterGameHookForID<GameInteractor::OnActorUpdate>"
                   f"({ident}, {st}_Maj);")
    out += ["static void Enregistrer() {"] + reg + ["}", "static RegisterShipInitFunc init(Enregistrer);", ""]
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


# ------------------------------------------------------------------ intégration au mod
def appliquer_au_mod(projet, archive, res, avert):
    """Textes d'objets -> ressource texte (pas de compilation) ; comportements -> script C++ (compilation)."""
    from . import textes
    from .projet import LANGUES
    donnees = charger(projet)
    chemin = f"text/{LANGUES['fra']}/{LANGUES['fra']}"
    if donnees["textes"]:
        base = res.get(chemin) or archive.lire(chemin)
        msgs = textes.lire_ressource(base)
        n = 0
        for cle, v in donnees["textes"].items():
            texte = (v.get("texte") or "").strip()
            if not texte:
                continue
            ident = PAR_CLE[cle][3]
            for i, m in enumerate(msgs):
                if m[0] == ident:
                    try:
                        msgs[i] = (m[0], m[1], m[2], textes.encoder_message(texte, ident))
                        n += 1
                    except textes.ErreurTexte as e:
                        avert.append(f"objet {PAR_CLE[cle][1]} : {e}")
        res[chemin] = textes.ecrire_ressource(msgs)
        avert.append(f"objets : {n} message(s) d'obtention modifié(s)")
    generer_script(projet)
    if donnees["comportements"]:
        from . import donnees as d
        if not d.sources_ok(projet.conf.get("sources_soh")):
            avert.append("variantes d'objets : elles ont besoin des sources de SoH (sources_soh dans sohmod.toml)")
        elif a_recompiler(projet):
            avert.append("variantes d'objets : il faut recompiler (onglet Scripts)")
