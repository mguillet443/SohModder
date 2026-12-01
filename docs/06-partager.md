# 6. Partager ton mod

## Ce qu'il faut envoyer

Seulement le fichier **`<nom du mod>.o2r`**. Tu le trouves dans le dossier de ton mod (bouton « Dossier du mod »), après avoir cliqué sur « Fabriquer le mod ».

Il ne contient que **tes modifications**, jamais le jeu : il est léger, et tu peux le partager sans partager la ROM.

## Ce que doit faire la personne qui le reçoit

1. Avoir Ship of Harkinian avec **sa propre ROM** (chacun doit avoir la sienne).
2. Mettre le fichier `.o2r` dans le dossier **`mods`** de SoH :
   - sur Linux, à côté de `soh.elf` (ou dans `~/.local/share/soh/mods/` selon l'installation) ;
   - sur Windows, dans le dossier de SoH, sous-dossier `mods`.
3. Lancer SoH : les mods du dossier `mods` sont chargés automatiquement.

## Version du jeu

Les **textures** fonctionnent quelle que soit la ROM utilisée.

Pour les **dialogues**, il faut que la personne joue dans la **même langue** que celle que tu as modifiée (fichier `textes/fra.txt` = français, etc.).

## Plusieurs mods en même temps

SoH charge tous les `.o2r` du dossier `mods`. Si deux mods modifient la même chose, c'est le dernier chargé qui gagne. Pour éviter les surprises, ne mélange pas deux mods qui touchent aux mêmes personnages ou aux mêmes dialogues.

## Sauvegarder ton travail

Le dossier de ton mod contient tout ton travail (`textures/`, `textes/`). Copie-le, mets-le sur une clé ou sur GitHub : avec ce dossier, tu peux tout refabriquer.

Le dossier `original/` contient des extraits du jeu pour t'inspirer. Il n'est jamais inclus dans le mod, et tu peux le supprimer.
