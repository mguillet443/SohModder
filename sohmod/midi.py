"""MIDI -> vraie musique du jeu (une « séquence » Ocarina of Time qui joue avec les instruments du jeu).

Ce n'est PAS un enregistrement audio : le fichier MIDI est converti en partition du jeu (notes, durées, volume,
panoramique, pitch bend...), jouée par le moteur audio du jeu avec ses propres instruments (flûte, harpe, cordes,
percussions...). Les musiques gardent donc le son « Zelda » et la boucle / le fondu du jeu.

Comment c'est fait (sources de SoH : src/code/audio_seqplayer.c) :
- une séquence = un script « maître » (tempo, activation des canaux), jusqu'à 16 scripts de canal (instrument,
  volume, panoramique, pitch bend) et, pour chaque canal, jusqu'à 4 scripts de « couche » (les notes, une à la fois).
- une chanson MIDI à accords est répartie sur plusieurs couches / canaux (la polyphonie est limitée : 4 notes par canal,
  16 canaux, environ 20 notes à la fois pour toute la console).
- le temps est quantifié au « tick » de la séquence : le tempo est fixé (TEMPO_SEQ), donc 1 tick = 1/153,6 s et
  tous les changements de tempo du MIDI sont convertis en secondes -> ticks.
- une NOUVELLE banque d'instruments est fabriquée, qui rassemble les instruments choisis (échantillons du jeu
  copiés depuis les banques d'origine : orchestre, harpe, ocarina, orgue, guitare...) et les percussions.

Dans le projet : musiques/mNNN.mid (ton fichier) + musiques/musiques.json, clé "midis".

Ce fichier contient aussi un désassembleur (lecture d'une séquence binaire, vérifié sur toutes les musiques du jeu),
un petit lecteur de séquences (pour vérifier ce qui a été écrit) et le rendu audio approximatif de l'aperçu.
"""
import copy
import heapq
import json
import math
import shutil
import struct
import wave
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import musiques as M
from . import sons
from .archive import TAILLE_ENTETE

TEMPO_SEQ = 192                       # octet de tempo écrit dans la séquence
TPS = TEMPO_SEQ * 48 / 60.0           # ticks de séquence par seconde (153,6)
MAX_DELAI = 0x7FFF
VOIX_MAX = 20                         # notes jouées en même temps (le moteur en gère ~20)
FREQ = M.FREQ_MOTEUR

REGLAGES_DEFAUT = {
    "boucle": True,            # la musique tourne en boucle
    "debut_boucle": None,      # secondes ; None = marqueur du MIDI (loopStart) ou début
    "fin_boucle": None,        # secondes ; None = marqueur du MIDI (loopEnd) ou fin
    "banque_modele": 3,        # banque dont on copie les réglages (3 = orchestre)
    "instruments": {},         # {"programme GM": [banque, instrument]} pour changer l'instrument choisi
    "percussions": {},         # {"note GM": ["Nom d'échantillon", accord]} pour changer une percussion
    "transposer": 0,           # demi-tons
    "volume": 100,             # % du volume des canaux
    "vitesse": 1.0,            # 1.0 = tempo du MIDI ; 2.0 = deux fois plus vite
    "canaux_coupes": [],       # numéros de canaux MIDI (1 à 16) à ne pas jouer
    "reverb": 12,              # écho 0..127
}

NOMS_FAMILLES = ["Piano", "Percussions mélodiques", "Orgue", "Guitare", "Basse", "Cordes", "Ensemble de cordes",
                 "Cuivres", "Anches", "Flûtes", "Synthé lead", "Synthé nappe", "Effets synthé", "Instruments du monde",
                 "Percussions", "Bruitages"]


def nom_programme(p):
    return f"{p + 1} ({NOMS_FAMILLES[p // 8]})"


# ====================================================================== lecture MIDI
@dataclass
class NoteMidi:
    debut: float        # secondes
    fin: float
    canal: int          # 0..15
    cle: int            # 0..127
    vel: int
    programme: int      # programme GM en vigueur au début de la note (0..127)


@dataclass
class Midi:
    notes: list
    controles: dict            # canal -> {"vol": [(s, v)], "expr": [...], "pan": [...], "bend": [(s, -1..1 de la plage)]}
    duree: float
    boucle: tuple | None       # (début s, fin s) d'après les marqueurs du fichier
    titre: str = ""
    nb_pistes: int = 0

    def parties(self):
        """[(canal 1-16, programme ou None pour batterie, nb de notes)]"""
        c = {}
        for n in self.notes:
            k = (n.canal, None if n.canal == 9 else n.programme)
            c[k] = c.get(k, 0) + 1
        return sorted(((k[0] + 1, k[1], v) for k, v in c.items()), key=lambda x: -x[2])


def _vlq(d, p):
    v = 0
    while True:
        b = d[p]
        p += 1
        v = (v << 7) | (b & 0x7F)
        if not b & 0x80:
            return v, p


