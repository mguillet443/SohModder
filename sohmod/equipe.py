"""Travailler à plusieurs sur un mod, sans terminal : git (via subprocess) + liste de tâches partagée.

Tout ce module est indépendant de Tk (testable seul). Les messages sont en français simple.
Convention pour les conflits : « le sien » = la version de l'autre moddeur (distant), « le mien » = ma version locale.
Pendant un rebase (git pull --rebase) ou la remise de l'autostash : étape 2 = le sien, étape 3 = le mien.
"""
import json
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

LIEN_AIDE_AUTH = "https://docs.github.com/fr/authentication"
LIEN_AIDE_SSH = "https://docs.github.com/fr/authentication/connecting-to-github-with-ssh"
LIEN_AIDE_JETON = ("https://docs.github.com/fr/authentication/keeping-your-data-secure/"
                   "managing-your-personal-access-tokens")
FICHIER_TACHES = "equipe/taches.json"
STATUTS = ("à faire", "en cours", "fini")
EXT_TEXTE = {".txt", ".json", ".cpp", ".h", ".c", ".hpp", ".toml", ".md", ".py", ".yml", ".yaml", ".xml", ".csv",
             ".gitignore", ".gitattributes", ".cfg", ".ini", ".lua"}
EXT_BINAIRE = {".png", ".blend", ".wav", ".o2r", ".jpg", ".jpeg", ".mp3", ".ogg", ".flac", ".glb", ".zip", ".blend1"}


class ErreurEquipe(Exception):
    """Erreur déjà traduite en français, affichable telle quelle. .aide = lien d'aide éventuel."""

    def __init__(self, msg, aide=None, code=None):
        super().__init__(msg)
        self.aide = aide
        self.code = code


class Res:
    def __init__(self, code, out, err):
        self.code, self.out, self.err = code, out, err

    @property
    def ok(self):
        return self.code == 0

    @property
    def texte(self):
        return (self.err + "\n" + self.out).strip()


