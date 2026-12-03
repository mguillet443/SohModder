"""BRIQUES DE DONJON : des morceaux de donjon prêts à poser (porte à clé, interrupteur + porte, torches + coffre...).

Ce module n'a PAS de dépendance (ni Blender, ni Tk) : il est importé par blender_donjon.py (dans Blender), par lieux.py,
scenes.py et onglet_donjons.py. Il ne contient que de la connaissance : quels acteurs, quels paramètres, quels drapeaux.

PARAMÈTRES (tous relus dans les sources de SoH : soh/src/overlays/actors/ovl_<Acteur>/)
  Door_Shutter (porte à barreaux) : params = (type << 6) | drapeau_interrupteur (6 bits), + n° de transition (mis par le jeu).
      type 11 = porte à PETITE CLÉ (ouverture : -1 clé, pose le drapeau pour que ce soit définitif)
      type 5  = porte du BOSS (grosse clé du donjon ; s'ouvre seulement depuis la salle « devant »)
      type 2  = barreaux tant que le drapeau d'interrupteur n'est pas posé ; type 1 = barreaux tant que la salle n'est pas vidée.
      C'est un acteur de TRANSITION (liste des portes de la scène, avec les 2 salles qu'elle relie) : voir lieux.construire.
  En_Box (coffre) : params = (type << 12) | (objet GI << 5) | n° de coffre (5 bits, 0-19 sûrs) ; le drapeau d'interrupteur
      d'un coffre qui apparaît est dans la rotation Z de l'acteur (world.rot.z). Types : 0 grand, 2 grand décoré (grosse clé),
      5 petit, 7 petit « salle vidée », 8 petit qui tombe (interrupteur), 11 grand qui apparaît (interrupteur).
  Obj_Switch : params = type | (sous-type << 4) | (drapeau << 8). type 0 = interrupteur au sol, 3 = cristal ;
      sous-type 0 = reste enfoncé, 2 = actif tant que quelque chose pèse dessus (bloc !).
  Obj_Oshihiki (bloc) : params = taille (0 petit, 1 moyen) | (couleur << 6) | (drapeau << 8) ; drapeau 0x3F = « aucun ».
  Obj_Syokudai (torche) : params = type (0x1000 = à allumer) | (nombre de torches allumées en même temps << 6) | drapeau.
  Obj_Bombiwa (rocher à bombe) : params = drapeau (6 bits), posé quand le rocher casse.
  Obj_Lift (plateforme) : params = taille | (drapeau << 2) | (délai de chute << 8) ; 7 = ne tombe pas, drapeau 0x3F = aucun.
  En_Item00 : 0x11 = petite clé ; params = 0x11 | (drapeau de « ramassé » << 8).
  Item_B_Heart : réceptacle de cœur (params 0).

CLÉS : le jeu compte les petites clés par DONJON : gSaveContext.inventory.dungeonKeys[gSaveContext.mapIndex] ; la grosse clé,
  la carte et la boussole sont des bits de dungeonItems[mapIndex]. mapIndex n'est écrit que par la mini-carte des scènes de
  donjon/extérieur connues : dans un casier de scène de test il garderait l'ancienne valeur (la forêt Kokiri, par exemple,
  = le compteur de clés du Temple du Feu !). SohModder fait donc écrire mapIndex = 17 ou 18 (cases inutilisées) à l'entrée
  d'un lieu à clés (scripts/lieux_auto.cpp, voir lieux.generer_cpp et indice_cles ci-dessous).
"""