def lire_midi(source):
    """Fichier .mid (chemin ou octets) -> Midi. Gère les formats 0 et 1, le pédale de sustain, les marqueurs de boucle."""
    d = Path(source).read_bytes() if not isinstance(source, (bytes, bytearray)) else bytes(source)
    if d[:4] == b"RIFF" and d[8:12] == b"RMID":      # MIDI dans un conteneur RIFF
        i = d.find(b"MThd")
        d = d[i:]
    if d[:4] != b"MThd":
        raise ValueError("ce fichier n'est pas un fichier MIDI (.mid)")
    taille, = struct.unpack_from(">I", d, 4)
    fmt, nb, division = struct.unpack_from(">HHH", d, 8)
    p = 8 + taille
    pistes = []
    for _ in range(nb):
        if d[p:p + 4] != b"MTrk":
            break
        (n,) = struct.unpack_from(">I", d, p + 4)
        pistes.append(d[p + 8:p + 8 + n])
        p += 8 + n
    if not pistes:
        raise ValueError("fichier MIDI vide")
    evts = []   # (tick, ordre, type, canal, a, b)
    titre = ""
    for ip, t in enumerate(pistes):
        pos, tick, run = 0, 0, 0
        while pos < len(t):
            try:
                dt, pos = _vlq(t, pos)
                tick += dt
                s = t[pos]
                if s == 0xFF:
                    typ = t[pos + 1]
                    ln, pos = _vlq(t, pos + 2)
                    data = t[pos:pos + ln]
                    pos += ln
                    if typ == 0x51 and ln == 3:
                        evts.append((tick, 0, "tempo", 0, int.from_bytes(data, "big"), 0))
                    elif typ in (0x01, 0x06):
                        evts.append((tick, 0, "texte", 0, data.decode("latin-1", "replace").strip().lower(), 0))
                    elif typ == 0x03 and not titre and ip == 0:
                        titre = data.decode("latin-1", "replace").strip()
                    elif typ == 0x2F:
                        evts.append((tick, 9, "fin", 0, 0, 0))
                        break
                    continue
                if s in (0xF0, 0xF7):
                    ln, pos = _vlq(t, pos + 1)
                    pos += ln
                    continue
                if s & 0x80:
                    run = s
                    pos += 1
                st, c = run & 0xF0, run & 0x0F
                if st in (0xC0, 0xD0):
                    a, b = t[pos], 0
                    pos += 1
                else:
                    a, b = t[pos], t[pos + 1]
                    pos += 2
                if st == 0x90 and b > 0:
                    evts.append((tick, 3, "on", c, a, b))
                elif st == 0x80 or st == 0x90:
                    evts.append((tick, 2, "off", c, a, 0))
                elif st == 0xB0:
                    evts.append((tick, 1, "cc", c, a, b))
                elif st == 0xC0:
                    evts.append((tick, 1, "prog", c, a, 0))
                elif st == 0xE0:
                    evts.append((tick, 1, "bend", c, (b << 7) | a, 0))
            except IndexError:
                break
    evts.sort(key=lambda e: (e[0], e[1]))
    # tempo -> secondes
    if division & 0x8000:
        fps = 256 - (division >> 8)
        tps_smpte = fps * (division & 0xFF)

        def sec(tick):
            return tick / tps_smpte
    else:
        tempos = [(0, 500000)] + [(e[0], e[4]) for e in evts if e[2] == "tempo"]
        bornes, cumul, last_t, last_us, acc = [], [], 0, 500000, 0.0
        for tk, us in tempos:
            acc += (tk - last_t) * last_us / 1e6 / division
            bornes.append(tk)
            cumul.append((acc, us))
            last_t, last_us = tk, us
        bornes_np = np.array(bornes)

        def sec(tick):
            i = max(0, int(np.searchsorted(bornes_np, tick, side="right")) - 1)
            a, us = cumul[i]
            return a + (tick - bornes[i]) * us / 1e6 / division
    notes = []
    ctl = {c: {"vol": [], "expr": [], "pan": [], "bend": []} for c in range(16)}
    prog = [0] * 16
    pedale = [False] * 16
    en_cours = {}                      # (canal, cle) -> [(debut s, vel, prog)]
    en_attente = {}                    # (canal, cle) -> idem, relâchées mais pédale appuyée
    plage = [2.0] * 16                 # plage du pitch bend (demi-tons)
    rpn = [(127, 127)] * 16
    debut_boucle = fin_boucle = None
    fin_morceau = 0.0

    def fermer(c, k, t_s):
        lst = en_cours.get((c, k))
        if lst:
            t0, v, pr = lst.pop(0)
            notes.append(NoteMidi(t0, max(t_s, t0 + 0.01), c, k, v, pr))

    for tick, _, typ, c, a, b in evts:
        s = sec(tick)
        fin_morceau = max(fin_morceau, s)
        if typ == "on":
            en_cours.setdefault((c, a), []).append((s, b, prog[c]))
        elif typ == "off":
            if pedale[c] and en_cours.get((c, a)):
                en_attente.setdefault((c, a), []).append(s)
                # on garde la note jusqu'au relâchement de la pédale
                lst = en_cours[(c, a)]
                t0, v, pr = lst.pop(0)
                en_attente[(c, a)][-1] = (t0, v, pr)
            else:
                fermer(c, a, s)
        elif typ == "prog":
            prog[c] = a
        elif typ == "bend":
            ctl[c]["bend"].append((s, (a - 8192) / 8192.0 * plage[c]))
        elif typ == "cc":
            if a == 7:
                ctl[c]["vol"].append((s, b))
            elif a == 11:
                ctl[c]["expr"].append((s, b))
            elif a == 10:
                ctl[c]["pan"].append((s, b))
            elif a == 64:
                nouvelle = b >= 64
                if pedale[c] and not nouvelle:
                    for (cc, k), lst in list(en_attente.items()):
                        if cc == c:
                            for t0, v, pr in lst:
                                notes.append(NoteMidi(t0, max(s, t0 + 0.01), c, k, v, pr))
                            del en_attente[(cc, k)]
                pedale[c] = nouvelle
            elif a == 101:
                rpn[c] = (b, rpn[c][1])
            elif a == 100:
                rpn[c] = (rpn[c][0], b)
            elif a == 6 and rpn[c] == (0, 0):
                plage[c] = float(b) or 2.0
            elif a in (111, 116) and debut_boucle is None:
                debut_boucle = s
            elif a == 117 and fin_boucle is None:
                fin_boucle = s
            elif a == 123:   # tous les sons coupés
                for k in [k for (cc, k) in en_cours if cc == c]:
                    while en_cours.get((c, k)):
                        fermer(c, k, s)
        elif typ == "texte":
            txt = a.replace(" ", "").replace("_", "")
            if txt in ("loopstart", "[", "loop"):
                debut_boucle = debut_boucle if debut_boucle is not None else s
            elif txt in ("loopend", "]") and fin_boucle is None:
                fin_boucle = s
    for (c, k), lst in list(en_cours.items()):
        while lst:
            fermer(c, k, fin_morceau)
    for (c, k), lst in en_attente.items():
        for t0, v, pr in lst:
            notes.append(NoteMidi(t0, max(fin_morceau, t0 + 0.01), c, k, v, pr))
    notes.sort(key=lambda n: (n.debut, n.cle))
    if not notes:
        raise ValueError("ce fichier MIDI ne contient aucune note")
    duree = max(n.fin for n in notes)
    boucle = None
    if debut_boucle is not None or fin_boucle is not None:
        boucle = (debut_boucle or 0.0, fin_boucle if fin_boucle is not None else duree)
        if boucle[1] - boucle[0] < 0.2:
            boucle = None
    return Midi(notes, ctl, duree, boucle, titre, len(pistes))


# ====================================================================== instruments du jeu
def _noms_gm(p):
    """Programme GM -> liste d'échantillons du jeu à essayer (le premier trouvé gagne)."""
    if p < 8:
        return ["Piano", "Harpsichord"]
    if p < 12:
        return ["Glockenspiel", "Marimba 1"]
    if p == 12:
        return ["Marimba 1"]
    if p < 16:
        return ["Glockenspiel", "Church Bell"]
    if p < 24:
        return ["Church Organ", "Accordion"]
    if p < 26:
        return ["Acoustic Guitar 1", "Harp 2"]
    if p < 32:
        return ["Guitar", "Acoustic Guitar 1"]
    if p < 40:
        return ["Bass Guitar", "Tuba", "Bassoon"]
    if p == 40:
        return ["Fiddle", "Strings 1"]
    if p == 41:
        return ["Viola", "Strings 1"]
    if p < 44:
        return ["Strings 1", "Viola"]
    if p == 44:
        return ["Strings 2", "Strings 1"]
    if p == 45:
        return ["Pizzicato Violin", "Harp 3"]
    if p == 46:
        return ["Harp 2", "Harp 3"]
    if p == 47:
        return ["Strings (Low)", "Strings 1"]
    if p < 52:
        return ["Strings 1", "Viola"]
    if p < 55:
        return ["Vocal Aahs", "Vocal Oohs"]
    if p == 55:
        return ["Strings 1"]
    if p == 56 or p == 59:
        return ["Trumpet"]
    if p == 57:
        return ["Trombone"]
    if p == 58:
        return ["Tuba"]
    if p == 60:
        return ["Horn"]
    if p < 64:
        return ["Horn", "Trumpet"]
    if p < 68:
        return ["Clarinet", "Oboe"]
    if p in (68, 69, 111):
        return ["Oboe"]
    if p == 70:
        return ["Bassoon"]
    if p == 71:
        return ["Clarinet"]
    if p == 79:
        return ["Ocarina_Looped", "Flute"]
    if p < 80:
        return ["Flute"]
    if p < 88:
        return ["Crystal Synth", "Accordion"]
    if p < 96:
        return ["Vocal Oohs", "Strings 1"]
    if p < 104:
        return ["Haunting Wind", "Crystal Synth"]
    if p == 104:
        return ["Sitar"]
    if p == 105:
        return ["Banjo", "Banjo (Low)"]
    if p in (106, 107):
        return ["Koto", "Sitar"]
    if p == 108:
        return ["Marimba 1"]
    if p == 109:
        return ["Accordion"]
    if p == 110:
        return ["Fiddle"]
    if p == 112:
        return ["Glockenspiel"]
    if p == 113:
        return ["Cowbell"]
    if p == 114:
        return ["Steel Drum"]
    if p < 120:
        return ["Gong", "Windchimes"]
    return ["Haunting Wind", "Ghostly Wind"]


@lru_cache(maxsize=4)
def _catalogue(id_archive, archive):
    """Cherche dans toutes les banques du jeu :
    - instruments : nom d'échantillon (partie « normal » ou autre) -> (banque, index)
    - echantillons : nom -> (chemin, accord, release, pan, enveloppe) pour fabriquer des percussions"""
    instr, ech = {}, {}
    perc_ech = {}
    for idx, (chemin, b) in sorted(M._banques_du_jeu(id_archive, archive).items()):
        if idx < 3:        # banques d'effets sonores et d'ambiance : pas pour la musique
            continue
        for i, ins in enumerate(b.instruments):
            if not ins.valide:
                continue
            for partie in ("normal", "bas", "haut"):
                s = ins.sons[partie]
                if s and s.chemin:
                    nom = s.chemin[len(M.PREF_SAMPLE):-5]
                    if partie == "normal" or nom not in instr:
                        instr.setdefault(nom, (idx, i))
                    ech.setdefault(nom, (s.chemin, s.tuning, ins.release, 64, None))
        for pc in b.percussions:
            if pc.son and pc.son.chemin:
                nom = pc.son.chemin[len(M.PREF_SAMPLE):-5]
                perc_ech.setdefault(nom, (pc.son.chemin, pc.son.tuning, pc.release, pc.pan, list(pc.enveloppe)))
    ech.update(perc_ech)      # une vraie percussion est préférée
    return instr, ech


