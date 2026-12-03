"""Filtres de textures : un même effet (sombre, sépia, « monde des ombres »…) sur tout un ensemble de textures.

- Les PNG sont écrits dans <projet>/textures/<chemin>.<format>.png (comme les textures dessinées à la main).
- Textures à palette (ci4/ci8) : le filtre est appliqué à la PALETTE (les numéros de couleurs ne bougent pas) ; comme une
  palette est souvent partagée par plusieurs textures, celles qui la partagent sont filtrées aussi (sinon elles auraient
  des couleurs incohérentes). Un filtre « pixels plus gros » agit, lui, sur les numéros de couleurs.
- <projet>/filtres.json garde la liste des textures créées par chaque filtre (+ la sauvegarde de ce qu'elles remplacent),
  pour pouvoir annuler sans toucher aux textures retouchées à la main depuis.
"""
import hashlib
import json
import re
import shutil
import time
from pathlib import Path

import numpy as np
from PIL import Image

from . import textures

FICHIER = "filtres.json"
DOSSIER_SAUVE = ".filtres"

PARAMS0 = {"lum": 0, "contraste": 0, "sat": 0, "teinte": 0, "sepia": 0, "inverser": False, "pixel": 1,
           "voile": [255, 255, 255], "voile_pct": 0}

PRESETS = {
    "Crépuscule": {"lum": -18, "contraste": 8, "sat": 10, "voile": [255, 130, 50], "voile_pct": 28},
    "Monde des ombres": {"lum": -22, "contraste": 12, "sat": -75, "voile": [110, 40, 170], "voile_pct": 42},
    "Sépia (vieille photo)": {"sepia": 100, "contraste": 5},
    "Nuit froide": {"lum": -30, "sat": -20, "voile": [40, 70, 190], "voile_pct": 35},
    "Couleurs éclatantes": {"sat": 60, "contraste": 15},
    "Négatif (inversé)": {"inverser": True},
    "Pixels plus gros (x2)": {"pixel": 2},
    "Pixels géants (x4)": {"pixel": 4},
    "Arc-en-ciel (teinte décalée)": {"teinte": 120},
}


def params(**kw):
    p = json.loads(json.dumps(PARAMS0))
    p.update(kw)
    return p


def est_neutre(p):
    q = {**PARAMS0, **p}
    return (q["lum"] == 0 and q["contraste"] == 0 and q["sat"] == 0 and q["teinte"] == 0 and q["sepia"] == 0
            and not q["inverser"] and q["pixel"] <= 1 and q["voile_pct"] == 0)


def resume(p):
    p = {**PARAMS0, **p}
    morceaux = []
    for cle, txt in (("lum", "luminosité"), ("contraste", "contraste"), ("sat", "saturation"), ("teinte", "teinte"),
                     ("sepia", "sépia"), ("voile_pct", "voile coloré")):
        if p[cle]:
            morceaux.append(f"{txt} {p[cle]:+d}" if cle not in ("sepia", "voile_pct") else f"{txt} {p[cle]} %")
    if p["inverser"]:
        morceaux.append("inversé")
    if p["pixel"] > 1:
        morceaux.append(f"pixels x{p['pixel']}")
    return ", ".join(morceaux) or "aucun effet"


