# 5. Les codes des dialogues

Les codes s'écrivent entre accolades, **en majuscules**. Ceux qui prennent une valeur s'écrivent `{NOM:valeur}`.

## Les plus utiles

| Code | Effet |
|---|---|
| `{COLOR:RED}` | la suite du texte est en rouge |
| `{COLOR:DEFAULT}` | revient à la couleur normale (blanc) |
| `{NAME}` | prénom du joueur |
| `{BOX_BREAK}` | fin de la bulle : le joueur appuie sur A pour la suivante |
| `{UNSKIPPABLE}` | la bulle ne peut pas être passée avec B (à mettre au début de chaque bulle) |
| `{QUICKTEXT_ENABLE}` … `{QUICKTEXT_DISABLE}` | ce qui est entre les deux s'affiche d'un coup |
| `{TWO_CHOICE}` | les 2 dernières lignes deviennent un choix |
| `{THREE_CHOICE}` | les 3 dernières lignes deviennent un choix |

**Couleurs :** `DEFAULT` (blanc), `RED`, `BLUE`, `LIGHTBLUE` (Navi), `PURPLE`, `YELLOW`, `BLACK`, `ADJUSTABLE` (orange).

**Boutons :** `[A]` `[B]` `[C]` `[L]` `[R]` `[Z]` `[C-Up]` `[C-Down]` `[C-Left]` `[C-Right]` `[Control-Pad]` `[D-Pad]`, et `▼` pour la petite flèche.

## Exemple avec un choix

```
Tu veux acheter ce bouclier
pour {COLOR:RED}40 rubis{COLOR:DEFAULT}?
{TWO_CHOICE}{COLOR:ADJUSTABLE}Oui
Non{COLOR:DEFAULT}
```

Le jeu sait déjà quoi faire selon la réponse choisie. Tu peux changer les mots, mais **pas l'ordre ni le nombre de réponses**.

## Codes de mise en scène

À **garder tels quels** quand ils sont déjà là : le jeu en a besoin.

| Code | Effet |
|---|---|
| `{TEXTID:0x1234}` | enchaîne sur le dialogue 0x1234 (toujours à la toute fin) |
| `{EVENT}` | laisse le jeu déclencher la suite (cinématique, objet donné…) |
| `{PERSISTENT}` | la bulle reste affichée pendant que quelque chose se passe |
| `{AWAIT_BUTTON_PRESS}` | attend un appui sur A au milieu de la bulle |
| `{BOX_BREAK_DELAYED:0x14}` | passe à la bulle suivante tout seul, après un temps |
| `{FADE:0x3C}`, `{FADE2:0x0030}` | la bulle disparaît toute seule, après un temps |
| `{SHIFT:0x10}` | décale le texte vers la droite (en pixels) |
| `{TEXT_SPEED:0x02}` | vitesse d'affichage |
| `{SFX:0x6855}` | joue un bruitage |
| `{ITEM_ICON:0x2D}` | affiche l'icône d'un objet à gauche de la bulle |
| `{BACKGROUND:0x000000}` | image de fond spéciale (rare) |

## Codes qui affichent des valeurs du jeu

| Code | Affiche |
|---|---|
| `{POINTS}` | score du mini-jeu en cours |
| `{TOKENS}` | nombre de Skulltulas d'or |
| `{TIME}` | heure du jeu |
| `{RACE_TIME}`, `{MARATHON_TIME}` | temps de course |
| `{FISH_INFO}` | poids du poisson |
| `{HIGHSCORE:0x00}` | un record |
| `{OCARINA}` | la portée de l'ocarina (pour jouer un chant) |

## Caractères possibles

Les lettres, chiffres et ponctuation de base, plus : `À Â Ä Ç È É Ê Ë Ï Ô Ö Ù Û Ü ß à á â ä ç è é ê ë ï î ô ö ù û ü`.

**Impossibles :** `«` `»` `œ` `€`, les emojis et les accents absents de cette liste. Remplace `«…»` par des guillemets droits `"…"` et `œ` par `oe`. SohModder te prévient si tu en utilises un.

## Pour les curieux : les codes « bruts »

Un code inconnu de SohModder s'affiche sous la forme `{0x..}`. Garde-le tel quel : il sera recopié à l'identique.