def instrument_pour_programme(archive, programme, reglages=None):
    """-> (banque, index) de l'instrument du jeu choisi pour ce programme GM."""
    r = (reglages or {}).get("instruments", {}).get(str(programme))
    if r:
        return int(r[0]), int(r[1])
    instr, _ = _catalogue(id(archive), archive)
    for nom in _noms_gm(programme):
        if nom in instr:
            return instr[nom]
    return instr.get("Strings 1", (3, 10))


def liste_instruments_jeu(archive):
    """[(banque, index, nom lisible)] de tous les instruments des banques musicales (pour le choix de l'utilisateur)."""
    out = []
    for idx, (chemin, b) in sorted(M._banques_du_jeu(id(archive), archive).items()):
        if idx < 3:
            continue
        for i, ins in enumerate(b.instruments):
            if ins.valide and ins.sons["normal"] and ins.sons["normal"].chemin:
                nom = ins.sons["normal"].chemin[len(M.PREF_SAMPLE):-5]
                out.append((idx, i, nom))
    return out


# note GM de batterie -> (nom d'échantillon, facteur d'accord, durée max en secondes)
BATTERIE_GM = {
    35: ("Bass Drum 1", 1.4, .4), 36: ("Bass Drum 1", 1.6, .4), 37: ("Drum Sidestick", 1.0, .15),
    38: ("Snare Drum 1", 1.0, .3), 39: ("Clap", 1.0, .3), 40: ("Snare Drum 2", 1.0, .3),
    41: ("Timpani", 1.2, .5), 43: ("Timpani", 1.4, .5), 45: ("Timpani", 1.6, .5), 47: ("Timpani", 1.8, .5),
    48: ("Timpani", 2.0, .5), 50: ("Timpani", 2.2, .5),
    42: ("Cymbal", 2.4, .07), 44: ("Cymbal", 2.6, .07), 46: ("Cymbal", 2.2, .35),
    49: ("Cymbal", 1.4, 1.5), 51: ("Cymbal", 1.7, .8), 52: ("Cymbal", 1.2, 1.2), 53: ("Finger Cymbals", 1.0, .5),
    54: ("Shaker", 1.0, .15), 55: ("Cymbal", 1.3, 1.0), 56: ("Cowbell", 1.0, .3), 57: ("Cymbal", 1.5, 1.5),
    59: ("Cymbal", 1.8, .8), 60: ("Tom Drum", 1.0, .2), 61: ("Tom Drum", 0.8, .2), 62: ("Tom Drum", 1.3, .2),
    63: ("Tom Drum", 1.1, .2), 64: ("Tom Drum", 0.9, .2), 69: ("Shaker", 1.0, .15), 70: ("Shaker", 1.2, .15),
    75: ("Melodic Wooden Clacking", 1.0, .1),
}
BATTERIE_DEFAUT = ("Tom Drum", 1.0, .3)


def percussion_pour_note(archive, note, reglages=None):
    """-> (chemin d'échantillon, accord, release, pan, enveloppe, durée max s)"""
    _, ech = _catalogue(id(archive), archive)
    modele = M.banque(archive, 3)[1].percussions[0]
    r = (reglages or {}).get("percussions", {}).get(str(note))
    if r:
        nom, accord = r[0], float(r[1])
        duree = BATTERIE_GM.get(note, BATTERIE_DEFAUT)[2]
    else:
        nom, fact, duree = BATTERIE_GM.get(note, BATTERIE_DEFAUT)
        accord = None
    if nom not in ech:
        nom = "Snare Drum 1"
    chemin, base, rel, pan, env = ech[nom]
    if accord is None:
        accord = base * fact
    return chemin, accord, (rel if env else modele.release), (pan if env else modele.pan), (env or list(modele.enveloppe)), duree


# ====================================================================== assembleur de séquence
class _Asm:
    def __init__(self):
        self.b = bytearray()
        self.etiq = {}
        self.fix = []

    def __len__(self):
        return len(self.b)

    def u8(self, *v):
        self.b += bytes(x & 0xFF for x in v)

    def s16(self, v):
        self.b += struct.pack(">H", v & 0xFFFF)

    def ref(self, nom):
        self.fix.append((len(self.b), nom))
        self.b += b"\0\0"

    def etiquette(self, nom):
        self.etiq[nom] = len(self.b)

    def comp(self, v):
        if v < 0x80:
            self.b += bytes([v])
        else:
            self.b += struct.pack(">H", v | 0x8000)

    def fd(self, ticks):
        """Attend ticks ticks (commande de délai, découpée si trop long)."""
        while ticks > 0:
            n = min(ticks, MAX_DELAI)
            self.u8(0xFD)
            self.comp(n)
            ticks -= n

    def repos(self, ticks):
        while ticks > 0:
            n = min(ticks, MAX_DELAI)
            self.u8(0xC0)
            self.comp(n)
            ticks -= n

    def octets(self):
        for pos, nom in self.fix:
            struct.pack_into(">H", self.b, pos, self.etiq[nom])
        return bytes(self.b)


@dataclass
class Compilation:
    donnees: bytes
    banque: object
    avert: list
    infos: dict
    notes: list = field(default_factory=list)   # (canal, couche, tick début, tick fin, n écrit, vélocité)
    boucle: tuple | None = None                  # (tick début, tick fin)
    fin: int = 0                                 # tick de fin du morceau


def _evenements_canal(ctl, vit, volume_pc):
    """Contrôleurs MIDI d'un canal -> {"vol": [(tick, 0..127)], "pan": [...], "bend": [...]} (éclaircis)."""
    def tk(s):
        return int(round(s / vit * TPS))

    # volume = CC7 * expression
    pts = sorted([(t, "v", v) for t, v in ctl["vol"]] + [(t, "e", v) for t, v in ctl["expr"]])
    v7, ex, vol = 100, 127, []
    for t, k, v in pts:
        if k == "v":
            v7 = v
        else:
            ex = v
        vol.append((tk(t), max(0, min(127, round(v7 / 127.0 * ex / 127.0 * 127 * volume_pc / 100.0)))))
    pan = [(tk(t), v) for t, v in ctl["pan"]]
    bend = [(tk(t), max(-128, min(127, int(round(v / 2.0 * 128))))) for t, v in ctl["bend"]]

    def eclaircir(lst, fenetre):
        d = {}
        for t, v in lst:
            d[t] = v
        out, dernier_t, dernier_v = [], -10 ** 9, None
        for t in sorted(d):
            if d[t] == dernier_v:
                continue
            if t - dernier_t < fenetre and out:
                out[-1] = (out[-1][0], d[t])      # on garde la dernière valeur de la salve, à l'instant de la salve
            else:
                out.append((t, d[t]))
                dernier_t = t
            dernier_v = d[t]
        return out
    return {"vol": eclaircir(vol, 2), "pan": eclaircir(pan, 2), "bend": eclaircir(bend, 3)}


def _etat_a(evts, t, defaut):
    v = defaut
    for tt, vv in evts:
        if tt <= t:
            v = vv
        else:
            break
    return v


