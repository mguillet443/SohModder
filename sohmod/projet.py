"""Un projet de mod = un dossier :

    monmod/
      sohmod.toml              réglages (nom du mod, dossier de SoH, version des données)
      original/                ce que tu extrais du jeu pour t'en inspirer (jamais empaqueté)
      textures/<chemin>.<format>.png    textures modifiées (même chemin que la ressource du jeu)
      textes/<langue>.txt      textes modifiés (seuls les messages présents remplacent ceux du jeu)
      modeles/<objet>/<modèle>/  modèles 3D ouverts dans Blender (modele.json, .blend, modele.modif.json)
      scripts/*.cpp            scripts C++ compilés dans SoH
      brut/<chemin>            ressources déjà au format SoH, copiées telles quelles (avancé)
"""
import re
import shutil
import tomllib
from pathlib import Path

from PIL import Image

from . import textes, textures
from .archive import Archive, ecrire_archive
from .config import textures_yml

LANGUES = {"fra": "fra_message_data_static", "nes": "nes_message_data_static", "ger": "ger_message_data_static"}

MODELE_TOML = """# Projet de mod Ship of Harkinian
nom = "{nom}"
# dossier où se trouvent soh.elf et oot.o2r
soh = "{soh}"
# sources de SoH (pour les infos de textures : formats, palettes). Laisser vide si inconnu.
sources_soh = "{sources}"
# version des données extraites (pal_1-0, ntsc_1-0, pal_gc...)
version = "{version}"
"""


