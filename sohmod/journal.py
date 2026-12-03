"""Journal de SoH (logs/Ship of Harkinian.log) : lecture en direct, explications en français, capture de la fenêtre du jeu.

Une ligne du journal ressemble à :  [12:28:37.024] [Console.cpp:62] [warning] message
"""
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

LIGNE = re.compile(r"^\[(\d\d:\d\d:\d\d\.\d+)\]\s*\[([^\]]*)\]\s*\[(\w+)\]\s?(.*)$")
NIVEAUX = {"trace": 0, "debug": 0, "info": 1, "warning": 2, "warn": 2, "error": 3, "err": 3, "critical": 4}
DEBUT_PARTIE = "Starting Ship of Harkinian"

# Messages sans intérêt pour un moddeur (SoH les écrit à chaque démarrage)
BRUIT = re.compile(r"Attempting to add command \S+ that already exists")


def chemin_log(soh):
    return Path(soh) / "logs" / "Ship of Harkinian.log"


def analyser(ligne):
    """-> dict(heure, source, niveau (0-4), nom, msg) ; None si la ligne n'a pas le format d'un message."""
    m = LIGNE.match(ligne.rstrip("\n"))
    if not m:
        return None
    h, src, niv, msg = m.groups()
    return {"heure": h, "source": src, "niveau": NIVEAUX.get(niv.lower(), 1), "nom": niv.lower(), "msg": msg}


def lire_fin(fichier, octets=400_000, derniere_partie=True):
    """-> (lignes de texte, position de fin). Lecture seule. Ne garde que la dernière partie si demandé."""
    f = Path(fichier)
    if not f.is_file():
        return [], 0
    taille = f.stat().st_size
    with open(f, "rb") as fh:
        fh.seek(max(0, taille - octets))
        brut = fh.read()
    lignes = brut.decode("utf-8", "replace").splitlines()
    if taille > octets and lignes:
        lignes = lignes[1:]  # première ligne coupée en deux
    if derniere_partie:
        for i in range(len(lignes) - 1, -1, -1):
            if DEBUT_PARTIE in lignes[i]:
                lignes = lignes[i:]
                break
    return lignes, taille


class Suivi:
    """Lit ce qui s'ajoute au journal depuis le dernier appel (gère le fichier qui repart de zéro)."""

    def __init__(self, fichier):
        self.fichier = Path(fichier)
        self.pos = self.fichier.stat().st_size if self.fichier.is_file() else 0
        self.reste = ""

    def nouveau(self):
        """-> (lignes, recommence) ; recommence=True si SoH a vidé le fichier (nouvelle partie)."""
        if not self.fichier.is_file():
            return [], False
        taille = self.fichier.stat().st_size
        recommence = taille < self.pos
        if recommence:
            self.pos, self.reste = 0, ""
        if taille == self.pos:
            return [], recommence
        with open(self.fichier, "rb") as fh:
            fh.seek(self.pos)
            brut = fh.read()
        self.pos += len(brut)
        texte = self.reste + brut.decode("utf-8", "replace")
        lignes = texte.split("\n")
        self.reste = lignes.pop()  # dernière ligne peut-être incomplète
        return lignes, recommence


