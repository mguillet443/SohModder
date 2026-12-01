# 12. Tuto : créer ta propre scène dans Blender

Tu vas construire un lieu entièrement nouveau (une arène, un donjon, un village…), puis t'y promener dans le jeu.

## Comment ça marche

Le jeu contient des **salles de test** inutilisées : `testroom`, `sasatest`, `besitu`… Ta scène prend la place de l'une d'elles. Ces salles ont déjà leur entrée dans le jeu, donc le bouton **Tester** t'y emmène directement.

## Étape 1 : créer la scène

1. Onglet **🗺️ Scènes**, puis **✨ Créer une nouvelle scène…**.
2. Choisis :
   - un **nom** ;
   - un **emplacement** (`testroom` pour commencer) ;
   - une **ambiance** : **Extérieur** (ciel et lumière de la forêt Kokiri) ou **Intérieur** (lumière de maison).
3. Clique sur **Créer et ouvrir dans Blender**.

Blender s'ouvre avec :
- un **sol** en herbe de 40 m × 40 m ;
- le **départ de Link** : une flèche, qui montre la direction de son regard ;
- un **cylindre fil de fer à la taille de Link** pour te rendre compte des proportions. Il n'apparaît pas dans le jeu (son nom commence par `#`).

## Étape 2 : construire

Appuie sur **N** dans la vue 3D, puis ouvre l'onglet **SohModder** à droite. Les outils ajoutent les éléments **au curseur 3D** (clic gauche pour placer le curseur, ou Shift + clic droit selon ta config) :

| Bouton | Ce que ça fait |
|---|---|
| **Sol / Mur / Bloc** | des formes de base à la bonne échelle |
| **Escalier** | 8 marches que Link monte en marchant |
| **Rampe** | une pente douce |
| **Texture du jeu…** | applique une texture du jeu (forêt, plaine, maison) à l'objet sélectionné |
| **Éclairage automatique** | calcule les ombres douces, comme dans les décors du jeu |
| **Acteurs** | choisis dans la liste (coffre, herbe, jarre, Kokiri, Skulltula, Mojo Baba, Octorok…), puis **Ajouter** |
| **Départ de Link ici** | déplace le point d'apparition |

Tu peux aussi modeler librement avec tous les outils de Blender : extruder, couper, sculpter… Tout est permis pour une scène créée, contrairement aux modèles existants.

### Repères d'échelle

| Dans Blender | Dans le jeu |
|---|---|
| 1 m | 100 unités |
| 0,6 m | taille de Link adulte |
| 0,2 m | hauteur de marche confortable (au-delà, Link doit grimper) |

**Murs et sols :** tout ce que tu modèles est **solide**. Pour des collisions plus simples (un mur invisible, un sol de collision simplifié), crée une collection nommée **`Collision`** : les objets qu'elle contient servent de collisions et ne sont pas affichés.

## Relier ta scène au reste du jeu

### Sortir de ta scène vers un autre lieu

Dans l'onglet SohModder, cadre **Sorties vers d'autres lieux** :
1. Choisis la destination dans **Vers** : Forêt Kokiri, Plaine d'Hyrule, Temple du Temps, un donjon…
2. Ajoute au curseur 3D :
   - **Zone de sortie** : un bloc invisible (fil de fer dans Blender). Quand Link marche dedans, il part vers la destination. Déplace-le et agrandis-le (S) pour couvrir un chemin, un trou, le bord d'une falaise…
   - **Porte** : un encadrement de porte avec une zone de sortie dans l'ouverture. Link passe la porte et part vers la destination.

Tu peux mettre jusqu'à 31 sorties.

### Entrer dans ta scène depuis un lieu du jeu

Dans SohModder, onglet **🗺️ Scènes** :
1. Choisis un lieu, par exemple la Forêt Kokiri.
2. Clique sur **🚪 Sorties du lieu…**. La liste montre où mène chaque sortie de ce lieu : *Links House 1* (la porte de la maison de Link), *Bois Perdus*, *Kokiri Shop*…
3. Remplace la destination d'une sortie par **✨ Ma scène : …**.
4. **Enregistrer**, puis **Fabriquer et jouer**.

Et voilà : en entrant dans la maison de Link, on arrive dans ta scène. Pour revenir, mets dans ta scène une sortie vers la Forêt Kokiri.

Limite : ta scène n'a qu'**un seul point d'arrivée** (le départ de Link). Toutes les sorties qui y mènent arrivent donc au même endroit.

## Étape 3 : tester

1. **Ctrl+S** dans Blender : la scène est exportée.
2. Dans SohModder : **▶️ Tester ma scène**.

Le jeu se lance directement dans ta scène, avec l'âge et l'avancement choisis dans l'onglet Jouer.

Pour corriger : retouche dans Blender, puis **Ctrl+S**, puis **Tester ma scène**. Pense à fermer le jeu avant de le relancer.

## Bon à savoir

- **Textures :** elles sont converties automatiquement (taille en puissance de 2, 4 Ko maximum : par exemple 64×32 ou 32×32). Une grande image sera donc réduite.
- **Performances :** vise moins de 4 000 triangles. L'export te prévient au-delà de 6 000.
- **Acteurs :** les ennemis et les objets ont besoin de leur « objet » (modèle) : SohModder l'ajoute tout seul. Certains personnages (Kokiris…) en demandent plusieurs autres et peuvent ne pas apparaître.
- **Limites actuelles :**
  - une seule salle par scène ;
  - pas encore de portes vers d'autres lieux ;
  - pas d'eau ;
  - pour l'ambiance, la lumière et la musique, on choisit seulement entre les deux modèles (Extérieur ou Intérieur).
