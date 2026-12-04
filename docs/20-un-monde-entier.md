# 20. Tuto : construire un monde entier (onglet 🗺️ Mes lieux)

Jusqu'ici, « Créer une scène » te donnait 8 emplacements d'une seule salle. Avec **🗺️ Mes lieux**, tu fabriques **autant de lieux que tu veux**, chacun avec **plusieurs salles**, des **sols spéciaux** (eau, lave, échelle, glace…), et tu les **relies** entre eux (et au jeu d'origine).

Au programme : un **village**, une **forêt** et un **donjon de 3 salles**, reliés. Il te faut **Blender** et les **sources de SoH** (pour que SohModder connaisse les acteurs). Compte 30 minutes.

## Comment ça marche (en deux mots)

- Un **lieu** = un décor fait dans Blender. Chaque **collection** Blender = une **salle** du lieu (« Salle 1 », « Salle 2 »…).
- Les **flèches** du graphe = les **sorties** (un bloc invisible dans Blender : Link entre dedans, il part ailleurs).
- Le jeu n'a de place que pour 8 « casiers » de scènes. SohModder range donc tes lieux dans ces casiers **à la demande** (un petit programme C++ généré, `scripts/lieux_auto.cpp`, fait l'aiguillage). Tu peux avoir 3 ou 50 lieux : ça marche pareil.
- **Une seule limite** : deux lieux dans le même casier partagent leurs coffres ouverts, interrupteurs, etc. Avec 8 lieux ou moins, chacun a le sien.

## 1. Créer le village

1. Onglet **🗺️ Mes lieux** → **➕ Nouveau** → tape « Village ».
2. À droite, choisis l'**ambiance** (« Village (dehors) » : lumière et ciel), la **musique** et l'**heure** si tu veux.
3. Clique sur **🧊 Ouvrir dans Blender**. Tu y trouves un sol, une collection **Salle 1** et une flèche **Entrée 1** (là où Link apparaît, la flèche = son regard).
4. Panneau de droite (touche **N**), onglet **SohModder** : ajoute des formes (**Sol, Mur, Bloc, Escalier**) au curseur 3D. Place le curseur avec un clic gauche.

## 2. Choisir les types de sol : le nom du matériau !

