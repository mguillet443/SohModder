"""« 🩺 Vérifier mon mod » : diagnostic complet d'un projet, sans lancer le jeu.

diagnostiquer(projet, progres) -> liste de problèmes (dict) :
    gravite   "erreur" (❌) | "avert" (⚠️) | "conseil" (💡)
    categorie "Textures", "Textes", "Sons", "Modèles", "Lieux", "Scènes", "Projet"
    titre, detail   en français
    onglet    onglet à ouvrir (ou None)
    action    (nom, {arguments}) si « Réparer » est possible, sinon None
reparer(projet, probleme) -> phrase décrivant ce qui a été fait.
"""
import difflib
import json
import re
import unicodedata
import wave
from pathlib import Path

from . import scenes as S
from . import textes as T
from . import textures as TX

ICONES = {"erreur": "❌", "avert": "⚠️", "conseil": "💡"}
ORDRE = {"erreur": 0, "avert": 1, "conseil": 2}
FORMATS = "rgba32|rgba16|ci4|ci8|i4|i8|ia4|ia8|ia16"
MAX_LIGNES, MAX_LARGEUR = 4, 40
EQUIV = ({"ci8", "i8"}, {"ci4", "i4"})
DEFAUT_SOURCES = "~/Documents/Zelda/soh"


def _p(gravite, categorie, titre, detail, onglet=None, action=None):
    return {"gravite": gravite, "categorie": categorie, "titre": titre, "detail": detail, "onglet": onglet, "action": action}


# ===================================================================== textures
def _suggestion(A, nom):
    fin = nom.split("/")[-1]
    for prefixe in ("/".join(nom.split("/")[:2]) + "/", nom.split("/")[0] + "/"):
        for n in A.noms(prefixe):
            if n.endswith("/" + fin):
                return n
    ressemblants = difflib.get_close_matches(nom, A.noms(nom.split("/")[0] + "/"), n=1, cutoff=0.85)
    return ressemblants[0] if ressemblants else None


def verifier_textures(projet, A, out):
    racine = projet.dossier / "textures"
    if not racine.is_dir():
        return
    for png in sorted(racine.rglob("*.png")):
        rel = png.relative_to(racine).as_posix()
        m = re.match(rf"^(.*)\.({FORMATS})\.png$", rel)
        if not m:
            m2 = re.match(rf"^(.*)\.({FORMATS})\.png$", rel, re.I)
            if m2:
                out.append(_p("erreur", "Textures", f"{rel} : format en majuscules",
                              "Le format doit être écrit en minuscules (ex. .rgba16.png).", "Textures",
                              ("renommer_texture", {"de": rel, "vers": f"{m2.group(1)}.{m2.group(2).lower()}.png"})))
                continue
            nom = re.sub(r"\.png$", "", rel)
            if nom in A:
                try:
                    fmt0 = TX.lire_ressource(A.lire(nom))[0]
                    out.append(_p("erreur", "Textures", f"{rel} : le format manque dans le nom",
                                  f"Le nom doit être « {nom}.{fmt0}.png » : sinon le jeu ignore ton image.", "Textures",
                                  ("renommer_texture", {"de": rel, "vers": f"{nom}.{fmt0}.png"})))
                    continue
                except Exception:
                    pass
            out.append(_p("erreur", "Textures", f"{rel} : nom incorrect",
                          "Le nom attendu est <chemin de la texture>.<format>.png (ex. objects/x/y.rgba16.png).", "Textures"))
            continue
        nom, fmt = m.groups()
        if nom not in A:
            sug = _suggestion(A, nom)
            if sug:
                out.append(_p("erreur", "Textures", f"{rel} : chemin inexistant",
                              f"Cette texture n'existe pas dans le jeu. Tu voulais sans doute « {sug} ».", "Textures",
                              ("renommer_texture", {"de": rel, "vers": f"{sug}.{fmt}.png"})))
            else:
                out.append(_p("conseil", "Textures", f"{rel} : nouvelle texture",
                              "Ce chemin n'existe pas dans le jeu : la texture ne sera utilisée que si un décor ou un script la réclame.",
                              "Textures"))
            continue
        try:
            fmt0, w0, h0, _ = TX.lire_ressource(A.lire(nom))
            from PIL import Image
            with Image.open(png) as im:
                w, h, mode = im.width, im.height, im.mode
        except Exception as e:
            out.append(_p("erreur", "Textures", f"{rel} : image illisible", str(e)[:150], "Textures"))
            continue
        if (w, h) != (w0, h0):
            out.append(_p("avert", "Textures", f"{rel} : taille {w}×{h} au lieu de {w0}×{h0}",
                          "Le jeu l'afficherait étiré ou déformé. « Réparer » redimensionne l'image à la bonne taille.", "Textures",
                          ("adapter_texture", {"fichier": rel, "nom": nom})))
        elif fmt0 != fmt and {fmt0, fmt} not in EQUIV:
            out.append(_p("avert", "Textures", f"{rel} : format {fmt} au lieu de {fmt0}",
                          "Le format de la texture d'origine est différent. « Réparer » convertit ton image au format du jeu.", "Textures",
                          ("adapter_texture", {"fichier": rel, "nom": nom})))
        elif fmt.startswith("ci") and mode != "P":
            out.append(_p("conseil", "Textures", f"{rel} : couleurs normales au lieu d'une palette",
                          "Pas grave : SohModder la reconvertit avec la palette d'origine à la fabrication.", "Textures"))