def git(dossier, *args, timeout=120, entree=None, brut=False):
    """Lance git. Jamais interactif (pas de question dans un terminal), messages en anglais fixes (analysés ensuite)."""
    env = dict(os.environ)
    env.update(LC_ALL="C", LANG="C", GIT_TERMINAL_PROMPT="0", GIT_EDITOR="true", GCM_INTERACTIVE="never",
               GIT_MERGE_AUTOEDIT="no")
    env.setdefault("GIT_SSH_COMMAND", "ssh -o BatchMode=yes -o ConnectTimeout=15")
    cmd = ["git", "-c", "core.quotepath=false", "-c", "core.autocrlf=false", *args]
    if not Path(dossier).is_dir():
        raise ErreurEquipe("Le dossier du mod est introuvable.")
    try:
        p = subprocess.run(cmd, cwd=str(dossier), env=env, capture_output=True, timeout=timeout, input=entree)
    except FileNotFoundError:
        raise ErreurEquipe("Git n'est pas installé sur ce PC. Installe-le (https://git-scm.com) puis relance SohModder.")
    except subprocess.TimeoutExpired:
        raise ErreurEquipe("Git met trop de temps à répondre (internet trop lent ?). Réessaie dans un moment.")
    if brut:
        return Res(p.returncode, p.stdout, p.stderr.decode("utf-8", "replace"))
    return Res(p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace"))


def traduire(texte):
    """Message d'erreur git -> (phrase en français simple, lien d'aide ou None)."""
    t = texte or ""
    b = t.lower()
    if any(m in b for m in ("permission denied (publickey)", "authentication failed", "could not read username",
                            "could not read password", "terminal prompts disabled", "repository not found",
                            "invalid username or password", "access denied", "the requested url returned error: 403",
                            "support for password authentication was removed", "host key verification failed")):
        return ("GitHub refuse l'accès : il ne sait pas qui tu es (ou tu n'as pas le droit d'écrire dans ce dépôt).\n\n"
                "Il y a deux façons de te faire reconnaître :\n"
                "  1. Une clé SSH : une « clé » sur ton PC que tu ajoutes à ton compte GitHub, puis tu utilises l'adresse "
                "qui commence par git@github.com:...\n"
                "  2. Un jeton (« personal access token ») : un mot de passe spécial créé sur GitHub, à utiliser avec "
                "l'adresse https://github.com/... (git te le demandera une fois via ton gestionnaire d'identifiants).\n\n"
                "Vérifie aussi que le propriétaire du dépôt t'a bien ajouté comme collaborateur.", LIEN_AIDE_AUTH)
    if any(m in b for m in ("could not resolve host", "unable to access", "network is unreachable", "connection timed out",
                            "failed to connect", "could not read from remote repository", "connection refused")):
        return ("Impossible de joindre GitHub : vérifie ta connexion internet et l'adresse du dépôt.", None)
    if "non-fast-forward" in b or "fetch first" in b or "[rejected]" in b or "updates were rejected" in b:
        return ("Quelqu'un a envoyé des changements avant toi. Clique d'abord sur « Récupérer », puis renvoie.", None)
    if "please tell me who you are" in b or "empty ident" in b or "unable to auto-detect email" in b:
        return ("Git ne sait pas qui tu es : indique ton nom et ton e-mail.", None)
    if "would be overwritten" in b or "untracked working tree files" in b:
        return ("Un fichier que tu viens de créer existe aussi chez l'autre moddeur. Clique d'abord sur « Envoyer » "
                "pour enregistrer tes fichiers, puis « Récupérer ».", None)
    if "not a git repository" in b:
        return ("Ce mod n'est pas encore partagé : utilise « Partager ce mod ».", None)
    if "no such remote" in b or "does not appear to be a git repository" in b or "no configured push destination" in b:
        return ("Ce mod n'a pas d'adresse GitHub : ajoute-la avec « Changer l'adresse du dépôt ».", None)
    if "conflict" in b:
        return ("Vous avez modifié le même fichier : il faut choisir quelle version garder.", None)
    lignes = [l for l in t.strip().splitlines() if l.strip()]
    return ((lignes[-1] if lignes else "Git a échoué sans donner de raison."), None)


def lever(res, contexte=""):
    if res.ok:
        return res
    msg, aide = traduire(res.texte)
    raise ErreurEquipe((contexte + " " if contexte else "") + msg, aide, res.code)


# ---------------------------------------------------------------------------- dépôt, identité
def est_depot(dossier):
    r = git(dossier, "rev-parse", "--show-toplevel")
    if not r.ok:
        return False
    try:
        return Path(r.out.strip()).resolve() == Path(dossier).resolve()
    except OSError:
        return False


def identite(dossier):
    n = git(dossier, "config", "user.name").out.strip()
    e = git(dossier, "config", "user.email").out.strip()
    return n, e


def regler_identite(dossier, nom, email):
    """Réglé en LOCAL au dépôt (pas global : on ne touche pas au reste du PC)."""
    nom, email = nom.strip(), email.strip()
    if not nom or "@" not in email:
        raise ErreurEquipe("Indique ton prénom (ou pseudo) et une adresse e-mail valide.")
    lever(git(dossier, "config", "user.name", nom))
    lever(git(dossier, "config", "user.email", email))


def _exclure_copies(dossier):
    """Les fichiers *.copie (sauvegardes des conflits) restent chez toi : exclus de git sans toucher à .gitignore."""
    f = Path(dossier) / ".git" / "info" / "exclude"
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        t = f.read_text() if f.exists() else ""
        if "*.copie" not in t:
            f.write_text(t.rstrip("\n") + "\n*.copie\n")
    except OSError:
        pass


def _fichiers_projet(dossier):
    from . import projet
    d = Path(dossier)
    if not (d / ".gitignore").exists():
        (d / ".gitignore").write_text(projet.GITIGNORE)
    else:
        t = (d / ".gitignore").read_text()
        if projet.FICHIER_LOCAL not in t:
            (d / ".gitignore").write_text(t.rstrip("\n") + "\n" + projet.FICHIER_LOCAL + "\n")
    if not (d / ".gitattributes").exists():
        (d / ".gitattributes").write_text("*.blend binary\n*.png binary\n*.wav binary\n*.o2r binary\n")


def partager(dossier, url="", nom="", email=""):
    """Transforme le dossier du mod en dépôt : git init, .gitignore, premier commit, adresse du dépôt GitHub."""
    d = Path(dossier)
    if est_depot(d):
        raise ErreurEquipe("Ce mod est déjà partagé.")
    url = url.strip()
    lever(git(d, "init", "-b", "main"))
    _exclure_copies(d)
    if nom or email:
        regler_identite(d, nom, email)
    _fichiers_projet(d)
    if url:
        lever(git(d, "remote", "add", "origin", url))
    (d / "equipe").mkdir(exist_ok=True)
    git(d, "rm", "-r", "--cached", "-q", "--ignore-unmatch", "sohmod.local.toml")
    lever(git(d, "add", "-A"))
    n, e = identite(d)
    if not n or not e:
        raise ErreurEquipe("Git ne sait pas qui tu es : indique ton nom et ton e-mail.", code="identite")
    r = git(d, "commit", "-m", "Premier envoi du mod")
    if not r.ok and "nothing to commit" not in r.texte:
        lever(r)
    return "Le mod est maintenant un dépôt git" + (" relié à GitHub." if url else " (sans adresse GitHub pour l'instant).")


def rejoindre(dossier, url):
    """Récupère le mod d'un ami dans ce dossier. Les fichiers locaux différents sont gardés en .copie."""
    d = Path(dossier)
    url = url.strip()
    if not url:
        raise ErreurEquipe("Colle l'adresse du dépôt GitHub de ton ami.")
    if est_depot(d):
        raise ErreurEquipe("Ce mod est déjà partagé.")
    lever(git(d, "init", "-b", "main"))
    _exclure_copies(d)
    lever(git(d, "remote", "add", "origin", url))
    lever(git(d, "fetch", "origin", timeout=300), "Impossible de récupérer le mod :")
    br = _branche_distante(d)
    if not br:
        raise ErreurEquipe("Le dépôt est vide : ton ami n'a encore rien envoyé.")
    for f in git(d, "ls-tree", "-r", "--name-only", f"origin/{br}").out.splitlines():
        p = d / f
        if p.is_file():
            if git(d, "show", f"origin/{br}:{f}", brut=True).out != p.read_bytes():
                shutil.copy2(p, _nom_copie(p))
    lever(git(d, "checkout", "-f", "-B", br, f"origin/{br}"))
    git(d, "branch", "--set-upstream-to", f"origin/{br}")
    return f"Mod récupéré ({br}). Recharge le projet dans SohModder pour voir les changements."


def _branche_distante(d):
    for b in ("main", "master"):
        if git(d, "rev-parse", "--verify", "-q", f"origin/{b}").ok:
            return b
    r = git(d, "branch", "-r", "--format=%(refname:short)")
    for l in r.out.splitlines():
        if l.startswith("origin/") and "HEAD" not in l:
            return l[7:]
    return None


def adresse(dossier):
    return git(dossier, "remote", "get-url", "origin").out.strip()


def regler_adresse(dossier, url):
    url = url.strip()
    if not url:
        raise ErreurEquipe("Colle l'adresse du dépôt GitHub.")
    if adresse(dossier):
        lever(git(dossier, "remote", "set-url", "origin", url))
    else:
        lever(git(dossier, "remote", "add", "origin", url))


def _nom_copie(p):
    p = Path(p)
    c = p.with_name(p.name + ".copie")
    i = 2
    while c.exists():
        c = p.with_name(f"{p.name}.copie{i}")
        i += 1
    return c


# ---------------------------------------------------------------------------- noms lisibles
def _joli(s):
    s = re.sub(r"\.(rgba32|rgba16|ci4|ci8|i4|i8|ia4|ia8|ia16)$", "", s)
    return s.replace("_", " ")


def genre_et_nom(chemin):
    """chemin -> (genre, nom lisible) ex. ('Texture', 'gLinkAdultHeadTex') ; genre sert à proposer le message."""
    p = chemin.replace("\\", "/")
    parts = p.split("/")
    base = parts[-1]
    top = parts[0]
    if p == FICHIER_TACHES:
        return "Tâches", "Tâches de l'équipe"
    if top == "textures":
        return "Texture", "Texture « %s »" % _joli(Path(base).stem)
    if top == "textes":
        return "Textes", "Textes du jeu (%s)" % Path(base).stem
    if top in ("lieux", "scenes", "creations") and len(parts) > 1:
        return "Lieu", "Lieu « %s »" % _joli(parts[1] if len(parts) > 2 else Path(parts[1]).stem)
    if top == "modeles" and len(parts) > 1:
        return "Modèle 3D", "Modèle 3D « %s »" % _joli("/".join(parts[1:3]) if len(parts) > 3 else parts[1])
    if top == "sons":
        return "Son", "Son « %s »" % Path(base).stem
    if top == "scripts":
        return "Script", "Script « %s »" % Path(base).stem
    if top in ("musiques", "musique"):
        return "Musique", "Musique « %s »" % Path(base).stem
    if top == "personnages" and len(parts) > 1:
        return "Personnage", "Personnage « %s »" % _joli(Path(parts[1]).stem)
    if top == "animations" and len(parts) > 1:
        return "Animation", "Animation « %s »" % _joli(Path(parts[1]).stem)
    if top == "quetes":
        return "Quête", "Quête « %s »" % Path(base).stem
    if top == "brut":
        return "Ressource", "Ressource brute « %s »" % base
    if p == "sohmod.toml":
        return "Réglages", "Réglages du mod"
    if p in (".gitignore", ".gitattributes"):
        return "Réglages", "Réglages de partage"
    return "Fichier", "Fichier « %s »" % p


def nom_lisible(chemin):
    return genre_et_nom(chemin)[1]


ETATS = {"M": "modifié", "A": "nouveau", "?": "nouveau", "D": "supprimé", "R": "renommé", "C": "copié",
         "U": "en conflit", "T": "modifié"}


def message_propose(fichiers, auteur=""):
    """[(code, chemin)] -> message d'envoi proposé, ex. « 3 textures, textes du jeu, lieu « Forêt » »."""
    if not fichiers:
        return ""
    groupes = {}
    for _, ch in fichiers:
        g, nom = genre_et_nom(ch)
        groupes.setdefault(g, []).append(nom)
    pluriel = {"Texture": "textures", "Son": "sons", "Script": "scripts", "Musique": "musiques",
               "Animation": "animations", "Quête": "quêtes", "Personnage": "personnages", "Modèle 3D": "modèles 3D",
               "Lieu": "lieux", "Fichier": "fichiers", "Ressource": "ressources"}
    morceaux = []
    for g, noms in groupes.items():
        noms = list(dict.fromkeys(noms))
        if g in ("Textes", "Tâches", "Réglages"):
            morceaux.append(noms[0][0].lower() + noms[0][1:])
        elif len(noms) == 1:
            morceaux.append(noms[0][0].lower() + noms[0][1:])
        else:
            morceaux.append(f"{len(noms)} {pluriel.get(g, g.lower() + 's')}")
    msg = "Changements : " + ", ".join(morceaux[:5]) + ("…" if len(morceaux) > 5 else "")
    return msg[:100]


def il_y_a(ts):
    d = time.time() - ts
    if d < 90:
        return "à l'instant"
    if d < 3600:
        return f"il y a {int(d // 60)} min"
    if d < 86400:
        return f"il y a {int(d // 3600)} h"
    if d < 172800:
        return "hier"
    if d < 86400 * 14:
        return f"il y a {int(d // 86400)} jours"
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
            "novembre", "décembre"]
    t = time.localtime(ts)
    return f"le {t.tm_mday} {mois[t.tm_mon - 1]} {t.tm_year}"