DRAPEAU_AUCUN = 0x3F          # « pas de drapeau » pour les acteurs qui le lisent toujours : on ne l'attribue jamais
MAX_SWITCH = 0x3E             # drapeaux d'interrupteur : 1 à 62 (0 réservé, 63 = aucun)
MAX_COFFRE = 19               # drapeaux de coffre : 0 à 19 (20 à 31 ont un rôle spécial dans En_Box)
MAX_COLLECT = 0x3E            # drapeaux d'objet ramassé (0x1F est pris par le cœur de fin)
CASES_CLES = (17, 18)         # mapIndex libres dans le vrai jeu (dungeonKeys a 19 cases)
GI = {"cle": 0x42, "cle_boss": 0x3F, "boussole": 0x40, "carte": 0x41, "rubis_bleu": 0x4D, "quart_coeur": 0x3E}

# --- éléments : nom -> description
#   fn      : ce que l'élément FAIT dans l'énigme (sert aux vérifications)
#   acteur  : nom de l'acteur du jeu (ACTOR_xxx sans le préfixe) ; kind "porte" = acteur de transition
#   params  : fonction (attributions) -> paramètres ; rz : idem pour la rotation Z (drapeau des coffres qui apparaissent)
#   objets  : objets (OBJECT_xxx sans préfixe) que la salle doit charger en plus de ceux de l'acteur
#   genre   : forme de la figurine dans Blender ; couleur : (r, v, b) de la figurine/ligne
ELEMENTS = {
    "porte_cle": dict(nom="Porte à petite clé", fn="porte_cle", kind="porte", acteur="DOOR_SHUTTER", besoin=("sw",),
                      params=lambda a: (0xB << 6) | a["sw"], couleur=(1.0, 0.8, 0.1)),
    "porte_boss": dict(nom="Porte du boss", fn="porte_boss", kind="porte", acteur="DOOR_SHUTTER", besoin=("sw",),
                       params=lambda a: (5 << 6) | a["sw"], objets=["BDOOR"], couleur=(0.8, 0.1, 0.1)),
    "porte_sw": dict(nom="Porte à barreaux (s'ouvre avec le drapeau)", fn="porte_sw", kind="porte", acteur="DOOR_SHUTTER",
                     besoin=("sw",), params=lambda a: (2 << 6) | a["sw"], couleur=(0.3, 0.6, 1.0)),
    "porte_vide": dict(nom="Porte à barreaux (s'ouvre quand la salle est vidée)", fn="porte_vide", kind="porte",
                       acteur="DOOR_SHUTTER", besoin=(), params=lambda a: (1 << 6), couleur=(0.9, 0.4, 0.2)),
    "inter_sol": dict(nom="Interrupteur au sol", fn="declencheur", acteur="OBJ_SWITCH", besoin=("sw",), genre="interrupteur",
                      params=lambda a: a["sw"] << 8, couleur=(0.3, 0.6, 1.0)),
    "inter_poids": dict(nom="Interrupteur à poids (pour un bloc)", fn="declencheur", acteur="OBJ_SWITCH", besoin=("sw",),
                        genre="interrupteur", params=lambda a: (2 << 4) | (a["sw"] << 8), couleur=(0.3, 0.6, 1.0)),
    "cristal": dict(nom="Cristal à frapper", fn="declencheur", acteur="OBJ_SWITCH", besoin=("sw",), genre="cristal",
                    params=lambda a: 3 | (a["sw"] << 8), couleur=(0.4, 0.8, 1.0)),
    "bloc": dict(nom="Bloc à pousser", fn="bloc", acteur="OBJ_OSHIHIKI", besoin=(), genre="bloc",
                 params=lambda a: (DRAPEAU_AUCUN << 8) | 1, couleur=(0.6, 0.5, 0.4)),
    "torche": dict(nom="Torche à allumer", fn="declencheur", acteur="OBJ_SYOKUDAI", besoin=("sw",), genre="torche",
                   params=lambda a: 0x1000 | (a.get("n", 3) << 6) | a["sw"], couleur=(1.0, 0.5, 0.1)),
    "rocher": dict(nom="Rocher à faire sauter", fn="declencheur", acteur="OBJ_BOMBIWA", besoin=("sw",), genre="rocher",
                   params=lambda a: a["sw"], couleur=(0.6, 0.6, 0.6)),
    "ennemi": dict(nom="Ennemi (Mojo Baba)", fn="ennemi", acteur="EN_DEKUBABA", besoin=(), genre="generique",
                   params=lambda a: 0, couleur=(0.8, 0.2, 0.2)),
    "coffre_cle": dict(nom="Coffre : petite clé", fn="coffre_cle", acteur="EN_BOX", besoin=("coffre",), genre="coffre",
                       params=lambda a: (5 << 12) | (GI["cle"] << 5) | a["coffre"], couleur=(1.0, 0.8, 0.1)),
    "cle_posee": dict(nom="Petite clé posée au sol", fn="cle_posee", acteur="EN_ITEM00", besoin=("collect",), genre="generique",
                      params=lambda a: 0x11 | (a["collect"] << 8), couleur=(1.0, 0.8, 0.1)),
    "coffre_boss": dict(nom="Coffre : grosse clé", fn="coffre_boss", acteur="EN_BOX", besoin=("coffre",), genre="coffre",
                        params=lambda a: (2 << 12) | (GI["cle_boss"] << 5) | a["coffre"], couleur=(0.8, 0.1, 0.1)),
    "coffre_carte": dict(nom="Coffre : carte du donjon", fn="coffre", acteur="EN_BOX", besoin=("coffre",), genre="coffre",
                         params=lambda a: (0 << 12) | (GI["carte"] << 5) | a["coffre"], couleur=(0.4, 0.8, 0.4)),
    "coffre_boussole": dict(nom="Coffre : boussole", fn="coffre", acteur="EN_BOX", besoin=("coffre",), genre="coffre",
                            params=lambda a: (0 << 12) | (GI["boussole"] << 5) | a["coffre"], couleur=(0.4, 0.8, 0.4)),
    "coffre_apparait": dict(nom="Coffre qui apparaît (drapeau)", fn="coffre_sw", acteur="EN_BOX", besoin=("sw", "coffre"),
                            genre="coffre", params=lambda a: (11 << 12) | (GI["rubis_bleu"] << 5) | a["coffre"],
                            rz=lambda a: a["sw"], couleur=(0.9, 0.5, 0.9)),
    "coffre_vide": dict(nom="Coffre qui apparaît (salle vidée)", fn="coffre", acteur="EN_BOX", besoin=("coffre",),
                        genre="coffre", params=lambda a: (7 << 12) | (GI["rubis_bleu"] << 5) | a["coffre"],
                        couleur=(0.9, 0.5, 0.9)),
    "plateforme": dict(nom="Plateforme", fn="decor", acteur="OBJ_LIFT", besoin=(), genre="bloc",
                       params=lambda a: (7 << 8) | (DRAPEAU_AUCUN << 2), couleur=(0.6, 0.6, 0.7)),
    "coeur": dict(nom="Réceptacle de cœur (fin du donjon)", fn="fin", acteur="ITEM_B_HEART", besoin=(), genre="generique",
                  params=lambda a: 0, couleur=(1.0, 0.2, 0.4)),
    "echelle": dict(nom="Échelle", fn="decor", kind="echelle", acteur=None, besoin=(), couleur=(0.55, 0.35, 0.15)),
}

