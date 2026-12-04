"""Les lieux, tous ensemble : ceux du jeu d'origine ET ceux que tu as construits dans « Mes lieux ».

Partout où l'on choisit un lieu (Jouer, Quêtes, Ocarina, Ennemis, Créer un personnage, Journal...), on passe par ici :
  - `liste(projet)`             : tous les lieux (les tiens en tête, « 🗺️ ... »), avec leurs entrées possibles ;
  - `entrees_jouer(projet, src)`: la liste « Où ? » de l'onglet Jouer (valeur = numéro d'entrée du jeu, ou "mod:<lieu>:<départ>") ;
  - `lancer_en_debug(...)`      : prépare le lancement en debug au bon endroit (entrée du jeu, ou aiguillage de ton lieu) ;
  - `Resolveur`                 : traduit un lieu du mod en C++ (il n'a pas de numéro de scène : il occupe un « casier »).

Une valeur de lieu du mod s'écrit "mod:<slug>" (le lieu) ou "mod:<slug>:<n>" (le départ de Link n° n de ce lieu).
"""
from . import debug, lieux, scenes

PREFIXE_MOD = "mod:"
MARQUE = "🗺️ "
LIEU_MOD_BASE = 10000     # numéro de « scène » d'un lieu du mod dans le C++ des quêtes (10000 + rang) : jamais un vrai SCENE_xxx


def est_mod(valeur):
    return isinstance(valeur, str) and valeur.startswith(PREFIXE_MOD)


def analyser(valeur):
    """"mod:village:1" -> ("village", 1) ; "mod:village" -> ("village", 0) ; autre chose -> None"""
    if not est_mod(valeur):
        return None
    morceaux = valeur[len(PREFIXE_MOD):].split(":")
    try:
        return morceaux[0], (int(morceaux[1]) if len(morceaux) > 1 else 0)
    except ValueError:
        return morceaux[0], 0


def nom_mod(nom):
    return f"{MARQUE}{nom} (mon lieu)"


def liste(projet, sources=None, jeu=True):
    """Tous les lieux. -> liste de dict : nom (affiché), type ("mod"/"jeu"), valeur ("mod:<slug>" ou SCENE_xxx), scene
    (dossier de scène, ou sohmod_<slug>), slug (lieux du mod), entrees [(valeur, nom)] (départs de Link d'un lieu du mod).
    Les lieux du mod d'abord, puis ceux du jeu (si les sources de SoH sont connues)."""
    out = []
    if projet:
        for sl, l in sorted(lieux.charger_tous(projet).items(), key=lambda t: t[1].get("nom", t[0]).lower()):
            deps = lieux.entrees_du_lieu(projet, sl) or [(0, "Entrée 1")]
            out.append({"nom": nom_mod(l.get("nom", sl)), "type": "mod", "valeur": f"{PREFIXE_MOD}{sl}",
                        "scene": lieux.PREFIXE + sl, "slug": sl,
                        "entrees": [(f"{PREFIXE_MOD}{sl}:{i}", n) for i, n in deps]})
    src = sources or (projet.conf.get("sources_soh") if projet else None)
    if src and jeu:
        try:
            from . import createur
            sc, _ = createur._scenes_sources(src)
        except (OSError, ValueError):
            sc = {}
        jeu = [{"nom": scenes.NOMS_SCENES.get(d, d) + f" ({d})", "type": "jeu", "valeur": const, "scene": d, "slug": None,
                "entrees": []} for d, const in sc.items()]
        out += sorted(jeu, key=lambda x: x["nom"].lower())
    return out


def paires_lieux(projet, sources=None):
    """[(valeur, nom affiché)] pour les menus « choisis un lieu » ; tes lieux en tête."""
    return [(l["valeur"], l["nom"]) for l in liste(projet, sources)]


def paires_entrees(projet):
    """[(valeur, nom)] : un élément par départ de Link de chaque lieu du mod (pour « téléporter vers... »)"""
    out = []
    if not projet:
        return out
    for l in liste(projet):
        if l["type"] != "mod":
            continue
        for v, n in l["entrees"]:
            out.append((v, l["nom"] if len(l["entrees"]) == 1 else f"{l['nom']} — {n}"))
    return out


def entrees_jouer(projet, sources):
    """La liste « Où ? » de l'onglet Jouer : [(valeur, nom)]. Tes lieux en tête (un élément par départ s'il y en a plusieurs)."""
    return paires_entrees(projet) + debug.entrees(sources)


def nom_de_valeur(projet, valeur):
    """nom affiché d'une valeur "mod:<slug>[:n]" (sinon la valeur telle quelle)"""
    a = analyser(valeur)
    if a is None:
        return str(valeur)
    nom = lieux.charger_tous(projet).get(a[0], {}).get("nom", a[0]) if projet else a[0]
    return nom_mod(nom)


