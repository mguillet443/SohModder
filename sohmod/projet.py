"""Un projet de mod = un dossier :

    monmod/
      sohmod.toml              réglages (nom du mod, dossier de SoH, version des données)
      original/                ce que tu extrais du jeu pour t'en inspirer (jamais empaqueté)
      textures/<chemin>.<format>.png    textures modifiées (même chemin que la ressource du jeu)
      textes/<langue>.txt      textes modifiés (seuls les messages présents remplacent ceux du jeu)
      modeles/<objet>/<modèle>/  modèles 3D ouverts dans Blender (modele.json, .blend, modele.modif.json)
      sons/<Nom du son>.wav    sons remplacés (convertis à la bonne fréquence par SohModder)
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
# version des données extraites (auto = détectée toute seule ; sinon pal_1-0, ntsc_1-0, pal_gc...)
version = "{version}"
"""


FICHIER_LOCAL = "sohmod.local.toml"


def dossier_donnees_soh(dossier_exe):
    """Dossier où SoH range oot.o2r, mods/, Save/, ses réglages et son journal. Ce n'est PAS toujours celui du
    programme : les versions officielles Linux (AppImage, Flatpak) et macOS utilisent un dossier de données
    (libultraship Context::GetAppDirectoryPath : SHIP_HOME, sinon SDL_GetPrefPath -> ~/.local/share/soh)."""
    import os
    import sys
    d = Path(dossier_exe).expanduser()
    if (d / "oot.o2r").exists():
        return d
    cands = []
    if os.environ.get("SHIP_HOME"):
        cands.append(Path(os.environ["SHIP_HOME"]).expanduser())
    maison = Path.home()
    xdg = Path(os.environ.get("XDG_DATA_HOME") or maison / ".local/share")
    cands += [xdg / "soh", xdg / "Ship of Harkinian", xdg / "shipofharkinian"]
    cands += sorted((maison / ".var/app").glob("*[Ss]hip*[Hh]arkinian*/data/soh"))
    cands += sorted((maison / ".var/app").glob("*[Ss]hip*/.local/share/soh"))
    if sys.platform == "darwin":
        cands += [maison / "Library/Application Support/com.shipofharkinian.soh",
                  maison / "Library/Application Support/soh"]
    if sys.platform.startswith("win") and os.environ.get("APPDATA"):
        cands += [Path(os.environ["APPDATA"]) / "soh", Path(os.environ["APPDATA"]) / "Ship of Harkinian"]
    for c in cands:
        if (c / "oot.o2r").exists():
            return c
    return d

MODELE_TOML_PARTAGE = """# Projet de mod Ship of Harkinian (partagé entre les moddeurs : rien de propre à un PC ici)
nom = "{nom}"
# version des données extraites (auto = détectée toute seule ; sinon pal_1-0, ntsc_1-0, pal_gc...)
version = "{version}"
# Le dossier de SoH et celui des sources sont dans sohmod.local.toml (propre à chaque PC, pas partagé).
"""

GITIGNORE = """# Propre à chaque PC
sohmod.local.toml
# Fabriqué ou extrait du jeu (chacun le refait avec sa propre ROM)
original/
*.o2r
*.blend1
.instantanes/
__pycache__/
modeles/**/textures/
animations/**/textures/
lieux/_textures_jeu/
lieux/*/config.json
"""


