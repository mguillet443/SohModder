"""Ennemis personnalisés : un ennemi du jeu avec ta vie, ta vitesse, ta taille, ta teinte et ton butin.

Réglages dans <mod>/ennemis.json (autre fichier que personnages.json, dont le format n'est pas touché) ; C++ généré dans
<mod>/scripts/ennemis_auto.cpp. Mécanismes (comme sohmod/personnages.py, vérifiés dans les sources de SoH) :
    taille / vie  -> hook OnActorInit (par ACTOR_xxx) : Actor.scale, Actor.colChkInfo.health, SetActorMaximumHealth
    vitesse       -> hook OnActorUpdate : déplacement XZ de l'image multiplié (Actor.prevPos / world.pos)
    teinte        -> Actor_SetColorFilter (z_actor.c) renouvelé à chaque image : colorFilterParams / colorFilterTimer,
                     lu par le dessin des ennemis qui gèrent le filtre (la plupart, pas tous)
    butin         -> hook OnEnemyDefeat (par ACTOR_xxx) : Item_DropCollectible (z_en_item00.c, ITEM00_xxx)
    lieu          -> comparaison avec gPlayState->sceneNum (SCENE_xxx) ; pour un lieu de « Mes lieux » (pas de SCENE_xxx),
                     SohMod_LieuActuel() (scripts/lieux_auto.cpp, voir lieux.generer_cpp)
    apparence     -> pas de C++ : onglet Textures (texture de l'ennemi), voir l'aide.
Dégâts infligés : pas de réglage générique (chaque ennemi a ses propres colliders et attaques) : non proposé.
Plusieurs ennemis peuvent viser le même type d'acteur avec des lieux différents ; le premier dont le lieu convient gagne.
"""
import json
import re
from pathlib import Path

NOM_SCRIPT = "ennemis_auto.cpp"
ENTETE_AUTO = """\
// ============================================================================
//  FICHIER GÉNÉRÉ PAR SOHMODDER (onglet « Ennemis ») : NE PAS MODIFIER À LA MAIN.
// ============================================================================
"""

ENNEMI = {"nom": "Mon ennemi", "acteur": "EN_TEST", "lieu": None, "pv": None, "vitesse": 1.0, "taille": 1.0,
          "teinte": None, "butin": None, "quantite": 1}
LIMITES = {"pv": (1, 255), "vitesse": (0.0, 5.0), "taille": (0.1, 5.0), "quantite": (1, 10)}

TEINTES = {"rouge": ("Rouge (en colère)", "0x4000"), "bleu": ("Bleu (glacé)", "0x0000"), "noir": ("Noir (maléfique)", "0xC000")}
BUTINS = {  # clé -> (nom, constante ITEM00_xxx)
    "rubis_vert": ("Rubis vert (1)", "ITEM00_RUPEE_GREEN"), "rubis_bleu": ("Rubis bleu (5)", "ITEM00_RUPEE_BLUE"),
    "rubis_rouge": ("Rubis rouge (20)", "ITEM00_RUPEE_RED"), "coeur": ("Cœur de vie", "ITEM00_HEART"),
    "bombes": ("Bombes", "ITEM00_BOMBS_A"), "fleches": ("Flèches", "ITEM00_ARROWS_SMALL"),
    "magie": ("Magie (petite)", "ITEM00_MAGIC_SMALL"), "graines": ("Graines", "ITEM00_SEEDS"),
}
LIEUX = {  # clé -> (nom, SCENE_xxx)
    "foret_kokiri": ("Forêt Kokiri", "SCENE_KOKIRI_FOREST"), "plaine": ("Plaine d'Hyrule", "SCENE_HYRULE_FIELD"),
    "marche": ("Marché (jour)", "SCENE_MARKET_DAY"), "kakariko": ("Village Cocorico", "SCENE_KAKARIKO_VILLAGE"),
    "cimetiere": ("Cimetière", "SCENE_GRAVEYARD"), "lac": ("Lac Hylia", "SCENE_LAKE_HYLIA"),
    "zora": ("Domaine Zora", "SCENE_ZORAS_DOMAIN"), "gerudo_vallee": ("Vallée Gerudo", "SCENE_GERUDO_VALLEY"),
    "bois_perdus": ("Bois Perdus", "SCENE_LOST_WOODS"), "forteresse": ("Forteresse Gerudo", "SCENE_GERUDOS_FORTRESS"),
    "desert": ("Désert Hanté", "SCENE_HAUNTED_WASTELAND"), "montagne": ("Mont du Péril", "SCENE_DEATH_MOUNTAIN_TRAIL"),
    "goron": ("Village Goron", "SCENE_GORON_CITY"), "ranch": ("Ranch Lon Lon", "SCENE_LON_LON_RANCH"),
    "mojo": ("Arbre Mojo (donjon)", "SCENE_DEKU_TREE"), "dodongo": ("Caverne Dodongo (donjon)", "SCENE_DODONGOS_CAVERN"),
    "temple_foret": ("Temple de la Forêt (donjon)", "SCENE_FOREST_TEMPLE"),
}


