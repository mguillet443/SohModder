# Tuto : régler les personnages (taille, vitesse, vie…)

Rends les Stalfos géants, les Skulltulas invisibles ou Link super rapide, **sans écrire une ligne de code**.

> Cette partie a besoin des **sources de SoH** sur ton PC (le dossier `sources_soh` de `sohmod.toml`),
> car les réglages sont compilés dans le jeu. Le reste du mod (textures, textes, modèles, scènes) n'en a pas besoin.
> Sans les sources, tu peux préparer les réglages mais le bouton de compilation est grisé.

## 1. Choisir un personnage

1. Ouvre l'onglet **👾 Personnages**.
2. Les ennemis courants sont en haut de la liste (Stalfos, Skulltula, Mojo Baba, Octorok, Keese, Like Like, Tektite, Cocotte…).
   Utilise la recherche pour les autres. Un ★ marque ceux que tu as modifiés.

## 2. Ce que tu peux régler

| Réglage | Effet |
|---|---|
| **Taille (×)** | 2 = géant, 0,5 = minuscule. La zone où on le touche ne change pas. |
| **Vitesse (×)** | 2 = deux fois plus vite, 0 = immobile. Très rapide, il peut traverser un mur. |
| **Points de vie** | Pour les ennemis. Quelques-uns (certains boss) utilisent leur propre vie et ignorent ce réglage. |
| **Invisible** | Il est toujours là (et peut te toucher), mais on ne le voit pas. |
| **Désactivé** | Il n'apparaît jamais. Prudence avec les portes et les PNJ de quête : tu pourrais bloquer le jeu. |

Pour **Link** (cadre du bas, valable pour tout le jeu) :

- **Vitesse de course (×)** et **Hauteur de saut (×)** ;
- **Cœurs au moins** : à chaque chargement de partie, Link a au minimum ce nombre de cœurs ;
- **Dégâts reçus ×** : 2 = il perd deux fois plus de vie à chaque coup.

## 3. Enregistrer et jouer

1. **💾 Enregistrer** : sauve tes réglages dans `personnages.json` et écrit le script `scripts/personnages_auto.cpp`.
   Ce fichier est **généré** : ne le modifie pas, il est réécrit à chaque enregistrement.
2. **▶️ Compiler et jouer** : SoH est recompilé (1 à 3 minutes), puis le jeu se lance.
   Si tu modifies un réglage plus tard, il faut recompiler : l'onglet Jouer te le rappelle.

## Remettre normal

**↩️ Remettre normal** annule les réglages du personnage choisi. Si tu ne règles plus rien, le script est supprimé.

## Pour les curieux

Le fichier `personnages_auto.cpp` est du C++ commenté : tu peux le lire pour apprendre, ou t'en inspirer
pour écrire tes propres scripts (voir [Tuto : écrire un script](09-scripts.md)).
