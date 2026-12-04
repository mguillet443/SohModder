"""Quêtes et cinématiques : des événements « QUAND ... SI ... ALORS ... » sans écrire de code.

Tout est enregistré dans projet/quetes.json :
    drapeaux       {nom lisible : numéro} (les numéros sont partagés avec les personnages créés : mémoire 0 à 255)
    quetes         [{nom, description, evenements: [{id, nom, quand, repeter, arreter, si, alors}]}]
    cinematiques   [{nom, lieu, etapes: [...]}]

SohModder génère projet/scripts/quetes_auto.cpp (réécrit à chaque fois) : des TABLEAUX (événements, conditions, étapes)
lus par un petit interpréteur C++ fixe (cpp_quetes/quetes.cpp.tpl) branché sur les hooks de SoH (GameInteractor).

Pourquoi une caméra scriptée plutôt qu'une vraie ressource « Cutscene » (format z64cutscene) ?
  - Une ressource Cutscene est lue par Cutscene_ProcessCommands (soh/src/code/z_demo.c) seulement quand
    gSaveContext.cutsceneIndex >= 0xFFF0 et que csCtx.segment pointe sur elle ; la fin passe par des « terminateurs »
    (Cutscene_Command_Terminator) qui branchent vers des entrées/scènes codées en dur selon un numéro, et les acteurs de la
    cinématique (CS_PLAYER_CUE_LIST, CS_NPC_CUE_LIST) doivent avoir été prévus par la scène. Impossible de la lancer depuis
    n'importe où sans casser l'état du jeu, et les cinématiques ne peuvent pas parler à des personnages créés.
  - La méthode « caméra scriptée » est celle des acteurs du jeu eux-mêmes (intro de Ganondorf, Boss_Ganon : csCamIndex,
    Play_CreateSubCamera, Play_ChangeCameraStatus, Play_CameraSetAtEye, Player_SetCsActionWithHaltedActors, func_80064520 /
    func_80064534 pour les bandes noires) : elle marche dans n'importe quelle scène, sans ressource à fabriquer.
"""
import json
import math
import re
import unicodedata
import uuid
from pathlib import Path

from . import createur, lieux_communs
from . import textes as T_

FICHIER = "quetes.json"
DOSSIER_CPP = Path(__file__).resolve().parent / "cpp_quetes"
ID_MESSAGE_DEBUT = 0xA000
PREMIER_DRAPEAU = 255          # les drapeaux automatiques sont numérotés de 255 vers le bas (les tiens : 0, 1, 2...)
IMAGES_PAR_SECONDE = 20


# =================================================================== listes de choix « en dur » (en français)
CHANTS = [(0, "Menuet des bois", "OCARINA_SONG_MINUET"), (1, "Boléro du feu", "OCARINA_SONG_BOLERO"),
          (2, "Sérénade de l'eau", "OCARINA_SONG_SERENADE"), (3, "Requiem de l'esprit", "OCARINA_SONG_REQUIEM"),
          (4, "Nocturne de l'ombre", "OCARINA_SONG_NOCTURNE"), (5, "Prélude de la lumière", "OCARINA_SONG_PRELUDE"),
          (6, "Chant de Saria", "OCARINA_SONG_SARIAS"), (7, "Chant d'Épona", "OCARINA_SONG_EPONAS"),
          (8, "Berceuse de Zelda", "OCARINA_SONG_LULLABY"), (9, "Chant du soleil", "OCARINA_SONG_SUNS"),
          (10, "Chant du temps", "OCARINA_SONG_TIME"), (11, "Chant des tempêtes", "OCARINA_SONG_STORMS")]

SONS = [("Petit « ding » de réussite", "NA_SE_SY_CORRECT_CHIME"), ("Objet obtenu", "NA_SE_SY_GET_ITEM"),
        ("Erreur (bip)", "NA_SE_SY_ERROR"), ("Rubis ramassé", "NA_SE_SY_GET_RUPY"), ("Valider", "NA_SE_SY_DECIDE"),
        ("Rire de Ganondorf", "NA_SE_EN_GANON_LAUGH"), ("Interrupteur en diamant", "NA_SE_EV_DIAMOND_SWITCH"),
        ("Porte de pierre qui s'arrête", "NA_SE_EV_STONEDOOR_STOP"), ("Statue qui s'ouvre", "NA_SE_EV_STONE_STATUE_OPEN"),
        ("Pont qui s'ouvre", "NA_SE_EV_BRIDGE_OPEN"), ("Explosion", "NA_SE_EV_EXPLOSION"), ("Chien qui aboie", "NA_SE_EV_SMALL_DOG_BARK"),
        ("Cocotte", "NA_SE_EV_CHICKEN_CRY_N"), ("Vache", "NA_SE_EV_COW_CRY"), ("Navi : « Hé ! »", "NA_SE_VO_NAVY_HELLO"),
        ("Bloc qui tombe", "NA_SE_EV_BLOCK_BOUND")]

MUSIQUES_DEFAUT = [(0x3C, "Forêt Kokiri"), (0x02, "Plaine d'Hyrule"), (0x18, "Donjon"), (0x1E, "Combat de boss"),
                   (0x4D, "Mini-boss")]

# (nom affiché, constante ACTOR_..., paramètre) — mêmes réglages que la bibliothèque de l'onglet Monde 3D
ACTEURS = [("Rubis vert", "ACTOR_EN_ITEM00", 0), ("Rubis bleu", "ACTOR_EN_ITEM00", 1), ("Rubis rouge", "ACTOR_EN_ITEM00", 2),
           ("Cœur", "ACTOR_EN_ITEM00", 3), ("Quart de cœur", "ACTOR_EN_ITEM00", 6), ("Bombes", "ACTOR_EN_ITEM00", 8),
           ("Jarre", "ACTOR_OBJ_TSUBO", 0), ("Caisse", "ACTOR_OBJ_KIBAKO", 0), ("Fée", "ACTOR_EN_ELF", 2),
           ("Cocotte", "ACTOR_EN_NIW", 0), ("Kokiri", "ACTOR_EN_KO", 0xFF00), ("Saria", "ACTOR_EN_SA", 0),
           ("Mido", "ACTOR_EN_MD", 0x0100), ("Habitant", "ACTOR_EN_HY", 7), ("Torche allumée", "ACTOR_OBJ_SYOKUDAI", 0x2000),
           ("Panneau", "ACTOR_EN_KANBAN", 0x0312), ("Skulltula", "ACTOR_EN_SW", 0), ("Mojo Baba", "ACTOR_EN_DEKUBABA", 0),
           ("Octorok", "ACTOR_EN_OKUTA", 0), ("Stalfos", "ACTOR_EN_TEST", 0), ("Lézalfos", "ACTOR_EN_ZF", 0xFFFF),
           ("Chauve-souris", "ACTOR_EN_FIREFLY", 0), ("Stalenfant", "ACTOR_EN_SKB", 0), ("Peehat", "ACTOR_EN_PEEHAT", 0xFFFF)]