# --- briques : clé -> (nom, aide, [(élément, décalage x, décalage y en mètres)], salle_derriere ?)
#   Les éléments d'une brique se partagent les MÊMES numéros de drapeaux (c'est ce qui les relie).
BRIQUES = {
    "porte_cle": ("Porte verrouillée (petite clé)", "Une porte à petite clé dans le passage entre deux salles. La flèche pointe vers la salle où tu te tiens.",
                  [("porte_cle", 0, 0)]),
    "coffre_cle": ("Coffre à petite clé", "Un petit coffre qui contient une petite clé du donjon.", [("coffre_cle", 0, 0)]),
    "cle_posee": ("Petite clé posée au sol", "Une petite clé à ramasser, sans coffre.", [("cle_posee", 0, 0)]),
    "porte_boss": ("Porte du boss (grosse clé)", "La porte du boss : il faut la grosse clé. Elle s'ouvre depuis la salle où pointe la flèche.",
                   [("porte_boss", 0, 0)]),
    "coffre_boss": ("Coffre de la grosse clé", "Le grand coffre décoré qui contient la grosse clé.", [("coffre_boss", 0, 0)]),
    "carte_boussole": ("Carte et boussole", "Deux coffres : la carte et la boussole du donjon.",
                       [("coffre_carte", 0, 0), ("coffre_boussole", 2, 0)]),
    "inter_porte": ("Interrupteur + porte", "Un interrupteur au sol ouvre une porte à barreaux (même numéro de drapeau).",
                    [("inter_sol", 0, 0), ("porte_sw", 4, 3)]),
    "bloc_inter_porte": ("Bloc + interrupteur + porte", "Pousse le bloc sur l'interrupteur pour ouvrir la porte.",
                         [("bloc", 0, 0), ("inter_poids", 3, 0), ("porte_sw", 6, 3)]),
    "cristal_porte": ("Cristal + porte", "Frappe le cristal pour ouvrir la porte à barreaux.",
                      [("cristal", 0, 0), ("porte_sw", 4, 3)]),
    "torches_coffre": ("Torches + coffre qui apparaît", "Allume les 3 torches en même temps (bâton Mojo, flèche de feu...) : un coffre apparaît.",
                       [("torche", 0, 0), ("torche", 2, 0), ("torche", 4, 0), ("coffre_apparait", 2, 3)]),
    "inter_coffre": ("Interrupteur + coffre qui apparaît", "Appuie sur l'interrupteur : un coffre apparaît.",
                     [("inter_sol", 0, 0), ("coffre_apparait", 3, 0)]),
    "rocher_porte": ("Rocher à bombe + porte", "Fais sauter le rocher (bombe) : la porte à barreaux s'ouvre.",
                     [("rocher", 0, 0), ("porte_sw", 4, 3)]),
    "salle_videe": ("Salle à vider + porte", "Bats les 2 ennemis de la salle : la porte à barreaux s'ouvre. (La flèche = la salle à vider.)",
                    [("ennemi", 0, 0), ("ennemi", 2, 1), ("porte_vide", 4, 3)]),
    "coffre_salle_videe": ("Salle à vider + coffre", "Bats les 2 ennemis : un coffre apparaît.",
                           [("ennemi", 0, 0), ("ennemi", 2, 1), ("coffre_vide", 4, 3)]),
    "bloc": ("Bloc à pousser", "Un bloc seul (décor ou passage).", [("bloc", 0, 0)]),
    "plateforme": ("Plateforme", "Un bloc de pierre posé en l'air pour sauter dessus.", [("plateforme", 0, 0)]),
    "echelle": ("Échelle", "Une échelle de 3 m que Link peut grimper.", [("echelle", 0, 0)]),
    "fin": ("Fin du donjon : cœur", "Le réceptacle de cœur de fin de donjon (un seul par lieu). Ajoute aussi une « Zone de sortie ».",
            [("coeur", 0, 0)]),
}


