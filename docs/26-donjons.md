# Tuto : fabriquer un donjon avec des briques

Tu vas faire un petit donjon de **3 salles** : une clé dans la salle 1, une porte verrouillée, un interrupteur qui ouvre une
porte à barreaux, et un coffre de grosse clé dans la dernière salle. Tu n'as besoin de connaître aucun numéro : SohModder
choisit les numéros de drapeaux tout seul.

Il faut avoir les sources de SoH (comme pour « Mes lieux »).

## 1. Un lieu à 3 salles

1. Onglet **Mes lieux** : crée un lieu (par exemple « Donjon »), puis **Ouvrir dans Blender**.
2. Une salle = une collection. Clique sur **Nouvelle salle** (panneau SohModder, touche N) deux fois : tu as Salle 1, 2 et 3.
   Pose un sol dans chaque salle (boutons Sol / Mur / Bloc du panneau) et laisse un trou de 2 à 3 m de large dans le mur entre deux salles.
3. Garde l'**Entrée** (départ de Link) dans la salle 1.

## 2. Poser les briques

Panneau SohModder, section **🏰 Donjon**. Choisis une brique dans la liste, puis :

- **Poser au clic** : chaque clic gauche sur le sol pose la brique. `R` la tourne de 45°, `Entrée` ou `Échap` termine.
- **Poser au curseur 3D** : pose la brique là où est le curseur.

Les briques composées (« Interrupteur + porte ») posent leurs éléments déjà reliés : ils ont le même numéro, le même nom de
groupe `[B3]` et une ligne colorée les relie.

| Pour faire... | Brique | Où la poser |
|---|---|---|
| Une clé | **Coffre à petite clé** | Salle 1 |
| Une porte verrouillée | **Porte verrouillée (petite clé)** | Dans le trou du mur entre salle 1 et 2. Choisis « Salle derrière » = Salle 1, pose-la en ayant la collection Salle 2 active : la flèche pointe vers la salle 2 |
| Une énigme | **Interrupteur + porte** | Salle 2 (porte dans le trou vers la salle 3, « Salle derrière » = Salle 3) |
| La grosse clé | **Coffre de la grosse clé** | Salle 3 |
| La fin | **Fin du donjon : cœur** | Salle 3 |

Autres briques : porte du boss (grosse clé), carte et boussole, bloc + interrupteur + porte, cristal + porte, torches +
coffre qui apparaît, interrupteur + coffre, rocher à bombe + porte, salle à vider + porte (ou + coffre), bloc, plateforme, échelle.

Important :

- La **collection active** (clic sur son nom dans la liste de gauche) décide de la salle de la brique.
- Une **porte** est un passage entre deux salles : « Salle derrière » est l'autre salle, la flèche pointe vers la salle active.
  La porte du boss ne s'ouvre que depuis le côté de la flèche : fais pointer la flèche vers la salle d'où le joueur arrive.
- Les barreaux « salle à vider » se ferment dans la salle où pointe la flèche, tant qu'il reste un ennemi. Il faut au moins un ennemi.
- Les torches : les 3 doivent brûler en même temps. Link doit avoir de quoi les allumer (bâton Mojo allumé, flèche de feu).
- Fais **Ctrl+S** : Blender exporte le lieu.

## 3. Vérifier

Onglet **🏰 Donjons** : choisis ton lieu.

- **Briques posées** : la liste de tout ce que tu as posé, avec le numéro de drapeau de chacun.
- **Énigmes** : « qui ouvre quoi », par exemple `Interrupteur au sol 2 (Salle 2) -> Porte à barreaux 2 (Salle 3) [drapeau 2]`.
- **Vérifications** : ❌ erreur, ⚠ attention, ✅ tout va bien. SohModder « joue » ton donjon dans sa tête et signale :
  une porte à clé sans clé accessible avant elle, une porte du boss sans coffre de grosse clé, plus de portes que de clés
  (ou l'inverse), un interrupteur qui ne commande rien, une porte qui ne s'ouvrira jamais, deux lieux dans le même casier de
  scène qui se marchent dessus.

**Ouvrir dans Blender** rouvre le lieu pour corriger. **Actualiser** relit le dernier Ctrl+S.

## 4. Les clés : ce qu'il faut savoir

Le jeu compte les petites clés **par donjon** : `dungeonKeys[mapIndex]`. Pour les lieux du mod, SohModder écrit lui-même ce
numéro (17 ou 18, deux cases que le vrai jeu n'utilise pas) quand Link arrive dans un lieu qui a des clés. Conséquences :

- Deux lieux du mod avec des clés se partagent ces deux cases : au-delà de deux « donjons », les clés se mélangent.
  Un donjon = un lieu (plusieurs salles), pas un lieu par salle.
- Les clés ramassées restent dans la sauvegarde : une clé non utilisée sera encore là à la prochaine visite.
- Le compteur de clés **n'apparaît pas à l'écran** (le jeu ne l'affiche que dans ses vrais donjons). La carte et la boussole
  sont bien « obtenues » mais n'affichent aucune mini-carte.
- Les drapeaux (interrupteurs, coffres ouverts) sont gardés par casier de scène : deux lieux dans le même casier partagent
  les leurs (l'onglet te prévient). 62 interrupteurs et 20 coffres au maximum par casier.
- Le téléporteur bleu de fin de donjon n'est pas proposé : sa destination est écrite en dur dans le jeu. Utilise le cœur de fin
  et une **Zone de sortie** (panneau Blender, « Entrées et sorties »).

Pense à **construire le mod** (le script `scripts/lieux_auto.cpp` est mis à jour tout seul) puis **recompiler SoH**.
