"""Règles de collision d'un lieu : quel nom de matériau Blender donne quel type de sol.

Ce fichier est lu à la fois par SohModder et DANS Blender (blender_lieu.py) : pas d'import du reste du programme.

Dans Blender, tu donnes à un matériau un nom qui CONTIENT un de ces mots (« herbe », « Eau.001 », « lave_rouge »,
« col_vide »...) et le décor se comporte comme ça dans le jeu. Tu peux aussi écrire la propriété personnalisée
« soh_collision » sur un objet (exemple : herbe) : elle gagne sur le nom du matériau.

Les nombres viennent des sources de SoH (z_bgcheck.c, z_player.c) :
  d0 (premier mot du « type de surface »)  bits 8-12 : n° de sortie ; bits 13-17 : type de sol ; bits 21-25 : type de mur ;
                                           bits 26-29 : propriété du sol (5 = le vide : Link réapparaît)
  d1 (second mot)                          bits 0-3 : matière (bruit des pas) ; bits 4-5 : effet du sol (1 = glisse)
"""
import re
import unicodedata

# clé -> dict(nom, d0, d1, visible, collision, aide)
TYPES = {
    "sol": dict(nom="Sol normal", d0=0, d1=0, visible=True, collision=True, aide="le sol et les murs ordinaires"),
    "herbe": dict(nom="Herbe", d0=0, d1=8, visible=True, collision=True, aide="sol normal, bruit de pas dans l'herbe"),
    "sable": dict(nom="Sable", d0=0, d1=1, visible=True, collision=True, aide="sol normal, bruit de pas dans le sable"),
    "pierre": dict(nom="Pierre", d0=0, d1=2, visible=True, collision=True, aide="sol normal, bruit de pas sur la pierre"),
    "eau": dict(nom="Eau", d0=0, d1=4, visible=True, collision=False,
                aide="la surface devient une vraie boîte d'eau : Link nage (mets un fond solide dessous)"),
    "lave": dict(nom="Lave / dégâts", d0=3 << 13, d1=7, visible=True, collision=True,
                 aide="Link perd un cœur environ toutes les secondes dessus (sauf tunique Goron)"),
    "vide": dict(nom="Vide (chute)", d0=5 << 26, d1=0, visible=True, collision=True,
                 aide="Link qui tombe dessus réapparaît au dernier endroit sûr"),
    "echelle": dict(nom="Échelle", d0=2 << 21, d1=10, visible=True, collision=True,
                    aide="mur sur lequel Link grimpe comme à une échelle"),
    "echelle_haut": dict(nom="Haut d'échelle", d0=3 << 21, d1=10, visible=True, collision=True,
                         aide="le bord du haut d'une échelle (pour monter dessus)"),
    "escalade": dict(nom="Mur d'escalade (lianes)", d0=4 << 21, d1=0, visible=True, collision=True,
                     aide="mur couvert de lianes : Link grimpe"),
    "glace": dict(nom="Glace", d0=5 << 13, d1=12, visible=True, collision=True,
                  aide="sol glissant (sauf avec les bottes de fer)"),
    "glissant": dict(nom="Pente non marchable", d0=0, d1=1 << 4, visible=True, collision=True,
                     aide="Link glisse vers le bas au lieu de marcher"),
    "invisible": dict(nom="Collision invisible", d0=0, d1=0, visible=False, collision=True,
                      aide="mur ou sol solide qu'on ne voit pas (barrière)"),
    "sans_collision": dict(nom="Décor sans collision", d0=0, d1=0, visible=True, collision=False,
                           aide="se voit mais Link passe à travers (feuillage, brouillard...)"),
}

# mots acceptés en plus (autres langues, variantes)
ALIAS = {
    "grass": "herbe", "gazon": "herbe", "water": "eau", "lava": "lave", "degats": "lave", "damage": "lave",
    "void": "vide", "chute": "vide", "ladder": "echelle", "climb": "escalade", "liane": "escalade", "lianes": "escalade",
    "ice": "glace", "sand": "sable", "stone": "pierre", "slide": "glissant", "pente": "glissant",
    "nonmarchable": "glissant", "non_marchable": "glissant", "invisible": "invisible", "barriere": "invisible",
    "nocollision": "sans_collision", "sans_col": "sans_collision",
}


def _normaliser(nom):
    s = unicodedata.normalize("NFKD", str(nom)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def cle_collision(nom_materiau="", propriete=None):
    """-> clé de TYPES. La propriété de l'objet gagne ; sinon on cherche un mot connu dans le nom du matériau."""
    if propriete:
        p = _normaliser(propriete)
        p = ALIAS.get(p, p)
        if p in TYPES:
            return p
    n = _normaliser(nom_materiau)
    if n in ("non_marchable", "nonmarchable"):
        return "glissant"
    if n in ("echelle_haut", "haut_echelle", "ladder_top"):
        return "echelle_haut"
    if n in ("sans_collision",) or n.startswith("sans_collision"):
        return "sans_collision"
    for mot in n.split("_"):
        mot = ALIAS.get(mot, mot)
        if mot in TYPES:
            return mot
    return "sol"
