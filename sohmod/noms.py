"""Noms lisibles en français pour les objets (dossiers objects/*) et les ressources 3D du jeu d'origine.

    nom_objet("object_link_boy")            -> "Link adulte"
    nom_ressource("objects/object_link_boy/gLinkAdultLeftHandNearDL")
                                            -> "Link adulte — main gauche proche (gLinkAdultLeftHandNearDL)"

Les noms des ressources viennent d'un cache (donnees/noms_ressources.json.gz) fabriqué par
`python -m sohmod.noms <sources>` : il ne contient que ce qui existe dans oot.o2r. Une ressource
ajoutée par un mod garde donc son nom technique.
"""
import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

CACHE = Path(__file__).resolve().parent.parent / "donnees" / "noms_ressources.json.gz"

# ---------------------------------------------------------------- objets (dossiers objects/*)
_OBJETS = """
gameplay_keep=Commun (effets, objets du quotidien)
gameplay_field_keep=Commun des plaines (pierres, herbes, papillons…)
gameplay_dangeon_keep=Commun des donjons (interrupteurs, caisses…)
Bb=Bulle de feu (ennemi)
am=Armos
ahg=Habitant (ahg)
ane=Dame aux Cocottes
ani=Homme sur le toit
anubice=Anubis (ennemi)
aob=Dame aux chiens
b_heart=Réceptacle de cœur
bba=Vieille femme
bdan_objects=Décor : Ventre de Jabu-Jabu
bdoor=Porte du boss
bg=Fille aux Bombchus
bigokuta=Gros Octorok
bird=Oiseau
bji=Vieil homme
bl=Biri (méduse électrique)
blkobj=Salle d'illusion (Château de Ganon)
bob=Habitant
boj=Habitant (homme)
bombf=Fleur bombe
bombiwa=Rocher à bombe
bowl=Décor : jeu de bombes (bowling)
box=Coffre
brob=Blob de boue (Temple de l'Eau)
bubble=Bulle
bv=Barinade (boss)
bw=Limace de feu
bwall=Mur à bombes
bxa=Tentacule de Jabu-Jabu
cne=Habitante
cob=Habitant
cow=Vache
crow=Corbeau
cs=Enfant du cimetière
d_elevator=Ascenseur
d_hsblock=Poteau du grappin
d_lift=Plateforme qui s'effondre
daiku=Charpentier
ddan_objects=Décor : Caverne Dodongo
dekubaba=Mojo Baba
dekujr=Petit Mojo
dekunuts=Peste Mojo
demo_6k=Les six Sages (cinématique)
demo_kekkai=Barrière de Ganon (épreuves)
demo_tre_lgt=Lumière du coffre
dh=Mainmorte
dnk=Mojo de scène
dns=Vieux Mojo
dodojr=Bébé Dodongo
dodongo=Dodongo
dog=Chien
door_gerudo=Porte de cellule Gerudo
door_killer=Porte tueuse
ds=Apothicaire
ds2=Marchande de potions
du=Darunia
dy_obj=Grande Fée
ec=Générique de fin
efc_crystal_light=Effet : lumière de cristal
efc_doughnut=Effet : nuages du Mont du Péril
efc_erupc=Effet : éruption
efc_fire_ball=Effet : boule de feu de la création
efc_flash=Effet : éclair
efc_lgt_shower=Effet : pluie de lumière
efc_star_field=Effet : pluie d'étoiles
efc_tw=Effet : vortex temporel
ei=Raie (Stinger)
fa=Fée
fd=Volvagia (boss)
fd2=Volvagia (boss, dans son trou)
fhg=Ganon fantôme : cheval (boss)
fire=Flamme
firefly=Saigneur (chauve-souris)
fish=Pêche (poissons et étang)
fr=Grenouille
fu=Homme du moulin
fw=Danseur de feu (mini-boss)
fz=Freezard
ganon=Ganondorf (boss)
ganon2=Ganon (boss)
ganon_anime1=Ganondorf : animations 1
ganon_anime2=Ganondorf : animations 2
ganon_anime3=Ganondorf : animations 3
ganon_objects=Objets de Ganondorf
ge1=Gerudo (blanche)
geff=Débris de Ganon
geldb=Gerudo (rouge)
gla=Gerudo (violette)
gj=Effondrement du Château de Ganon
gjyo_objects=Pont arc-en-ciel
gm=Marchand Goron
gnd=Ganon fantôme (boss)
gnd_magic=Magie de Ganondorf
gndd=Ganondorf jeune
god_lgt=Lumière des déesses
gol=Larve de Gohma
goma=Gohma (boss)
goroiwa=Rocher roulant
gr=Fillette aux Cocottes
gs=Pierre à potins
gt=Effondrement de la tour de Ganon
haka=Pierre tombale
haka_door=Porte du Temple de l'Ombre
haka_objects=Décor : Temple de l'Ombre
hakach_objects=Décor : Puits
hata=Mât à drapeau
heavy_object=Bloc lourd
hidan_objects=Décor : Temple du Feu
hintnuts=Mojo qui donne des indices
hni=Ingo à cheval
horse=Épona
horse_ganon=Cheval de Ganondorf
horse_link_child=Épona (enfant)
horse_normal=Cheval
horse_zelda=Cheval de Zelda
hs=Vendeur de cocottes
human=Humain (modèle commun)
ice_objects=Décor : Caverne Polaire
ik=Chevalier de fer
im=Impa
in=Ingo
ingate=Barrière d'Ingo
jj=Jabu-Jabu
js=Marchand de tapis volant
jya_door=Portes du Temple de l'Esprit
jya_iron=Piliers du Temple de l'Esprit
jya_obj=Décor : Temple de l'Esprit
ka=Épouvantail
kanban=Panneau
kibako2=Grosse caisse
kingdodongo=Roi Dodongo (boss)
km1=Kokiri (garçon)
kusa=Herbe
kw1=Kokiri (fille)
kz=Roi Zora
light_ring=Anneau de lumière
lightbox=Boîte de lumière
lightswitch=Interrupteur de lumière
link_boy=Link adulte
link_child=Link enfant
ma1=Malon (enfant)
ma2=Malon (adulte)
mag=Écran titre (logo)
mamenoki=Haricot magique
mastergolon=Vendeur Goron
masterkokiri=Vendeur Kokiri
masterkokirihead=Vendeur Kokiri (tête)
masterzoora=Vendeur Zora
mb=Moblin
md=Mido
medal=Médaillon
menkuri_objects=Décor : Gymnase Gerudo
mir_ray=Rayon du bouclier miroir
mizu_objects=Décor : Temple de l'Eau
mjin=Plateforme de téléportation
mjin_dark=Téléporteur de l'Ombre
mjin_flame=Téléporteur du Feu
mjin_flash=Téléporteur de la Lumière
mjin_ice=Téléporteur de l'Eau
mjin_oka=Piédestal de l'Ocarina
mjin_soul=Téléporteur de l'Esprit
mjin_wind=Téléporteur de la Forêt
mk=Professeur du lac
mm=Coureur
mo=Morpha (boss)
mori_hineri1=Couloir tordu du Temple de la Forêt (1)
mori_hineri1a=Couloir tordu du Temple de la Forêt (1b)
mori_hineri2=Couloir tordu du Temple de la Forêt (2)
mori_hineri2a=Couloir tordu du Temple de la Forêt (2b)
mori_objects=Décor : Temple de la Forêt
mori_tex=Textures du Temple de la Forêt
ms=Marchand de haricots
mu=Couple de danseurs
nb=Nabooru
niw=Cocotte
nwc=Poussin
ny=Piquant
okuta=Octorok
opening_demo1=Introduction (cinématique)
os=Marchand de masques
os_anime=Marchand de masques : animations
ossan=Gardien du stand de tir
ouke_haka=Tombe royale
owl=Hibou (Kaepora)
peehat=Peehat
po_composer=Spectre compositeur
po_field=Grand Spectre
po_sisters=Sœurs Spectre
poh=Spectre
ps=Marchand d'âmes
pu_box=Bloc à pousser
rd=ReDead / Gibdo
reeba=Leever
relay_objects=Décor : course de Dampé
rl=Rauru
rr=Like Like
rs=Marchand de Bombchus
ru1=Ruto (enfant)
ru2=Ruto (adulte)
sa=Saria
sb=Lame-coquille
sd=Garde d'Hyrule
shop_dungen=Étagères de boutique
shopnuts=Marchand Mojo
siofuki=Jet d'eau
sk2=Stalfos
skb=Stalenfant
skj=Skull Kid
spot00_break=Décor : Plaine d'Hyrule (barrières cassées)
spot00_objects=Décor : Plaine d'Hyrule (pont-levis)
spot01_matoya=Décor : Village Cocorico (boutiques)
spot01_matoyab=Décor : Village Cocorico (portes)
spot01_objects=Décor : Village Cocorico (puits)
spot01_objects2=Décor : Village Cocorico (divers)
spot18_obj=Décor : Cité Goron
ssh=Homme maudit (Skulltula)
sst=Bongo Bongo (boss)
st=Skulltula
stream=Tourbillon
syokudai=Torche
ta=Talon
timeblock=Bloc du Temps
tite=Araknon
tk=Dampé
toki_objects=Décor : Temple du Temps
torch2=Link sombre
toryo=Chef des charpentiers
tp=Tailpasaran
tr=Kotake (sorcière)
trap=Pièges
triforce_spot=Triforce
ts=Gardien de la chasse au trésor
tsubo=Jarre
tw=Twinrova (boss)
umajump=Barrière de saut d'Épona
vali=Bari
vase=Vase
vm=Beamos
wallmaster=Wallmaster
warp1=Portail bleu (téléporteur)
warp2=Portail de téléportation
wf=Wolfos
wood02=Arbre
xc=Sheik
yabusame_point=Cibles du tir à l'arc à cheval
ydan_objects=Décor : Arbre Mojo
yukabyun=Dalle volante
zf=Lézalfos
zg=Barreaux de la tour de Ganon
zl1=Zelda (enfant, modèle 1)
zl2=Zelda (adulte)
zl2_anime1=Zelda (adulte) : animations 1
zl2_anime2=Zelda (adulte) : animations 2
zl4=Zelda (enfant)
zo=Zora
oF1d_map=Goron
oF1s=Goron (version simple)
o_anime=Habitants : animations
oE_anime=Habitants : animations (variante)
ouke_haka=Tombe royale
"""

