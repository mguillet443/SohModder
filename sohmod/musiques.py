"""Musiques du jeu : changer un instrument pour UNE musique, ou remplacer toute une musique par ton fichier audio.

Comment SoH range les musiques (voir les sources de SoH) :
- audio/sequences/NNN_Nom : la partition (notes) + la liste des « banques » (soundfonts) dont elle a besoin.
  (soh/resource/importer/AudioSequenceFactory.cpp, format binaire V2 ; src/code/audio_load.c)
- audio/fonts/NN_Nom : une banque = des instruments / percussions / effets, chacun pointe vers un échantillon
  audio/samples/<Nom>_META avec une hauteur (« tuning »).  (AudioSoundFontFactory.cpp)
- Au démarrage SoH lit TOUS les fichiers audio/fonts/* et les range selon le numéro écrit DANS le fichier
  (fntIndex) ; la séquence désigne ses banques par ce numéro (audio_load.c : fontMap[sf->fntIndex]).

Donc, pour changer un instrument dans une seule musique, on ne touche pas à la banque d'origine (d'autres musiques
l'utilisent) : le mod contient une COPIE de la banque avec un nouveau numéro, et la partition de la musique est
réécrite pour pointer vers cette copie. Les autres musiques ne changent pas.

Pour remplacer toute une musique par un fichier audio : on fabrique une partition minuscule qui joue UNE seule
longue note (comme le font les « streamed sequences » du XML de SoH, WriteMonoSingleSeq / WriteStereoSingleSeq dans
AudioSequenceFactory.cpp), et une banque dont l'instrument est ton fichier (WAV 32 000 Hz). La musique est alors
« lue » par le jeu comme n'importe quelle musique (boucle, fondu, volume...).
Limites : pas de synchronisation avec les actions du jeu (les musiques à plusieurs parties qui s'enchaînent, comme
la plaine d'Hyrule jour/nuit, jouent juste ton fichier) et un gros fichier prend de la mémoire (environ 4 Mo par minute
et par canal).

Dans le projet :  musiques/musiques.json  +  les sons déjà convertis dans musiques/.
"""
import json
import math
import re
import struct
import tempfile
import wave
from dataclasses import dataclass, field
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import sons
from .archive import TAILLE_ENTETE

PREF_SEQ = "audio/sequences/"
PREF_FONT = "audio/fonts/"
PREF_SAMPLE = sons.PREFIXE
DOSSIER_SAMPLES_MOD = "sohmod_musique"
FREQ_MOTEUR = 32000
BOUCLE_INFINIE = 0xFFFFFFFF

# ====================================================================== lecture / écriture binaire
class _Lecteur:
    def __init__(self, data, pos=TAILLE_ENTETE):
        self.d, self.p = data, pos

    def lire(self, fmt):
        v = struct.unpack_from("<" + fmt, self.d, self.p)
        self.p += struct.calcsize("<" + fmt)
        return v[0] if len(v) == 1 else v

    def octets(self, n):
        b = self.d[self.p:self.p + n]
        if len(b) != n:
            raise ValueError("fichier audio tronqué")
        self.p += n
        return b

    def texte(self):
        n = self.lire("I")
        if n > 1000:
            raise ValueError("chemin d'échantillon invraisemblable")
        return self.octets(n).decode("utf-8", "replace")

    def fini(self):
        return self.p == len(self.d)


def _texte(s):
    b = s.encode("utf-8")
    return struct.pack("<I", len(b)) + b


# ====================================================================== soundfont (banque)
@dataclass
class Son:
    """Un échantillon utilisé par une banque : chemin de la ressource + hauteur."""
    chemin: str
    tuning: float
    ref: int = 1  # drapeau « hasSampleRef » du fichier (toujours 1 dans le jeu)

    @property
    def frequence(self):
        return int(round(self.tuning * FREQ_MOTEUR))


@dataclass
class Percussion:
    release: int
    pan: int
    loaded: int
    enveloppe: list      # entrées de 4 octets, telles qu'écrites dans le fichier
    son: Son | None
    ref: int = 1


