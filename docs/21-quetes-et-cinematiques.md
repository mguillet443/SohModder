# Tuto : des quêtes et des cinématiques sans écrire de code

On va faire vivre **Bob le Kokiri** (créé dans le tuto 18) : il demande **3 rubis**, les prend quand tu les lui apportes,
puis **ouvre un passage** avec une petite **cinématique de 3 plans**.

> Cette partie a besoin des **sources de SoH** (`sources_soh` dans `sohmod.toml`) : les quêtes sont générées en C++ puis
> compilées dans le jeu (1 à 3 minutes). Bob doit exister et être placé dans une scène (tuto 18).

## L'idée : QUAND, SI, ALORS

Un **événement** se lit comme une phrase :

- **QUAND** quelque chose arrive : on parle à Bob, on ouvre un coffre, on tue un ennemi, on entre dans un lieu,
  on obtient un objet, on joue un chant, un drapeau est mis…
- **SI** des conditions sont vraies : un drapeau est mis, Link a un objet, au moins N rubis, enfant ou adulte, l'heure…
- **ALORS** il se passe des choses, dans l'ordre : message, objet donné, drapeau, rubis, téléportation, apparition
  d'un acteur ou d'un coffre, ouverture d'une porte, son, musique, cinématique.

Un **drapeau** est une petite mémoire « oui / non » gardée dans la sauvegarde. Tu lui donnes un nom lisible
(`bob_a_parle`), SohModder choisit son numéro.

## 1. La quête

Onglet **📜 Quêtes et cinématiques**, page **📜 Quêtes**.

1. **➕** (sous « Mes quêtes ») : `Le passage de Bob`.
2. **➕ Événement** : choisis **💬 On parle à un personnage que j'ai créé**, puis `Bob le Kokiri`. Nom : `Bob demande 3 rubis`.
   - SI : **➕** → « Le drapeau n'est PAS mis » → `bob_a_parle`.
   - ALORS : **➕** → « Afficher un message », qui parle `Bob`, texte `Link ! J'ai besoin de 3 rubis verts pour ouvrir le passage secret.`
     puis **➕** → « Mettre un drapeau » → `bob_a_parle`.
   - Laisse **une seule fois**.
3. Deuxième événement `Bob prend les rubis` (QUAND on parle à Bob) :
   - SI : `bob_a_parle` est mis ; `passage_ouvert` n'est pas mis ; Link a au moins **3 rubis**.
   - ALORS : message « Merci Link ! Regarde bien… » ; **Rubis −3** ; mettre le drapeau `passage_ouvert` ;
     **🎬 Lancer une cinématique** `Le passage s'ouvre` (on la crée juste après) ; **🔓 Ouvrir une porte** (interrupteur n° 5) ; un son.
4. Troisième événement `Bob manque de rubis` : SI `bob_a_parle` est mis et `passage_ouvert` n'est pas mis ;
   ALORS un message « Il te manque encore des rubis ».

**L'ordre compte.** Les trois événements ont le même QUAND : le premier dont les SI sont vrais se déclenche, et
« arrêter les événements suivants » (coché) ignore les autres. Glisse les événements pour les réordonner.
Un message en **tout premier** dans ALORS remplace le dialogue de Bob ; les actions suivantes attendent qu'il soit fermé.

> **Ouvrir une porte** actionne un *interrupteur* de la scène en cours (numéro 0 à 63). Utilise le même numéro que la porte
> ou la barrière dans l'onglet Scènes / Monde 3D.

## 2. La cinématique de 3 plans

Page **🎬 Cinématiques** : **➕**, nom `Le passage s'ouvre`, puis choisis le **lieu** (ex. Forêt Kokiri) : la carte du dessus apparaît.

1. **Clique sur la carte** près de Bob pour noter un point, puis **🎥 Plan** : « Caméra » avec
   « 📍 dernier clic de la carte » (position de la caméra et point regardé), durée 2,5 s. *Plan 1 : on voit Bob.*
2. **➕ Étape** → **Afficher un message** (qui parle : `Bob`, texte `Abracadabra !`). *La caméra reste sur le plan 1 pendant le message.*
3. **🎥 Plan** : coche « Glisser vers une 2e position », règle la caméra de début et de fin, durée 4 s. *Plan 2 : la caméra tourne vers le passage.*
4. **🎥 Plan** : une vue large, durée 2 s, zoom 70. *Plan 3.*

D'autres étapes : **🚶 Faire marcher** Link ou un personnage vers un point, **↪️ Faire tourner**, **🌑 Fondu au noir**,
**🎼 Musique**, **🔊 Son**, **⏳ Attendre**, faire apparaître ou disparaître un personnage.

Pour **voir** ta cinématique : la carte montre les caméras (bleu, numérotées) et ce qu'elles regardent (rouge) ;
**▶ Lire** déplace la caméra le long du trajet. **🌍 Aperçu 3D** ouvre le lieu en 3D avec le trajet (il faut l'onglet Monde 3D).

Pendant la cinématique Link ne bouge plus et des bandes noires apparaissent ; **Start** la passe (les drapeaux,
rubis et interrupteurs sont quand même appliqués).

## 3. Le journal

La page **🗺️ Journal des quêtes** montre tes événements en cases et des flèches « 🚩 drapeau » de celui qui le met vers
ceux qui en ont besoin. Clique sur une case pour l'éditer. En bas : la table des drapeaux (qui le met, qui l'utilise).

## 4. Compiler et jouer

**🔨 Compiler SoH** génère `scripts/quetes_auto.cpp` (réécrit à chaque fois : ne le modifie pas) et recompile.
Puis « Fabriquer » le mod (les messages sont ajoutés aux textes) et lance le jeu. Teste : parle à Bob sans rubis, avec 3 rubis.

## Limites et conseils

- **Téléporter** doit être la dernière action d'un événement.
- Les messages lancés hors conversation laissent Link libre de bouger.
- Pas d'action « donner un objet » ni « téléporter » dans une cinématique (Link est figé).
- Les personnages créés glissent (sans animation de marche) pendant une cinématique.
- « Une seule fois » consomme un drapeau (256 en tout, partagés avec les personnages et tes scripts : les tiens, prends-les bas : 0, 1, 2…, les automatiques descendent depuis 255).
- Les coordonnées de la carte sont celles du jeu : x vers la droite, z vers le bas de la carte, y la hauteur.
