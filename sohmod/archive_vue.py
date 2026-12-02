"""« Archive vue du projet » : l'archive du jeu (oot.o2r) + des ressources en plus (par exemple celles de tes lieux).

Elle a la même interface que Archive (noms, lire, entete, in...) : les onglets Scènes et Monde 3D la lisent comme
n'importe quelle archive, et ne voient pas la différence entre un lieu du jeu et un de tes lieux.
`extra` peut être un dict qui change après coup (la vue le relit à chaque appel).
"""
from .archive import Entete, TAILLE_ENTETE


class ArchiveVue:
    def __init__(self, base, extra):
        self.base = base
        self.extra = extra

    @property
    def zips(self):
        return self.base.zips

    def noms(self, filtre=None):
        noms = set(self.base.noms(filtre))
        noms.update(n for n in self.extra if not filtre or filtre.lower() in n.lower())
        return sorted(noms)

    def __contains__(self, nom):
        return nom in self.extra or nom in self.base

    def lire(self, nom):
        if nom in self.extra:
            return self.extra[nom]
        return self.base.lire(nom)

    def entete(self, nom):
        return Entete.lire(self.lire(nom)[:TAILLE_ENTETE])

    def __getattr__(self, nom):  # tout le reste (index...) : celui de l'archive du jeu
        return getattr(self.base, nom)
