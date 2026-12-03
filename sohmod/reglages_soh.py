"""Réglages de SoH (shipofharkinian.json) : lecture/écriture des CVars, catalogue en français, réglages imposés par le mod.

Les CVars sont rangées en arbre dans le JSON : "gSettings.FreeLook.Enabled" -> CVars.gSettings.FreeLook.Enabled.
"""
import json
import shutil
import subprocess
import time
from pathlib import Path

FICHIER = "shipofharkinian.json"
FICHIER_MOD = "reglages_soh.json"

# (cvar, libellé français, type, défaut, extra, aide)
# type : "case" (0/1), "curseur" (min, max, pas), "choix" (liste de (valeur, texte))
CATALOGUE = [
    ("Caméra libre (Free Look)", [
        ("gSettings.FreeLook.Enabled", "Caméra libre (Free Look) : tourner la caméra avec le stick droit", "case", 1, None,
         "Conseillé : la caméra se manie comme dans un jeu moderne."),
        ("gSettings.FreeLook.InvertXAxis", "Inverser la caméra à l'horizontale", "case", 0, None, ""),
        ("gSettings.FreeLook.InvertYAxis", "Inverser la caméra à la verticale", "case", 1, None, ""),
        ("gSettings.FreeLook.CameraSensitivity.X", "Sensibilité horizontale", "curseur", 1.0, (0.1, 5.0, 0.1), "1 = normal"),
        ("gSettings.FreeLook.CameraSensitivity.Y", "Sensibilité verticale", "curseur", 1.0, (0.1, 5.0, 0.1), "1 = normal"),
        ("gSettings.FreeLook.UseGameDistance", "Utiliser la distance de caméra d'origine du jeu", "case", 0, None, ""),
        ("gSettings.FreeLook.MaxCameraDistance", "Distance de la caméra", "curseur", 185, (100, 900, 5), ""),
    ]),
    ("Triches pour tester", [
        ("gCheats.InfiniteHealth", "Cœurs infinis", "case", 0, None, ""),
        ("gCheats.InfiniteMoney", "Rubis infinis", "case", 0, None, ""),
        ("gCheats.InfiniteAmmo", "Munitions infinies", "case", 0, None, ""),
        ("gCheats.InfiniteMagic", "Magie infinie", "case", 0, None, ""),
        ("gCheats.NoClip", "Traverser les murs (no clip)", "case", 0, None, ""),
        ("gCheats.NoRestrictItems", "Utiliser tous les objets partout", "case", 0, None, ""),
        ("gCheats.MoonJumpOnL", "Voler en maintenant L", "case", 0, None, ""),
        ("gCheats.SuperTunic", "Super tunique (résiste à tout)", "case", 0, None, ""),
        ("gCheats.SpeedModifier.Value", "Vitesse de Link (multiplicateur)", "curseur", 1.0, (0.1, 5.0, 0.1),
         "S'active avec la combinaison de boutons réglée dans SoH (Triches > Vitesse)."),
        ("gDeveloperTools.DebugEnabled", "Mode debug (menu Outils de développeur)", "case", 0, None,
         "Donne le menu de téléportation et les outils de test."),
    ]),
    ("Image et fenêtre", [
        ("gSettings.InterpolationFPS", "Images par seconde (fluidité)", "curseur", 20, (20, 360, 1), "20 = comme la N64"),
        ("gSettings.MatchRefreshRate", "Suivre la fréquence de l'écran", "case", 0, None, ""),
        ("gVsyncEnabled", "Synchronisation verticale (V-Sync)", "case", 1, None, ""),
        ("gSdlWindowedFullscreen", "Plein écran sans bordure (fenêtré)", "case", 0, None, ""),
        ("gInternalResolution", "Résolution interne (1 = normale, 2 = nette)", "curseur", 1.0, (0.5, 4.0, 0.25), ""),
        ("gMSAAValue", "Anti-crénelage (MSAA)", "curseur", 1, (1, 8, 1), "1 = désactivé"),
    ]),
    ("Langue, textes et son", [
        ("gSettings.Languages", "Langue du jeu", "choix", 0, [(0, "Anglais"), (1, "Allemand"), (2, "Français")], ""),
        ("gSettings.TitleScreenTranslation", "Traduire l'écran titre", "case", 0, None, ""),
        ("gEnhancements.SkipText", "Textes rapides : maintenir B pour passer", "case", 0, None, ""),
        ("gEnhancements.TextSpeed", "Vitesse d'affichage des textes", "curseur", 1, (1, 6, 1), "6 = instantané"),
        ("gSettings.Volume.Master", "Volume général (%)", "curseur", 100, (0, 100, 1), ""),
        ("gSettings.Volume.MainMusic", "Volume de la musique (%)", "curseur", 100, (0, 100, 1), ""),
        ("gSettings.Volume.SFX", "Volume des bruitages (%)", "curseur", 100, (0, 100, 1), ""),
    ]),
]