def fichier_json(projet):
    return Path(projet.dossier) / "ennemis.json"


def fichier_script(projet):
    return Path(projet.dossier) / "scripts" / NOM_SCRIPT


def normaliser(e):
    out = dict(ENNEMI)
    out.update({k: v for k, v in e.items() if k in ENNEMI})
    out["nom"] = str(out["nom"])[:40] or "Ennemi"
    if not re.fullmatch(r"[A-Z0-9_]+", str(out["acteur"])):
        out["acteur"] = "EN_TEST"
    # un lieu du jeu (clé de LIEUX) ou un de tes lieux de « Mes lieux » ("mod:<identifiant>")
    out["lieu"] = out["lieu"] if (out["lieu"] in LIEUX or re.fullmatch(r"mod:[A-Za-z0-9_]+", str(out["lieu"]))) else None
    out["teinte"] = out["teinte"] if out["teinte"] in TEINTES else None
    out["butin"] = out["butin"] if out["butin"] in BUTINS else None
    try:
        out["pv"] = max(1, min(255, int(out["pv"]))) if out["pv"] is not None else None
        out["vitesse"] = max(LIMITES["vitesse"][0], min(LIMITES["vitesse"][1], float(out["vitesse"])))
        out["taille"] = max(LIMITES["taille"][0], min(LIMITES["taille"][1], float(out["taille"])))
        out["quantite"] = max(1, min(10, int(out["quantite"])))
    except (TypeError, ValueError):
        return dict(ENNEMI, acteur=out["acteur"], nom=out["nom"])
    return out


def modifie(e):
    return (e["pv"] is not None or abs(e["vitesse"] - 1) > 1e-6 or abs(e["taille"] - 1) > 1e-6 or e["teinte"] is not None
            or e["butin"] is not None)


def charger(projet):
    """-> liste d'ennemis (dicts normalisés)"""
    try:
        d = json.loads(fichier_json(projet).read_text()) if fichier_json(projet).exists() else {}
    except (OSError, ValueError):
        d = {}
    return [normaliser(e) for e in (d.get("ennemis") or []) if isinstance(e, dict)]


def enregistrer(projet, liste):
    fichier_json(projet).write_text(json.dumps({"ennemis": [normaliser(e) for e in liste]}, indent=2, ensure_ascii=False))
    return generer_script(projet)


def _f(x):
    return f"{float(x):.4f}f"


def nom_lieu(cle, projet=None):
    """nom affiché d'un lieu (du jeu ou « mod:<slug> »)"""
    if cle in LIEUX:
        return LIEUX[cle][0]
    from . import lieux_communs
    return lieux_communs.nom_de_valeur(projet, cle)


