# Réglages de SoH, sauvegardes de test et paquet joueur

## ⚙️ Réglages de SoH
L'onglet lit et écrit `shipofharkinian.json` (dans le dossier de SoH) : caméra libre (Free Look), triches (cœurs et rubis infinis, traverser les murs, vitesse de Link, mode debug), fluidité, plein écran, langue, textes rapides, volumes.
- Ferme SoH avant d'enregistrer : il réécrit ce fichier en quittant. Une copie de secours (`.sohmod-date.bak`) est faite à chaque écriture.
- **📌 imposer** : le réglage est noté dans `reglages_soh.json` du projet (partagé par git). Il est appliqué automatiquement à chaque « Fabriquer et jouer » (si SoH est fermé).

## 💾 Sauvegardes de test (Outils)
Installe dans l'emplacement 1, 2 ou 3 une partie toute prête : début, après l'Arbre Mojo, adulte avec l'Épée de Légende, fin du jeu. Elles sont construites à partir d'une vraie sauvegarde existante (format JSON de SoH, `Save/fileN.sav`). L'ancienne partie est copiée dans `Save/secours_sohmod/`. « Garder ma partie » copie une sauvegarde dans `<projet>/sauvegardes/` pour la partager.
Les drapeaux d'événements sont approximatifs : vérifie dans le jeu.

## 📦 Paquet joueur (Outils)
Remplis la fiche (titre, auteur, version, description, captures : `fiche.json`) et fabrique `<titre>-<version>.zip` : le `.o2r`, un `LISEZMOI.txt` en français (installation, contenu, réglages conseillés avec leur menu dans SoH, avertissement si le mod a des scripts C++), `reglages_conseilles.json` et les captures.
