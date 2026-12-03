# Tuto : des conversations à choix et des chants d'ocarina inventés

Deux onglets : **🌳 Dialogues** (arbres de conversation) et **🎵 Chants d'ocarina** (tes propres mélodies).
Les deux demandent les **sources de SoH** (`sources_soh` dans `sohmod.toml`) : le comportement est généré en C++ puis compilé (1 à 3 minutes).

## 1. Un arbre de dialogue

1. Onglet **Dialogues** > « Nouvelle conversation ».
2. À gauche, **Qui parle ?** : un personnage créé (tuto 18) — l'arbre remplace son dialogue n°1 —, ou un PNJ du jeu
   (donne le **numéro du dialogue** d'origine, trouvé dans l'onglet Textes) : à chaque fois que le jeu ouvre ce message,
   c'est la première bulle de ton arbre qui s'ouvre à la place.
3. Chaque **boîte** du schéma est une bulle. Clique dessus pour l'écrire à droite (une ligne vide = nouvelle boîte de texte).
   Glisse les boîtes pour les ranger. La boîte au bord vert (🏁) est la première.
4. **Pas de choix** : règle « Ensuite » (ou clique sur 🔗 Bulle suivante). **2 ou 3 réponses** : une flèche par réponse ;
   pour chaque réponse choisis le texte (22 lettres maximum), la bulle suivante (ou « fin de la conversation »),
   des conditions **SI** (drapeau mis / pas mis, au moins N rubis : sinon « bip » et la question revient)
   et des actions **ALORS** (mettre un drapeau, ouvrir une quête = mettre son drapeau, donner un objet, donner ou prendre des rubis).
   Une action « prendre 20 rubis » ajoute toute seule la condition « au moins 20 rubis ».
5. Les actions d'une **bulle** (cadre du haut) se font quand la bulle s'affiche.
6. L'**aperçu** montre la boîte du jeu (boîtes successives avec ◀ ▶, réponses en vert). **✅ Vérifier** signale :
   une bulle qui mène à une bulle disparue, une **branche sans fin** (la conversation tourne en rond sans pouvoir s'arrêter),
   une bulle jamais atteinte, une bulle trop longue (plus de 6 boîtes), une réponse trop longue, une bulle vide.
7. **⚙️ Générer** écrit `scripts/dialogues_auto.cpp` ; les textes (français, allemand, anglais : `fra`, `ger`, `nes`) sont
   ajoutés au mod quand tu le fabriques, avec des numéros libres tout seuls (à partir de `0xB000`). Puis **🔨 Compiler**.

Les drapeaux portent des **noms** (ex. `achete`) : le même nom dans un arbre, une quête ou un chant désigne le même drapeau,
c'est ce qui les relie (ex. un événement de quête « Un drapeau est mis : secret_connu »).

### Comment ça marche (pour les curieux)
Chaque bulle est un message du jeu ; les bulles sans choix s'enchaînent avec `{TEXTID}`. Pour un choix, le jeu passe en état
`TEXT_STATE_CHOICE` et `play->msgCtx.choiceIndex` vaut 0, 1 ou 2. Le code généré (hook `OnPlayerUpdate`, comme les vrais PNJ)
attend A (`Message_ShouldAdvance`), lit `choiceIndex`, vérifie les conditions, applique les actions, puis
`Message_ContinueTextbox` vers la bulle suivante. Le dialogue d'origine est remplacé par le hook `OnOpenText`.
Limite : un PNJ du jeu qui gère lui-même ses propres choix pour son message d'origine peut réagir en même temps ; préfère
les personnages créés, ou des PNJ qui ne font que parler.

## 2. Un chant d'ocarina

1. Onglet **Chants d'ocarina** > « Nouveau chant ». Clique sur **A, C↓, C→, C←, C↑** : de 3 à 8 notes.
   **▶️ Écouter** joue la mélodie avec le vrai son d'ocarina du jeu (l'échantillon est décodé de ton `oot.o2r` et transposé).
2. **Où ça marche** : partout, ou seulement dans certains lieux. « Une seule fois » : ensuite le chant ne marche plus.
3. **Ce qui se passe** : faire apparaître un objet ou une fée devant Link, changer l'heure, ouvrir un passage (drapeau),
   déclencher un événement de quête (le drapeau se remet à zéro tout seul après 1 s : le chant est rejouable), téléporter vers
   une entrée, soigner, jouer un son, dire un message.
4. Le jeu avertit si ton chant ressemble à l'un des 12 chants du jeu, ou à un autre de tes chants.
5. **⚙️ Générer** puis **🔨 Compiler**. En jeu : sors l'ocarina, joue les notes dans l'ordre : un « ding » dit que le chant
   est reconnu ; l'effet arrive quand tu ranges l'ocarina (B).

### Ce qui est possible, ce qui ne l'est pas
Les chants du jeu sont dans un tableau figé du code du jeu (12 chants + 2 spéciaux) et dans la sauvegarde (6 bits de chants
appris). Ajouter un 13e chant **dans la liste** (menu, portée d'apprentissage, « Chant appris ») demanderait de modifier ce code :
SohModder ne le fait pas. À la place, le C++ généré écoute les notes jouées **librement** (hook `OnOcarinaNote`, une fois par
image) et reconnaît la fin de la suite. Conséquences : le chant n'est pas « appris » dans le menu (il marche dès qu'on le joue),
les notes montées/baissées (R / Z) cassent la suite, et un chant de 8 notes marche aussi quand le jeu s'apprête à dire « raté ».
