# 11. Tuto : modifier une scène (placer des coffres, des PNJ, des ennemis)

L'onglet **🗺️ Scènes** permet de changer **qui est où** dans le jeu :
- ajouter un coffre ou des ennemis ;
- déplacer un personnage ;
- vider une salle ;
- changer ce que contient un coffre.

Le bouton **Ouvrir en 3D** permet aussi de déformer la **map** elle-même dans Blender.

## Choisir l'endroit

En haut de l'onglet :
1. **Lieu :** les principaux ont un nom en français (Forêt Kokiri, Temple du Temps…).
2. **Salle :** un lieu est découpé en salles numérotées. La salle 0 est souvent la principale.
3. **Version :** *Enfant — jour*, *Enfant — nuit*, *Adulte — jour*, *Adulte — nuit*. Le jeu place des acteurs différents selon l'âge et l'heure : modifie la version qui t'intéresse.

## La carte

La carte montre la salle **vue du dessus** (plus c'est clair, plus c'est haut). Chaque point est un **acteur** :
- **jaune** : coffres, objets, jarres ;
- **bleu** : personnages ;
- **rouge** : ennemis ;
- **gris** : le reste (sons, effets, déclencheurs invisibles…).

| Action | Effet |
|---|---|
| Clic sur un point | le choisir (il apparaît aussi dans la liste à droite) |
| Glisser un point | le déplacer |
| Molette | zoomer |
| Clic droit + glisser | se déplacer sur la carte |

La petite flèche blanche montre dans quelle direction l'acteur regarde.

## Modifier un acteur

Dans le cadre **Acteur sélectionné** :
- **Quoi :** le type d'acteur. Tape pour chercher (`EN_BOX` = coffre, `EN_KO` = Kokiri, `EN_SW` = Skulltula…).
- **X, Hauteur (Y), Z :** la position. Garde la hauteur des acteurs voisins, sinon il flotte ou s'enfonce.
- **Rotation :** en degrés.
- **Paramètres :** un nombre `0x…` qui choisit la variante, par exemple le contenu d'un coffre ou le type de Kokiri. Astuce : copie les paramètres d'un acteur du même type, ailleurs dans le jeu.

Clique sur **✔ Appliquer**.

Les autres boutons :
- **➕ Dupliquer** copie l'acteur choisi juste à côté : c'est le plus simple pour en ajouter un.
- **🗑️ Supprimer** retire l'acteur choisi.

Quand tu as fini : **💾 Enregistrer la scène dans mon mod**, puis onglet Jouer et **Fabriquer**. Le plus rapide pour vérifier, c'est **🐞 Lancer en debug** dans ce lieu.

## Les détails : contenu des coffres, dialogues des personnages

Sous le formulaire, le cadre **Détails** change selon l'acteur choisi :
- **Coffre :**
  - **Contenu** : l'objet qu'il donne (rubis, quart de cœur, grappin…) ;
  - **Type** : petit ou grand coffre, ou qui apparaît quand la salle est vidée ;
  - **N°** : chaque coffre d'un même lieu doit avoir un numéro différent.

  Clique sur **✔ Appliquer** : les paramètres sont calculés pour toi.
- **Personnage :** la liste de **tout ce qu'il peut dire** dans le jeu. Double-clique sur une réplique, ou clique sur **✏️ Modifier ce dialogue** : l'onglet Textes s'ouvre directement sur ce dialogue. Réécris-le, **Enregistrer dans mon mod**, puis reviens à l'onglet Scènes.

  Un personnage dit des choses différentes selon le moment de l'histoire : la liste contient toutes ses répliques possibles. Les Kokiris partagent la même liste, et c'est leur **Paramètres** qui choisit laquelle chacun dit.

## En 3D avec Blender

**🧊 Ouvrir en 3D (Blender)** ouvre la salle complète :
- **la map** (les décors), que tu peux déformer comme un modèle (voir [le tuto 8](08-modeles-3d.md)) ;
- **les acteurs**, sous forme de repères en 3 flèches avec leur nom.

Ce que tu peux faire dans Blender :
- **Déplacer** un repère (G) ou le **tourner** (R).
- **Shift+D** pour **dupliquer** un repère : un nouvel acteur du même type.
- **X** pour **supprimer** un repère.
- Changer les propriétés `soh_id` (type) et `soh_params` (variante) dans le panneau *Object Properties › Custom Properties*.

**Ctrl+S** envoie tout au mod.

## Bon à savoir

- **Quand tu ajoutes un acteur d'un nouveau type** (des Skulltulas dans la forêt Kokiri, par exemple), SohModder ajoute tout seul son « objet » (modèle et textures) aux objets chargés par la salle. Sans ça, l'acteur n'apparaîtrait pas. Le journal affiche alors `+1 objet(s) chargé(s)`.
- **Attention à la mémoire :** trop d'acteurs ou d'objets différents dans une salle peut faire ramer le jeu ou empêcher certains acteurs d'apparaître.
- **Où mènent les portes et les chemins d'un lieu :** bouton **🚪 Sorties du lieu…** en haut de l'onglet. Tu peux rediriger n'importe quelle sortie vers un autre lieu, ou vers ta propre scène (voir [le tuto 12](12-creer-une-scene.md)).
- **Les points d'arrivée** ne sont pas encore modifiables.
- **↩️ Remettre d'origine** efface tes modifications de cette version de la salle.
