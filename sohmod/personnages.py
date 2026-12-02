"""Personnages : régler la taille, la vitesse, la vie... des ennemis et des PNJ, et quelques réglages de Link.

Les réglages sont dans <mod>/personnages.json. À chaque enregistrement, on génère le script C++
<mod>/scripts/personnages_auto.cpp (à ne pas modifier à la main) qui est compilé dans SoH comme les autres scripts.
Cette partie a donc besoin des sources de SoH ; le reste du mod n'en a pas besoin.

Ce qui est réglable (tout a été vérifié dans les sources de SoH) :
  par type d'acteur (Actor, z64actor.h) :
    taille    -> Actor.scale (multipliée juste après l'init de l'acteur, hook OnActorInit)
    vitesse   -> déplacement XZ de l'image multiplié (Actor.prevPos / Actor.world.pos, hook OnActorUpdate)
    vie       -> Actor.colChkInfo.health + SetActorMaximumHealth (hook OnActorInit)
    invisible -> Actor.draw = NULL (hooks OnActorInit et OnActorUpdate)
    désactivé -> l'acteur n'est jamais créé (hook ShouldActorInit, résultat = false)
  pour Link :
    vitesse de course -> comportement VB_PLAYER_MODIFY_RUN_SPEED (comme le cheat « Speed Modifier »)
    hauteur de saut   -> Actor.velocity.y multipliée au début du saut (hook OnPlayerUpdate)
    cœurs minimum     -> gSaveContext.healthCapacity (hook OnLoadGame)
    dégâts reçus ×N   -> Health_ChangeBy supplémentaire (hook OnPlayerHealthChange)
"""
import hashlib
import json
import re
from pathlib import Path

NOM_SCRIPT = "personnages_auto.cpp"
ENTETE_AUTO = """\
// ============================================================================
//  FICHIER GÉNÉRÉ PAR SOHMODDER (onglet « Personnages ») : NE PAS MODIFIER À LA MAIN.
//  Il est réécrit à chaque enregistrement. Pour changer un réglage, utilise l'onglet.
// ============================================================================
"""

REGLAGE_ACTEUR = {"taille": 1.0, "vitesse": 1.0, "pv": None, "invisible": False, "desactive": False}
REGLAGE_LINK = {"course": 1.0, "saut": 1.0, "coeurs": None, "degats": 1}

# Limites des curseurs (reprises par l'interface)
LIMITES = {"taille": (0.1, 5.0), "vitesse": (0.0, 5.0), "pv": (1, 255), "course": (0.5, 3.0), "saut": (0.5, 3.0),
           "coeurs": (3, 20), "degats": (1, 10)}

# Noms français en plus de scenes.NOMS_FR (ennemis courants), clé = nom sans « ACTOR_ »
NOMS_PLUS = {
    "EN_RR": "Like Like", "EN_WALLMAS": "Wallmaster", "EN_FLOORMAS": "Floormaster", "EN_AM": "Armos",
    "EN_DODONGO": "Dodongo", "EN_DODOJR": "Bébé Dodongo", "EN_POH": "Poe", "EN_BILI": "Biri (méduse)",
    "EN_TP": "Électrospectre (queue)", "EN_WF": "Wolfos", "EN_BUBBLE": "Bulle", "EN_CROW": "Guay (corbeau)",
    "EN_ANUBICE": "Anubis", "EN_SKJ": "Skull Kid",
}

# Ennemis courants, affichés en premier dans la liste
COURANTS = ["EN_TEST", "EN_SW", "EN_ST", "EN_DEKUBABA", "EN_OKUTA", "EN_FIREFLY", "EN_RR", "EN_TITE", "EN_NIW",
            "EN_ZF", "EN_DEKUNUTS", "EN_RD", "EN_POH", "EN_WALLMAS", "EN_FLOORMAS", "EN_AM", "EN_DODONGO",
            "EN_DODOJR", "EN_WF", "EN_CROW", "EN_BILI", "EN_BUBBLE", "EN_SKB", "EN_COW", "EN_DOG"]