ENNEMIS = [("N'importe quel ennemi", "*")] + [(n, a) for n, a, _ in ACTEURS[16:]]

# objets que Link peut posséder : (nom, genre, arguments C++)
OBJETS_POSSEDES = [
    ("Ocarina des fées", "objet", "ITEM_OCARINA_FAIRY"), ("Ocarina du temps", "objet", "ITEM_OCARINA_TIME"),
    ("Lance-pierre", "objet", "ITEM_SLINGSHOT"), ("Arc", "objet", "ITEM_BOW"), ("Boomerang", "objet", "ITEM_BOOMERANG"),
    ("Grappin", "objet", "ITEM_HOOKSHOT"), ("Super grappin", "objet", "ITEM_LONGSHOT"), ("Bombes", "objet", "ITEM_BOMB"),
    ("Missiles teigneux", "objet", "ITEM_BOMBCHU"), ("Noix Mojo", "objet", "ITEM_NUT"), ("Bâtons Mojo", "objet", "ITEM_STICK"),
    ("Masse des titans", "objet", "ITEM_HAMMER"), ("Monocle de vérité", "objet", "ITEM_LENS"),
    ("Flèche de feu", "objet", "ITEM_ARROW_FIRE"), ("Flèche de glace", "objet", "ITEM_ARROW_ICE"),
    ("Flèche de lumière", "objet", "ITEM_ARROW_LIGHT"), ("Feu de Din", "objet", "ITEM_DINS_FIRE"),
    ("Vent de Farore", "objet", "ITEM_FARORES_WIND"), ("Amour de Nayru", "objet", "ITEM_NAYRUS_LOVE"),
    ("Haricot magique", "objet", "ITEM_BEAN"), ("Flacon vide", "objet", "ITEM_BOTTLE"),
    ("Lettre de Zelda", "objet", "ITEM_LETTER_ZELDA"),
    ("Épée Kokiri", "equip", "EQUIP_TYPE_SWORD, EQUIP_INV_SWORD_KOKIRI"),
    ("Épée de Maître", "equip", "EQUIP_TYPE_SWORD, EQUIP_INV_SWORD_MASTER"),
    ("Bouclier Mojo", "equip", "EQUIP_TYPE_SHIELD, EQUIP_INV_SHIELD_DEKU"),
    ("Bouclier hylien", "equip", "EQUIP_TYPE_SHIELD, EQUIP_INV_SHIELD_HYLIAN"),
    ("Bouclier miroir", "equip", "EQUIP_TYPE_SHIELD, EQUIP_INV_SHIELD_MIRROR"),
    ("Tunique Goron", "equip", "EQUIP_TYPE_TUNIC, EQUIP_INV_TUNIC_GORON"),
    ("Tunique Zora", "equip", "EQUIP_TYPE_TUNIC, EQUIP_INV_TUNIC_ZORA"),
    ("Bottes de plomb", "equip", "EQUIP_TYPE_BOOTS, EQUIP_INV_BOOTS_IRON"),
    ("Bottes des airs", "equip", "EQUIP_TYPE_BOOTS, EQUIP_INV_BOOTS_HOVER"),
    ("Pierre Kokiri (émeraude)", "quete", "QUEST_KOKIRI_EMERALD"), ("Rubis Goron", "quete", "QUEST_GORON_RUBY"),
    ("Saphir Zora", "quete", "QUEST_ZORA_SAPPHIRE"), ("Médaillon de la forêt", "quete", "QUEST_MEDALLION_FOREST"),
    ("Chant de Saria (appris)", "quete", "QUEST_SONG_SARIA"), ("Chant d'Épona (appris)", "quete", "QUEST_SONG_EPONA"),
    ("Berceuse de Zelda (apprise)", "quete", "QUEST_SONG_LULLABY"), ("Carte Gerudo", "quete", "QUEST_GERUDO_CARD"),
    ("Pierre de souffrance", "quete", "QUEST_STONE_OF_AGONY"),
]


# =================================================================== les types (QUAND / SI / ALORS)
# champ = (clé, genre, libellé, valeur par défaut[, extra])
# genres : texte ligne entier reel choix drapeau gi objet entree lieu perso qui acteur musique son chant ennemi pos
#          oui_non cinematique
QUAND = {
    "parler_perso": ("💬 On parle à un personnage que j'ai créé", [("perso", "perso", "Personnage", "")],
                     "On parle à {perso}"),
    "parler_jeu": ("💬 On ouvre un dialogue du jeu (numéro de message)",
                   [("texte_id", "entier", "Numéro du dialogue (onglet Textes)", 0, (0, 65535))],
                   "On ouvre le dialogue n°{texte_id}"),
    "entrer": ("🚪 Link entre dans un lieu", [("lieu", "lieu", "Lieu", "")], "Link entre dans {lieu}"),
    "coffre": ("🧰 On ouvre un coffre", [("lieu", "lieu", "Dans le lieu", ""),
                                         ("coffre", "entier", "Numéro du coffre (-1 = n'importe lequel)", -1, (-1, 31))],
               "On ouvre le coffre {coffre} de {lieu}"),
    "ennemi": ("⚔️ On tue un ennemi", [("ennemi", "ennemi", "Quel ennemi", "*")], "On tue : {ennemi}"),
    "salle_videe": ("🏁 Tous les ennemis d'une salle sont morts",
                    [("lieu", "lieu", "Dans le lieu", ""),
                     ("salle", "entier", "Numéro de la salle (-1 = n'importe laquelle)", -1, (-1, 63))],
                    "La salle {salle} de {lieu} est vidée"),
    "objet_recu": ("🎁 Link obtient un objet", [("objet", "gi", "Objet obtenu", 0)], "Link obtient : {objet}"),
    "chant": ("🎵 Link joue un chant à l'ocarina", [("chant", "chant", "Chant", 0)], "Link joue : {chant}"),
    "drapeau": ("🚩 Un drapeau est mis", [("drapeau", "drapeau", "Drapeau", "")], "Le drapeau « {drapeau} » est mis"),
    "interrupteur": ("🔘 Un interrupteur est actionné",
                     [("lieu", "lieu", "Dans le lieu", ""),
                      ("interrupteur", "entier", "Numéro de l'interrupteur (-1 = n'importe lequel)", -1, (-1, 63))],
                     "L'interrupteur {interrupteur} de {lieu} est actionné"),
    "conditions": ("✨ Dès que les conditions (SI) deviennent vraies", [], "Dès que les conditions sont vraies"),
}

