"""Modifier le VRAI code C d'un objet/personnage du jeu (ses fichiers dans les sources de SoH).

- Ta version d'un fichier est rangée dans le mod : <projet>/code/<chemin dans les sources>
  (ex. code/soh/src/overlays/actors/ovl_En_Box/z_en_box.c). C'est elle qui compte.
- Au moment de compiler, SohModder copie tes fichiers dans les sources de SoH, après avoir mis l'original
  de côté dans <sources>/.sohmod_originaux/ (une seule fois). Un fichier que tu ne modifies plus retrouve
  automatiquement son original.
- Comme les scripts, ça demande les sources de SoH et une compilation ; le .o2r du mod ne contient pas ce code.
"""
import difflib
import json
import re
import shutil
from functools import lru_cache
from pathlib import Path

DOSSIER_MOD = "code"
SAUVEGARDE = ".sohmod_originaux"


def _src(sources):
    return Path(sources).expanduser()


@lru_cache(maxsize=4)
def liste_acteurs(sources):
    """[(numéro, ACTOR_XXX, nom du code, [fichiers relatifs aux sources])] pour tous les acteurs qui ont du code."""
    s = _src(sources)
    out = []
    table = (s / "soh/include/tables/actor_table.h").read_text(errors="replace")
    for m in re.finditer(r"/\* (0x[0-9A-Fa-f]+) \*/ DEFINE_ACTOR(?:_INTERNAL)?\((\w+), (\w+),", table):
        num, nom, enum = int(m.group(1), 16), m.group(2), m.group(3)
        dossier = s / "soh/src/overlays/actors" / ("ovl_player_actor" if nom == "Player" else f"ovl_{nom}")
        if dossier.is_dir():
            fichiers = sorted(p for p in dossier.rglob("*") if p.suffix in (".c", ".h", ".cpp"))
        else:  # acteurs « internes » (dans src/code), ex. En_Item00 -> z_en_item00.c
            fichiers = sorted((s / "soh/src/code").glob(f"z_{nom.lower()}.[ch]"))
        if fichiers:
            out.append((num, enum, nom, [p.relative_to(s).as_posix() for p in fichiers]))
    return out


def fichier_mod(projet, rel):
    return projet.dossier / DOSSIER_MOD / rel


def lire(projet, sources, rel):
    """Texte à afficher : ta version si elle existe, sinon l'original."""
    f = fichier_mod(projet, rel)
    return f.read_text(errors="replace") if f.exists() else original(sources, rel)


def original(sources, rel):
    s = _src(sources)
    sauve = s / SAUVEGARDE / rel
    return (sauve if sauve.exists() else s / rel).read_text(errors="replace")


def enregistrer(projet, sources, rel, texte):
    """Range ta version dans le mod (ou la supprime si elle redevient identique à l'original)."""
    f = fichier_mod(projet, rel)
    if texte == original(sources, rel):
        if f.exists():
            f.unlink()
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(texte)
    return True


def remettre(projet, rel):
    f = fichier_mod(projet, rel)
    if f.exists():
        f.unlink()


def modifies(projet):
    d = projet.dossier / DOSSIER_MOD
    return sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file()) if d.is_dir() else []


def differences(projet, sources, rel):
    return "".join(difflib.unified_diff(original(sources, rel).splitlines(True), lire(projet, sources, rel).splitlines(True),
                                        fromfile="original", tofile="ma version"))


def fonctions(texte):
    """[(nom, ligne)] des fonctions d'un fichier C, pour « Aller à… »."""
    out = []
    for i, ligne in enumerate(texte.splitlines(), 1):
        m = re.match(r"^(?:static\s+)?(?:[\w\*]+\s+)+\**(\w+)\s*\([^;]*$", ligne)
        if m and m.group(1) not in ("if", "while", "for", "switch", "return"):
            out.append((m.group(1), i))
    return out


def appliquer_aux_sources(projet, sources):
    """Avant de compiler : met tes fichiers dans les sources (originaux mis de côté), et remet l'original des
    fichiers que tu ne modifies plus. -> {chemin dans les sources: ton fichier} (pour relier les erreurs)."""
    s = _src(sources)
    sauve = s / SAUVEGARDE
    manifeste = sauve / "fichiers.json"
    avant = set(json.loads(manifeste.read_text())) if manifeste.exists() else set()
    maintenant = set(modifies(projet))
    for rel in avant - maintenant:  # plus modifié : on remet l'original
        if (sauve / rel).exists():
            shutil.copy2(sauve / rel, s / rel)
            (sauve / rel).unlink()
    corresp = {}
    for rel in maintenant:
        cible = s / rel
        if not (sauve / rel).exists():
            if not cible.exists():
                continue
            (sauve / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cible, sauve / rel)
        mien = fichier_mod(projet, rel)
        if not cible.exists() or cible.read_bytes() != mien.read_bytes():
            shutil.copy(mien, cible)  # copy (pas copy2) : date récente -> recompilé
        corresp[str(cible)] = mien
    sauve.mkdir(parents=True, exist_ok=True)
    manifeste.write_text(json.dumps(sorted(maintenant)))
    return corresp


def tout_restaurer(sources):
    """Remet tous les originaux dans les sources de SoH (ex. pour revenir au jeu normal avant de recompiler)."""
    s = _src(sources)
    sauve = s / SAUVEGARDE
    manifeste = sauve / "fichiers.json"
    n = 0
    for rel in (json.loads(manifeste.read_text()) if manifeste.exists() else []):
        if (sauve / rel).exists():
            shutil.copy(sauve / rel, s / rel)
            (sauve / rel).unlink()
            n += 1
    if manifeste.exists():
        manifeste.unlink()
    return n
