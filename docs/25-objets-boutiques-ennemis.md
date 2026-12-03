# Objets, boutiques et ennemis sur mesure

Trois onglets pour changer le jeu sans écrire de C++ : **🗡️ Objets**, **🛒 Boutiques**, **👹 Ennemis**.
Les réglages sont rangés dans ton mod (`objets.json`, `boutiques.json`, `ennemis.json`) et SohModder génère du C++
(`scripts/objets_auto.cpp`, `boutiques_auto.cpp`, `ennemis_auto.cpp`, à ne pas modifier à la main). Il faut les
sources de SoH et une compilation (onglet de chaque page : **Compiler** ou **Compiler et jouer**, 1 à 3 minutes).

## 🗡️ Objets

**Changer un objet existant**
1. Choisis l'objet dans la liste (Bombes, Boomerang, Épée Kokiri…).
2. *Nom et description* : écris le texte que le jeu affiche quand Link obtient l'objet (`{COLOR:RED}…{COLOR:DEFAULT}`
   pour les couleurs). Ça passe par les textes du mod : pas de compilation.
3. *Icône du menu* : « Choisir une icône » prend n'importe quelle image (importée dans la texture `icon_item_static/gItemIcon…Tex`).
4. *Modèle 3D* : l'onglet te donne le nom de l'objet 3D (ex. `OBJECT_GI_BOMB_1`) ; modifie-le dans l'onglet Modèles 3D.

**Créer une variante** (« Nouvelle variante »), au choix :
| Modèle | Ce qui se passe |
|---|---|
| Quand je reçois cet objet | à chaque obtention (coffre, cadeau, boutique) : +rubis / cœurs / magie / bombes / flèches / graines |
| Cette arme fait plus de dégâts | dégâts reçus par les ennemis ×2…×10 quand Link frappe avec l'arme |
| Cette arme rapporte quelque chose | chaque ennemi vaincu avec l'arme tenue donne le gain |
| Le boomerang rapporte quelque chose | chaque lancer qui touche un ennemi donne le gain |
| Les bombes rapportent quelque chose | chaque explosion qui touche un ennemi donne le gain |

Limites : « arme plus forte » double aussi les dégâts d'une autre source pendant que Link frappe ; les bombes et le
boomerang comptent un gain par explosion / lancer ; la pêche, elle, n'a pas de modèle (pas de point d'accroche simple).

## 🛒 Boutiques

Onze boutiques, 8 étagères chacune. Pour chaque étagère : l'objet vendu (liste) et le prix en rubis. Le marchand de
masques ne vend que des masques et les prête (pas de prix). Le prix payé **et** affiché change ; le texte de
description (« 60 rubis ») reste celui du jeu.

## 👹 Ennemis

« ➕ Nouvel ennemi » puis : ennemi de base, lieu (ou partout), points de vie, vitesse, taille, teinte (rouge / bleu / noir),
butin à la mort (rubis, cœur, bombes, flèches, magie, graines — ×1 à ×10). Plusieurs ennemis peuvent partir du même
ennemi de base avec des lieux différents. Pour changer le dessin : onglet Textures (partagé par tous les ennemis
de ce type). Pas de réglage des dégâts infligés ni de couleur sur les ennemis dont le dessin ignore le filtre de couleur.
N'utilise pas le même ennemi ici et dans l'onglet Personnages (les effets se cumulent).

## Pour les curieux : les mécanismes dans SoH
- Objets : `OnItemReceive`, `ShouldActorUpdate` (+ `Actor.colChkInfo.damage`), `OnEnemyDefeat`, `OnActorUpdate` sur
  `ACTOR_EN_BOOM` / `ACTOR_EN_BOM` (flag `AT_HIT` du collider) ; table d'objets : `soh/soh/OTRGlobals.cpp`.
- Boutiques : tableau global `sShopkeeperStores` de `ovl_En_Ossan/z_en_ossan.c` (objets `SI_*`), `EnGirlA.basePrice` de
  `ovl_En_GirlA/z_en_girla.c`. Choisi plutôt que la copie de ces fichiers (« Code des objets ») : plus léger et compatible avec elle.
- Ennemis : `OnActorInit`, `OnActorUpdate`, `OnEnemyDefeat` par `ACTOR_*`, `Actor_SetColorFilter`, `Item_DropCollectible`.