# ===================================================================== textes
def _blocs(texte):
    """-> [(en-tête sans '=== ', [lignes du corps])] ; le texte avant le premier === est ignoré"""
    blocs = []
    for l in texte.split("\n"):
        if l.startswith("=== "):
            blocs.append([l[4:], []])
        elif blocs:
            blocs[-1][1].append(l)
    if blocs and blocs[-1][1] and blocs[-1][1][-1] == "":
        blocs[-1][1].pop()
    return blocs


def _assembler(blocs):
    return "".join(f"=== {t}\n" + "\n".join(c) + "\n" for t, c in blocs)


_REMPL = {"œ": "oe", "Œ": "Oe", "«": '"', "»": '"', "“": '"', "”": '"', "‘": "'", "’": "'", "…": "...", "–": "-", "—": "-",
          " ": " ", " ": " ", "\t": "  "}


def nettoyer_caracteres(texte):
    """remplace ce que le jeu ne sait pas afficher par l'équivalent le plus proche (accents inconnus -> lettre simple)"""
    sortie, i = [], 0
    for jeton in re.split(r"(\{[^}]*\}|\[[A-Za-z-]+\])", texte):
        if jeton.startswith(("{", "[")) and (jeton.endswith(("}", "]"))) and len(jeton) > 2:
            sortie.append(jeton)
            continue
        for c in jeton:
            if c == "\n" or 0x20 <= ord(c) < 0x7F or c in T.INVERSE:
                sortie.append(c)
            elif c in _REMPL:
                sortie.append(_REMPL[c])
            else:
                base = "".join(x for x in unicodedata.normalize("NFKD", c) if not unicodedata.combining(x))
                sortie.append(base if base and all(0x20 <= ord(x) < 0x7F for x in base) else "?")
    return "".join(sortie)


_CASSURE = re.compile(r"(\{BOX_BREAK(?:_DELAYED:[^}]*)?\}\n?)")


def _visible(ligne):
    return len(re.sub(r"\{[^}]*\}", "", re.sub(r"\[[A-Za-z-]+\]", "X", ligne)))


def decouper_bulles(corps):
    """corps (texte du message) -> corps où aucune bulle n'a plus de MAX_LIGNES lignes"""
    morceaux = _CASSURE.split(corps)
    for k in range(0, len(morceaux), 2):
        lignes = morceaux[k].split("\n")
        if len(lignes) > MAX_LIGNES:
            groupes = ["\n".join(lignes[i:i + MAX_LIGNES]) for i in range(0, len(lignes), MAX_LIGNES)]
            morceaux[k] = "{BOX_BREAK}\n".join(groupes)
    return "".join(morceaux)


