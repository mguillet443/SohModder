# 24. Tester et vérifier ton mod

Trois outils pour trouver ce qui ne va pas **avant** (ou juste après) avoir lancé le jeu.

## 📋 Journal et captures (onglet du même nom)

SoH écrit tout ce qui lui arrive dans un fichier, le **journal** (`logs/Ship of Harkinian.log`, dans le dossier de SoH). L'onglet le suit **en direct** pendant que tu joues.

- Choisis « Problèmes » (par défaut) pour ne voir que les avertissements ⚠️ et les erreurs ❌. « Cacher le bruit habituel » enlève les messages que SoH écrit à chaque démarrage et qui ne sont pas graves.
- Les lignes avec 💡 ont une **explication en français** : clique dessus. Quand c'est possible, un bouton **« Aller à… »** t'emmène dans le bon onglet (Textures, Textes, Scènes, Mes lieux…).
- Cas expliqués : ressource introuvable (avec le dossier du mod à regarder), type de ressource inconnu, scène qui ne charge pas, modèle ou animation cassé, mod fabriqué pour une autre version de la ROM, acteur inconnu, collision trop lourde (écran gris), plantage, fichiers `sohmod_debug.json` et `sohmod_lieu.json` illisibles.
- **📸 Capture du jeu** : photographie uniquement la fenêtre de SoH (pas ton écran entier) et la range dans le dossier `captures/` du mod. Elle apparaît dans la galerie (double-clic pour l'ouvrir). Il faut que le jeu tourne. Sous Linux il faut `wmctrl` et `imagemagick` ; sous Windows c'est automatique.

### Recharger le mod sans quitter le jeu ?

**Non, ce n'est pas possible proprement.** SoH ouvre ses fichiers `.o2r` une seule fois, au démarrage, et aucune commande de sa console ne les relit. La commande `reload` de la console ne recharge que le lieu actuel, avec les anciennes ressources gardées en mémoire : tes changements n'apparaissent pas.

Le plus proche : **🔄 Refabriquer et relancer au même endroit**. SohModder ferme SoH, refabrique le mod, et relance le jeu directement dans le lieu de ton dernier « lancement en debug » (avec le même âge, niveau et heure). Si tu n'as jamais lancé en debug, fais-le une fois (voir [le chapitre 10](10-debug.md)).

## 🩺 Vérifier mon mod (Outils)

Clique sur **Vérifier mon mod** : SohModder passe tout ton mod en revue (sans lancer le jeu) et affiche une liste classée par gravité : ❌ ça va casser, ⚠️ ça risque de mal s'afficher, 💡 bon à savoir. Clique sur une ligne pour lire l'explication. Une 🔧 veut dire que **« Réparer »** sait corriger tout seul (« Tout réparer » les fait tous). Double-clic = aller à l'onglet concerné.

| Domaine | Ce qui est vérifié | Réparation automatique |
|---|---|---|
| Textures | nom/format du fichier, chemin inexistant dans le jeu (avec le bon chemin proposé), taille, format | renommer, redimensionner / convertir |
| Textes | caractères impossibles (œ, « », …), codes inconnus, bulles de plus de 4 lignes, lignes trop larges, numéros inconnus ou en double | remplacer les caractères, couper les bulles |
| Sons | nom qui n'existe pas dans le jeu, format (mono, fréquence) | renommer, reconvertir |
| Modèles | modifications orphelines, ressources inconnues, trop de triangles | mettre de côté l'orpheline |
| Lieux | jamais exporté, pas de départ, sortie sans destination, trop de triangles, collision > 8191 sommets, acteur inconnu | relier la sortie à la Forêt Kokiri |
| Scènes | acteurs avec un numéro inconnu | retirer ces acteurs |
| Projet | tous les avertissements de la fabrication, y compris « ❌ sommets de collision » | |

## 🔍 Revue du jeu (Outils)

Un tableau de **tous les lieux du jeu** (noms français) et de tes lieux, avec ce que le mod y change : acteurs ajoutés ou retirés, décors, géométrie, sorties, textures de la scène. Par défaut, seuls les lieux modifiés sont montrés ; décoche la case pour tout voir. Clique sur « Actualiser » pour lire le jeu. **Double-clic** sur un lieu : il s'ouvre dans Monde 3D (ou dans Mes lieux si c'est le tien) ; les boutons permettent de choisir Scènes ou Monde 3D. Les dialogues liés à un lieu ne sont pas détectables automatiquement : ils ne sont pas dans le tableau.