Le **nom du matériau** (ou la propriété `soh_collision` de l'objet) dit comment le sol se comporte. Le bouton **Appliquer le type de sol** met le bon matériau sur les objets sélectionnés.

| Nom du matériau | Dans le jeu |
|---|---|
| `sol` (ou autre nom) | sol normal |
| `herbe`, `sable`, `pierre` | sol normal, avec le bruit de pas qui va bien |
| `eau` | **vraie eau** : Link nage. Fais un bloc plat et mets-lui un fond solide en dessous |
| `lave` | fait perdre un cœur environ toutes les secondes (la tunique Goron protège) |
| `vide` | **chute** : Link tombé dessus réapparaît au dernier endroit sûr |
| `echelle`, `echelle_haut` | mur sur lequel Link grimpe comme à une échelle (le haut en `echelle_haut`) |
| `escalade` | mur de lianes : Link grimpe |
| `glace` | sol glissant |
| `glissant` (ou `non_marchable`) | pente où Link glisse |
| `invisible` | mur ou sol solide qu'on ne voit pas (barrière) ; pareil pour tout objet rangé dans une collection nommée **Collision** |
| `sans_collision` | se voit mais Link passe à travers (feuillage…) |

Pour le village : fais un étang (bloc plat `eau` avec un fond `pierre` dessous), un mur `echelle`, et une barrière `invisible` autour de la zone.

## 3. Les sorties

1. Dans le panneau SohModder : **Zone de sortie** → choisis la destination (un autre lieu **ou** un endroit du jeu comme « Forêt Kokiri »).
2. Un bloc fil de fer « Sortie 1 → … » apparaît : place-le et agrandis-le là où Link doit marcher pour partir (une porte, le bord de la carte).
3. **Ctrl+S** : tout est exporté. Reviens dans SohModder, clique sur ton lieu : la liste montre « 1 salle(s) ».

## 4. La forêt

Recommence avec **➕ Nouveau → « Forêt »** (ambiance « Forêt »). Ajoute une zone de sortie qui mène au **Village**. Une 2e entrée (bouton **Entrée** dans Blender) permet d'arriver à un autre endroit : dans le graphe, clique sur la flèche et choisis **quelle entrée** (« Entrée 2 »).

## 5. Le donjon de 3 salles

1. **➕ Nouveau → « Donjon »** (ambiance « Maison (dedans) »).
2. Dans Blender : **Nouvelle salle** (deux fois) → tu as « Salle 1, Salle 2, Salle 3 ». Fais un sol dans chacune (glisse tes objets dans la bonne collection : c'est elle qui décide de la salle).
3. Entre deux salles voisines, clique sur **Passage entre salles** (choisis De / Vers) : une flèche apparaît. **Pose-la au sol, au milieu de l'ouverture**, et tourne-la pour qu'elle **pointe vers la salle B**. L'ouverture ne doit pas dépasser **4 mètres de large** (c'est la taille du plan invisible qui change de salle).
4. Mets une **Entrée** dans la Salle 3 si tu veux arriver directement au fond.
5. Ajoute une sortie vers le village dans la Salle 1. **Ctrl+S.**

## 6. Voir et relier : le graphe

Dans le bas de l'onglet, chaque lieu est une **boîte** et chaque sortie une **flèche** (les lieux du jeu d'origine reliés apparaissent en bleu). **Clique sur une flèche** : une liste te permet de changer sa destination, sans retourner dans Blender. **Glisse les boîtes** pour les ranger.

Pour qu'une **porte du jeu** (par exemple la sortie de la Forêt Kokiri) mène à ton village : **🚪 Relier une porte du jeu…**, choisis la zone et le numéro de sortie (0 = la première de la liste, essaie).

## 7. Importer un niveau tout fait (FBX / OBJ / GLB)

