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

## Si ça ne marche pas

Le bandeau orange sous la liste explique les problèmes : lieu jamais exporté, sortie sans destination, salle sans passage, pas de sol solide, plus de 31 sorties… Les messages disent quoi faire.

- **Link tombe dans le vide** : ton sol n'est pas solide (il faut un sol qui n'a pas le matériau `eau` ni `sans_collision`).
- **Je ne peux pas passer d'une salle à l'autre** : le passage est trop haut/bas par rapport au sol, ou trop large, ou sa flèche ne pointe pas vers la bonne salle.
- **Les lieux ne changent plus au bout de 8** : c'est normal, ils se partagent les casiers ; coffres et interrupteurs se mélangent entre lieux d'un même casier.
- **Je sauvegarde dans un de mes lieux puis je recharge** : pour l'instant, la partie recharge au dernier lieu atteint seulement si tu n'as pas fermé le jeu ; refais « Tester ce lieu ».