# ------------------------------------------------------------------ explications
# (motif, titre, explication, onglet à ouvrir ou None)
# {0},{1}.. = groupes du motif
REGLES = [
    (r"Failed to load (?:resource )?file at path (.+?)\.?$|LoadResource failed to find factory for the resource at path: (.+)$",
     "Ressource introuvable ou illisible",
     "SoH cherche « {0} » et ne la trouve pas (ou ne sait pas la lire). {origine}", "@ressource"),
    (r"GetFactory failed to find an import factory|Could not find resource type for name",
     "Type de ressource inconnu",
     "Le jeu ne reconnaît pas le type d'un fichier. Le plus souvent c'est un fichier du dossier « brut » du mod qui n'est pas "
     "au bon format, ou un fichier abîmé. Enlève les fichiers que tu viens d'ajouter dans « brut » puis refabrique.", None),
    (r"resource file format does not match factory format",
     "Mauvais format de fichier",
     "Un fichier a un en-tête qui ne correspond pas à son type. Regarde le dernier fichier que tu as mis dans le dossier « brut » "
     "du mod, ou refabrique le mod.", None),
    (r"Failed to parse ResourceInitData, buffer size too small",
     "Fichier trop petit / vide",
     "Un fichier du mod est vide ou coupé. Refabrique le mod (🔨 Fabriquer) : s'il revient, cherche un fichier de taille 0 dans « brut ».", None),
    (r"Failed to parse XML file (.+?)\. Error",
     "Fichier XML cassé",
     "Le fichier « {0} » n'est pas du XML valide (souvent un son : vérifie qu'il vient d'être refabriqué).", "Sons"),
    (r"Failed to load scene command (?:of type \d+|with name \S+) in scene (.+)$",
     "Scène : commande illisible",
     "La scène « {0} » contient une commande que SoH ne comprend pas. Le jeu va rester sur un écran noir ou gris. "
     "Annule tes dernières modifications de cette scène (acteurs ou géométrie) ou, si c'est un de tes lieux, "
     "refais « Exporter » dans Blender.", "Scènes"),
    (r"unknown skeleton type",
     "Squelette (modèle animé) cassé",
     "Un modèle animé est mal formé : une personne ou un monstre risque d'être invisible ou de faire planter le jeu. "
     "Dans l'onglet Modèles 3D, annule ta modification du dernier modèle touché.", "Modèles 3D"),
    (r"Animation data segment not found: (.+)$",
     "Animation introuvable",
     "L'animation « {0} » n'existe pas. L'objet ne bougera pas. Vérifie le nom dans l'onglet Animations.", "Animations"),
    (r"The archive at path (.+?) does not exist|No archive path supplied",
     "Archive absente",
     "SoH cherche un fichier .o2r qui n'existe pas. Si c'est « oot.o2r », lance SoH une fois pour extraire ta ROM ; "
     "si c'est ton mod, fais 🔨 Fabriquer.", "Jouer"),
    (r"Attempting to load Archive \"(.+?)\" with invalid version",
     "Mod fabriqué pour une autre version du jeu",
     "L'archive « {0} » est pour une autre version de la ROM que ton jeu : SoH l'ignore, donc tu ne vois aucun changement. "
     "Dans le fichier sohmod.toml, vérifie la ligne « version ».", "Mon mod"),
    (r"Main OTR file not found",
     "oot.o2r manquant",
     "SoH ne trouve pas oot.o2r (le jeu extrait de ta ROM). Lance SoH une fois pour qu'il te redemande ta ROM.", "Jouer"),
    (r"Checksum validation failed|signature|is untrusted|unknown author",
     "Archive refusée (sécurité)",
     "SoH refuse un fichier .o2r à cause de sa signature ou de sa somme de contrôle. Refabrique le mod pour repartir d'un fichier propre.", None),
    (r"Failed to parse metadata\.json",
     "metadata.json illisible",
     "Une archive a un fichier d'infos cassé. Refabrique le mod.", None),
    (r"\[SohModder\] sohmod_debug\.json illisible",
     "Lancement en debug : réglages illisibles",
     "Le fichier sohmod_debug.json (créé par le lancement en debug) est cassé. Relance depuis l'onglet Jouer (🐞 lancer en debug) : il sera réécrit.", "Jouer"),
    (r"\[SohModder\] sohmod_lieu\.json illisible",
     "Test de lieu : réglages illisibles",
     "Le fichier sohmod_lieu.json (créé par « Tester ce lieu ») est cassé. Relance « Tester ce lieu » dans Mes lieux.", "Mes lieux"),
    (r"\[SohModder\] aiguillage vers le lieu (.+)$",
     "Info : ton lieu démarre",
     "SohModder envoie bien le joueur dans ton lieu « {0} ».", "Mes lieux"),
    (r"\[SohModder\] démarrage en debug",
     "Info : démarrage en debug", "Le jeu démarre directement à l'endroit choisi dans « Jouer ».", None),
    (r"ActorDB|Actor.*(?:not found|unknown|invalid)|Unknown actor|actor id",
     "Acteur inconnu",
     "Le jeu parle d'un acteur qu'il ne connaît pas (ActorDB). Dans un de tes lieux ou une scène, un acteur a un numéro qui n'existe pas : "
     "supprime-le ou choisis-en un dans la liste des acteurs.", "Scènes"),
    (r"[Cc]ollision|OCOL|BgCheck",
     "Collision (sol et murs)",
     "Problème avec la collision d'un lieu. Une collision de plus de 8191 sommets donne un écran gris : simplifie le décor "
     "ou mets « sans_collision » sur les gros objets décoratifs.", "Mes lieux"),
    (r"Assertion|assert|SIGSEGV|Segmentation|signal \d+|[Cc]rash|Unhandled exception|std::bad_alloc|out of memory",
     "Le jeu a planté",
     "SoH s'est arrêté brutalement. Pense à ta dernière modification : un lieu trop lourd (collision > 8191 sommets, trop de triangles), "
     "un acteur inconnu, un script ? Essaie de défaire ce changement, ou lance 🩺 Vérifier mon mod (Outils).", "Outils"),
]
_REGLES = [(re.compile(p), t, e, c) for p, t, e, c in REGLES]


