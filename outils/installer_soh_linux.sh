#!/bin/bash
# Installe et compile Ship of Harkinian (même version que l'équipe) pour utiliser SohModder à fond :
# lancement en debug, scripts, personnages créés, lieux reliés, code des objets.
# Linux Mint / Ubuntu. Usage :  bash outils/installer_soh_linux.sh   (demande le mot de passe pour apt)
set -e
VERSION=5b388a25                       # version de SoH utilisée par l'équipe (même code généré partout)
SRC="$HOME/Documents/Zelda/soh"        # où mettre les sources (c'est aussi le chemin par défaut de SohModder)
DONNEES="$HOME/.local/share/soh"       # dossier du SoH officiel : son oot.o2r y est déjà

echo "== 1/5 Outils de compilation (mot de passe demandé) =="
sudo apt update
sudo apt install -y gcc g++ git cmake ninja-build lsb-release libsdl2-dev libsdl2-net-dev libpng-dev \
  libzip-dev zipcmp zipmerge ziptool nlohmann-json3-dev libtinyxml2-dev libspdlog-dev libboost-dev \
  libopengl-dev libogg-dev libvorbis-dev

echo "== 2/5 Sources de SoH ($VERSION) dans $SRC =="
if [ ! -d "$SRC/.git" ]; then
  mkdir -p "$(dirname "$SRC")"
  git clone https://github.com/HarbourMasters/Shipwright.git "$SRC"
fi
cd "$SRC"
git fetch --all --tags
git checkout "$VERSION"
git submodule update --init --recursive

echo "== 3/5 Configuration =="
cmake -H. -Bbuild-cmake -GNinja -DCMAKE_BUILD_TYPE=Release

echo "== 4/5 Compilation (long : 10 à 40 min la première fois) =="
nice -n 19 cmake --build build-cmake --target GenerateSohOtr
nice -n 19 cmake --build build-cmake -j"$(nproc)"

echo "== 5/5 Mise en place =="
JEU="$SRC/build-cmake/soh"
if [ -f "$DONNEES/oot.o2r" ] && [ ! -e "$JEU/oot.o2r" ]; then
  ln -s "$DONNEES/oot.o2r" "$JEU/oot.o2r"     # la même archive du jeu que le SoH officiel (ta ROM)
fi
[ -f "$DONNEES/oot-mq.o2r" ] && [ ! -e "$JEU/oot-mq.o2r" ] && ln -s "$DONNEES/oot-mq.o2r" "$JEU/oot-mq.o2r"
mkdir -p "$JEU/mods"
echo
echo "Terminé ! SoH compilé : $JEU/soh.elf"
[ -e "$JEU/oot.o2r" ] || echo "ATTENTION : pas d'oot.o2r : lance une fois $JEU/soh.elf et donne-lui ta ROM."
echo
echo "Dans chaque mod, mets dans sohmod.local.toml :"
echo "  soh = \"$JEU\""
echo "  sources_soh = \"$SRC\""
echo "Puis dans SohModder : onglet Scripts > Compiler (ajoute le module de SohModder), et c'est prêt."
