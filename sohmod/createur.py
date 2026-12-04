"""Créer un personnage : un acteur « SohModPerso » ajouté à SoH, dont le comportement vient de tables générées.

Comment ça marche (tout a été vérifié dans les sources de SoH) :
  - SoH sait ajouter des acteurs pendant l'exécution : ActorDB::Instance->AddEntry(ActorDBInit) (soh/soh/ActorDB.cpp).
    Un seul acteur est ajouté pour tous les personnages créés. Son numéro est FIXE : ACTOR_ID_EXTRA_MAX
    = ACTOR_ID_MAX + 2 (0x1D9 dans la version actuelle ; ACTOR_ID_MAX + 1 est pris par En_Partner, l'acteur « Ivan »).
    Ce numéro ne change donc jamais d'un lancement à l'autre et peut être écrit dans les scènes du mod.
  - Le paramètre (params) de l'acteur dans la scène est le numéro du personnage (0 à 63).
  - L'acteur dépend seulement de GAMEPLAY_KEEP (toujours chargé) : les squelettes et animations du jeu sont
    donnés par leur chemin ("__OTR__objects/...") que SkelAnime_Init / Animation_Change savent lire.

Un personnage = projet/personnages_crees/<nom>.json (réglages) + <nom>.cpp (ses scripts : jamais écrasé).
Fichiers générés (réécrits à chaque enregistrement) dans projet/scripts/ :
    personnages_crees_auto.cpp   l'acteur, les tables des personnages, l'API
    sohmod_commun_auto.cpp       la mémoire (drapeaux) gardée dans la sauvegarde
    sohmod_perso_api.h           les fonctions françaises des scripts
"""
import json
import math
import re
import struct
import unicodedata
from pathlib import Path

from . import textes as T_
from . import textures as TX
from .archive import CODES, Entete
from .modeles import crc64

DOSSIER_CPP = Path(__file__).resolve().parent / "cpp_createur"
NOM_DOSSIER = "personnages_crees"
MAX_PERSOS = 64
ID_MESSAGE_DEBUT = 0x9000
ID_ACTEUR_DEFAUT = 0x1D9   # ACTOR_ID_MAX (0x1D7) + 2 dans la version actuelle de SoH
LANGUES = ("fra", "nes", "ger")
ECHELLE_SQUELETTE = 0.01   # échelle de base des acteurs à squelette (comme la plupart des PNJ du jeu)
ECHELLE_MODELE = 0.1       # modèles Blender : 1 m Blender = 1000 unités du modèle = 100 unités du jeu
PREFIXE_MODELE = "objects/sohmod_perso/"

COMPORTEMENTS = [  # (clé, texte affiché, aide)
    ("parler", "Parler quand on lui parle (bouton A)", "Un « ! » apparaît, Link peut lui parler."),
    ("regarder", "Regarder Link quand il est près", "Il se tourne vers Link."),
    ("hasard", "Se promener au hasard autour de son point de départ", "Il marche un peu, s'arrête, repart."),
    ("suivre", "Suivre Link", "Il marche derrière Link et s'arrête près de lui."),
    ("donner", "Donner un objet après avoir parlé (une seule fois)", "Il tend l'objet à Link quand la conversation est finie."),
    ("enchainer", "Dire le dialogue suivant à chaque fois qu'on lui parle", "Le dernier dialogue se répète."),
    ("ennemi", "C'est un ennemi (poursuit Link, le blesse, a des points de vie)", "Il perd des points de vie quand Link le frappe."),
]

DEFAUT = {
    "nom": "Nouveau personnage",
    "numero": 0,
    "apparence": {"type": "squelette", "squelette": "", "animations": {}},
    "taille": 1.0,
    "ombre": 20.0,
    "rayon": 20,
    "hauteur": 46,
    "comportements": {"parler": True, "regarder": True, "hasard": False, "suivre": False, "donner": False,
                      "enchainer": False, "ennemi": False},
    "vitesse": 2.0,
    "pv": 3,
    "degats": 1,
    "dialogues": [{"id": None, "texte": "Bonjour, je suis un nouveau personnage !"}],
    "objet": 0,
    "placements": [],
}

NOMS_ANIMATIONS = ("repos", "marche", "parole", "mort")


# ------------------------------------------------------------------ noms / dossiers
def slug(nom):
    s = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_") or "perso"
    return "p_" + s if s[0].isdigit() else s


def racine(projet):
    return Path(projet.dossier) / NOM_DOSSIER


def fichier_json(projet, perso):
    return racine(projet) / f"{slug(perso['nom'])}.json"