# ------------------------------------------------------------------ lecture / écriture
def fichier_json(projet):
    return Path(projet.dossier) / "personnages.json"


def fichier_script(projet):
    return Path(projet.dossier) / "scripts" / NOM_SCRIPT


def charger(projet):
    """-> {"acteurs": {NOM: réglages}, "link": réglages}. Toujours complet."""
    f = fichier_json(projet)
    try:
        d = json.loads(f.read_text()) if f.exists() else {}
    except (OSError, ValueError):
        d = {}
    acteurs = {}
    for nom, r in (d.get("acteurs") or {}).items():
        if re.fullmatch(r"[A-Z0-9_]+", str(nom)) and isinstance(r, dict):
            acteurs[nom] = {**REGLAGE_ACTEUR, **{k: v for k, v in r.items() if k in REGLAGE_ACTEUR}}
    link = {**REGLAGE_LINK, **{k: v for k, v in (d.get("link") or {}).items() if k in REGLAGE_LINK}}
    return {"acteurs": acteurs, "link": link}


def charger_vide():
    return {"acteurs": {}, "link": dict(REGLAGE_LINK)}


def enregistrer(projet, donnees):
    """Écrit personnages.json (sans les réglages qui ne changent rien) puis régénère le script."""
    propre = {"acteurs": {n: r for n, r in donnees["acteurs"].items() if acteur_modifie(r)},
              "link": donnees["link"]}
    fichier_json(projet).write_text(json.dumps(propre, indent=2, ensure_ascii=False))
    return generer_script(projet)


def acteur_modifie(r):
    return (abs(r["taille"] - 1.0) > 1e-6 or abs(r["vitesse"] - 1.0) > 1e-6 or r["pv"] is not None
            or bool(r["invisible"]) or bool(r["desactive"]))


def link_modifie(l):
    return (abs(l["course"] - 1.0) > 1e-6 or abs(l["saut"] - 1.0) > 1e-6 or l["coeurs"] is not None
            or int(l["degats"]) > 1)


def nom_francais(nom):
    from . import scenes
    return NOMS_PLUS.get(nom) or scenes.NOMS_FR.get(nom)


# ------------------------------------------------------------------ génération du C++
def _f(x):
    return f"{float(x):.4f}f"


def _bloc_acteur(i, nom, r):
    """Code C++ commenté pour un type d'acteur. -> (fonctions, lignes d'enregistrement)"""
    fr = nom_francais(nom) or nom
    ident = f"ACTOR_{nom}"
    fonc, reg = [], []
    fonc.append(f"// ---------------------------------------------------------------- {fr} ({ident})")
    if r["desactive"]:
        fonc.append(f"// Désactivé : cet acteur n'est jamais créé dans le jeu.")
        fonc.append(f"static void Perso{i}_Creer(void* acteur, bool* resultat) {{")
        fonc.append("    *resultat = false; // false = on ne crée pas l'acteur")
        fonc.append("}")
        reg.append(f"    GameInteractor::Instance->RegisterGameHookForID<GameInteractor::ShouldActorInit>"
                   f"({ident}, Perso{i}_Creer);")
        return fonc, reg
    corps_init = []
    if abs(r["taille"] - 1.0) > 1e-6:
        corps_init += [f"    // Taille ×{r['taille']:g} (on multiplie la taille de l'acteur sur les 3 axes)",
                       f"    a->scale.x *= {_f(r['taille'])};",
                       f"    a->scale.y *= {_f(r['taille'])};",
                       f"    a->scale.z *= {_f(r['taille'])};"]
    if r["pv"] is not None:
        corps_init += [f"    // Points de vie : {int(r['pv'])} (un coup d'épée enlève 1 à 4 points selon l'arme)",
                       f"    a->colChkInfo.health = {int(r['pv'])};",
                       f"    SetActorMaximumHealth(a, {int(r['pv'])}); // pour la barre de vie de SoH"]
    if r["invisible"]:
        corps_init += ["    // Invisible : sans fonction de dessin, l'acteur n'est plus affiché (mais il est toujours là !)",
                       "    a->draw = NULL;"]
    if corps_init:
        fonc.append(f"static void Perso{i}_Init(void* acteur) {{")
        fonc.append("    Actor* a = (Actor*)acteur;")
        fonc += corps_init
        fonc.append("}")
        reg.append(f"    GameInteractor::Instance->RegisterGameHookForID<GameInteractor::OnActorInit>"
                   f"({ident}, Perso{i}_Init);")
    corps_maj = []
    if abs(r["vitesse"] - 1.0) > 1e-6:
        v = r["vitesse"]
        corps_maj += [f"    // Vitesse ×{v:g} : on multiplie le déplacement que l'acteur vient de faire (sur le sol, XZ)",
                      f"    a->world.pos.x += (a->world.pos.x - a->prevPos.x) * ({_f(v)} - 1.0f);",
                      f"    a->world.pos.z += (a->world.pos.z - a->prevPos.z) * ({_f(v)} - 1.0f);"]
    if r["invisible"]:
        corps_maj += ["    a->draw = NULL; // certains acteurs remettent leur dessin tout seuls : on le retire encore"]
    if corps_maj:
        fonc.append(f"static void Perso{i}_Maj(void* acteur) {{")
        fonc.append("    Actor* a = (Actor*)acteur;")
        fonc += corps_maj
        fonc.append("}")
        reg.append(f"    GameInteractor::Instance->RegisterGameHookForID<GameInteractor::OnActorUpdate>"
                   f"({ident}, Perso{i}_Maj);")
    return fonc, reg


