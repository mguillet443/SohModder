"""Archives .o2r de Ship of Harkinian (des zip) et en-tête des ressources (64 octets)."""
import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path

TAILLE_ENTETE = 64

# Types de ressources (4 lettres, stockées en u32 little endian)
TYPES = {
    0x4F544558: "Texture",      # OTEX
    0x4F545854: "Text",         # OTXT
    0x4F444C54: "DisplayList",  # ODLT
    0x4F565458: "Vertex",       # OVTX
    0x4F534D50: "AudioSample",  # OSMP
    0x4F534654: "SoundFont",    # OSFT
    0x4F534551: "Sequence",     # OSEQ
    0x4F414E4D: "Animation",    # OANM
    0x4F50414D: "PlayerAnim",   # OPAM
    0x4F534C42: "SkeletonLimb", # OSLB
    0x4F534B4C: "Skeleton",     # OSKL
    0x4F415252: "Array",        # OARR
    0x4F434F4C: "Collision",    # OCOL
    0x4F524F4D: "Room",         # OROM
    0x4F435654: "Cutscene",     # OCUT
    0x4F505448: "Path",         # OPTH
    0x4F52434D: "SceneCommand", # ORCM
    0x4F424C42: "Blob",         # OBLB
    0x4F4D5458: "Matrix",       # OMTX
    0x4F424749: "Background",   # OBGI
    0x4F415544: "Audio",        # OAUD
}
CODES = {v: k for k, v in TYPES.items()}


@dataclass
class Entete:
    type: int
    version: int = 0
    ident: int = 0
    personnalise: bool = False

    @property
    def nom_type(self):
        return TYPES.get(self.type, f"0x{self.type:08X}")

    def octets(self):
        h = struct.pack("<BBBBIIQ", 0, int(self.personnalise), 0, 0, self.type, self.version, self.ident)
        return h + b"\0" * (TAILLE_ENTETE - len(h))

    @classmethod
    def lire(cls, data):
        if len(data) < TAILLE_ENTETE or data[0] not in (0, 1):
            return None
        _, perso, _, _, typ, ver, ident = struct.unpack_from("<BBBBIIQ", data, 0)
        return cls(typ, ver, ident, bool(perso))


class Archive:
    """Lecture d'une ou plusieurs archives superposées (comme SoH : la dernière gagne)."""

    def __init__(self, *chemins):
        self.zips = [zipfile.ZipFile(c) for c in chemins if c and Path(c).exists()]
        self._index = {}
        for z in self.zips:
            for n in z.namelist():
                self._index[n] = z

    def noms(self, filtre=None):
        noms = sorted(self._index)
        if filtre:
            noms = [n for n in noms if filtre.lower() in n.lower()]
        return noms

    def __contains__(self, nom):
        return nom in self._index

    def lire(self, nom):
        return self._index[nom].read(nom)

    def entete(self, nom):
        return Entete.lire(self.lire(nom)[:TAILLE_ENTETE])


def ecrire_archive(sortie, ressources):
    """ressources : dict chemin -> octets (en-tête compris)."""
    Path(sortie).parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
        for nom in sorted(ressources):
            z.writestr(nom, ressources[nom])