@dataclass
class Instrument:
    valide: int
    loaded: int
    bas: int             # normalRangeLo
    haut: int            # normalRangeHi
    release: int
    enveloppe: list
    sons: dict = field(default_factory=lambda: {"bas": None, "normal": None, "haut": None})


@dataclass
class Banque:
    entete: bytes
    index: int
    medium: int
    cache: int
    d1: int
    d2: int
    d3: int
    percussions: list
    instruments: list
    effets: list         # Son | None


def lire_banque(data):
    """Octets d'une ressource audio/fonts/* -> Banque (suit AudioSoundFontFactory.cpp, ResourceFactoryBinaryAudioSoundFontV2)."""
    if data[0] != 0:
        raise ValueError("banque non little-endian")
    r = _Lecteur(data)
    index, medium, cache = r.lire("i"), r.lire("b"), r.lire("b")
    d1, d2, d3 = r.lire("H"), r.lire("H"), r.lire("H")
    n_perc, n_ins, n_sfx = r.lire("I"), r.lire("I"), r.lire("I")

    def enveloppe():
        return [r.octets(4) for _ in range(r.lire("I"))]

    def son_flag():
        if not r.lire("b"):
            return None
        ref = r.lire("b")
        chemin = r.texte()
        return Son(chemin, r.lire("f"), ref)

    percs = []
    for _ in range(n_perc):
        rel, pan, loaded = r.lire("B"), r.lire("B"), r.lire("B")
        env = enveloppe()
        ref = r.lire("b")
        chemin = r.texte()
        tuning = r.lire("f")
        percs.append(Percussion(rel, pan, loaded, env, Son(chemin, tuning, ref) if chemin else None, ref))
    instrs = []
    for _ in range(n_ins):
        valide, loaded, lo, hi, rel = (r.lire("B") for _ in range(5))
        env = enveloppe()
        sons_ = {"bas": son_flag(), "normal": son_flag(), "haut": son_flag()}
        instrs.append(Instrument(valide, loaded, lo, hi, rel, env, sons_))
    effets = [son_flag() for _ in range(n_sfx)]
    if not r.fini():
        raise ValueError("octets en trop à la fin de la banque")
    return Banque(data[:TAILLE_ENTETE], index, medium, cache, d1, d2, d3, percs, instrs, effets)


def ecrire_banque(b):
    out = bytearray(b.entete)
    out += struct.pack("<ibbHHHIII", b.index, b.medium, b.cache, b.d1, b.d2, b.d3,
                       len(b.percussions), len(b.instruments), len(b.effets))

    def env(e):
        return struct.pack("<I", len(e)) + b"".join(e)

    def son_flag(s):
        if s is None:
            return b"\0"
        return b"\1" + struct.pack("<b", s.ref) + _texte(s.chemin) + struct.pack("<f", s.tuning)

    for p in b.percussions:
        out += struct.pack("<BBB", p.release, p.pan, p.loaded) + env(p.enveloppe)
        out += struct.pack("<b", p.ref) + _texte(p.son.chemin if p.son else "")
        out += struct.pack("<f", p.son.tuning if p.son else 0.0)
    for i in b.instruments:
        out += struct.pack("<BBBBB", i.valide, i.loaded, i.bas, i.haut, i.release) + env(i.enveloppe)
        for cle in ("bas", "normal", "haut"):
            out += son_flag(i.sons[cle])
    for s in b.effets:
        out += son_flag(s)
    return bytes(out)


# ====================================================================== séquence (partition)
@dataclass
class Sequence:
    entete: bytes
    donnees: bytes
    numero: int
    medium: int
    cache: int
    banques: list        # numéros de banques (fntIndex)


def lire_sequence(data):
    """AudioSequenceFactory.cpp, ResourceFactoryBinaryAudioSequenceV2."""
    r = _Lecteur(data)
    taille = r.lire("I")
    donnees = r.octets(taille)
    numero, medium, cache = r.lire("B"), r.lire("B"), r.lire("B")
    n = r.lire("I")
    if n > 16:
        raise ValueError("trop de banques")
    banques = [r.lire("B") for _ in range(n)]
    if not r.fini():
        raise ValueError("octets en trop à la fin de la séquence")
    return Sequence(data[:TAILLE_ENTETE], donnees, numero, medium, cache, banques)