# Objets obtenus (object_gi_xxx)
_GI = """
arrow=Flèches
arrowcase=Carquois
bean=Haricot magique
bomb_1=Bombe
bomb_2=Bombchu
bombpouch=Sac de bombes
boomerang=Boomerang
boots_2=Bottes de fer
bosskey=Clé du boss
bottle=Bouteille vide
bottle_letter=Bouteille avec lettre
bow=Arc des fées
bracelet=Bracelet Goron
brokensword=Épée Goron brisée
butterfly=Papillon en bouteille
clothes=Tunique (Goron / Zora)
coin=Pièce
compass=Boussole
dekupouch=Sac de graines
egg=Œuf
eye_lotion=Gouttes pour les yeux
fire=Feu bleu
fish=Poisson en bouteille
frog=Grenouille
gerudo=Carte Gerudo
gerudomask=Masque Gerudo
ghost=Âme en bouteille
glasses=Lentille de Vérité
gloves=Gantelets
goddess=Grande Fée (sort des déesses)
golonmask=Masque Goron
grass=Herbe
hammer=Masse des Dieux
heart=Cœur de vie
hearts=Quart ou réceptacle de cœur
hookshot=Grappin
hoverboots=Bottes des airs
insect=Insectes en bouteille
jewel=Pierre spirituelle
key=Petite clé
ki_tan_mask=Masque de Keaton
letter=Lettre
liquid=Potion (rouge, verte, bleue)
longsword=Épée de Biggoron
m_arrow=Flèches magiques
magicpot=Pot de magie
map=Carte du donjon
medal=Médaillon
melody=Chanson (partition)
milk=Lait
mushroom=Champignon étrange
niwatori=Cocotte
nuts=Noix Mojo
ocarina=Ocarina du Temps
ocarina_0=Ocarina des fées
pachinko=Lance-pierres
powder=Poudre étrange
prescription=Ordonnance
purse=Bourse
rabit_mask=Masque du lapin
redead_mask=Masque effrayant
rupy=Rubis
saw=Scie
scale=Écaille Zora
seed=Graine
shield_1=Bouclier Mojo
shield_2=Bouclier Hylien
shield_3=Bouclier Miroir
skj_mask=Masque du Skull Kid
soldout=Écriteau « épuisé »
soul=Fée en bouteille
stick=Bâton Mojo
sutaru=Skulltula dorée
sword_1=Épée Kokiri
ticketstone=Ticket de Biggoron
truth_mask=Masque de Vérité
zoramask=Masque Zora
"""

_DICT_OBJETS = {}
for _l in _OBJETS.strip().splitlines():
    _k, _, _v = _l.partition("=")
    _DICT_OBJETS[_k.strip().lower()] = _v.strip()
for _l in _GI.strip().splitlines():
    _k, _, _v = _l.partition("=")
    _DICT_OBJETS["gi_" + _k.strip().lower()] = "Objet obtenu : " + _v.strip()

