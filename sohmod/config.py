"""Infos tirées des configs d'extraction de SoH (soh/soh/assets/yml/<version>/**.yml) :
pour chaque texture, son format, sa taille et sa palette (TLUT) éventuelle."""
import re
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=None)
def textures_yml(dossier_yml):
    """chemin de ressource -> dict(format, width, height, tlut=chemin de la palette ou None)"""
    racine = Path(dossier_yml)
    infos, par_offset = {}, {}
    for f in racine.rglob("*.yml"):
        base = f.relative_to(racine).with_suffix("").as_posix()
        cle, info = None, {}

        def fermer():
            if cle and info.get("type") == "TEXTURE":
                chemin = f"{base}/{cle}"
                infos[chemin] = dict(info, fichier=base)
                if "offset" in info:
                    par_offset[(base, int(info["offset"], 16))] = chemin

        for ligne in f.read_text(errors="replace").splitlines():
            m = re.match(r"^([A-Za-z_]\w*):\s*$", ligne)
            if m:
                fermer()
                cle, info = m.group(1), {}
                continue
            m = re.match(r"^\s+(\w+):\s*(\S+)", ligne)
            if m and cle:
                info[m.group(1)] = m.group(2)
        fermer()
    for chemin, info in infos.items():
        t = info.get("tlut")
        info["tlut_chemin"] = par_offset.get((info["fichier"], int(t, 16))) if t else None
    return infos
