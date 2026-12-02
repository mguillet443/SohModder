# 8. Tuto : déformer un modèle 3D dans Blender

On va donner une grosse tête à Link adulte.

## Ce qu'il te faut

**Blender** (déjà installé sur ton PC). SohModder l'ouvre tout seul, avec le modèle prêt.

## Étape 1 : ouvrir le modèle

1. Va dans l'onglet **🧊 Modèles 3D**.
2. Cherche `link_boy skel` et clique sur **`objects/object_link_boy/gLinkAdultSkel`**.
   - Les noms en **`…Skel`** sont des personnages entiers (squelettes).
   - Les noms en **`…DL`** sont des morceaux (une épée, un objet…).
3. Clique sur **🧊 Ouvrir dans Blender**. Au bout de quelques secondes, Blender s'ouvre avec Link, déjà posé, en textures.

Il y a un objet par membre de Link (tête, bras, jambes…). Ils apparaissent dans la liste en haut à droite de Blender.

> Les zones **blanches** (tunique, visage) sont normales : le jeu les colorise lui-même (tunique verte, rouge ou bleue) et ajoute les yeux et la bouche pendant la partie.

## Étape 2 : déformer

1. Clique sur la tête (objet `gLinkAdultHeadLimb`).
2. Appuie sur **Tab** pour passer en **mode Édition**.
3. Appuie sur **A** pour sélectionner tous les sommets de la tête.
4. Appuie sur **S** (*Scale*), bouge la souris pour agrandir, puis clique.

Les autres outils utiles :
- **G** (*Grab*) : déplacer.
- **R** (*Rotate*) : tourner.
- Mode Sculpt : déformer à la main.

### Ajouter, supprimer, redessiner : tout est permis

Tu peux aussi **créer et supprimer de la géométrie** : extruder (**E**), subdiviser, couper (**K**),
supprimer (**X**), boucher un trou (**F**)… Exemple : sélectionne le bout du bonnet de Link, **E** puis tire :
un bonnet de 2 mètres.

Comment ça marche : chaque morceau (un objet dans Blender = un membre du personnage) dont la géométrie change
est **redessiné en entier** pour le jeu, avec ses textures et ses couleurs d'origine (tunique comprise).
Il reste attaché à son membre : **il suit les animations du jeu tout seul**.

- Reste dans le bon objet : ce que tu ajoutes au bonnet bouge avec la tête. Pour qu'un ajout suive le bras,
  fais-le dans l'objet du bras.
- Les sommets des jointures (coudes, genoux…) gardent leur articulation. Les nouveaux sommets créés à partir d'eux
  (extrusion) aussi.
- Tu peux mettre **ta propre image** sur un matériau, ou un nouveau matériau avec une image : elle est ajoutée au jeu
  (réduite à 64×64 maximum, limite de la N64).
- Pas plus de quelques milliers de triangles par personnage : la N64 (et donc le jeu) n'aime pas trop.

Tu peux aussi :
- modifier les **UV** (onglet *UV Editing*) : déplacer la texture sur le modèle ;
- peindre les **couleurs de sommets**, sur les modèles qui en ont (décors, objets non éclairés).

## Étape 3 : envoyer au mod

Fais **Ctrl+S**, c'est tout. SohModder enregistre les sommets déplacés et les morceaux redessinés.

Tu peux aussi utiliser le bouton **Envoyer au mod** : touche **N** dans la vue 3D, puis onglet *SohModder* à droite.

Dans SohModder, le modèle prend une ★ dans la liste.

## Étape 4 : jouer

Onglet **▶️ Jouer**, puis **Fabriquer et jouer**. Link a une grosse tête. 🎉

Le journal affiche `modèle 3D … : N sommets déplacés, M morceau(x) redessiné(s)`.

## Importer un modèle tout fait (FBX/OBJ/GLB, Mixamo, Sketchfab…)

Tu n'as pas envie de modeler ? Tu peux **remplacer** un modèle du jeu (Link, Ganondorf, une épée…) par un modèle
déjà fait, trouvé sur internet.

### Où trouver un modèle

- **Mixamo** (mixamo.com, compte Adobe gratuit) : onglet *Characters*, choisis un personnage, **Download**, format
  **FBX**. Il est déjà prêt à bouger.
- **Sketchfab** (modèles marqués « Downloadable ») : télécharge en **glTF / GLB** ou **FBX**.
- N'importe quel fichier **FBX**, **OBJ** ou **GLB/GLTF** convient. (Les `.dae` marchent seulement si ta version de Blender
  sait encore les lire ; sinon convertis-les en FBX.)

