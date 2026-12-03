"""Paquet joueur : zip <nom>-<version>.zip (mod .o2r, LISEZMOI.txt, reglages_conseilles.json, captures)."""
import json
import zipfile
from pathlib import Path

from . import reglages_soh as R

FICHE = "fiche.json"


def charger_fiche(projet):
    f = Path(projet.dossier) / FICHE
    base = {"titre": projet.conf.get("nom", Path(projet.dossier).name), "auteur": "", "version": "1.0",
            "description": "", "captures": []}
    if f.exists():
        try:
            base.update(json.loads(f.read_text(encoding="utf-8")))
        except ValueError:
            pass
    return base


def sauver_fiche(projet, fiche):
    (Path(projet.dossier) / FICHE).write_text(json.dumps(fiche, indent=2, ensure_ascii=False), encoding="utf-8")


def a_des_scripts(projet):
    s = Path(projet.dossier) / "scripts"
    return s.is_dir() and any(s.glob("*.cpp"))


def contenu_du_mod(projet):
    d = Path(projet.dossier)
    lignes = []
    for sous, txt in (("textures", "textures modifiées"), ("textes", "fichiers de textes"), ("sons", "sons remplacés"),
                      ("modeles", "modèles 3D"), ("scenes", "scènes"), ("musiques", "musiques"), ("scripts", "scripts C++")):
        p = d / sous
        if p.is_dir():
            n = sum(1 for x in p.rglob("*") if x.is_file())
            if n:
                lignes.append(f"- {n} {txt}")
    return lignes or ["- (contenu non détaillé)"]


def lisezmoi(projet, fiche, reglages):
    t = [f"{fiche['titre']} - version {fiche['version']}" + (f", par {fiche['auteur']}" if fiche["auteur"] else ""), "=" * 50, ""]
    if fiche["description"]:
        t += [fiche["description"], ""]
    t += ["INSTALLATION",
          "1. Il te faut Ship of Harkinian (SoH) avec ta propre copie d'Ocarina of Time déjà installée dans SoH.",
          f"2. Copie le fichier {projet.conf['nom']}.o2r dans le dossier « mods » de SoH (à côté de soh.exe / soh.elf ;",
          "   crée le dossier s'il n'existe pas).",
          "3. Lance SoH. Dans le menu (touche Échap), onglet « Mods » ou « Enhancements > Mods », vérifie que le mod est coché.",
          ""]
    if a_des_scripts(projet):
        t += ["ATTENTION : ce mod contient des scripts C++. Il ne marche qu'avec le SoH COMPILÉ avec ces scripts",
              "(demande à l'auteur le SoH prêt à jouer). Le .o2r seul ne suffit pas pour ces parties.", ""]
    t += ["CE QUE CONTIENT LE MOD"] + contenu_du_mod(projet) + [""]
    if reglages:
        t += ["RÉGLAGES CONSEILLÉS", "(fichier reglages_conseilles.json ; à cocher dans le menu de SoH, touche Échap)"]
        for k, v in sorted(reglages.items()):
            val = str(v)
            for _t, lst in R.CATALOGUE:
                for c, _l, typ, _d, ex, _a in lst:
                    if c == k and typ == 'choix':
                        val = next((t for kk, t in ex if kk == v), val)
            if _est_case(k):
                val = "coché" if v else "décoché"
            t.append(f"- {R.libelle(k)} : {val}  [{R.menu_de(k)}]")
        t.append("")
    return "\n".join(t) + "\n"


def _est_case(cvar):
    for _t, lst in R.CATALOGUE:
        for c, _l, typ, *_r in lst:
            if c == cvar:
                return typ == "case"
    return False


def fabriquer_paquet(projet, fiche, sortie_dir=None, reconstruire=True):
    """Renvoie le chemin du zip."""
    if reconstruire:
        o2r, _n, _a = projet.empaqueter(installer=False)
    else:
        o2r = Path(projet.dossier) / f"{projet.conf['nom']}.o2r"
        if not o2r.exists():
            raise FileNotFoundError(f"{o2r.name} n'existe pas encore : fabrique le mod d'abord.")
    reglages = R.charger_reglages_mod(projet)
    nom = f"{fiche['titre']}-{fiche['version']}".replace(" ", "_").replace("/", "_")
    zp = Path(sortie_dir or projet.dossier) / f"{nom}.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(o2r, o2r.name)
        z.writestr("LISEZMOI.txt", lisezmoi(projet, fiche, reglages))
        z.writestr("reglages_conseilles.json", json.dumps(reglages, indent=2, ensure_ascii=False, sort_keys=True))
        for c in fiche.get("captures", []):
            p = Path(c)
            if not p.is_absolute():
                p = Path(projet.dossier) / c
            if p.exists():
                z.write(p, f"captures/{p.name}")
    return zp
