# 29. Travailler à plusieurs sur un mod

L'onglet **👥 Équipe** te permet de faire un mod à deux (ou plus) sans jamais ouvrir de terminal. Derrière, il utilise git (installe-le depuis https://git-scm.com si besoin) et un dépôt GitHub.

## 1. Partager ton mod (la première fois)
1. Sur github.com, crée un dépôt **vide** (bouton « New », ne coche rien) et copie son adresse.
2. Dans l'onglet Équipe, colle l'adresse, écris ton nom et ton e-mail, clique **🚀 Partager ce mod**.
3. Ton ami crée un projet vide dans SohModder, ouvre l'onglet Équipe, colle la même adresse et clique **🤝 Rejoindre**.

Ton dossier de SoH reste dans `sohmod.local.toml` : il n'est jamais partagé, chacun garde le sien.

## 2. Le quotidien
- En haut, une phrase résume tout : « À jour », « 3 changements à envoyer », « 2 nouveautés à récupérer ». SohModder vérifie les nouveautés tout seul toutes les 2 minutes.
- **⬇️ Récupérer** : prend le travail des autres, sans perdre le tien.
- **⬆️ Envoyer** : un message est proposé d'après tes changements (tu peux le modifier), puis tout part.
- Si un fichier que tu as modifié a aussi changé chez un autre, une alerte orange t'avertit : « Maxence modifie aussi cette texture ».
- **🕒 Historique** : qui a fait quoi et quand. Tu peux remettre **un fichier** tel qu'il était dans une version ancienne (ta version actuelle est gardée en `.copie`).

## 3. Quand vous avez modifié le même fichier
Un écran te demande de choisir :
- **Fichiers texte** (dialogues, .json, .cpp) : pour chaque passage, « garder le mien », « prendre le sien » ou « les deux ».
- **Images, sons, modèles 3D** (.png, .wav, .blend) : tu gardes une seule version ; l'autre est sauvegardée à côté en `.copie`.
- La liste des tâches se fusionne toute seule.
Le bouton « Annuler la récupération » remet tout comme avant. Rien n'est jamais perdu.

## 4. Les tâches
L'onglet **📋 Tâches** est un tableau à trois colonnes : à faire, en cours, fini. Crée une tâche (titre, qui, lieu ou fichier lié, commentaire), clique **✋ Je prends** pour te l'attribuer, et **glisse les cartes** d'une colonne à l'autre. Les tâches sont dans `equipe/taches.json` et arrivent chez les autres au prochain « Récupérer » (pense à « Envoyer » après avoir changé une tâche).

## 5. Si GitHub refuse l'envoi
Il ne sait pas qui tu es. Deux solutions : une **clé SSH** (adresse `git@github.com:...`) ou un **jeton** (« personal access token », adresse `https://...`). SohModder affiche une explication avec un lien vers l'aide de GitHub : https://docs.github.com/fr/authentication . Vérifie aussi que le propriétaire t'a ajouté comme collaborateur du dépôt.