def verifier_textes(projet, A, out):
    dossier = projet.dossier / "textes"
    if not dossier.is_dir():
        return
    for f in sorted(dossier.glob("*.txt")):
        rel = f"textes/{f.name}"
        try:
            blocs = _blocs(f.read_text())
        except (OSError, UnicodeDecodeError) as e:
            out.append(_p("erreur", "Textes", f"{rel} : fichier illisible", str(e)[:120], "Textes"))
            continue
        connus = set()
        if f.stem in ("fra", "nes", "ger"):
            try:
                from .projet import LANGUES
                ch = f"text/{LANGUES[f.stem]}/{LANGUES[f.stem]}"
                connus = {m[0] for m in T.lire_ressource(A.lire(ch))}
            except Exception:
                connus = set()
        vus = set()
        mauvais_car = []
        for tete, corps_l in blocs:
            corps = "\n".join(corps_l)
            parts = tete.split()
            try:
                ident = int(parts[0], 16)
            except (ValueError, IndexError):
                out.append(_p("erreur", "Textes", f"{rel} : numéro de message illisible « {tete[:30]} »",
                              "Un message commence par « === 0x1234 BLUE BOTTOM ».", "Textes"))
                continue
            nom = f"{f.name} 0x{ident:04X}"
            if ident in vus:
                out.append(_p("avert", "Textes", f"{nom} : message en double", "Le dernier remplace les précédents.", "Textes"))
            vus.add(ident)
            if connus and ident not in connus:
                out.append(_p("conseil", "Textes", f"{nom} : nouveau message (id inconnu du jeu)",
                              "Ce numéro n'existe pas dans le jeu : aucun personnage ne l'affichera tant qu'un script ou un TEXTID ne l'appelle pas.",
                              "Textes"))
            try:
                T.encoder_message(corps, ident)
            except T.ErreurTexte as e:
                msg = str(e).split(" : ", 1)[-1]
                if "caractère impossible" in msg:
                    mauvais_car.append((nom, ident, msg))
                else:
                    out.append(_p("erreur", "Textes", f"{nom} : {msg[:70]}", f"Le jeu ne pourra pas lire ce message : {msg}", "Textes"))
                continue
            except Exception as e:
                out.append(_p("erreur", "Textes", f"{nom} : code de contrôle incorrect", str(e)[:120], "Textes"))
                continue
            for i, bulle in enumerate(_CASSURE.split(corps)[::2], 1):
                lignes = bulle.split("\n")
                if len(lignes) > MAX_LIGNES:
                    out.append(_p("avert", "Textes", f"{nom} : bulle {i} de {len(lignes)} lignes",
                                  f"Une bulle tient {MAX_LIGNES} lignes : le reste sortirait de l'écran. « Réparer » coupe en bulles de {MAX_LIGNES} lignes "
                                  "(ajoute {BOX_BREAK}).", "Textes", ("decouper_bulles", {"fichier": rel, "ident": ident})))
                larges = [l for l in lignes if _visible(l) > MAX_LARGEUR]
                if larges:
                    out.append(_p("avert", "Textes", f"{nom} : ligne trop large ({_visible(larges[0])} caractères)",
                                  f"Plus de {MAX_LARGEUR} caractères : la ligne risque de dépasser de la bulle. Passe à la ligne plus tôt.\n« {larges[0][:70]} »",
                                  "Textes"))
        for nom, ident, msg in mauvais_car:
            out.append(_p("erreur", "Textes", f"{nom} : caractère que le jeu ne sait pas afficher", msg +
                          "\n« Réparer » remplace les caractères impossibles (œ -> oe, « » -> \" ...) dans tout le fichier.", "Textes",
                          ("nettoyer_caracteres", {"fichier": rel})))
            break  # une seule ligne de rapport par fichier : la réparation les traite tous
        if len(mauvais_car) > 1:
            out[-1]["detail"] = f"{len(mauvais_car)} messages concernés. " + out[-1]["detail"]