SI = {
    "drapeau_mis": ("🚩 Le drapeau est mis", [("drapeau", "drapeau", "Drapeau", "")], "« {drapeau} » est mis"),
    "drapeau_non": ("⬜ Le drapeau n'est PAS mis", [("drapeau", "drapeau", "Drapeau", "")], "« {drapeau} » n'est pas mis"),
    "objet": ("🎒 Link possède un objet", [("objet", "objet", "Objet", "")], "Link possède : {objet}"),
    "age": ("🧒 Link est enfant / adulte", [("age", "choix", "Link est", "enfant", [("enfant", "enfant"), ("adulte", "adulte")])],
            "Link est {age}"),
    "rubis": ("💎 Link a au moins N rubis", [("n", "entier", "Rubis", 3, (0, 999))], "Link a au moins {n} rubis"),
    "coeurs": ("❤️ Link a au moins N cœurs", [("n", "entier", "Cœurs", 3, (3, 20))], "Link a au moins {n} cœurs"),
    "heure": ("🕐 Il est entre deux heures", [("de", "entier", "De (heure, 0 à 23)", 6, (0, 23)),
                                              ("a", "entier", "À (heure, 0 à 23)", 18, (0, 23))],
              "Il est entre {de} h et {a} h"),
    "lieu": ("📍 Link est dans un lieu", [("lieu", "lieu", "Lieu", "")], "Link est dans {lieu}"),
}

# (libellé, champs, résumé, où : "e" = événements, "c" = cinématiques, "ec" = les deux)
ALORS = {
    "message": ("💬 Afficher un message", [("qui", "ligne", "Qui parle (facultatif)", ""), ("texte", "texte", "Texte", "")],
                "{qui} Message : « {texte} »", "ec"),
    "donner": ("🎁 Donner un objet à Link", [("objet", "gi", "Objet", 0)], "Donner : {objet}", "e"),
    "drapeau_mettre": ("🚩 Mettre un drapeau", [("drapeau", "drapeau", "Drapeau", "")], "Mettre le drapeau « {drapeau} »", "ec"),
    "drapeau_enlever": ("⬜ Enlever un drapeau", [("drapeau", "drapeau", "Drapeau", "")], "Enlever le drapeau « {drapeau} »", "ec"),
    "rubis": ("💎 Donner ou retirer des rubis", [("n", "entier", "Rubis (négatif = en retirer)", 5, (-999, 999))],
              "Rubis : {n:+d}", "ec"),
    "teleporter": ("🌀 Téléporter Link", [("entree", "entree", "Vers", 0)], "Téléporter vers {entree}", "e"),
    "apparaitre_perso": ("🧙 Faire apparaître un personnage que j'ai créé",
                         [("perso", "perso", "Personnage", ""), ("pos", "pos", "Où (x, y, z)", [0, 0, 0]),
                          ("angle", "reel", "Regarde vers (degrés)", 0.0, (-360, 360))],
                         "Faire apparaître {perso} en {pos}", "ec"),
    "disparaitre_perso": ("💨 Faire disparaître un personnage créé", [("perso", "perso", "Personnage", "")],
                          "Faire disparaître {perso}", "ec"),
    "apparaitre_acteur": ("✨ Faire apparaître un acteur du jeu",
                          [("acteur", "acteur", "Acteur", "ACTOR_EN_ITEM00"), ("params", "entier", "Paramètre", 0, (0, 65535)),
                           ("pos", "pos", "Où (x, y, z)", [0, 0, 0]), ("angle", "reel", "Regarde vers (degrés)", 0.0, (-360, 360))],
                          "Faire apparaître {acteur} en {pos}", "ec"),
    "apparaitre_coffre": ("🧰 Faire apparaître un coffre",
                          [("objet", "gi", "Contenu", 0), ("grand", "oui_non", "Grand coffre", False),
                           ("flag", "entier", "Numéro du coffre (0 à 31, doit être libre dans la scène)", 30, (0, 31)),
                           ("pos", "pos", "Où (x, y, z)", [0, 0, 0]), ("angle", "reel", "Regarde vers (degrés)", 0.0, (-360, 360))],
                          "Coffre ({objet}) en {pos}", "e"),
    "interrupteur": ("🔓 Ouvrir une porte (interrupteur de la scène)",
                     [("n", "entier", "Numéro de l'interrupteur (0 à 63)", 0, (0, 63)),
                      ("etat", "choix", "Action", "1", [("1", "actionner (ouvre)"), ("0", "relâcher (referme)")])],
                     "Interrupteur {n} : {etat}", "ec"),
    "son": ("🔊 Jouer un son", [("son", "son", "Son", "NA_SE_SY_CORRECT_CHIME")], "Jouer le son « {son} »", "ec"),
    "musique": ("🎼 Jouer une musique", [("musique", "musique", "Musique", 0x3C)], "Musique : {musique}", "ec"),
    "attendre": ("⏳ Attendre", [("secondes", "reel", "Secondes", 1.0, (0.1, 60))], "Attendre {secondes} s", "ec"),
    "cinematique": ("🎬 Lancer une cinématique", [("cinematique", "cinematique", "Cinématique", "")],
                    "Cinématique « {cinematique} »", "e"),
    # ---- seulement dans une cinématique
    "camera": ("🎥 Plan de caméra", [("pos", "pos", "Caméra (x, y, z)", [0, 100, 200]), ("vise", "pos", "Elle regarde (x, y, z)", [0, 60, 0]),
                                    ("glisse", "oui_non", "Glisser vers une 2e position", False),
                                    ("pos_fin", "pos", "Caméra à la fin", [0, 100, 200]),
                                    ("vise_fin", "pos", "Regarde à la fin", [0, 60, 0]),
                                    ("duree", "reel", "Durée (secondes)", 3.0, (0.1, 120)),
                                    ("fov", "reel", "Zoom (angle de vue, 60 = normal, 30 = gros zoom)", 60.0, (10, 120)),
                                    ("lisse", "oui_non", "Départ et arrivée en douceur", True)],
               "Caméra {pos} → regarde {vise} ({duree} s)", "c"),
    "deplacer": ("🚶 Faire marcher quelqu'un", [("qui", "qui", "Qui", "Link"), ("pos", "pos", "Vers (x, y, z : y est ignoré)", [0, 0, 0]),
                                                ("vitesse", "reel", "Vitesse (3 = marche)", 3.0, (0.5, 10)),
                                                ("attendre", "oui_non", "Attendre qu'il soit arrivé", True)],
                 "{qui} marche vers {pos}", "c"),
    "tourner": ("↪️ Faire tourner quelqu'un", [("qui", "qui", "Qui", "Link"),
                                               ("mode", "choix", "Vers", "link", [("link", "Link"), ("point", "un point"), ("angle", "un angle")]),
                                               ("pos", "pos", "Le point (x, y, z)", [0, 0, 0]),
                                               ("angle", "reel", "L'angle en degrés", 0.0, (-360, 360))],
                "{qui} se tourne ({mode})", "c"),
    "fondu": ("🌑 Fondu au noir", [("sens", "choix", "Fondu", "noir", [("noir", "vers le noir"), ("clair", "depuis le noir")]),
                                   ("duree", "reel", "Durée (secondes)", 1.0, (0.1, 20))],
              "Fondu {sens} ({duree} s)", "c"),
}
POUR_EVENEMENT = {k: v for k, v in ALORS.items() if "e" in v[3]}
POUR_CINEMATIQUE = {k: v for k, v in ALORS.items() if "c" in v[3]}


