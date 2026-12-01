"""Textes du jeu (ressource Text, OTXT) <-> fichier texte lisible.

Corps de la ressource : u32 nombre, puis pour chaque message :
  u16 id, u8 type de boîte, u8 position, u32 longueur, octets du message (encodage N64/PAL).

Format lisible (un fichier par langue) :
    === 0x1000 BLACK VARIABLE
    {UNSKIPPABLE}{COLOR:LIGHTBLUE}Salut!
    Deuxième ligne de la bulle.
    {BOX_BREAK}
    Bulle suivante.{EVENT}

- Les retours à la ligne sont de vrais retours à la ligne ; {BOX_BREAK} change de bulle.
- Boutons : [A] [B] [C] [L] [R] [Z] [C-Up] [C-Down] [C-Left] [C-Right] [Control-Pad] [D-Pad], flèche : ▼
- Les accents français sont gérés (é è à ç ô ù î...). Pas de « », pas de œ (le jeu ne les a pas).
"""
import re
import struct

from .archive import CODES, TAILLE_ENTETE, Entete

TYPES_BOITE = {0: "BLACK", 1: "WOODEN", 2: "BLUE", 3: "OCARINA", 4: "NONE_BOTTOM", 5: "NONE_NO_SHADOW", 11: "CREDITS"}
POSITIONS = {0: "VARIABLE", 1: "TOP", 2: "MIDDLE", 3: "BOTTOM"}
COULEURS = {0: "DEFAULT", 1: "RED", 2: "ADJUSTABLE", 3: "BLUE", 4: "LIGHTBLUE", 5: "PURPLE", 6: "YELLOW", 7: "BLACK"}

# code -> (nom, nombre d'octets d'argument)
CODES_CTRL = {
    0x02: ("END", 0), 0x04: ("BOX_BREAK", 0), 0x05: ("COLOR", 1), 0x06: ("SHIFT", 1), 0x07: ("TEXTID", 2),
    0x08: ("QUICKTEXT_ENABLE", 0), 0x09: ("QUICKTEXT_DISABLE", 0), 0x0A: ("PERSISTENT", 0), 0x0B: ("EVENT", 0),
    0x0C: ("BOX_BREAK_DELAYED", 1), 0x0D: ("AWAIT_BUTTON_PRESS", 0), 0x0E: ("FADE", 1), 0x0F: ("NAME", 0),
    0x10: ("OCARINA", 0), 0x11: ("FADE2", 2), 0x12: ("SFX", 2), 0x13: ("ITEM_ICON", 1), 0x14: ("TEXT_SPEED", 1),
    0x15: ("BACKGROUND", 3), 0x16: ("MARATHON_TIME", 0), 0x17: ("RACE_TIME", 0), 0x18: ("POINTS", 0),
    0x19: ("TOKENS", 0), 0x1A: ("UNSKIPPABLE", 0), 0x1B: ("TWO_CHOICE", 0), 0x1C: ("THREE_CHOICE", 0),
    0x1D: ("FISH_INFO", 0), 0x1E: ("HIGHSCORE", 1), 0x1F: ("TIME", 0),
}
NOMS_CTRL = {v[0]: (k, v[1]) for k, v in CODES_CTRL.items()}

CARACTERES = {
    0x80: "À", 0x81: "î", 0x82: "Â", 0x83: "Ä", 0x84: "Ç", 0x85: "È", 0x86: "É", 0x87: "Ê", 0x88: "Ë", 0x89: "Ï",
    0x8A: "Ô", 0x8B: "Ö", 0x8C: "Ù", 0x8D: "Û", 0x8E: "Ü", 0x8F: "ß", 0x90: "à", 0x91: "á", 0x92: "â", 0x93: "ä",
    0x94: "ç", 0x95: "è", 0x96: "é", 0x97: "ê", 0x98: "ë", 0x99: "ï", 0x9A: "ô", 0x9B: "ö", 0x9C: "ù", 0x9D: "û",
    0x9E: "ü", 0x9F: "[A]", 0xA0: "[B]", 0xA1: "[C]", 0xA2: "[L]", 0xA3: "[R]", 0xA4: "[Z]", 0xA5: "[C-Up]",
    0xA6: "[C-Down]", 0xA7: "[C-Left]", 0xA8: "[C-Right]", 0xA9: "▼", 0xAA: "[Control-Pad]", 0xAB: "[D-Pad]",
}
INVERSE = {v: k for k, v in CARACTERES.items()}


class ErreurTexte(ValueError):
    pass


