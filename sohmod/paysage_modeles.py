"""Données (sans Blender) des PAYSAGES : modèles de départ d'un lieu et textures du jeu utilisées.

Lu à la fois par SohModder (lieux.py, onglet « Mes lieux ») et DANS Blender (blender_paysage.py) : pas d'autre import.
"""

# clé -> (nom affiché, ambiance conseillée, description courte)
MODELES = {
    "vide": ("Vide (sol plat)", "exterieur", "Un grand sol plat : tu construis tout toi-même."),
    "prairie": ("Prairie vallonnée", "plaine", "Collines douces, chemin de terre, arbres, buissons, rochers, panneau. Prêt à jouer."),
    "lac": ("Lac", "plaine", "Un lac où Link nage, une plage, une petite île et un ponton, des rochers."),
    "foret": ("Forêt", "exterieur", "Sol accidenté, beaucoup d'arbres, une clairière avec des souches."),
    "village": ("Village", "village", "Une place, des chemins, des maisons en blocs, des clôtures, des jarres et des villageois."),
    "montagne": ("Montagne / canyon", "plaine", "Un canyon aux falaises, un sentier qui monte jusqu'à une plateforme en hauteur."),
}

# budget de triangles (dessin) conseillé pour une salle
BUDGET_TRIANGLES = 5000
SEUIL_VERT = 4000       # en dessous : vert ; jusqu'à 6000 : orange ; au-delà : rouge (le jeu ralentit)
SEUIL_ROUGE = 6000

# rôle -> (scène du jeu, fin du nom de la texture). Choisies à la main parmi les textures des scènes extérieures.
TEXTURES = {
    "herbe": ("spot00", "01B398"),        # herbe jaune-vert de la plaine d'Hyrule
    "herbe_foret": ("spot00", "01AB98"),  # herbe tachetée (sous-bois)
    "terre": ("spot00", "018B98"),        # terre battue (chemins)
    "pierre": ("spot00", "017B98"),       # roche brune (falaises)
    "sable": ("spot11", "0104E0"),        # sable du désert
    "eau": ("spot00", "020818"),          # eau turquoise
    "bois": ("spot00", "021818"),         # planches
    "mur": ("spot00", "027D98"),          # crépi blanc
    "toit": ("spot01", "00E550"),         # plaques rouille
    "glace": ("spot16", "01D698"),        # blanc givré
}

# couleur de secours (si la texture du jeu manque) et couleur des figurines d'acteurs
COULEURS = {
    "herbe": (0.35, 0.55, 0.15), "herbe_foret": (0.2, 0.42, 0.12), "terre": (0.45, 0.32, 0.18), "pierre": (0.42, 0.36, 0.3),
    "sable": (0.85, 0.72, 0.45), "eau": (0.1, 0.45, 0.65), "bois": (0.45, 0.32, 0.18), "mur": (0.85, 0.82, 0.75),
    "toit": (0.55, 0.22, 0.12), "glace": (0.8, 0.9, 0.95),
}

# types de sol proposés pour « Peindre le type de sol » : (clé = nom du matériau, nom affiché, aide)
PEINTURE = [
    ("herbe", "Herbe", "sol d'herbe (bruit de pas dans l'herbe)"),
    ("terre", "Terre / chemin", "terre battue"),
    ("sable", "Sable", "sable (bruit de pas dans le sable)"),
    ("pierre", "Pierre / roche", "roche"),
    ("glace", "Glace", "sol glissant"),
    ("lave", "Lave", "fait perdre des cœurs"),
    ("glissant", "Pente non marchable", "Link glisse vers le bas"),
]

# catégories pour « Éparpiller » : clé -> (nom affiché, [(nom d'un preset d'acteur, poids)])
CATEGORIES = {
    "arbres": ("Arbres", [("Arbre", 3), ("Arbre moyen", 3), ("Arbre rond", 2), ("Petit arbre", 2)]),
    "buissons": ("Buissons", [("Buisson", 3), ("Gros buisson", 1)]),
    "rochers": ("Rochers", [("Pierre", 3), ("Gros rocher", 1)]),
    "herbe": ("Touffes d'herbe", [("Herbe", 1)]),
    "mixte": ("Un peu de tout", [("Arbre", 2), ("Arbre moyen", 2), ("Arbre rond", 1), ("Buisson", 3), ("Pierre", 2),
                                 ("Gros rocher", 1), ("Herbe", 3)]),
}
