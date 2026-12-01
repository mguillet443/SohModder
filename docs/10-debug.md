# 10. Tester vite : le lancement en debug

Pour tester une modif dans le Temple de l'Eau, pas besoin de jouer 10 heures ! Le **lancement en debug** démarre le jeu directement au bon endroit, avec l'équipement qui va bien.

## Comment faire

1. Va dans l'onglet **▶️ Jouer**, cadre **🐞 Lancer en debug**.
2. **Où ?** Tape un mot pour chercher (`temple`, `forêt`, `zora`…) et clique sur un lieu. Les lieux principaux, marqués ★, ont un nom en français. Les autres (plus de 1 500 entrées : chaque porte, chaque sortie) gardent leur nom technique anglais.
3. **Âge :** enfant ou adulte.
4. **Avancement :**

| Niveau | Ce que Link a |
|---|---|
| 0 — Tout début | rien, comme au début du jeu |
| 1 — Épée et bouclier | épée et bouclier Kokiri, lance-pierre, bâtons et noix Mojo, 4 cœurs |
| 2 — Les 3 pierres | + ocarina des fées, bombes, boomerang, les 3 pierres, 3 chants, magie, 6 cœurs |
| 3 — Adulte | + ocarina du temps, épée de légende, bouclier hylien, grappin, arc, 8 cœurs |
| 4 — Fin du jeu | la sauvegarde de debug de SoH : presque tous les objets |

5. **Heure :** pour tester de jour ou de nuit.
6. Clique sur **🐞 Fabriquer et lancer en debug**. Le mod est fabriqué, puis le jeu démarre directement à l'endroit choisi, sans écran titre.

## Bon à savoir

- **C'est une partie temporaire :** rien n'est sauvegardé.
- **L'avancement donne les objets et quelques étapes de l'histoire**, pas toute l'histoire. Certains personnages peuvent réagir comme au début du jeu, ou une cinématique se rejouer.
- **Les outils de développement de SoH**, si tu as coché la case, sont dans le menu de SoH (touche Échap ou F1), rubrique *Developer Tools*. Tu y trouves :
  - le *No Clip* pour traverser les murs ;
  - l'éditeur de sauvegarde, pour donner n'importe quel objet ;
  - un écran de téléportation.
- Le bouton normal **▶️ Fabriquer et jouer** redémarre sur l'écran titre habituel.
- Le lancement en debug a besoin du module `SohModderDebug` compilé dans ton SoH. C'est le cas sur ce PC.