# ================================================================================ attribution des numéros
def libre(utilises, premier, dernier):
    """plus petit numéro libre dans [premier, dernier] ; None s'il n'y en a plus"""
    for n in range(premier, dernier + 1):
        if n not in utilises:
            return n
    return None


def attribuer(brique, deja):
    """-> attributions {"sw": n, "coffre": n, "collect": n} pour UNE brique, sans collision avec `deja`
    (deja = {"sw": {...}, "coffre": {...}, "collect": {...}}) ; lève ValueError s'il n'y a plus de numéro."""
    besoins = set()
    for cle, _x, _y in BRIQUES[brique][2]:
        besoins.update(ELEMENTS[cle]["besoin"])
    bornes = {"sw": (1, MAX_SWITCH, "interrupteurs"), "coffre": (0, MAX_COFFRE, "coffres"), "collect": (1, MAX_COLLECT, "objets ramassés")}
    out = {}
    for b in sorted(besoins):
        lo, hi, nom = bornes[b]
        n = libre(deja.get(b, set()), lo, hi)
        if n is None:
            raise ValueError(f"plus de numéro libre pour les {nom} dans ce lieu (maximum {hi - lo + 1})")
        out[b] = n
    return out


def params_element(cle, attr):
    e = ELEMENTS[cle]
    return int(e["params"](attr)) if e.get("params") else 0


