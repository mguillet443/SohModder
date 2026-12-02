# Tuto : créer ton propre personnage (qui parle, te suit, te donne un objet…)

On va fabriquer **Bob le Kokiri** : il te dit bonjour, il te suit partout et, quand tu as fini de lui parler, il te donne un rubis.
Ensuite on écrira un petit **script** pour qu'il dise autre chose la deuxième fois.

> Cette partie a besoin des **sources de SoH** sur ton PC (le dossier `sources_soh` de `sohmod.toml`) : un personnage
> est un petit programme compilé dans le jeu (1 à 3 minutes). Sans les sources, tu peux préparer ton personnage mais
> pas le compiler.

## 1. Créer Bob

1. Ouvre l'onglet **🧙 Créer un personnage**.
2. Clique sur **➕ Nouveau personnage** et écris `Bob le Kokiri`.
3. **Apparence** : choisis « Un personnage du jeu ». Dans la liste, tape `km1` dans « Chercher » et clique sur `gKm1Skel`
   (c'est le Kokiri). SohModder propose tout seul des animations : garde « gKokiriIdleAnim » pour **Au repos**.
   *(Le jeu n'a pas d'animation de marche pour les Kokiris : « Quand il marche » peut rester « (aucune) », Bob glissera
   sans bouger les jambes. Tu peux aussi essayer d'autres animations de la liste.)*
4. **Taille et collision** : laisse comme c'est. Le *rayon* et la *hauteur* de collision forment le cylindre qui empêche
   Link de traverser Bob (100 = environ 1 mètre).

## 2. Ce que Bob fait

Dans « 3. Ce qu'il fait », coche :

- ✅ **Parler quand on lui parle** et **Regarder Link** (déjà cochés) ;
- ✅ **Suivre Link** ;
- ✅ **Donner un objet après avoir parlé**, puis choisis **Objet donné : Rubis bleu (5)**.

*Vitesse* règle la vitesse de marche (2 = un petit trot). *Points de vie* et *Dégâts* ne servent que pour un ennemi.

## 3. Ses dialogues

À droite, écris dans la zone de texte :

```
Salut Link ! Je m'appelle Bob.
Tiens, un petit cadeau pour toi !
```

L'**aperçu** montre les bulles comme elles apparaîtront dans le jeu (retours à la ligne automatiques, une nouvelle
bulle toutes les 3 lignes, ou quand tu laisses une ligne vide). Tu peux utiliser les codes de l'onglet Textes
(`{COLOR:RED}mot{COLOR:DEFAULT}`…, voir la page 5).

Avec **➕ Ajouter**, tu ajoutes un « Dialogue 2 » : ajoutons « Tu es de retour ! Ça fait plaisir. ». SohModder choisit tout
seul un numéro de message libre et l'écrit dans les textes (français, anglais et allemand).

Clique sur **💾 Enregistrer**.

## 4. Le placer dans le jeu

1. Clique sur **📍 Placer dans une scène**, choisis `Forêt Kokiri (spot04)`.
   Bob est posé juste devant l'endroit où Link arrive. (Tu pourras le déplacer dans l'onglet 🗺️ Scènes : cherche
   « Personnage créé » dans la liste des acteurs. Le champ *params* est le numéro de ton personnage.)
2. Clique sur **▶️ Compiler et jouer**. Attends la fin de la compilation : le jeu démarre dans la forêt, Bob est devant toi.

Parle-lui avec **A** : il dit sa phrase, puis te donne le rubis. Marche : il te suit.

## 5. Modifier son script : « la 2e fois, il dit autre chose »

1. Clique sur **✏️ Modifier le script**. L'onglet **📜 Scripts** s'ouvre sur `bob_le_kokiri.cpp`.
   Ce fichier est **à toi** : SohModder ne le réécrit jamais (alors que les fichiers `*_auto.cpp` sont générés).
2. Dans `bob_le_kokiri_quand_on_lui_parle`, écris :

```cpp
void bob_le_kokiri_quand_on_lui_parle(Perso* moi) {
    if (fois_parle(moi) >= 2) {
        dire(moi, 2);            // le « Dialogue 2 » de la liste
    }
}
```

