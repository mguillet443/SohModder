# 3. Tuto : réécrire un dialogue

On va changer la toute première phrase de Navi quand elle réveille Link.

## Étape 1 : trouver le dialogue

1. Va dans l'onglet **💬 Textes**.
2. Choisis la **langue** : `fra` (français), `nes` (anglais) ou `ger` (allemand). Il faut modifier la langue dans laquelle tu joues : par défaut, le jeu est en anglais (`nes`).
3. Dans « Chercher », tape **des mots du dialogue** (`enfin debout`) ou **son numéro** (`1000`).
4. Clique dessus. Le texte s'affiche dans l'éditeur, et l'**aperçu** montre les bulles telles qu'elles apparaîtront dans le jeu.

## Étape 2 : comprendre ce que tu vois

```
{UNSKIPPABLE}{COLOR:LIGHTBLUE}Haa... Enfin debout!
Moi c'est {COLOR:RED}Navi{COLOR:LIGHTBLUE} la fée!{COLOR:DEFAULT}{BOX_BREAK}
{UNSKIPPABLE}{COLOR:LIGHTBLUE}Le très vénérable Arbre Mojo m'a
désignée pour être ta {COLOR:RED}partenaire{COLOR:LIGHTBLUE}!
```

- Le texte normal s'affiche tel quel.
- Un **retour à la ligne** dans l'éditeur, c'est un retour à la ligne dans la bulle.
- Ce qui est **entre accolades `{…}`** est un *code* : il ne s'affiche pas, mais fait quelque chose.
  - `{COLOR:RED}` : la suite est en rouge.
  - `{BOX_BREAK}` : bulle suivante (le joueur appuie sur A).
  - `{UNSKIPPABLE}` : le joueur ne peut pas passer la bulle avec B.

La liste complète est dans [les codes des dialogues](05-codes-texte.md). Les boutons au-dessus de l'éditeur insèrent les plus utiles : couleurs, nom du joueur, nouvelle bulle, boutons de la manette.

## Étape 3 : écrire

Remplace par exemple la première bulle par :

```
{UNSKIPPABLE}{COLOR:LIGHTBLUE}Debout là-dedans, {NAME}!
Il est midi passé!{COLOR:DEFAULT}{BOX_BREAK}
```

`{NAME}` affiche le prénom que le joueur a choisi.

### Les 3 règles des bulles

1. **4 lignes maximum par bulle.** Au-delà, utilise `{BOX_BREAK}` pour passer à une bulle suivante.
2. **Environ 32 caractères par ligne.** L'aperçu surligne en rouge ce qui dépasse.
3. **Garde les codes de fin** comme `{TEXTID:…}`, `{EVENT}`, `{TWO_CHOICE}`… Ils enchaînent le dialogue suivant, déclenchent une action ou affichent un choix. Si tu les supprimes, la scène peut se bloquer.

Les messages d'erreur sous l'aperçu t'avertissent quand un caractère n'existe pas dans le jeu (`«`, `œ`, emojis…) ou quand une ligne est trop longue.

## Étape 4 : enregistrer et tester

1. Clique sur **💾 Enregistrer dans mon mod**. Le dialogue prend une ★.
2. Va dans **▶️ Jouer**, puis **Fabriquer et jouer**.
3. Lance une **nouvelle partie** dans la bonne langue : Navi a changé de discours. 🎉

## Astuces

- **Revenir au texte d'origine :** bouton **↩️ Remettre le texte du jeu**.
- **Voir tout ce que tu as modifié :** coche « seulement mes textes modifiés ».
- **Dialogues avec choix (Oui/Non) :** les réponses sont les dernières lignes, juste après `{TWO_CHOICE}`. Tu peux les renommer, mais garde le même nombre de lignes.
- **Où sont les dialogues d'un personnage ?** Cherche une phrase qu'il dit dans le jeu d'origine. Les dialogues d'une même scène ont souvent des numéros qui se suivent.

➡️ La suite : [trouver la bonne texture](04-trouver-les-textures.md)
