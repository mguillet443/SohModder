"""Enregistrer sa voix : micro (sounddevice, ou parecord / arecord / pw-record sous Linux) et effets simples."""
import shutil
import subprocess
import sys
import threading
import wave

import numpy as np

TAUX = 44100


# ------------------------------------------------------------------ enregistrement
class Enregistreur:
    """start() puis stop() -> tableau float32 mono ; .niveau = volume actuel (0..1) pour le vumètre."""

    def __init__(self):
        self.niveau = 0.0
        self.morceaux = []
        self.erreur = None
        self._flux = self._proc = None
        self._actif = False

    @staticmethod
    def moyen():
        """-> texte décrivant ce qui sera utilisé, ou None si aucun micro utilisable"""
        try:
            import sounddevice  # noqa: F401
            return "sounddevice"
        except Exception:  # noqa: BLE001  (module absent ou PortAudio absent)
            pass
        if sys.platform != "win32":
            for o in ("arecord", "pw-record", "parecord"):
                if shutil.which(o):
                    return o
        return None

    def start(self):
        self.morceaux, self.niveau, self.erreur = [], 0.0, None
        m = self.moyen()
        if not m:
            raise RuntimeError("Aucun moyen d'enregistrer : installe la bibliothèque sounddevice "
                               "(pip install sounddevice) ou, sous Linux, arecord / parecord.")
        self._actif = True
        if m == "sounddevice":
            import sounddevice as sd

            def rappel(donnees, _n, _t, _s):
                x = donnees[:, 0].copy()
                self.morceaux.append(x)
                self.niveau = float(np.sqrt(np.mean(x ** 2)) * 4)
            self._flux = sd.InputStream(samplerate=TAUX, channels=1, dtype="float32", callback=rappel)
            self._flux.start()
            return
        cmd = {"parecord": ["parecord", "--raw", "--format=s16le", f"--rate={TAUX}", "--channels=1"],
               "arecord": ["arecord", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(TAUX), "-c", "1"],
               "pw-record": ["pw-record", "--rate", str(TAUX), "--channels", "1", "--format", "s16", "-"]}[m]
        self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        threading.Thread(target=self._lire_tube, daemon=True).start()

    def _lire_tube(self):
        entete = m_entete = True
        reste = b""
        while self._actif and self._proc and self._proc.poll() is None:
            b = self._proc.stdout.read(4410 * 2)
            if not b:
                break
            if entete:  # pw-record écrit un WAV : on saute son en-tête
                entete = False
                if b[:4] == b"RIFF":
                    b = b[44:]
            b = reste + b
            if len(b) % 2:
                b, reste = b[:-1], b[-1:]
            else:
                reste = b""
            x = np.frombuffer(b, "<i2").astype(np.float32) / 32768
            if len(x):
                self.morceaux.append(x)
                self.niveau = float(np.sqrt(np.mean(x ** 2)) * 4)
        if not self.morceaux and self._actif:
            self.erreur = "Le micro n'a rien envoyé (est-il branché et autorisé ?)"

    def stop(self):
        self._actif = False
        if self._flux:
            self._flux.stop()
            self._flux.close()
            self._flux = None
        if self._proc:
            self._proc.terminate()
            try:
                self._proc.wait(2)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None
        self.niveau = 0.0
        return np.concatenate(self.morceaux) if self.morceaux else np.zeros(0, np.float32)


# ------------------------------------------------------------------ fichiers
def ecrire_wav(fichier, x, taux=TAUX):
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(fichier), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taux)
        w.writeframes(pcm.tobytes())


def lire_audio(fichier):
    """-> (float32 mono, taux)"""
    import soundfile as sf
    x, sr = sf.read(str(fichier), dtype="float32", always_2d=True)
    return x.mean(axis=1), sr


# ------------------------------------------------------------------ effets
def vitesse(x, f):
    """lecture f fois plus vite : plus aigu (f>1) ou plus grave (f<1), et plus court / plus long"""
    n = max(1, int(len(x) / f))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def echo(x, taux, delai=0.22, reprises=4, force=0.5):
    n = int(delai * taux)
    out = np.concatenate([x, np.zeros(n * reprises, np.float32)])
    for k in range(1, reprises + 1):
        out[k * n:k * n + len(x)] += x * force ** k
    return out


def robot(x, taux):
    t = np.arange(len(x)) / taux
    y = x * np.sign(np.sin(2 * np.pi * 70 * t)) * 0.6 + x * 0.4          # modulation en anneau (voix de machine)
    y = np.round(y * 24) / 24                                           # un peu de « grésillement » (peu de niveaux)
    n = int(0.006 * taux)
    return (y + 0.5 * np.concatenate([np.zeros(n, np.float32), y[:-n]])).astype(np.float32)


def voix_fee(x, taux):
    y = vitesse(x, 1.55)
    t = np.arange(len(y)) / taux
    y = y * (0.75 + 0.25 * np.sin(2 * np.pi * 9 * t))                   # petit tremblement scintillant
    return echo(y, taux, 0.09, 2, 0.35)


EFFETS = {
    "Aucun effet": lambda x, sr: x,
    "Plus aigu (voix de souris)": lambda x, sr: vitesse(x, 1.35),
    "Plus grave (voix de géant)": lambda x, sr: vitesse(x, 0.72),
    "Voix de fée (aiguë et rapide)": voix_fee,
    "Écho (grotte)": echo,
    "Robot": robot,
}


def normaliser(x, cible=0.9):
    m = float(np.abs(x).max()) if len(x) else 0
    return x * (cible / m) if m > 1e-6 else x


def traiter(x, taux, debut, fin, effet):
    """coupe [debut, fin] (en secondes), applique l'effet, normalise le volume"""
    a, b = int(max(0, debut) * taux), int(min(len(x) / taux, fin) * taux)
    y = np.asarray(x[a:b], np.float32)
    if not len(y):
        raise ValueError("la partie gardée est vide")
    return normaliser(EFFETS[effet](y, taux))


def forme_onde(x, n):
    """n colonnes (min, max) pour dessiner la forme d'onde"""
    if not len(x):
        return np.zeros((n, 2))
    morceaux = np.array_split(x, n)
    return np.array([(m.min(), m.max()) if len(m) else (0, 0) for m in morceaux])