_SCENES_EXTRA = {
    "spot18": "Cité Goron", "FIRE_bs": "Temple du Feu : boss", "HAKAdan_bs": "Temple de l'Ombre : boss",
    "MIZUsin_bs": "Temple de l'Eau : boss", "alley_shop": "Boutique de la ruelle", "bdan_boss": "Jabu-Jabu : boss",
    "bowling": "Jeu de bombes (bowling)", "drag": "Apothicaire de Cocorico", "enrui": "Scène spéciale (enrui)",
    "entra_n": "Entrée du Bourg (nuit)", "face_shop": "Boutique des masques", "ganon_boss": "Ganon : boss",
    "ganon_demo": "Ganon : cinématique", "ganon_final": "Effondrement de la tour de Ganon",
    "ganon_sonogo": "Fuite du Château de Ganon", "ganon_tou": "Tour de Ganon (intérieur)",
    "ganontikasonogo": "Fuite du Château de Ganon (souterrain)", "gerudoway": "Passage Gerudo",
    "hairal_niwa": "Cour de Zelda", "hairal_niwa_n": "Cour de Zelda (nuit)", "hakaana": "Tombe du cimetière",
    "hakaana2": "Tombe du cimetière (2)", "hakaana_ouke": "Tombe royale", "hakasitarelay": "Tombe de Dampé",
    "hiral_demo": "Cinématique du château", "hut": "Cabane", "hylia_labo": "Laboratoire du lac",
    "impa": "Maison d'Impa", "jyasinboss": "Temple de l'Esprit : boss", "kakariko3": "Maison de Cocorico (3)",
    "kakusiana": "Grotte cachée", "kinsuta": "Maison des Skulltulas", "kokiri_home3": "Maison Kokiri (3)",
    "kokiri_home4": "Maison Kokiri (4)", "kokiri_home5": "Maison Kokiri (5)", "labo": "Laboratoire",
    "mahouya": "Boutique de la sorcière", "malon_stable": "Écurie de Lon Lon", "market_alley": "Ruelle du Bourg",
    "market_alley_n": "Ruelle du Bourg (nuit)", "market_ruins": "Ruines du Bourg", "miharigoya": "Cabane du guet",
    "moribossroom": "Temple de la Forêt : boss", "night_shop": "Boutique de nuit", "shop1": "Bazar",
    "shrine_n": "Temple du Temps (nuit)", "shrine_r": "Temple du Temps (ruines)", "souko": "Entrepôt",
    "syatekijyou": "Stand de tir", "takaraya": "Chasse au trésor", "tent": "Tente des charpentiers",
    "yousei_izumi_tate": "Fontaine de fée (haute)", "yousei_izumi_yoko": "Fontaine de fée (large)",
    "zoora": "Boutique Zora",
}


def _nom_scene_court(cle):
    from . import scenes
    return scenes.NOMS_SCENES.get(cle) or _SCENES_EXTRA.get(cle)


def _propre(s):
    s = re.sub(r"^object_", "", s)
    s = s.replace("_", " ").strip()
    return s[:1].upper() + s[1:] if s else s


def _acteurs_de_objet():
    """objet (sans « object_ », en minuscules) -> liste de noms d'acteurs."""
    global _OA
    if _OA is None:
        from . import donnees
        t = donnees.tables()
        _OA = defaultdict(list)
        for ac, ob in t.get("objet_acteur", {}).items():
            _OA[ob.lower()].append(ac)
    return _OA


_OA = None
_MOTS_CLES = [
    ("efc_", "Effet : "), ("_anime", "Animations : "), ("_objects", "Décor : "), ("_obj", "Décor : "),
]


def nom_objet(dossier):
    """« object_link_boy » -> « Link adulte ». Accepte aussi « objects/object_link_boy/... »."""
    if "/" in dossier:
        p = dossier.split("/")
        dossier = p[1] if p[0] == "objects" and len(p) > 1 else p[-1]
    cle = re.sub(r"^object_", "", dossier)
    k = cle.lower()
    if k in _DICT_OBJETS:
        return _DICT_OBJETS[k]
    # décor d'une scène (spotNN...)
    m = re.match(r"spot(\d+)", k)
    if m:
        sc = _nom_scene_court("spot" + m.group(1))
        if sc:
            return "Décor : " + sc
    # personnages génériques oA1, oE3...
    if re.match(r"o[a-z]\d+s?$", k):
        return f"Habitant d'Hyrule ({cle})"
    # acteur qui utilise cet objet
    try:
        from .scenes import NOMS_FR
        for ac in _acteurs_de_objet().get(k, []):
            if ac in NOMS_FR:
                return NOMS_FR[ac]
    except Exception:
        pass
    for mot, pref in _MOTS_CLES:
        if mot in k:
            return pref + _propre(k.replace(mot.strip("_"), "").strip("_"))
    return _propre(dossier)


def nom_objet_complet(dossier):
    """Nom lisible + nom technique, pour les listes : « Link adulte (object_link_boy) »."""
    d = dossier.split("/")[1] if dossier.startswith("objects/") and dossier.count("/") >= 1 else dossier
    return f"{nom_objet(d)} ({d})"