def ecrire_sequence(s):
    return (s.entete + struct.pack("<I", len(s.donnees)) + s.donnees
            + struct.pack("<BBBI", s.numero, s.medium, s.cache, len(s.banques)) + bytes(s.banques))


# ====================================================================== catalogue
def _num_nom(chemin, prefixe):
    reste = chemin[len(prefixe):]
    m = re.match(r"(\d+)_(.*)", reste)
    return (int(m.group(1)), m.group(2)) if m else (None, reste)


def liste_musiques(archive):
    """[(numéro, nom lisible, chemin de la séquence)]"""
    out = []
    for n in archive.noms(PREF_SEQ):
        num, nom = _num_nom(n, PREF_SEQ)
        if num is not None:
            out.append((num, nom.replace("_", " "), n))
    return sorted(out)


@lru_cache(maxsize=4)
def _banques_du_jeu(id_archive, archive):
    """numéro de banque -> (chemin, Banque)"""
    out = {}
    for n in archive.noms(PREF_FONT):
        b = lire_banque(archive.lire(n))
        out[b.index] = (n, b)
    return out


def banque(archive, index):
    """(chemin, Banque) de la banque n° index du jeu d'origine."""
    return _banques_du_jeu(id(archive), archive)[index]


def banques(archive, sequence):
    """Chemin de séquence -> [(numéro de banque, nom lisible, chemin)] (dans l'ordre de la séquence)."""
    s = lire_sequence(archive.lire(sequence))
    out = []
    for i in s.banques:
        try:
            chemin, _ = banque(archive, i)
            out.append((i, _num_nom(chemin, PREF_FONT)[1].replace("_", " "), chemin))
        except KeyError:
            pass
    return out


@lru_cache(maxsize=4)
def _usage_banques(id_archive, archive):
    """numéro de banque -> [numéros de musiques qui l'utilisent]"""
    u = {}
    for num, _, chemin in liste_musiques(archive):
        try:
            for i in lire_sequence(archive.lire(chemin)).banques:
                u.setdefault(i, []).append(num)
        except Exception:
            pass
    return u


@dataclass
class Entree:
    """Un son d'une banque : instrument, percussion ou effet."""
    type: str            # "instrument" | "percussion" | "effet"
    index: int
    partie: str          # "normal", "bas", "haut" pour un instrument ; "" sinon
    chemin: str          # échantillon d'origine (audio/samples/..._META)
    tuning: float
    partage_banque: int = 0   # combien d'AUTRES entrées de cette banque utilisent le même échantillon

    @property
    def cle(self):
        return (self.type, self.index, self.partie)

    @property
    def nom_son(self):
        n = self.chemin[len(PREF_SAMPLE):] if self.chemin.startswith(PREF_SAMPLE) else self.chemin
        return n[:-5] if n.endswith("_META") else n

    @property
    def role(self):
        if self.type == "instrument":
            suite = {"normal": "", "bas": " (notes graves)", "haut": " (notes aiguës)"}[self.partie]
            return f"Instrument n°{self.index}{suite}"
        return "Percussion n°%d" % self.index if self.type == "percussion" else "Effet n°%d" % self.index

    @property
    def frequence(self):
        return int(round(self.tuning * FREQ_MOTEUR)) if self.tuning else 16000


def entrees(b):
    """Toutes les entrées de sons d'une Banque."""
    out = []
    for i, p in enumerate(b.percussions):
        if p.son and p.son.chemin:
            out.append(Entree("percussion", i, "", p.son.chemin, p.son.tuning))
    for i, ins in enumerate(b.instruments):
        if not ins.valide:
            continue
        for partie in ("normal", "bas", "haut"):
            s = ins.sons[partie]
            if s and s.chemin:
                out.append(Entree("instrument", i, partie, s.chemin, s.tuning))
    for i, s in enumerate(b.effets):
        if s and s.chemin:
            out.append(Entree("effet", i, "", s.chemin, s.tuning))
    for e in out:
        e.partage_banque = sum(1 for o in out if o is not e and o.chemin == e.chemin)
    return out


