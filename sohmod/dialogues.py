"""Arbres de dialogue : des conversations qui se ramifient (choix à 2 ou 3 réponses), sans écrire de code.

Un arbre = des « bulles » (nœuds) reliées par des flèches :
  - une bulle simple a une suite (ou aucune : la conversation s'arrête) ;
  - une bulle avec choix a 2 ou 3 réponses ; chaque réponse a sa bulle suivante, ses conditions (SI) et ses actions.
Un arbre est lié à un personnage créé (onglet « Créer un personnage ») ou à un dialogue d'un PNJ du jeu
(le message d'origine est alors remplacé par la première bulle).

Fichiers : projet/dialogues.json (les arbres) -> projet/scripts/dialogues_auto.cpp (généré) + messages dans les textes du mod.

Comment le jeu lit la réponse (vérifié dans les sources de SoH) : quand une bulle a {TWO_CHOICE} / {THREE_CHOICE},
Message_GetState() rend TEXT_STATE_CHOICE et play->msgCtx.choiceIndex (0, 1 ou 2) est la réponse sous le curseur ;
le code généré (hook OnPlayerUpdate, avant Message_Update comme les vrais PNJ) attend Message_ShouldAdvance(), lit
choiceIndex, applique les actions puis appelle Message_ContinueTextbox() sur la bulle suivante (ou ferme la bulle).
Les bulles sans choix s'enchaînent avec {TEXTID:...} (le jeu s'en occupe tout seul).
"""
import json
import re
import uuid
from pathlib import Path

from . import createur, quetes
from . import textes as T_

FICHIER = "dialogues.json"
ID_MESSAGE_DEBUT = 0xB000
PREMIER_DRAPEAU = 127          # les drapeaux des dialogues sont numérotés de 127 vers le bas (quêtes : 255 vers le bas)
LARGEUR = 34
LIGNES_BULLE = 3               # lignes de texte par bulle (sans choix)
MAX_BULLES = 6                 # au-delà, la conversation d'une seule bulle devient longue : avertissement
LARGEUR_REPONSE = 22

# (clé, libellé, champ) ; champ : "drapeau" | "gi" | "entier" | "objet"
ACTIONS = {
    "drapeau": ("🚩 Mettre le drapeau", "drapeau"),
    "drapeau_non": ("🏳️ Enlever le drapeau", "drapeau"),
    "quete": ("📜 Ouvrir la quête (met le drapeau)", "drapeau"),
    "donner": ("🎁 Donner l'objet", "gi"),
    "rubis": ("💰 Rubis (+ donner, - prendre)", "entier"),
}
CONDITIONS = {
    "drapeau_mis": ("🚩 Le drapeau est mis", "drapeau"),
    "drapeau_non": ("🏳️ Le drapeau n'est pas mis", "drapeau"),
    "rubis": ("💰 Link a au moins ... rubis", "entier"),
}


# ------------------------------------------------------------------ fichier
def fichier(projet):
    return Path(projet.dossier) / FICHIER


def fichier_cpp(projet):
    return Path(projet.dossier) / "scripts" / "dialogues_auto.cpp"


def vide():
    return {"drapeaux": {}, "arbres": []}


def charger(projet):
    f = fichier(projet)
    d = vide()
    if f.exists():
        try:
            d.update(json.loads(f.read_text()))
        except (OSError, ValueError):
            pass
    return d


def enregistrer(projet, d):
    fichier(projet).write_text(json.dumps(d, ensure_ascii=False, indent=1))


def nouvel_id():
    return uuid.uuid4().hex[:6]


def nouveau_noeud(texte="Bonjour !", x=40, y=40):
    return {"id": nouvel_id(), "texte": texte, "x": x, "y": y, "suite": None, "choix": [], "actions": [], "id_msg": 0}


def nouvelle_reponse(texte="Oui"):
    return {"reponse": texte, "vers": None, "si": [], "actions": []}


def nouvel_arbre(nom="Nouvelle conversation"):
    n = nouveau_noeud("Salut, voyageur !", 40, 40)
    return {"nom": nom, "lie": {"type": "aucun", "perso": "", "numero": 1, "texte_id": 0}, "racine": n["id"], "noeuds": [n]}


def noeud(arbre, ident):
    for n in arbre["noeuds"]:
        if n["id"] == ident:
            return n
    return None