# ---------------------------------------------------------------------------- état
def _statut(dossier):
    r = git(dossier, "status", "--porcelain=v1", "-z", "-uall")
    out, conflits = [], []
    parts = r.out.split("\0")
    i = 0
    while i < len(parts):
        e = parts[i]
        i += 1
        if len(e) < 4:
            continue
        xy, ch = e[:2], e[3:]
        if xy[0] in "RC":
            i += 1
        if "U" in xy or xy in ("AA", "DD"):
            conflits.append(ch)
            out.append(("U", ch))
            continue
        c = "?" if xy == "??" else (xy[0] if xy[0] not in " " else xy[1])
        if xy[1] == "D" or xy[0] == "D":
            c = "D"
        out.append((c, ch))
    return out, conflits


def _en_rebase(dossier):
    g = Path(dossier) / ".git"
    return (g / "rebase-merge").exists() or (g / "rebase-apply").exists()


def _upstream(dossier):
    r = git(dossier, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    return r.out.strip() if r.ok else None


def etat(dossier):
    """Photographie de l'état du mod (rapide, sans réseau)."""
    e = {"depot": False, "branche": "", "adresse": "", "upstream": None, "a_envoyer": 0, "nouveautes": 0,
         "fichiers": [], "conflits": [], "rebase": False, "identite": ("", ""), "fichiers_envoi": [],
         "jamais_envoye": False}
    if not est_depot(dossier):
        return e
    e["depot"] = True
    e["branche"] = git(dossier, "rev-parse", "--abbrev-ref", "HEAD").out.strip()
    e["adresse"] = adresse(dossier)
    e["identite"] = identite(dossier)
    e["rebase"] = _en_rebase(dossier)
    e["fichiers"], e["conflits"] = _statut(dossier)
    up = _upstream(dossier)
    if not up and e["adresse"] and git(dossier, "rev-parse", "--verify", "-q", "HEAD").ok:
        br = e["branche"]
        if git(dossier, "rev-parse", "--verify", "-q", f"origin/{br}").ok:
            git(dossier, "branch", "--set-upstream-to", f"origin/{br}")
            up = _upstream(dossier)
    e["upstream"] = up
    avant = set()
    if up:
        r = git(dossier, "rev-list", "--left-right", "--count", "HEAD...@{u}")
        if r.ok and r.out.split():
            a, b = r.out.split()[:2]
            e["a_envoyer"], e["nouveautes"] = int(a), int(b)
        avant = set(git(dossier, "diff", "--name-only", "@{u}..HEAD").out.splitlines())
    elif git(dossier, "rev-parse", "--verify", "-q", "HEAD").ok:
        e["jamais_envoye"] = True
        e["a_envoyer"] = int(git(dossier, "rev-list", "--count", "HEAD").out.strip() or 0)
        avant = set(git(dossier, "ls-tree", "-r", "--name-only", "HEAD").out.splitlines())
    e["fichiers_envoi"] = sorted(avant | {c for _, c in e["fichiers"]})
    return e


def nb_changements(e):
    """Nombre de fichiers à envoyer (modifiés pas encore enregistrés + enregistrés pas encore envoyés)."""
    return len(e["fichiers_envoi"])


def resume(e):
    """Phrase d'état en français simple."""
    if not e["depot"]:
        return "Ce mod n'est pas encore partagé."
    if e["conflits"] or e["rebase"]:
        return "⚠️ Des fichiers sont en conflit : il faut choisir quelle version garder."
    p = []
    n = nb_changements(e)
    if n:
        p.append(f"{n} changement{'s' if n > 1 else ''} à envoyer")
    if e["nouveautes"]:
        p.append(f"{e['nouveautes']} nouveauté{'s' if e['nouveautes'] > 1 else ''} à récupérer")
    if not e["adresse"]:
        p.append("pas d'adresse GitHub (envoi impossible)")
    if p:
        return " · ".join(p)
    if not e["upstream"] and e["adresse"] and not e["jamais_envoye"]:
        return "À jour"
    return "✅ À jour"


def fetch(dossier):
    """git fetch silencieux (tâche de fond). Renvoie True si réussi, False si hors-ligne/refus."""
    if not est_depot(dossier) or not adresse(dossier):
        return False
    return git(dossier, "fetch", "--quiet", "origin", timeout=60).ok


def alertes(dossier):
    """[(chemin, auteur)] : fichiers que j'ai modifiés ET qui ont aussi changé chez les autres (après fetch)."""
    up = _upstream(dossier)
    if not up:
        return []
    moi = {c for _, c in _statut(dossier)[0]} | set(git(dossier, "diff", "--name-only", "@{u}..HEAD").out.splitlines())
    eux = set(git(dossier, "diff", "--name-only", "HEAD...@{u}").out.splitlines())
    res = []
    for f in sorted(moi & eux):
        a = git(dossier, "log", "-1", "--format=%an", "@{u}", "--", f).out.strip() or "Quelqu'un"
        res.append((f, a))
    return res


# ---------------------------------------------------------------------------- envoyer / récupérer
def _garantir_identite(dossier):
    n, e = identite(dossier)
    if not n or not e:
        raise ErreurEquipe("Git ne sait pas qui tu es : indique ton nom et ton e-mail.", code="identite")


def recuperer(dossier):
    """Pull --rebase avec autostash. Renvoie ('ok', message) ou ('conflits', liste)."""
    if not est_depot(dossier):
        raise ErreurEquipe("Ce mod n'est pas encore partagé.")
    if not adresse(dossier):
        raise ErreurEquipe("Ce mod n'a pas d'adresse GitHub : ajoute-la avec « Changer l'adresse du dépôt ».")
    _garantir_identite(dossier)
    _exclure_copies(dossier)
    if etat(dossier)["conflits"] or _en_rebase(dossier):
        return "conflits", conflits(dossier)
    lever(git(dossier, "fetch", "origin", timeout=120), "Impossible de se connecter :")
    e = etat(dossier)
    if not e["upstream"]:
        br = e["branche"]
        if not git(dossier, "rev-parse", "--verify", "-q", f"origin/{br}").ok:
            return "ok", "Rien à récupérer : personne n'a encore envoyé de version."
        git(dossier, "branch", "--set-upstream-to", f"origin/{br}")
    if etat(dossier)["nouveautes"] == 0:
        return "ok", "Tu as déjà tout : rien de nouveau à récupérer."
    r = git(dossier, "pull", "--rebase", "--autostash", timeout=300)
    c = conflits(dossier)
    if c or _en_rebase(dossier):
        return "conflits", c
    lever(r, "La récupération a échoué :")
    return "ok", "Nouveautés récupérées ✅"


def envoyer(dossier, message):
    """add -A, commit, push. Si quelqu'un a envoyé avant : récupère d'abord (et signale les conflits).
    Renvoie ('ok', msg) ou ('conflits', liste)."""
    if not est_depot(dossier):
        raise ErreurEquipe("Ce mod n'est pas encore partagé.")
    _garantir_identite(dossier)
    _exclure_copies(dossier)
    if conflits(dossier) or _en_rebase(dossier):
        return "conflits", conflits(dossier)
    lever(git(dossier, "add", "-A"))
    if git(dossier, "diff", "--cached", "--quiet").code != 0:
        lever(git(dossier, "commit", "-m", message.strip() or "Changements"), "L'enregistrement a échoué :")
    if not adresse(dossier):
        return "ok", "Changements enregistrés sur ton PC. Ajoute l'adresse GitHub pour les envoyer."
    for essai in range(2):
        r = git(dossier, "push", "-u", "origin", "HEAD", timeout=300)
        if r.ok:
            return "ok", "Changements envoyés ✅"
        msg, _ = traduire(r.texte)
        if essai == 0 and ("non-fast-forward" in r.texte or "fetch first" in r.texte or "rejected" in r.texte):
            st, res = recuperer(dossier)
            if st == "conflits":
                return st, res
            continue
        lever(r, "L'envoi a échoué :")
    raise ErreurEquipe("L'envoi a échoué : quelqu'un envoie en même temps que toi. Réessaie.")


# ---------------------------------------------------------------------------- conflits
def _genre_conflit(dossier, ch):
    p = Path(dossier) / ch
    if ch == FICHIER_TACHES:
        return "taches"
    ext = p.suffix.lower()
    if ext in EXT_BINAIRE:
        return "binaire"
    try:
        data = p.read_bytes() if p.is_file() else b""
    except OSError:
        data = b""
    if b"\0" in data or not data:
        return "binaire"
    if ext in EXT_TEXTE or b"<<<<<<<" in data:
        return "texte" if b"<<<<<<<" in data else "binaire"
    return "binaire"


def conflits(dossier):
    """Fichiers encore en conflit : [{'chemin','nom','genre'}]. Les tâches sont fusionnées toutes seules."""
    res = []
    for ch in _statut(dossier)[1]:
        g = _genre_conflit(dossier, ch)
        if g == "taches":
            try:
                _fusion_auto_taches(dossier)
                continue
            except Exception:
                g = "texte"
        res.append({"chemin": ch, "nom": nom_lisible(ch), "genre": g})
    return res


def _etape(dossier, n, ch):
    r = git(dossier, "show", f":{n}:{ch}", brut=True)
    return r.out if r.ok else None


def _fusion_auto_taches(dossier):
    ch = FICHIER_TACHES
    base, sien, mien = (_etape(dossier, n, ch) for n in (1, 2, 3))
    def charge(b):
        return json.loads(b.decode("utf-8")) if b else {"taches": []}
    res = fusionner_taches(charge(base), charge(sien), charge(mien))
    (Path(dossier) / ch).write_text(json.dumps(res, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    lever(git(dossier, "add", "--", ch))


def lire_conflit_texte(dossier, ch):
    """Découpe le fichier en conflit : [('txt', texte)] et [('conf', sien, mien)] (haut = le sien, bas = le mien)."""
    t = (Path(dossier) / ch).read_text(encoding="utf-8", errors="replace")
    segs, cur, mode, sien, mien = [], [], 0, [], []
    for l in t.splitlines(keepends=True):
        if mode == 0 and l.startswith("<<<<<<< "):
            if cur:
                segs.append(("txt", "".join(cur)))
            cur, mode, sien, mien = [], 1, [], []
        elif mode == 1 and l.startswith("======="):
            mode = 2
        elif mode == 2 and l.startswith(">>>>>>> "):
            segs.append(("conf", "".join(sien), "".join(mien)))
            mode = 0
        elif mode == 1:
            sien.append(l)
        elif mode == 2:
            mien.append(l)
        else:
            cur.append(l)
    if cur:
        segs.append(("txt", "".join(cur)))
    return segs


def resoudre_texte(dossier, ch, segs, choix):
    """choix : une valeur 'mien' | 'sien' | 'deux' par segment 'conf', dans l'ordre. Écrit, vérifie, git add."""
    out, i = [], 0
    for s in segs:
        if s[0] == "txt":
            out.append(s[1])
            continue
        c = choix[i]
        i += 1
        sien, mien = s[1], s[2]
        if c == "mien":
            out.append(mien)
        elif c == "sien":
            out.append(sien)
        elif c == "deux":
            out.append(mien + ("" if mien.endswith("\n") or not mien else "\n") + sien)
        else:
            raise ErreurEquipe("Choisis une version pour chaque passage en conflit.")
    texte = "".join(out)
    if ch.endswith(".json"):
        try:
            json.loads(texte)
        except ValueError:
            raise ErreurEquipe("Avec ce choix, le fichier .json ne serait plus valable (virgule ou accolade en trop). "
                               "Choisis « garder le mien » ou « prendre le sien » pour ce passage.")
    (Path(dossier) / ch).write_text(texte, encoding="utf-8")
    lever(git(dossier, "add", "--", ch))


def resoudre_binaire(dossier, ch, garder):
    """garder = 'mien' | 'sien'. L'autre version est sauvegardée à côté en .copie (rien n'est perdu)."""
    d = Path(dossier)
    mien, sien = _etape(d, 3, ch), _etape(d, 2, ch)
    choisi, autre = (mien, sien) if garder == "mien" else (sien, mien)
    p = d / ch
    if autre is not None:
        p.parent.mkdir(parents=True, exist_ok=True)
        _nom_copie(p).write_bytes(autre)
    if choisi is None:      # la version choisie = « fichier supprimé »
        if p.exists():
            p.unlink()
        lever(git(d, "rm", "-q", "--cached", "--ignore-unmatch", "--", ch))
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(choisi)
        lever(git(d, "add", "--", ch))


def terminer(dossier):
    """Quand tous les conflits sont réglés : continue le rebase / nettoie l'autostash. ('ok', msg) ou ('conflits', liste)."""
    for _ in range(50):
        c = conflits(dossier)
        if c:
            return "conflits", c
        if not _en_rebase(dossier):
            break
        r = git(dossier, "rebase", "--continue", timeout=300)
        if not r.ok and not conflits(dossier) and _en_rebase(dossier):
            lever(r, "Impossible de terminer la fusion :")
    c = conflits(dossier)
    if c:
        return "conflits", c
    # remise de l'autostash qui avait lui-même provoqué un conflit : on le range
    if git(dossier, "log", "-g", "-1", "--format=%gs", "refs/stash").out.strip().endswith("autostash"):
        git(dossier, "reset", "-q")
        git(dossier, "stash", "drop", "-q")
    else:
        git(dossier, "reset", "-q")
    return "ok", "Tout est fusionné ✅ Tes changements restent à envoyer."


def abandonner(dossier):
    """Annule la récupération en cours : tout redevient comme avant (rebase --abort)."""
    if _en_rebase(dossier):
        lever(git(dossier, "rebase", "--abort"))
        return "La récupération est annulée : rien n'a changé."
    git(dossier, "reset", "-q")
    return "Rien à annuler."


# ---------------------------------------------------------------------------- historique
def historique(dossier, chemin=None, n=150):
    if not est_depot(dossier) or not git(dossier, "rev-parse", "--verify", "-q", "HEAD").ok:
        return []
    args = ["log", f"-{n}", "--format=%H%x1f%an%x1f%at%x1f%s"]
    if chemin:
        args += ["--", chemin]
    r = git(dossier, *args)
    up = _upstream(dossier)
    pas_envoyes = set(git(dossier, "rev-list", "@{u}..HEAD").out.split()) if up else None
    res = []
    for l in r.out.splitlines():
        h, a, t, s = (l.split("\x1f") + ["", "", "", ""])[:4]
        res.append({"hash": h, "court": h[:7], "auteur": a, "ts": int(t or 0), "quand": il_y_a(int(t or 0)),
                    "message": s, "pas_envoye": (pas_envoyes is not None and h in pas_envoyes) or
                    (pas_envoyes is None and bool(adresse(dossier)))})
    return res


def fichiers_du_commit(dossier, h):
    r = git(dossier, "show", "--name-status", "--format=", "-M", h)
    res = []
    noms = {"A": "ajouté", "M": "modifié", "D": "supprimé", "R": "renommé"}
    for l in r.out.splitlines():
        p = l.split("\t")
        if len(p) >= 2:
            res.append((noms.get(p[0][0], p[0]), p[-1]))
    return res


def revenir(dossier, h, chemin):
    """Remet UN fichier tel qu'il était dans la version h. Ta version actuelle est gardée en .copie si elle diffère."""
    d = Path(dossier)
    if not git(d, "cat-file", "-e", f"{h}:{chemin}").ok:
        raise ErreurEquipe("Ce fichier n'existait pas dans cette version.")
    p = d / chemin
    ancien = git(d, "show", f"{h}:{chemin}", brut=True).out
    if p.is_file() and p.read_bytes() != ancien:
        shutil.copy2(p, _nom_copie(p))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(ancien)
    return f"« {nom_lisible(chemin)} » est revenu à cette version (ta version précédente est dans un fichier .copie). " \
           "Il apparaît dans tes changements à envoyer."


# ---------------------------------------------------------------------------- tâches
def _qui_defaut(dossier):
    n = identite(dossier)[0] if est_depot(dossier) else ""
    return n or os.environ.get("USER") or os.environ.get("USERNAME") or "moi"


def charger_taches(dossier):
    f = Path(dossier) / FICHIER_TACHES
    if not f.exists():
        return []
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        raise ErreurEquipe("Le fichier equipe/taches.json est abîmé (conflit mal réglé ?). Ouvre-le et corrige-le.")
    return list(d.get("taches", []))


def sauver_taches(dossier, taches):
    f = Path(dossier) / FICHIER_TACHES
    f.parent.mkdir(parents=True, exist_ok=True)
    taches = sorted(taches, key=lambda t: t["id"])
    f.write_text(json.dumps({"taches": taches}, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def nouvelle_tache(titre, qui="", statut="à faire", lieu="", commentaire=""):
    return {"id": "%x-%s" % (int(time.time()), uuid.uuid4().hex[:5]), "titre": titre.strip(), "qui": qui,
            "statut": statut if statut in STATUTS else "à faire", "lieu": lieu, "commentaire": commentaire,
            "modifie": int(time.time())}


def fusionner_taches(base, sien, mien):
    """Fusion automatique de deux listes de tâches (par id). Chaque champ changé d'un seul côté est pris ;
    si les deux ont changé le même champ : le mien. Une tâche supprimée d'un côté mais pas modifiée de l'autre disparaît."""
    def idx(d):
        return {t["id"]: t for t in d.get("taches", [])}
    b, s, m = idx(base), idx(sien), idx(mien)
    res = []
    for i in sorted(set(b) | set(s) | set(m)):
        tb, ts_, tm = b.get(i), s.get(i), m.get(i)
        if ts_ is None and tm is None:
            continue
        if ts_ is None:                      # supprimée chez l'autre
            if tb is not None and tm == tb:
                continue
            res.append(tm)
            continue
        if tm is None:                       # supprimée chez moi
            if tb is not None and ts_ == tb:
                continue
            res.append(ts_)
            continue
        t = dict(tb or {})
        for k in set(ts_) | set(tm) | set(t):
            vb, vs, vm = (tb or {}).get(k), ts_.get(k), tm.get(k)
            if vm != vb:
                t[k] = vm
            else:
                t[k] = vs
        res.append({k: v for k, v in t.items() if v is not None})
    return {"taches": res}
