# SohModder

Outil pour modder **Ship of Harkinian** (le portage PC d'Ocarina of Time) sans toucher au code du jeu.
Un mod est un simple dossier : tu y mets des PNG et des textes, l'outil fabrique le fichier `.o2r`
et l'installe dans `SoH/mods/`.

## Le plus simple : l'application

Cherche **SohModder** dans le menu des applications, ou double-clique sur `SohModder.sh`. Tout se fait avec des boutons :
- **🎨 Textures :** chercher une image, la voir, la redessiner.
- **💬 Textes :** réécrire les dialogues, avec un aperçu des bulles.
- **🧊 Modèles 3D :** ouvrir un modèle dans Blender (déjà posé et texturé), le déformer, Ctrl+S, et c'est dans le mod.
- **🗺️ Scènes :** carte vue du dessus de chaque salle, acteurs à déplacer/ajouter/supprimer, ou en 3D dans Blender (map + acteurs).
- **✨ Créer une scène :** construis un lieu entier dans Blender (outils sol/mur/escalier, textures du jeu, acteurs, éclairage auto) et teste-le en un clic.
- **📜 Scripts :** mini-éditeur C++ avec des modèles commentés, coloration, compilation et erreurs cliquables.
- **▶️ Jouer :** fabriquer le mod et lancer le jeu, ou **lancer en debug** dans n'importe quelle zone, avec l'âge, l'avancement et l'heure voulus.

👉 **Tutos pas à pas : [docs/README.md](docs/README.md)**, aussi accessibles avec le bouton « 📖 Tutos et aide » de l'application.

## Installation

```sh
cd ~/Documents/SohModder
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

`SohModder.sh` le fait tout seul au premier lancement. Il faut aussi avoir lancé SoH une fois, pour qu'il ait créé `oot.o2r` à partir de ta ROM.

## En ligne de commande (pour les scripts)

### Démarrer un mod

```sh
./sohmod.py nouveau ~/mods/monmod --soh ~/Documents/Zelda/soh/build-cmake/soh --sources ~/Documents/Zelda/soh
cd ~/mods/monmod
```

- `--soh` : le dossier qui contient `soh.elf` et `oot.o2r`.
- `--sources` (facultatif) : les sources de SoH. Elles servent à retrouver les palettes des textures en couleurs indexées (ci4/ci8).

## Commandes

| Commande | Ce que ça fait |
|---|---|
| `./sohmod.py lister object_link_boy` | liste les ressources du jeu dont le chemin contient le filtre (`--type Texture` pour filtrer) |
| `./sohmod.py textures do_action_static` | extrait les textures en PNG dans `original/`, pour regarder |
| `./sohmod.py textures object_link_boy/gLinkAdultEyes --modifier` | les extrait directement dans `textures/`, prêtes à modifier |
| `./sohmod.py textes --langue fra` | extrait tous les textes dans `textes/fra.txt` |
| `./sohmod.py verifier` | vérifie le projet (tailles, formats, codes de texte) sans rien écrire |
| `./sohmod.py paquet` | fabrique `<nom>.o2r` et l'installe dans `SoH/mods/` |
| `./sohmod.py jouer` | `paquet`, puis lance SoH |

Toutes les commandes s'utilisent depuis le dossier du projet. Sinon, ajoute `-p chemin/du/projet`.

## Textures

- Garde **le même nom de fichier**. Il contient le chemin de la ressource et le format N64, par exemple `objects/object_link_boy/gLinkAdultEyesOpenTex.ci8.png`.
- Garde **la même taille**.
- Formats `ci4` et `ci8` (couleurs indexées) : garde le PNG en mode indexé. Tu peux changer la palette, elle sera exportée elle aussi. Attention, plusieurs textures partagent souvent la même palette.
- Les formats `ia4`, `ia8`, `i4` et `i8` sont en niveaux de gris. C'est le jeu qui les colorise.

## Textes

`textes/fra.txt` contient un bloc par message :

```
=== 0x1000 BLACK VARIABLE
{UNSKIPPABLE}{COLOR:LIGHTBLUE}Salut! Moi c'est {COLOR:RED}Navi{COLOR:LIGHTBLUE}!
Deuxième ligne.
{BOX_BREAK}
Bulle suivante, avec le prénom du joueur : {NAME}
```

- Une bulle fait **4 lignes de ~32 caractères** au maximum.
- Couleurs : `DEFAULT RED BLUE LIGHTBLUE PURPLE YELLOW BLACK ADJUSTABLE`.
- Boutons : `[A] [B] [Z] [C-Up] [C-Down] [C-Left] [C-Right] [L] [R] [D-Pad]`.
- Les accents français sont gérés. Les caractères `«`, `»` et `œ` n'existent pas dans le jeu.
- **Ne garde que les messages que tu modifies** : les autres restent ceux du jeu.

## Avancé

Tout fichier placé dans `brut/<chemin>` est copié tel quel dans le mod. C'est utile pour une ressource déjà au format SoH.

## Limites actuelles et idées

- [x] Modèles 3D : on peut déplacer les sommets existants (pas en ajouter ni en supprimer).
- [x] Scènes : placer, retirer et déplacer des acteurs (PNJ, coffres, ennemis)
- [ ] Portes entre salles, points d'arrivée, collisions
- [ ] Ajouter de la géométrie (réécrire les display lists)
- [ ] Sons et musiques
