# 28. Tuto : le ciel et la lumière, les filtres de textures, ta voix dans le jeu

Trois outils pour changer l'**ambiance** du jeu sans dessiner ni programmer.

## 🌅 Ciel et lumière (onglet du même nom)

1. Choisis un **lieu** à gauche (un lieu du jeu, ou un de **Mes lieux**, marqué 🗺️).
2. Clique sur un **préréglage** : *Crépuscule*, *Nuit d'orage*, *Brume*, *Désert brûlant*, *Grotte*, *Monde des ombres*. L'aperçu (ciel dégradé, collines dans le brouillard, soleil) change tout de suite. Il est **indicatif** : le jeu peut rendre un peu différemment.
3. Affine avec les boutons de couleur (lumière ambiante, soleil, contre-jour, brouillard) et les curseurs :
   - **Force de l'ambiance** : 0 % = le jeu d'origine, 100 % = ta couleur partout ;
   - **Début / fin du brouillard** : plus c'est petit, plus le brouillard est proche et épais.
4. **Ciel et heure** : choisis un ciel (aucun, normal, nuageux, coucher de soleil), retire le soleil et la lune, ou **fige l'heure** (ex. 18 h pour un crépuscule éternel).
5. **✅ Garder cette ambiance dans mon mod**, puis **Fabriquer** le mod.

Un lieu a plusieurs **moments de la journée** (aube, jour, soir, nuit) : le jeu passe de l'un à l'autre selon l'heure. Le mode « Une ambiance pour toute la journée » teinte tous les moments ; le mode **Moment par moment (avancé)** te laisse régler chaque moment (les autres versions du lieu, nuit ou adulte, reprennent le moment de même numéro).

Tout est rangé dans `ambiances.json` du mod. **↩️ Remettre l'éclairage du jeu** efface ta modification.

## 🧰 Outils › 🎨 Filtres de textures

1. Choisis **quelles textures** : tout le jeu (long), un lieu, un personnage ou objet (ex. `object_link_boy`), ou une recherche dans les noms. Clique sur **🔎 Chercher**.
2. Choisis un **effet** (préréglage ou curseurs : luminosité, contraste, saturation, teinte, sépia, voile coloré, inversion, pixels plus gros). Les 6 exemples **avant / après** s'actualisent.
3. **✅ Appliquer** : les images sont créées dans `textures/` comme si tu les avais dessinées.

À savoir :
- Les textures que tu as **déjà modifiées à la main** ne sont pas touchées (sauf si tu coches la case ; l'annulation les remettra alors comme avant).
- Les textures à **palette** partagée (beaucoup de textures de personnages) : on filtre la palette, donc toutes les textures qui la partagent changent ensemble, pour rester cohérentes.
- Les textures grises (la lumière, les ombres…) ne reçoivent que la luminosité et le contraste.
- **↩️ Annuler ce filtre** retire les textures créées par lui (liste dans `filtres.json`) mais garde celles que tu as retouchées depuis.

## 🧰 Outils › 🎙️ Enregistrer un son

1. **🔴 Enregistrer** (micro) ou **📂 Ouvrir un fichier**. Le vumètre doit bouger quand tu parles. Il faut la bibliothèque `sounddevice` (`pip install sounddevice`) ; sous Linux, `arecord`, `pw-record` ou `parecord` servent de secours.
2. Glisse les barres **verte** (début) et **rouge** (fin) pour couper.
3. Choisis un **effet** : plus aigu, plus grave, voix de fée, écho, robot. **▶️ Écouter**.
4. Choisis à droite le **son du jeu** à remplacer (cherche « Attack », « Navi »…) puis **🎵 Remplacer le son du jeu**. Le son est rangé dans `sons/` et prend la hauteur du son d'origine.
