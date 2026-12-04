"""Lancement en debug : démarrer directement à une entrée du jeu, avec un âge et un niveau d'avancement.

Nécessite le module SohModderDebug.cpp compilé dans SoH : au démarrage, il lit <SoH>/sohmod_debug.json.
"""
import json
import re
from pathlib import Path

NIVEAUX = [
    "0 — Tout début (rien du tout)",
    "1 — Épée et bouclier Kokiri, lance-pierre",
    "2 — Les 3 pierres, ocarina, bombes, boomerang",
    "3 — Adulte : épée de légende, grappin, arc",
    "4 — Fin du jeu (sauvegarde debug : presque tout)",
]

# Entrées principales, avec un nom en français (les autres restent disponibles sous leur nom technique)
FAVORIS = {
    "LINKS_HOUSE_CHILD_SPAWN": "Maison de Link (début du jeu)",
    "KOKIRI_FOREST_0": "Forêt Kokiri",
    "DEKU_TREE_ENTRANCE": "Arbre Mojo (donjon)",
    "DEKU_TREE_BOSS_ENTRANCE": "Arbre Mojo : salle du boss (Gohma)",
    "LOST_WOODS_SOUTH_EXIT": "Bois Perdus",
    "SACRED_FOREST_MEADOW_SOUTH_EXIT": "Bosquet Sacré",
    "HYRULE_FIELD_PAST_BRIDGE_SPAWN": "Plaine d'Hyrule",
    "LON_LON_RANCH_ENTRANCE": "Ranch Lon Lon",
    "MARKET_SOUTH_EXIT": "Bourg d'Hyrule",
    "TEMPLE_OF_TIME_ENTRANCE": "Temple du Temps",
    "HYRULE_CASTLE_3": "Château d'Hyrule (extérieur)",
    "CASTLE_COURTYARD_ZELDA_0": "Jardin du château (Zelda)",
    "KAKARIKO_VILLAGE_FRONT_GATE": "Village Cocorico",
    "GRAVEYARD_ENTRANCE": "Cimetière",
    "DEATH_MOUNTAIN_TRAIL_BOTTOM_EXIT": "Chemin du Mont du Péril",
    "GORON_CITY_UPPER_EXIT": "Village Goron",
    "DODONGOS_CAVERN_ENTRANCE": "Caverne Dodongo",
    "DEATH_MOUNTAIN_CRATER_UPPER_EXIT": "Cratère du Mont du Péril",
    "ZORAS_RIVER_WEST_EXIT": "Rivière Zora",
    "ZORAS_DOMAIN_ENTRANCE": "Domaine Zora",
    "ZORAS_FOUNTAIN_TUNNEL_EXIT": "Fontaine Zora",
    "JABU_JABU_ENTRANCE": "Ventre de Jabu-Jabu",
    "LAKE_HYLIA_NORTH_EXIT": "Lac Hylia",
    "GERUDO_VALLEY_EAST_EXIT": "Vallée Gerudo",
    "GERUDOS_FORTRESS_EAST_EXIT": "Forteresse Gerudo",
    "DESERT_COLOSSUS_EAST_EXIT": "Colosse du désert",
    "FOREST_TEMPLE_ENTRANCE": "Temple de la Forêt",
    "FIRE_TEMPLE_ENTRANCE": "Temple du Feu",
    "WATER_TEMPLE_ENTRANCE": "Temple de l'Eau",
    "SHADOW_TEMPLE_ENTRANCE": "Temple de l'Ombre",
    "SPIRIT_TEMPLE_ENTRANCE": "Temple de l'Esprit",
    "ICE_CAVERN_ENTRANCE": "Caverne Polaire",
    "BOTTOM_OF_THE_WELL_ENTRANCE": "Puits",
    "INSIDE_GANONS_CASTLE_ENTRANCE": "Château de Ganon (intérieur)",
    "GANONS_TOWER_0": "Tour de Ganon",
    "GANONDORF_BOSS_0": "Combat contre Ganondorf",
    "GANON_BOSS_0": "Combat final contre Ganon",
    "CHAMBER_OF_THE_SAGES_0": "Sanctuaire des Sages",
    "FISHING_POND_0": "Étang de pêche",
    "HAPPY_MASK_SHOP_0": "Foire aux Masques",
}


def entrees(sources_soh):
    """-> liste de (numéro, nom affiché), favoris d'abord."""
    f = Path(sources_soh).expanduser() / "soh/include/tables/entrance_table.h" if sources_soh else Path("/nulle/part")
    if not f.exists():
        from . import donnees
        return [tuple(e) for e in donnees.tables().get("entrees", [])] or [(0xEE, FAVORIS["KOKIRI_FOREST_0"])]
    tout = re.findall(r"/\* (0x[0-9A-Fa-f]+) \*/ DEFINE_ENTRANCE\(ENTR_(\w+)", f.read_text())
    vus, fav, autres = set(), [], []
    for num, nom in tout:
        if nom in vus:
            continue
        vus.add(nom)
        if nom in FAVORIS:
            fav.append((int(num, 16), f"★ {FAVORIS[nom]}"))
        else:
            autres.append((int(num, 16), nom.replace("_", " ").title()))
    ordre = list(FAVORIS)
    fav.sort(key=lambda e: next((i for i, k in enumerate(ordre) if FAVORIS[k] in e[1]), 999))
    return fav + sorted(autres, key=lambda e: e[1])


def preparer(dossier_soh, entree, age="enfant", niveau=1, heure=12, outils_dev=True, extra=None):
    """`extra` : informations en plus gardées pour « relancer au même endroit » (ex. {"lieu": slug, "depart": 0} : un lieu du mod)"""
    cfg = {"entree": entree, "age": age, "niveau": niveau, "heure": heure, "outils_dev": outils_dev}
    cfg.update(extra or {})
    (Path(dossier_soh) / "sohmod_debug.json").write_text(json.dumps(cfg))
    return cfg


def annuler(dossier_soh):
    f = Path(dossier_soh) / "sohmod_debug.json"
    if f.exists():
        f.unlink()


def module_present(dossier_soh):
    """Le lancement en debug a besoin du module SohModderDebug COMPILÉ dans le programme SoH lancé.
    dossier_soh = un Projet (on prend le dossier du programme) ou un dossier."""
    d = Path(getattr(dossier_soh, "soh_exe", dossier_soh))
    for f in [d / n for n in ("soh.elf", "soh.exe", "soh")] + [d / s / "soh.exe" for s in ("Release", "RelWithDebInfo", "Debug")]:
        if f.is_file():
            try:
                return b"sohmod_debug.json" in f.read_bytes()
            except OSError:
                return False
    return False


MESSAGE_SANS_MODULE = (
    "Le SoH que SohModder lance n'a pas le module de lancement en debug.\n\n"
    "Ce n'est pas le fichier SohModderDebug.cpp qui manque : il faut que SoH soit RECOMPILÉ avec ses sources "
    "(SohModder y installe ce fichier tout seul), puis lancer CE SoH recompilé. Un SoH téléchargé tout fait "
    "(AppImage, version Windows) ne l'a jamais.\n\n"
    "→ Onglet Scripts : « Compiler », puis indique à SohModder le dossier du SoH compilé "
    "(Linux : <sources>/build-cmake/soh ; Windows : le dossier où est le soh.exe compilé, souvent "
    "<sources>/build/x64/Release) comme dossier de Ship of Harkinian, dans sohmod.local.toml (ligne soh = …).\n\n"
    "En attendant, le jeu se lance normalement : menu de SoH > Developer Tools > Warp pour te téléporter.")
