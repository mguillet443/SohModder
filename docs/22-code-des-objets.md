# Tuto : modifier le vrai code d'un objet du jeu (15 min)

Chaque objet ou personnage du jeu (coffre, cocotte, Mido, Stalfos… et Link lui-même) a son code en langage C
dans les sources de SoH. L'onglet **🧬 Code des objets** te le montre et te laisse le changer.

> Il faut les sources de SoH sur ton PC (comme pour les scripts) et compiler (1 à 3 minutes).
> Le code ne va pas dans le fichier .o2r : pour jouer à ton mod, il faut la version de SoH que tu as compilée.

## Exemple : des cocottes géantes

1. Barre de gauche **Avancé → 🧬 Code des objets**.
2. Cherche `cocotte` et clique sur **Cocotte (EN_NIW)**. Le fichier `z_en_niw.c` s'ouvre.
3. Dans **Aller à la fonction**, choisis `EnNiw_Init` : c'est ce qui se passe quand la cocotte apparaît.
4. Trouve la ligne `Actor_SetScale(&this->actor, 0.01f);` (Ctrl+F, tape `SetScale`, Entrée).
5. Remplace `0.01f` par `0.03f` (trois fois plus grande).
6. **💾 Enregistrer** (Ctrl+S), puis **▶️ Compiler et jouer**. Va au Village Cocorico : 🐔 énorme.

## Bon à savoir

- **Ta version** est rangée dans ton mod (`code/…`), l'original est gardé de côté : **↩️ Remettre l'original**
  puis recompiler, et tout redevient normal.
- **🔍 Comparer avec l'original** montre en vert ce que tu as ajouté, en rouge ce que tu as enlevé.
- Une erreur de compilation s'affiche en bas : double-clic dessus pour aller à la ligne (surlignée en rouge).
- Les fonctions importantes d'un objet : `…_Init` (apparition), `…_Update` (à chaque image, son comportement),
  `…_Draw` (son dessin), `…_Destroy` (disparition).
- Lignes utiles : `this->actor.speedXZ` (vitesse), `this->actor.colChkInfo.health` (vie),
  `Actor_SetScale(&this->actor, taille)`, `Actor_Kill(&this->actor)` (le faire disparaître).
- Ça change cet objet **partout dans le jeu**. Pour ne changer qu'un seul personnage ou ajouter un comportement
  sans toucher au code d'origine, préfère les scripts (onglets Scripts, Personnages, Créer un personnage).