def preparer_lancement(projet, valeur, age="enfant", niveau=1, heure=12, outils=True):
    """Écrit les fichiers de lancement en debug pour ce lieu. `valeur` : numéro d'entrée du jeu (int) ou "mod:<slug>[:n]".
    -> (numéro d'entrée passé au debug, texte d'avertissement ou "")"""
    a = analyser(valeur)
    if a is None:
        debug.preparer(projet.soh, int(valeur), age, niveau, heure, outils)
        return int(valeur), ""
    slug, depart = a
    if slug not in lieux.charger_tous(projet):
        raise ValueError(f"le lieu « {slug} » n'existe plus dans « Mes lieux »")
    num = lieux.preparer_test(projet, slug, depart)
    if num is None:
        raise ValueError("aucun casier d'aiguillage libre (les 8 sont pris par « Créer une scène »)")
    debug.preparer(projet.soh, num, age, niveau, heure, outils, extra={"lieu": slug, "depart": depart})
    avert = ""
    try:
        from . import createur
        if createur.a_recompiler(projet):
            avert = ("Les lieux utilisent un petit morceau de C++ (scripts/lieux_auto.cpp) qui n'est pas encore dans ton SoH : "
                     "va dans l'onglet 📜 Scripts, clique sur « Compiler », puis relance.")
    except Exception:
        pass
    return num, avert


def relancer_config(projet, cfg):
    """Pour « relancer au même endroit » (Journal) : refait les fichiers comme la dernière fois (y compris un lieu du mod)."""
    if cfg.get("lieu"):
        return preparer_lancement(projet, f"{PREFIXE_MOD}{cfg['lieu']}:{cfg.get('depart', 0)}", cfg.get("age", "enfant"),
                                  cfg.get("niveau", 1), cfg.get("heure", 12), cfg.get("outils_dev", True))
    debug.preparer(projet.soh, cfg.get("entree", 0), cfg.get("age", "enfant"), cfg.get("niveau", 1), cfg.get("heure", 12),
                   cfg.get("outils_dev", True))
    return cfg.get("entree", 0), ""


# ====================================================================================== côté C++
class Resolveur:
    """Traduit les lieux du mod en C++ pour un générateur (quêtes, chants d'ocarina, ennemis).
    Un lieu du mod n'a pas de numéro de scène : on lui donne LIEU_MOD_BASE + son rang dans la liste triée des lieux,
    et `ContexteScene(sceneNum)` (généré ici) renvoie ce numéro quand Link est dans ce lieu, sinon le vrai sceneNum.
    Les fonctions SohMod_xxx viennent de scripts/lieux_auto.cpp : elles ne sont référencées QUE si un lieu du mod est utilisé
    (sinon erreur de lien quand le projet n'a pas de lieu)."""

    def __init__(self, projet):
        self.slugs = sorted(lieux.charger_tous(projet)) if projet else []
        self.utilise = False

    def numero(self, valeur, contexte=""):
        """"mod:<slug>[:n]" -> LIEU_MOD_BASE + rang ; None si ce n'est pas un lieu du mod ou s'il n'existe plus"""
        a = analyser(valeur)
        if a is None:
            return None
        if a[0] not in self.slugs:
            return None   # (l'appelant prévient : le lieu n'existe plus)
        self.utilise = True
        return LIEU_MOD_BASE + self.slugs.index(a[0])

    def numero_entree(self, valeur, contexte=""):
        """"mod:<slug>:n" -> (rang + 1, n) pour « téléporter » ; None si ce n'est pas un lieu du mod"""
        n = self.numero(valeur, contexte)
        if n is None:
            return None
        return n - LIEU_MOD_BASE + 1, analyser(valeur)[1]

    def cpp(self):
        """code à mettre en tête du fichier généré : ContexteScene(sceneNum) et EntreeLieuMod(rang + 1, départ)"""
        if not self.utilise:
            return ("// (aucun lieu de « Mes lieux » n'est utilisé ici)\n"
                    "static int ContexteScene(int sceneNum) { return sceneNum; }\n"
                    "static int EntreeLieuMod(int, int) { return -1; }\n")
        noms = ", ".join('"%s"' % s for s in self.slugs)
        return (f'''// Tes lieux de « Mes lieux » n'ont pas de SCENE_xxx : on les reconnaît par leur identifiant (scripts/lieux_auto.cpp).
extern "C" const char* SohMod_LieuDeScene(int sceneNum);
extern "C" int SohMod_EntreeLieu(const char* slug, int depart);
static const char* gLieuxMod[] = {{ {noms} }};
static const int LIEU_MOD_BASE = {LIEU_MOD_BASE};
// numéro de scène « logique » : LIEU_MOD_BASE + rang si Link est dans un de tes lieux, sinon le vrai sceneNum
static int ContexteScene(int sceneNum) {{
    const char* l = SohMod_LieuDeScene(sceneNum);
    if (l != NULL && l[0] != 0) {{
        for (int i = 0; i < (int)(sizeof(gLieuxMod) / sizeof(gLieuxMod[0])); i++) {{
            if (strcmp(l, gLieuxMod[i]) == 0) {{
                return LIEU_MOD_BASE + i;
            }}
        }}
    }}
    return sceneNum;
}}
// numéro d'entrée pour aller dans le lieu n° (rang + 1) au départ de Link n° `depart` ; -1 si impossible
static int EntreeLieuMod(int rang1, int depart) {{
    return rang1 >= 1 && rang1 <= (int)(sizeof(gLieuxMod) / sizeof(gLieuxMod[0])) ? SohMod_EntreeLieu(gLieuxMod[rang1 - 1], depart) : -1;
}}
''')