# ---------------------------------------------------------------- mots (CamelCase)
# nom=traduction ; ":f" = féminin.
_NOMS = """
hand=main:f hands=mains:f finger=doigt fingers=doigts thumb=pouce palm=paume:f arm=bras arms=bras forearm=avant-bras
shoulder=épaule:f elbow=coude wrist=poignet leg=jambe:f legs=jambes:f thigh=cuisse:f shin=tibia knee=genou foot=pied feet=pieds
toe=orteil heel=talon sole=semelle:f head=tête:f hair=cheveux hairstyle=coiffure:f face=visage neck=cou torso=torse chest=poitrine:f
breast=poitrine:f waist=taille:f hips=hanches:f hip=hanche:f pelvis=bassin body=corps back=dos belly=ventre skin=peau:f
eye=œil eyes=yeux eyebrow=sourcil eyebrows=sourcils eyelid=paupière:f eyelids=paupières:f iris=iris pupil=pupille:f lash=cil
mouth=bouche:f lip=lèvre:f lips=lèvres:f tooth=dent:f teeth=dents:f tongue=langue:f jaw=mâchoire:f chin=menton nose=nez nostril=narine:f
nostrils=narines:f ear=oreille:f ears=oreilles:f beard=barbe:f mustache=moustache:f forehead=front cheek=joue:f horn=corne:f horns=cornes:f
tail=queue:f wing=aile:f wings=ailes:f claw=griffe:f claws=griffes:f paw=patte:f hoof=sabot mane=crinière:f fur=fourrure:f
shell=carapace:f fin=nageoire:f snout=museau beak=bec tentacle=tentacule tentacles=tentacules antenna=antenne:f stalk=tige:f
eyestalk=œil sur tige spine=colonne:f bone=os skull=crâne skeleton=squelette rib=côte:f
sword=épée:f blade=lame:f hilt=garde:f handle=manche scabbard=fourreau sheath=fourreau shield=bouclier bow=arc arrow=flèche:f arrows=flèches:f
quiver=carquois string=corde:f spear=lance:f club=massue:f axe=hache:f hammer=marteau boomerang=boomerang slingshot=lance-pierres
hookshot=grappin longshot=super-grappin bomb=bombe:f bombs=bombes:f bombchu=Bombchu nut=noix:f nuts=noix:f seed=graine:f stick=bâton
rod=canne:f lure=leurre bottle=bouteille:f ocarina=ocarina harp=harpe:f flute=flûte:f broom=balai glaive=lame:f glove=gant gauntlet=gantelet
gauntlets=gantelets bracelet=bracelet boot=botte:f boots=bottes:f tunic=tunique:f cap=casquette:f hat=chapeau helmet=casque hood=capuche:f
mask=masque cloak=cape:f cape=cape:f robe=robe:f dress=robe:f skirt=jupe:f shirt=chemise:f undershirt=sous-vêtement pants=pantalon trousers=pantalon
sleeve=manche:f collar=col belt=ceinture:f buckle=boucle:f clasp=fermoir sash=écharpe:f scarf=écharpe:f pauldron=épaulière:f armor=armure:f
uniform=uniforme:f clothes=vêtements shoe=chaussure:f fabric=tissu cloth=tissu pattern=motif design=motif symbol=symbole emblem=emblème
sigil=sceau crest=blason badge=badge jewel=joyau gem=gemme:f ruby=rubis sapphire=saphir emerald=émeraude:f rupee=rubis medallion=médaillon
medal=médaille:f stone=pierre:f crystal=cristal key=clé:f lock=serrure:f chain=chaîne:f chains=chaînes:f ring=anneau pad=plateforme:f
card=carte:f letter=lettre:f map=carte:f compass=boussole:f lens=lentille:f glass=verre glasses=lunettes:f potion=potion:f milk=lait
egg=œuf soul=âme:f fairy=fée:f bug=insecte bugs=insectes fish=poisson loach=loche:f frog=grenouille:f butterfly=papillon bird=oiseau
cucco=cocotte:f chick=poussin chicken=poulet horse=cheval dog=chien cow=vache:f cat=chat crow=corbeau owl=hibou spider=araignée:f
skulltula=Skulltula token=jeton scale=écaille:f wallet=bourse:f purse=bourse:f bag=sac pouch=sac coin=pièce:f heart=cœur container=contenant
door=porte:f doors=portes:f gate=portail barrier=barrière:f fence=barrière:f wall=mur walls=murs floor=sol ceiling=plafond:f roof=toit house=maison:f
shop=boutique:f tower=tour:f castle=château temple=temple fortress=forteresse:f cavern=caverne:f cave=grotte:f tent=tente:f window=fenêtre:f
stairs=escalier staircase=escalier ladder=échelle:f bridge=pont drawbridge=pont-levis elevator=ascenseur lift=plateforme:f platform=plateforme:f
block=bloc pillar=pilier column=colonne:f statue=statue:f gravestone=pierre tombale:f grave=tombe:f coffin=cercueil well=puits
tree=arbre trees=arbres stump=souche:f leaf=feuille:f leaves=feuilles:f flower=fleur:f grass=herbe:f bush=buisson shrub=buisson
rock=rocher rocks=rochers boulder=rocher rubble=gravats debris=débris fragment=fragment fragments=fragments piece=morceau pieces=morceaux
part=partie:f section=section:f segment=segment seg=segment base=base:f top=sommet bottom=bas side=côté sides=côtés edge=bord
water=eau:f ripple=ondulation:f splash=éclaboussure:f wave=vague:f waves=vagues:f bubble=bulle:f bubbles=bulles:f pool=bassin lake=lac
fountain=fontaine:f waterfall=cascade:f river=rivière:f ice=glace:f iceberg=iceberg snow=neige:f fire=feu flame=flamme:f flames=flammes:f
fireball=boule de feu torch=torche:f lantern=lanterne:f candle=bougie:f smoke=fumée:f steam=vapeur:f spark=étincelle:f sparks=étincelles:f
lava=lave:f magma=magma explosion=explosion:f dust=poussière:f cloud=nuage clouds=nuages light=lumière:f lights=lumières:f glow=lueur:f
halo=halo ray=rayon beam=rayon lightning=éclair thunder=foudre:f flash=éclair aura=aura:f energy=énergie:f magic=magie:f spell=sort
shadow=ombre:f darkness=ténèbres sun=soleil moon=lune:f star=étoile:f stars=étoiles:f rain=pluie:f wind=vent sand=sable sandstorm=tempête de sable
trail=traînée:f particle=particule:f particles=particules:f effect=effet effects=effets eff=effet sprite=sprite texture=texture:f
link=Link zelda=Zelda ganon=Ganon ganondorf=Ganondorf impa=Impa saria=Saria mido=Mido malon=Malon talon=Talon darunia=Darunia ruto=Ruto
nabooru=Nabooru sheik=Sheik epona=Épona ingo=Ingo dampe=Dampé kotake=Kotake koume=Koume twinrova=Twinrova volvagia=Volvagia
gohma=Gohma barinade=Barinade morpha=Morpha bongo=Bongo Bongo dodongo=Dodongo dodongos=Dodongo jabu=Jabu-Jabu navi=Navi
octorok=Octorok stalfos=Stalfos stalchild=Stalenfant wolfos=Wolfos beamos=Beamos peehat=Peehat armos=Armos keese=Saigneur redead=ReDead
gibdo=Gibdo freezard=Freezard wallmaster=Wallmaster lizalfos=Lézalfos dinolfos=Dinolfos poe=Spectre po=Spectre biri=Biri bari=Bari
stinger=Raie tailpasaran=Tailpasaran anubice=Anubis shabom=Bulle tektite=Araknon guay=Corbeau skullkid=Skull Kid
dekubaba=Mojo Baba scrub=Mojo deku=Mojo nuts=noix zoras=Zora giants=Géants ganons=Ganon
stage=scène:f dance=danse:f music=musique:f song=chanson:f organ=orgue box=caisse crate=caisse:f chest=coffre barrel=tonneau pot=jarre:f jar=pot vase=vase
sign=panneau signpost=panneau flag=drapeau flagpole=mât flagpole=mât carpet=tapis blanket=couverture:f bed=lit table=table:f shelf=étagère:f shelves=étagères:f
switch=interrupteur trap=piège spike=pique:f spikes=piques:f cannon=canon target=cible:f cursor=curseur arrow=flèche:f path=chemin
house=maison:f village=village city=ville:f valley=vallée:f desert=désert colossus=colosse field=plaine:f forest=forêt:f mountain=montagne:f
crater=cratère hole=trou graveyard=cimetière ranch=ranch kitchen=cuisine:f bowling=bowling gallery=galerie:f shooting=tir
guard=garde man=homme woman=femme:f girl=fille:f boy=garçon kid=enfant child=enfant lady=dame:f king=roi old=vieux merchant=marchand
salesman=marchand shopkeeper=vendeur owner=propriétaire seller=vendeur dancer=danseur couple=couple runner=coureur
treasure=trésor beehive=ruche:f web=toile:f cobra=cobra core=noyau segment=segment membrane=membrane:f
gradient=dégradé material=matériau model=modèle marker=marqueur mark=marque:f frame=cadre keep=commun item=objet
tile=dalle:f brick=brique:f bar=barreau bars=barreaux grill=grille:f hinge=charnière:f lid=couvercle cover=couvercle post=poteau
rope=corde:f wire=câble net=filet fabric=tissu cuff=manchette:f accent=détail accents=détails detail=détail
"""

