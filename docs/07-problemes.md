# 7. Problèmes fréquents

### « oot.o2r introuvable »
Lance Ship of Harkinian une fois : au premier démarrage, il te demande ta ROM et crée `oot.o2r`. Ensuite, rouvre SohModder.

### Mes changements n'apparaissent pas dans le jeu
1. As-tu cliqué sur **Fabriquer** (ou Fabriquer et jouer) après tes modifications ?
2. Le fichier `.o2r` doit être dans le dossier **`mods`** de SoH (bouton « Dossier mods de SoH » dans l'onglet Jouer), et SoH doit avoir été **relancé** après la fabrication.
3. Pour un dialogue :
   - as-tu modifié la **bonne langue** ? Le jeu peut être en anglais (`nes`) alors que tu as modifié `fra` ;
   - certains dialogues ne se voient qu'en **nouvelle partie**, par exemple l'intro.
4. Pour une texture : as-tu bien **enregistré** dans ton logiciel de dessin, au même endroit et sous le même nom ?

### La texture est toute bizarre ou décalée dans le jeu
- Elle n'a sans doute pas la **même taille** que l'originale. Le journal de l'onglet Jouer affiche alors un ⚠️.
- Pour une texture en `ci4`/`ci8` enregistrée en couleurs « normales » (RVB), SohModder la reconvertit tout seul avec la palette d'origine (message ⚠️ dans le journal). Les couleurs qui n'existent pas dans la palette sont remplacées par la plus proche : si le résultat est moche, enregistre en couleurs indexées (dans GIMP : *Image › Mode › Couleurs indexées*) pour garder tes propres couleurs.

### Les couleurs de la peau ou des cheveux ont changé alors que je n'ai modifié que les yeux
La palette des textures `ci4`/`ci8` est partagée entre plusieurs textures du personnage. Tu as changé une couleur *de la palette*. Remets la palette d'origine et dessine avec les couleurs déjà présentes. Ou bien : *Annuler ma modif* et recommence.

### Ma texture grise devient colorée (ou reste grise) dans le jeu
C'est normal : les formats `i4`, `i8`, `ia4`, `ia8` et `ia16` sont colorisés par le jeu. Dessine en niveaux de gris : le blanc prend la couleur décidée par le jeu.

### « caractère impossible dans le jeu »
Le jeu n'a pas toutes les lettres. Utilise `"` au lieu de `«` et `»`, `oe` au lieu de `œ`, et pas d'emoji. Voir la [liste des caractères possibles](05-codes-texte.md#caractères-possibles).

### Le dialogue se bloque ou la scène ne continue pas
Tu as sans doute supprimé un code de fin comme `{TEXTID:…}`, `{EVENT}` ou `{PERSISTENT}`. Clique sur **Remettre le texte du jeu** pour voir l'original, et garde ses codes.

### Le texte déborde de la bulle
Max **4 lignes** par bulle et **~32 caractères** par ligne. L'aperçu surligne en rouge ce qui dépasse. Coupe avec Entrée, ou crée une nouvelle bulle avec le bouton **Nouvelle bulle**.

### Le bouton « Modifier cette texture » n'ouvre rien ou ouvre une simple visionneuse
Choisis ton logiciel de dessin par défaut pour les `.png` : clic droit sur un PNG, « Ouvrir avec », puis « Définir par défaut ». Voir [l'installation](01-installer.md).

### J'ai modifié dans Blender, comment j'applique ?
1. Dans Blender : **Ctrl+S**. C'est ce qui envoie ta modif à SohModder. Tu peux aussi utiliser le bouton **Envoyer au mod** ou **Exporter pour le jeu** dans l'onglet SohModder (touche N).
2. Dans SohModder : **▶️ Fabriquer et jouer**. Pour une scène créée : **▶️ Tester ma scène**.
3. Ferme le jeu s'il était déjà ouvert : il ne recharge pas les mods en cours de partie.