# ------------------------------------------------------------------ l'effet sur des couleurs
def couleurs(arr, p):
    """arr : tableau (..., 4) uint8 RGBA -> même forme, filtré (l'alpha ne change pas)"""
    p = {**PARAMS0, **p}
    a = np.asarray(arr, dtype=np.uint8)
    forme = a.shape
    a = a.reshape(-1, 1, 4)
    rgb = a[..., :3]
    if p["teinte"]:
        hsv = np.array(Image.fromarray(np.ascontiguousarray(rgb)).convert("HSV"))
        hsv[..., 0] = ((hsv[..., 0].astype(int) + int(round(p["teinte"] * 256 / 360))) % 256).astype(np.uint8)
        rgb = np.array(Image.fromarray(hsv, "HSV").convert("RGB"))
    x = rgb.astype(np.float32)
    gris = (x[..., 0] * .299 + x[..., 1] * .587 + x[..., 2] * .114)[..., None]
    if p["sat"]:
        x = gris + (x - gris) * (1 + p["sat"] / 100.0)
    if p["sepia"]:
        s = p["sepia"] / 100.0
        g = (x[..., 0] * .299 + x[..., 1] * .587 + x[..., 2] * .114)[..., None]
        sep = np.concatenate([g * 1.07, g * 0.88, g * 0.66], -1)
        x = x * (1 - s) + sep * s
    if p["contraste"]:
        x = (x - 128) * (1 + p["contraste"] / 100.0) + 128
    if p["lum"]:
        x = x + p["lum"] * 2.55
    if p["voile_pct"]:
        v = np.array(p["voile"], np.float32)
        t = p["voile_pct"] / 100.0
        # voile « multiplié » : garde les ombres et les détails (l'orange d'un crépuscule, le violet des ombres)
        x = x * (1 - t) + (x * v / 255.0) * t * 1.15 + v * t * 0.12
    if p["inverser"]:
        x = 255 - x
    out = np.concatenate([np.clip(x, 0, 255), a[..., 3:].astype(np.float32)], -1)
    return np.rint(out).astype(np.uint8).reshape(forme)


def gros_pixels(arr, k):
    """réduit puis agrandit par blocs de k (arr : H x W [x C])"""
    if k <= 1:
        return arr
    h, w = arr.shape[:2]
    pet = arr[::k, ::k]
    return np.repeat(np.repeat(pet, k, 0), k, 1)[:h, :w]


# ------------------------------------------------------------------ choix des textures
def _est_palette(nom, tluts):
    return nom in tluts or "TLUT" in nom.split("/")[-1]


def choisir(projet, mode, valeur="", annuler=None):
    """mode : tout | lieu (nom de scène) | objet (object_xxx) | recherche (morceau de nom). -> liste de noms triés"""
    A = projet.archive_vue
    tluts = {v.get("tlut_chemin") for v in projet.infos_textures.values() if v.get("tlut_chemin")}
    if mode == "tout":
        noms = A.noms("")
    elif mode == "lieu":
        from . import scenes
        salles = scenes.scenes(A).get(valeur) or []
        pref = salles[0].rsplit("/", 1)[0] + "/" if salles else f"scenes/shared/{valeur}/"
        noms = A.noms(pref)
    elif mode == "objet":
        noms = A.noms(f"objects/{valeur}/")
    else:
        v = valeur.lower().strip()
        noms = [n for n in A.noms("") if v and v in n.lower()]
    out = []
    for n in noms:
        if annuler and annuler():
            break
        if _est_palette(n, tluts):
            continue
        e = A.entete(n)
        if e and e.nom_type == "Texture":
            out.append(n)
    return sorted(out)