**📥 Importer un niveau…** : Blender importe le fichier. Chaque **collection** du fichier (ou chaque groupe d'objets) devient une **salle**. Ensuite :
1. Renomme les **matériaux** (herbe, eau, lave, vide…) comme dans le tableau plus haut.
2. Vérifie l'**entrée** (flèche) et ajoute des **sorties**.
3. **Ctrl+S**.

Les grosses images sont **réduites toutes seules** (64×64 maximum dans le jeu), et une salle de plus de 1800 triangles est **découpée automatiquement** en plusieurs morceaux de dessin. Au-delà de **6000 triangles** dans une salle, SohModder te prévient : coupe-la en salles reliées par des passages (vise moins de 4000).

## 8. Tester

**🎮 Tester ce lieu** : fabrique le mod et lance le jeu directement dans ce lieu. La première fois (et à chaque fois qu'on ajoute un lieu ou une sortie), il faut **recompiler SoH** : onglet **📜 Scripts**, bouton « Compiler » (1 à 3 minutes). Après, changer la forme du décor ne demande plus de recompiler.

## 8bis. Paysages, lacs et modèles de départ

Plus besoin de partir d'un sol plat : au moment de **➕ Nouveau**, choisis un **modèle de départ**. Chacun est jouable tel quel (sol continu, pentes douces, bords fermés par des falaises, Link qui apparaît sur le sol, arbres et décor déjà posés) :

| Modèle | Ce que tu obtiens |
|---|---|
| Vide (sol plat) | un grand sol plat, comme avant |
| Prairie vallonnée | collines douces, chemin de terre, arbres, buissons, rochers, panneau |
| Lac | un vrai lac où Link nage (2,2 m d'eau), une plage, une petite île, un ponton, des rochers |
| Forêt | sol accidenté, une quarantaine d'arbres, une clairière avec des souches et un feu |
| Village | une place avec un puits, des chemins, 5 maisons en blocs, des clôtures, des jarres, des villageois |
| Montagne / canyon | un canyon aux hautes falaises, un sentier qui monte jusqu'à une plateforme |

Les textures (herbe, terre, roche, sable, eau...) sont **prises dans le jeu** et choisies toutes seules ; le nom de chaque matériau (`herbe`, `sable`, `pierre`, `eau`) règle le bruit des pas et l'eau. Les arbres, buissons, rochers, villageois sont des **petites figurines** : seul leur emplacement part dans le jeu.

Dans Blender, le panneau **SohModder — Lieu** a une section **Paysage**. En haut, le **nombre de triangles** de chaque salle : ✔ vert (moins de 4000), orange (jusqu'à 6000), rouge (trop : coupe en salles). En dessous, **trois blocs** pour choisir OÙ et QUELLE FORME, sans toucher au curseur 3D :

- **Tracés : dessine une ligne** : choisis *Rivière*, *Chemin* ou *Ligne de falaises* dans le menu, règle la largeur (ou la hauteur), puis gros bouton **Dessiner le tracé**. La vue passe en **vue de dessus** et un message s'affiche en haut de la vue. Dessine avec la souris (**clic gauche maintenu**, comme un crayon, autant de traits que tu veux). **Entrée** = générer, **Échap** = tout annuler, **Ctrl+Z** = effacer le dernier trait. La vue revient comme avant.
- **Zones : dessine un contour** : choisis *Lac*, *Montagne / plateau*, *Forêt*, *Type de sol* ou *Aplanir*, puis **Dessiner la zone**. Dessine une forme fermée d'un seul trait (elle se ferme toute seule). Le lac **suit ta forme** (rive en pente douce, au moins 1,5 m d'eau au centre ; une zone trop étroite est élargie pour qu'on puisse nager) ; la montagne monte depuis le bord de la zone jusqu'à un sommet ou un plateau (pentes praticables, la hauteur est limitée si ta zone est trop petite) ; la forêt plante des arbres (ou buissons, rochers) **seulement dans** la zone ; *Type de sol* peint herbe, sable, pierre, glace, lave... ; *Aplanir* met la zone à plat (une place de village).
- **Placer au clic : un clic = un élément** : choisis *Lac rond, Colline, Falaise, Rocher, Arbre, Buisson, Coffre, Panneau, Villageois* ou *Départ de Link*, puis **Cliquer pour placer** : chaque **clic gauche** sur le terrain pose l'élément à cet endroit, posé au sol. **Ctrl + molette** ou **[ ]** = taille, **R** = tourner, **Ctrl+Z** = annuler le dernier, **Entrée** ou **Échap** = fin.

Chaque génération est **annulable en un Ctrl+Z**. Si ta version de Blender n'a pas l'outil de dessin, l'outil passe tout seul en **mode clics** : chaque clic sur le terrain pose un point du tracé (Ctrl+Z enlève le dernier point), Entrée pour finir. Un tracé vide ne fait rien (un message te le dit).

Les anciens outils, **au curseur 3D** ou sur la **sélection**, restent dans le petit menu déroulant « Outils au curseur 3D » : chacun ouvre une petite boîte de réglages (taille, hauteur, graine au hasard) puis agit en un clic.

- **Terrain à collines** : un terrain neuf, bords à hauteur 0 pour se raccorder.
- **Montagne / colline** : une bosse ronde (la hauteur est limitée pour que Link puisse encore monter) ; **Falaise** : un mur rocheux ; **Bordure du monde** : des falaises tout autour du terrain ; **Lisser** : adoucit le relief.
- **Creuser un lac** : creuse une cuvette lisse à l'endroit du curseur et pose l'eau au bon niveau. La profondeur est de **1,5 m minimum** (sinon Link ne nage pas) et la rive reste en pente douce pour qu'il puisse sortir. **Rivière** : creuse un lit le long de la **courbe Bézier** sélectionnée (menu Ajouter > Courbe > Bézier ; dessine-la au-dessus du terrain), ou en ligne droite sans courbe.
- **Chemin** : peint une bande de terre le long d'une courbe, entre 2 objets sélectionnés, ou de l'entrée de Link au curseur. **Peindre le type de sol** : en mode Édition (Tab), sélectionne des faces puis choisis herbe, sable, pierre, glace... : la texture ET le comportement changent.
- **Éparpiller des acteurs** : sélectionne le terrain, choisis arbres / buissons / rochers / herbe / un peu de tout et le nombre : ils sont posés au hasard sur le sol, loin de l'eau, des chemins et de l'entrée de Link. **Poser au sol** : pose les objets sélectionnés sur le terrain. **Ajouter un acteur** : un coffre, un villageois... au curseur.
- **Remplacer par un modèle de départ** : efface tout le lieu et le remplace par un des modèles (il demande confirmation ; Ctrl+Z revient en arrière).

Tout part dans le jeu avec **Ctrl+S**, sans rien faire de plus : types de sol, eau (une boîte d'eau rectangulaire par objet d'eau), acteurs, entrée de Link.

### Pas à pas : créer un lac et y nager
1. **➕ Nouveau**, nom « Mon lac », modèle **Lac**. Clique sur **Ouvrir dans Blender**.
2. Regarde le lac : l'eau est un objet plat nommé « Eau lac » (matériau `eau`). Link arrive au sud, un chemin mène à la plage et au ponton.
3. **Ctrl+S**, reviens dans SohModder, **🎮 Tester ce lieu** (recompile la 1re fois). Avance dans l'eau : Link nage ; sors par la plage.
4. Envie d'un 2e lac ? Place le curseur 3D, sélectionne le terrain, **Creuser un lac**, profondeur 2 m. Les arbres qui étaient dans l'eau disparaissent tout seuls.

### Pas à pas : ajouter une colline et des arbres
1. Dans ton lieu, clique sur le **terrain** puis place le **curseur 3D** à l'endroit voulu.
2. **Montagne / colline** : rayon 14 m, hauteur 6 m. Le terrain se soulève ; les arbres déjà posés remontent avec le sol.
3. Sélectionne le terrain, **Éparpiller des acteurs** : *Arbres*, 20, graine 1. Pas content de la place ? Ctrl+Z puis change la graine.
4. **Ctrl+S**.

### Pas à pas : dessiner une rivière
1. Dans le panneau **Paysage**, bloc **Tracés**, choisis **Rivière** (largeur 8 m, profondeur 1,8 m).
2. Clique sur **Dessiner le tracé** : la vue passe en vue de dessus sur ton terrain.
3. Maintiens le clic gauche et dessine la rivière en « S » d'un bord à l'autre. Un trait raté ? **Ctrl+Z** l'efface.
4. **Entrée** : la rivière est creusée avec son eau ; les arbres qui étaient dedans disparaissent. Pas content ? **Ctrl+Z** une fois et recommence.

### Pas à pas : un lac en forme de haricot
1. Bloc **Zones**, choisis **Lac**, profondeur 2 m, puis **Dessiner la zone**.
2. Dessine d'un seul trait le contour d'un haricot (ou d'un cœur, d'une étoile...) et reviens près de ton point de départ.
3. **Entrée** : la cuvette prend ta forme, avec une plage de sable et au moins 1,5 m d'eau au centre. Va-et-vient à la nage dans le jeu !
4. Sur le même principe : **Montagne / plateau** (hauteur 8 m), **Forêt** (arbres seulement dans le contour), **Aplanir** (place de village).

### Pas à pas : placer 5 arbres au clic
1. Bloc **Placer au clic**, choisis **Arbre**.
2. Clique sur **Cliquer pour placer**, puis fais **5 clics gauches** sur le terrain, là où tu veux des arbres. Ctrl+molette change la taille entre deux clics.
3. Le 4e est mal placé ? **Ctrl+Z** l'enlève. **Entrée** quand c'est fini, puis **Ctrl+S**.

Limites : une boîte d'eau est un rectangle (le lac rond tient en un seul objet, une rivière est coupée en morceaux) ; garde le fond du lac **plus bas que le rivage**. Les cases de terrain font 2 m : un lac ou une rivière trop étroits sont creusés plus larges que demandé. Au-dessus de 5000 triangles par salle, coupe en plusieurs salles.

## 8ter. Retoucher ton lieu dans Scènes et Monde 3D

Tes lieux apparaissent **en tête** des listes de lieux des onglets **🗺️ Scènes** et **🌍 Monde 3D**, avec un 🗺️ (ex. « 🗺️ Village de Maxnec (mon lieu) »), comme ceux du jeu d'origine. Tu y vois la carte vue du dessus (Scènes) et le lieu en 3D avec ses textures (Monde 3D), et tu peux **ajouter, déplacer, supprimer et régler des acteurs** (coffres, arbres, PNJ…) et, dans Monde 3D, **poser des décors** de la bibliothèque. Un lieu n'a qu'une seule « version » (pas d'enfant/adulte).

- **Qui garde quoi ?** Les acteurs d'un lieu sont rangés à **un seul endroit** : `lieux/<ton lieu>/export.json` (le fichier que Blender écrit avec Ctrl+S). SohModder y écrit quand tu enregistres ; les décors posés dans Monde 3D sont dans `scenes/<lieu>/<salle>/monde.json`.
- **Et dans Blender ?** À l'ouverture de `lieu.blend`, si tu as retouché les acteurs dans SohModder, Blender **refait ses petits repères d'acteurs** depuis ce fichier (rien n'est écrasé). Si tu fais Ctrl+S dans Blender *pendant* que tu modifiais dans SohModder, ce sont les acteurs de SohModder qui gagnent (une copie de ceux de Blender est gardée dans `acteurs_blender_avant.json`). Les décors, eux, n'apparaissent pas dans Blender : ils sont ajoutés à la fabrication.
- **Partout, comme ceux du jeu** : tes lieux (🗺️, en tête de liste, cherchables) sont utilisables **partout où l'on choisit un lieu** : lancement en debug (onglet Jouer et « Au même endroit » du Journal), quêtes et cinématiques (« Link entre dans… », « Téléporter vers… », la carte du lieu), chants d'ocarina, ennemis « seulement dans… », placement d'un personnage créé, ciel et lumière, filtres. Pour un lieu à plusieurs « Départ de Link », chacun est proposé. Après avoir utilisé un de tes lieux dans les quêtes, ennemis ou chants, il faut **recompiler** (onglet Scripts).
- **Tester** : le bouton **▶️ Tester ici** de Monde 3D fabrique le mod puis lance le jeu directement dans ton lieu, comme **🎮 Tester ce lieu**.
- Après un Ctrl+S dans Blender, reviens sur l'onglet Scènes ou Monde 3D : ils relisent le lieu tout seuls (pense à enregistrer avant).

## Si ça ne marche pas

Le bandeau orange sous la liste explique les problèmes : lieu jamais exporté, sortie sans destination, salle sans passage, pas de sol solide, plus de 31 sorties… Les messages disent quoi faire.

- **Link tombe dans le vide** : ton sol n'est pas solide (il faut un sol qui n'a pas le matériau `eau` ni `sans_collision`).
- **Je ne peux pas passer d'une salle à l'autre** : le passage est trop haut/bas par rapport au sol, ou trop large, ou sa flèche ne pointe pas vers la bonne salle.
- **Les lieux ne changent plus au bout de 8** : c'est normal, ils se partagent les casiers ; coffres et interrupteurs se mélangent entre lieux d'un même casier.
- **Je sauvegarde dans un de mes lieux puis je recharge** : pour l'instant, la partie recharge au dernier lieu atteint seulement si tu n'as pas fermé le jeu ; refais « Tester ce lieu ».