# (masculin, féminin) ; placé après le nom
_POST = """
left=gauche/gauche right=droit/droite upper=supérieur/supérieure lower=inférieur/inférieure front=avant/avant back=arrière/arrière
near=proche/proche far=lointain/lointaine inner=intérieur/intérieure outer=extérieur/extérieure middle=central/centrale mid=central/centrale
center=central/centrale rear=arrière/arrière side=latéral/latérale top=du haut/du haut bottom=du bas/du bas
broken=cassé/cassée burnt=brûlé/brûlée burned=brûlé/brûlée damaged=abîmé/abîmée open=ouvert/ouverte opened=ouvert/ouverte closed=fermé/fermée
dead=mort/morte flat=plat/plate round=rond/ronde curved=courbe/courbe twisted=tordu/tordue vertical=vertical/verticale horizontal=horizontal/horizontale
red=rouge/rouge blue=bleu/bleue green=vert/verte yellow=jaune/jaune white=blanc/blanche black=noir/noire purple=violet/violette
orange=orange/orange pink=rose/rose brown=marron/marron gray=gris/grise grey=gris/grise gold=doré/dorée golden=doré/dorée silver=argenté/argentée
dark=sombre/sombre young=jeune/jeune adult=adulte/adulte child=enfant/enfant happy=heureux/heureuse sad=triste/triste angry=en colère/en colère
serious=sérieux/sérieuse sleepy=endormi/endormie stunned=étourdi/étourdie small=petit/petite big=grand/grande large=grand/grande
long=long/longue short=court/courte tiny=minuscule/minuscule giant=géant/géante great=grand/grande
wooden=en bois/en bois metal=en métal/en métal iron=en fer/en fer leather=en cuir/en cuir stone=en pierre/en pierre glass=en verre/en verre
fire=de feu/de feu ice=de glace/de glace water=d'eau/d'eau shadow=de l'ombre/de l'ombre spirit=de l'esprit/de l'esprit forest=de la forêt/de la forêt
light=de lumière/de lumière night=de nuit/de nuit day=de jour/de jour magic=magique/magique master=de maître/de maître
kokiri=Kokiri/Kokiri goron=Goron/Goron zora=Zora/Zora hylian=Hylien/Hylienne gerudo=Gerudo/Gerudo deku=Mojo/Mojo
normal=normal/normale fake=faux/fausse invisible=invisible/invisible rotating=tournant/tournante falling=qui tombe/qui tombe
sliding=coulissant/coulissante moving=mobile/mobile burning=en feu/en feu frozen=gelé/gelée red=rouge/rouge
unused=inutilisé/inutilisée unknown=inconnu/inconnue unk=inconnu/inconnue debug=de test/de test beta=de test/de test alternate=alternatif/alternative
default=par défaut/par défaut cutscene=de cinématique/de cinématique demo=de cinématique/de cinématique cs=de cinématique/de cinématique
bombable=destructible/destructible cuttable=coupable/coupable crumble=friable/friable collapsed=effondré/effondrée collapsing=qui s'effondre/qui s'effondre
"""

# placé avant le nom ; accords selon le nom suivant
_PRE = """
big=grand/grande small=petit/petite large=grand/grande tiny=minuscule/minuscule giant=géant/géante great=grand/grande
old=vieux/vieille young=jeune/jeune
"""

# autres mots : conjonctions, verbes, animations...
_AUTRES = """
and=et of=de to=vers from=depuis in=dans on=sur with=avec at=à the=le over=sur under=sous after=après before=avant
wait=attente waiting=attente walk=marche walking=marche run=course running=course jump=saut jumping=saut fall=chute falling=chute
swim=nage swimmer=nage swimming=nage climb=escalade climbing=escalade roll=roulade rolling=roulade attack=attaque hit=coup damage=dégâts
damaged=dégâts die=mort dying=mort death=mort talk=parler talking=parler laugh=rire sit=assis sitting=assis stand=debout standing=debout
kneel=à genoux kneeling=à genoux look=regarder looking=regarder turn=tourner open=ouvrir close=fermer push=pousser pull=tirer carry=porter
throw=lancer catch=attraper grab=attraper hold=tenir holding=tenir give=donner giving=donner get=obtenir drink=boire shoot=tirer
spin=tourner spit=cracher breathe=respirer sleep=dormir wake=réveil flee=fuite appear=apparition disappear=disparition emerge=sortie
burrow=s'enfouir unburrow=sortir de terre rise=se lever rising=se lever raise=lever land=atterrir landing=atterrissage fly=voler flying=vol
float=flotter swing=balancer slash=coup d'épée stab=estoc pierce=estoc defense=défense block=bloc guard=garde charge=charge idle=repos
start=début end=fin finish=fin finsh=fin loop=boucle ready=prêt prepare=préparer pose=pose step=pas play=jouer playing=jouer
ride=monter riding=monter gallop=galop galloping=galop trot=trot trotting=trot whinny=hennir rear=se cabrer rearing=se cabrer
free=libre normal=normal fighter=combat carry=porter nocarry=sans porter anim=animation anime=animation animation=animation
limb=membre limbs=membres wrapper=raccord segment=segment
hit=coup front=avant back=arrière up=haut down=bas side=côté sideways=de côté forward=avant backward=arrière
kiru=coupe tsuki=estoc
left=gauche right=droite
c=C a=A b=B d=D e=E f=F r=R l=L t=T
text=texte
"""

_MOTS_SPECIAUX = {"ue": "haut", "uma": "cheval", "clink": "Link enfant", "alink": "Link adulte", "dl": "", "tex": "", "tlut": "",
                  "gi": "", "en": "", "obj": "objet", "objects": "décor", "keep": "commun", "player": "", "anim": "", "anime": "",
                  "animation": "", "skel": "squelette", "limbs": "membres", "limb": "membre", "cs": "cinématique"}


def _table(s):
    d = {}
    for item in re.findall(r"\S+=\S+(?: \S+)*?(?=\s+\S+=|$)", " ".join(s.split())):
        k, _, v = item.partition("=")
        d[k.strip().lower()] = v.strip()
    return d