def generer_texte(donnees):
    """Code C++ complet pour ces réglages, ou None si rien n'est modifié."""
    from . import scripts
    acteurs = {n: r for n, r in donnees["acteurs"].items() if acteur_modifie(r)}
    link = donnees["link"]
    if not acteurs and not link_modifie(link):
        return None
    out = [ENTETE_AUTO, scripts.ENTETE.format(titre="Réglages des personnages (généré)").rstrip("\n"),
           '#include "soh/ObjectExtension/ActorMaximumHealth.h"',
           "#include <cmath>", ""]
    reg = []
    for i, nom in enumerate(sorted(acteurs)):
        f, r = _bloc_acteur(i, nom, acteurs[nom])
        out += f + [""]
        reg += r
    if link_modifie(link):
        out.append("// ---------------------------------------------------------------- Link")
        if abs(link["course"] - 1.0) > 1e-6:
            out += [f"// Vitesse de course ×{link['course']:g} : même principe que le cheat « Speed Modifier » de SoH.",
                    "extern \"C\" void func_8083DF68(Player* player, f32 arg1, s16 arg2);",
                    "extern \"C\" void func_8083DDC8(Player* player, PlayState* play);", ""]
            reg += ["    // Vitesse de course de Link",
                    "    REGISTER_VB_SHOULD(VB_PLAYER_MODIFY_RUN_SPEED, {",
                    "        if (!*should) {",
                    "            return; // un autre réglage (cheat Speed Modifier) s'en occupe déjà",
                    "        }",
                    "        Player* link = va_arg(args, Player*);",
                    "        f32* vitesseVoulue = va_arg(args, f32*);",
                    "        s16* direction = va_arg(args, s16*);",
                    f"        *vitesseVoulue *= {_f(link['course'])};",
                    "        func_8083DF68(link, *vitesseVoulue, *direction);",
                    "        func_8083DDC8(link, gPlayState);",
                    "        *should = false; // on a fait le travail à la place du jeu",
                    "    });"]
        if abs(link["saut"] - 1.0) > 1e-6:
            out += [f"// Hauteur de saut ×{link['saut']:g} : au début de chaque saut, on multiplie la vitesse vers le haut",
                    "// (la hauteur varie comme le carré de cette vitesse, d'où la racine carrée).",
                    "static void Link_Saut() {",
                    "    static bool etaitEnSaut = false;",
                    "    if (gPlayState == NULL) {",
                    "        return;",
                    "    }",
                    "    Player* link = GET_PLAYER(gPlayState);",
                    "    if (link == NULL) {",
                    "        return;",
                    "    }",
                    "    bool enSaut = (link->stateFlags1 & PLAYER_STATE1_JUMPING) != 0;",
                    "    if (enSaut && !etaitEnSaut && link->actor.velocity.y > 0.0f) {",
                    f"        link->actor.velocity.y *= sqrtf({_f(link['saut'])});",
                    "    }",
                    "    etaitEnSaut = enSaut;",
                    "}", ""]
            reg += ["    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnPlayerUpdate>(Link_Saut);"]
        if link["coeurs"] is not None:
            n = int(link["coeurs"])
            out += [f"// Cœurs : Link a au moins {n} cœurs quand on charge une partie (16 = un cœur).",
                    "// S'il en a déjà plus, on ne touche à rien.",
                    "static void Link_Coeurs(int32_t numeroPartie) {",
                    f"    if (gSaveContext.healthCapacity < {n} * 16) {{",
                    f"        gSaveContext.healthCapacity = {n} * 16;",
                    "        gSaveContext.health = gSaveContext.healthCapacity; // et il est en pleine forme",
                    "    }",
                    "}", ""]
            reg += ["    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnLoadGame>(Link_Coeurs);"]
        if int(link["degats"]) > 1:
            n = int(link["degats"])
            out += [f"// Dégâts reçus ×{n} : quand Link perd de la vie, on lui en retire (×{n} - 1) fois plus.",
                    "static void Link_Degats(int16_t changement) {",
                    "    static bool enCours = false; // évite que notre propre retrait ne se multiplie lui-même",
                    "    if (changement < 0 && !enCours && gPlayState != NULL) {",
                    "        enCours = true;",
                    f"        Health_ChangeBy(gPlayState, changement * {n - 1});",
                    "        enCours = false;",
                    "    }",
                    "}", ""]
            reg += ["    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnPlayerHealthChange>(Link_Degats);"]
    out += ["static void Enregistrer() {"] + reg + ["}", "static RegisterShipInitFunc init(Enregistrer);", ""]
    return "\n".join(out)