def ajouter_choix(n, nombre):
    """Passe la bulle à 0 (pas de choix), 2 ou 3 réponses (garde les réponses existantes)."""
    nombre = int(nombre)
    if nombre == 0:
        n["choix"] = []
        return
    n["suite"] = None
    base = ["Oui", "Non", "Peut-être"]
    while len(n["choix"]) < nombre:
        n["choix"].append(nouvelle_reponse(base[len(n["choix"])]))
    del n["choix"][nombre:]


def sorties(n):
    """-> [(étiquette, id de la bulle visée ou None)]"""
    if n["choix"]:
        return [(c["reponse"], c["vers"]) for c in n["choix"]]
    return [("", n["suite"])] if n.get("suite") else []


# ------------------------------------------------------------------ mise en page des bulles
def _lignes(texte):
    """Texte libre -> lignes de 34 caractères maximum (une ligne vide = nouvelle bulle : marqueur None)."""
    texte = createur.nettoyer_texte(texte).strip("\n")
    out = []
    for para in re.split(r"\n\s*\n", texte):
        for brut in para.split("\n"):
            cur = ""
            for m in brut.split(" "):
                if cur and createur._longueur_visible(cur + " " + m) > LARGEUR:
                    out.append(cur)
                    cur = m
                else:
                    cur = (cur + " " + m) if cur else m
            out.append(cur)
        out.append(None)
    if out and out[-1] is None:
        out.pop()
    return out


def texte_du_jeu(n, suite_id=None):
    """Bulle -> texte du jeu (avec {BOX_BREAK}, choix, {TEXTID}). suite_id : numéro de message de la suite."""
    lignes = _lignes(n.get("texte", ""))
    nc = len(n.get("choix", []))
    q = {0: LIGNES_BULLE, 2: 2, 3: 1}.get(nc, LIGNES_BULLE)
    # pages : séparées par les lignes vides voulues ; les pages trop longues sont coupées
    pages, cur = [], []
    for ligne in lignes + [None]:
        if ligne is None:
            if cur:
                pages.append(cur)
            cur = []
        else:
            cur.append(ligne)
    if not pages:
        pages = [[""]]
    final = []
    for k, p in enumerate(pages):
        derniere = k == len(pages) - 1
        if derniere and nc and len(p) > q:  # la question tient sur q lignes : le début passe dans des bulles avant
            tete, p = p[:-q], p[-q:]
            final += [tete[i:i + LIGNES_BULLE] for i in range(0, len(tete), LIGNES_BULLE)]
        elif not (derniere and nc):
            final += [p[i:i + LIGNES_BULLE] for i in range(0, len(p), LIGNES_BULLE)]
            continue
        final.append(p)
    corps = "{BOX_BREAK}\n".join("\n".join(p) for p in final)
    if nc:
        pad = q - len(final[-1])
        rep = "\n".join(createur.nettoyer_texte(c["reponse"]) for c in n["choix"])
        corps += "\n" * max(pad, 0) + "\n"
        corps += ("{TWO_CHOICE}" if nc == 2 else "{THREE_CHOICE}") + "{COLOR:ADJUSTABLE}" + rep + "{COLOR:DEFAULT}"
    elif suite_id:
        corps += "{TEXTID:0x%04X}" % suite_id
    return corps


def bulles_apercu(n):
    """-> (liste de pages [lignes], liste des réponses) pour l'aperçu ; ErreurTexte si impossible dans le jeu."""
    t = texte_du_jeu(n, 0x9999 if n.get("suite") else None)
    T_.encoder_message(t)
    pages = []
    corps = t
    reps = []
    m = re.search(r"\{(?:TWO|THREE)_CHOICE\}\{COLOR:ADJUSTABLE\}(.*)\{COLOR:DEFAULT\}$", t, re.S)
    if m:
        reps = m.group(1).split("\n")
        corps = t[:m.start()]
    corps = re.sub(r"\{TEXTID:[^}]*\}", "", corps)
    for p in re.split(r"\{BOX_BREAK\}\n?", corps):
        pages.append(p.rstrip("\n").split("\n") if p else [""])
    return pages, reps