# où cocher chaque réglage dans le menu de SoH (pour le LISEZMOI des joueurs)
MENUS = {"FreeLook": "Menu Paramètres (Settings) > Contrôles : cadre « Third-Person Camera »",
         "gCheats": "Menu Enhancements > Cheats", "DebugEnabled": "Menu Developer Tools",
         "InterpolationFPS": "Menu Settings > Graphics", "Languages": "Menu Settings > General > Language",
         "Volume": "Menu Settings > Audio", "SkipText": "Menu Enhancements > Gameplay", "TextSpeed": "Menu Enhancements > Gameplay"}

CONSEILLES_PAR_DEFAUT = {"gSettings.FreeLook.Enabled": 1}


def chemin_json(soh):
    return Path(soh) / FICHIER


def soh_tourne():
    try:
        return subprocess.run(["pgrep", "-x", "soh.elf"], capture_output=True).returncode == 0
    except OSError:
        return False


def lire(fichier):
    f = Path(fichier)
    if not f.exists():
        return {"CVars": {}}
    return json.loads(f.read_text(encoding="utf-8"))


def get(donnees, cvar, defaut=None):
    n = donnees.get("CVars", {})
    for p in cvar.split("."):
        if not isinstance(n, dict) or p not in n:
            return defaut
        n = n[p]
    return n


def set_(donnees, cvar, valeur):
    n = donnees.setdefault("CVars", {})
    parts = cvar.split(".")
    for p in parts[:-1]:
        if not isinstance(n.get(p), dict):
            n[p] = {}
        n = n[p]
    n[parts[-1]] = valeur


def ecrire(fichier, donnees, secours=True):
    """Écrit le JSON, avec copie de secours horodatée (.sohmod-AAAAMMJJ-HHMMSS.bak)."""
    f = Path(fichier)
    if secours and f.exists():
        shutil.copy2(f, f.with_name(f.name + time.strftime(".sohmod-%Y%m%d-%H%M%S.bak")))
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps(donnees, indent=4, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def _nombre(v, defaut):
    return int(v) if isinstance(defaut, int) and float(v) == int(v) else float(v)


def reglages_mod_fichier(projet):
    return Path(projet.dossier) / FICHIER_MOD


def charger_reglages_mod(projet):
    f = reglages_mod_fichier(projet)
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            return {}
    return {}


def sauver_reglages_mod(projet, d):
    reglages_mod_fichier(projet).write_text(json.dumps(d, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def appliquer_reglages_mod(projet, fichier=None):
    """Applique <projet>/reglages_soh.json à shipofharkinian.json. Renvoie (nb réglages appliqués, message)."""
    d = charger_reglages_mod(projet)
    if not d:
        return 0, "aucun réglage imposé"
    f = Path(fichier) if fichier else chemin_json(projet.soh)
    if not f.exists():
        return 0, f"{f.name} introuvable (lance SoH une fois)"
    if soh_tourne():
        return 0, "SoH est ouvert : ferme-le pour que les réglages du mod s'appliquent"
    donnees = lire(f)
    n = sum(1 for k, v in d.items() if get(donnees, k) != v)
    if n:
        for k, v in d.items():
            set_(donnees, k, v)
        ecrire(f, donnees)
    return n, f"{n} réglage(s) du mod appliqué(s)"


def menu_de(cvar):
    for k, v in MENUS.items():
        if k in cvar:
            return v
    return "Menu de SoH (touche Échap)"


def libelle(cvar):
    for _t, lst in CATALOGUE:
        for c, lib, *_r in lst:
            if c == cvar:
                return lib
    return cvar
