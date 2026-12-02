# Tuto : changer les musiques (10 min)

Tu peux faire trois choses : **changer un instrument dans une seule musique**, **remplacer toute une musique par ton morceau** (fichier audio), ou **mettre un MIDI** qui sera joué avec les instruments du jeu.

## 1. Changer un instrument pour une seule musique

1. Ouvre l'onglet **🎼 Musiques** et cherche la musique (`Kokiri`, `Zora`, `Ganon`…).
2. À droite, tu vois les **instruments** qu'elle utilise (flûte, harpe, percussions…). Double-clique sur une ligne pour **l'écouter**.
3. Clique **🎵 Remplacer pour cette musique seulement…** et choisis un fichier WAV, MP3, OGG ou FLAC.
   Prends un son **court et net** (une note de flûte, un « ding », un miaulement) : la musique va le rejouer pour chaque note, plus ou moins aigu.
4. **▶️ Écouter le mien** pour vérifier, puis **Jouer → Fabriquer et jouer**.

Les autres musiques ne changent pas, même si elles utilisent le même instrument (le message en orange te le rappelle).
Un instrument peut avoir plusieurs sons (notes graves, normales, aiguës) : remplace-les un par un pour tout changer.
**↩️ Remettre** annule.

## 2. Remplacer toute la musique par ton morceau

1. Choisis la musique, clique **📀 Remplacer toute la musique par un fichier…**.
2. Coche (ou pas) **la musique tourne en boucle**. Une musique de donjon doit boucler ; un jingle court, non.

Ton morceau est lu comme un disque : il ne suit plus l'action du jeu (pas de changement quand un ennemi arrive).
Les gros fichiers prennent de la mémoire (environ 4 Mo par minute en mono, le double en stéréo) : reste sous 5 minutes.

## 3. Mettre un MIDI (la vraie musique du jeu, avec les instruments du jeu)

Un fichier **MIDI** (`.mid`) contient des notes, pas du son. SohModder le transforme en **vraie partition du jeu** : c'est
le moteur audio d'Ocarina of Time qui la joue, avec ses instruments (flûte, hautbois, harpe, cordes, ocarina, orgue, cuivres,
percussions...). Ça sonne « Zelda », la boucle et les fondus du jeu fonctionnent, et le fichier reste tout petit.

1. Trouve un MIDI (ou fais-en un avec MuseScore, LMMS, FL Studio, un clavier...). Les MIDI « General MIDI » marchent le mieux.
2. Onglet **🎼 Musiques**, choisis la musique à remplacer, coche (ou pas) **la musique tourne en boucle**.
3. Clique **🎹 Remplacer par un fichier MIDI…**. Un message te dit la durée, le nombre de notes et de canaux, et les éventuels problèmes.
4. **▶️ Écouter mon MIDI** joue un aperçu **approximatif** (les mêmes sons, mais pas tout à fait le rendu du jeu : pas d'écho, pas
   la même enveloppe). Puis **Jouer → Fabriquer et jouer** pour l'entendre pour de vrai.
5. **↩️ Remettre la musique** remet celle d'origine.

Ce que SohModder fait tout seul :
- **Instruments** : chaque instrument MIDI (programme General MIDI) devient un instrument du jeu : piano -> piano du jeu,
  flûtes -> flûte, violon / cordes -> cordes, guitares -> guitare, basse -> basse, orgue -> orgue d'Hyrule, cuivres -> trompette /
  trombone / cor, ocarina (n°80) -> **l'ocarina**, etc.
- **Batterie** (canal 10) : grosse caisse, caisse claire, cymbales, toms (timbales), shaker... avec les percussions du jeu.
- **Volume, panoramique (gauche/droite), pitch bend, tempo** (même s'il change en cours de morceau) et **pédale de sustain** sont repris.
- **Boucle** : si ton MIDI contient des marqueurs de texte `loopStart` et `loopEnd` (ou `[` et `]`), la musique boucle entre les deux ;
  sinon elle reboucle depuis le début. Décoche « boucle » pour un jingle qui ne joue qu'une fois.

Limites à connaître :
- La console ne joue qu'environ **20 notes à la fois**, 4 notes par instrument et **16 canaux** : les accords trop gros, les canaux
  en trop et les notes en trop sont abandonnés (SohModder te prévient). Un MIDI simple sonne mieux qu'un MIDI de 40 pistes.
- Le temps est arrondi au centième de seconde environ (un « tick » de la séquence dure 6,5 ms) : c'est inaudible.
- Il n'y a pas d'instrument de voix, de guitare électrique ni de synthé dans le jeu : ils sont remplacés par le plus proche
  (voix -> « Aahs / Oohs », synthé -> « Crystal Synth », guitare -> guitare acoustique).
- Comme pour le fichier audio, la musique ne suit plus l'action du jeu (pas de changement quand un ennemi arrive).

Pour les curieux (réglages avancés dans `musiques/musiques.json`, clé `"midis"` -> `"reglages"`) : `instruments`
(`{"73": [banque, instrument]}` pour choisir un autre instrument pour un programme GM), `percussions`, `transposer` (demi-tons),
`volume` (%), `vitesse` (2.0 = deux fois plus vite), `canaux_coupes` (canaux MIDI à ne pas jouer), `reverb`, `debut_boucle` / `fin_boucle` (secondes).

## Si ça ne marche pas

- Pas de son : vérifie que tu as bien refabriqué le mod après ton changement.
- Le son est trop aigu ou trop grave : c'est normal pour un instrument, la musique le monte ou le descend selon les notes. Utilise un son enregistré sur une note moyenne.
- Ton MIDI sonne faux ou trop grave / aigu : un morceau écrit pour un autre instrument peut dépasser la tessiture de celui du jeu ; essaie `transposer` (en demi-tons) ou change le programme de l'instrument dans ton logiciel de musique.
- Des notes manquent : trop de notes en même temps (voir les limites ci-dessus). Simplifie les accords ou supprime des pistes.
