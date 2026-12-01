"""Données de référence embarquées (donnees/), pour que SohModder marche SANS les sources de SoH.

Si les sources de SoH sont présentes (réglage sources_soh), on les lit directement ; sinon on utilise les
fichiers pré-calculés de donnees/ (générés ici avec : python3 -m sohmod.donnees <sources de SoH>).
"""
import gzip
import json
import sys
from functools import lru_cache
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent.parent / "donnees"


def sources_ok(sources):
    return bool(sources) and (Path(sources).expanduser() / "soh/include/tables/actor_table.h").exists()


@lru_cache(maxsize=None)
def tables():
    f = DOSSIER / "tables.json"
    return json.loads(f.read_text()) if f.exists() else {}


@lru_cache(maxsize=None)
def textures(version):
    f = DOSSIER / f"textures_{version}.json.gz"
    return json.loads(gzip.decompress(f.read_bytes())) if f.exists() else {}


def generer(sources):
    """Pré-calcule toutes les données depuis les sources de SoH."""
    from . import config, creation, debug, scenes
    DOSSIER.mkdir(exist_ok=True)
    yml = Path(sources).expanduser() / "soh/assets/yml"
    for v in sorted(p.name for p in yml.iterdir() if p.is_dir()):
        infos = config.textures_yml(str(yml / v))
        compact = {k: {"format": i.get("format"), "width": i.get("width"), "height": i.get("height"),
                       "tlut_chemin": i.get("tlut_chemin")} for k, i in infos.items()}
        (DOSSIER / f"textures_{v}.json.gz").write_bytes(gzip.compress(json.dumps(compact).encode()))
        print("textures", v, len(compact))
    num, obj_acteur, obj_num = scenes.table_acteurs(sources)
    t = {
        "acteurs": {str(k): v for k, v in num.items()},
        "objet_acteur": obj_acteur,
        "objets": obj_num,
        "objets_a_donner": scenes.objets_a_donner(sources),
        "entrees": debug.entrees(sources),
        "emplacements": {e: creation.entree_emplacement(sources, e) for e in creation.EMPLACEMENTS},
        "dialogues": {nom: scenes.dialogues_bruts(sources, nom) for nom in set(num.values())},
    }
    (DOSSIER / "tables.json").write_text(json.dumps(t, ensure_ascii=False))
    print("tables : ok")


if __name__ == "__main__":
    generer(sys.argv[1] if len(sys.argv) > 1 else "~/Documents/Zelda/soh")
