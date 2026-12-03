# Modder Ship of Harkinian — tutos

SohModder te permet de modifier les **textures** (images), les **dialogues**, les **modèles 3D** (avec Blender) et le **comportement du jeu** (scripts) d'Ocarina of Time dans Ship of Harkinian, sans taper une seule commande. Ton mod est un dossier sur ton PC. Un bouton le transforme en fichier `.o2r`, que SoH charge au démarrage.

## Par où commencer

0. [Se repérer dans SohModder](00-interface.md) : barre latérale, recherche Ctrl+K, raccourcis, mode sombre

1. [Installer et ouvrir SohModder](01-installer.md) (5 min)
2. [Tuto : ton premier mod, changer les yeux de Link](02-premiere-texture.md) (10 min)
3. [Tuto : réécrire un dialogue](03-dialogues.md) (10 min)
4. [Trouver la bonne texture](04-trouver-les-textures.md) : quel nom pour quel personnage, menu ou décor
5. [Tous les codes des dialogues](05-codes-texte.md) : couleurs, boutons, choix, nom du joueur…
6. [Partager ton mod](06-partager.md)
7. [Problèmes fréquents](07-problemes.md)
8. [Tuto : déformer un modèle 3D dans Blender](08-modeles-3d.md) (15 min)
9. [Tuto : écrire un script (changer le comportement du jeu)](09-scripts.md) (15 min)
10. [Tester vite : le lancement en debug](10-debug.md) (démarrer n'importe où, avec l'équipement voulu)
11. [Tuto : modifier une scène (coffres, PNJ, ennemis, map)](11-scenes.md)
12. [Tuto : créer ta propre scène dans Blender](12-creer-une-scene.md)
13. [Tuto : changer les sons du jeu](13-sons.md) (10 min)
14. [Tuto : mettre n'importe quelle image à la place d'une texture, et la voir en 3D](14-importer-une-image.md) (5 min)
15. [Tuto : modifier une animation (faire lever le bras de Link)](15-animations.md) (10 min)
16. [Tuto : changer les musiques (un instrument ou un morceau entier)](16-musiques.md) (10 min)
17. [Tuto : régler les personnages (taille, vitesse, vie, Link)](17-personnages.md) (5 min, demande les sources de SoH)
18. [Tuto : créer ton propre personnage (qui parle, te suit, te donne un objet, avec ses scripts)](18-creer-un-personnage.md) (20 min, demande les sources de SoH)
19. [Tuto : modifier un lieu du jeu en 3D (arbres, maison, coffre) avec l'onglet Monde 3D](19-monde-3d.md) (15 min)
20. [Tuto : construire un monde entier (un village, une forêt et un donjon de 3 salles reliés) avec l'onglet Mes lieux](20-un-monde-entier.md) (30 min, demande Blender et les sources de SoH)
21. [Tuto : des quêtes et des cinématiques sans code (Bob demande 3 rubis, puis ouvre un passage)](21-quetes-et-cinematiques.md) (25 min, demande les sources de SoH)
22. [Tuto : modifier le vrai code d'un objet du jeu (cocottes géantes)](22-code-des-objets.md) (15 min, demande les sources de SoH)
29. [Travailler à plusieurs sur un mod (git sans terminal, tâches d'équipe)](29-travailler-a-plusieurs.md) (10 min, demande un compte GitHub)
23. [Réglages de SoH, sauvegardes de test, paquet joueur](23-reglages-et-partage.md)
25. [Objets, boutiques et ennemis sur mesure (variantes d'objets, étagères et prix, ennemis personnalisés)](25-objets-boutiques-ennemis.md) (15 min, demande les sources de SoH)
28. [Tuto : changer le ciel et la lumière d'un lieu, filtrer les textures, enregistrer ta voix](28-ciel-filtres-micro.md) (20 min)
26. [Tuto : fabriquer un donjon avec des briques (clés, portes, interrupteurs, torches, coffres)](26-donjons.md) (20 min, demande les sources de SoH)
27. [Tuto : des conversations à choix (arbres de dialogue) et des chants d'ocarina inventés](27-dialogues-et-ocarina.md) (25 min, demande les sources de SoH)
24. [Tester et vérifier ton mod : journal du jeu expliqué, captures, « Vérifier mon mod », revue des lieux](24-tester-et-verifier.md) (10 min)

## Le principe en 30 secondes

```
   le jeu (oot.o2r)  ──►  SohModder  ──►  ton mod (dossier)  ──►  mon_mod.o2r  ──►  SoH/mods/
                          tu choisis      tu dessines /          « Fabriquer »      SoH le charge
                          quoi changer    tu écris
```

- Tu ne modifies **jamais** le jeu d'origine. Ton mod contient seulement ce que tu as changé, et le reste vient du jeu.
- Pour annuler une modification, il y a un bouton « Annuler ma modif » pour les textures et « Remettre le texte du jeu » pour les dialogues.
