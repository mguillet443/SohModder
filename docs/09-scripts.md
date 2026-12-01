# 9. Tuto : écrire un script (changer le comportement du jeu)

Les textures, les textes et les modèles changent ce qu'on *voit*. Les **scripts** changent ce qui *se passe* : gagner des rubis en tuant un ennemi, perdre de l'argent en prenant un coup, changer un dialogue selon la situation…

Un script est un petit fichier en **C++**, la langue dans laquelle SoH est écrit. Pas de panique : tu pars toujours d'un **modèle** déjà écrit et commenté en français, puis tu changes quelques lignes.

## Étape 1 : créer un script

1. Va dans l'onglet **📜 Scripts**.
2. Dans « Nouveau script à partir d'un modèle », choisis **Quand un ennemi meurt**.
3. Clique sur **➕ Créer**. Le script s'ouvre dans l'éditeur :

```cpp
// Appelé quand Link bat un ennemi. actor = l'ennemi.
static void EnnemiVaincu(void* actor) {
    Rupees_ChangeBy(5); // 5 rubis par ennemi
}
```

## Étape 2 : le modifier

Remplace `5` par `50`. Maintenant, chaque ennemi rapporte 50 rubis.

Ce qui est en couleur dans l'éditeur t'aide à lire :
- **rose** : les mots du langage (`if`, `return`…) ;
- **vert** : les fonctions et valeurs du jeu ;
- **gris** : les commentaires (après `//`), que le jeu ignore. Écris-y ce que tu veux.

## Étape 3 : compiler et jouer

Clique sur **▶️ Compiler et jouer**. SoH est recompilé avec ton script (1 à 3 minutes), puis le jeu se lance.

**S'il y a une erreur**, elle s'affiche en bas, avec le fichier et le numéro de ligne :

```
❌ ennemi_vaincu.cpp, ligne 16 : expected ';' before '}' token
```

Double-clique dessus pour aller à la ligne, qui est surlignée en rouge. Ici, il manque un `;` à la fin de la ligne : en C++, chaque instruction se termine par un point-virgule.

## Les modèles disponibles

| Modèle | Quand c'est appelé |
|---|---|
| Quand on entre dans une zone | à chaque arrivée dans une zone (`sceneNum` dit laquelle) |
| À chaque image (Link) | 20 fois par seconde, pendant que Link bouge |
| Quand un ennemi meurt | quand Link bat un ennemi |
| Quand Link reçoit un objet | coffre, cadeau, achat… |
| Quand Link prend des dégâts | quand sa vie change |
| Remplacer un dialogue au vol | juste avant l'ouverture d'un dialogue |
| Script vide | pour partir de zéro |

## Aide-mémoire : ce que tu peux faire

| Écrire… | … pour |
|---|---|
| `Rupees_ChangeBy(10);` | donner 10 rubis (`-10` pour en enlever) |
| `Health_ChangeBy(gPlayState, 0x10);` | +1 cœur (`0x10` = un cœur, `0x08` = un demi) |
| `gSaveContext.health = gSaveContext.healthCapacity;` | vie au maximum |
| `Magic_Fill(gPlayState);` | remplir la magie |
| `Message_StartTextbox(gPlayState, 0x1000, NULL);` | afficher le dialogue 0x1000 |
| `Player_PlaySfx(&GET_PLAYER(gPlayState)->actor, NA_SE_SY_CORRECT_CHIME);` | jouer le petit son de réussite |
| `gSaveContext.rupees` | nombre de rubis actuel (à lire ou à changer) |
| `gSaveContext.linkAge` | 0 = adulte, 1 = enfant |
| `gPlayState->sceneNum` | zone actuelle (ex. `SCENE_KOKIRI_FOREST`) |

Pour les conditions :

```cpp
if (gSaveContext.rupees >= 100) {
    // ce qui se passe si Link a 100 rubis ou plus
} else {
    // sinon
}
```

**Où trouver les noms ?** Dans les sources de SoH (`~/Documents/Zelda/soh/soh/include/`) :
- les zones dans `tables/scene_table.h` (`SCENE_…`) ;
- les personnages et ennemis dans `tables/actor_table.h` (`ACTOR_…`) ;
- les objets dans `z64item.h` (`ITEM_…`) ;
- les sons dans `sfx.h` (`NA_SE_…`).

## Bon à savoir

- **Les scripts font partie du programme SoH**, contrairement aux textures et aux textes qui vont dans le `.o2r`. Ils sont donc actifs pour **toutes** tes parties dans cette copie de SoH, quel que soit le mod chargé. Pour les retirer : supprime les scripts, puis **Compiler**.
- **Pour partager un script**, envoie le fichier `.cpp`. L'autre personne doit compiler SoH elle-même avec, ce qui est plus compliqué que de partager un `.o2r`.
- **Si le jeu plante** après ton script, c'est souvent qu'il utilise `gPlayState` alors que le jeu n'est pas lancé (écran titre). Ajoute `if (gPlayState == NULL) return;` au début de ta fonction.