# ===================================================================== sons
def verifier_sons(projet, A, out):
    dossier = projet.dossier / "sons"
    if not dossier.is_dir():
        return
    from . import sons
    noms = {n: c for n, c in sons.liste(A)}
    for f in sorted(dossier.glob("*.wav")):
        rel = f"sons/{f.name}"
        if f.stem not in noms:
            sug = difflib.get_close_matches(f.stem, list(noms), n=1, cutoff=0.6)
            out.append(_p("erreur", "Sons", f"{rel} : ce son n'existe pas dans le jeu",
                          "Le nom du fichier doit être exactement celui d'un son du jeu, sinon il ne sera jamais joué."
                          + (f"\nTu voulais peut-être « {sug[0]} »." if sug else ""), "Sons",
                          ("renommer_son", {"de": f.name, "vers": sug[0] + ".wav"}) if sug and not (dossier / (sug[0] + ".wav")).exists() else None))
            continue
        try:
            with wave.open(str(f)) as w:
                canaux, largeur, freq = w.getnchannels(), w.getsampwidth(), w.getframerate()
        except Exception as e:
            out.append(_p("erreur", "Sons", f"{rel} : WAV illisible", f"{e}. « Réparer » le reconvertit au bon format.", "Sons",
                          ("reconvertir_son", {"fichier": f.name})))
            continue
        cible = sons.frequence(A, noms[f.stem])
        if canaux != 1 or largeur != 2 or freq != cible:
            out.append(_p("avert", "Sons", f"{rel} : format différent du son d'origine",
                          f"Ton fichier : {canaux} canal, {largeur * 8} bits, {freq} Hz ; le jeu veut mono, 16 bits, {cible} Hz : le son serait trop aigu, grave ou rapide. "
                          "« Réparer » le convertit.", "Sons", ("reconvertir_son", {"fichier": f.name})))


# ===================================================================== modèles
def verifier_modeles(projet, A, out):
    racine = projet.dossier / "modeles"
    if not racine.is_dir():
        return
    for f in sorted(racine.rglob("modele.modif.json")):
        rel = f.parent.relative_to(racine).as_posix()
        if not (f.parent / "modele.json").exists():
            out.append(_p("avert", "Modèles", f"modeles/{rel} : modification orpheline",
                          "Il y a une modification (modele.modif.json) mais plus de modèle d'origine (modele.json) : "
                          "ré-ouvre le modèle dans l'onglet Modèles 3D. « Réparer » met cette modification de côté (renommée en .orphelin).",
                          "Modèles 3D", ("ecarter", {"fichier": str(f.relative_to(projet.dossier))})))
        try:
            m = json.loads(f.read_text())
        except ValueError:
            out.append(_p("erreur", "Modèles", f"modeles/{rel} : modele.modif.json illisible",
                          "Fichier abîmé : refais l'enregistrement depuis Blender.", "Modèles 3D"))
            continue
        absents = {s["ref"][0] for s in m.get("sommets", []) if s.get("ref") and s["ref"][0] not in A}
        if absents:
            out.append(_p("avert", "Modèles", f"modeles/{rel} : {len(absents)} ressource(s) inconnue(s) du jeu",
                          f"Ces sommets visent des ressources qui n'existent pas (ex. {sorted(absents)[0]}) : ils seront ignorés. "
                          "La modification vient peut-être d'une autre version de la ROM.", "Modèles 3D"))
        n_tri = sum(len(v.get("triangles", v)) if isinstance(v, dict) else len(v) for v in (m.get("libres") or {}).values())
        if n_tri > 3000:
            out.append(_p("avert", "Modèles", f"modeles/{rel} : {n_tri} triangles redessinés",
                          "C'est beaucoup pour un personnage ou un objet : le jeu risque de ramer.", "Modèles 3D"))
    # dossiers de modèle sans rien de modifié : simple remarque
    for f in sorted(racine.glob("*/*/modele.json")):
        if not (f.parent / "modele.modif.json").exists() and not list(f.parent.glob("*.blend")):
            out.append(_p("conseil", "Modèles", f"modeles/{f.parent.relative_to(racine).as_posix()} : modèle vide",
                          "Ce dossier ne contient rien d'utile (pas de .blend ni de modification).", "Modèles 3D"))