def echantillons(noms, projet, n=6):
    """n textures variées (formats différents) pour l'aperçu avant/après"""
    A = projet.archive_vue
    par_fmt = {}
    for nom in noms[:3000]:
        fmt = textures.lire_ressource(A.lire(nom))[0]
        par_fmt.setdefault(fmt, []).append(nom)
    out = []
    while len(out) < n and any(par_fmt.values()):
        for fmt in sorted(par_fmt):
            if par_fmt[fmt] and len(out) < n:
                L = par_fmt[fmt]
                out.append(L.pop(len(L) // 2 if len(out) % 2 else 0))
    return out


# ------------------------------------------------------------------ une texture
def png_existant(projet, nom):
    d = projet.dossier / "textures" / (nom.rsplit("/", 1)[0] if "/" in nom else "")
    base = nom.split("/")[-1]
    return [f for f in sorted(d.glob("*.png")) if re.fullmatch(re.escape(base) + r"\.(rgba32|rgba16|ci4|ci8|i4|i8|ia4|ia8|ia16)\.png", f.name)]


def _palette_rgba(im):
    pal = list(im.getpalette() or [])[:768]
    pal += [0] * (768 - len(pal))
    rgb = np.array(pal, np.uint8).reshape(256, 3)
    al = np.full(256, 255, np.uint8)
    t = im.info.get("transparency")
    if isinstance(t, (bytes, bytearray)):
        al[:len(t)] = np.frombuffer(bytes(t), np.uint8)
    elif isinstance(t, int):
        al[t] = 0
    return np.concatenate([rgb, al[:, None]], 1)


def _source(projet, nom, ecraser):
    """-> (format, image PIL source, existant ou None) ; None si on doit sauter"""
    A = projet.archive_vue
    fmt0, w, h, brut = textures.lire_ressource(A.lire(nom))
    ex = png_existant(projet, nom)
    if ex:
        if not ecraser:
            return None
        fmt = ex[0].name[len(nom.split("/")[-1]) + 1:-4]
        im = Image.open(ex[0])
        im.load()
        return fmt, im, ex[0]
    pal = None
    if fmt0.startswith("ci"):
        tlut = projet.infos_textures.get(nom, {}).get("tlut_chemin")
        if tlut not in A:
            raise ValueError("palette introuvable")
        pal = textures.lire_ressource(A.lire(tlut))[3]
    return fmt0, textures.decoder(fmt0, w, h, brut, pal), None


def appliquer_image(fmt, im, p):
    """image source (décodée) -> image filtrée, dans le mode qu'il faut pour le PNG de ce format"""
    p = {**PARAMS0, **p}
    k = int(p["pixel"])
    if fmt.startswith("ci"):
        if im.mode != "P":
            raise ValueError("texture à palette sans palette")
        idx = gros_pixels(np.array(im, np.uint8), k)
        pal = couleurs(_palette_rgba(im), {**p, "pixel": 1})
        out = Image.fromarray(idx, "P")
        out.putpalette(pal[:, :3].reshape(-1).tolist())
        out.info["transparency"] = bytes(pal[:, 3].tolist())
        return out
    rgba = np.array(im.convert("RGBA"))
    rgba = couleurs(gros_pixels(rgba, k), {**p, "pixel": 1})
    out = Image.fromarray(rgba, "RGBA")
    if fmt.startswith("ia"):
        return out.convert("LA")
    if fmt.startswith("i"):
        return out.convert("L")
    return out


def apercu(projet, nom, p, ecraser=True):
    """-> (avant, après) en RGBA, pour l'aperçu à l'écran"""
    r = _source(projet, nom, ecraser)
    if r is None:
        r = _source(projet, nom, True)
    fmt, im, _ = r
    if fmt.startswith("ci") and im.mode != "P":
        raise ValueError("palette")
    return im.convert("RGBA"), appliquer_image(fmt, im, p).convert("RGBA")


# ------------------------------------------------------------------ journal
def charger_journal(projet):
    f = projet.dossier / FICHIER
    if f.exists():
        try:
            return json.loads(f.read_text()).get("filtres", [])
        except ValueError:
            return []
    return []


def _ecrire_journal(projet, L):
    f = projet.dossier / FICHIER
    if L:
        f.write_text(json.dumps({"filtres": L}, indent=1, ensure_ascii=False))
    else:
        f.unlink(missing_ok=True)


def _sha(f):
    return hashlib.sha1(Path(f).read_bytes()).hexdigest()


def appliquer(projet, noms, p, titre, ecraser=False, progres=None, annuler=None):
    """Filtre les textures `noms`. -> dict {"faites": n, "sautees": [(nom, raison)], "liees": n, "id": ...}"""
    A = projet.archive_vue
    infos = projet.infos_textures
    noms = list(dict.fromkeys(noms))
    # textures à palette : celles qui partagent la même palette sont filtrées ensemble
    partage = {}
    for n, v in infos.items():
        if v.get("tlut_chemin"):
            partage.setdefault(v["tlut_chemin"], []).append(n)
    liees = 0
    ajout = []
    deja = set(noms)
    for n in list(noms):
        t = infos.get(n, {}).get("tlut_chemin")
        for s in partage.get(t, []) if t else []:
            if s not in deja and s in A:
                deja.add(s)
                ajout.append(s)
    noms += ajout
    liees = len(ajout)
    sautees, faites = [], {}
    fid = time.strftime("%Y%m%d-%H%M%S") + "-" + hashlib.sha1(str(time.time_ns()).encode()).hexdigest()[:4]
    sauve_dir = projet.dossier / DOSSIER_SAUVE / fid
    # une palette partagée avec une texture déjà retouchée (non cochée) : on laisse tout le groupe
    bloques = set()
    if not ecraser:
        for t, L in partage.items():
            if any(png_existant(projet, n) for n in L if n in A) and any(n in deja for n in L):
                bloques.add(t)
    for i, nom in enumerate(noms):
        if annuler and annuler():
            break
        if progres:
            progres(i, len(noms), nom)
        try:
            t = infos.get(nom, {}).get("tlut_chemin")
            if t in bloques and nom in deja:
                sautees.append((nom, "palette partagée avec une texture que tu as déjà retouchée"))
                continue
            r = _source(projet, nom, ecraser)
            if r is None:
                sautees.append((nom, "déjà modifiée à la main (case non cochée)"))
                continue
            fmt, im, ex = r
            fmt0, w, h, _ = textures.lire_ressource(A.lire(nom))
            if fmt.startswith("ci") and not t:
                sautees.append((nom, "palette inconnue"))
                continue
            out = appliquer_image(fmt, im, p)
            avant = textures.encoder(im, fmt)
            if fmt.startswith("ci"):
                if textures.encoder(out, fmt) == avant and textures.palette_rgba16(out, 256) == textures.palette_rgba16(im, 256):
                    sautees.append((nom, "aucun changement"))
                    continue
            elif textures.encoder(out, fmt) == avant:
                sautees.append((nom, "aucun changement (texture sans couleur)"))
                continue
            dest = projet.dossier / "textures" / f"{nom}.{fmt}.png"
            sauvegarde = None
            if ex:
                sauvegarde = (sauve_dir / (nom.replace("/", "__") + ".png"))
                sauvegarde.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ex, sauvegarde)
                if ex != dest:
                    ex.unlink()
            textures.sauver_png(out, dest)
            faites[nom] = {"fichier": dest.relative_to(projet.dossier).as_posix(), "sha": _sha(dest),
                           "sauvegarde": sauvegarde.relative_to(projet.dossier).as_posix() if sauvegarde else None,
                           "ancien": ex.relative_to(projet.dossier).as_posix() if ex else None}
        except Exception as e:  # une texture illisible ne bloque pas les autres
            sautees.append((nom, f"erreur : {e}"))
    if faites:
        L = charger_journal(projet)
        L.append({"id": fid, "nom": titre, "date": time.strftime("%d/%m/%Y %H:%M"), "params": p, "textures": faites})
        _ecrire_journal(projet, L)
    return {"faites": len(faites), "sautees": sautees, "liees": liees, "id": fid if faites else None}


def annuler_filtre(projet, fid):
    """-> (retirées, gardées) : gardées = textures retouchées depuis (on n'y touche pas)"""
    L = charger_journal(projet)
    f = next((x for x in L if x["id"] == fid), None)
    if not f:
        return 0, []
    retirees, gardees = 0, []
    for nom, t in f["textures"].items():
        png = projet.dossier / t["fichier"]
        if not png.exists():
            continue
        if _sha(png) != t["sha"]:
            gardees.append(nom)
            continue
        png.unlink()
        retirees += 1
        if t.get("sauvegarde"):
            s = projet.dossier / t["sauvegarde"]
            if s.exists():
                dest = projet.dossier / (t.get("ancien") or t["fichier"])
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(s, dest)
    if not gardees:
        shutil.rmtree(projet.dossier / DOSSIER_SAUVE / fid, ignore_errors=True)
    _ecrire_journal(projet, [x for x in L if x["id"] != fid])
    return retirees, gardees