def rz_element(cle, attr):
    e = ELEMENTS[cle]
    return int(e["rz"](attr)) if e.get("rz") else 0


def nom_element(cle, attr):
    """nom lisible d'un élément posé : « Interrupteur au sol (drapeau 3) »"""
    e = ELEMENTS[cle]
    if "sw" in e["besoin"]:
        return f"{e['nom'].split(' (')[0]} {attr['sw']}"
    if "coffre" in e["besoin"]:
        return f"{e['nom']} (n°{attr['coffre']})"
    return e["nom"]


# ================================================================================ lien avec le reste de SohModder
def noms_acteurs():
    """noms d'acteurs dont Blender a besoin (pour que lieux.preparer_blender donne leurs numéros)"""
    return sorted({e["acteur"] for e in ELEMENTS.values() if e.get("acteur")})


def objets_supplementaires(acteur_nom, params):
    """objets que la salle doit charger pour cet acteur (en plus de l'objet de l'acteur) : OBJ_SWITCH et OBJ_OSHIHIKI
    dessinent avec gameplay_dangeon_keep, que les scènes « extérieur » n'ont pas comme clé de scène."""
    if acteur_nom in ("OBJ_SWITCH", "OBJ_OSHIHIKI"):
        return ["GAMEPLAY_DANGEON_KEEP"]
    return []


def indice_cles(lieux_avec_cles):
    """{slug: mapIndex} : les lieux à clés se partagent les cases 17 et 18 (deux donjons de mod au maximum sans mélange)"""
    return {sl: CASES_CLES[i % len(CASES_CLES)] for i, sl in enumerate(sorted(lieux_avec_cles))}


def lieu_a_des_cles(briques):
    return any(b.get("fn") in ("porte_cle", "porte_boss", "coffre_cle", "cle_posee", "coffre_boss") for b in briques or [])


