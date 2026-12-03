"""« 🔍 Revue du jeu » : pour chaque lieu du jeu (et chaque lieu du mod), ce que ton mod y change."""
import json
import re
from pathlib import Path

from . import scenes as S


def _cle(c):
    return (c.get("id"), round(c.get("x", 0)), round(c.get("y", 0)), round(c.get("z", 0)), round(c.get("rx", 0)), round(c.get("ry", 0)),
            round(c.get("rz", 0)), c.get("params"))


def _scene_de_dossier(d):
    """dossier de couche scenes/<scène>/<salle> -> nom de scène (spot04, sohmod_x)"""
    n = d.parent.name
    return n[:-len("_scene")] if n.endswith("_scene") else n


def lire_modifs(projet):
    """-> {scène: {"acteurs": +/-..., "decors": n, "geometrie": n, "sorties": bool, "salles": {...}}} d'après les fichiers du projet"""
    racine = projet.dossier / "scenes"
    out = {}
    if not racine.is_dir():
        return out
    A = projet.archive_vue
    for info in sorted(racine.rglob("couche.json")):
        d = info.parent
        sc = _scene_de_dossier(d)
        m = out.setdefault(sc, {"ajoutes": 0, "retires": 0, "decors": 0, "geometrie": 0, "sorties": 0, "dossiers": []})
        m["dossiers"].append(d.name)
        try:
            ress = json.loads(info.read_text())["ressource"]
        except (ValueError, KeyError):
            continue
        acteurs = S.acteurs_du_mod(d)
        if acteurs is not None and ress in A:
            try:
                orig = S.contenu(A, ress)[0]
                a, b = [_cle(x) for x in acteurs], [_cle(x) for x in orig]
                m["ajoutes"] += sum(1 for x in a if x not in b)
                m["retires"] += sum(1 for x in b if x not in a)
            except Exception:
                pass
        mf = d / "monde.json"
        if mf.exists():
            try:
                m["decors"] += len(json.loads(mf.read_text()).get("decors", []))
            except ValueError:
                pass
        if (d / "modele.modif.json").exists():
            m["geometrie"] += 1
    for f in racine.rglob("sorties.json"):
        try:
            sc = json.loads(f.read_text())["ressource"].split("/")[-1].replace("_scene", "")
            out.setdefault(sc, {"ajoutes": 0, "retires": 0, "decors": 0, "geometrie": 0, "sorties": 0, "dossiers": []})["sorties"] = 1
        except (ValueError, KeyError):
            pass
    return out


def textures_par_scene(projet):
    """{scène: nombre de PNG de textures dont le chemin désigne cette scène}"""
    racine = projet.dossier / "textures"
    out = {}
    if not racine.is_dir():
        return out
    for png in racine.rglob("*.png"):
        rel = png.relative_to(racine).as_posix()
        m = re.match(r"scenes/[^/]+/(\w+?)(?:_scene)?/", rel)
        if m:
            out[m.group(1)] = out.get(m.group(1), 0) + 1
    return out


def tableau(projet):
    """-> liste de lignes (dict) : tous les lieux du jeu + ceux du mod"""
    from . import lieux as L
    A = projet.archive_vue
    scenes = S.scenes(A)
    nl = L.noms_lieux(projet)
    modifs = lire_modifs(projet)
    tex = textures_par_scene(projet)
    mes_lieux = L.charger_tous(projet)
    lignes = []
    for sc in sorted(scenes, key=lambda s: (not s.startswith("sohmod_"), s not in S.NOMS_SCENES, S.nom_scene(s, nl).lower())):
        m = modifs.get(sc, {})
        l = {"scene": sc, "nom": S.nom_scene(sc, nl), "salles": len(scenes[sc]), "mon_lieu": sc.startswith("sohmod_"),
             "acteurs": "", "decors": m.get("decors", 0), "geometrie": m.get("geometrie", 0), "sorties": m.get("sorties", 0),
             "textures": tex.get(sc, 0), "details": []}
        if m.get("ajoutes") or m.get("retires"):
            l["acteurs"] = f"+{m.get('ajoutes', 0)} / −{m.get('retires', 0)}"
            l["details"].append(f"acteurs : {m.get('ajoutes', 0)} ajoutés ou déplacés, {m.get('retires', 0)} retirés ou déplacés")
        if l["decors"]:
            l["details"].append(f"{l['decors']} décor(s) ajouté(s) (Monde 3D)")
        if l["geometrie"]:
            l["details"].append(f"géométrie modifiée dans {l['geometrie']} salle(s)")
        if l["sorties"]:
            l["details"].append("sorties redirigées")
        if l["textures"]:
            l["details"].append(f"{l['textures']} texture(s) de la scène")
        if l["mon_lieu"]:
            sl = sc[len("sohmod_"):]
            exp = L.exporte(projet, sl) if sl in mes_lieux else None
            l["details"].append("ton lieu" + (f" : {len(exp.get('sorties', []))} sortie(s), {len(exp.get('departs', []))} départ(s)" if exp else " (pas encore exporté)"))
            if exp:
                l["sorties"] = len(exp.get("sorties", []))
                l["acteurs"] = str(sum(len(s.get("acteurs", [])) for s in exp.get("salles", []))) or ""
        l["modifie"] = l["mon_lieu"] or bool(l["acteurs"] or l["decors"] or l["geometrie"] or l["sorties"] or l["textures"])
        lignes.append(l)
    return lignes
