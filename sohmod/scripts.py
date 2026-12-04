"""Scripts : petits morceaux de C++ qui réagissent à ce qui se passe dans le jeu (les « hooks » de SoH).

Les fichiers du mod (scripts/*.cpp) sont copiés dans les sources de SoH
(soh/soh/Enhancements/sohmod/<nom du mod>/), puis SoH est recompilé (1 à 3 minutes).
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

ENTETE = '''// Script SohModder — {titre}
// Ce fichier est du C++ compilé dans Ship of Harkinian. Les lignes qui commencent par // sont des commentaires.
// Aide : bouton « 📖 Tutos et aide », page « Scripts ».
#include "soh/Enhancements/game-interactor/GameInteractor.h"
#include "soh/ShipInit.hpp"

extern "C" {{
#include "functions.h"
#include "variables.h"
#include "macros.h"
extern PlayState* gPlayState;
}}
'''

MODELES = {
    "Quand on entre dans une zone": ("entree_zone", '''
// Appelé à chaque fois que Link arrive dans une zone (scène).
// sceneNum = numéro de la zone : SCENE_KOKIRI_FOREST, SCENE_HYRULE_FIELD, SCENE_MARKET_DAY...
// (liste : soh/include/tables/scene_table.h)
static void QuandOnEntre(int16_t sceneNum) {
    if (sceneNum == SCENE_KOKIRI_FOREST) {
        Rupees_ChangeBy(10); // cadeau : 10 rubis à chaque retour dans la forêt Kokiri
    }
}

static void Enregistrer() {
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnSceneInit>(QuandOnEntre);
}
static RegisterShipInitFunc init(Enregistrer);
'''),
    "À chaque image (Link)": ("chaque_image", '''
// Appelé 20 fois par seconde, pendant que Link est contrôlable.
static void ChaqueImage() {
    Player* link = GET_PLAYER(gPlayState);
    if (link == NULL) {
        return;
    }
    // Exemple : la magie ne se vide jamais (si Link a la jauge de magie)
    if (gSaveContext.magicLevel > 0 && gSaveContext.magic < gSaveContext.magicCapacity) {
        gSaveContext.magic = gSaveContext.magicCapacity;
    }
}

static void Enregistrer() {
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnPlayerUpdate>(ChaqueImage);
}
static RegisterShipInitFunc init(Enregistrer);
'''),
    "Quand un ennemi meurt": ("ennemi_vaincu", '''
// Appelé quand Link bat un ennemi. actor = l'ennemi.
static void EnnemiVaincu(void* actor) {
    Rupees_ChangeBy(5); // 5 rubis par ennemi
    // Pour savoir quel ennemi : ((Actor*)actor)->id == ACTOR_EN_ZF (Lézalfos), ACTOR_EN_TEST (Stalfos)...
}

static void Enregistrer() {
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnEnemyDefeat>(EnnemiVaincu);
}
static RegisterShipInitFunc init(Enregistrer);
'''),
    "Quand Link reçoit un objet": ("objet_recu", '''
// Appelé quand Link obtient un objet (coffre, cadeau, achat...).
static void ObjetRecu(GetItemEntry objet) {
    if (gPlayState != NULL) {
        Health_ChangeBy(gPlayState, 0x10); // +1 cœur à chaque objet (0x10 = un cœur)
    }
}

static void Enregistrer() {
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnItemReceive>(ObjetRecu);
}
static RegisterShipInitFunc init(Enregistrer);
'''),
    "Quand Link prend des dégâts": ("degats", '''
// Appelé quand la vie de Link change. amount < 0 : il perd de la vie ; > 0 : il en gagne.
static void VieChange(int16_t amount) {
    if (amount < 0) {
        Rupees_ChangeBy(-1); // chaque coup coûte 1 rubis. Méchant !
    }
}

static void Enregistrer() {
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnPlayerHealthChange>(VieChange);
}
static RegisterShipInitFunc init(Enregistrer);
'''),
    "Remplacer un dialogue au vol": ("dialogue", '''
// Appelé juste avant qu'un dialogue s'ouvre : on peut le remplacer par un autre.
// textId = numéro du dialogue (le même que dans l'onglet Textes).
static void AvantDialogue(uint16_t* textId, bool* depuisLaTable) {
    if (*textId == 0x1001 && gSaveContext.rupees >= 100) {
        *textId = 0x1002; // si Link est riche, le Kokiri dit autre chose
    }
}

static void Enregistrer() {
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnOpenText>(AvantDialogue);
}
static RegisterShipInitFunc init(Enregistrer);
'''),
    "Script vide": ("mon_script", '''
static void Enregistrer() {
    // Branche ici tes fonctions sur des hooks, par exemple :
    // GameInteractor::Instance->RegisterGameHook<GameInteractor::OnSceneInit>(MaFonction);
}
static RegisterShipInitFunc init(Enregistrer);
'''),
}


def creer_depuis_modele(dossier_scripts, titre):
    nom, corps = MODELES[titre]
    dossier_scripts.mkdir(parents=True, exist_ok=True)
    f = dossier_scripts / f"{nom}.cpp"
    i = 2
    while f.exists():
        f = dossier_scripts / f"{nom}_{i}.cpp"
        i += 1
    f.write_text(ENTETE.format(titre=titre) + corps)
    return f


def env_compilation():
    env = dict(os.environ)
    script = Path.home() / "Documents/Zelda/soh_env.sh"
    if script.exists():
        sortie = subprocess.run(["bash", "-c", f"source '{script}' >/dev/null 2>&1; env -0"], capture_output=True)
        env = dict(l.split("=", 1) for l in sortie.stdout.decode().split("\0") if "=" in l)
    env["PATH"] = f"{Path.home() / '.local/bin'}:{env.get('PATH', '')}"
    return env


def fichiers_a_deployer(projet):
    """Fichiers C++ du mod à copier dans SoH : scripts/*.cpp et *.h, et les scripts des personnages créés."""
    out = []
    for sous, motifs in (("scripts", ("*.cpp", "*.h")), ("personnages_crees", ("*.cpp",))):
        for m in motifs:
            out += sorted((projet.dossier / sous).glob(m))
    return out


def dossier_build(src):
    """dossier de compilation de SoH (celui qui contient CMakeCache.txt) : build-cmake (Linux), build/x64 (Windows)…"""
    src = Path(src).expanduser()
    for c in ("build-cmake", "build/x64", "build", "build-release", "out/build/x64-Release"):
        if (src / c / "CMakeCache.txt").exists():
            return src / c
    for f in sorted(src.glob("*/CMakeCache.txt")) + sorted(src.glob("*/*/CMakeCache.txt")):
        return f.parent
    return None


def installer_module_sohmodder(src):
    """Le module C++ de SohModder (lancement en debug « démarrer n'importe où », lecture de sohmod_debug.json,
    utilisé aussi par les lieux) doit être dans les sources de SoH. Chez quelqu'un qui vient de télécharger SoH,
    il n'y est pas : on l'installe (une seule fois, sans doublon s'il existe déjà ailleurs dans les sources)."""
    modele = Path(__file__).resolve().parent / "cpp_soh" / "SohModderDebug.cpp"
    enh = src / "soh/soh/Enhancements"
    cible = enh / "sohmod" / "_sohmodder" / "SohModderDebug.cpp"
    deja = [p for p in enh.rglob("SohModderDebug.cpp") if p != cible] if enh.is_dir() else []
    if deja:
        if cible.exists():
            cible.unlink()  # une copie existe déjà dans les sources : pas de doublon
        return None
    if not modele.exists() or not enh.is_dir():
        return None
    cible.parent.mkdir(parents=True, exist_ok=True)
    if not cible.exists() or cible.read_bytes() != modele.read_bytes():
        shutil.copy(modele, cible)
    return cible


def deployer(projet):
    """Copie les scripts du mod dans les sources de SoH. -> (dossier de destination, correspondance)"""
    src = projet.conf.get("sources_soh")
    if not src:
        raise RuntimeError("Le mod ne connaît pas les sources de SoH (réglage sources_soh dans sohmod.toml).")
    nom = re.sub(r"\W", "_", projet.conf["nom"])
    dest = Path(src).expanduser() / "soh/soh/Enhancements/sohmod" / nom
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    installer_module_sohmodder(Path(src).expanduser())
    corresp = {}
    for f in fichiers_a_deployer(projet):
        cible = dest / f.name
        shutil.copy(f, cible)
        corresp[str(cible)] = f
    return dest, corresp


def compiler(projet, ecrire):
    """Compile SoH avec les scripts du mod. ecrire(ligne) reçoit la sortie. -> (ok, erreurs)
    erreurs = [(fichier du mod, ligne, message)]"""
    _, corresp = deployer(projet)
    from . import code_acteurs  # code des objets du jeu modifié dans l'onglet « Code des objets »
    corresp.update(code_acteurs.appliquer_aux_sources(projet, projet.conf["sources_soh"]))
    src = Path(projet.conf["sources_soh"]).expanduser()
    build = dossier_build(src)
    if build is None:
        raise RuntimeError("Je ne trouve pas le dossier de compilation de SoH dans les sources (build-cmake, build/x64, "
                           "build…, celui qui contient CMakeCache.txt). Compile SoH une première fois en suivant "
                           "les instructions de Shipwright.")
    ecrire(f"Dossier de compilation : {build}")
    cmd = ["cmake", "--build", str(build), "-j4"]
    if (build / "CMakeCache.txt").exists() and "Visual Studio" in (build / "CMakeCache.txt").read_text(errors="replace"):
        cmd += ["--config", "Release"]
    import shutil as _sh
    import sys as _sys
    if not _sys.platform.startswith("win") and _sh.which("nice"):
        cmd = ["nice", "-n", "19"] + cmd  # priorité basse : le PC reste utilisable pendant la compilation
    ecrire(f"Compilation de SoH avec {len(corresp)} script(s)… (1 à 3 minutes)")
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env_compilation())
    erreurs = []
    for ligne in p.stdout:
        m = re.match(r"(/[^:]+\.(?:cpp|c|h)):(\d+):(?:\d+:)?\s*(error|erreur|fatal error)[^:]*:\s*(.*)", ligne)
        if m and m.group(1) in corresp:
            erreurs.append((corresp[m.group(1)], int(m.group(2)), m.group(4)))
            ecrire(f"❌ {corresp[m.group(1)].name}, ligne {m.group(2)} : {m.group(4)}")
        elif "error" in ligne.lower() or ligne.startswith("["):
            ecrire(ligne.rstrip()[:200])
    p.wait()
    ok = p.returncode == 0
    ecrire("✅ Compilation réussie : tes scripts sont dans le jeu." if ok else "❌ La compilation a échoué.")
    return ok, erreurs