def fichier_cpp(projet, perso):
    return racine(projet) / f"{slug(perso['nom'])}.cpp"


def dossier_modele(projet, perso):
    return racine(projet) / slug(perso["nom"])


def id_acteur(sources=None):
    """Numéro de l'acteur SohModPerso dans les scènes : ACTOR_ID_MAX + 2 (nombre d'entrées de actor_table.h + 2)."""
    from . import donnees
    if donnees.sources_ok(sources):
        t = (Path(sources).expanduser() / "soh/include/tables/actor_table.h").read_text()
        n = len(re.findall(r"/\* 0x[0-9A-Fa-f]+ \*/\s*DEFINE_ACTOR\w*\(", t))
        if n:
            return n + 2
    return ID_ACTEUR_DEFAUT


# ------------------------------------------------------------------ lecture / écriture
def _complet(d):
    out = json.loads(json.dumps(DEFAUT))
    for k, v in d.items():
        if k in ("apparence", "comportements") and isinstance(v, dict):
            out[k].update(v)
        else:
            out[k] = v
    return out


def charger_tous(projet):
    out = []
    r = racine(projet)
    if not r.is_dir():
        return out
    for f in sorted(r.glob("*.json")):
        try:
            out.append(_complet(json.loads(f.read_text())))
        except (OSError, ValueError):
            continue
    out.sort(key=lambda p: p["numero"])
    return out


def nouveau(projet, nom):
    """Crée un personnage vide (réglages + script prêt à remplir). -> dict, ou ValueError s'il n'y a plus de place."""
    persos = charger_tous(projet)
    if len(persos) >= MAX_PERSOS:
        raise ValueError(f"Il y a déjà {MAX_PERSOS} personnages : c'est le maximum.")
    if any(slug(p["nom"]) == slug(nom) for p in persos):
        raise ValueError("Un personnage porte déjà ce nom (ou un nom trop proche).")
    pris = {p["numero"] for p in persos}
    p = _complet({"nom": nom, "numero": next(i for i in range(MAX_PERSOS) if i not in pris)})
    enregistrer(projet, p)
    return p


def enregistrer(projet, perso, ancien_nom=None):
    """Écrit le .json (et le .cpp s'il n'existe pas), choisit les numéros de messages, régénère le C++."""
    racine(projet).mkdir(parents=True, exist_ok=True)
    if ancien_nom and slug(ancien_nom) != slug(perso["nom"]):
        renommer(projet, ancien_nom, perso["nom"])
    attribuer_ids_messages(projet, perso)
    fichier_json(projet, perso).write_text(json.dumps(perso, indent=2, ensure_ascii=False))
    creer_script_si_absent(projet, perso)
    generer(projet)


def renommer(projet, ancien, nouveau_nom):
    """Le script suit le personnage (on change le nom des fonctions dedans)."""
    a, n = slug(ancien), slug(nouveau_nom)
    r = racine(projet)
    for ext in (".json", ".cpp"):
        f = r / f"{a}{ext}"
        if f.exists():
            f.rename(r / f"{n}{ext}")
    cpp = r / f"{n}.cpp"
    if cpp.exists():
        cpp.write_text(re.sub(rf"\b{re.escape(a)}_(quand_il_apparait|a_chaque_image|quand_on_lui_parle|quand_il_meurt)\b",
                              rf"{n}_\1", cpp.read_text()))
    d = r / a
    if d.is_dir() and not (r / n).exists():
        d.rename(r / n)


def supprimer(projet, perso):
    """Supprime le personnage ; son script est mis de côté dans personnages_crees/_supprimes/."""
    r = racine(projet)
    s = slug(perso["nom"])
    retirer_placements(projet, perso)
    (r / f"{s}.json").unlink(missing_ok=True)
    cpp = r / f"{s}.cpp"
    if cpp.exists():
        (r / "_supprimes").mkdir(exist_ok=True)
        cpp.replace(r / "_supprimes" / cpp.name)
    generer(projet)


# ------------------------------------------------------------------ dialogues
def ids_pris(projet):
    """Numéros de messages déjà utilisés : ceux du jeu, ceux de textes/*.txt, ceux des personnages créés."""
    pris = set()
    try:
        for lg, nom in (("fra", "fra_message_data_static"),):
            pris |= {m[0] for m in T_.lire_ressource(projet.archive.lire(f"text/{nom}/{nom}"))}
    except Exception:
        pass
    for f in (Path(projet.dossier) / "textes").glob("*.txt"):
        pris |= {int(m, 16) for m in re.findall(r"^=== 0x([0-9A-Fa-f]+)", f.read_text(errors="replace"), re.M)}
    for p in charger_tous(projet):
        pris |= {d["id"] for d in p["dialogues"] if d.get("id")}
    return pris