def compiler(midi, archive, reglages=None):
    """Midi -> Compilation (séquence binaire + banque d'instruments)."""
    R = dict(REGLAGES_DEFAUT)
    R.update(reglages or {})
    avert = []
    vit = float(R["vitesse"]) or 1.0

    def tk(s):
        return int(round(s / vit * TPS))

    coupes = {int(c) - 1 for c in R["canaux_coupes"]}
    # --- notes -> parties (un canal MIDI x un programme)
    parties = {}
    for n in midi.notes:
        if n.canal in coupes:
            continue
        cle = (n.canal, "P" if n.canal == 9 else n.programme)
        t0, t1 = tk(n.debut), tk(n.fin)
        parties.setdefault(cle, []).append([t0, max(t1, t0 + 1), n.cle, n.vel])
    if not parties:
        raise ValueError("aucune note à jouer")
    fin_morceau = max(n[1] for p in parties.values() for n in p)
    # --- boucle
    boucle = None
    if R["boucle"]:
        ls, le = R["debut_boucle"], R["fin_boucle"]
        if ls is None and midi.boucle:
            ls = midi.boucle[0]
        if le is None and midi.boucle:
            le = midi.boucle[1]
        ls_t = tk(ls) if ls is not None else 0
        le_t = tk(le) if le is not None else fin_morceau
        le_t = min(le_t, fin_morceau)
        if le_t - ls_t >= 8:
            boucle = (ls_t, le_t)
        else:
            avert.append("Boucle ignorée : la partie bouclée est trop courte.")
    total = boucle[1] if boucle else fin_morceau
    # --- découpage des notes autour de la boucle, durées de percussions
    for (canal, prog), lst in parties.items():
        res = []
        for t0, t1, k, v in lst:
            if prog == "P":
                dmax = BATTERIE_GM.get(k, BATTERIE_DEFAUT)[2]
                t1 = min(t1, t0 + max(2, int(dmax * TPS)))
            if boucle:
                ls_t, le_t = boucle
                if t0 >= le_t:
                    continue
                t1 = min(t1, le_t)
                if t0 < ls_t < t1:
                    res.append([t0, ls_t, k, v])
                    res.append([ls_t, t1, k, v])
                    continue
            elif t0 >= total:
                continue
            res.append([t0, t1, k, v])
        parties[(canal, prog)] = sorted(res)
    # --- limite de notes en même temps (le moteur audio n'en joue qu'une vingtaine)
    tous = sorted(((n[0], i, id(n), n, p) for p, lst in parties.items() for i, n in enumerate(lst)))
    actives = []     # tas des fins
    ignorees = 0
    supprimer = set()
    for t0, _, nid, n, p in tous:
        while actives and actives[0] <= t0:
            heapq.heappop(actives)
        if len(actives) >= VOIX_MAX:
            supprimer.add(nid)
            ignorees += 1
            continue
        heapq.heappush(actives, n[1] + 6)          # + la fin du son (relâchement)
    if ignorees:
        for p in parties:
            parties[p] = [n for n in parties[p] if id(n) not in supprimer]
        avert.append(f"{ignorees} note(s) ignorée(s) : trop de notes en même temps pour la console "
                     f"(maximum environ {VOIX_MAX}).")
    parties = {p: l for p, l in parties.items() if l}
    # --- instruments et percussions de la nouvelle banque
    modele_chemin, modele_banque = M.banque(archive, int(R["banque_modele"]))
    nouv_instr, nouv_perc, ids_instr, ids_perc = [], [], {}, {}
    infos_instr = []

    def id_instrument(prog):
        src = instrument_pour_programme(archive, prog, R)
        if src not in ids_instr:
            if len(nouv_instr) >= 100:
                src = ids_instr and next(iter(ids_instr))
            else:
                ids_instr[src] = len(nouv_instr)
                nouv_instr.append(copy.deepcopy(M.banque(archive, src[0])[1].instruments[src[1]]))
                infos_instr.append((prog, src))
        return ids_instr[src]

    def id_percussion(note):
        chemin, accord, rel, pan, env, _ = percussion_pour_note(archive, note, R)
        cle = (chemin, round(accord, 4))
        if cle not in ids_perc:
            ids_perc[cle] = len(nouv_perc)
            nouv_perc.append(M.Percussion(rel, pan, 0, list(env), M.Son(chemin, accord, 1), 1))
        return ids_perc[cle]

    # --- polyphonie -> couches -> canaux
    transpo = int(R["transposer"])
    ordre = sorted(parties, key=lambda p: -len(parties[p]))
    couches_besoin = {}
    for p in ordre:
        slots = []
        for t0, t1, k, v in parties[p]:
            for i, f in enumerate(slots):
                if f <= t0:
                    slots[i] = t1
                    break
            else:
                slots.append(t1)
        couches_besoin[p] = len(slots)
    if len(ordre) > 16:
        for p in ordre[16:]:
            avert.append(f"Canal MIDI {p[0] + 1} (instrument {p[1]}) ignoré : la musique du jeu a au plus 16 canaux.")
        ordre = ordre[:16]
    nb_can = {p: 1 for p in ordre}
    for _ in range(16 - len(ordre)):
        cand = max(ordre, key=lambda p: couches_besoin[p] - 4 * nb_can[p])
        if couches_besoin[cand] - 4 * nb_can[cand] <= 0:
            break
        nb_can[cand] += 1
    # canaux de la séquence : (partie, numéro de sous-canal) -> liste de 4 couches
    canaux = []
    perdues = 0
    for p in ordre:
        n_slots = 4 * nb_can[p]
        slots = []     # fin de chaque couche
        affect = []
        for t0, t1, k, v in parties[p]:
            for i, f in enumerate(slots):
                if f <= t0:
                    slots[i] = t1
                    affect.append(i)
                    break
            else:
                if len(slots) < n_slots:
                    slots.append(t1)
                    affect.append(len(slots) - 1)
                else:
                    affect.append(None)
                    perdues += 1
        for c in range(nb_can[p]):
            couches = [[] for _ in range(4)]
            for note, i in zip(parties[p], affect):
                if i is not None and i // 4 == c:
                    couches[i % 4].append(note)
            if any(couches):
                canaux.append((p, couches))
    if perdues:
        avert.append(f"{perdues} note(s) ignorée(s) : trop d'accords à la fois sur un même instrument.")
    # --- écriture
    a = _Asm()
    mask = 0
    for i in range(len(canaux)):
        mask |= 1 << i
    a.u8(0xD3, 0x20, 0xD5, 0x32, 0xD7)
    a.s16(mask)
    for i in range(len(canaux)):
        a.u8(0x90 | i)
        a.ref(f"c{i}")
    a.u8(0xDB, 127, 0xDD, TEMPO_SEQ)
    if boucle:
        a.etiquette("maitre")
        a.fd(MAX_DELAI)
        a.u8(0xFB)
        a.ref("maitre")
    else:
        a.fd(total + int(TPS * 1.0))
        a.u8(0xD6)
        a.s16(mask)
        a.u8(0xFF)
    ecrites = []
    ctl_cache = {}
    for i, ((canal, prog), couches) in enumerate(canaux):
        if canal not in ctl_cache:
            ctl_cache[canal] = _evenements_canal(midi.controles[canal], vit, R["volume"])
        ev = ctl_cache[canal]
        perc = prog == "P"
        a.etiquette(f"c{i}")
        a.u8(0xC4)
        if perc:
            a.u8(0xC1, 0x7F)
        else:
            a.u8(0xC1, id_instrument(prog))
        a.u8(0xD4, int(R["reverb"]))
        # événements du canal : (tick, octets)
        liste = []
        for nom, op in (("vol", 0xDF), ("pan", 0xDD), ("bend", 0xEE)):
            for t, v in ev[nom]:
                liste.append((t, op, v))
        liste.sort(key=lambda e: (e[0], e[1]))
        ls_t, le_t = boucle if boucle else (0, total)

        def etat(nom, defaut, t):
            return _etat_a(ev[nom], t, defaut)
        vol0 = int(round(100 * R["volume"] / 100))
        a.u8(0xDF, etat("vol", vol0, 0))
        a.u8(0xDD, etat("pan", 64, 0))
        a.u8(0xEE, etat("bend", 0, 0) & 0xFF)
        # couches
        for k, notes in enumerate(couches):
            if notes:
                a.u8(0x88 | k)
                a.ref(f"l{i}_{k}")
        cur = 0
        avant = [e for e in liste if e[0] < ls_t] if boucle else []
        dedans = [e for e in liste if (not boucle) or (ls_t <= e[0] < le_t)]
        if boucle:
            # événements avant la boucle, puis étiquette + état au début de la boucle
            for t, op, v in avant:
                if t > 0:
                    a.fd(t - cur)
                    cur = t
                    a.u8(op, v)
            a.fd(ls_t - cur)
            cur = ls_t
            a.etiquette(f"cb{i}")
            a.u8(0xDF, etat("vol", vol0, ls_t))
            a.u8(0xDD, etat("pan", 64, ls_t))
            a.u8(0xEE, etat("bend", 0, ls_t) & 0xFF)
            for t, op, v in dedans:
                if t > ls_t:
                    a.fd(t - cur)
                    cur = t
                    a.u8(op, v)
            a.fd(le_t - cur)
            a.u8(0xFB)
            a.ref(f"cb{i}")
        else:
            for t, op, v in dedans:
                if t > 0:
                    a.fd(t - cur)
                    cur = t
                    a.u8(op, v)
            a.fd(total + int(TPS * 0.8) - cur)
            a.u8(0xFF)
    # scripts de couches
    for i, ((canal, prog), couches) in enumerate(canaux):
        perc = prog == "P"
        for k, notes in enumerate(couches):
            if not notes:
                continue
            a.etiquette(f"l{i}_{k}")
            T = 0
            cur = 0
            ls_t, le_t = boucle if boucle else (0, total)
            apres_boucle = False

            def ecrire_note(n):
                nonlocal T, cur
                t0, t1, cle, vel = n
                if perc:
                    nn = id_percussion(cle)
                else:
                    nn = cle - 21 + transpo
                    while nn < 0:
                        nn += 12
                    while nn > 127:
                        nn -= 12
                if not (T <= nn <= T + 63):
                    T = max(0, min(nn - 31, 64))
                    a.u8(0xC2, T)
                dur = max(1, min(t1 - t0, MAX_DELAI))
                a.repos(t0 - cur)
                a.u8(0x40 | (nn - T))
                a.comp(dur)
                a.u8(max(1, min(127, vel)))
                ecrites.append((i, k, t0, t0 + dur, nn, vel))
                cur = t0 + dur
            for n in notes:
                if boucle and not apres_boucle and n[0] >= ls_t:
                    a.repos(ls_t - cur)
                    cur = ls_t
                    a.etiquette(f"lb{i}_{k}")
                    a.u8(0xC2, T)
                    apres_boucle = True
                ecrire_note(n)
            if boucle:
                if not apres_boucle:
                    a.repos(ls_t - cur)
                    cur = ls_t
                    a.etiquette(f"lb{i}_{k}")
                    a.u8(0xC2, T)
                a.repos(le_t - cur)
                a.u8(0xFB)
                a.ref(f"lb{i}_{k}")
            else:
                a.u8(0xFF)
    donnees = a.octets()
    if len(donnees) > 60000:
        avert.append("La partition est très grosse : le jeu risque de la refuser.")
    banque = M.Banque(modele_banque.entete, 0, modele_banque.medium, modele_banque.cache, modele_banque.d1,
                      modele_banque.d2, modele_banque.d3, nouv_perc, nouv_instr, [])
    nb_notes = sum(len(c) for _, cs in canaux for c in cs)
    infos = {"canaux": len(canaux), "notes": nb_notes, "ignorees": ignorees + perdues,
             "duree": total / TPS, "taille": len(donnees), "instruments": infos_instr,
             "percussions": [(c, round(t, 3)) for c, t in ids_perc]}
    return Compilation(donnees, banque, avert, infos, ecrites, boucle, total)


