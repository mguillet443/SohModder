"""Chants d'ocarina : inventer un chant (3 à 8 notes), choisir son effet et où il marche.

Ce qui est possible dans SoH, et ce qui ne l'est pas (vérifié dans les sources) :
  - Les chants du jeu sont dans un tableau figé (sOcarinaSongNotes, 12 chants + 2 spéciaux) lu par le code de l'ocarina
    (AudioOcarina_CheckSongsWithMusicStaff) et par la sauvegarde (QUEST_SONG_*, 6 bits de chants appris). Ajouter un 13e chant
    « dans la liste » demanderait de modifier ce code : ce n'est pas faisable proprement depuis un mod.
  - Ce qui est faisable : le hook OnOcarinaNote (appelé à chaque image avec la note en cours). Le C++ généré suit les notes
    jouées en MODE LIBRE (Link joue de l'ocarina sans qu'un PNJ attende un chant) et reconnaît la fin de la suite.
    Un chant d'ici n'est donc pas « appris » dans le menu : il marche dès que Link joue la suite de notes.
  - L'effet se lance quand Link range l'ocarina (B), un petit « ding » prévient que le chant est reconnu.

Fichiers : projet/ocarina.json (les chants) -> projet/scripts/ocarina_auto.cpp (généré) + messages de textes (effet « dire »).
"""
import io
import json
import math
import re
import struct
import wave
from pathlib import Path

import numpy as np

from . import createur, lieux_communs, quetes
from . import textes as T_

FICHIER = "ocarina.json"
ID_MESSAGE_DEBUT = 0xB800
NOTES = ["A", "C↓", "C→", "C←", "C↑"]               # 0..4, comme OCARINA_BTN_*
COULEURS = ["#3a7bd5", "#e6c200", "#e6c200", "#e6c200", "#e6c200"]
HAUTEURS = [2, 5, 9, 11, 14]                          # demi-tons au-dessus du Do 4 : Ré4, Fa4, La4, Si4, Ré5
MIN_NOTES, MAX_NOTES = 3, 8

# chants du jeu (suites de boutons) : pour avertir des chevauchements
CHANTS_DU_JEU = {
    "Berceuse de Zelda": [3, 4, 2, 3, 4, 2], "Chant d'Épona": [4, 3, 2, 4, 3, 2], "Chant de Saria": [1, 2, 3, 1, 2, 3],
    "Chant du soleil": [2, 1, 4, 2, 1, 4], "Chant du temps": [2, 0, 1, 2, 0, 1], "Chant des tempêtes": [0, 1, 4, 0, 1, 4],
    "Menuet des bois": [0, 4, 3, 2, 3, 2], "Boléro du feu": [1, 0, 1, 0, 2, 1, 2, 1], "Sérénade de l'eau": [0, 1, 2, 2, 3],
    "Requiem de l'esprit": [0, 1, 0, 2, 1, 0], "Nocturne de l'ombre": [3, 2, 2, 0, 3, 2, 1],
    "Prélude de la lumière": [4, 2, 4, 2, 3, 4],
}

# effets : clé -> (libellé, genre du champ)
EFFETS = {
    "apparaitre": ("✨ Faire apparaître (objet, fée, ami...)", "acteur"),
    "heure": ("🕐 Changer l'heure (0 à 23 h)", "heure"),
    "drapeau": ("🚩 Ouvrir un passage (met un drapeau)", "drapeau"),
    "quete": ("📜 Déclencher un événement de quête (impulsion)", "drapeau"),
    "teleporter": ("🌀 Téléporter vers une entrée", "entree"),
    "soigner": ("❤️ Soigner (vie et magie au maximum)", None),
    "son": ("🔔 Jouer un son", "son"),
    "message": ("💬 Dire un message", "texte"),
}
HEURES = {"Minuit": 0, "Aube": 6, "Matin": 9, "Midi": 12, "Après-midi": 15, "Soir": 18, "Nuit": 22}


def fichier(projet):
    return Path(projet.dossier) / FICHIER


def fichier_cpp(projet):
    return Path(projet.dossier) / "scripts" / "ocarina_auto.cpp"


def charger(projet):
    f = fichier(projet)
    d = {"chants": []}
    if f.exists():
        try:
            d.update(json.loads(f.read_text()))
        except (OSError, ValueError):
            pass
    return d


def enregistrer(projet, d):
    fichier(projet).write_text(json.dumps(d, ensure_ascii=False, indent=1))


def nouveau_chant(nom="Mon chant"):
    return {"nom": nom, "notes": [0, 2, 4, 2, 0, 1], "lieux": [], "une_fois": False, "effets": [], "id_msg": 0}