_NOMS += """
col=collision:f color=couleur:f half=moitié:f era=époque:f anchor=ancrage megami=déesse:f circle=cercle braid=tresse:f entrance=entrée:f
intro=introduction:f trial=épreuve:f transition=transition:f drop=chute:f support=support perching=perchoir curve=courbe:f plate=plaque:f saddle=selle:f
hana=fleur:f tip=pointe:f ball=boule:f enemy=ennemi boss=boss title=titre fist=poing shutter=volet dungeon=donjon footprint=empreinte:f
hover=flottement time=temps wood=bois triforce=Triforce stun=étourdissement zapper=zappeur stem=tige:f bwall=mur hashira=pilier hasi=pont
hashigo=échelle:f hyrule=Hyrule kakariko=Cocorico shape=forme:f sage=sage bullet=projectile ramp=rampe:f phantom=fantôme flare=flamme:f truth=vérité:f
fringe=frange:f setting=sertissage ground=sol basket=panier flipper=palme:f amy=Amy beth=Beth bombwall=mur à bombes cross=croix:f hilite=reflet
rectangular=rectangle knife=couteau mandibles=mandibules:f mandible=mandibule:f structure=structure:f site=chantier jet=jet gtg=gymnase Gerudo
lon=Lon Lon ref=référence overflow=trop-plein cube=cube triangle=triangle fuse=mèche:f contents=contenu writing=écriture:f liquid=liquide
hoist=palan platforms=plateformes:f setup=mise en place burn=brûlure:f bun=chignon pastern=paturon headdress=coiffe:f view=vue:f
zeldas=Zelda courtyard=cour:f diamond=diamant connection=jonction:f spiral=spirale:f windmill=moulin group=groupe lily=nénuphar hook=crochet
stream=courant navel=nombril border=bordure:f scintillation=scintillement ghost=fantôme ponytail=queue de cheval smile=sourire totem=totem seal=sceau
frill=collerette:f outline=contour feather=plume:f feathers=plumes:f pommel=pommeau bowser=Bowser nucleus=noyau necklace=collier hall=salle:f
hallway=couloir vortex=vortex painting=peinture:f race=course:f bolt=boulon bazaar=bazar arch=arche:f shortcut=raccourci wasteland=désert
corral=enclos iceblock=bloc de glace portal=portail splashes=éclaboussures:f domain=domaine knob=bouton shaft=puits grotto=grotte:f
shockwave=onde de choc sparkles=étincelles:f blades=lames:f interior=intérieur mote=particule:f kakera=fragment dbox=boîte de dialogue tbox=coffre
prism=prisme bark=écorce:f panel=panneau stripes=rayures:f flail=fléau orb=orbe:f credits=générique ember=braise:f vest=gilet reed=roseau
pipe=tuyau toes=orteils crank=manivelle:f stilt=échasse:f bodysuit=combinaison:f armlet=brassard cleavage=décolleté love=amour
bolero=Boléro minuet=Menuet prelude=Prélude serenade=Sérénade holes=trous earth=terre:f blood=sang splatter=éclaboussure:f floors=sols
pole=poteau railing=rampe:f walkway=passerelle:f arena=arène:f eggs=œufs gym=gymnase oot=OoT air=air sleeve=manche:f
dins=Din farores=Farore nayrus=Nayru claim=ticket check=contrôle wrong=erreur:f ocarina=ocarina okarina=ocarina grass=herbe:f
mirror=miroir dancing=danse:f fishing=pêche:f opening=ouverture:f horseback=cheval bunny=lapin keaton=Keaton aquarium=aquarium knuckle=poing
goddess=déesse:f hylia=Hylia maruta=rondin eyelash=cil trouser=pantalon sideburn=favori root=racine:f feathering=plumage horseshoe=fer à cheval rivet=rivet
girth=sangle:f whistling=sifflement underside=dessous flamethrower=lance-flammes flap=battement
bulb=bulbe:f
biggoron=Biggoron
sapling=pousse:f sprout=pousse:f seedling=pousse:f moss=mousse:f vine=liane:f vines=lianes:f poison=poison acid=acide
"""
_N = {}
for k, v in _table(_NOMS).items():
    fem = v.endswith(":f")
    _N[k] = (v[:-2] if fem else v, fem)
_P = {k: tuple(v.split("/")) for k, v in _table(_POST).items()}
_PRE_ADJ = {k: tuple(v.split("/")) for k, v in _table(_PRE).items()}
_A = _table(_AUTRES)
_A.update(_table("""
out=sortie hop=saut backflip=salto arrière leaning=penché stop=arrêt stationary=immobile hide=cacher leap=bond sinking=enfoncement
cycle=cycle downed=à terre sidestep=pas de côté backwards=en arrière floating=flottement transform=transformation defeat=défaite
return=retour hang=suspendu initial=initial refuse=refus surprised=surpris thinking=réflexion sing=chant smiling=sourire raising=lever
reclining=allongé legged=pattes laying=allongé lean=penché final=final move=déplacement fast=rapide chomp=morsure clear=dégagé rough=rugueux
sweep=balayage upgrade=amélioration shrink=rétrécir knockout=KO vulnerable=vulnérable casting=lancement chipped=ébréché fastening=attache
empty=vide orbit=orbite duplicate=double blow=souffle windup=préparation release=relâchement pound=martèlement volley=salve collapse=effondrement
defeated=vaincu vomit=vomissement yell=cri show=montrer strike=frappe crouching=accroupi crouched=accroupi rest=repos spinning=rotation
above=au-dessus charging=charge attacking=attaque laughing=rire getting=obtention
shock=choc electric=électrique past=passé future=futur read=lecture miss=raté put=poser pulling=tirer deep=profond fastrun=course rapide slowrun=course lente
tame=préparation motion=mouvement last=dernier mae=avant om=OM
swimer=nage land=atterrissage rebound=rebond cut=coupe heavy=lourd check=examen recover=récupération still=immobile
rolling=roulade lrolling=roulade wrolling=roulade lnormal=normale lpierce=estoc lpower=puissance power=puissance boom=boomerang hook=grappin
slope=pente slip=glissade type=type kenmiru=regarder kakeyori=accourir miokuri=regarder partir furimuki=se retourner reel=moulinet
shit=lâcher muti=fouet heat=chaleur honoo=flamme kaze=vent tamashii=âme tunnel=tunnel baru=tonneau backturn=demi-tour brake=freinage
catch=prise koutai=reculer mimawasi=regarder autour nwait=attente zeldamiru=regarder Zelda gurad=garde kaoage=lever la tête nozokikomi=se pencher
kyoro=regarder autour fclimb=escalade lside=gauche rside=droite
"""))
_P.update({k: tuple(v.split("/")) for k, v in _table("""
sheathed=rengainé/rengainée tall=haut/haute tallest=le plus haut/la plus haute wide=large/large higher=haut/haute medium=moyen/moyenne larger=plus grand/plus grande
smaller=plus petit/plus petite first=premier/première hammerable=cassable/cassable pointed=pointu/pointue checkered=à damier/à damier
decorative=décoratif/décorative wrong=incorrect/incorrecte paneled=à panneaux/à panneaux cracked=fissuré/fissurée slant=incliné/inclinée
inserted=inséré/insérée spinning=qui tourne/qui tourne barbed=barbelé/barbelée spooky=effrayant/effrayante odd=étrange/étrange
rough=rugueux/rugueuse blank=vide/vide exterior=extérieur/extérieure inside=intérieur/intérieure behind=arrière/arrière rectangle=rectangulaire/rectangulaire
stationary=immobile/immobile neutral=neutre/neutre
"""). items()})





def _tokens(base):
    base = re.sub(r"^g(?=[A-Z])", "", base)
    t = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", base.replace("_", " "))
    return [x for i, x in enumerate(t) if i == 0 or x.lower() != t[i - 1].lower() or x.isdigit()]


def _de(x):
    return ("d'" + x) if re.match(r"[aeiouyhéèêœâ]", x, re.I) else "de " + x