# ====================================================================== désassembleur
def _fmt_table():
    """Table D_80130520 de audio_seqplayer.c : nombre et taille des arguments des commandes 0xB0..0xFF."""
    t = [129, 0, 129, 1, 0, 0, 0, 129, 1, 1, 1, 66, 129, 194, 0, 0, 0, 1, 129, 0, 0, 0, 1, 66, 1, 1, 1, 129, 1, 1, 129,
         129, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 129, 1, 1, 1, 129, 1, 1, 3, 3, 1, 0, 1, 1, 129, 3, 1, 0, 2, 0, 1, 1, 130,
         0, 1, 1, 1, 1, 129, 0, 0, 1, 129, 129, 129, 129, 0, 0, 0]
    out = {}
    for i, v in enumerate(t):
        n, hb, f = v & 3, v, ""
        for _ in range(n):
            f += "H" if hb & 0x80 else "B"
            hb = (hb << 1) & 0xFF
        out[0xB0 + i] = f
    out[0xE8] = "BBBBBBBB"      # 3 arguments + 5 octets
    out[0xFD] = "C"             # délai (entier compressé)
    return out


_TABLE = _fmt_table()
_MAITRE = {0xF1: "B", 0xF0: "", 0xDF: "B", 0xDE: "B", 0xDD: "B", 0xDC: "B", 0xDA: "BH", 0xDB: "B", 0xD9: "B",
           0xD7: "H", 0xD6: "H", 0xD5: "B", 0xD4: "", 0xD3: "B", 0xD2: "H", 0xD1: "H", 0xD0: "B", 0xCE: "B",
           0xCD: "H", 0xCC: "B", 0xC9: "B", 0xC8: "B", 0xC7: "BH", 0xC6: "", 0xC5: "H", 0xEF: "HB", 0xC4: "BB"}
_COUCHE = {0xC1: "B", 0xCA: "B", 0xC9: "B", 0xC2: "B", 0xC4: "", 0xC5: "", 0xC3: "C", 0xC6: "B", 0xC8: "",
           0xCB: "HB", 0xCF: "B", 0xCC: "", 0xCD: "B", 0xCE: "B", 0xC0: "C"}
NOMS_FLUX = {0xF2: "bltz", 0xF3: "beqz", 0xF4: "jump_rel", 0xF5: "bgez", 0xF6: "break", 0xF7: "loopend", 0xF8: "loop",
             0xF9: "bltz_abs", 0xFA: "beqz_abs", 0xFB: "jump", 0xFC: "call", 0xFD: "delay", 0xFE: "delay1", 0xFF: "end"}


def _fmt(contexte, op, args_deja=(), large=False):
    """Format des arguments d'une commande (B = octet, H = 16 bits, C = entier compressé)."""
    if op >= 0xF2:
        return _TABLE[op]
    if contexte == "maitre":
        if op >= 0xC0:
            return _MAITRE.get(op, "")
        return {0x90: "H", 0xA0: "H", 0xB0: "BH", 0x60: "BB"}.get(op & 0xF0, "")
    if contexte == "canal":
        if op >= 0xB0:
            return _TABLE[op]
        if op >= 0x70:
            return "H" if (op & 0xF8) in (0x78, 0x88) else ""
        return {0x20: "H", 0x30: "B", 0x40: "B"}.get(op & 0xF0, "")
    # couche
    if op >= 0xC0:
        if op == 0xC7:
            mode = args_deja[0] if args_deja else 0
            return "BB" + ("B" if mode & 0x80 else "C")
        return _COUCHE.get(op, "")
    t = op & 0xC0
    if large:
        return {0x00: "CBB", 0x40: "CB", 0x80: "BB"}[t]
    return "C" if t == 0 else ""


def _lire_arg(d, p, f):
    if f == "B":
        return d[p], p + 1
    if f == "H":
        return (d[p] << 8) | d[p + 1], p + 2
    if d[p] & 0x80:
        v = ((d[p] << 8) & 0x7F00) | d[p + 1]
        return (v | 0x10000 if v < 0x80 else v), p + 2
    return d[p], p + 1


def _ecrire_arg(f, v):
    if f == "B":
        return bytes([v])
    if f == "H":
        return struct.pack(">H", v)
    if v & 0x10000 or v >= 0x80:
        return struct.pack(">H", (v & 0x7FFF) | 0x8000)
    return bytes([v])


@dataclass
class Instr:
    pos: int
    contexte: str
    op: int
    args: tuple
    longueur: int
    large: bool = False

    def octets(self):
        out = bytes([self.op])
        args = list(self.args)
        fm = _fmt(self.contexte, self.op, args[:1], self.large)
        for f, v in zip(fm, args):
            out += _ecrire_arg(f, v)
        return out

    def texte(self):
        c, op = self.contexte, self.op
        if op >= 0xF2:
            nom = NOMS_FLUX[op]
        elif c == "couche" and op < 0xC0:
            nom = "note"
        else:
            nom = f"cmd_{op:02X}"
        return f"{self.pos:04X}: {nom} " + " ".join(f"{(v & 0xFFFF):X}" for v in self.args)


def decoder_instruction(d, p, contexte, large=False):
    op = d[p]
    q = p + 1
    args = []
    fm = _fmt(contexte, op, (), large)
    i = 0
    while i < len(fm):
        v, q = _lire_arg(d, q, fm[i])
        args.append(v)
        i += 1
        if contexte == "couche" and op == 0xC7 and i == 1:   # le format dépend du premier argument
            fm = _fmt(contexte, op, args, large)
    return Instr(p, contexte, op, tuple(args), q - p, large)