def nouvel_effet(type_="apparaitre"):
    return {"type": type_, "acteur": "Fée", "heure": 12, "drapeau": "", "entree": 0, "son": "NA_SE_SY_CORRECT_CHIME",
            "texte": "Le chant a marché !"}


def resume_effet(e, ctx=None):
    t = e["type"]
    nom = EFFETS.get(t, (t,))[0].split(" ", 1)[-1].split(" (")[0]
    if t == "apparaitre":
        return f"Fait apparaître : {e.get('acteur')}"
    if t == "heure":
        return f"Il est {int(e.get('heure', 12))} h"
    if t in ("drapeau", "quete"):
        return f"{nom} : « {e.get('drapeau') or '?'} »"
    if t == "teleporter":
        if ctx is not None and lieux_communs.est_mod(e.get("entree")):   # un départ de Link dans un de tes lieux
            return f"Téléporte vers {ctx.libelle('entree', e.get('entree'))}"
        return f"Téléporte vers l'entrée {e.get('entree')}"
    if t == "son":
        return f"Son : {e.get('son')}"
    if t == "message":
        return f"Dit : {e.get('texte', '')[:30]}"
    return nom


# ------------------------------------------------------------------ vérifications
def verifier(d):
    out = []
    chants = d["chants"]
    for c in chants:
        n = len(c["notes"])
        if not MIN_NOTES <= n <= MAX_NOTES:
            out.append(("erreur", f"« {c['nom']} » : {n} notes (il en faut de {MIN_NOTES} à {MAX_NOTES})."))
        if not c["effets"]:
            out.append(("attention", f"« {c['nom']} » : aucun effet, il ne fera rien."))
        s = c["notes"]
        for nom, v in CHANTS_DU_JEU.items():
            if _contient(v, s) or _contient(s, v):
                out.append(("attention", f"« {c['nom']} » ressemble à « {nom} » du jeu : les deux se déclencheraient. "
                                         "Change une note."))
        for autre in chants:
            if autre is not c and _contient(autre["notes"], s) and (autre["notes"] != s or id(autre) < id(c)):
                if autre["notes"] == s and (set(autre["lieux"]) & set(s) or not autre["lieux"] or not c["lieux"]):
                    out.append(("attention", f"« {c['nom']} » et « {autre['nom']} » ont les mêmes notes."))
                elif autre["notes"] != s and (not autre["lieux"] or not c["lieux"] or set(autre["lieux"]) & set(c["lieux"])):
                    out.append(("attention", f"« {c['nom']} » est la fin de « {autre['nom']} » : le plus court se déclenche "
                                             "avant d'avoir fini le long."))
        for e in c["effets"]:
            if e["type"] in ("drapeau", "quete") and not e.get("drapeau"):
                out.append(("erreur", f"« {c['nom']} » : un effet « drapeau » n'a pas de nom."))
        if sum(1 for e in c["effets"] if e["type"] in ("teleporter", "message")) > 1:
            out.append(("attention", f"« {c['nom']} » : une téléportation ou un message termine les effets suivants."))
    return out


def _contient(grand, petit):
    return len(petit) <= len(grand) and any(grand[i:i + len(petit)] == petit for i in range(len(grand) - len(petit) + 1))


# ------------------------------------------------------------------ messages (effet « dire »)
def attribuer_ids(projet, d):
    manque = [(c, e) for c in d["chants"] for e in c["effets"] if e["type"] == "message" and not e.get("id_msg")]
    if not manque:
        return False
    from . import dialogues
    pris = dialogues.ids_messages_autres(projet) | {e["id_msg"] for c in d["chants"] for e in c["effets"] if e.get("id_msg")}
    pris |= {n["id_msg"] for a in dialogues.charger(projet)["arbres"] for n in a["noeuds"] if n.get("id_msg")}
    k = ID_MESSAGE_DEBUT
    for c, e in manque:
        while k in pris:
            k += 1
        e["id_msg"] = k
        pris.add(k)
    return True


def messages(d):
    return [(e["id_msg"], 0, 0, T_.encoder_message(createur.mettre_en_page(e["texte"]), e["id_msg"]))
            for c in d["chants"] for e in c["effets"] if e["type"] == "message" and e.get("id_msg")]