def instruments(archive, font):
    """font : numéro de banque (int) ou chemin -> [Entree]"""
    if isinstance(font, str):
        b = lire_banque(archive.lire(font))
    else:
        b = banque(archive, font)[1]
    return entrees(b)


def autres_musiques(archive, index_banque, sauf):
    """Numéros des autres musiques qui utilisent la même banque."""
    return [n for n in _usage_banques(id(archive), archive).get(index_banque, []) if n != sauf]


def _entree_dans(b, cle):
    """(objet portant .son/.sons, setter) pour une clé (type, index, partie)."""
    t, i, partie = cle
    if t == "percussion":
        return b.percussions[i], None
    if t == "instrument":
        return b.instruments[i], partie
    return b.effets, i


def _lire_son(b, cle):
    t, i, partie = cle
    if t == "percussion":
        return b.percussions[i].son
    if t == "instrument":
        return b.instruments[i].sons[partie]
    return b.effets[i]


def _poser_son(b, cle, son):
    t, i, partie = cle
    if t == "percussion":
        b.percussions[i].son = son
    elif t == "instrument":
        b.instruments[i].sons[partie] = son
    else:
        b.effets[i] = son


# ====================================================================== écouter
def boucle_origine(archive, chemin):
    """True si l'échantillon d'origine est bouclé (note tenue)."""
    try:
        d = archive.lire(chemin)
        k = TAILLE_ENTETE + 4
        (taille,) = struct.unpack_from("<I", d, k)
        k += 4 + taille
        debut, fin, nb = struct.unpack_from("<III", d, k)
        return nb != 0
    except Exception:
        return False


def apercu(archive, entree, dossier=None):
    """Fichier WAV de l'échantillon d'origine, prêt à jouer avec sons.jouer()."""
    dossier = Path(dossier or tempfile.gettempdir())
    dossier.mkdir(parents=True, exist_ok=True)
    nom = re.sub(r"[^\w.-]+", "_", entree.nom_son)
    f = dossier / f"apercu_{nom}.wav"
    pcm = sons.decoder(archive.lire(entree.chemin))
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(entree.frequence)
        w.writeframes(pcm.tobytes())
    return f


def jouer_apercu(archive, entree, dossier=None):
    return sons.jouer(apercu(archive, entree, dossier))


# ====================================================================== stockage dans le projet
def _dossier(projet):
    d = Path(projet.dossier) / "musiques"
    d.mkdir(parents=True, exist_ok=True)
    return d


def charger(projet):
    """-> {"instruments": [...], "musiques": [...]}"""
    f = _dossier(projet) / "musiques.json"
    base = {"instruments": [], "musiques": []}
    if f.exists():
        try:
            base.update(json.loads(f.read_text(encoding="utf-8")))
        except ValueError:
            pass
    return base


def sauver(projet, donnees):
    (_dossier(projet) / "musiques.json").write_text(
        json.dumps(donnees, ensure_ascii=False, indent=2), encoding="utf-8")


def _base_nom(musique, banque_, cle):
    t, i, p = cle
    return f"m{musique:03d}_b{banque_:02d}_{t}{i}{p}"


def remplacement_instrument(projet, musique, banque_, cle):
    for r in charger(projet)["instruments"]:
        if (r["musique"], r["banque"], (r["type"], r["index"], r["partie"])) == (musique, banque_, tuple(cle)):
            return r
    return None


def remplacer_instrument(projet, archive, musique, banque_, entree, source):
    """Remplace UN son d'UNE banque pour UNE musique par ton fichier audio (converti à la fréquence d'origine).
    Renvoie la durée du son en secondes."""
    base = _base_nom(musique, banque_, entree.cle)
    fichier = _dossier(projet) / f"{base}.wav"
    duree = sons.preparer_remplacement(source, fichier, entree.frequence)
    d = charger(projet)
    d["instruments"] = [r for r in d["instruments"] if not (
        r["musique"] == musique and r["banque"] == banque_ and (r["type"], r["index"], r["partie"]) == entree.cle)]
    d["instruments"].append({
        "musique": musique, "banque": banque_, "type": entree.type, "index": entree.index,
        "partie": entree.partie, "original": entree.chemin, "fichier": fichier.name,
        "boucle": boucle_origine(archive, entree.chemin), "source": Path(source).name})
    sauver(projet, d)
    return duree