def desassembler(data):
    """Séquence binaire (partie « donnees ») -> (instructions atteignables triées, erreurs).
    Suit les sauts, appels, boucles, canaux et couches à partir du début."""
    d = bytes(data)
    vu = {}                 # (pos, contexte, large) -> Instr
    erreurs = []
    pile = [(0, "maitre", False)]
    cibles = []
    while pile:
        p, ctx, large = pile.pop()
        while 0 <= p < len(d):
            cle = (p, ctx, large)
            if cle in vu:
                break
            try:
                ins = decoder_instruction(d, p, ctx, large)
            except IndexError:
                erreurs.append(f"instruction tronquée en {p:04X}")
                break
            vu[cle] = ins
            op, a = ins.op, ins.args
            suite = p + ins.longueur
            if op >= 0xF2:
                if op == 0xFF:
                    break
                if op in (0xFB,):
                    cibles.append((a[0], ctx))
                    pile.append((a[0], ctx, large))
                    break
                if op in (0xFC, 0xF5, 0xF9, 0xFA):
                    cibles.append((a[0], ctx))
                    pile.append((a[0], ctx, large))
                elif op in (0xF2, 0xF3, 0xF4):
                    rel = a[0] - 256 if a[0] >= 128 else a[0]
                    cibles.append((suite + rel, ctx))
                    pile.append((suite + rel, ctx, large))
                    if op == 0xF4:
                        break
                p = suite
                continue
            if ctx == "maitre":
                if op < 0xC0:
                    h = op & 0xF0
                    if h == 0x90:
                        cibles.append((a[0], "canal"))
                        pile.append((a[0], "canal", False))
                    elif h == 0xA0:
                        rel = a[0] - 65536 if a[0] >= 32768 else a[0]
                        cibles.append((suite + rel, "canal"))
                        pile.append((suite + rel, "canal", False))
            elif ctx == "canal":
                if op == 0xC3:
                    large = False
                elif op == 0xC4:
                    large = True
                elif 0x88 <= op <= 0x8F:
                    cibles.append((a[0], "couche"))
                    pile.append((a[0], "couche", large))
                elif 0x78 <= op <= 0x7F:
                    rel = a[0] - 65536 if a[0] >= 32768 else a[0]
                    cibles.append((suite + rel, "couche"))
                    pile.append((suite + rel, "couche", large))
                elif 0x20 <= op <= 0x2F:
                    cibles.append((a[0], "canal"))
                    pile.append((a[0], "canal", False))
            p = suite
    ins = sorted(vu.values(), key=lambda i: i.pos)
    debuts = {i.pos for i in ins}
    for t, ctx in cibles:
        if t not in debuts:
            erreurs.append(f"saut vers {t:04X} qui n'est pas le début d'une instruction")
    # chevauchements
    fin = -1
    for i in ins:
        if i.pos < fin and i.pos not in (j.pos for j in ins if j.pos == i.pos and j is not i):
            pass
        fin = max(fin, i.pos + i.longueur)
    return ins, erreurs


def verifier_desassemblage(data):
    """Désassemble puis réassemble : renvoie (nb instructions, liste des différences)."""
    ins, err = desassembler(data)
    diffs = list(err)
    for i in ins:
        orig = bytes(data[i.pos:i.pos + i.longueur])
        if i.octets() != orig:
            diffs.append(f"{i.pos:04X}: {orig.hex()} != {i.octets().hex()}")
    # reconstruction complète : octets non atteints = données, recopiées telles quelles
    out = bytearray(data)
    for i in ins:
        out[i.pos:i.pos + i.longueur] = i.octets()
    if bytes(out) != bytes(data):
        diffs.append("réassemblage différent de l'original")
    return len(ins), diffs


# ====================================================================== lecteur de séquence (pour vérifier et écouter)
@dataclass
class NoteJouee:
    t0: int
    t1: int
    canal: int
    couche: int
    instrument: int       # numéro d'instrument de la banque, ou -1 pour une percussion
    n: int                # numéro de note (0 = la0 ...) ou numéro de percussion
    vel: int