def origine_dans_mod(projet, chemin):
    """Où se trouve, dans le projet, ce que SoH cherchait (phrase en français)."""
    chemin = chemin.strip().strip('"')
    if projet is None:
        return ""
    try:
        existe = chemin in projet.archive
    except Exception:
        existe = None
    if chemin.startswith("textures/") or chemin.startswith("objects/") and "Tex" in chemin:
        d = projet.dossier / "textures"
        quoi = f"Ça vient sans doute d'une image du dossier « textures » de ton mod (le chemin doit être textures/{chemin}.<format>.png)." \
            if not chemin.startswith("textures/") else "Ça vient sans doute d'une image du dossier « textures » de ton mod."
        return quoi
    if chemin.startswith("text/"):
        return "Ça concerne les dialogues : regarde le dossier « textes » de ton mod."
    if chemin.startswith("scenes/shared/sohmod_") or "/sohmod_" in chemin:
        return "C'est un de tes lieux (« Mes lieux ») : refais « Exporter » dans Blender puis refabrique."
    if chemin.startswith("scenes/"):
        return "C'est une scène du jeu : regarde l'onglet Scènes ou Monde 3D pour ce que tu y as changé."
    if chemin.startswith("objects/") or chemin.startswith("actors/"):
        return "C'est un modèle 3D : regarde l'onglet Modèles 3D."
    if chemin.startswith("audio/"):
        return "C'est un son ou une musique : regarde les onglets Sons et Musiques."
    if existe is False:
        return "Ce fichier n'existe pas non plus dans le jeu d'origine : il vient d'un nom mal écrit dans ton mod."
    return ""


def expliquer(msg, projet=None):
    """-> dict(titre, texte, onglet) ou None si le message n'est pas connu."""
    for motif, titre, expl, cible in _REGLES:
        m = motif.search(msg)
        if not m:
            continue
        g = [x for x in m.groups() if x is not None] or [""]
        class _D(dict):
            def __missing__(self, k):
                return ""
        try:
            texte = expl.format(*g, **_D(origine=origine_dans_mod(projet, g[0]) if "{origine}" in expl else ""))
        except (IndexError, KeyError):
            texte = expl
        onglet = cible
        if cible == "@ressource":
            c = g[0]
            onglet = ("Textures" if c.startswith("textures/") else "Textes" if c.startswith("text/")
                      else "Mes lieux" if "sohmod_" in c else "Scènes" if c.startswith("scenes/")
                      else "Modèles 3D" if c.startswith(("objects/", "actors/")) else "Sons" if c.startswith("audio/") else None)
        if onglet == "Scènes" and "sohmod_" in msg:
            onglet = "Mes lieux"
        return {"titre": titre, "texte": texte.strip(), "onglet": onglet}
    return None


# ------------------------------------------------------------------ fenêtre du jeu et capture
def _pids_soh():
    if sys.platform == "win32":
        return []
    r = subprocess.run(["pgrep", "-f", r"soh\.(elf|appimage|AppImage)"], capture_output=True, text=True)
    return [int(x) for x in r.stdout.split()]


def processus_soh():
    """-> liste des numéros de processus de SoH en cours"""
    if sys.platform == "win32":
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq soh.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True)
        return [int(l.split(",")[1].strip('"')) for l in r.stdout.splitlines() if l.lower().startswith('"soh.exe"')]
    return _pids_soh()


def fenetre_x11(pids=None, titre=None):
    """-> identifiant (0x…) de la fenêtre dont le processus est dans `pids` (wmctrl -lp) ; sinon par titre ; None si introuvable."""
    if not shutil.which("wmctrl"):
        raise RuntimeError("wmctrl n'est pas installé (sudo apt install wmctrl).")
    sortie = subprocess.run(["wmctrl", "-lp"], capture_output=True, text=True).stdout
    candidats = []
    for l in sortie.splitlines():
        p = l.split(None, 4)
        if len(p) < 4:
            continue
        wid, _bureau, pid = p[0], p[1], int(p[2]) if p[2].isdigit() else -1
        nom = p[4] if len(p) > 4 else ""
        if pids is not None and pid in pids:
            candidats.append(wid)
        elif titre and titre.lower() in nom.lower():
            candidats.append(wid)
    return candidats[0] if candidats else None