class Projet:
    def __init__(self, dossier):
        self.dossier = Path(dossier).resolve()
        f = self.dossier / "sohmod.toml"
        if not f.exists():
            raise SystemExit(f"Pas de sohmod.toml dans {self.dossier} (crée un projet avec : sohmod nouveau)")
        self.conf = tomllib.loads(f.read_text())
        # réglages propres à CE PC (dossier de SoH, sources) : sohmod.local.toml, jamais partagé (git), prioritaire
        local = self.dossier / FICHIER_LOCAL
        if local.exists():
            self.conf.update(tomllib.loads(local.read_text()))
        self.soh_exe = Path(self.conf.get("soh") or ".").expanduser()
        self.soh = dossier_donnees_soh(self.soh_exe)
        self._archive = None

    def regler_local(self, soh=None, sources=None):
        """Enregistre le dossier de SoH / des sources de CE PC dans sohmod.local.toml (pas partagé)."""
        local = self.dossier / FICHIER_LOCAL
        d = tomllib.loads(local.read_text()) if local.exists() else {}
        if soh is not None:
            d["soh"] = str(Path(soh).expanduser().resolve())
        if sources is not None:
            d["sources_soh"] = str(sources)
        local.write_text("# Réglages de CE PC (pas partagés avec les autres moddeurs du projet)\n" +
                         "".join(f'{k} = "{v}"\n' for k, v in d.items()))
        self.conf.update(d)
        self.soh_exe = Path(self.conf["soh"]).expanduser()
        self.soh = dossier_donnees_soh(self.soh_exe)
        self._archive = None

    @staticmethod
    def creer(dossier, soh, sources="", version="auto"):
        """Les chemins de CE PC vont dans sohmod.local.toml (pas partagé) : le projet peut être mis sur git
        et partagé avec d'autres moddeurs, chacun indique son propre dossier de SoH."""
        d = Path(dossier).resolve()
        for sous in ("original", "textures", "textes", "modeles", "scenes", "creations", "sons", "scripts", "brut"):
            (d / sous).mkdir(parents=True, exist_ok=True)
        (d / "sohmod.toml").write_text(MODELE_TOML_PARTAGE.format(nom=d.name, version=version))
        (d / ".gitignore").write_text(GITIGNORE)
        (d / ".gitattributes").write_text("*.blend binary\n*.png binary\n*.wav binary\n*.o2r binary\n")
        p = Projet(d)
        p.regler_local(soh, sources)
        return p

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
    def archive_vue(self):
        """archive du jeu + les lieux de « Mes lieux » (lieux fabriqués à la demande, gardés en mémoire)"""
        from . import lieux
        return lieux.archive_vue(self)

    @property
    def infos_textures(self):
        src = self.conf.get("sources_soh")
        version = self.conf.get("version", "auto")
        if version == "auto":
            version = self.version_detectee()
        yml = Path(src).expanduser() / "soh/assets/yml" / version if src else None
        if yml and yml.is_dir():
            return textures_yml(str(yml))
        from . import donnees
        return donnees.textures(version)

    def version_detectee(self):
        """Devine la version de la ROM du joueur : celle dont les textures connues existent dans son oot.o2r."""
        if getattr(self, "_version", None):
            return self._version
        from . import donnees
        noms = set(self.archive.noms("objects/object_link_boy/")) | set(self.archive.noms("textures/item_name_static/"))
        meilleur, score = "pal_1-0", -1
        for f in sorted(donnees.DOSSIER.glob("textures_*.json.gz")):
            v = f.name[len("textures_"):-len(".json.gz")]
            t = donnees.textures(v)
            sc = sum(1 for k in t if k in noms)
            if sc > score:
                meilleur, score = v, sc
        self._version = meilleur
        return meilleur

    def lancer_soh(self):
        """Lance SoH (Linux : soh.elf ; Windows : soh.exe)."""
        import os
        import subprocess
        env = dict(os.environ)
        libs = Path.home() / ".local/sohdeps/root/usr/lib/x86_64-linux-gnu"
        if libs.is_dir():
            env["LD_LIBRARY_PATH"] = f"{libs}:{env.get('LD_LIBRARY_PATH', '')}"
        for nom in ("soh.exe", "soh.elf", "soh.appimage", "soh.AppImage", "Release/soh.exe", "RelWithDebInfo/soh.exe"):
            exe = self.soh_exe / nom
            if exe.exists():
                return subprocess.Popen([str(exe)], cwd=self.soh_exe, env=env,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # AppImage portant un autre nom (ex. soh-9.0-linux.AppImage)
        for exe in sorted(self.soh_exe.glob("*.[Aa]pp[Ii]mage")):
            return subprocess.Popen([str(exe)], cwd=self.soh_exe, env=env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        raise FileNotFoundError(f"SoH introuvable dans {self.soh_exe} (soh.exe, soh.elf ou un .AppImage)")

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
                fmt_entete = fmt
                if fmt0 != fmt:
                    if {fmt0, fmt} in ({"ci8", "i8"}, {"ci4", "i4"}):
                        fmt_entete = fmt0  # mêmes octets (indices) : SoH range ces textures en i8/i4
                    else:
                        avert.append(f"{rel} : format {fmt} au lieu de {fmt0}")
            else:
                fmt_entete = fmt
                proche = [n for n in A.noms("/".join(nom.split("/")[:2]) + "/") if n.endswith("/" + nom.split("/")[-1])]
                proche = proche or [n for n in A.noms(nom.split("/")[0] + "/") if n.endswith("/" + nom.split("/")[-1])]
                avert.append(f"{rel} : cette ressource n'existe pas dans le jeu (nouvelle texture)"
                             + (f" — tu voulais peut-être {proche[0]} ?" if proche else ""))
            res[nom] = textures.ressource(fmt_entete, im.width, im.height, textures.encoder(im, fmt))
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
                r = getattr(M, "redessines", 0)
                avert.append(f"modèle 3D {f.parent.relative_to(self.dossier / 'modeles')} : {n} sommets déplacés"
                             + (f", {r} morceau(x) redessiné(s)" if r else ""))
        # tes lieux (« Mes lieux ») d'abord : les scènes et le Monde 3D modifient ensuite leurs salles (décors...)
        from . import lieux
        lieux.construire_lieux(self, A, res, avert)
        # scènes (acteurs déplacés/ajoutés/supprimés, géométrie des salles)
        from . import scenes
        scenes.appliquer_au_mod(self, A, res, avert)
        from . import creation
        creation.appliquer_au_mod(self, A, res, avert)
        # modules supplémentaires (animations, musiques, personnages…) : appliquer_au_mod(projet, archive, res, avert)
        import importlib
        for nom in ("animations", "musiques", "midi", "personnages", "createur", "quetes", "monde", "lieux", "ambiance", "objets", "boutiques", "ennemis", "dialogues", "ocarina"):
            try:
                mod = importlib.import_module(f".{nom}", __package__)
            except ModuleNotFoundError as e:
                if f".{nom}" in str(e) or f"sohmod.{nom}" in str(e):
                    continue
                raise
            if hasattr(mod, "appliquer_au_mod"):
                mod.appliquer_au_mod(self, A, res, avert)
        # sons remplacés
        from . import sons
        r = sons.ressources_mod(self.dossier / "sons")
        if r:
            res.update(r)
            avert.append(f"{len(r) // 2} son(s) remplacé(s)")
        # garde-fou : une collision de plus de 8191 sommets fait déborder les numéros (13 bits) -> écran gris en jeu
        import struct as _st
        from .archive import Entete
        for chemin, data in res.items():
            e = Entete.lire(data[:64]) if len(data) > 80 else None
            if e and e.nom_type == "Collision":
                nv = _st.unpack_from("<I", data, 64 + 12)[0]
                if nv > 8191:
                    avert.append(f"❌ {chemin} : {nv} sommets de collision (maximum 8191) : le jeu restera sur un écran "
                                 "gris. Mets « sans_collision » sur les gros objets décoratifs ou simplifie-les.")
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

    def importer_image(self, nom, fichier, remplir=True):
        """N'importe quelle image (n'importe quelle taille) -> texture du jeu prête :
        redimensionnée à la taille d'origine, convertie dans le format d'origine (palette, gris...)."""
        import numpy as np
        A = self.archive
        fmt, w, h, _ = textures.lire_ressource(A.lire(nom))
        im = Image.open(fichier)
        im.load()
        im = im.convert("RGBA")
        if remplir:  # garde les proportions : recadre ce qui dépasse
            r = max(w / im.width, h / im.height)
            tw, th = max(w, round(im.width * r)), max(h, round(im.height * r))
            im = im.resize((tw, th), Image.LANCZOS)
            x0, y0 = (tw - w) // 2, (th - h) // 2
            im = im.crop((x0, y0, x0 + w, y0 + h))
        else:
            im = im.resize((w, h), Image.LANCZOS)
        if fmt.startswith("ia"):  # gris + transparence (le jeu colorise)
            out = im.convert("LA")
        elif fmt.startswith("i"):
            out = im.convert("L")
        elif fmt.startswith("rgba"):
            out = im
        else:  # ci4 / ci8
            n = 256 if fmt == "ci8" else 16
            tlut = self.infos_textures.get(nom, {}).get("tlut_chemin")
            partagee = tlut and sum(1 for v in self.infos_textures.values() if v.get("tlut_chemin") == tlut) > 1
            if partagee:  # la palette sert aussi à d'autres textures : on garde ses couleurs
                out = self._reindexer(nom, fmt, im)
            else:  # palette neuve, faite pour ton image
                px = np.array(im)
                opaque = px[:, :, 3] >= 128
                trou = not opaque.all()
                q = im.convert("RGB").quantize(n - trou, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
                idx = np.array(q).astype(np.uint8)
                pal = q.getpalette()[: 3 * (n - trou)]
                pal += [0] * (3 * (n - trou) - len(pal))
                if trou:
                    idx = idx + 1
                    idx[~opaque] = 0
                    pal = [0, 0, 0] + pal
                out = Image.fromarray(idx, "P")
                out.putpalette(pal)
                out.info["transparency"] = bytes([0 if trou else 255] + [255] * (n - 1))
        dest = self.dossier / "textures" / f"{nom}.{fmt}.png"
        for vieux in dest.parent.glob(f"{Path(nom).name}.*.png"):
            vieux.unlink()
        textures.sauver_png(out, dest)
        return dest, fmt, w, h

    def empaqueter(self, installer=True):
        res, avert = self.ressources()
        sortie = self.dossier / f"{self.conf['nom']}.o2r"
        ecrire_archive(sortie, res)
        if installer:
            mods = self.soh / "mods"
            mods.mkdir(exist_ok=True)
            shutil.copy(sortie, mods / sortie.name)
            try:  # réglages imposés par le mod (reglages_soh.json)
                from .reglages_soh import appliquer_reglages_mod
                n, msg = appliquer_reglages_mod(self)
                if n or "ferme-le" in msg:
                    avert = list(avert) + [msg]
            except Exception as e:
                avert = list(avert) + [f"réglages du mod non appliqués : {e}"]
        return sortie, len(res), avert
