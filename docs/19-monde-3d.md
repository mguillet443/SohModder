# 19. Tuto : modifier un lieu du jeu en 3D (onglet 🌍 Monde 3D)

L'onglet **🌍 Monde 3D** te montre un lieu du jeu **en 3D, avec ses textures**, et tu peux :
- te **promener** dedans avec la souris et le clavier ;
- **déplacer, tourner, dupliquer, supprimer** ce qui s'y trouve (arbres, coffres, personnages, ennemis…) ;
- **ajouter** des éléments pris dans une **bibliothèque** (à droite) : des *acteurs* (qui vivent dans le jeu : un arbre, un coffre, un Kokiri…) et des *décors* (des morceaux de modèles du jeu : une maison, un pont, une statue, un rocher…).

Rien n'est envoyé dans le jeu tant que tu n'as pas cliqué sur **💾 Enregistrer**, puis **▶️ Tester ici**.

## Au programme : la Forêt Kokiri

On va ajouter **3 arbres** et **une maison**, **déplacer un coffre**, puis **tester dans le jeu**.

### 1. Ouvrir le lieu

1. Va dans l'onglet **🌍 Monde 3D**. La **Forêt Kokiri** s'ouvre toute seule (sinon : en haut, dans **Lieu**, tape « Kokiri » et choisis-la).
2. Garde **Salle : 0** et **Version : Enfant — jour**.

### 2. Te promener

| Action | Effet |
|---|---|
| **Clic droit tenu** + bouger la souris | regarder autour de toi |
| **Z Q S D** (ou **W A S D**) | avancer, reculer, aller à gauche / à droite |
| **E** / **C** | monter / descendre |
| **Maj** (tenu) | aller 4 fois plus vite |
| **Molette** | zoomer (avec le clic droit tenu : change la vitesse de la caméra) |
| **Clic molette** + souris | tourner **autour** de ce que tu regardes (Maj en plus : glisser la vue) |
| **F** ou bouton **🎯 Centrer** | la caméra va voir l'objet choisi |

Les petits cubes de couleur sont les **acteurs** : vert = nature, orange = à casser / coffres, jaune = objets, bleu = personnages, rouge = ennemis, gris = le reste. Ils ont un petit « museau » qui montre où ils regardent.

### 3. Ajouter 3 arbres

1. À droite, dans **Bibliothèque**, laisse **🎭 Acteurs** et la catégorie **🌳 Arbres et nature**.
2. Clique sur **Grand arbre**. Un message dit « clique dans la vue pour le poser ».
3. **Clique 3 fois** à 3 endroits du sol dans la vue. Chaque clic pose un arbre (le cube vert).
4. Appuie sur **Échap** pour arrêter de poser.