def attribuer_ids_messages(projet, perso):
    manque = [d for d in perso["dialogues"] if not d.get("id")]
    if not manque:
        return
    pris = ids_pris(projet)
    n = ID_MESSAGE_DEBUT
    for d in manque:
        while n in pris:
            n += 1
        d["id"] = n
        pris.add(n)


def nettoyer_texte(t):
    """Remplace les caractères que le jeu n'a pas."""
    for a, b in (("œ", "oe"), ("Œ", "Oe"), ("«", '"'), ("»", '"'), ("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'),
                 ("…", "..."), ("–", "-"), ("—", "-"), (" ", " "), ("\r", "")):
        t = t.replace(a, b)
    return t


def _longueur_visible(ligne):
    return len(re.sub(r"\{[^}]*\}", "", ligne))


def mettre_en_page(texte, largeur=34, lignes_par_bulle=3):
    """Texte libre -> texte du jeu : retours à la ligne automatiques, nouvelle bulle toutes les 3 lignes.
    Une ligne vide dans ton texte = nouvelle bulle. Si tu écris toi-même {BOX_BREAK}, on ne touche à rien."""
    texte = nettoyer_texte(texte).strip("\n")
    if "{BOX_BREAK" in texte:
        return texte
    bulles = []
    for para in re.split(r"\n\s*\n", texte):
        lignes = []
        for brut in para.split("\n"):
            mots, cur = brut.split(" "), ""
            for m in mots:
                if cur and _longueur_visible(cur + " " + m) > largeur:
                    lignes.append(cur)
                    cur = m
                else:
                    cur = (cur + " " + m) if cur else m
            lignes.append(cur)
        for i in range(0, len(lignes), lignes_par_bulle):
            bulles.append("\n".join(lignes[i:i + lignes_par_bulle]))
    return "{BOX_BREAK}\n".join(bulles)


def apercu(texte):
    """-> liste de bulles (chaque bulle = texte affiché), ou ErreurTexte si le texte est impossible dans le jeu."""
    mep = mettre_en_page(texte)
    T_.encoder_message(mep)  # vérifie
    return [re.sub(r"\{[^}]*\}", "", b) for b in re.split(r"\{BOX_BREAK(?::[^}]*)?\}\n?", mep)]


def messages(perso):
    """-> [(id, type, position, octets)] des dialogues du personnage (prêts pour la ressource de texte)"""
    return [(d["id"], 0, 0, T_.encoder_message(mettre_en_page(d["texte"]), d["id"]))
            for d in perso["dialogues"] if d.get("id")]


# ------------------------------------------------------------------ catalogue d'apparences
def squelettes_du_jeu(archive):
    """-> [chemin] de tous les squelettes utilisables (sans Link : ses animations sont d'un autre type)"""
    from . import animations
    out = []
    for n in archive.noms("Skel"):
        if not n.startswith("objects/") or animations.est_link(n):
            continue
        e = archive.entete(n)
        if e and e.nom_type == "Skeleton":
            out.append(n)
    return sorted(out)


def squelette_flex(archive, chemin):
    """Les squelettes « flex » (les plus courants) ont leur type à 1 au début de la ressource."""
    from .archive import TAILLE_ENTETE
    return archive.lire(chemin)[TAILLE_ENTETE] == 1


def animations_du_squelette(archive, chemin):
    """Animations qui vont avec ce squelette (même nombre de membres). Pour les humanoïdes du jeu (Kokiri...),
    on ajoute celles de object_os_anime, partagées entre plusieurs personnages."""
    from . import animations
    from .modeles import lire_squelette
    try:
        out = animations.liste_animations(archive, chemin)
        nb = len(lire_squelette(archive.lire(chemin)))
        for n in archive.noms("objects/object_os_anime/"):
            e = archive.entete(n)
            if e and e.nom_type == "Animation" and n not in out and animations._nb_articulations(archive.lire(n)) == nb + 1:
                out.append(n)
        return sorted(out)
    except Exception:
        return []


def animation_par_defaut(anims, nom):
    """Devine une animation de repos / marche / parole / mort d'après les noms."""
    motifs = {"repos": ("wait", "idle", "stand", "stay"), "marche": ("walk", "run"),
              "parole": ("talk", "speak"), "mort": ("die", "dead", "death", "down")}[nom]
    for m in motifs:
        for a in anims:
            if m in a.split("/")[-1].lower():
                return a
    return anims[0] if (nom == "repos" and anims) else ""


# ------------------------------------------------------------------ modèle fait dans Blender
def preparer_blender(projet, perso):
    d = dossier_modele(projet, perso)
    d.mkdir(parents=True, exist_ok=True)
    (d / "config.json").write_text(json.dumps({"nom": perso["nom"]}))
    return d


def ouvrir_blender(projet, perso):
    import subprocess
    from . import gui
    d = preparer_blender(projet, perso)
    script = str(Path(__file__).resolve().parent / "blender_perso.py")
    blend = d / "perso.blend"
    args = [str(blend), "--python", script] if blend.exists() else ["--python", script, "--", "--creer", str(d / "config.json")]
    return subprocess.Popen(gui.commande_blender(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def modele_exporte(projet, perso):
    return (dossier_modele(projet, perso) / "perso.json").exists()


def construire_modele(perso, modele, dossier_img):
    """Triangles exportés par Blender -> display list + sommets + textures du jeu. -> {chemin: octets}, chemin de la DL"""
    from . import creation as C
    s = slug(perso["nom"])
    base = f"{PREFIXE_MODELE}{s}"
    res = {}
    mats = []
    for i, m in enumerate(modele["materiaux"]):
        img = m.get("image")
        if img and not Path(img).is_absolute():
            img = str(Path(dossier_img) / img)
        if img and Path(img).exists():
            w, h, brut = C.preparer_texture(img)
            chemin = f"{base}_Tex_{i}"
            res[chemin] = TX.ressource("rgba16", w, h, brut)
            mats.append((chemin, w, h, m.get("transparent", False), None))
        else:
            mats.append((None, 32, 32, False, m.get("couleur") or [200, 200, 200]))
    e = C.Ecrivain()
    dl = f"{base}_DL"
    vtx_chemin = f"{base}_Vtx"
    e.b += bytes([4]) + bytes(7)
    e.cmd_hash(0x33000000, 0xBEEFBEEF, dl)
    e.cmd(0xE7000000)
    vtx, nb = [], 0
    for mi, (tex, w, h, coupe, coul) in enumerate(mats):
        tris = [t for t in modele["triangles"] if t["mat"] == mi]
        if not tris:
            continue
        if tex:
            C.charger_texture(e, tex, w, h, coupe)
        else:
            e.cmd(0xE7000000)
            e.cmd(0xE3001001, 0)
            e.cmd(0xD7000000, 0)
            e.cmd(*C.CC_SHADE)
            e.cmd(0xE200001C, 0xC8112078)
            e.cmd(0xD9000000, 0x00210405)
        for p in range(0, len(tris), 10):
            paquet = tris[p:p + 10]
            debut = len(vtx)
            for t in paquet:
                us = [(q.get("uv") or (0, 0))[0] for q in t["sommets"]]
                vs = [(q.get("uv") or (0, 0))[1] for q in t["sommets"]]
                du, dv = math.floor(min(us)), math.floor(min(vs))
                for q in t["sommets"]:
                    uv = q.get("uv") or (0, 0)
                    x, y, z = (max(-32768, min(32767, int(round(c)))) for c in q["pos"])
                    u, v = uv[0] - du, uv[1] - dv
                    couleur = q.get("col") or (list(coul) + [255] if coul else [255, 255, 255, 255])
                    col = [max(0, min(255, int(round(c)))) for c in (list(couleur) + [255])[:4]]
                    vtx.append((x, y, z, 0, max(-32768, min(32767, int(round(u * w * 32)))),
                                max(-32768, min(32767, int(round((1 - v) * h * 32)))), *col))
            n = len(paquet) * 3
            e.cmd_hash(0x32000000 | (n << 12) | (n << 1), debut * 16, vtx_chemin)
            for j in range(0, len(paquet), 2):
                a = (j * 3 * 2 << 16) | ((j * 3 + 1) * 2 << 8) | ((j * 3 + 2) * 2)
                if j + 1 < len(paquet):
                    b = ((j * 3 + 3) * 2 << 16) | ((j * 3 + 4) * 2 << 8) | ((j * 3 + 5) * 2)
                    e.cmd(0x06000000 | a, b)
                else:
                    e.cmd(0x05000000 | a, 0)
    e.cmd(0xE7000000)
    e.cmd(0xDF000000)
    res[dl] = Entete(CODES["DisplayList"]).octets() + bytes(e.b)
    res[vtx_chemin] = Entete(CODES["Vertex"]).octets() + struct.pack("<I", len(vtx)) + \
        b"".join(struct.pack("<hhhHhhBBBB", *v) for v in vtx)
    return res, dl, len(modele["triangles"])


# ------------------------------------------------------------------ génération du C++
def _c(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _f(x):
    return f"{float(x):.4f}f"


MODELE_SCRIPT = '''// Script du personnage « {nom} » — ce fichier est à TOI : SohModder ne le réécrit jamais.
// C'est du C++ compilé dans SoH. Les lignes qui commencent par // sont des commentaires.
// Aide : docs/18-creer-un-personnage.md (bouton « 📖 Tutos et aide »).
//
// Fonctions que tu peux utiliser (« moi » = ce personnage) :
//   dire(moi, 2)                  dit le dialogue n°2 de ta liste (n°1 = le premier)
//   donner(moi, GI_RUPEE_BLUE)    donne un objet à Link
//   jouer_animation(moi, "marche")  lance une animation ("repos", "marche", "parole", "mort"...)
//   aller_vers_link(moi, 2.0f)    avance vers Link (à appeler à chaque image)
//   aller_vers(moi, x, z, 2.0f)   avance vers un point
//   arreter(moi)                  s'arrête
//   regarder_link(moi)            se tourne vers Link
//   distance_link(moi)            distance à Link (100 = environ 1 mètre)
//   fois_parle(moi)               combien de fois Link lui a parlé
//   drapeau(n) / mettre_drapeau(n)  mémoire « oui / non » numérotée de 0 à 255, gardée dans la sauvegarde
//   memoire(moi, 0..3) / mettre_memoire(moi, case, valeur)  4 petits nombres à lui, gardés dans la sauvegarde
//   vie(moi) / mettre_vie(moi, pv)  points de vie
//   tourner(moi, degres), placer(moi, x, y, z), changer_taille(moi, 1.5f), jouer_son(moi, NA_SE_...)
//   disparaitre(moi)              il disparaît
// Tu peux aussi appeler les fonctions de SoH : Rupees_ChangeBy(10), Health_ChangeBy(gPlayState, 0x10)...
#include "sohmod_perso_api.h"

// Appelée UNE FOIS, quand le personnage apparaît (quand Link arrive dans la scène).
void {s}_quand_il_apparait(Perso* moi) {{
}}

// Appelée 20 fois par seconde, tant que le personnage est là.
void {s}_a_chaque_image(Perso* moi) {{
    // Exemple : il suit Link quand Link a mis le drapeau n°1 :
    // if (drapeau(1)) {{
    //     aller_vers_link(moi, 2.0f);
    // }}
}}

// Appelée quand Link lui parle (bouton A), juste après que la bulle s'est ouverte.
void {s}_quand_on_lui_parle(Perso* moi) {{
    // Exemple : la deuxième fois, il dit son deuxième dialogue :
    // if (fois_parle(moi) >= 2) {{
    //     dire(moi, 2);
    // }}
}}

// Appelée quand il meurt (seulement pour les ennemis).
void {s}_quand_il_meurt(Perso* moi) {{
    // Exemple : 5 rubis pour Link
    // Rupees_ChangeBy(5);
}}
'''


def creer_script_si_absent(projet, perso):
    f = fichier_cpp(projet, perso)
    if not f.exists():
        f.write_text(MODELE_SCRIPT.format(nom=perso["nom"], s=slug(perso["nom"])))
    return f


def _bits(perso):
    c = perso["comportements"]
    noms = {"parler": "C_PARLER", "regarder": "C_REGARDER", "hasard": "C_HASARD", "suivre": "C_SUIVRE",
            "donner": "C_DONNER", "ennemi": "C_ENNEMI", "enchainer": "C_ENCHAINER"}
    bits = [v for k, v in noms.items() if c.get(k)]
    return " | ".join(bits) if bits else "0"


def _tables(persos, exportes=()):
    """-> (déclarations des fonctions de script, tables C++ des personnages)"""
    decl = []
    for p in persos:
        s = slug(p["nom"])
        decl.append(f"// {p['nom']}")
        for f in ("quand_il_apparait", "a_chaque_image", "quand_on_lui_parle", "quand_il_meurt"):
            decl.append(f"void {s}_{f}(Perso* moi);")
    pre_all, defs = [], []
    for p in persos:
        s = slug(p["nom"])
        a = p["apparence"]
        sq = a["type"] == "squelette" and a.get("squelette")
        anims = [(n, c) for n, c in a.get("animations", {}).items() if c] if sq else []
        pre_all.append(f"static const AnimDef gAnims_{s}[] = {{")
        pre_all += [f'    {{ {_c(n)}, {_c("__OTR__" + c)} }},' for n, c in anims] or ["    { NULL, NULL },"]
        pre_all.append("};")
        ids = [d["id"] for d in p["dialogues"] if d.get("id")]
        pre_all.append(f"static const unsigned short gTextes_{s}[] = {{ "
                       + (", ".join(f"0x{i:04X}" for i in ids) or "0") + " };")
        flex = 1 if (sq and a.get("flex", True)) else 0
        echelle = (ECHELLE_SQUELETTE if sq else ECHELLE_MODELE) * float(p["taille"])
        modele = "NULL" if sq or a["type"] != "modele" or s not in exportes else _c(f"__OTR__{PREFIXE_MODELE}{s}_DL")
        degats = max(1, int(p["degats"])) * 8
        defs += [f"    {{ {_c(p['nom'])}, {p['numero']},",
                 f"      {_c('__OTR__' + a['squelette']) if sq else 'NULL'}, {flex}, {modele},",
                 f"      {_f(echelle)}, {_f(p['ombre'])}, {_f(p['rayon'])}, {_f(p['hauteur'])},",
                 f"      {_bits(p)}, {_f(p['vitesse'])},",
                 f"      {len(ids)}, gTextes_{s},",
                 f"      {int(p['objet'])}, {max(1, int(p['pv']))}, {degats},",
                 f"      {len(anims)}, gAnims_{s},",
                 f"      {s}_quand_il_apparait, {s}_a_chaque_image, {s}_quand_on_lui_parle, {s}_quand_il_meurt }},"]
    decl_txt = "\n".join(decl)
    tables = "\n".join(pre_all + [""] + ["static const DefPerso gDefs[] = {"] + defs + ["};"])
    return decl_txt, tables


def scripts_acteurs(projet):
    """Scripts de personnages du jeu (générés par l'onglet Personnages) : ils utilisent aussi l'API."""
    d = Path(projet.dossier) / "scripts"
    return [f for f in sorted(d.glob("*.cpp")) if "sohmod_perso_api.h" in f.read_text(errors="replace")] if d.is_dir() else []


def fichiers_generes(projet):
    d = Path(projet.dossier) / "scripts"
    return d / "personnages_crees_auto.cpp", d / "sohmod_commun_auto.cpp", d / "sohmod_perso_api.h"


def generer(projet):
    """Écrit (ou supprime) les fichiers C++ générés. -> liste des fichiers écrits"""
    auto, commun, api = fichiers_generes(projet)
    persos = charger_tous(projet)
    ecrits = []

    def ecrire(f, texte):
        f.parent.mkdir(parents=True, exist_ok=True)
        if not f.exists() or f.read_text() != texte:
            f.write_text(texte)
        ecrits.append(f)

    if persos or scripts_acteurs(projet):
        ecrire(api, (DOSSIER_CPP / "sohmod_perso_api.h").read_text())
        ecrire(commun, (DOSSIER_CPP / "commun.cpp.tpl").read_text())
    else:
        api.unlink(missing_ok=True)
        commun.unlink(missing_ok=True)
    if persos:
        decl, tables = _tables(persos, {slug(p['nom']) for p in persos if modele_exporte(projet, p)})
        tpl = (DOSSIER_CPP / "perso.cpp.tpl").read_text()
        ecrire(auto, tpl.replace("@@DECLARATIONS@@", decl).replace("@@TABLES@@", tables)
               .replace("@@ID_ACTEUR@@", str(id_acteur(projet.conf.get("sources_soh")))))
        for p in persos:
            creer_script_si_absent(projet, p)
    else:
        auto.unlink(missing_ok=True)
    return ecrits


def a_recompiler(projet):
    """Vrai si un fichier C++ du mod diffère de la copie compilée dans SoH (ou n'y est pas)."""
    from . import scripts
    src = projet.conf.get("sources_soh")
    if not src:
        return False
    nom = re.sub(r"\W", "_", projet.conf["nom"])
    dest = Path(src).expanduser() / "soh/soh/Enhancements/sohmod" / nom
    for f in scripts.fichiers_a_deployer(projet):
        c = dest / f.name
        if not c.exists() or c.read_bytes() != f.read_bytes():
            return True
    return False


# ------------------------------------------------------------------ placement dans une scène
def _scenes_sources(sources):
    """-> ({dossier de scène (spot04): SCENE_KOKIRI_FOREST}, {SCENE_X: (entrée, spawn)})"""
    base = Path(sources).expanduser() / "soh/include/tables"
    sc = {a: b for a, b in re.findall(r"DEFINE_SCENE\((\w+)_scene,\s*\w+,\s*(SCENE_\w+),", (base / "scene_table.h").read_text())}
    ent = {}
    for num, scene, spawn in re.findall(r"/\* (0x[0-9A-Fa-f]+) \*/ DEFINE_ENTRANCE\(ENTR_\w+,\s*(SCENE_\w+),\s*(\d+),",
                                        (base / "entrance_table.h").read_text()):
        ent.setdefault(scene, (int(num, 16), int(spawn)))
    return sc, ent


def entree_de_scene(sources, scene):
    """Première entrée du jeu qui mène à cette scène. -> (numéro d'entrée, numéro de départ) ou None"""
    try:
        sc, ent = _scenes_sources(sources)
    except OSError:
        return None
    return ent.get(sc.get(scene))


def point_de_depart(projet, scene):
    """Où Link arrive dans cette scène. -> (ressource de la salle, x, y, z, rotation, numéro d'entrée ou None)"""
    from . import scenes
    if scene.startswith("sohmod_"):
        return _point_de_depart_lieu(projet, scene[len("sohmod_"):])
    A = projet.archive
    salles = scenes.scenes(A).get(scene)
    if not salles:
        raise ValueError(f"Scène inconnue : {scene}")
    sources = projet.conf.get("sources_soh")
    e = entree_de_scene(sources, scene) if sources else None
    num, spawn = e if e else (None, 0)
    scene_res = salles[0].rsplit("/", 1)[0] + f"/{scene}_scene"
    salle, x, y, z, ry = salles[0], 0, 0, 0, 0
    if scene_res in A:
        data = A.lire(scene_res)
        cmds = scenes.lire_commandes(data)
        departs = next((c["acteurs"] for c in cmds if c["id"] == 0x00), [])
        idx_salle = 0
        for c in cmds:  # liste des entrées : (numéro de départ, salle)
            if c["id"] == 0x06:
                from .archive import TAILLE_ENTETE
                n = struct.unpack_from("<I", data, c["debut"] + 4)[0]
                paires = [struct.unpack_from("<bb", data, c["debut"] + 8 + 2 * i) for i in range(n)]
                if spawn < len(paires):
                    spawn, idx_salle = paires[spawn]
        if departs:
            d = departs[min(max(spawn, 0), len(departs) - 1)]
            ry = d["ry"] if d["ry"] < 0x8000 else d["ry"] - 0x10000
            x, y, z = d["x"], d["y"], d["z"]
            # un peu devant Link (Link regarde dans la direction ry : 0x8000 = 180 degrés)
            ang = ry / 32768.0 * math.pi
            x, z = x + 70 * math.sin(ang), z + 70 * math.cos(ang)
        if idx_salle < len(salles):
            salle = salles[idx_salle]
    return salle, int(round(x)), int(round(y)), int(round(z)), ry, num


def _point_de_depart_lieu(projet, sl):
    """Un lieu de « Mes lieux » : le premier « Départ de Link » du lieu (lieux/<lieu>/export.json).
    -> (ressource de la salle, x, y, z, rotation, "mod:<lieu>:<départ>" : valeur pour lieux_communs.preparer_lancement)"""
    from . import lieux
    exp = lieux.exporte(projet, sl)
    if not exp or not exp.get("departs"):
        raise ValueError("ce lieu n'a pas encore de « Départ de Link » exporté : ouvre-le dans Blender (Mes lieux), puis Ctrl+S")
    dep = sorted(exp["departs"], key=lambda d: d["index"])[0]
    ry = int(dep.get("ry", 0))
    ang = ry / 32768.0 * math.pi
    r = int(dep.get("salle", 0))
    nom = lieux.PREFIXE + sl
    return (f"scenes/shared/{nom}/{nom}_room_{r}", int(round(dep["x"] + 70 * math.sin(ang))), int(round(dep["y"])),
            int(round(dep["z"] + 70 * math.cos(ang))), ry, f"mod:{sl}:{dep['index']}")


def _acteurs_de_couche(projet, ressource):
    from . import scenes
    d = scenes.dossier_couche(projet, ressource)
    acteurs = scenes.acteurs_du_mod(d)
    if acteurs is None:
        acteurs = [dict(a) for a in scenes.contenu(projet.archive, ressource)[0]]
    return d, acteurs


def _ecrire_couche(d, ressource, acteurs):
    d.mkdir(parents=True, exist_ok=True)
    (d / "couche.json").write_text(json.dumps({"ressource": ressource}))
    (d / "acteurs.json").write_text(json.dumps({"acteurs": acteurs}))


def placer(projet, perso, scene, pos=None):
    """Ajoute le personnage dans la salle où Link arrive dans cette scène (ou à pos = (salle, x, y, z, ry)).
    -> (placement, numéro d'entrée pour y aller)"""
    from . import lieux, scenes
    salle, x, y, z, ry, entree = point_de_depart(projet, scene)
    if pos:
        salle, x, y, z, ry = pos
    ident = id_acteur(projet.conf.get("sources_soh"))
    lieu = scenes.lieu_de(salle)
    if lieu:   # un de tes lieux : ses acteurs vivent dans lieux/<lieu>/export.json (source unique)
        acteurs = [a for a in lieux.acteurs_salle(projet, lieu[0], lieu[1]) if not (a["id"] == ident and a["params"] == perso["numero"])]
    else:
        d, acteurs = _acteurs_de_couche(projet, salle)
        acteurs = [a for a in acteurs if not (a["id"] == ident and a["params"] == perso["numero"])]
    # le personnage regarde vers Link (qui arrive derrière lui)
    acteurs.append({"id": ident, "x": x, "y": y, "z": z, "rx": 0, "ry": (ry + 0x8000) % 0x10000 - 0x8000 if ry else 0x7FFF,
                    "rz": 0, "params": perso["numero"], "nom": perso.get("nom", "Personnage créé")})
    if lieu:
        lieux.ecrire_acteurs(projet, lieu[0], lieu[1], acteurs)
    else:
        _ecrire_couche(d, salle, acteurs)
    pl = {"scene": scene, "salle": salle, "x": x, "y": y, "z": z, "entree": entree}
    perso["placements"] = [q for q in perso.get("placements", []) if q.get("salle") != salle] + [pl]
    enregistrer(projet, perso)
    return pl


def retirer_placements(projet, perso):
    """Enlève le personnage de toutes les scènes du mod."""
    from . import lieux, scenes
    ident = id_acteur(projet.conf.get("sources_soh"))
    for pl in perso.get("placements", []):
        lieu = scenes.lieu_de(pl["salle"])
        if lieu:   # un de tes lieux (export.json)
            acteurs = lieux.acteurs_salle(projet, lieu[0], lieu[1])
            reste = [a for a in acteurs if not (a["id"] == ident and a["params"] == perso["numero"])]
            if len(reste) != len(acteurs):
                try:
                    lieux.ecrire_acteurs(projet, lieu[0], lieu[1], reste)
                except ValueError:
                    pass
            continue
        d, acteurs = _acteurs_de_couche(projet, pl["salle"])
        reste = [a for a in acteurs if not (a["id"] == ident and a["params"] == perso["numero"])]
        if len(reste) != len(acteurs):
            _ecrire_couche(d, pl["salle"], reste)
    perso["placements"] = []


# ------------------------------------------------------------------ intégration au mod
def appliquer_au_mod(projet, archive, res, avert):
    persos = charger_tous(projet)
    generer(projet)
    if not persos:
        return
    # textes : les dialogues dans les trois langues
    ajout = []
    for p in persos:
        try:
            ajout += messages(p)
        except T_.ErreurTexte as e:
            avert.append(f"personnage « {p['nom']} » : dialogue impossible ({e})")
    if ajout:
        for lg in LANGUES:
            nom = f"{lg}_message_data_static"
            chemin = f"text/{nom}/{nom}"
            if chemin not in archive and chemin not in res:
                continue
            base = {m[0]: m for m in T_.lire_ressource(res.get(chemin) or archive.lire(chemin))}
            ordre = list(base)
            for m in ajout:
                if m[0] not in base:
                    ordre.append(m[0])
                base[m[0]] = m
            res[chemin] = T_.ecrire_ressource([base[i] for i in ordre])
    # modèles faits dans Blender
    for p in persos:
        a = p["apparence"]
        if a["type"] != "modele":
            continue
        f = dossier_modele(projet, p) / "perso.json"
        if not f.exists():
            avert.append(f"personnage « {p['nom']} » : son modèle Blender n'est pas encore exporté (bouton « Modeler »)")
            continue
        r, dl, n = construire_modele(p, json.loads(f.read_text()), f.parent)
        res.update(r)
        avert.append(f"personnage « {p['nom']} » : modèle de {n} triangles")
    avert.append(f"{len(persos)} personnage(s) créé(s)" +
                 (" : il faut recompiler (onglet Scripts ou Créer un personnage)" if a_recompiler(projet) else ""))