# ------------------------------------------------------------------ vérifications
def verifier(arbre):
    """-> [(gravité 'erreur'|'attention'|'info', phrase)]"""
    out = []
    ids = {n["id"] for n in arbre["noeuds"]}
    if arbre.get("racine") not in ids:
        out.append(("erreur", "Il n'y a pas de première bulle."))
        return out
    nom = {n["id"]: f"« {resume(n)} »" for n in arbre["noeuds"]}
    for n in arbre["noeuds"]:
        if n.get("suite") and n["suite"] not in ids:
            out.append(("erreur", f"La bulle {nom[n['id']]} mène à une bulle qui n'existe plus."))
        for c in n["choix"]:
            if c["vers"] and c["vers"] not in ids:
                out.append(("erreur", f"La réponse « {c['reponse']} » de {nom[n['id']]} mène à une bulle qui n'existe plus."))
            elif not c["vers"]:
                out.append(("info", f"La réponse « {c['reponse']} » de {nom[n['id']]} termine la conversation."))
            if not c["reponse"].strip():
                out.append(("erreur", f"Une réponse de {nom[n['id']]} est vide."))
            if len(c["reponse"]) > LARGEUR_REPONSE:
                out.append(("attention", f"La réponse « {c['reponse']} » est trop longue ({len(c['reponse'])} lettres, "
                                         f"{LARGEUR_REPONSE} maximum) : elle sera coupée."))
        if not n["texte"].strip():
            out.append(("erreur", f"Une bulle est vide ({n['id']})."))
        try:
            pages, reps = bulles_apercu(n)
            if len(pages) > MAX_BULLES:
                out.append(("attention", f"La bulle {nom[n['id']]} fait {len(pages)} boîtes de texte à la suite : c'est long, "
                                         "coupe-la en plusieurs bulles."))
            nc = len(n["choix"])
            if nc and len(" ".join(n["texte"].split())) > 0 and len(_lignes(n["texte"])) > {2: 2, 3: 1}[nc] + 3 * 2:
                out.append(("attention", f"La question de {nom[n['id']]} est très longue."))
        except T_.ErreurTexte as e:
            out.append(("erreur", f"La bulle {nom[n['id']]} : {str(e).split(' : ', 1)[-1]}"))
    # bulles jamais atteintes
    vues, pile = set(), [arbre["racine"]]
    while pile:
        i = pile.pop()
        if i in vues or i not in ids:
            continue
        vues.add(i)
        pile += [v for _, v in sorties(noeud(arbre, i)) if v]
    for n in arbre["noeuds"]:
        if n["id"] not in vues:
            out.append(("attention", f"La bulle {nom[n['id']]} n'est reliée à rien : personne ne la verra."))
    # boucle sans sortie : un cycle dont aucune bulle ne peut atteindre une fin
    peut_finir = {n["id"] for n in arbre["noeuds"] if not [v for _, v in sorties(n) if v] or
                  (n["choix"] and any(not c["vers"] for c in n["choix"]))}
    change = True
    while change:
        change = False
        for n in arbre["noeuds"]:
            if n["id"] not in peut_finir and any(v in peut_finir for _, v in sorties(n) if v):
                peut_finir.add(n["id"])
                change = True
    for i in vues - peut_finir:
        out.append(("erreur", f"Branche sans fin : à partir de la bulle {nom[i]}, la conversation tourne en rond "
                              "sans jamais pouvoir s'arrêter (ajoute une réponse qui termine)."))
        break
    return out


def verifier_tout(projet, d=None):
    d = d or charger(projet)
    out = []
    persos = {p["nom"] for p in createur.charger_tous(projet)}
    for a in d["arbres"]:
        for g, t in verifier(a):
            out.append((g, f"[{a['nom']}] {t}"))
        lie = a["lie"]
        if lie["type"] == "perso" and lie["perso"] not in persos:
            out.append(("erreur", f"[{a['nom']}] le personnage « {lie['perso']} » n'existe pas."))
        if lie["type"] == "jeu" and not lie.get("texte_id"):
            out.append(("erreur", f"[{a['nom']}] choisis le numéro du dialogue du jeu à remplacer."))
        if lie["type"] == "aucun":
            out.append(("attention", f"[{a['nom']}] cet arbre n'est lié à personne : il ne se déclenchera jamais."))
    return out


def resume(n, n_car=24):
    t = " ".join(n.get("texte", "").split())
    return t if len(t) <= n_car else t[:n_car - 1] + "…"


