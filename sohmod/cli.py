"""Ligne de commande : python3 sohmod.py <commande> ..."""
import argparse
import os
import subprocess
import sys
from pathlib import Path

from .projet import LANGUES, Projet


def main(argv=None):
    ap = argparse.ArgumentParser(prog="sohmod", description="Outil de modding pour Ship of Harkinian")
    ap.add_argument("-p", "--projet", default=".", help="dossier du projet (par défaut : dossier courant)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("nouveau", help="crée un projet de mod")
    c.add_argument("dossier")
    c.add_argument("--soh", required=True, help="dossier de SoH (celui qui contient soh.elf et oot.o2r)")
    c.add_argument("--sources", default="", help="sources de SoH (Shipwright), pour les palettes des textures")
    c.add_argument("--version", default="pal_1-0")

    c = sub.add_parser("lister", help="liste les ressources du jeu")
    c.add_argument("filtre", nargs="?", default="")
    c.add_argument("--type", help="Texture, Text, DisplayList, Room, ...")

    c = sub.add_parser("textures", help="extrait des textures en PNG (dans original/)")
    c.add_argument("filtre", help="morceau de chemin, ex. object_link_boy ou do_action_static")
    c.add_argument("--modifier", action="store_true", help="les mettre directement dans textures/ pour les modifier")

    c = sub.add_parser("textes", help="extrait tous les textes d'une langue dans textes/<langue>.txt")
    c.add_argument("--langue", default="fra", choices=list(LANGUES))

    sub.add_parser("verifier", help="vérifie le projet sans rien écrire")
    sub.add_parser("paquet", help="fabrique le mod .o2r et l'installe dans SoH/mods")
    sub.add_parser("jouer", help="paquet + lance SoH")

    if not argv:  # sans argument : interface graphique
        from .gui import main as gui
        return gui()
    a = ap.parse_args(argv)

    if a.cmd == "nouveau":
        p = Projet.creer(a.dossier, a.soh, a.sources, a.version)
        print(f"Projet créé : {p.dossier}")
        return

    p = Projet(a.projet)
    if a.cmd == "lister":
        A = p.archive
        for nom in A.noms(a.filtre):
            e = A.entete(nom)
            t = e.nom_type if e else "?"
            if a.type and t.lower() != a.type.lower():
                continue
            print(f"{t:13s} {nom}")
    elif a.cmd == "textures":
        dossier = "textures" if a.modifier else "original"
        n = p.extraire_textures(a.filtre, dossier)
        print(f"{n} textures extraites dans {p.dossier / dossier}")
    elif a.cmd == "textes":
        f, n = p.extraire_textes(a.langue)
        print(f"{n} messages dans {f}")
        print("Astuce : supprime les messages que tu ne modifies pas, seuls ceux qui restent remplacent le jeu.")
    elif a.cmd == "verifier":
        res, avert = p.ressources()
        for x in avert:
            print("  !", x)
        print(f"{len(res)} ressources prêtes, {len(avert)} avertissement(s)")
    elif a.cmd in ("paquet", "jouer"):
        sortie, n, avert = p.empaqueter()
        for x in avert:
            print("  !", x)
        print(f"{sortie.name} : {n} ressources, installé dans {p.soh / 'mods'}")
        if a.cmd == "jouer":
            env = dict(os.environ)
            libs = Path.home() / ".local/sohdeps/root/usr/lib/x86_64-linux-gnu"
            if libs.is_dir():
                env["LD_LIBRARY_PATH"] = f"{libs}:{env.get('LD_LIBRARY_PATH', '')}"
            subprocess.run(["./soh.elf"], cwd=p.soh, env=env)


if __name__ == "__main__":
    main(sys.argv[1:])