# ------------------------------------------------------------------ octets -> lisible
def decoder_message(b):
    out, i = [], 0
    while i < len(b):
        c = b[i]
        i += 1
        if c == 0x01:
            out.append("\n")
        elif c in CODES_CTRL:
            nom, n = CODES_CTRL[c]
            arg = b[i:i + n]
            i += n
            if nom == "END":
                break
            if nom == "COLOR":
                out.append("{COLOR:%s}" % COULEURS.get(arg[0] & 0xF, arg[0]))
            elif n == 0:
                out.append("{%s}" % nom)
                if nom in ("BOX_BREAK",):
                    out.append("\n")
            else:
                val = int.from_bytes(arg, "big")
                out.append("{%s:0x%0*X}" % (nom, n * 2, val))
                if nom == "BOX_BREAK_DELAYED":
                    out.append("\n")
        elif c in CARACTERES:
            out.append(CARACTERES[c])
        elif 0x20 <= c < 0x7F:
            out.append(chr(c))
        else:
            out.append("{0x%02X}" % c)
    return "".join(out)


# ------------------------------------------------------------------ lisible -> octets
JETON = re.compile(r"\{([A-Z_0-9]+)(?::([^}]*))?\}|\{0x([0-9A-Fa-f]{2})\}|(\[[A-Za-z-]+\])|(.)", re.S)


def encoder_message(texte, ident=0):
    b = bytearray()
    # le saut de ligne qui suit {BOX_BREAK} n'est que de la mise en page
    texte = re.sub(r"(\{BOX_BREAK(?:_DELAYED:[^}]*)?\})\n", r"\1", texte)
    for m in JETON.finditer(texte):
        nom, arg, hexa, bouton, car = m.groups()
        if nom:
            if nom not in NOMS_CTRL:
                raise ErreurTexte(f"0x{ident:04X} : code inconnu {{{nom}}}")
            code, n = NOMS_CTRL[nom]
            b.append(code)
            if nom == "COLOR":
                inv = {v: k for k, v in COULEURS.items()}
                if arg not in inv:
                    raise ErreurTexte(f"0x{ident:04X} : couleur inconnue {arg} ({', '.join(COULEURS.values())})")
                b.append(0x40 | inv[arg])
            elif n:
                if arg is None:
                    raise ErreurTexte(f"0x{ident:04X} : {{{nom}}} demande une valeur, ex. {{{nom}:0x00}}")
                b += int(arg, 0).to_bytes(n, "big")
        elif hexa:
            b.append(int(hexa, 16))
        elif bouton:
            if bouton not in INVERSE:
                raise ErreurTexte(f"0x{ident:04X} : bouton inconnu {bouton}")
            b.append(INVERSE[bouton])
        else:
            if car == "\n":
                b.append(0x01)
            elif car in INVERSE:
                b.append(INVERSE[car])
            elif 0x20 <= ord(car) < 0x7F:
                b.append(ord(car))
            else:
                raise ErreurTexte(f"0x{ident:04X} : caractère impossible dans le jeu : {car!r}")
    if not re.search(r"\{TEXTID:[^}]*\}\s*$", texte):  # un message qui enchaîne sur un autre n'a pas de fin
        b.append(0x02)
    return bytes(b)


# ------------------------------------------------------------------ ressource <-> fichier
def lire_ressource(data):
    """-> liste de (id, type, position, octets)"""
    (n,) = struct.unpack_from("<I", data, TAILLE_ENTETE)
    k = TAILLE_ENTETE + 4
    msgs = []
    for _ in range(n):
        ident, typ, pos, lg = struct.unpack_from("<HBBI", data, k)
        k += 8
        msgs.append((ident, typ, pos, data[k:k + lg]))
        k += lg
    return msgs


def ecrire_ressource(msgs):
    corps = struct.pack("<I", len(msgs))
    for ident, typ, pos, b in msgs:
        corps += struct.pack("<HBBI", ident, typ, pos, len(b)) + b
    return Entete(CODES["Text"]).octets() + corps


def vers_fichier(msgs):
    lignes = []
    for ident, typ, pos, b in msgs:
        lignes.append(f"=== 0x{ident:04X} {TYPES_BOITE.get(typ, typ)} {POSITIONS.get(pos, pos)}")
        lignes.append(decoder_message(b))
    return "\n".join(lignes) + "\n"


def depuis_fichier(texte):
    inv_t = {v: k for k, v in TYPES_BOITE.items()}
    inv_p = {v: k for k, v in POSITIONS.items()}
    msgs = []
    blocs = re.split(r"^=== ", texte, flags=re.M)
    for bloc in blocs[1:]:
        tete, _, corps = bloc.partition("\n")
        parts = tete.split()
        ident = int(parts[0], 16)
        typ = inv_t.get(parts[1], 0) if len(parts) > 1 else 0
        pos = inv_p.get(parts[2], 0) if len(parts) > 2 else 0
        if corps.endswith("\n"):
            corps = corps[:-1]
        msgs.append((ident, typ, pos, encoder_message(corps, ident)))
    return msgs