# ===================================================================== lieux
def verifier_lieux(projet, A, out):
    from . import lieux as L
    tous = L.charger_tous(projet)
    if not tous:
        return
    for sl, lieu in tous.items():
        nom = lieu.get("nom", sl)
        exp = L.exporte(projet, sl)
        if exp is None:
            out.append(_p("erreur", "Lieux", f"« {nom} » : jamais exporté",
                          "Ouvre le lieu dans Blender puis fais Ctrl+S (export) : sinon il n'existe pas dans le jeu.", "Mes lieux"))
            continue
        if not exp.get("departs"):
            out.append(_p("erreur", "Lieux", f"« {nom} » : pas de point de départ",
                          "Sans « Entrée », Link ne sait pas où apparaître. Ajoute un départ dans Blender.", "Mes lieux"))
        for z in exp.get("sorties", []):
            d = lieu.get("routes", {}).get(z["nom"]) or z.get("dest") or {}
            if not d.get("type"):
                out.append(_p("avert", "Lieux", f"« {nom} » : la sortie « {z['nom']} » ne mène nulle part",
                              "Elle emmène par défaut dans la Forêt Kokiri. « Réparer » le dit clairement (destination : Forêt Kokiri) ; "
                              "tu pourras la changer dans Mes lieux.", "Mes lieux", ("relier_sortie", {"lieu": sl, "sortie": z["nom"]})))
            elif d.get("type") == "lieu" and d.get("lieu") not in tous:
                out.append(_p("avert", "Lieux", f"« {nom} » : la sortie « {z['nom']} » mène à un lieu supprimé",
                              "« Réparer » la renvoie vers la Forêt Kokiri.", "Mes lieux", ("relier_sortie", {"lieu": sl, "sortie": z["nom"]})))
        if len(exp.get("sorties", [])) > L.MAX_SORTIES:
            out.append(_p("erreur", "Lieux", f"« {nom} » : {len(exp['sorties'])} sorties",
                          f"Le jeu n'en accepte que {L.MAX_SORTIES}.", "Mes lieux"))
        for s in exp.get("salles", []):
            nt = len(s.get("triangles", []))
            if nt > L.ALERTE_TRIANGLES_SALLE:
                out.append(_p("avert", "Lieux", f"« {nom} », {s.get('nom', 'salle')} : {nt} triangles",
                              f"Au-delà de {L.ALERTE_TRIANGLES_SALLE}, le jeu peut ramer (surtout si la salle est grande). "
                              "Coupe le lieu en plusieurs salles ou simplifie les décors dans Blender.", "Mes lieux"))
        sommets = set()
        for c in exp.get("collision", []):
            for tri in c.get("tris", []):
                for p in tri:
                    sommets.add(tuple(round(x) for x in p))
        if len(sommets) > 8191:
            out.append(_p("avert", "Lieux", f"« {nom} » : collision de {len(sommets)} sommets",
                          "Le maximum du jeu est 8191 (sinon écran gris). SohModder simplifie la collision à la fabrication, "
                          "mais si le message ❌ « sommets de collision » revient, mets « sans_collision » sur les gros décors.", "Mes lieux"))
        sources = projet.conf.get("sources_soh") or DEFAUT_SOURCES
        try:
            num, _o, _n = S.table_acteurs(sources)
        except Exception:
            num = {}
        if num:
            for s in exp.get("salles", []):
                for a in s.get("acteurs", []):
                    if a.get("id") not in num:
                        out.append(_p("erreur", "Lieux", f"« {nom} » : acteur n°{a.get('id')} inconnu",
                                      "Ce numéro d'acteur n'existe pas dans le jeu : le jeu risque de planter à l'arrivée dans le lieu. "
                                      "Supprime-le dans Blender.", "Mes lieux"))
                        break