def capturer_fenetre_jeu(destination, pids=None, titre=None):
    """Capture UNIQUEMENT la fenêtre du jeu -> PNG `destination`. Lève RuntimeError (message français) si impossible.
    pids : processus de SoH (par défaut : ceux qui tournent) ; titre : titre de fenêtre à chercher à défaut."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if pids is None:
        pids = processus_soh()
    if sys.platform == "win32":
        return _capture_windows(destination, pids, titre)
    if os.environ.get("XDG_SESSION_TYPE") == "wayland" and not os.environ.get("DISPLAY"):
        raise RuntimeError("Ta session est Wayland pur : la capture d'une seule fenêtre n'est pas possible (utilise la touche Impr écran).")
    if not shutil.which("import"):
        raise RuntimeError("La commande « import » (ImageMagick) manque : sudo apt install imagemagick.")
    wid = fenetre_x11(pids or None, titre or "Ship of Harkinian")
    if not wid:
        raise RuntimeError("Je ne trouve pas la fenêtre du jeu. Lance SoH (🎮 Jouer) puis réessaie.")
    r = subprocess.run(["import", "-window", wid, str(destination)], capture_output=True, text=True)
    if r.returncode != 0 or not destination.exists() or destination.stat().st_size == 0:
        raise RuntimeError(f"La capture a échoué : {r.stderr.strip()[:200]}")
    return destination


def _capture_windows(destination, pids, titre):
    import ctypes
    from ctypes import wintypes
    from PIL import ImageGrab
    u = ctypes.windll.user32
    trouve = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _l):
        if not u.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        buf = ctypes.create_unicode_buffer(256)
        u.GetWindowTextW(hwnd, buf, 256)
        if pid.value in pids or (titre or "Ship of Harkinian").lower() in buf.value.lower():
            trouve.append(hwnd)
        return True
    u.EnumWindows(cb, 0)
    if not trouve:
        raise RuntimeError("Je ne trouve pas la fenêtre du jeu. Lance SoH puis réessaie.")
    r = wintypes.RECT()
    u.GetWindowRect(trouve[0], ctypes.byref(r))
    ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True).save(destination)
    return destination


def dossier_captures(projet):
    d = projet.dossier / "captures"
    d.mkdir(exist_ok=True)
    return d


def nouveau_nom_capture(projet):
    return dossier_captures(projet) / time.strftime("capture_%Y%m%d_%H%M%S.png")


def captures(projet):
    d = projet.dossier / "captures"
    return sorted(d.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True) if d.is_dir() else []


# ------------------------------------------------------------------ rechargement à chaud / relance rapide
def arreter_soh():
    """Ferme poliment SoH s'il tourne (SIGTERM). -> nombre de processus visés"""
    pids = processus_soh()
    for p in pids:
        try:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/PID", str(p)], capture_output=True)
            else:
                os.kill(p, 15)
        except OSError:
            pass
    for _ in range(30):
        if not processus_soh():
            break
        time.sleep(0.2)
    return len(pids)


EXPLICATION_RECHARGEMENT = (
    "Peut-on recharger le mod pendant que le jeu tourne ? Non, pas proprement.\n"
    "• SoH ouvre les fichiers .o2r (le jeu et tes mods) une seule fois, au démarrage ; aucune commande de la console ne "
    "les relit (le code existe dans libultraship, mais personne ne l'appelle pendant la partie).\n"
    "• La commande « reload » de la console de SoH ne recharge que le lieu où tu es (elle te remet au même endroit), "
    "mais avec les ressources déjà gardées en mémoire : tes changements n'apparaissent pas.\n"
    "Le plus proche : « Refabriquer et relancer au même endroit ». SohModder ferme SoH, refabrique le mod, puis relance le jeu "
    "directement dans le lieu où tu étais (lancement en debug). Compte quelques secondes.")


def derniere_config_debug(soh):
    import json
    f = Path(soh) / "sohmod_debug.json"
    try:
        return json.loads(f.read_text())
    except (OSError, ValueError):
        return None