# ------------------------------------------------------------------ génération du C++
def generer_cpp(projet, d):
    av = []
    ctx = quetes.Contexte(projet)
    mod = lieux_communs.Resolveur(projet)   # tes lieux de « Mes lieux »
    acteurs = {n: (c, p) for n, c, p in quetes.ACTEURS}
    tables, chants = [], []
    qd = quetes.charger(projet)
    from . import dialogues
    dd = dialogues.charger(projet)
    for k, c in enumerate(d["chants"]):
        if not MIN_NOTES <= len(c["notes"]) <= MAX_NOTES:
            av.append(f"« {c['nom']} » : nombre de notes impossible, chant ignoré")
            continue
        effs = []
        for e in c["effets"]:
            t = e["type"]
            if t == "apparaitre":
                if e.get("acteur") not in acteurs:
                    av.append(f"« {c['nom']} » : « {e.get('acteur')} » inconnu")
                    continue
                const, p = acteurs[e["acteur"]]
                effs.append("{ E_APPARAITRE, %d, 0, %s }" % (p, const))
            elif t == "heure":
                effs.append("{ E_HEURE, %d, 0, 0 }" % (int(e.get("heure", 12)) % 24))
            elif t in ("drapeau", "quete") and e.get("drapeau"):
                n = dialogues.numero_drapeau(projet, dd, e["drapeau"])
                effs.append("{ %s, %d, 1, 0 }" % ("E_DRAPEAU" if t == "drapeau" else "E_IMPULSION", n))
            elif t == "teleporter":
                if lieux_communs.est_mod(e.get("entree")):   # un départ de Link dans un de tes lieux
                    r = mod.numero_entree(e.get("entree"))
                    if r is None:
                        av.append(f"« {c['nom']} » : le lieu « {lieux_communs.analyser(e.get('entree'))[0]} » n'existe plus")
                        continue
                    effs.append("{ E_TELEPORTER, %d, %d, 0 }" % (r[1], r[0]))   # a = départ de Link, b = n° du lieu
                else:
                    effs.append("{ E_TELEPORTER, %d, 0, 0 }" % int(e.get("entree") or 0))
            elif t == "soigner":
                effs.append("{ E_SOIGNER, 0, 0, 0 }")
            elif t == "son":
                effs.append("{ E_SON, %s, 0, 0 }" % (e.get("son") or "NA_SE_SY_CORRECT_CHIME"))
            elif t == "message":
                effs.append("{ E_MESSAGE, %d, 0, 0 }" % int(e.get("id_msg", 0)))
        # les effets qui terminent (téléportation, message) passent en dernier
        effs.sort(key=lambda s: 1 if ("E_TELEPORTER" in s or "E_MESSAGE" in s) else 0)
        tables.append(f"static const Effet gEffets_{k}[] = {{ " + ", ".join(effs + ["{ E_FIN, 0, 0, 0 }"]) + " };")
        lieux = []
        for x in c.get("lieux", []):
            if lieux_communs.est_mod(x):
                n = mod.numero(x)
                if n is None:
                    av.append(f"« {c['nom']} » : le lieu « {lieux_communs.analyser(x)[0]} » n'existe plus, ignoré")
                    continue
                lieux.append(str(n))
            elif x:
                lieux.append(x)
        tables.append(f"static const int gLieux_{k}[] = {{ " + ", ".join(lieux or ["0"]) + " };")
        fait = -1
        if c.get("une_fois"):
            fait = dialogues.numero_drapeau(projet, dd, "chant_fait_" + quetes.normaliser_nom(c["nom"]))
        notes = list(c["notes"]) + [0] * (8 - len(c["notes"]))
        chants.append(f"    {{ {len(c['notes'])}, {{ {', '.join(str(x) for x in notes)} }}, {len(lieux)}, gLieux_{k}, {fait}, "
                      f"gEffets_{k} }},  // {c['nom']}")
    dialogues.enregistrer(projet, dd)   # (les numéros de drapeaux pris sont gardés)
    tpl = (Path(__file__).resolve().parent / "cpp_ocarina" / "ocarina.cpp.tpl").read_text()
    texte = (tpl.replace("@@LIEUX_MOD@@", mod.cpp()).replace("@@TABLES@@", "\n".join(tables))
             .replace("@@CHANTS@@", "\n".join(chants) or "    { 0, { 0, 0, 0, 0, 0, 0, 0, 0 }, 0, NULL, -1, NULL },"))
    return texte, av


def generer(projet, d=None):
    d = d or charger(projet)
    attribuer_ids(projet, d)
    f = fichier_cpp(projet)
    if not d["chants"]:
        f.unlink(missing_ok=True)
        createur.generer(projet)
        return [], []
    texte, av = generer_cpp(projet, d)
    f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists() or f.read_text() != texte:
        f.write_text(texte)
    enregistrer(projet, d)
    return [f] + list(createur.generer(projet)), av


def a_recompiler(projet):
    return createur.a_recompiler(projet)