# ===================================================================== scènes
def verifier_scenes(projet, A, out):
    racine = projet.dossier / "scenes"
    if not racine.is_dir():
        return
    sources = projet.conf.get("sources_soh") or DEFAUT_SOURCES
    try:
        num = S.table_acteurs(sources)[0]
    except Exception:
        num = {}
    for info in sorted(racine.rglob("couche.json")):
        d = info.parent
        nom = f"{d.parent.name}/{d.name}"
        try:
            ress = json.loads(info.read_text())["ressource"]
        except (ValueError, KeyError):
            out.append(_p("erreur", "Scènes", f"scenes/{nom} : couche.json illisible", "Fichier abîmé.", "Scènes"))
            continue
        if ress not in A and not S.lieu_de(ress):
            out.append(_p("avert", "Scènes", f"scenes/{nom} : salle inconnue du jeu",
                          f"« {ress} » n'existe pas dans le jeu (version de ROM différente ?) : ces modifications sont ignorées.", "Scènes"))
        for fa in (d / "acteurs.json", d / "acteurs.blender.json"):
            if not fa.exists() or not num:
                continue
            try:
                acteurs = json.loads(fa.read_text())["acteurs"]
            except (ValueError, KeyError):
                out.append(_p("erreur", "Scènes", f"scenes/{nom}/{fa.name} illisible", "Fichier abîmé.", "Scènes"))
                continue
            inconnus = [a for a in acteurs if a.get("id") not in num]
            if inconnus:
                out.append(_p("erreur", "Scènes", f"scenes/{nom} : {len(inconnus)} acteur(s) inconnu(s) (ex. n°{inconnus[0].get('id')})",
                              "Ces numéros n'existent pas dans le jeu : il peut planter en chargeant la salle. "
                              "« Réparer » retire ces acteurs de la liste.", "Scènes",
                              ("retirer_acteurs_inconnus", {"fichier": fa.relative_to(projet.dossier).as_posix()})))


# ===================================================================== avertissements de fabrication
DEJA_VUS = ("taille ", "format ", "n'existe pas dans le jeu", "nom attendu", "reconvertie")
INFOS = re.compile(r"(\d+ acteurs|sommets déplacés|son\(s\) remplacé|redirigées|: géométrie, \d+ sommets|décor|morceau|salle\(s\)|^animation |personnage\(s\)|découpés automatiquement)")


def verifier_ressources(projet, out):
    try:
        res, avert = projet.ressources()
    except SystemExit as e:
        out.append(_p("erreur", "Projet", "Fabrication impossible", str(e), "Jouer"))
        return
    except Exception as e:
        out.append(_p("erreur", "Projet", "La fabrication du mod plante", f"{type(e).__name__} : {e}", "Jouer"))
        return
    for a in avert:
        if a.startswith("❌"):
            out.append(_p("erreur", "Projet", a.lstrip("❌ ")[:80], a.lstrip("❌ "), "Mes lieux" if "collision" in a else None))
        elif any(k in a for k in DEJA_VUS) and ".png" in a:
            continue
        elif INFOS.search(a):
            continue
        else:
            out.append(_p("avert", "Projet", a[:80], a))
    out.append(_p("conseil", "Projet", f"{len(res)} ressource(s) modifiée(s) à la fabrication", "Tout se fabrique sans plantage."))


# ===================================================================== lancement
ETAPES = [("textures", verifier_textures), ("textes", verifier_textes), ("sons", verifier_sons), ("modèles", verifier_modeles),
          ("lieux", verifier_lieux), ("scènes", verifier_scenes)]


def diagnostiquer(projet, progres=None):
    out = []
    A = projet.archive_vue
    for nom, fn in ETAPES:
        if progres:
            progres(f"Vérification : {nom}…")
        try:
            fn(projet, A, out)
        except Exception as e:  # une vérification qui plante ne doit pas cacher les autres
            out.append(_p("avert", "Projet", f"Vérification des {nom} interrompue", f"{type(e).__name__} : {e}"))
    if progres:
        progres("Vérification : fabrication à blanc…")
    verifier_ressources(projet, out)
    out.sort(key=lambda p: (ORDRE[p["gravite"]], p["categorie"]))
    return out