# ------------------------------------------------------------------ drapeaux (numéros)
def numero_drapeau(projet, d, nom):
    nom = quetes.normaliser_nom(nom)
    deja = quetes.charger(projet).get("drapeaux", {})
    if nom in deja:   # même nom que dans les quêtes : même drapeau (c'est ce qui les relie)
        return deja[nom]
    tab = d.setdefault("drapeaux", {})
    if nom in tab:
        return tab[nom]
    pris = set(tab.values()) | set(deja.values())
    n = PREMIER_DRAPEAU
    while n in pris:
        n -= 1
    if n < 0:
        raise ValueError("Plus de drapeau libre (256 au maximum).")
    tab[nom] = n
    return n


# ------------------------------------------------------------------ numéros de messages
def ids_messages_autres(projet):
    pris = set(createur.ids_pris(projet))
    try:
        q = quetes.charger(projet)
        pris |= {e["id_msg"] for e in quetes.toutes_les_etapes(q) if e.get("id_msg")}
    except Exception:
        pass
    try:
        from . import ocarina
        pris |= {c["id_msg"] for c in ocarina.charger(projet)["chants"] if c.get("id_msg")}
    except Exception:
        pass
    return pris


def attribuer_ids(projet, d):
    """Numéro de message libre pour chaque bulle qui n'en a pas. -> True si quelque chose a changé"""
    tous = [n for a in d["arbres"] for n in a["noeuds"]]
    manque = [n for n in tous if not n.get("id_msg")]
    if not manque:
        return False
    pris = ids_messages_autres(projet) | {n["id_msg"] for n in tous if n.get("id_msg")}
    k = ID_MESSAGE_DEBUT
    for n in manque:
        while k in pris:
            k += 1
        n["id_msg"] = k
        pris.add(k)
    return True


def messages(d):
    """-> [(id, type, position, octets)] : une ressource de texte par bulle, avec choix et enchaînements"""
    out = []
    for a in d["arbres"]:
        for n in a["noeuds"]:
            suite = noeud(a, n["suite"]) if n.get("suite") and not n["choix"] else None
            t = texte_du_jeu(n, suite["id_msg"] if suite else None)
            out.append((n["id_msg"], 0, 0, T_.encoder_message(t, n["id_msg"])))
    return out


def id_message_perso(projet, a):
    """Numéro du dialogue du personnage créé que l'arbre remplace (on lui en crée un si besoin)."""
    persos = {p["nom"]: p for p in createur.charger_tous(projet)}
    p = persos.get(a["lie"]["perso"])
    if p is None:
        return 0
    k = max(1, int(a["lie"].get("numero", 1)))
    changed = False
    while len(p["dialogues"]) < k:
        p["dialogues"].append({"texte": "...", "id": 0})
        changed = True
    if not p["dialogues"][k - 1].get("id"):
        createur.attribuer_ids_messages(projet, p)
        changed = True
    if changed:
        createur.enregistrer(projet, p)
    return p["dialogues"][k - 1]["id"]


# ------------------------------------------------------------------ génération du C++
def _acte(projet, d, a, av, ctx):
    t = a.get("type")
    if t in ("drapeau", "quete"):
        return "{ A_DRAPEAU, %d, 1 }" % numero_drapeau(projet, d, a.get("drapeau") or "") if a.get("drapeau") else None
    if t == "drapeau_non":
        return "{ A_DRAPEAU, %d, 0 }" % numero_drapeau(projet, d, a.get("drapeau") or "") if a.get("drapeau") else None
    if t == "donner":
        return "{ A_DONNER, %d, 0 }" % int(a.get("objet") or 0)
    if t == "rubis":
        return "{ A_RUBIS, %d, 0 }" % int(a.get("n", 0))
    av.append(f"{ctx} : action inconnue « {t} »")
    return None


def _cond(projet, d, c, av, ctx):
    t = c.get("type")
    if t in ("drapeau_mis", "drapeau_non") and c.get("drapeau"):
        return "{ K_DRAPEAU, %d, %d }" % (numero_drapeau(projet, d, c["drapeau"]), 1 if t == "drapeau_mis" else 0)
    if t == "rubis":
        return "{ K_RUBIS, %d, 0 }" % int(c.get("n", 0))
    av.append(f"{ctx} : condition incomplète")
    return None