def _phrase(tokens, nb_inconnus=None):
    """Liste de mots anglais -> expression française (ordre corrigé). nb_inconnus : liste à remplir."""
    sortie = []          # (texte, genre_f)
    pending_post = []    # modificateurs postposés
    pending_pre = []
    nom_chaine = []      # noms consécutifs (« Sword Hilt » -> « garde d'épée »)

    def vider_noms():
        if nom_chaine:
            tete, f = nom_chaine[-1]
            txt = tete
            for autre, _f in reversed(nom_chaine[:-1]):
                txt += " " + _de(autre)
            nom_chaine.clear()
            return txt, f
        return None

    def fermer():
        r = vider_noms()
        if r:
            txt, f = r
            pre = " ".join(p[1] if f else p[0] for p in pending_pre)
            txt = (pre + " " + txt).strip()
            for mod in pending_post:
                txt += " " + (mod[1] if f else mod[0])
            pending_pre.clear()
            pending_post.clear()
            sortie.append(txt)
        else:
            for mod in pending_pre:
                sortie.append(mod[0])
            for mod in pending_post:
                sortie.append(mod[0])
            pending_pre.clear()
            pending_post.clear()

    for i, t in enumerate(tokens):
        k = t.lower()
        if t == "2" and 0 < i < len(tokens) - 1 and not tokens[i + 1].isdigit():
            fermer()
            sortie.append("vers")
            continue
        if re.fullmatch(r"\d+", t):
            fermer()
            sortie.append(t.lstrip("0") or "0" if len(t) > 3 else t)
            continue
        if k in _MOTS_SPECIAUX:
            if _MOTS_SPECIAUX[k]:
                fermer()
                sortie.append(_MOTS_SPECIAUX[k])
            continue
        if k in _PRE_ADJ and not (nom_chaine):
            pending_pre.append(_PRE_ADJ[k])
            continue
        if k in _N:
            if nom_chaine and pending_post:   # « Left Hand Near » : on ferme le groupe précédent
                fermer()
            nom_chaine.append(_N[k])
            continue
        if k in _P:
            pending_post.append(_P[k])
            continue
        if k in _A:
            fermer()
            if _A[k]:
                sortie.append(_A[k])
            continue
        # inconnu : on garde le mot, en minuscules s'il n'est pas un nom propre court
        fermer()
        if nb_inconnus is not None:
            nb_inconnus.append(t)
        sortie.append(t.lower() if len(t) > 1 and not t.isupper() else t)
    fermer()
    res = " ".join(s for s in sortie if s)
    return res


# ---------------------------------------------------------------- ressources
_HEX = re.compile(r"[_]?([0-9A-F]{4,8})$")
_TYPE_SUFFIXE = {"Skel": "Skeleton", "Skeleton": "Skeleton", "Anim": "Animation", "Tex": "Texture", "TLUT": "Texture", "DL": "DisplayList"}


def _suffixe(tokens):
    """(tokens sans le suffixe de type, type) selon le dernier mot."""
    if tokens:
        d = tokens[-1]
        if d in _TYPE_SUFFIXE:
            return tokens[:-1], _TYPE_SUFFIXE[d]
        if re.fullmatch(r"[A-Z]{1,3}DL", d):
            return tokens[:-1], "DisplayList"
        if d == "Cs":
            return tokens[:-1], "Cutscene"
    return tokens, None


def _prefixe_commun(listes):
    """Plus long préfixe (en mots) partagé par au moins 60 % des noms de l'objet."""
    n = len(listes)
    if n < 3:
        return []
    pref = []
    actifs = listes
    while True:
        d = len(pref)
        c = Counter(l[d] for l in actifs if len(l) > d)
        if not c:
            break
        mot, nb = c.most_common(1)[0]
        if nb < max(3, 0.6 * n):
            break
        pref.append(mot)
        actifs = [l for l in actifs if len(l) > d and l[d] == mot]
    return pref


_COURT = {"gameplay_keep": "Commun", "gameplay_field_keep": "Commun des plaines", "gameplay_dangeon_keep": "Commun des donjons"}


def _nom_court(nom, dossier=None):
    return _COURT.get(dossier, nom)


def _libelle(type_, expr, rang=None):
    if type_ == "Skeleton":
        return "personnage complet" + (f" : {expr}" if expr else "")
    if type_ == "Animation":
        return "animation" + (f" : {expr}" if expr else (f" n°{rang}" if rang else ""))
    if type_ == "Texture":
        return "texture" + (f" : {expr}" if expr else (f" n°{rang}" if rang else ""))
    if type_ == "Cutscene":
        return "cinématique" + (f" : {expr}" if expr else "")
    return expr or (f"morceau 3D n°{rang}" if rang else "modèle principal")


