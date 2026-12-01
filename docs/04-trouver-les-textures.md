# 4. Trouver la bonne texture

Les textures du jeu sont rangées par dossier. Tape un morceau de nom dans la recherche de l'onglet 🎨 Textures. Tu peux mettre plusieurs mots : `zl4 eye` cherche ce qui contient « zl4 » **et** « eye ». Les majuscules ne comptent pas.

## Personnages

| Personnage | À chercher |
|---|---|
| Link adulte | `object_link_boy` |
| Link enfant | `object_link_child` |
| Zelda enfant | `object_zl4` |
| Zelda adulte | `object_zl2` (et `object_zl1` dans certaines cinématiques) |
| Sheik | `object_xc` |
| Ganondorf | `object_gndd` (avant la bataille), `object_ganon` (combat) |
| Saria | `object_sa` |
| Mido | `object_md` |
| Kokiris | `object_km1`, `object_kw1` |
| Malon | `object_ma1` (enfant), `object_ma2` (adulte) |
| Talon / Ingo | `object_ta` / `object_in` |
| Darunia | `object_du` |
| Ruto | `object_ru1` (enfant), `object_ru2` (adulte) |
| Nabooru | `object_nb` |
| Impa | `object_im` |
| Rauru | `object_rl` |
| Kaepora Gaebora (le hibou) | `object_owl` |
| Dampé | `object_tk` |

Astuce : les visages sont souvent dans des textures dont le nom contient `Eye`, `Mouth`, `Face` ou `Head`.

## Boss (dont les cartes de titre)

| Boss | À chercher |
|---|---|
| Gohma | `object_goma` |
| Roi Dodongo | `object_kingdodongo` |
| Barinade | `object_bv` |
| Ganon spectral | `object_fhg` |
| Volvagia | `object_fd` |
| Morpha | `object_mo` |
| Bongo Bongo | `object_sst` |
| Twinrova | `object_tw` |
| Ganondorf / Ganon | `object_ganon`, `object_ganon2` |

Les **noms qui s'affichent au début d'un combat de boss** sont des textures qui contiennent `TitleCard` (cherche `titlecard`). Une même image contient le titre dans les trois langues, l'une sous l'autre : modifie seulement la partie de ta langue.

## Interface et menus

| Quoi | À chercher |
|---|---|
| Texte du bouton A (« Parler », « Ouvrir »…) | `do_action_static` (`FRA` = français, `ENG` = anglais) |
| Noms des objets dans le menu pause | `item_name_static` |
| Icônes des objets | `icon_item_static`, `icon_item_24_static` |
| Menu pause (titres, sauvegarde…) | `icon_item_fra_static` (français), `icon_item_nes_static` (anglais) |
| Écran « Game Over » | `icon_item_gameover_static` |
| Noms de lieux affichés en entrant dans une zone | `g_pn_` |
| Cœurs, rubis, boutons à l'écran | `parameter_static` |
| Écran titre et logo | `title_static`, `object_mag` |
| Police des dialogues | `nes_font_static` |

## Décors

Les décors sont dans `scenes/`. Leurs textures portent souvent un numéro au lieu d'un nom (`..._room_0Tex_008418`) : il faut chercher par zone et regarder les aperçus.

| Zone | À chercher |
|---|---|
| Maison de Link | `link_home` |
| Forêt Kokiri | `spot04` |
| Bois Perdus / Bosquet Sacré | `spot10` / `spot05` |
| Plaine d'Hyrule | `spot00` |
| Bourg d'Hyrule | `market_day`, `market_night` |
| Jardin du château (fenêtre de Zelda) | `nakaniwa` |
| Temple du Temps | `tokinoma` |
| Village Cocorico | `spot01`, `kakariko` |
| Cimetière | `spot02` |
| Mont du Péril / Village Goron | `spot16` / `golon` |
| Rivière / Domaine / Fontaine Zora | `spot03` / `spot07` / `zoora` |
| Lac Hylia | `spot06` |
| Ranch Lon Lon | `spot20` |
| Vallée / Forteresse Gerudo | `spot09` / `spot12` |
| Désert hanté / Colosse | `spot13` / `spot11` |
| Arbre Mojo (intérieur) | `ydan` |
| Caverne Dodongo | `ddan` |
| Ventre de Jabu-Jabu | `bdan` |
| Temples Forêt / Feu / Eau / Ombre / Esprit | `bmori1` / `hidan` / `mizusin` / `hakadan` / `jyasinzou` |
| Château de Ganon | `ganon` |
| Fontaines des Grandes Fées | `daiyousei_izumi`, `yousei_izumi` |

Clin d'œil : dans le jardin du château, les petits portraits accrochés près de la fenêtre de Zelda (Mario, Luigi, Peach, Bowser, Yoshi) sont dans `nakaniwa`. Ce sont des images de 16×16.

## Tu ne trouves pas ?

- Essaie des mots anglais : le jeu est codé en anglais (`Eye`, `Hair`, `Sword`, `Shield`, `Door`, `Sign`…).
- Une texture introuvable fait souvent partie d'un **modèle 3D** qui utilise plusieurs petites images : regarde toutes celles du personnage.
- Certaines couleurs ne viennent pas d'une texture mais du modèle 3D lui-même (couleurs de sommets). SohModder ne sait pas encore les modifier.
