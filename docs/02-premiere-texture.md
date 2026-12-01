# 2. Tuto : ton premier mod, changer les yeux de Link

On va donner des yeux rouges à Link adulte. Ça prend 10 minutes.

## Étape 1 : trouver la texture

1. Va dans l'onglet **🎨 Textures**.
2. Dans « Chercher », tape : `link_boy eyes`

   (`link_boy` = Link adulte, `link_child` = Link enfant. Voir [Trouver la bonne texture](04-trouver-les-textures.md).)
3. La liste affiche les yeux de Link : `gLinkAdultEyesOpenTex` (ouverts), `...HalfTex` (mi-clos), `...ClosedfTex` (fermés), etc.
4. Clique sur **`gLinkAdultEyesOpenTex`**. L'aperçu « Jeu d'origine » montre les yeux bleus.

## Étape 2 : la dessiner

1. Clique sur **✏️ Modifier cette texture**. Deux choses se passent :
   - la texture est copiée dans ton mod, avec une ★ dans la liste ;
   - elle s'ouvre dans ton logiciel de dessin.
2. Avec le pot de peinture ou le crayon, recolore l'iris en rouge.
3. **Enregistre** avec Ctrl+S, **au même endroit et sous le même nom**. Si le logiciel te demande un format, choisis PNG.
4. Reviens dans SohModder et clique sur **🔄 Recharger l'aperçu**. Ta version apparaît à côté de l'originale.

### Les 3 règles des textures

1. **Même taille.** 64×32 reste 64×32 : sinon le jeu l'affichera étirée ou cassée.
2. **Même nom.** Le nom du fichier dit au jeu quelle image remplacer, ainsi que son format (`.ci8.png`, `.rgba16.png`…).
3. **Les yeux de Link sont en « ci8 »**, c'est-à-dire avec une palette de 256 couleurs maximum. La plupart des logiciels gèrent ça tout seuls. Attention : la palette est **partagée** avec d'autres textures du même personnage (peau, oreilles…). Si tu changes une couleur *de la palette*, elle change partout. Pour ne changer que les yeux, dessine avec des couleurs qui existent déjà, ou ajoute-en de nouvelles.

## Étape 3 : jouer

1. Va dans l'onglet **▶️ Jouer**.
2. Clique sur **▶️ Fabriquer et jouer**.
3. Le journal affiche `✅ 2 éléments modifiés → mon_premier_mod.o2r installé…` (la texture et sa palette), et SoH se lance.
4. Charge une partie avec Link adulte : il a les yeux rouges. 🎉

> Si rien ne change, va voir [Problèmes fréquents](07-problemes.md).

## Pour aller plus loin

- **Toutes les expressions :** Link change d'yeux selon les moments (clignement, surprise, douleur). Modifie aussi `EyesHalf`, `EyesClosedf`, `EyesWide`… pour que ce soit cohérent.
- **Les textures grises** (formats `i4`, `i8`, `ia4`, `ia8`) sont colorisées par le jeu. Dessine-les **en niveaux de gris** : le blanc devient la couleur du jeu, le noir reste noir. C'est le cas des titres et des textes du menu.
- **Revenir à l'original :** bouton **↩️ Annuler ma modif**.
- **Retrouver ce que tu as modifié :** coche « seulement mes textures modifiées ».

➡️ La suite : [réécrire un dialogue](03-dialogues.md)
