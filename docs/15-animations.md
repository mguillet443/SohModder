# 15. Tuto : modifier une animation dans Blender

On va faire lever le bras gauche de Link pendant qu'il marche.

## Ce qu'il te faut

**Blender** (SohModder l'ouvre tout seul). Si tu n'as jamais utilisé le mode Pose, pas de souci : tout est expliqué ici.

## Étape 1 : choisir l'animation

1. Va dans l'onglet **🎬 Animations**.
2. À gauche, clique sur **Link adulte** (tu peux chercher un autre personnage avec la barre de recherche).
3. Au milieu, cherche `walk` et clique sur **`gPlayerAnim_link_normal_walk`**.
4. Clique sur **🎬 Ouvrir dans Blender**. Au bout de quelques secondes, Blender s'ouvre avec Link et son squelette.

Les animations marquées d'une **★** sont celles que tu as déjà modifiées.

## Étape 2 : poser un os

1. Clique sur le squelette (les petits os bleus, ou le nom `Squelette` en haut à droite).
2. Appuie sur **Ctrl + Tab** : tu passes en **mode Pose**.
3. Clique sur l'os de l'épaule gauche (le nom `gLinkAdultLeftShoulderLimb` s'affiche dans la liste en haut à droite).
4. Choisis une image avec la barre du bas (la ligne du temps) ou avec les flèches du clavier. Le jeu tourne à **20 images par seconde** : la marche dure environ 1 seconde et demie.
5. Appuie sur **R** puis **Z** puis tape `90` et valide avec **Entrée** : l'os tourne de 90 degrés autour de l'axe Z.
   - **R** tourne, **R X** / **R Y** / **R Z** tourne sur un seul axe, **Échap** annule.

## Étape 3 : les images clés

Une animation, c'est une suite d'images. Chaque image garde la position de chaque os.

- Pour garder ta nouvelle pose : appuie sur **I** (*insérer une image clé*) et choisis **Rotation**.
- Pour que le bras reste levé pendant toute la marche, recommence sur chaque image (ou clique sur la première image, appuie sur **I**, puis va sur la dernière image et fais pareil : Blender remplit le milieu tout seul).
- **Changer la durée** : en bas, dans la ligne du temps, change le nombre **Fin**. Les images en plus gardent la dernière pose.

## Étape 4 : envoyer au mod

Appuie sur **Ctrl + S**. C'est tout : l'animation est envoyée à ton mod. Tu peux aussi utiliser le bouton **Envoyer l'animation au mod** (touche **N**, onglet **SohModder**).

## Étape 5 : fabriquer et jouer

Retourne dans SohModder, clique sur **Fabriquer** puis lance le jeu. Link marche avec le bras en l'air.

Pour revenir à l'animation du jeu : onglet **🎬 Animations**, sélectionne l'animation et clique sur **↩️ Annuler ma modif**.

## À savoir

- **Une animation modifiée change pour TOUS les personnages qui l'utilisent.** Par exemple la marche de Link sert à chaque fois qu'il avance.
- Dans Blender, les jointures (épaules, hanches…) paraissent un peu **raides** : l'aperçu ne recolle pas les morceaux de peau entre deux membres. Dans le jeu, c'est correct.
- Tu ne peux pas ajouter d'os : on modifie les mouvements des membres qui existent déjà.
- Pour déformer le modèle lui-même (grosse tête, etc.), c'est l'onglet **🧊 Modèles 3D** (voir le [tuto 8](08-modeles-3d.md)).