def _tokens_cle(dossier):
    cle = re.sub(r"^object_", "", dossier)
    return [t.lower() for t in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", cle.replace("_", " "))]


_SUFFIXES_GEN = ("", "dl", "tex", "tlut", "skel", "skeleton", "anim", "cs")


def _noms_objet(dossier, ressources, stats):
    """ressources : liste (chemin, type). Renvoie dict chemin -> nom."""
    obj = nom_objet(dossier)
    court = _nom_court(obj, dossier)
    cle_toks = _tokens_cle(dossier)
    low = dossier.lower()
    items = []
    for chemin, typ in ressources:
        b = chemin.split("/")[-1]
        base = b
        hexa = None
        m = _HEX.search(base)
        if m and m.start() > 2:
            hexa, base = m.group(1), base[:m.start()]
        limb = None
        m2 = re.match(r"^(.*?)Skel(?:eton)?Limbs?Limb_[0-9A-Fa-f]+(?:DL)?$", base)
        if m2:
            limb, base = True, m2.group(1) + "DL"
        items.append((chemin, typ, b, hexa, base, limb))
    gen_rang = defaultdict(list)
    infos = {}
    listes = []
    for chemin, typ, b, hexa, base, limb in items:
        reste = base.lower()[len(low):].strip("_") if base.lower().startswith(low) else None
        toks, _t = _suffixe(_tokens(base))
        if reste is not None and reste in _SUFFIXES_GEN:
            infos[chemin] = None
            gen_rang[(typ, base)].append(chemin)
        else:
            infos[chemin] = toks
            if toks:
                listes.append(toks)
    pref = _prefixe_commun(listes)
    if low.startswith("object_gi_"):
        pref = ["Gi"]
    vides = defaultdict(list)
    res = {}
    for chemin, typ, b, hexa, base, limb in items:
        toks = infos[chemin]
        if toks is None:
            expr = ""
        else:
            t = list(toks)
            if pref and t[:len(pref)] == pref:
                t = t[len(pref):]
            else:
                while t and t[0].lower() in cle_toks and len(t) > 1:
                    t = t[1:]
            inconnus = []
            expr = _phrase(t, inconnus)
            stats["mots"] += len(t)
            stats["inconnus"] += len(inconnus)
            if low.startswith("object_gi_") and expr and expr.lower() in court.lower():
                expr = ""
        if limb:
            expr = (expr + " : " if expr else "") + "membre du squelette"
        res[chemin] = (typ, expr, b)
        if not expr:
            vides[(typ, base if toks is None else "")].append(chemin)
    out = {}
    for chemin, (typ, expr, b) in res.items():
        rang = None
        if not expr:
            cle = next(k for k, v in vides.items() if chemin in v)
            lst = sorted(vides[cle], key=lambda c: c.lower())
            if len(lst) > 1 or typ in ("DisplayList", "Texture", "Animation"):
                rang = lst.index(chemin) + 1
            if len(lst) == 1 and typ in ("DisplayList",):
                rang = None
        out[chemin] = f"{court} — {_libelle(typ, expr, rang)} ({b})"
    return out


def _noms_scene(cle_scene, ressources, nom_sc, stats):
    res = {}
    # classement : salle, type -> liste triée
    groupes = defaultdict(list)
    infos = {}
    for chemin, typ in ressources:
        b = chemin.split("/")[-1]
        m = re.match(re.escape(cle_scene) + r"_room_(\d+)", b)
        salle = int(m.group(1)) if m else None
        infos[chemin] = (b, typ, salle)
        groupes[(salle, typ)].append(chemin)
    for g in groupes.values():
        g.sort(key=lambda c: c.split("/")[-1])
    for chemin, typ in ressources:
        b, typ, salle = infos[chemin]
        place = f"salle {salle}" if salle is not None else "décor commun"
        if re.fullmatch(re.escape(cle_scene) + r"_room_\d+", b):
            lib = f"salle {salle} (décor complet)"
            res[chemin] = f"{nom_sc} — {lib} ({b})"
            continue
        if re.fullmatch(re.escape(cle_scene) + r"_scene", b):
            res[chemin] = f"{nom_sc} — scène (infos générales) ({b})"
            continue
        stats["mots"] += 1
        if re.match(re.escape(cle_scene) + r"_(room_\d+|scene)", b) or re.match(r"g" + re.escape(cle_scene[:1].upper() + cle_scene[1:]) + r"(DL|Tex|Cs|Path)", b):
            rang = groupes[(salle, typ)].index(chemin) + 1
            mot = {"DisplayList": f"morceau 3D n°{rang}", "Texture": f"texture n°{rang}", "Animation": f"animation n°{rang}",
                   "Skeleton": f"personnage n°{rang}", "Collision": "collisions", "Cutscene": f"cinématique n°{rang}",
                   "Background": f"fond n°{rang}"}.get(typ, f"élément n°{rang}")
            res[chemin] = f"{nom_sc} — {place}, {mot} ({b})"
        else:
            toks, _t = _suffixe(_tokens(b))
            ignore = []
            expr = _phrase(toks, ignore)
            stats["mots"] += len(toks) - 1
            stats["inconnus"] += len(ignore)
            rang = groupes[(salle, typ)].index(chemin) + 1
            lib = _libelle(typ, expr, rang)
            res[chemin] = f"{nom_sc} — {lib} ({b})"
    return res


TYPES_NOMMES = ("Skeleton", "DisplayList", "Animation", "Texture", "Room", "Collision", "Cutscene", "Background")


def generer_noms(archive):
    """Calcule chemin -> nom pour toutes les ressources objects/* et scenes/* d'une archive."""
    par_obj = defaultdict(list)
    par_scene = defaultdict(list)
    for n in archive.noms():
        if not n.startswith(("objects/", "scenes/")):
            continue
        try:
            e = archive.entete(n)
        except Exception:
            continue
        if not e or e.nom_type not in TYPES_NOMMES:
            continue
        p = n.split("/")
        if p[0] == "objects" and len(p) == 3:
            par_obj[p[1]].append((n, e.nom_type))
        elif p[0] == "scenes" and len(p) == 4:
            par_scene[(p[1], p[2])].append((n, e.nom_type))
    res = {}
    stats = {"mots": 0, "inconnus": 0}
    for d, rs in par_obj.items():
        res.update(_noms_objet(d, rs, stats))
    for (cat, dossier), rs in par_scene.items():
        cle = re.sub(r"_scene$", "", dossier)
        nom = _nom_scene_court(cle) or _propre(cle)
        if cat == "mq":
            nom += " (Master Quest)"
        res.update(_noms_scene(cle, rs, nom, stats))
    return res, stats


_CACHE = None


def _cache():
    global _CACHE
    if _CACHE is None:
        try:
            with gzip.open(CACHE, "rt", encoding="utf-8") as f:
                _CACHE = json.load(f)
        except Exception:
            _CACHE = {}
    return _CACHE


def nom_ressource(chemin):
    """Nom lisible d'une ressource du jeu d'origine ; le nom technique pour les autres (mods)."""
    return _cache().get(chemin) or chemin.split("/")[-1]


def nom_dossier(chemin):
    """Nom lisible d'un dossier du jeu (objects/xxx ou scenes/.../xxx_scene), ou "" s'il n'y en a pas."""
    p = chemin.strip("/").split("/")
    if p[0] == "objects" and len(p) == 2:
        return nom_objet(p[1])
    if p[0] == "scenes" and len(p) == 3 and p[2].endswith("_scene"):
        cle = p[2][:-6]
        n = _nom_scene_court(cle)
        return (n + (" (Master Quest)" if p[1] == "mq" else "")) if n else ""
    return ""


def nom_sans_objet(chemin):
    """Nom lisible sans le début « Objet — » (pour un arbre déjà rangé par dossier)."""
    n = _cache().get(chemin)
    return n.split(" — ", 1)[-1] if n else chemin.split("/")[-1]


def a_un_nom(chemin):
    return chemin in _cache()


def nom_ressource_complet(chemin):
    """Pour les listes : le nom lisible, ou le chemin technique si la ressource n'est pas dans le cache."""
    return _cache().get(chemin) or chemin


def correspond(chemin, mots):
    """Vrai si tous les mots (minuscules) se trouvent dans le chemin technique ou dans le nom français."""
    t = (chemin + " " + _cache().get(chemin, "")).lower()
    return all(w in t for w in mots)


def _sans_accents(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def correspond_souple(chemin, mots):
    """Comme `correspond` mais sans tenir compte des accents (« epee » trouve « épée »)."""
    t = _sans_accents((chemin + " " + _cache().get(chemin, "")).lower())
    return all(_sans_accents(w) in t for w in mots)


def ecrire_cache(noms, sortie=CACHE):
    with gzip.open(sortie, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(noms, f, ensure_ascii=False, separators=(",", ":"))


def main(argv):
    from .archive import Archive
    from . import config
    src = Path(argv[0]).expanduser() if argv else None
    archive = None
    for c in ([src / "build-cmake/soh/oot.o2r", src / "soh/build-cmake/soh/oot.o2r"] if src else []):
        if c.exists():
            archive = Archive(str(c))
            break
    if archive is None and len(argv) > 1:
        archive = Archive(argv[1])
    if archive is None:
        print("Usage : python -m sohmod.noms <dossier des sources> [oot.o2r]")
        return 1
    noms, stats = generer_noms(archive)
    ecrire_cache(noms)
    print(f"{len(noms)} ressources nommées -> {CACHE} ({CACHE.stat().st_size // 1024} Ko)")
    print(f"mots traduits : {100 - 100 * stats['inconnus'] / max(1, stats['mots']):.0f} %")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