def generer_script(projet):
    """Écrit (ou supprime, s'il n'y a rien à régler) scripts/personnages_auto.cpp. -> chemin ou None"""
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


MODELE_SCRIPT_ACTEUR = '''// Script pour « {fr} » (acteur ACTOR_{nom}) — ce fichier est à TOI : SohModder ne le réécrit jamais.
// C'est du C++ compilé dans SoH. Les lignes qui commencent par // sont des commentaires.
// Chaque fois que le jeu crée, anime ou fait mourir cet acteur, les fonctions ci-dessous sont appelées.
// « moi » est l'acteur lui-même : il y en a un par exemplaire dans la scène (3 Kokiris = 3 appels).
//
// Fonctions françaises disponibles (liste complète dans sohmod_perso_api.h, ou le tuto 18) :
//   dire(moi, numero_de_message)  remplace le dialogue qui vient de s'ouvrir (numéros : onglet Textes)
//   aller_vers_link(moi, 2.0f)    avance vers Link (à appeler à chaque image)    arreter(moi)
//   regarder_link(moi)            se tourne vers Link        distance_link(moi)   distance à Link (100 = 1 m)
//   drapeau(n) / mettre_drapeau(n)  mémoire « oui / non » de 0 à 255, gardée dans la sauvegarde
//   placer(moi, x, y, z), changer_taille(moi, 1.5f), jouer_son(moi, NA_SE_...), disparaitre(moi)
// Tu peux aussi appeler les fonctions de SoH : Rupees_ChangeBy(10), Health_ChangeBy(gPlayState, 0x10)...
#include "sohmod_perso_api.h"

// Appelée une fois, quand l'acteur apparaît dans la scène.
static void quand_il_apparait(Actor* moi) {{
}}

// Appelée 20 fois par seconde, tant que l'acteur est là.
static void a_chaque_image(Actor* moi) {{
}}

// Appelée quand Link lui parle (bouton A), juste après que la bulle s'est ouverte.
static void quand_on_lui_parle(Actor* moi) {{
    // Exemple : une autre phrase (message 0x1001, regarde dans l'onglet Textes) si Link a beaucoup de rubis
    // if (gSaveContext.rupees >= 100) {{
    //     dire(moi, 0x1001);
    // }}
}}

// Appelée quand l'acteur est tué (ennemis).
static void quand_il_meurt(Actor* moi) {{
    // Exemple : 5 rubis pour Link
    // Rupees_ChangeBy(5);
}}

// ---------------------------------------------------------------- branchement sur le jeu (tu n'as pas à y toucher)
static Actor* sParlant = nullptr; // l'acteur à qui Link est en train de parler

static void Init(void* acteur) {{
    quand_il_apparait((Actor*)acteur);
}}

static void Maj(void* acteur) {{
    Actor* moi = (Actor*)acteur;
    a_chaque_image(moi);
    Player* link = gPlayState != NULL ? GET_PLAYER(gPlayState) : NULL;
    if (link == NULL) {{
        return;
    }}
    bool parle = (link->talkActor == moi) && (link->stateFlags1 & PLAYER_STATE1_TALKING);
    if (parle && sParlant != moi) {{
        sParlant = moi;
        quand_on_lui_parle(moi);
    }} else if (!parle && sParlant == moi) {{
        sParlant = nullptr;
    }}
}}

static void Mort(void* acteur) {{
    quand_il_meurt((Actor*)acteur);
}}

static void Enregistrer() {{
    GameInteractor::Instance->RegisterGameHookForID<GameInteractor::OnActorInit>(ACTOR_{nom}, Init);
    GameInteractor::Instance->RegisterGameHookForID<GameInteractor::OnActorUpdate>(ACTOR_{nom}, Maj);
    GameInteractor::Instance->RegisterGameHookForID<GameInteractor::OnActorKill>(ACTOR_{nom}, Mort);
}}
static RegisterShipInitFunc init(Enregistrer);
'''