def remettre_instrument(projet, musique, banque_, cle):
    d = charger(projet)
    gardes = []
    for r in d["instruments"]:
        if (r["musique"], r["banque"], (r["type"], r["index"], r["partie"])) == (musique, banque_, tuple(cle)):
            (_dossier(projet) / r["fichier"]).unlink(missing_ok=True)
        else:
            gardes.append(r)
    d["instruments"] = gardes
    sauver(projet, d)


def _lire_audio_32k(source):
    import soundfile as sf
    from scipy.signal import resample_poly
    x, sr = sf.read(str(source), dtype="float32", always_2d=True)
    if sr != FREQ_MOTEUR:
        f = Fraction(FREQ_MOTEUR, sr).limit_denominator(1000)
        x = resample_poly(x, f.numerator, f.denominator, axis=0)
    return x


def _ecrire_wav_mono(chemin, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(chemin), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(FREQ_MOTEUR)
        w.writeframes(pcm.tobytes())


def remplacer_musique(projet, musique, source, boucle=True, stereo=None):
    """Remplace TOUTE la musique par un fichier audio (wav/mp3/ogg/flac). Renvoie la durée en secondes."""
    x = _lire_audio_32k(source)
    if stereo is None:
        stereo = x.shape[1] >= 2
    if stereo:
        canaux = [x[:, 0], x[:, 1 if x.shape[1] >= 2 else 0]]
    else:
        canaux = [x.mean(axis=1)]
    crete = max(float(np.abs(c).max()) for c in canaux) or 1.0
    d = _dossier(projet)
    noms = []
    for k, c in enumerate(canaux):
        nom = f"m{musique:03d}_{'GD'[k]}.wav" if stereo else f"m{musique:03d}_M.wav"
        _ecrire_wav_mono(d / nom, c / crete * 0.95)
        noms.append(nom)
    duree = len(canaux[0]) / FREQ_MOTEUR
    for autre in ("G", "D", "M"):
        if f"m{musique:03d}_{autre}.wav" not in noms:
            (d / f"m{musique:03d}_{autre}.wav").unlink(missing_ok=True)
    donnees = charger(projet)
    donnees["musiques"] = [m for m in donnees["musiques"] if m["musique"] != musique]
    donnees["musiques"].append({"musique": musique, "fichiers": noms, "boucle": bool(boucle), "stereo": bool(stereo),
                                "duree": round(duree, 2), "source": Path(source).name})
    sauver(projet, donnees)
    return duree


def remettre_musique(projet, musique):
    donnees = charger(projet)
    for m in donnees["musiques"]:
        if m["musique"] == musique:
            for f in m["fichiers"]:
                (_dossier(projet) / f).unlink(missing_ok=True)
    donnees["musiques"] = [m for m in donnees["musiques"] if m["musique"] != musique]
    sauver(projet, donnees)


def musique_remplacee(projet, musique):
    return next((m for m in charger(projet)["musiques"] if m["musique"] == musique), None)


# ====================================================================== fabrication des ressources du mod
def _xml_sample(chemin_wav, n_trames, boucle):
    return (f'<Sample Version="0" Codec="S16" Medium="Ram" bit26="0" Size="{n_trames * 2}" '
            f'CustomFormat="wav" Path="{chemin_wav}">\n'
            f'    <ADPCMLoop Start="0" End="{n_trames}" Count="{BOUCLE_INFINIE if boucle else 0}"/>\n'
            f'</Sample>\n').encode() + b"\0"


def _ajouter_sample(res, nom, fichier_wav, boucle):
    """Publie un WAV comme échantillon du mod ; renvoie le chemin de la ressource <Sample>."""
    with wave.open(str(fichier_wav)) as w:
        n = w.getnframes()
    chemin_wav = f"{PREF_SAMPLE}{DOSSIER_SAMPLES_MOD}/{nom}.wav"
    chemin_xml = f"{PREF_SAMPLE}{DOSSIER_SAMPLES_MOD}/{nom}_META"
    res[chemin_xml] = _xml_sample(chemin_wav, n, boucle)
    res[chemin_wav] = Path(fichier_wav).read_bytes()
    return chemin_xml


def _prochain_index(archive, res):
    deja = [b.index for _, b in _banques_du_jeu(id(archive), archive).values()]
    for n, d in res.items():
        if n.startswith(PREF_FONT):
            deja.append(lire_banque(d).index)
    return max(deja) + 1


def _nom_banque(index, musique, original):
    return f"{PREF_FONT}{index:02d}_Mod_{musique:03d}_{original}"


# --- partition d'une seule longue note (port de WriteMonoSingleSeq / WriteStereoSingleSeq de SoH)
def _delai(v):
    return struct.pack(">BH", 0xFD, v | 0x8000) if v > 0x7F else struct.pack(">BB", 0xFD, v)


def partition_une_note(duree_s, boucle, stereo):
    """Octets de séquence qui jouent 1 note infinie (instrument 0, et 1 pour le canal droit)."""
    tempo = 1
    delai = 0x7FFF if boucle else min(0x7FFF, int(math.ceil(duree_s / (60.0 / (tempo * 48.0)))) + 1)
    s = bytearray()
    s += bytes([0xD3, 0x20, 0xD5, 0x32]) + struct.pack(">BH", 0xD7, 0b11)
    boucle_pos = len(s)
    n_can = 2 if stereo else 1
    ldchan = len(s)
    for c in range(n_can):
        s += struct.pack(">BH", 0x90 | c, 0)
    s += bytes([0xDB, 127, 0xDD, tempo]) + _delai(delai)
    if boucle:
        s += struct.pack(">BH", 0xFB, boucle_pos)
    s += struct.pack(">BH", 0xD6, 0b11) + b"\xFF"
    # canaux
    couche_pos = []
    entete_can = []
    for c in range(n_can):
        entete_can.append(len(s))
        s += bytes([0xC4])
        couche_pos.append(len(s))
        s += struct.pack(">BH", 0x88 | c, 0)
        pan = (0, 127)[c] if stereo else 64
        s += bytes([0xDD, pan, 0xDF, 127, 0xD3, 0, 0xC1, c]) + _delai(delai) + b"\xFF"
    for c in range(n_can):
        debut = len(s)
        s += bytes([0xC4]) + struct.pack(">BHBB", 39, (0x7FFF - 1) | 0x8000, 0x7F, 1) + b"\xFF"
        struct.pack_into(">H", s, couche_pos[c] + 1, debut)
    for c in range(n_can):
        struct.pack_into(">H", s, ldchan + 3 * c + 1, entete_can[c])
    return bytes(s)


def _banque_une_note(modele, index, chemins, tuning):
    """Banque minimale : un instrument par canal, qui joue l'échantillon donné."""
    env = [struct.pack("<hh", 2, 32700), struct.pack("<hh", 1, 32700),
           struct.pack("<hh", 32700, 29430), struct.pack("<hh", -1, 0)]
    ins = [Instrument(1, 0, 0, 127, 0xEF, list(env), {"bas": None, "haut": None,
                                                    "normal": Son(c, tuning)}) for c in chemins]
    return Banque(modele.entete, index, modele.medium, modele.cache, modele.d1, modele.d2, modele.d3, [], ins, [])


def appliquer_au_mod(projet, archive, res, avert):
    """Ajoute à res (dict chemin -> octets) les ressources des musiques modifiées ; avert : liste de messages."""
    donnees = charger(projet)
    if not donnees["instruments"] and not donnees["musiques"]:
        return
    d = _dossier(projet)
    suivant = _prochain_index(archive, res)
    if suivant > 255:
        avert.append("Musiques : trop de banques, les musiques ne peuvent pas toutes être modifiées.")
        return
    tous = {n: s for n, s in ((num, chemin) for num, _, chemin in liste_musiques(archive))}
    modele_banque = next(iter(_banques_du_jeu(id(archive), archive).values()))[1]
    entiere = {m["musique"] for m in donnees["musiques"]}

    # 1. musiques entières
    for m in donnees["musiques"]:
        num = m["musique"]
        if num not in tous:
            avert.append(f"Musiques : la musique n°{num} n'existe pas, remplacement ignoré.")
            continue
        fichiers = [d / f for f in m["fichiers"]]
        if not all(f.exists() for f in fichiers):
            avert.append(f"Musiques : fichier audio manquant pour la musique n°{num}, remplacement ignoré.")
            continue
        if suivant > 255:
            avert.append("Musiques : trop de banques.")
            break
        seq = lire_sequence(archive.lire(tous[num]))
        chemins = [_ajouter_sample(res, f.stem, f, m["boucle"]) for f in fichiers]
        b = _banque_une_note(modele_banque, suivant, chemins, 1.0)
        res[_nom_banque(suivant, num, "Fichier")] = ecrire_banque(b)
        seq.donnees = partition_une_note(m["duree"], m["boucle"], m["stereo"])
        seq.banques = [suivant]
        res[tous[num]] = ecrire_sequence(seq)
        suivant += 1
        if m["duree"] > 360:
            avert.append(f"Musiques : « {Path(m['source']).name} » dure plus de 6 minutes : elle prendra beaucoup de mémoire.")
        if any(r["musique"] == num for r in donnees["instruments"]):
            avert.append(f"Musiques : la musique n°{num} est remplacée en entier, ses changements d'instruments sont ignorés.")

    # 2. instruments d'une seule musique
    par_musique = {}
    for r in donnees["instruments"]:
        if r["musique"] not in entiere:
            par_musique.setdefault(r["musique"], []).append(r)
    for num, regles in sorted(par_musique.items()):
        if num not in tous:
            avert.append(f"Musiques : la musique n°{num} n'existe pas, instruments ignorés.")
            continue
        seq = lire_sequence(archive.lire(tous[num]))
        nouveaux = list(seq.banques)
        for ancien in dict.fromkeys(seq.banques):
            lot = [r for r in regles if r["banque"] == ancien]
            if not lot:
                continue
            if suivant > 255:
                avert.append("Musiques : trop de banques.")
                break
            chemin_orig, b = banque(archive, ancien)
            b = lire_banque(archive.lire(chemin_orig))  # copie neuve
            applique = 0
            for r in lot:
                cle = (r["type"], r["index"], r["partie"])
                f = d / r["fichier"]
                try:
                    actuel = _lire_son(b, cle)
                except IndexError:
                    actuel = None
                if actuel is None or actuel.chemin != r["original"]:
                    avert.append(f"Musiques : le son {r['type']} n°{r['index']} de la musique n°{num} a changé "
                                 "dans le jeu, remplacement ignoré.")
                    continue
                if not f.exists():
                    avert.append(f"Musiques : fichier audio manquant ({r['fichier']}), remplacement ignoré.")
                    continue
                chemin = _ajouter_sample(res, f.stem, f, r.get("boucle", False))
                _poser_son(b, cle, Son(chemin, actuel.tuning, actuel.ref))
                applique += 1
            if not applique:
                continue
            b.index = suivant
            nom_orig = _num_nom(chemin_orig, PREF_FONT)[1]
            res[_nom_banque(suivant, num, nom_orig)] = ecrire_banque(b)
            nouveaux = [suivant if x == ancien else x for x in nouveaux]
            suivant += 1
        seq.banques = nouveaux
        res[tous[num]] = ecrire_sequence(seq)
    for r in donnees["instruments"]:
        if r["musique"] in tous and r["musique"] not in entiere \
                and r["banque"] not in lire_sequence(archive.lire(tous[r["musique"]])).banques:
            avert.append(f"Musiques : la banque n°{r['banque']} n'est plus utilisée par la musique n°{r['musique']}.")