def champs(registre, type_):
    return registre[type_][1]


def nouveau_dict(registre, type_):
    d = {"type": type_}
    for c in champs(registre, type_):
        d[c[0]] = json.loads(json.dumps(c[3]))
    return d


# =================================================================== noms, fichiers, enregistrement
def normaliser_nom(nom):
    s = unicodedata.normalize("NFKD", str(nom)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def fichier(projet):
    return Path(projet.dossier) / FICHIER


def fichier_cpp(projet):
    return Path(projet.dossier) / "scripts" / "quetes_auto.cpp"


def vide():
    return {"drapeaux": {}, "quetes": [], "cinematiques": []}


def charger(projet):
    f = fichier(projet)
    d = vide()
    if f.exists():
        try:
            d.update(json.loads(f.read_text()))
        except (OSError, ValueError):
            pass
    return d


def enregistrer(projet, d):
    fichier(projet).write_text(json.dumps(d, ensure_ascii=False, indent=1))


def nouvel_id():
    return uuid.uuid4().hex[:8]


def nouvelle_quete(nom="Nouvelle quête"):
    return {"nom": nom, "description": "", "evenements": []}


def nouvel_evenement(nom="Nouvel événement"):
    return {"id": nouvel_id(), "nom": nom, "quand": nouveau_dict(QUAND, "parler_perso"), "repeter": "une_fois",
            "arreter": True, "si": [], "alors": []}


def nouvelle_cinematique(nom="Nouvelle cinématique"):
    return {"nom": nom, "lieu": "", "etapes": []}


# =================================================================== données du projet (listes de choix)
class Contexte:
    """Tout ce dont l'éditeur et le générateur ont besoin pour traduire les choix en français <-> en C++."""

    def __init__(self, projet=None):
        self.projet = projet
        self.sources = projet.conf.get("sources_soh") if projet else None
        self._cache = {}

    def _une_fois(self, cle, f):
        if cle not in self._cache:
            try:
                self._cache[cle] = f()
            except Exception:
                self._cache[cle] = []
        return self._cache[cle]

    # ---- listes : [(valeur, libellé)]
    def persos(self):
        def f():
            return [(p["nom"], p["nom"]) for p in createur.charger_tous(self.projet)] if self.projet else []
        return self._une_fois("persos", f)

    def lieux(self):
        """[(valeur, nom)] : tes lieux (« mod:<slug> », 🗺️) en tête, puis ceux du jeu (SCENE_xxx)"""
        return self._lieux_mod() + self._lieux_jeu()

    def _lieux_jeu(self):
        def f():
            from . import scenes
            sc, _ = createur._scenes_sources(self.sources)
            out = []
            for dossier, const in sc.items():
                out.append((const, scenes.NOMS_SCENES.get(dossier, dossier) + f" ({dossier})"))
            return sorted(out, key=lambda x: x[1])
        return self._une_fois("lieux", f)

    def _lieux_mod(self):
        """tes lieux de « Mes lieux » (🗺️), en tête de la liste ; jamais d'erreur si le projet n'en a pas"""
        try:
            return [(l["valeur"], l["nom"]) for l in lieux_communs.liste(self.projet, jeu=False) if l["type"] == "mod"] if self.projet else []
        except Exception:
            return []

    def entrees(self):
        """[(valeur, nom)] : les départs de Link de tes lieux (« mod:<slug>:<n> ») en tête, puis les entrées du jeu"""
        def f():
            from . import debug
            return [(n, nom) for n, nom in debug.entrees(self.sources)]
        try:
            mod = lieux_communs.paires_entrees(self.projet)
        except Exception:
            mod = []
        return mod + self._une_fois("entrees", f)

    def objets_gi(self):
        def f():
            from . import scenes
            return [(n, nom) for n, nom in scenes.objets_a_donner(self.sources)]
        return self._une_fois("gi", f)

    def musiques(self):
        def f():
            t = (Path(self.sources).expanduser() / "soh/include/sequence.h").read_text()
            out = []
            for nom, num, com in re.findall(r"#define (NA_BGM_\w+)\s+(0x[0-9A-Fa-f]+)\s*(?://\s*(.*))?", t):
                if nom == "NA_BGM_STOP":
                    continue
                out.append((int(num, 16), (com.strip() or nom[7:].replace("_", " ").title())))
            return [(-1, "(couper la musique)")] + out
        r = self._une_fois("musiques", f)
        return r or [(-1, "(couper la musique)")] + MUSIQUES_DEFAUT

    def flags(self, d):
        return sorted(d.get("drapeaux", {}))

    def liste(self, genre, extra=None):
        if genre == "perso":
            return self.persos()
        if genre == "qui":
            return [("Link", "Link")] + self.persos()
        if genre == "lieu":
            return self.lieux()
        if genre == "entree":
            return self.entrees()
        if genre == "gi":
            return self.objets_gi()
        if genre == "objet":
            return [(n, n) for n, _, _ in OBJETS_POSSEDES]
        if genre == "musique":
            return self.musiques()
        if genre == "son":
            return [(c, n) for n, c in SONS]
        if genre == "chant":
            return [(i, n) for i, n, _ in CHANTS]
        if genre == "ennemi":
            return [(c, n) for n, c in ENNEMIS]
        if genre == "acteur":
            return [(c, n) for n, c, _ in ACTEURS]
        if genre == "cinematique":
            return []
        if genre == "choix":
            return list(extra or [])
        return []

    def libelle(self, genre, valeur, extra=None):
        if genre in ("perso", "qui"):
            return str(valeur) or "(personne)"
        if genre in ("lieu", "entree", "gi", "objet", "musique", "son", "chant", "ennemi", "acteur", "choix"):
            for v, n in self.liste(genre, extra):
                if v == valeur or str(v) == str(valeur):
                    return n
            return str(valeur) if valeur != "" else "(?)"
        if genre == "pos":
            try:
                return "({:g}, {:g}, {:g})".format(*valeur)
            except (TypeError, ValueError):
                return str(valeur)
        if genre == "oui_non":
            return "oui" if valeur else "non"
        return str(valeur)


def resume(registre, etape, ctx, avec_type=False):
    """Phrase en français décrivant une condition, un déclencheur ou une action."""
    spec = registre.get(etape.get("type"))
    if not spec:
        return f"(type inconnu : {etape.get('type')})"
    valeurs = {}
    for c in spec[1]:
        v = etape.get(c[0], c[3])
        if c[1] == "texte":
            v = " ".join(str(v).split())
            v = v if len(v) <= 40 else v[:38] + "…"
        else:
            v = ctx.libelle(c[1], v, c[4] if len(c) > 4 and c[1] == "choix" else None)
        valeurs[c[0]] = v
    modele = spec[2]
    if "{n:+d}" in modele:
        valeurs["n"] = f"{int(etape.get('n', 0)):+d}"
        modele = modele.replace("{n:+d}", "{n}")
    if etape.get("type") == "message":
        qui = str(etape.get("qui") or "").strip()
        valeurs["qui"] = f"{qui} dit :" if qui else "Message :"
        modele = "{qui} « {texte} »"
    try:
        phrase = modele.format_map(valeurs)
    except (KeyError, ValueError):
        phrase = modele
    phrase = phrase.replace("  ", " ").strip()
    return phrase


# =================================================================== drapeaux
def drapeaux_utilises(d):
    """Noms de drapeaux écrits dans les déclencheurs, conditions et actions."""
    noms = set()

    def voir(liste_):
        for e in liste_:
            n = e.get("drapeau")
            if n:
                noms.add(normaliser_nom(n))

    for q in d["quetes"]:
        for ev in q["evenements"]:
            voir([ev["quand"]])
            voir(ev["si"])
            voir(ev["alors"])
    for c in d["cinematiques"]:
        voir(c["etapes"])
    return noms


def numero_drapeau(d, nom, creer=True):
    nom = normaliser_nom(nom)
    tab = d.setdefault("drapeaux", {})
    if nom in tab:
        return tab[nom]
    if not creer:
        return None
    pris = set(tab.values())
    n = PREMIER_DRAPEAU
    while n in pris:
        n -= 1
    if n < 0:
        raise ValueError("Plus de drapeau libre (256 au maximum, partagés avec les personnages).")
    tab[nom] = n
    return n


def nettoyer_drapeaux(d):
    """Retire de la table les drapeaux qui ne servent plus."""
    utilises = drapeaux_utilises(d)
    ids = {ev["id"] for q in d["quetes"] for ev in q["evenements"] if ev["repeter"] == "une_fois"}
    garde = utilises | {f"fait_{i}" for i in ids}
    d["drapeaux"] = {n: v for n, v in d.get("drapeaux", {}).items() if n in garde}


# =================================================================== messages (dialogues du mod)
def toutes_les_etapes(d):
    for q in d["quetes"]:
        for ev in q["evenements"]:
            yield from ev["alors"]
    for c in d["cinematiques"]:
        yield from c["etapes"]


def attribuer_ids_messages(projet, d):
    """Donne un numéro de message à chaque étape « message » qui n'en a pas. -> True si quelque chose a changé"""
    manque = [e for e in toutes_les_etapes(d) if e.get("type") == "message" and not e.get("id_msg")]
    if not manque:
        return False
    pris = createur.ids_pris(projet) | {e["id_msg"] for e in toutes_les_etapes(d) if e.get("id_msg")}
    n = ID_MESSAGE_DEBUT
    for e in manque:
        while n in pris:
            n += 1
        e["id_msg"] = n
        pris.add(n)
    return True


def texte_du_message(etape):
    t = etape.get("texte", "")
    if etape.get("qui"):
        t = "{COLOR:RED}" + etape["qui"].strip() + "{COLOR:DEFAULT}\n" + t
    return t


def messages(d):
    """-> [(id, type, position, octets)] pour la ressource de texte"""
    out = []
    for e in toutes_les_etapes(d):
        if e.get("type") == "message" and e.get("id_msg"):
            out.append((e["id_msg"], 0, 0, T_.encoder_message(createur.mettre_en_page(texte_du_message(e)), e["id_msg"])))
    return out


def apercu_message(etape):
    """-> liste de bulles (texte affiché) ; ErreurTexte si impossible"""
    return createur.apercu(texte_du_message(etape))


# =================================================================== génération du C++
TYPES_ETAPES = ["MESSAGE", "DONNER", "DRAPEAU", "RUBIS", "TELEPORTER", "APPARAITRE_PERSO", "APPARAITRE_ACTEUR",
                "DISPARAITRE_PERSO", "INTERRUPTEUR", "SON", "MUSIQUE", "ATTENDRE", "CINEMATIQUE", "CS_DEBUT", "CS_FIN",
                "CAMERA", "DEPLACER", "TOURNER", "FONDU"]
DECLENCHEURS = ["PARLER", "ENTRER", "COFFRE", "ENNEMI", "SALLE", "OBJET", "CHANT", "DRAPEAU", "INTERRUPTEUR", "CONDITION"]
TYPES_CONDITIONS = ["DRAPEAU", "OBJET", "EQUIPEMENT", "QUETE", "AGE", "RUBIS", "COEURS", "HEURE", "LIEU"]


def _enums():
    def bloc(prefixe, noms):
        return "enum {\n" + "".join(f"    {prefixe}_{n} = {i},\n" for i, n in enumerate(noms)) + "};"
    return "\n".join([bloc("E", TYPES_ETAPES), bloc("D", DECLENCHEURS), bloc("K", TYPES_CONDITIONS)])


def _f(x):
    try:
        return f"{float(x):.2f}f"
    except (TypeError, ValueError):
        return "0.0f"


def _pos(p):
    try:
        return [float(p[0]), float(p[1]), float(p[2])]
    except (TypeError, ValueError, IndexError):
        return [0.0, 0.0, 0.0]


class Generateur:
    def __init__(self, projet, d):
        self.projet, self.d = projet, d
        self.ctx = Contexte(projet)
        self.mod = lieux_communs.Resolveur(projet)   # tes lieux de « Mes lieux » (pas de SCENE_xxx : voir lieux_communs)
        self.avert = []
        self.persos = {p["nom"]: p for p in createur.charger_tous(projet)}
        self.seqs = []             # [(commentaire, [lignes d'étapes])]
        self.indice_cine = {}      # nom de cinématique -> numéro de séquence

    # ---- traductions
    def drapeau(self, nom):
        if not nom:
            self.avert.append("un drapeau n'a pas de nom")
            return 0
        return numero_drapeau(self.d, nom)

    def perso(self, nom, contexte):
        p = self.persos.get(nom)
        if p is None:
            self.avert.append(f"{contexte} : le personnage « {nom} » n'existe pas (onglet Créer un personnage)")
            return -2
        return int(p["numero"])

    def lieu(self, c, contexte):
        if not c:
            self.avert.append(f"{contexte} : aucun lieu choisi")
            return -1
        if lieux_communs.est_mod(c):
            n = self.mod.numero(c, contexte)
            if n is None:
                self.avert.append(f"{contexte} : le lieu « {lieux_communs.analyser(c)[0]} » n'existe plus dans « Mes lieux »")
                return -1
            return n
        return c

    @staticmethod
    def _ligne(type_, i=(0, 0, 0, 0), f=()):
        ff = list(f) + [0.0] * (16 - len(f))
        return "{ E_%s, { %s }, { %s } }," % (type_, ", ".join(str(x) for x in (list(i) + [0] * 4)[:4]),
                                              ", ".join(_f(x) for x in ff))

    def etape(self, e, contexte, cine=False):
        t = e.get("type")
        L = self._ligne
        if t == "message":
            if not e.get("id_msg"):
                self.avert.append(f"{contexte} : message sans numéro")
            return L("MESSAGE", (e.get("id_msg", 0),))
        if t == "donner":
            return L("DONNER", (int(e.get("objet") or 0),))
        if t == "drapeau_mettre":
            return L("DRAPEAU", (self.drapeau(e.get("drapeau")), 1))
        if t == "drapeau_enlever":
            return L("DRAPEAU", (self.drapeau(e.get("drapeau")), 0))
        if t == "rubis":
            return L("RUBIS", (int(e.get("n", 0)),))
        if t == "teleporter":
            if lieux_communs.est_mod(e.get("entree")):   # un départ de Link dans un de tes lieux
                r = self.mod.numero_entree(e.get("entree"), contexte)
                if r is None:
                    self.avert.append(f"{contexte} : le lieu « {lieux_communs.analyser(e.get('entree'))[0]} » n'existe plus")
                    return None
                return L("TELEPORTER", (0, r[0], r[1]))
            return L("TELEPORTER", (int(e.get("entree") or 0),))
        if t == "apparaitre_perso":
            p = _pos(e.get("pos"))
            return L("APPARAITRE_PERSO", (self.perso(e.get("perso"), contexte),), p + [float(e.get("angle", 0))])
        if t == "disparaitre_perso":
            return L("DISPARAITRE_PERSO", (self.perso(e.get("perso"), contexte),))
        if t == "apparaitre_acteur":
            p = _pos(e.get("pos"))
            return L("APPARAITRE_ACTEUR", (e.get("acteur") or "ACTOR_EN_ITEM00", int(e.get("params", 0))), p + [float(e.get("angle", 0))])
        if t == "apparaitre_coffre":
            p = _pos(e.get("pos"))
            gi = int(e.get("objet") or 0)
            grand = bool(e.get("grand"))
            params = ((0 if grand else 5) << 12) | (gi << 5) | (int(e.get("flag", 30)) & 0x1F)
            return L("APPARAITRE_ACTEUR", ("ACTOR_EN_BOX", params), p + [float(e.get("angle", 0))])
        if t == "interrupteur":
            return L("INTERRUPTEUR", (int(e.get("n", 0)), int(e.get("etat", "1"))))
        if t == "son":
            return L("SON", (e.get("son") or "NA_SE_SY_CORRECT_CHIME",))
        if t == "musique":
            return L("MUSIQUE", (int(e.get("musique", 0)),))
        if t == "attendre":
            return L("ATTENDRE", f=(float(e.get("secondes", 1)),))
        if t == "cinematique":
            nom = e.get("cinematique")
            if nom not in self.indice_cine:
                self.avert.append(f"{contexte} : la cinématique « {nom} » n'existe pas")
                return None
            return L("CINEMATIQUE", (self.indice_cine[nom],))
        if t == "camera":
            p1, v1 = _pos(e.get("pos")), _pos(e.get("vise"))
            glisse = bool(e.get("glisse"))
            p2, v2 = (_pos(e.get("pos_fin")), _pos(e.get("vise_fin"))) if glisse else (p1, v1)
            return L("CAMERA", (1 if glisse else 0, 1 if e.get("lisse", True) else 0),
                     p1 + v1 + p2 + v2 + [float(e.get("fov", 60)), float(e.get("duree", 3))])
        if t == "deplacer":
            qui = -1 if e.get("qui") in ("Link", "", None) else self.perso(e.get("qui"), contexte)
            p = _pos(e.get("pos"))
            return L("DEPLACER", (qui, 1 if e.get("attendre", True) else 0), [p[0], p[1], p[2], float(e.get("vitesse", 3))])
        if t == "tourner":
            qui = -1 if e.get("qui") in ("Link", "", None) else self.perso(e.get("qui"), contexte)
            mode = {"link": 0, "point": 1, "angle": 2}.get(e.get("mode"), 0)
            p = _pos(e.get("pos"))
            return L("TOURNER", (qui, mode), [p[0], p[1], p[2], float(e.get("angle", 0))])
        if t == "fondu":
            return L("FONDU", (0 if e.get("sens", "noir") == "noir" else 1,), (float(e.get("duree", 1)),))
        self.avert.append(f"{contexte} : étape inconnue « {t} »")
        return None

    def condition(self, c, contexte):
        t = c.get("type")
        if t in ("drapeau_mis", "drapeau_non"):
            return f"{{ K_DRAPEAU, {self.drapeau(c.get('drapeau'))}, {1 if t == 'drapeau_mis' else 0} }},"
        if t == "objet":
            for nom, genre, arg in OBJETS_POSSEDES:
                if nom == c.get("objet"):
                    if genre == "objet":
                        return f"{{ K_OBJET, {arg}, 0 }},"
                    if genre == "equip":
                        return f"{{ K_EQUIPEMENT, {arg} }},"
                    return f"{{ K_QUETE, {arg}, 0 }},"
            self.avert.append(f"{contexte} : objet « {c.get('objet')} » inconnu")
            return None
        if t == "age":
            return f"{{ K_AGE, {1 if c.get('age') == 'adulte' else 0}, 0 }},"
        if t == "rubis":
            return f"{{ K_RUBIS, {int(c.get('n', 0))}, 0 }},"
        if t == "coeurs":
            return f"{{ K_COEURS, {int(c.get('n', 3))}, 0 }},"
        if t == "heure":
            return f"{{ K_HEURE, {int(c.get('de', 0))}, {int(c.get('a', 0))} }},"
        if t == "lieu":
            return f"{{ K_LIEU, {self.lieu(c.get('lieu'), contexte)}, 0 }},"
        self.avert.append(f"{contexte} : condition inconnue « {t} »")
        return None

    def declencheurs(self, q, contexte):
        """-> liste de (D_xxx, a, b) : un événement peut en produire plusieurs (un par dialogue d'un personnage)"""
        t = q.get("type")
        if t == "parler_perso":
            p = self.persos.get(q.get("perso"))
            if p is None:
                self.avert.append(f"{contexte} : le personnage « {q.get('perso')} » n'existe pas")
                return []
            ids = [x["id"] for x in p["dialogues"] if x.get("id")]
            if not ids:
                self.avert.append(f"{contexte} : « {q.get('perso')} » n'a pas encore de dialogue numéroté "
                                  "(enregistre-le dans l'onglet Créer un personnage)")
            return [("D_PARLER", i, -1) for i in ids]
        if t == "parler_jeu":
            return [("D_PARLER", int(q.get("texte_id", 0)), -1)]
        if t == "entrer":
            return [("D_ENTRER", self.lieu(q.get("lieu"), contexte), -1)]
        if t == "coffre":
            return [("D_COFFRE", self.lieu(q.get("lieu"), contexte), int(q.get("coffre", -1)))]
        if t == "ennemi":
            e = q.get("ennemi", "*")
            return [("D_ENNEMI", -1 if e in ("*", "", None) else e, -1)]
        if t == "salle_videe":
            return [("D_SALLE", self.lieu(q.get("lieu"), contexte), int(q.get("salle", -1)))]
        if t == "objet_recu":
            return [("D_OBJET", int(q.get("objet") or 0), -1)]
        if t == "chant":
            return [("D_CHANT", int(q.get("chant", 0)), -1)]
        if t == "drapeau":
            return [("D_DRAPEAU", self.drapeau(q.get("drapeau")), -1)]
        if t == "interrupteur":
            return [("D_INTERRUPTEUR", self.lieu(q.get("lieu"), contexte), int(q.get("interrupteur", -1)))]
        if t == "conditions":
            return [("D_CONDITION", -1, -1)]
        self.avert.append(f"{contexte} : déclencheur inconnu « {t} »")
        return []

    # ---- tout le fichier
    def generer(self):
        d = self.d
        # les cinématiques d'abord : leurs numéros de séquence sont connus des événements
        for c in d["cinematiques"]:
            self.indice_cine[c["nom"]] = len(self.seqs)
            self.seqs.append((f"cinématique « {c['nom']} »", c, None))
        for q in d["quetes"]:
            for ev in q["evenements"]:
                self.seqs.append((f"{q['nom']} / {ev['nom']}", None, ev))
        blocs, tab_seqs, tab_conds, evts = [], [], [], []
        for n, (nom, cine, ev) in enumerate(self.seqs):
            lignes = []
            if cine is not None:
                ctx_ = f"cinématique « {cine['nom']} »"
                lignes.append(self._ligne("CS_DEBUT"))
                for e in cine["etapes"]:
                    if e.get("type") not in POUR_CINEMATIQUE:
                        self.avert.append(f"{ctx_} : « {e.get('type')} » ne marche pas dans une cinématique")
                        continue
                    ligne = self.etape(e, ctx_, True)
                    if ligne:
                        lignes.append(ligne)
                lignes.append(self._ligne("CS_FIN"))
            else:
                ctx_ = f"événement « {ev['nom']} »"
                for e in ev["alors"]:
                    ligne = self.etape(e, ctx_)
                    if ligne:
                        lignes.append(ligne)
            blocs.append(f"// {n} : {nom}\nstatic const Etape gEtapes_{n}[] = {{\n    " + "\n    ".join(lignes or ["{ E_ATTENDRE, { 0, 0, 0, 0 }, { 0 } },"]) + "\n};")
            tab_seqs.append(f"    {{ {len(lignes)}, gEtapes_{n} }},")
        n_ev = 0
        for q in d["quetes"]:
            for ev in q["evenements"]:
                seq = len(d["cinematiques"]) + n_ev
                n_ev += 1
                ctx_ = f"événement « {ev['nom']} »"
                conds = [self.condition(c, ctx_) for c in ev["si"]]
                conds = [c for c in conds if c]
                if conds:
                    tab_conds.append(f"static const Cond gConds_{seq}[] = {{\n    " + "\n    ".join(conds) + "\n};")
                nom_c = f"gConds_{seq}" if conds else "NULL"
                une_fois = ev["repeter"] == "une_fois"
                drap_fait = numero_drapeau(d, f"fait_{ev['id']}") if une_fois else 0
                for decl, a, b in self.declencheurs(ev["quand"], ctx_):
                    evts.append(f"    {{ {decl}, {a}, {b}, {1 if une_fois else 0}, {drap_fait}, {1 if ev.get('arreter') else 0}, "
                                f"{len(conds)}, {nom_c}, {seq} }},   // {q['nom']} / {ev['nom']}")
        if not evts:
            evts = ["    { -1, -1, -1, 0, 0, 0, 0, NULL, 0 },   // (aucun événement)"]
        tables = "\n\n".join(blocs) + "\n\n" + "\n\n".join(tab_conds) + "\n\n"
        if not self.seqs:
            tables = "static const Etape gEtapes_vide[] = { { E_ATTENDRE, { 0, 0, 0, 0 }, { 0 } } };\n\n"
            tab_seqs = ["    { 0, gEtapes_vide },"]
        tables += "static const Seq gSeqs[] = {\n" + "\n".join(tab_seqs) + "\n};\n\n"
        tables += "static const Evt gEvts[] = {\n" + "\n".join(evts) + "\n};\n"
        tpl = (DOSSIER_CPP / "quetes.cpp.tpl").read_text()
        return tpl.replace("@@ENUMS@@", _enums()).replace("@@LIEUX_MOD@@", self.mod.cpp()).replace("@@TABLES@@", tables)


def generer(projet, d=None):
    """Écrit (ou supprime) projet/scripts/quetes_auto.cpp. -> (liste des fichiers écrits, avertissements)"""
    d = d or charger(projet)
    attribuer_ids_messages(projet, d)
    f = fichier_cpp(projet)
    if not d["quetes"] and not d["cinematiques"]:
        f.unlink(missing_ok=True)
        createur.generer(projet)
        return [], []
    g = Generateur(projet, d)
    texte = g.generer()
    nettoyer_drapeaux(d)
    enregistrer(projet, d)
    f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists() or f.read_text() != texte:
        f.write_text(texte)
    ecrits = [f] + list(createur.generer(projet))   # l'API et la mémoire (drapeaux) dont le fichier a besoin
    return ecrits, g.avert


def a_recompiler(projet):
    return createur.a_recompiler(projet)


# =================================================================== intégration au mod
def appliquer_au_mod(projet, archive, res, avert):
    """Appelée par Projet.construire : ajoute les messages des quêtes dans les textes du mod."""
    d = charger(projet)
    if not d["quetes"] and not d["cinematiques"]:
        return
    try:
        if attribuer_ids_messages(projet, d):
            enregistrer(projet, d)
        ajout = messages(d)
    except T_.ErreurTexte as e:
        avert.append(f"quêtes : message impossible ({e})")
        return
    generer(projet, d)
    for lg in createur.LANGUES:
        nom = f"{lg}_message_data_static"
        chemin = f"text/{nom}/{nom}"
        if chemin not in archive and chemin not in res:
            continue
        base = {m[0]: m for m in T_.lire_ressource(res.get(chemin) or archive.lire(chemin))}
        ordre = list(base)
        for m in ajout:
            if m[0] not in base:
                ordre.append(m[0])
            base[m[0]] = m
        res[chemin] = T_.ecrire_ressource([base[i] for i in ordre])
    n_ev = sum(len(q["evenements"]) for q in d["quetes"])
    avert.append(f"{len(d['quetes'])} quête(s), {n_ev} événement(s), {len(d['cinematiques'])} cinématique(s)"
                 + (" : il faut recompiler (onglet Quêtes et cinématiques, bouton Compiler)" if a_recompiler(projet) else ""))


# =================================================================== journal et aperçu
def journal(d, ctx):
    """Enchaînement des quêtes : -> [(quête, [(événement, [(lien, texte)], [drapeaux demandés], [drapeaux mis])])] et flèches.
    Une flèche va d'un événement qui met un drapeau (ou lance une cinématique) vers ceux qui en ont besoin."""
    noeuds = []
    for qi, q in enumerate(d["quetes"]):
        for ei, ev in enumerate(q["evenements"]):
            demande = {normaliser_nom(c["drapeau"]) for c in ev["si"] if c.get("type") == "drapeau_mis" and c.get("drapeau")}
            if ev["quand"].get("type") == "drapeau" and ev["quand"].get("drapeau"):
                demande.add(normaliser_nom(ev["quand"]["drapeau"]))
            interdit = {normaliser_nom(c["drapeau"]) for c in ev["si"] if c.get("type") == "drapeau_non" and c.get("drapeau")}
            met = {normaliser_nom(a["drapeau"]) for a in ev["alors"] if a.get("type") == "drapeau_mettre" and a.get("drapeau")}
            cines = [a.get("cinematique") for a in ev["alors"] if a.get("type") == "cinematique"]
            noeuds.append({"quete": qi, "num": ei, "evenement": ev, "demande": demande, "interdit": interdit, "met": met,
                           "cines": cines, "quand": resume(QUAND, ev["quand"], ctx)})
    fleches = []
    for i, a in enumerate(noeuds):
        for j, b in enumerate(noeuds):
            if i != j:
                commun = a["met"] & b["demande"]
                if commun:
                    fleches.append((i, j, ", ".join(sorted(commun))))
    return noeuds, fleches


def trajectoire(etapes):
    """Plans de caméra d'une cinématique pour l'aperçu : [{pos, vise, pos_fin, vise_fin, debut, fin, fov}] (en secondes).
    Les autres étapes qui prennent du temps (messages ~3 s, attentes, fondus, marches) décalent le temps suivant."""
    t, plans = 0.0, []
    for e in etapes:
        ty = e.get("type")
        if ty == "camera":
            glisse = bool(e.get("glisse"))
            p1, v1 = _pos(e.get("pos")), _pos(e.get("vise"))
            p2, v2 = (_pos(e.get("pos_fin")), _pos(e.get("vise_fin"))) if glisse else (p1, v1)
            dur = float(e.get("duree", 3))
            plans.append({"pos": p1, "vise": v1, "pos_fin": p2, "vise_fin": v2, "debut": t, "fin": t + dur,
                          "fov": float(e.get("fov", 60)), "etape": e})
            t += dur
        elif ty == "attendre":
            t += float(e.get("secondes", 1))
        elif ty == "fondu":
            t += float(e.get("duree", 1))
        elif ty == "message":
            t += 3.0
    return plans


def point_au_temps(plans, t):
    """Position de la caméra et point visé au temps t (pour la souris de l'aperçu)."""
    for p in plans:
        if p["debut"] <= t <= p["fin"] or p is plans[-1]:
            u = 0.0 if p["fin"] <= p["debut"] else min(1.0, max(0.0, (t - p["debut"]) / (p["fin"] - p["debut"])))
            if p["etape"].get("lisse", True):
                u = u * u * (3 - 2 * u)
            mix = lambda a, b: [a[k] + (b[k] - a[k]) * u for k in range(3)]
            return mix(p["pos"], p["pos_fin"]), mix(p["vise"], p["vise_fin"])
    return None


def archive_et_scene(projet, valeur, ctx=None):
    """-> (archive où lire le lieu, dossier de la scène). `valeur` : SCENE_xxx d'un lieu du jeu, ou « mod:<slug> » (ton lieu)."""
    if lieux_communs.est_mod(valeur):
        from . import lieux
        return lieux.archive_vue(projet), lieux.PREFIXE + lieux_communs.analyser(valeur)[0]
    ctx = ctx or Contexte(projet)
    sc, _ = createur._scenes_sources(ctx.sources)
    return projet.archive, {c: dd for dd, c in sc.items()}.get(valeur)


def triangles_du_lieu(projet, const, ctx=None):
    """Triangles de collision (n, 3, 3) du lieu, pour dessiner la carte vue du dessus. [] si introuvable."""
    import numpy as np
    from . import monde, scenes
    ctx = ctx or Contexte(projet)
    try:
        A, dossier = archive_et_scene(projet, const, ctx)
        salles = scenes.scenes(A).get(dossier)
        if not salles:
            return np.zeros((0, 3, 3))
        nom = monde._nom_collision(A, salles[0])
        if not nom:
            return np.zeros((0, 3, 3))
        return monde.triangles_collision(monde.lire_collision(A.lire(nom)))
    except Exception:
        return np.zeros((0, 3, 3))