Respecte la licence du modèle (certains demandent de citer l'auteur).

### Étape 1 : choisir quoi remplacer

1. Onglet **🧊 Modèles 3D**, clique sur le modèle du jeu à remplacer :
   - un personnage `…Skel` (ex. `objects/object_link_boy/gLinkAdultSkel`, Link adulte) ;
   - ou un objet `…DL` (ex. `objects/object_gi_sword_1/gGiKokiriSwordDL`, l'épée).
2. Clique sur **📥 Remplacer par un modèle (FBX/OBJ/GLB)…** et choisis ton fichier.

Blender s'ouvre avec le nouveau modèle déjà en place. (Tu peux aussi, dans Blender, ouvrir le panneau **SohModder**
avec la touche **N** puis cliquer sur **📥 Importer un modèle (FBX/OBJ/GLB)…**.)

### Ce que le programme fait tout seul

- **Taille et place** : le modèle prend la **même hauteur** que le modèle du jeu et se pose au sol au même endroit.
  (Pour un objet comme une épée, c'est la plus grande longueur qui est ajustée.)
- **Direction** : il regarde dans le bon sens. S'il est tourné de travers, refais l'import avec l'option
  **Tourner de 90° / 180° / 270°** (dans la fenêtre de choix du fichier, à droite).
- **Moins de triangles** : le jeu n'aime pas les modèles lourds. Le nombre de triangles est réduit à environ
  **1,5 fois celui du modèle d'origine** (3000 au maximum). Tu peux changer ce nombre dans la même fenêtre
  (**Triangles max**).
- **Matériaux** : chaque matériau garde son **image de base** (la couleur de la peau, du tissu…). S'il n'y a pas
  d'image, la **couleur unie** est utilisée.
- **Personnage** : le modèle est mis **dans la même pose que le personnage du jeu** (les bras le long du corps, etc.),
  puis chaque morceau de peau est donné **au membre qui doit le porter** (tête, bras, jambe…). Si le modèle a un
  squelette (comme ceux de Mixamo), on utilise le squelette : « cet os appartient à la cuisse gauche, donc ce morceau
  suit la cuisse gauche ». Sinon, chaque morceau va au **membre le plus proche**.
- **Objet** (épée, bouclier…) : tout va dans l'objet unique.

### Corriger la répartition

Dans le panneau **SohModder** (touche **N**), la liste **« Os du modèle -> membre du jeu »** montre où va chaque os.
Change un membre dans la liste (par exemple envoyer les mains vers `Hand`), puis clique sur
**Ranger de nouveau les faces**.

Le bouton **Remettre le modèle d'origine** annule l'import.

Tu peux aussi cocher **Garder le modèle d'origine** (dans la fenêtre de choix du fichier) : rien n'est enlevé,
ton modèle est **ajouté** à l'ancien. Par défaut ce n'est pas coché : l'ancien modèle est remplacé en entier
(les membres qui ne reçoivent rien deviennent vides : par exemple le fourreau de Link disparaît).

### Étape finale

**Ctrl+S** dans Blender (comme d'habitude), puis **Fabriquer et jouer** dans SohModder.

### À savoir (les limites)

- **Textures réduites à 64×64 maximum** : c'est la limite de la console N64. Elles seront moins nettes que sur ton
  ordinateur.
- **Les jointures deviennent rigides** : chaque morceau suit **un seul** membre. Aux coudes et aux genoux, il n'y a
  plus de peau qui se tord en douceur : les morceaux se croisent un peu. C'est normal.
- **Les yeux et la bouche** animés de Link, sa tunique colorée par le jeu, etc. ne sont plus là : tu as un nouveau modèle
  avec ses propres images.
- Un modèle **très détaillé** devient très simplifié (il faut le réduire : le jeu ne tient pas des dizaines de milliers
  de triangles). Choisis plutôt un modèle « low poly ».
- Pour qu'un personnage **bouge avec ses propres mouvements**, voir [les animations Mixamo](15-animations.md).

## Revenir en arrière

- **Dans Blender :** Ctrl+Z, puis Ctrl+S.
- **Tout annuler :** bouton **↩️ Annuler mes modifs 3D** dans SohModder (ça supprime aussi le fichier Blender du modèle).

## Bon à savoir

- **Rouvrir un modèle** déjà modifié reprend ton fichier Blender, avec tes changements.
- **La pose** affichée vient de la première image d'une animation du personnage (Link au repos). En jeu, le personnage bouge normalement : tes déformations suivent ses mouvements, car chaque membre bouge avec son os.
- **Ne déplace pas un membre entier trop loin** de son articulation : en jeu, il tournera toujours autour de l'articulation d'origine.
- Certains personnages partagent des morceaux de modèle : une modif peut se voir à plusieurs endroits.
