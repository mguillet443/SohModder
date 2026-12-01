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

## Revenir en arrière

- **Dans Blender :** Ctrl+Z, puis Ctrl+S.
- **Tout annuler :** bouton **↩️ Annuler mes modifs 3D** dans SohModder (ça supprime aussi le fichier Blender du modèle).

## Bon à savoir

- **Rouvrir un modèle** déjà modifié reprend ton fichier Blender, avec tes changements.
- **La pose** affichée vient de la première image d'une animation du personnage (Link au repos). En jeu, le personnage bouge normalement : tes déformations suivent ses mouvements, car chaque membre bouge avec son os.
- **Ne déplace pas un membre entier trop loin** de son articulation : en jeu, il tournera toujours autour de l'articulation d'origine.
- Certains personnages partagent des morceaux de modèle : une modif peut se voir à plusieurs endroits.