# ===================================================================== réparations
def _chemin(projet, rel):
    p = (projet.dossier / rel).resolve()
    if projet.dossier not in p.parents:
        raise ValueError("chemin hors du projet")
    return p


def reparer(projet, probleme):
    nom, a = probleme["action"]
    return REPARATIONS[nom](projet, **a)


def _renommer_texture(projet, de, vers):
    src, dst = _chemin(projet, f"textures/{de}"), _chemin(projet, f"textures/{vers}")
    if dst.exists():
        raise ValueError(f"{vers} existe déjà : supprime l'un des deux.")
    dst.parent.mkdir(parents=True, exist_ok=True)
    src.rename(dst)
    return f"Renommé en {vers}."


def _adapter_texture(projet, fichier, nom):
    src = _chemin(projet, f"textures/{fichier}")
    dest, fmt, w, h = projet.importer_image(nom, src, remplir=False)
    return f"Image redimensionnée en {w}×{h} au format {fmt}."


def _decouper_bulles(projet, fichier, ident):
    f = _chemin(projet, fichier)
    blocs = _blocs(f.read_text())
    for b in blocs:
        try:
            if int(b[0].split()[0], 16) == ident:
                b[1] = decouper_bulles("\n".join(b[1])).split("\n")
        except (ValueError, IndexError):
            pass
    f.write_text(_assembler(blocs))
    return "Bulles coupées en groupes de 4 lignes."


def _nettoyer(projet, fichier):
    f = _chemin(projet, fichier)
    avant = f.read_text()
    apres_blocs = []
    for t, c in _blocs(avant):
        apres_blocs.append((t, nettoyer_caracteres("\n".join(c)).split("\n")))
    f.write_text(_assembler(apres_blocs))
    return "Caractères impossibles remplacés."


def _renommer_son(projet, de, vers):
    dst = _chemin(projet, f"sons/{vers}")
    if dst.exists():
        raise ValueError(f"{vers} existe déjà.")
    _chemin(projet, f"sons/{de}").rename(dst)
    return f"Renommé en {vers}."


def _reconvertir_son(projet, fichier):
    from . import sons
    f = _chemin(projet, f"sons/{fichier}")
    cible = sons.frequence(projet.archive, sons.PREFIXE + f.stem + "_META")
    tmp = f.with_suffix(".tmp.wav")
    sons.preparer_remplacement(f, tmp, cible)
    tmp.replace(f)
    return f"Son converti (mono, {cible} Hz)."


def _ecarter(projet, fichier):
    f = _chemin(projet, fichier)
    f.rename(f.with_name(f.name + ".orphelin"))
    return "Modification mise de côté."


def _relier_sortie(projet, lieu, sortie):
    from . import lieux as L
    tous = L.charger_tous(projet)
    l = tous[lieu]
    l.setdefault("routes", {})[sortie] = {"type": "jeu", "entree": L.ENTREE_PAR_DEFAUT}
    L.enregistrer(projet, l)
    return "Sortie reliée à la Forêt Kokiri."


def _retirer_acteurs(projet, fichier):
    f = _chemin(projet, fichier)
    sources = projet.conf.get("sources_soh") or DEFAUT_SOURCES
    num = S.table_acteurs(sources)[0]
    d = json.loads(f.read_text())
    n0 = len(d["acteurs"])
    d["acteurs"] = [a for a in d["acteurs"] if a.get("id") in num]
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    return f"{n0 - len(d['acteurs'])} acteur(s) inconnu(s) retiré(s)."


REPARATIONS = {
    "renommer_texture": _renommer_texture, "adapter_texture": _adapter_texture, "decouper_bulles": _decouper_bulles,
    "nettoyer_caracteres": _nettoyer, "renommer_son": _renommer_son, "reconvertir_son": _reconvertir_son,
    "ecarter": _ecarter, "relier_sortie": _relier_sortie, "retirer_acteurs_inconnus": _retirer_acteurs,
}