def executer(data, ticks_max=60000):
    """Fait « tourner » une séquence comme le moteur du jeu. Renvoie (notes jouées, contrôles, tick de fin)
    contrôles : {canal: {"vol": [(tick, v)], "pan": [...], "bend": [...]}}"""
    d = bytes(data)
    S = lambda p: (d[p] << 8) | d[p + 1]

    class Script:
        def __init__(self, pc):
            self.pc, self.delai, self.pile, self.boucles, self.valeur = pc, 0, [], [], 0

    def comp(sc):
        b = d[sc.pc]
        sc.pc += 1
        if b & 0x80:
            b = ((b << 8) & 0x7F00) | d[sc.pc]
            sc.pc += 1
        return b

    def flux(sc, op, ctx):
        """Commandes F2..FF. Renvoie None (continuer), 'fin', ou ('delai', n)."""
        f = _TABLE[op]
        arg = 0
        if f == "B":
            arg = d[sc.pc]
            sc.pc += 1
        elif f == "H":
            arg = S(sc.pc)
            sc.pc += 2
        if op == 0xFF:
            if not sc.pile:
                return "fin"
            sc.pc = sc.pile.pop()
        elif op == 0xFD:
            return ("delai", comp(sc))
        elif op == 0xFE:
            return ("delai", 1)
        elif op == 0xFC:
            sc.pile.append(sc.pc)
            sc.pc = arg
        elif op == 0xF8:
            sc.boucles.append(arg)
            sc.pile.append(sc.pc)
        elif op == 0xF7:
            sc.boucles[-1] -= 1
            if sc.boucles[-1] != 0:
                sc.pc = sc.pile[-1]
            else:
                sc.pile.pop()
                sc.boucles.pop()
        elif op == 0xF6:
            sc.pile.pop()
        elif op in (0xF5, 0xF9, 0xFA, 0xFB):
            if op == 0xFA and sc.valeur != 0:
                return None
            if op == 0xF9 and sc.valeur >= 0:
                return None
            if op == 0xF5 and sc.valeur < 0:
                return None
            sc.pc = arg
        elif op in (0xF2, 0xF3, 0xF4):
            if (op == 0xF3 and sc.valeur != 0) or (op == 0xF2 and sc.valeur >= 0):
                return None
            sc.pc += arg - 256 if arg >= 128 else arg
        return None

    maitre = Script(0)
    canaux = [None] * 16
    ctl = {c: {"vol": [], "pan": [], "bend": []} for c in range(16)}
    notes, ouvertes = [], {}
    actif = [True]
    etat_canal = [dict(large=False, inst=-1, transpo=0) for _ in range(16)]
    couches = {}
    tempo = [0]
    fin_tick = [0]

    def fermer(c, k, t):
        nt = ouvertes.pop((c, k), None)
        if nt:
            nt.t1 = max(nt.t0, t)
            notes.append(nt)

    def pas_couche(c, k, t):
        ly = couches[(c, k)]
        if ly["delai"] > 1:
            ly["delai"] -= 1
            if ly["gate_fin"] is not None and ly["delai"] <= ly["gate_fin"]:
                fermer(c, k, t)
                ly["gate_fin"] = None
            return
        fermer(c, k, t)
        sc = ly["sc"]
        while True:
            op = d[sc.pc]
            sc.pc += 1
            if op >= 0xF2:
                sc.pc -= 1
                sc.pc += 1
                r = flux(sc, op, "couche")
                if r is None:
                    continue
                ly["actif"] = False
                return
            if op >= 0xC1:
                f = _fmt("couche", op, (), False)
                if op == 0xC7:
                    mode = d[sc.pc]
                    f = _fmt("couche", op, (mode,), False)
                args = []
                for ch in f:
                    v, sc.pc = _lire_arg(d, sc.pc, ch)
                    args.append(v)
                if op == 0xC2:
                    ly["transpo"] = args[0] - 256 if args[0] > 127 else args[0]
                elif op == 0xC1:
                    ly["vel"] = args[0]
                elif op == 0xC6:
                    ly["inst"] = args[0]
                continue
            if op == 0xC0:
                ly["delai"] = comp(sc)
                ly["gate_fin"] = None
                return
            large = etat_canal[c]["large"]
            t6 = op & 0xC0
            n = op & 0x3F
            if large:
                if t6 == 0x00:
                    dl = comp(sc)
                    vel = d[sc.pc]
                    gate = d[sc.pc + 1]
                    sc.pc += 2
                    ly["dernier"] = dl
                elif t6 == 0x40:
                    dl = comp(sc)
                    vel = d[sc.pc]
                    sc.pc += 1
                    gate = 0
                    ly["dernier"] = dl
                else:
                    dl = ly["dernier"]
                    vel = d[sc.pc]
                    gate = d[sc.pc + 1]
                    sc.pc += 2
            else:
                if t6 == 0:
                    dl = comp(sc)
                    ly["dernier"] = dl
                elif t6 == 0x40:
                    dl = ly["defaut"]
                else:
                    dl = ly["dernier"]
                vel, gate = ly["vel"], ly["gate"]
            ly["gate"] = gate
            inst = etat_canal[c]["inst"]
            if ly["inst"] != 0xFF:
                inst = ly["inst"]
            semi = (n + etat_canal[c]["transpo"] + ly["transpo"]) & 0xFF
            drum = inst == 0x7F
            if drum or semi < 0x80:
                nt = NoteJouee(t, t, c, k, -1 if drum else inst, semi, vel)
                ouvertes[(c, k)] = nt
            ly["delai"] = dl
            ly["gate_fin"] = (gate * dl) >> 8 if gate else None
            return

    def pas_canal(c, t):
        ch = canaux[c]
        if ch is None:
            return
        sc = ch["sc"]
        st = etat_canal[c]
        if ch["actif"]:
            if sc.delai >= 2:
                sc.delai -= 1
            else:
                while True:
                    op = d[sc.pc]
                    sc.pc += 1
                    if op >= 0xF2:
                        r = flux(sc, op, "canal")
                        if r is None:
                            continue
                        if r == "fin":
                            ch["actif"] = False
                            for k in range(4):
                                fermer(c, k, t)
                                couches.pop((c, k), None)
                        else:
                            sc.delai = r[1]
                        break
                    if op >= 0xB0:
                        f = _TABLE[op]
                        args = []
                        for ch_ in f:
                            v, sc.pc = _lire_arg(d, sc.pc, ch_)
                            args.append(v)
                        if op == 0xC4:
                            st["large"] = True
                        elif op == 0xC3:
                            st["large"] = False
                        elif op == 0xC1:
                            st["inst"] = args[0]
                        elif op == 0xEB:
                            st["inst"] = args[1]
                        elif op == 0xDF:
                            ctl[c]["vol"].append((t, args[0]))
                        elif op == 0xDD:
                            ctl[c]["pan"].append((t, args[0]))
                        elif op == 0xEE:
                            ctl[c]["bend"].append((t, args[0] - 256 if args[0] > 127 else args[0]))
                        elif op == 0xDB:
                            st["transpo"] = args[0] - 256 if args[0] > 127 else args[0]
                        elif op == 0xEA:
                            ch["actif"] = False
                            break
                    elif op >= 0x70:
                        f = "H" if (op & 0xF8) in (0x78, 0x88) else ""
                        arg = None
                        if f:
                            arg = S(sc.pc)
                            sc.pc += 2
                        hb = op & 0xF8
                        low = op & 7
                        if hb == 0x88 or hb == 0x78:
                            pc = arg if hb == 0x88 else sc.pc + (arg - 65536 if arg >= 32768 else arg)
                            fermer(c, low, t)
                            couches[(c, low)] = dict(sc=Script(pc), delai=0, gate_fin=None, gate=0x80, dernier=0,
                                                     defaut=0, vel=0, transpo=0, inst=0xFF, actif=True)
                        elif hb == 0x90:
                            fermer(c, low, t)
                            couches.pop((c, low), None)
                    else:
                        h = op & 0xF0
                        if h == 0x00:
                            sc.delai = op & 0xF
                            break
                        if h == 0x20:
                            sc.pc += 2
                        elif h in (0x30, 0x40):
                            sc.pc += 1
        for k in range(4):
            if (c, k) in couches and couches[(c, k)]["actif"]:
                pas_couche(c, k, t)

    t = 0
    while t < ticks_max:
        if actif[0]:
            if maitre.delai > 1:
                maitre.delai -= 1
            else:
                while True:
                    op = d[maitre.pc]
                    maitre.pc += 1
                    if op >= 0xF2:
                        r = flux(maitre, op, "maitre")
                        if r is None:
                            continue
                        if r == "fin":
                            actif[0] = False
                        else:
                            maitre.delai = r[1]
                        break
                    if op >= 0xC0:
                        f = _MAITRE.get(op, "")
                        args = []
                        for ch_ in f:
                            v, maitre.pc = _lire_arg(d, maitre.pc, ch_)
                            args.append(v)
                        if op == 0xDD:
                            tempo[0] = args[0]
                    else:
                        h, low = op & 0xF0, op & 0xF
                        f = {0x90: "H", 0xA0: "H", 0xB0: "BH", 0x60: "BB"}.get(h, "")
                        args = []
                        for ch_ in f:
                            v, maitre.pc = _lire_arg(d, maitre.pc, ch_)
                            args.append(v)
                        if h in (0x90, 0xA0):
                            pc = args[0] if h == 0x90 else maitre.pc + (args[0] - 65536 if args[0] >= 32768 else args[0])
                            canaux[low] = dict(sc=Script(pc), actif=True)
                            etat_canal[low] = dict(large=False, inst=-1, transpo=0)
        for c in range(16):
            pas_canal(c, t)
        if not actif[0]:
            fin_tick[0] = t
            break
        t += 1
    else:
        fin_tick[0] = t
    for (c, k) in list(ouvertes):
        fermer(c, k, fin_tick[0])
    notes.sort(key=lambda n: (n.t0, n.canal, n.couche))
    return notes, ctl, fin_tick[0], tempo[0]


# ====================================================================== aperçu audio
@lru_cache(maxsize=512)
def _echantillon(id_archive, archive, chemin):
    """-> (pcm float32 mono, début de boucle, fin de boucle) ; boucle = (0, 0) si le son n'est pas bouclé."""
    data = archive.lire(chemin)
    pcm = sons.decoder(data).astype(np.float32) / 32768.0
    try:
        k = TAILLE_ENTETE + 4
        (taille,) = struct.unpack_from("<I", data, k)
        k += 4 + taille
        debut, fin, nb = struct.unpack_from("<III", data, k)
        if nb == 0 or fin <= debut or fin > len(pcm):
            debut = fin = 0
    except Exception:
        debut = fin = 0
    return pcm, debut, fin


def _son_de(banque, instr, n):
    ins = banque.instruments[instr]
    if n < ins.bas:
        s = ins.sons["bas"]
    elif n <= ins.haut:
        s = ins.sons["normal"]
    else:
        s = ins.sons["haut"]
    return s or ins.sons["normal"] or ins.sons["bas"] or ins.sons["haut"]


def _courbe(evts, defaut, t_debut, nb, fn=lambda v: v):
    """Valeur d'un contrôleur à chaque tick de t_debut à t_debut+nb (evts triés par temps)."""
    import bisect
    temps = [e[0] for e in evts]
    i = bisect.bisect_right(temps, t_debut)
    v = evts[i - 1][1] if i else defaut
    out = np.full(nb, fn(v), dtype=np.float32)
    while i < len(evts) and evts[i][0] < t_debut + nb:
        out[evts[i][0] - t_debut:] = fn(evts[i][1])
        i += 1
    return out


