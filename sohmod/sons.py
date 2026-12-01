"""Sons du jeu (échantillons : bruitages, voix, instruments) : écouter, remplacer par son propre fichier.

- Les échantillons sont dans oot.o2r : audio/samples/<Nom>_META (ADPCM N64).
- SoH sait charger à la place un XML <Sample> qui pointe vers un WAV/MP3/OGG/FLAC : c'est ce qu'on met dans le mod.
- La hauteur est fixée par les soundfonts (fréquence d'origine) : on convertit donc ton son à la fréquence
  du son d'origine, sinon il serait accéléré ou ralenti.
"""
import re
import struct
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

from .archive import TAILLE_ENTETE

PREFIXE = "audio/samples/"


def liste(archive):
    """[(nom lisible, chemin de ressource)]"""
    return [(n[len(PREFIXE):-len("_META")], n) for n in archive.noms(PREFIXE) if n.endswith("_META")]


@lru_cache(maxsize=4)
def _frequences(id_archive, archive):
    """nom de ressource -> fréquence (Hz), lue dans les soundfonts (chemin du son suivi de son « tuning »)."""
    out = {}
    for f in archive.noms("audio/fonts/"):
        d = archive.lire(f)
        for m in re.finditer(rb"audio/samples/[^\x00]{1,120}?_META", d):
            debut = m.start() - 4
            if debut < 0 or struct.unpack_from("<I", d, debut)[0] != m.end() - m.start():
                continue
            if m.end() + 4 <= len(d):
                t = struct.unpack_from("<f", d, m.end())[0]
                if 0.05 < t < 4:
                    out.setdefault(m.group().decode("utf-8", "replace"), round(t * 32000))
    return out


def frequence(archive, chemin):
    return _frequences(id(archive), archive).get(chemin, 16000)


# ------------------------------------------------------------------ décodage VADPCM (pour écouter l'original)
def lire_echantillon(data):
    k = TAILLE_ENTETE
    codec, medium, _, _ = struct.unpack_from("<BBBB", data, k)
    k += 4
    (taille,) = struct.unpack_from("<I", data, k)
    k += 4
    brut = data[k:k + taille]
    k += taille
    k += 12  # boucle start/end/count
    (n_etat,) = struct.unpack_from("<I", data, k)
    k += 4 + 2 * n_etat
    ordre, npred = struct.unpack_from("<ii", data, k)
    k += 8
    (n_book,) = struct.unpack_from("<I", data, k)
    k += 4
    book = list(struct.unpack_from(f"<{n_book}h", data, k)) if n_book else []
    return codec, brut, ordre, npred, book


def decoder(data):
    """-> numpy int16 (mono). Gère l'ADPCM 4 bits (codec 0) et 2 bits (codec 3), et le PCM 16 bits."""
    codec, brut, ordre, npred, book = lire_echantillon(data)
    if codec in (1, 5):  # S16 brut (gros-boutiste)
        return np.frombuffer(brut[: len(brut) // 2 * 2], ">i2").astype(np.int16)
    petit = codec == 3
    taille_trame = 5 if petit else 9
    coefs = [np.array(book[p * ordre * 8:(p + 1) * ordre * 8]).reshape(ordre, 8) for p in range(npred)] if book else []
    etat = [0] * 16
    sortie = []
    for t in range(0, len(brut) - taille_trame + 1, taille_trame):
        tete = brut[t]
        echelle = 1 << (tete >> 4)
        pred = tete & 0xF
        c = coefs[pred] if pred < len(coefs) else np.zeros((2, 8), int)
        corps = brut[t + 1:t + taille_trame]
        ins = []
        for b in corps:
            if petit:
                for dec in (6, 4, 2, 0):
                    v = (b >> dec) & 3
                    ins.append((v - 4 if v >= 2 else v) * echelle)
            else:
                for v in (b >> 4, b & 15):
                    ins.append((v - 16 if v >= 8 else v) * echelle)
        for demi in range(2):
            ix = ins[demi * 8:demi * 8 + 8]
            out = []
            for i in range(8):
                total = int(c[0][i]) * etat[6] + int(c[1][i]) * etat[7] if ordre >= 2 else int(c[0][i]) * etat[7]
                for j in range(i):
                    total += int(c[1][i - 1 - j]) * ix[j]
                total += ix[i] << 11
                out.append(max(-32768, min(32767, total >> 11)))
            sortie += out
            etat = [0] * 8 + out
    return np.array(sortie, dtype=np.int16)


def exporter_wav(archive, chemin, fichier):
    pcm = decoder(archive.lire(chemin))
    with wave.open(str(fichier), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(frequence(archive, chemin))
        w.writeframes(pcm.tobytes())
    return fichier


# ------------------------------------------------------------------ remplacement
def preparer_remplacement(source, destination, frequence_cible):
    """Ton fichier (wav/mp3/ogg/flac) -> WAV mono 16 bits à la fréquence du son d'origine."""
    import soundfile as sf
    from scipy.signal import resample_poly
    from fractions import Fraction
    x, sr = sf.read(str(source), dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    if sr != frequence_cible:
        f = Fraction(frequence_cible, sr).limit_denominator(1000)
        x = resample_poly(x, f.numerator, f.denominator)
    fort = np.flatnonzero(np.abs(x) > 0.02 * (np.abs(x).max() or 1))
    if len(fort):  # enlève les blancs au début et à la fin (sinon le son arrive en retard)
        x = x[max(0, fort[0] - int(0.005 * sr)):fort[-1] + int(0.03 * sr)]
    crete = np.abs(x).max() or 1
    x = x / crete * 0.9
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    Path(destination).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(destination), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(frequence_cible)
        w.writeframes(pcm.tobytes())
    return len(pcm) / frequence_cible


def ressources_mod(dossier_sons):
    """mod/sons/<Nom>.wav -> {chemin XML: octets, chemin du WAV: octets}"""
    res = {}
    for f in sorted(Path(dossier_sons).glob("*.wav")):
        nom = f.stem
        with wave.open(str(f)) as w:
            n = w.getnframes()
        chemin_wav = f"{PREFIXE}sohmod/{nom}.wav"
        xml = (f'<Sample Version="0" Codec="S16" Medium="Ram" bit26="0" Size="{n * 2}" '
               f'CustomFormat="wav" Path="{chemin_wav}">\n'
               f'    <ADPCMLoop Start="0" End="{n}" Count="0"/>\n</Sample>\n')
        res[f"{PREFIXE}{nom}_META"] = xml.encode() + b"\0"
        res[chemin_wav] = f.read_bytes()
    return res


def jouer(fichier):
    """Joue un WAV sans bloquer (Linux : pw-play/paplay/aplay ; Windows : winsound)."""
    import shutil
    import subprocess
    import sys
    if sys.platform == "win32":
        import winsound
        winsound.PlaySound(str(fichier), winsound.SND_FILENAME | winsound.SND_ASYNC)
        return None
    for lecteur in ("pw-play", "paplay", "aplay", "ffplay"):
        if shutil.which(lecteur):
            args = [lecteur, str(fichier)] + (["-nodisp", "-autoexit"] if lecteur == "ffplay" else [])
            return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    raise FileNotFoundError("aucun lecteur audio trouvé (pw-play, paplay, aplay)")