def creer_script_acteur(projet, nom):
    """Crée scripts/<acteur>_script.cpp (s'il n'existe pas : on n'écrase jamais) et prépare l'API française.
    -> chemin du script"""
    from . import createur
    f = Path(projet.dossier) / "scripts" / f"{nom.lower()}_script.cpp"
    f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists():
        f.write_text(MODELE_SCRIPT_ACTEUR.format(nom=nom, fr=nom_francais(nom) or nom))
    createur.generer(projet)  # l'API (sohmod_perso_api.h) et la mémoire des drapeaux
    return f


def script_deploye(projet):
    """Chemin de la copie du script dans les sources de SoH (là où il est compilé)."""
    src = projet.conf.get("sources_soh")
    if not src:
        return None
    nom = re.sub(r"\W", "_", projet.conf["nom"])
    return Path(src).expanduser() / "soh/soh/Enhancements/sohmod" / nom / NOM_SCRIPT


def a_recompiler(projet):
    """Vrai si le script généré existe mais que la version compilée dans SoH est absente ou différente."""
    f = fichier_script(projet)
    if not f.exists():
        return False
    d = script_deploye(projet)
    return d is None or not d.exists() or d.read_bytes() != f.read_bytes()


# ------------------------------------------------------------------ intégration au mod
def appliquer_au_mod(projet, archive, res, avert):
    """Pas de ressources : on régénère le script et on prévient s'il faut recompiler."""
    donnees = charger(projet)
    if not any(acteur_modifie(r) for r in donnees["acteurs"].values()) and not link_modifie(donnees["link"]):
        generer_script(projet)  # supprime un ancien script devenu inutile
        return
    generer_script(projet)
    from . import donnees as d
    if not d.sources_ok(projet.conf.get("sources_soh")):
        avert.append("réglages des personnages : ils ont besoin des sources de SoH (sources_soh dans sohmod.toml)")
    elif a_recompiler(projet):
        avert.append("réglages des personnages : il faut recompiler (onglet Scripts)")