def rendre(archive, comp, chemin_wav=None, ticks_max=None, passes_boucle=1):
    """Rendu audio approximatif de la séquence compilée avec les échantillons du jeu. Renvoie (x stéréo float32, 32000).
    Si la musique boucle, on entend le début puis la boucle une seconde fois (passes_boucle)."""
    boucle = comp.boucle
    fin = comp.fin
    if boucle:
        fin = boucle[1] + int((boucle[1] - boucle[0]) * passes_boucle)
    if ticks_max:
        fin = min(fin, ticks_max)
    notes, ctl, _, _ = executer(comp.donnees, fin)
    n_sortie = int(fin / TPS * FREQ) + FREQ * 2
    sortie = np.zeros((n_sortie, 2), dtype=np.float32)
    ia = id(archive)
    for nt in notes:
        if nt.t0 >= fin:
            continue
        try:
            if nt.instrument < 0:
                pc = comp.banque.percussions[nt.n]
                son, pas0 = pc.son, 1.0
                relache = pc.release
            else:
                son = _son_de(comp.banque, nt.instrument, nt.n)
                pas0 = 2.0 ** ((nt.n - 39) / 12.0)
                relache = 0
            if son is None or not son.chemin:
                continue
            pcm, ld, lf = _echantillon(ia, archive, son.chemin)
        except (IndexError, KeyError):
            continue
        pas = son.tuning * pas0
        duree_s = (min(nt.t1, fin) - nt.t0) / TPS
        n_note = int((duree_s + 0.25) * FREQ)
        if n_note < 8 or len(pcm) < 2:
            continue
        t0_out = int(nt.t0 / TPS * FREQ)
        # courbe de hauteur (pitch bend) et de volume
        nt_ticks = max(1, int(math.ceil(n_note / FREQ * TPS)))
        bend = _courbe(ctl[nt.canal]["bend"], 0, nt.t0, nt_ticks, lambda v: 2.0 ** ((v / 128.0) * 2 / 12.0))
        vol = _courbe(ctl[nt.canal]["vol"], 100, nt.t0, nt_ticks, lambda v: v / 127.0)
        pan = _courbe(ctl[nt.canal]["pan"], 64, nt.t0, nt_ticks, lambda v: v / 127.0)
        idx = np.minimum((np.arange(n_note) * TPS / FREQ).astype(int), nt_ticks - 1)
        phase = np.cumsum(pas * bend[idx]) - pas * bend[idx][0]
        if lf > ld:
            m = phase >= lf
            phase[m] = ld + (phase[m] - ld) % (lf - ld)
        ok = phase < len(pcm) - 1
        ph = phase[ok]
        i0 = ph.astype(int)
        fr = ph - i0
        x = pcm[i0] * (1 - fr) + pcm[i0 + 1] * fr
        n_ok = len(x)
        # enveloppe : attaque courte, relâchement à la fin de la note
        env = np.ones(n_ok, dtype=np.float32)
        a = min(n_ok, int(0.004 * FREQ))
        env[:a] = np.linspace(0, 1, a, dtype=np.float32)
        n_tenue = int(duree_s * FREQ)
        rel = max(int(FREQ * (0.03 + (255 - (relache or 235)) / 255.0 * 0.25)), 16)
        if n_tenue < n_ok:
            e = np.arange(n_ok - n_tenue, dtype=np.float32)
            env[n_tenue:] *= np.exp(-5.0 * e / rel)
        v = (nt.vel / 127.0) * vol[idx[:n_ok]] * env
        g = x * v * 0.5
        p = pan[idx[:n_ok]]
        i1 = t0_out
        i2 = min(i1 + n_ok, n_sortie)
        k = i2 - i1
        sortie[i1:i2, 0] += g[:k] * np.cos(p[:k] * math.pi / 2)
        sortie[i1:i2, 1] += g[:k] * np.sin(p[:k] * math.pi / 2)
    fin_s = int(fin / TPS * FREQ) + int(FREQ * 1.0)
    sortie = sortie[:fin_s]
    crete = float(np.abs(sortie).max())
    if crete > 0:
        sortie *= 0.9 / crete
    if chemin_wav:
        pcm16 = (np.clip(sortie, -1, 1) * 32767).astype("<i2")
        with wave.open(str(chemin_wav), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(FREQ)
            w.writeframes(pcm16.tobytes())
    return sortie, FREQ


def apercu(archive, fichier_midi, chemin_wav, reglages=None, ticks_max=int(TPS * 90)):
    """MIDI -> WAV d'aperçu (90 s au plus) avec les sons du jeu. Renvoie la Compilation."""
    comp = compiler(lire_midi(fichier_midi), archive, reglages)
    rendre(archive, comp, chemin_wav, ticks_max=ticks_max)
    return comp


def jouer_apercu(archive, fichier_midi, chemin_wav, reglages=None):
    comp = apercu(archive, fichier_midi, chemin_wav, reglages)
    sons.jouer(chemin_wav)
    return comp


# ====================================================================== dans le projet
def _nom_fichier(musique):
    return f"m{musique:03d}.mid"


def midis(projet):
    return M.charger(projet).get("midis", [])


def midi_de(projet, musique):
    return next((m for m in midis(projet) if m["musique"] == musique), None)


def remplacer_musique(projet, archive, musique, source, reglages=None):
    """Convertit le MIDI (pour vérifier qu'il est valide), le copie dans le projet et le note dans musiques.json.
    Renvoie la Compilation (infos, avertissements)."""
    mid = lire_midi(source)
    comp = compiler(mid, archive, reglages)
    d = M._dossier(projet)
    shutil.copyfile(source, d / _nom_fichier(musique))
    donnees = M.charger(projet)
    # un seul remplacement par musique : on retire un éventuel fichier audio
    for m in donnees["musiques"]:
        if m["musique"] == musique:
            for f in m["fichiers"]:
                (d / f).unlink(missing_ok=True)
    donnees["musiques"] = [m for m in donnees["musiques"] if m["musique"] != musique]
    donnees["midis"] = [m for m in donnees.get("midis", []) if m["musique"] != musique]
    r = dict(REGLAGES_DEFAUT)
    r.update(reglages or {})
    donnees["midis"].append({"musique": musique, "fichier": _nom_fichier(musique), "source": Path(source).name,
                             "duree": round(comp.infos["duree"], 1), "notes": comp.infos["notes"], "reglages": r})
    M.sauver(projet, donnees)
    return comp


def regler(projet, archive, musique, **reglages):
    """Change des réglages (instruments, vitesse, boucle...) d'une musique MIDI déjà posée."""
    donnees = M.charger(projet)
    for m in donnees.get("midis", []):
        if m["musique"] == musique:
            m["reglages"].update(reglages)
            comp = compiler(lire_midi(M._dossier(projet) / m["fichier"]), archive, m["reglages"])
            m["duree"], m["notes"] = round(comp.infos["duree"], 1), comp.infos["notes"]
            M.sauver(projet, donnees)
            return comp
    raise KeyError(musique)


def remettre(projet, musique):
    donnees = M.charger(projet)
    for m in donnees.get("midis", []):
        if m["musique"] == musique:
            (M._dossier(projet) / m["fichier"]).unlink(missing_ok=True)
    donnees["midis"] = [m for m in donnees.get("midis", []) if m["musique"] != musique]
    M.sauver(projet, donnees)


def appliquer_au_mod(projet, archive, res, avert):
    """Ajoute à res les séquences + banques des musiques remplacées par un MIDI."""
    donnees = M.charger(projet)
    liste = donnees.get("midis", [])
    if not liste:
        return
    d = M._dossier(projet)
    tous = {n: chemin for n, _, chemin in M.liste_musiques(archive)}
    for m in liste:
        num = m["musique"]
        if num not in tous:
            avert.append(f"MIDI : la musique n°{num} n'existe pas, remplacement ignoré.")
            continue
        f = d / m["fichier"]
        if not f.exists():
            avert.append(f"MIDI : fichier manquant ({m['fichier']}), remplacement ignoré.")
            continue
        suivant = M._prochain_index(archive, res)
        if suivant > 255:
            avert.append("MIDI : trop de banques, la musique ne peut pas être remplacée.")
            break
        try:
            comp = compiler(lire_midi(f), archive, m.get("reglages"))
        except Exception as e:
            avert.append(f"MIDI : impossible de convertir « {m['source']} » ({e}).")
            continue
        comp.banque.index = suivant
        res[M._nom_banque(suivant, num, "MIDI")] = M.ecrire_banque(comp.banque)
        seq = M.lire_sequence(archive.lire(tous[num]))
        seq.donnees = comp.donnees
        seq.banques = [suivant]
        res[tous[num]] = M.ecrire_sequence(seq)
        for a_ in comp.avert:
            avert.append(f"MIDI « {m['source']} » : {a_}")
        if any(x["musique"] == num for x in donnees["musiques"]):
            avert.append(f"MIDI : la musique n°{num} a aussi un fichier audio ; le MIDI est utilisé.")