def generer_cpp(projet, d):
    av = []
    arbres, noeuds_txt, tables = [], [], []
    base = 0
    for ai, a in enumerate(d["arbres"]):
        idx = {n["id"]: base + i for i, n in enumerate(a["noeuds"])}
        for n in a["noeuds"]:
            ctx = f"{a['nom']} / « {resume(n)} »"
            acts = [x for x in (_acte(projet, d, x, av, ctx) for x in n["actions"]) if x]
            nom = f"gAct_{idx[n['id']]}"
            tables.append(f"static const Act {nom}[] = {{ " + ", ".join(acts + ['{ 0, 0, 0 }']) + " };")
            reps = []
            for k, c in enumerate(n["choix"]):
                cx = f"{ctx} / réponse « {c['reponse']} »"
                ca = [x for x in (_acte(projet, d, x, av, cx) for x in c["actions"]) if x]
                cc = [x for x in (_cond(projet, d, x, av, cx) for x in c["si"]) if x]
                for x in c["actions"]:   # prendre des rubis : il faut les avoir
                    if x.get("type") == "rubis" and int(x.get("n", 0)) < 0:
                        cc.append("{ K_RUBIS, %d, 0 }" % -int(x["n"]))
                tables.append(f"static const Act gAct_{idx[n['id']]}_{k}[] = {{ " + ", ".join(ca + ['{ 0, 0, 0 }']) + " };")
                tables.append(f"static const Cond gCond_{idx[n['id']]}_{k}[] = {{ " + ", ".join(cc + ['{ 0, 0, 0 }']) + " };")
                vers = idx.get(c["vers"], -1) if c["vers"] else -1
                reps.append(f"{{ {vers}, gCond_{idx[n['id']]}_{k}, gAct_{idx[n['id']]}_{k} }}")
            while len(reps) < 3:
                reps.append("{ -1, NULL, NULL }")
            suite = idx.get(n["suite"], -1) if (n.get("suite") and not n["choix"]) else -1
            noeuds_txt.append(f"    {{ 0x{n['id_msg']:04X}, {len(n['choix'])}, {suite}, {nom}, {{ " + ", ".join(reps) + " } },")
        # cible de l'arbre
        lie = a["lie"]
        cible = 0
        if lie["type"] == "perso":
            cible = id_message_perso(projet, a)
        elif lie["type"] == "jeu":
            cible = int(lie.get("texte_id") or 0)
        if cible and a["racine"] in idx:
            arbres.append(f"    {{ 0x{cible:04X}, {idx[a['racine']]} }},")
        base += len(a["noeuds"])
    # les bulles sont écrites dans l'ordre ; les tables d'actions doivent être avant
    tpl = (Path(__file__).resolve().parent / "cpp_dialogues" / "dialogues.cpp.tpl").read_text()
    texte = (tpl.replace("@@TABLES@@", "\n".join(tables))
             .replace("@@NOEUDS@@", "\n".join(noeuds_txt) or "    { 0, 0, -1, NULL, { { -1, NULL, NULL }, { -1, NULL, NULL }, { -1, NULL, NULL } } },")
             .replace("@@ARBRES@@", "\n".join(arbres) or "    { 0, -1 },"))
    return texte, av


def generer(projet, d=None):
    """Écrit (ou supprime) projet/scripts/dialogues_auto.cpp. -> (fichiers écrits, avertissements)"""
    d = d or charger(projet)
    attribuer_ids(projet, d)
    f = fichier_cpp(projet)
    if not d["arbres"]:
        f.unlink(missing_ok=True)
        createur.generer(projet)
        return [], []
    texte, av = generer_cpp(projet, d)
    f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists() or f.read_text() != texte:
        f.write_text(texte)
    enregistrer(projet, d)
    return [f] + list(createur.generer(projet)), av


def a_recompiler(projet):
    return createur.a_recompiler(projet)


def appliquer_au_mod(projet, archive, res, avert):
    d = charger(projet)
    if not d["arbres"]:
        return
    try:
        if attribuer_ids(projet, d):
            enregistrer(projet, d)
        ajout = messages(d)
    except T_.ErreurTexte as e:
        avert.append(f"dialogues : bulle impossible ({e})")
        return
    _, av = generer(projet, d)
    avert += [f"dialogues : {x}" for x in av]
    for g, t in verifier_tout(projet, d):
        if g == "erreur":
            avert.append(f"❌ dialogues : {t}")
    for lg in createur.LANGUES:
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
    n = sum(len(a["noeuds"]) for a in d["arbres"])
    avert.append(f"{len(d['arbres'])} arbre(s) de dialogue, {n} bulle(s)"
                 + (" : il faut recompiler (onglet Scripts)" if a_recompiler(projet) else ""))