class Projet:
    def __init__(self, dossier):
        self.dossier = Path(dossier).resolve()
        f = self.dossier / "sohmod.toml"
        if not f.exists():
            raise SystemExit(f"Pas de sohmod.toml dans {self.dossier} (crée un projet avec : sohmod nouveau)")
        self.conf = tomllib.loads(f.read_text())
        self.soh = Path(self.conf["soh"]).expanduser()
        self._archive = None

    @staticmethod
    def creer(dossier, soh, sources="", version="pal_1-0"):
        d = Path(dossier).resolve()
        for sous in ("original", "textures", "textes", "modeles", "scenes", "creations", "scripts", "brut"):
            (d / sous).mkdir(parents=True, exist_ok=True)
        (d / "sohmod.toml").write_text(MODELE_TOML.format(nom=d.name, soh=Path(soh).expanduser().resolve(),
                                                          sources=sources, version=version))
        (d / ".gitignore").write_text("original/\n*.o2r\n")
        return Projet(d)

    # ---------------------------------------------------------------- données du jeu
    @property
    def archive(self):
        if self._archive is None:
            base = [self.soh / "oot.o2r", self.soh / "oot-mq.o2r"]
            if not base[0].exists():
                raise SystemExit(f"{base[0]} introuvable : lance SoH une fois pour qu'il extraie ta ROM.")
            self._archive = Archive(*base)
        return self._archive

    @property
    def infos_textures(self):
        src = self.conf.get("sources_soh")
        yml = Path(src).expanduser() / "soh/assets/yml" / self.conf.get("version", "pal_1-0") if src else None
        return textures_yml(str(yml)) if yml and yml.is_dir() else {}

    # ---------------------------------------------------------------- extraction
    def extraire_textures(self, filtre, dossier="original"):
        A, infos, n = self.archive, self.infos_textures, 0
        for nom in A.noms(filtre):
            e = A.entete(nom)
            if not e or e.nom_type != "Texture":
                continue
            fmt, w, h, brut = textures.lire_ressource(A.lire(nom))
            pal = None
            tlut = infos.get(nom, {}).get("tlut_chemin")
            if fmt.startswith("ci") and tlut in A:
                pal = textures.lire_ressource(A.lire(tlut))[3]
            im = textures.decoder(fmt, w, h, brut, pal)
            textures.sauver_png(im, self.dossier / dossier / f"{nom}.{fmt}.png")
            n += 1
        return n

    def extraire_textes(self, langue="fra", dossier="textes"):
        msgs = textes.lire_ressource(self.archive.lire(f"text/{LANGUES[langue]}/{LANGUES[langue]}"))
        f = self.dossier / dossier / f"{langue}.txt"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(textes.vers_fichier(msgs))
        return f, len(msgs)

    # ---------------------------------------------------------------- empaquetage
    def ressources(self):
        res, avert = {}, []
        A, infos = self.archive, self.infos_textures
        # textures
        for png in sorted((self.dossier / "textures").rglob("*.png")):
            rel = png.relative_to(self.dossier / "textures").as_posix()
            m = re.match(r"^(.*)\.(rgba32|rgba16|ci4|ci8|i4|i8|ia4|ia8|ia16)\.png$", rel)
            if not m:
                avert.append(f"{rel} : nom attendu <chemin>.<format>.png")
                continue
            nom, fmt = m.groups()
            im = Image.open(png)
            if fmt.startswith("ci") and im.mode != "P":
                im = self._reindexer(nom, fmt, im)
                avert.append(f"{rel} : enregistrée en couleurs normales, reconvertie avec la palette d'origine")
            if nom in A:
                fmt0, w0, h0, _ = textures.lire_ressource(A.lire(nom))
                if (im.width, im.height) != (w0, h0):
                    avert.append(f"{rel} : taille {im.width}x{im.height} au lieu de {w0}x{h0} (le jeu l'affichera mal)")
                if fmt0 != fmt:
                    avert.append(f"{rel} : format {fmt} au lieu de {fmt0}")
            else:
                avert.append(f"{rel} : cette ressource n'existe pas dans le jeu (nouvelle texture)")
            res[nom] = textures.ressource(fmt, im.width, im.height, textures.encoder(im, fmt))
            tlut = infos.get(nom, {}).get("tlut_chemin")
            if fmt.startswith("ci") and tlut:
                n = 256 if fmt == "ci8" else 16
                if tlut in A:
                    _, tw, th, _ = textures.lire_ressource(A.lire(tlut))
                    n = tw * th
                res[tlut] = textures.ressource("rgba16", n, 1, textures.palette_rgba16(im, n)) if tlut not in A else \
                    textures.ressource("rgba16", tw, th, textures.palette_rgba16(im, n))
        # textes : on part des textes du jeu et on remplace ceux du projet
        for f in sorted((self.dossier / "textes").glob("*.txt")):
            langue = f.stem
            if langue not in LANGUES:
                avert.append(f"textes/{f.name} : langue inconnue (fra, nes, ger)")
                continue
            chemin = f"text/{LANGUES[langue]}/{LANGUES[langue]}"
            base = {m[0]: m for m in textes.lire_ressource(A.lire(chemin))}
            ordre = list(base)
            for m in textes.depuis_fichier(f.read_text()):
                if m[0] not in base:
                    ordre.append(m[0])
                base[m[0]] = m
            res[chemin] = textes.ecrire_ressource([base[i] for i in ordre])
        # modèles 3D modifiés dans Blender (modeles/**/modele.modif.json)
        modifs = sorted((self.dossier / "modeles").rglob("modele.modif.json"))
        if modifs:
            from .modeles import Modeles
            M = Modeles(A, infos)
            for f in modifs:
                n = M.appliquer(f, res)
                avert.append(f"modèle 3D {f.parent.relative_to(self.dossier / 'modeles')} : {n} sommets appliqués")
        # scènes (acteurs déplacés/ajoutés/supprimés, géométrie des salles)
        from . import scenes
        scenes.appliquer_au_mod(self, A, res, avert)
        from . import creation
        creation.appliquer_au_mod(self, A, res, avert)
        # ressources brutes
        for f in sorted((self.dossier / "brut").rglob("*")):
            if f.is_file():
                res[f.relative_to(self.dossier / "brut").as_posix()] = f.read_bytes()
        return res, avert

    def _reindexer(self, nom, fmt, im):
        """PNG enregistré en RVB par un logiciel de dessin -> couleurs indexées avec la palette du jeu."""
        A = self.archive
        tlut = self.infos_textures.get(nom, {}).get("tlut_chemin")
        if not (nom in A and tlut in A):
            return im.convert("RGBA").quantize(256 if fmt == "ci8" else 16)
        fmt0, w, h, brut = textures.lire_ressource(A.lire(nom))
        ref = textures.decoder(fmt0, w, h, brut, textures.lire_ressource(A.lire(tlut))[3])
        import numpy as np
        n = 256 if fmt == "ci8" else 16
        pal = np.array(ref.getpalette()[: n * 3], dtype=np.int32).reshape(-1, 3)
        alpha = np.frombuffer(ref.info.get("transparency", bytes([255] * 256)), np.uint8)[:n].astype(np.int32)
        px = np.array(im.convert("RGBA"), dtype=np.int32)
        cible = np.concatenate([pal, alpha[:, None]], 1)
        d = ((px[:, :, None, :] - cible[None, None]) ** 2).sum(-1)
        idx = d.argmin(-1).astype(np.uint8)
        out = Image.fromarray(idx, "P")
        out.putpalette(ref.getpalette())
        out.info["transparency"] = ref.info.get("transparency")
        return out

    def empaqueter(self, installer=True):
        res, avert = self.ressources()
        sortie = self.dossier / f"{self.conf['nom']}.o2r"
        ecrire_archive(sortie, res)
        if installer:
            mods = self.soh / "mods"
            mods.mkdir(exist_ok=True)
            shutil.copy(sortie, mods / sortie.name)
        return sortie, len(res), avert
