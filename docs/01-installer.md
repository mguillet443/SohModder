# 1. Installer et ouvrir SohModder

## Ce qu'il te faut

- **Ship of Harkinian**, déjà lancé au moins une fois. Au premier lancement, SoH transforme ta ROM en `oot.o2r` : SohModder a besoin de ce fichier.
- **Un logiciel de dessin** pour les textures. Pour du pixel art, n'importe lequel qui garde la transparence fait l'affaire :
  - **LibreSprite** ou **Pinta** (simples) : `flatpak install flathub com.github.libresprite.LibreSprite` ou `flatpak install flathub com.github.PintaProject.Pinta` ;
  - **GIMP** (complet) : `flatpak install flathub org.gimp.GIMP`.

  Ensuite, fais un clic droit sur un fichier `.png`, puis « Ouvrir avec », et choisis-le comme logiciel par défaut. Le bouton « Modifier cette texture » ouvrira alors ce logiciel.

## Lancer SohModder

Le plus simple : cherche **SohModder** dans le menu des applications.

Sinon, double-clique sur `SohModder.sh` dans le dossier `~/Documents/SohModder`.

## Créer ton mod

Au premier lancement, SohModder te propose de créer un mod :

1. Choisis (ou crée) un **dossier vide**, par exemple `~/Mods/mon_premier_mod`. Le nom du dossier devient le nom du mod.
2. SohModder cherche Ship of Harkinian tout seul. S'il ne le trouve pas, il te demande le dossier qui contient `soh.elf`.

La fenêtre a ensuite six onglets :

| Onglet | Pour quoi faire |
|---|---|
| 🎨 **Textures** | chercher une image du jeu, la voir, la redessiner |
| 💬 **Textes** | chercher un dialogue, le réécrire avec un aperçu de la bulle |
| 🧊 **Modèles 3D** | ouvrir un personnage ou un objet dans Blender et le déformer |
| 🗺️ **Scènes** | placer, déplacer, supprimer les acteurs (coffres, PNJ, ennemis) d'un lieu, sur une carte ou en 3D |
| 📜 **Scripts** | mini-éditeur pour changer le comportement du jeu (C++) |
| ▶️ **Jouer** | vérifier, fabriquer, lancer le jeu, ou **lancer en debug** à l'endroit de ton choix |

SohModder rouvre automatiquement ton dernier mod la fois suivante.

➡️ La suite : [ton premier mod](02-premiere-texture.md)