# ================================================================================ vues et vérifications
def enigmes(briques, noms_salles=None):
    """[(texte, brique_id)] : « Interrupteur 3  ->  Porte à barreaux 3 (Salle 2) »"""
    ns = noms_salles or []

    def salle(i):
        return ns[i] if isinstance(i, int) and 0 <= i < len(ns) else (f"salle {i + 1}" if isinstance(i, int) else "?")

    out = []
    par_sw = {}
    for b in briques:
        if b.get("sw") is not None and b["fn"] in ("declencheur", "porte_sw", "coffre_sw", "porte_cle", "porte_boss"):
            par_sw.setdefault(b["sw"], []).append(b)
    for sw in sorted(par_sw):
        decl = [b for b in par_sw[sw] if b["fn"] == "declencheur"]
        recv = [b for b in par_sw[sw] if b["fn"] in ("porte_sw", "coffre_sw")]
        gd = {}
        for d in decl:
            gd.setdefault((d["nom"], d.get("salle")), []).append(d)
        for (nom, s_), L in gd.items():
            d = L[0]
            quoi = f"{nom} (x{len(L)})" if len(L) > 1 else nom
            for r in recv:
                out.append((f"{quoi} ({salle(s_)})  ->  {r['nom']} ({salle(r.get('salle'))})   [drapeau {sw}]", d["id"]))
            if not recv:
                out.append((f"{quoi} ({salle(s_)})  ->  RIEN   [drapeau {sw}]", d["id"]))
        if not decl:
            for r in recv:
                out.append((f"RIEN  ->  {r['nom']} ({salle(r.get('salle'))})   [drapeau {sw}]", r["id"]))
    for b in briques:
        if b["fn"] == "porte_cle":
            out.append((f"Une petite clé  ->  {b['nom']} ({salle(b.get('salle'))})", b["id"]))
        elif b["fn"] == "porte_boss":
            out.append((f"La grosse clé  ->  {b['nom']} ({salle(b.get('salle'))})", b["id"]))
        elif b["fn"] == "porte_vide":
            out.append((f"Vider la salle  ->  {b['nom']} ({salle(b.get('salle'))})", b["id"]))
        elif b["fn"] == "coffre_cle":
            out.append((f"{b['nom']} ({salle(b.get('salle'))}) donne 1 petite clé", b["id"]))
        elif b["fn"] == "cle_posee":
            out.append((f"{b['nom']} ({salle(b.get('salle'))}) donne 1 petite clé", b["id"]))
        elif b["fn"] == "coffre_boss":
            out.append((f"{b['nom']} ({salle(b.get('salle'))}) donne la grosse clé", b["id"]))
    return out