Pour déplacer un arbre : clique dessus (il s'entoure de jaune) et **glisse-le** sur le sol. Il reste collé au sol tout seul (décoche *Coller au sol en déplaçant* pour le faire flotter). **Alt + glisser** le monte ou le descend. **R + molette** (ou les flèches ← →) le tourne. **Ctrl+D** le duplique, **Suppr** le supprime, **Ctrl+Z** annule la dernière chose.

> Astuce : choisis une **Grille** (10, 20, 50…) en haut de la vue pour que tout tombe sur des positions « rondes ».

### 4. Ajouter une maison

1. Dans la bibliothèque, choisis **🏠 Décors**, catégorie **⭐ Favoris**.
2. Clique sur **Maison au toit vert (Cocorico)**. Dessous, l'**échelle** se règle toute seule (0.08 : les modèles du jeu sont dessinés très grands, le jeu les réduit).
3. Clique dans la vue à l'endroit voulu. La maison apparaît, entourée de jaune.
4. Dans le cadre **✏️ Ce qui est choisi** (en bas à droite), tu peux changer sa **position**, sa **rotation**, son **échelle** (essaie 0.1 pour une maison plus grande).
5. **Solide** (coché) : Link ne peut pas passer à travers. Décoche-le pour un simple décor qu'on traverse.

Les décors ne sont pas des personnages : ils ne bougent pas, ne parlent pas. La **bibliothèque Décors** contient trois listes :
- **⭐ Favoris** : une quarantaine d'éléments triés à la main (maisons, tentes, ponts, torches, blocs, statues, rochers…) ;
- **🏞️ Morceaux de ce lieu** : des morceaux séparés du lieu ouvert (souches, rochers, haies…) ;
- **📦 Tous les objets du jeu** : plus de mille modèles. Les noms sont en anglais : utilise la recherche (« torch », « bridge », « crate »…). Si un modèle est trop grand ou trop petit, change son échelle.

### 5. Déplacer un coffre

1. Dans **🎭 Acteurs**, catégorie **📦 À casser et à ouvrir**, clique **Petit coffre (rubis bleu)** puis clique dans la vue pour le poser. Échap.
2. Clique sur le coffre, **glisse-le** où tu veux.
3. En bas à droite, **Contenu du coffre** te laisse choisir ce qu'il donne (arc, bombes, quart de cœur…).

### 6. Enregistrer et tester

1. Clique sur **💾 Enregistrer**.
2. Clique sur **▶️ Tester ici** : SohModder fabrique ton mod et lance le jeu **directement dans la Forêt Kokiri** (il faut le module de lancement en debug : voir [10. Tester vite](10-debug.md)). Sans lui, le jeu se lance normalement : va dans la Forêt Kokiri avec le menu *Developer Tools > Warp* de SoH.
3. Regarde tes arbres, ta maison, ton coffre. Si tu veux changer quelque chose, ferme le jeu, reviens dans SohModder, modifie, enregistre, reteste.

Pour tout effacer dans un lieu : **🧹 Annuler tout** (remet le lieu d'origine).

## Bon à savoir

- **Les acteurs** (arbres, coffres, PNJ…) sont enregistrés comme dans l'onglet **🗺️ Scènes** : tu peux alterner entre les deux onglets (enregistre avant de changer d'onglet). Les **décors** sont enregistrés dans le dossier du mod, `scenes/<lieu>/<salle>/monde.json`.
- Un acteur ajouté garde son comportement : un arbre se coupe, un coffre s'ouvre, un ennemi attaque. Son réglage (*Réglage (hex)*) change selon l'acteur : copie celui d'un acteur déjà présent dans le jeu pour en avoir un identique.
- Un décor **solide** ajoute ses triangles à la collision du lieu : Link marche dessus. Sur un décor très grand ou très compliqué, évite d'en mettre trop : le jeu a des limites de mémoire pour les collisions.
- Certains lieux (la maison de Link, les maisons de Cocorico, certaines ruelles…) sont faits d'**images de fond** : on peut y déplacer des acteurs, mais pas y ajouter de décors.
- Les modèles qui servent à animer les personnages (squelettes) ne sont pas dans la bibliothèque des décors.
- Les décors ajoutés sont éclairés comme le jeu le fait ; si un morceau paraît trop sombre ou trop clair en jeu, c'est normal : il prend la lumière de la salle.
- Tu peux **annuler** avec **Ctrl+Z** tant que tu ne changes pas de lieu.

## Tes propres lieux (créés dans « Mes lieux »)

Les lieux que tu as créés dans **🌍 Mes lieux** (voir [20. Un monde entier](20-un-monde-entier.md)) sont en tête de la liste des lieux, avec un 🗺️ devant leur nom. Tu les vois en 3D avec leurs textures, et tout marche comme pour un lieu du jeu : déplacer / ajouter / supprimer des acteurs, poser des décors, **▶️ Tester ici** (le jeu démarre dans ton lieu). Un lieu n'a qu'une seule version. Les acteurs sont rangés dans le fichier `export.json` du lieu (que Blender relit à l'ouverture), les décors dans `monde.json`. Si tu refais Ctrl+S dans Blender, change d'onglet puis reviens : la vue se met à jour.

## Problèmes

- **La vue reste noire ou l'onglet affiche une erreur** : ta carte graphique ou ton installation n'a pas OpenGL. Ferme SohModder et relance-le avec `SohModder.sh` (ou `.bat`) : il installe les bibliothèques nécessaires (PyOpenGL).
- **Un décor est invisible dans le jeu** : essaie de le monter un peu, ou de changer d'échelle ; s'il est très petit, il peut être minuscule.
- **« Décor impossible »** : ce modèle utilise des mécanismes d'animation que SohModder ne sait pas copier. Choisis-en un autre.