def appliquer_au_mod(projet, archive, res, avert):
    d = charger(projet)
    if not d["chants"]:
        return
    if attribuer_ids(projet, d):
        enregistrer(projet, d)
    try:
        ajout = messages(d)
    except T_.ErreurTexte as e:
        avert.append(f"chants d'ocarina : message impossible ({e})")
        return
    _, av = generer(projet, d)
    avert += [f"chants d'ocarina : {x}" for x in av]
    for g, t in verifier(d):
        if g == "erreur":
            avert.append(f"❌ chants d'ocarina : {t}")
    for lg in createur.LANGUES:
        nom = f"{lg}_message_data_static"
        chemin = f"text/{nom}/{nom}"
        if ajout and (chemin in archive or chemin in res):
            base = {m[0]: m for m in T_.lire_ressource(res.get(chemin) or archive.lire(chemin))}
            ordre = list(base)
            for m in ajout:
                if m[0] not in base:
                    ordre.append(m[0])
                base[m[0]] = m
            res[chemin] = T_.ecrire_ressource([base[i] for i in ordre])
    avert.append(f"{len(d['chants'])} chant(s) d'ocarina"
                 + (" : il faut recompiler (onglet Scripts)" if a_recompiler(projet) else ""))


# ------------------------------------------------------------------ le son : le vrai échantillon d'ocarina du jeu
SORTIE_HZ = 44100
_cache = {}


def _echantillon(archive):
    """-> (pcm float, début de boucle, fin de boucle, fréquence propre en Hz, taux d'échantillonnage) ou None"""
    from . import sons
    from .archive import TAILLE_ENTETE
    nom = "audio/samples/Ocarina_Looped_META"
    if id(archive) in _cache:
        return _cache[id(archive)]
    r = None
    try:
        data = archive.lire(nom)
        k = TAILLE_ENTETE + 4
        (taille,) = struct.unpack_from("<I", data, k)
        k += 4 + taille
        debut, fin, _ = struct.unpack_from("<III", data, k)
        pcm = sons.decoder(data).astype(np.float64) / 32768.0
        sr = sons.frequence(archive, nom)
        boucle = pcm[debut:fin] - pcm[debut:fin].mean()
        # hauteur du son : la fréquence dont les multiples (harmoniques) portent le plus d'énergie
        spectre = np.abs(np.fft.rfft(boucle * np.hanning(len(boucle))))
        freqs = np.fft.rfftfreq(len(boucle), 1 / sr)
        meilleur, score = 300.0, -1.0
        for f0 in np.arange(150.0, 700.0, 0.5):
            total = sum(np.interp(f0 * h, freqs, spectre) for h in range(1, 7)) / math.sqrt(f0)
            if total > score:
                meilleur, score = f0, total
        r = (pcm, debut, fin, meilleur, sr)
    except Exception:
        r = None
    _cache[id(archive)] = r
    return r


def _note(archive, hauteur, duree):
    """Une note (tableau float, SORTIE_HZ) de la hauteur donnée (demi-tons au-dessus du Do 4)."""
    cible = 261.63 * 2 ** (hauteur / 12)
    n = int(duree * SORTIE_HZ)
    e = _echantillon(archive) if archive is not None else None
    if e is None:   # pas d'échantillon : un son de flûte simple
        t = np.arange(n) / SORTIE_HZ
        x = np.sin(2 * math.pi * cible * t) + 0.25 * np.sin(4 * math.pi * cible * t)
    else:
        pcm, d, f, f0, sr = e
        pas = (cible / f0) * sr / SORTIE_HZ
        pos = np.arange(n) * pas
        long = f - d
        pos = np.where(pos >= d, d + (pos - d) % long, pos)
        x = np.interp(pos, np.arange(len(pcm)), pcm)
    env = np.ones(n)
    a = min(n, int(0.015 * SORTIE_HZ))
    env[:a] = np.linspace(0, 1, a)
    r = min(n, int(0.05 * SORTIE_HZ))
    env[n - r:] = np.linspace(1, 0, r)
    return x * env


def melodie(archive, notes, duree_note=0.42, silence=0.06):
    """Liste de numéros de notes (0 à 4) -> tableau de la mélodie (SORTIE_HZ)"""
    morceaux = []
    for b in notes:
        morceaux += [_note(archive, HAUTEURS[b], duree_note), np.zeros(int(silence * SORTIE_HZ))]
    x = np.concatenate(morceaux) if morceaux else np.zeros(1)
    crete = np.abs(x).max() or 1
    return x / crete * 0.8


def ecrire_wav(x, fichier_wav):
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(fichier_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SORTIE_HZ)
        w.writeframes(pcm.tobytes())
    return fichier_wav