def verifier(briques, nb_salles=1, depart=0, sorties_salles=()):
    """-> liste de (gravité, texte) : gravité « erreur » ou « avert ». Pur calcul sur la liste des briques exportées."""
    res = []
    B = list(briques or [])
    portes_cle = [b for b in B if b["fn"] == "porte_cle"]
    portes_boss = [b for b in B if b["fn"] == "porte_boss"]
    cles = [b for b in B if b["fn"] in ("coffre_cle", "cle_posee")]
    cles_boss = [b for b in B if b["fn"] == "coffre_boss"]
    # 1) comptes
    if len(cles) < len(portes_cle):
        res.append(("erreur", f"{len(portes_cle)} porte(s) à petite clé mais seulement {len(cles)} petite(s) clé(s) dans le lieu : "
                              f"il faut au moins {len(portes_cle) - len(cles)} coffre(s) ou clé(s) de plus."))
    elif len(cles) > len(portes_cle):
        res.append(("avert", f"{len(cles)} petites clés pour {len(portes_cle)} porte(s) : {len(cles) - len(portes_cle)} clé(s) ne serviront à rien."))
    if portes_boss and not cles_boss:
        res.append(("erreur", "il y a une porte du boss mais aucun coffre de grosse clé : personne ne pourra l'ouvrir."))
    if cles_boss and not portes_boss:
        res.append(("avert", "il y a un coffre de grosse clé mais pas de porte du boss."))
    if len(cles_boss) > 1:
        res.append(("avert", "plusieurs coffres de grosse clé : une seule suffit."))
    if len([b for b in B if b["fn"] == "fin"]) > 1:
        res.append(("avert", "plusieurs réceptacles de cœur : le jeu n'en donne qu'un par scène."))
    # 2) interrupteurs sans effet / effets sans interrupteur
    sw_decl = {b["sw"] for b in B if b["fn"] == "declencheur" and b.get("sw") is not None}
    sw_recv = {b["sw"] for b in B if b["fn"] in ("porte_sw", "coffre_sw") and b.get("sw") is not None}
    for sw in sorted(sw_decl - sw_recv):
        noms = ", ".join(b["nom"] for b in B if b.get("sw") == sw)
        res.append(("avert", f"drapeau {sw} : {noms} ne commande rien."))
    for sw in sorted(sw_recv - sw_decl):
        noms = ", ".join(b["nom"] for b in B if b.get("sw") == sw)
        res.append(("erreur", f"drapeau {sw} : {noms} ne s'ouvrira jamais (aucun interrupteur, cristal, torche ou rocher avec ce numéro)."))
    # 3) collisions de numéros
    for champ, nom in (("sw", "drapeau d'interrupteur"), ("coffre", "numéro de coffre"), ("collect", "numéro d'objet ramassé")):
        compte = {}
        for b in B:
            n = b.get(champ)
            if n is not None and not (champ == "sw" and b["fn"] in ("declencheur", "porte_sw", "coffre_sw", "porte_cle", "porte_boss")):
                compte.setdefault(n, set()).add(b["id"])
        for n, ids in compte.items():
            if len(ids) > 1:
                res.append(("erreur", f"le même {nom} n°{n} sert à {len(ids)} briques différentes : un seul des deux marchera."))
    sw_porte = {}
    for b in B:
        if b["fn"] in ("porte_cle", "porte_boss") and b.get("sw") is not None:
            sw_porte.setdefault(b["sw"], set()).add(b["id"])
    for sw, ids in sw_porte.items():
        if len(ids) > 1:
            res.append(("erreur", f"deux portes verrouillées utilisent le drapeau {sw} : ouvrir l'une ouvre l'autre."))
    # 4) accessibilité : on « joue » le donjon dans sa tête, de l'entrée jusqu'à ce qu'on ne puisse plus avancer
    portes = [b for b in B if b["fn"].startswith("porte_") and b.get("salle_b") is not None and b.get("salle") is not None]
    if portes and nb_salles > 1:
        atteintes = {depart}
        ouvertes = set()
        nb_cles = 0
        grosse = False
        compte_cles = set()
        progres = True
        while progres:
            progres = False
            for b in B:
                if b.get("salle") in atteintes and b["id"] not in compte_cles:
                    if b["fn"] in ("coffre_cle", "cle_posee"):
                        nb_cles += 1
                        compte_cles.add(b["id"])
                        progres = True
                    elif b["fn"] == "coffre_boss":
                        grosse = True
                        compte_cles.add(b["id"])
                        progres = True
            sw_ok = {b["sw"] for b in B if b["fn"] == "declencheur" and b.get("salle") in atteintes and b.get("sw") is not None}
            for b in portes:
                if b["id"] in ouvertes:
                    continue
                a, c = b["salle"], b["salle_b"]
                if a not in atteintes and c not in atteintes:
                    continue
                ok = False
                if b["fn"] == "porte_cle" and nb_cles > 0:
                    nb_cles -= 1
                    ok = True
                elif b["fn"] == "porte_boss" and grosse:
                    ok = True
                elif b["fn"] == "porte_sw" and b.get("sw") in sw_ok:
                    ok = True
                elif b["fn"] == "porte_vide":
                    ok = True
                if ok:
                    ouvertes.add(b["id"])
                    atteintes.update((a, c))
                    progres = True
        for b in portes:
            if b["id"] not in ouvertes and (b["salle"] in atteintes or b["salle_b"] in atteintes):
                if b["fn"] == "porte_cle":
                    res.append(("erreur", f"« {b['nom']} » : aucune petite clé accessible avant elle (la clé est derrière une autre porte, ou il n'y en a pas assez)."))
                elif b["fn"] == "porte_boss":
                    res.append(("erreur", f"« {b['nom']} » : la grosse clé n'est pas accessible avant la porte du boss."))
                else:
                    res.append(("erreur", f"« {b['nom']} » : ce qui l'ouvre n'est pas accessible avant elle."))
        for r in range(nb_salles):
            if r not in atteintes and any(r in (b.get("salle"), b.get("salle_b")) for b in portes):
                res.append(("avert", f"la salle {r + 1} n'est pas atteignable depuis l'entrée avec les clés et interrupteurs du donjon."))
    if B and not res:
        res.append(("ok", "tout est cohérent : clés, portes et interrupteurs se répondent."))
    return res