def generer_texte(liste, projet=None):
    from . import lieux_communs, scripts
    liste = [e for e in liste if modifie(e)]
    if not liste:
        return None
    mod_existants = set()
    if projet is not None:
        from . import lieux
        mod_existants = set(lieux.charger_tous(projet))
    # un lieu de « Mes lieux » qui n'existe plus : l'ennemi n'est modifié nulle part (plutôt que partout)
    mod = sorted({e["lieu"] for e in liste if lieux_communs.est_mod(e["lieu"]) and lieux_communs.analyser(e["lieu"])[0] in mod_existants})
    out = [ENTETE_AUTO, scripts.ENTETE.format(titre="Ennemis personnalisés (généré)").rstrip("\n"),
           '#include "soh/ObjectExtension/ActorMaximumHealth.h"', "#include <cmath>", "#include <cstring>", "",
           "// Vrai si cet ennemi doit être modifié ici (le lieu est facultatif).",
           "static bool Ici(int scene) {",
           "    return scene < 0 || (gPlayState != NULL && gPlayState->sceneNum == scene);",
           "}", ""]
    if mod:   # tes lieux : pas de SCENE_xxx, on compare l'identifiant donné par scripts/lieux_auto.cpp
        out += ['extern "C" const char* SohMod_LieuActuel();', "static bool IciMod(const char* lieu) {",
                "    return gPlayState != NULL && strcmp(SohMod_LieuActuel(), lieu) == 0;", "}", ""]
    par_acteur = {}
    for i, e in enumerate(liste):
        par_acteur.setdefault(e["acteur"], []).append((i, e))
    reg = []
    for acteur, es in sorted(par_acteur.items()):
        ident = f"ACTOR_{acteur}"
        out.append(f"// ---------------------------------------------------------------- {acteur}")
        init, maj, mort = [], [], []
        for i, e in es:
            if lieux_communs.est_mod(e["lieu"]):
                sl = lieux_communs.analyser(e["lieu"])[0]
                cond = f'IciMod("{sl}")' if sl in mod_existants else "false"
            else:
                cond = f"Ici({LIEUX[e['lieu']][1]})" if e["lieu"] else "true"
            titre = f"// {e['nom']}" + (f" (seulement : {nom_lieu(e['lieu'], projet)})" if e["lieu"] else "")
            if e["taille"] != 1.0 or e["pv"] is not None or e["teinte"]:
                init += [f"    {titre}", f"    if ({cond}) {{"]
                if e["taille"] != 1.0:
                    init += [f"        a->scale.x *= {_f(e['taille'])};", f"        a->scale.y *= {_f(e['taille'])};",
                             f"        a->scale.z *= {_f(e['taille'])};"]
                if e["pv"] is not None:
                    init += [f"        a->colChkInfo.health = {e['pv']};", f"        SetActorMaximumHealth(a, {e['pv']});"]
                init += ["        return;", "    }"]
            if abs(e["vitesse"] - 1) > 1e-6 or e["teinte"]:
                maj += [f"    {titre}", f"    if ({cond}) {{"]
                if abs(e["vitesse"] - 1) > 1e-6:
                    maj += [f"        a->world.pos.x += (a->world.pos.x - a->prevPos.x) * ({_f(e['vitesse'])} - 1.0f);",
                            f"        a->world.pos.z += (a->world.pos.z - a->prevPos.z) * ({_f(e['vitesse'])} - 1.0f);"]
                if e["teinte"]:
                    maj += [f"        if (a->colorFilterTimer < 2) {{ // teinte {TEINTES[e['teinte']][0]}, renouvelée",
                            f"            Actor_SetColorFilter(a, {TEINTES[e['teinte']][1]}, 120, 0, 40);", "        }"]
                maj += ["        return;", "    }"]
            if e["butin"]:
                mort += [f"    {titre}", f"    if ({cond}) {{",
                         f"        for (int k = 0; k < {e['quantite']}; k++) {{",
                         f"            Item_DropCollectible(gPlayState, &a->world.pos, {BUTINS[e['butin']][1]});", "        }",
                         "        return;", "    }"]
        for nom, hook, corps, arg in (("Init", "OnActorInit", init, ""), ("Maj", "OnActorUpdate", maj, ""),
                                      ("Mort", "OnEnemyDefeat", mort, "")):
            if not corps:
                continue
            fn = f"Ennemi_{acteur}_{nom}"
            out += [f"static void {fn}(void* acteur) {{", "    Actor* a = (Actor*)acteur;"]
            if hook == "OnEnemyDefeat":
                out += ["    if (gPlayState == NULL) {", "        return;", "    }"]
            out += corps + ["}", ""]
            reg.append(f"    GameInteractor::Instance->RegisterGameHookForID<GameInteractor::{hook}>({ident}, {fn});")
    out += ["static void Enregistrer() {"] + reg + ["}", "static RegisterShipInitFunc init(Enregistrer);", ""]
    return "\n".join(out)


def generer_script(projet):
    f = fichier_script(projet)
    texte = generer_texte(charger(projet), projet)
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
    if not any(modifie(e) for e in charger(projet)):
        return
    from . import donnees as d
    if not d.sources_ok(projet.conf.get("sources_soh")):
        avert.append("ennemis : ils ont besoin des sources de SoH (sources_soh dans sohmod.toml)")
    elif a_recompiler(projet):
        avert.append("ennemis : il faut recompiler (onglet Scripts)")