3. **▶️ Compiler et jouer** (dans l'onglet Scripts) : la première fois il dit son dialogue 1, ensuite le dialogue 2.

### Les 4 fonctions de ton script

| Fonction | Quand elle est appelée |
|---|---|
| `…_quand_il_apparait(moi)` | une fois, quand Bob apparaît dans la scène |
| `…_a_chaque_image(moi)` | 20 fois par seconde |
| `…_quand_on_lui_parle(moi)` | quand Link lui parle (A) |
| `…_quand_il_meurt(moi)` | quand il meurt (ennemis) |

### Les fonctions françaises (`moi` = ton personnage)

| Fonction | Ce qu'elle fait |
|---|---|
| `dire(moi, 2)` | dit le dialogue n°2 de ta liste |
| `donner(moi, GI_RUPEE_RED)` | donne un objet à Link |
| `jouer_animation(moi, "repos")` | lance une animation (les noms donnés dans l'onglet) |
| `aller_vers_link(moi, 2.0f)` | avance vers Link (à mettre dans `a_chaque_image`) |
| `aller_vers(moi, x, z, 2.0f)`, `arreter(moi)` | avancer vers un point, s'arrêter |
| `regarder_link(moi)`, `tourner(moi, 90.0f)` | se tourner |
| `distance_link(moi)` | distance à Link (100 = environ 1 mètre) |
| `fois_parle(moi)` | combien de fois Link lui a parlé (gardé dans la sauvegarde) |
| `drapeau(n)` / `mettre_drapeau(n)` | mémoire « oui / non » numérotée de 0 à 255, gardée dans la sauvegarde |
| `memoire(moi, 0)` / `mettre_memoire(moi, 0, 5)` | 4 petits nombres à lui (cases 0 à 3) |
| `vie(moi)`, `mettre_vie(moi, 5)`, `disparaitre(moi)` | points de vie, disparaître |
| `placer(moi, x, y, z)`, `changer_taille(moi, 2.0f)`, `jouer_son(moi, NA_SE_…)` | téléporter, grandir, faire un bruit |

Tu peux aussi appeler les fonctions de SoH : `Rupees_ChangeBy(10)`, `Health_ChangeBy(gPlayState, 0x10)`…
(voir la page 9 sur les scripts). La liste complète est dans `scripts/sohmod_perso_api.h`.

Exemple : Bob ne te suit que si tu as parlé à quelqu'un d'autre (le drapeau 5) :

```cpp
void bob_le_kokiri_a_chaque_image(Perso* moi) {
    if (drapeau(5) && distance_link(moi) > 80.0f) {
        aller_vers_link(moi, 2.5f);
    }
}
```

## 6. Un personnage fait dans Blender

Dans « Apparence », choisis **Un modèle que je dessine dans Blender** et clique sur **🎨 Modeler dans Blender**.
Blender s'ouvre avec un petit corps et une tête. Modèle autour du centre, **pieds sur le sol (Z = 0), face vers -Y**.
Le cylindre en fil de fer a la taille de Link. Pour une texture : matière → *Couleur de base* → *Image*
(sans image, c'est la couleur de la matière qui est utilisée). **Ctrl+S** exporte ; le modèle est transformé en
display list quand tu fais « Compiler et jouer » ou « Fabriquer ». Vise moins de 1500 triangles.
Un modèle Blender n'a pas d'animation : il est statique (il peut se déplacer, tourner, mais ses membres ne bougent pas).

## 7. Un ennemi

Coche **C'est un ennemi** : il poursuit Link quand il est à moins de 5 mètres, le blesse au contact
(*Dégâts*, en demi-cœurs), et perd des points de vie quand Link le frappe. À sa mort, `…_quand_il_meurt` est appelée.
Un ennemi créé ainsi est un acteur « PNJ » pour le jeu : la salle ne se « vide » pas quand il meurt, et il ne compte pas
dans les statistiques des ennemis battus.

## 8. Ajouter un script à un personnage du jeu

Dans l'onglet **👾 Personnages**, choisis un personnage (par exemple un Kokiri) et clique sur
**📜 Ajouter un script à ce personnage du jeu** : SohModder crée `scripts/en_ko_script.cpp` avec les mêmes 4 fonctions
(`quand_il_apparait`, `a_chaque_image`, `quand_on_lui_parle`, `quand_il_meurt`) pour **tous** les Kokiris de la scène.
Là, `moi` est un `Actor*` et `dire(moi, 0x1001)` prend un numéro de message du jeu (onglet Textes).

## Comment ça marche (pour les curieux)

- Un seul acteur, **SohModPerso**, est ajouté à SoH quand le jeu démarre (`ActorDB::Instance->AddEntry`). Son numéro est
  fixe (le premier libre après ceux de SoH), donc ton personnage est un acteur normal dans les scènes ; son paramètre
  (*params*) est le numéro de ton personnage. Il ne dépend d'aucun objet du jeu : il marche dans toutes les scènes.
- Les squelettes et animations sont désignés par leur chemin dans le jeu (`__OTR__objects/object_km1/gKm1Skel`).
- Fichiers : `personnages_crees/<nom>.json` (réglages), `personnages_crees/<nom>.cpp` (ton script, jamais écrasé),
  `scripts/personnages_crees_auto.cpp`, `scripts/sohmod_commun_auto.cpp`, `scripts/sohmod_perso_api.h` (générés).

## Si ça ne marche pas

- **Rien ne se passe / le jeu plante au lancement** : tu as ajouté un personnage dans une scène mais le jeu lancé n'a pas
  été recompilé. Fais « Compiler et jouer » (le jeu ne connaît le personnage que s'il est compilé dedans).
- **Bob est invisible ou tout noir** : le squelette a besoin d'une texture spéciale (yeux, bouche) que le jeu choisit
  lui-même ; ces parties sont alors transparentes. Essaie un autre squelette.
- **Il est tordu** : choisis une animation « Au repos » qui va avec le squelette (celles de la liste sont compatibles).
- **Erreur de compilation** : double-clique sur l'erreur dans l'onglet Scripts pour aller à la ligne.
