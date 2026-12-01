"""Textures N64 <-> PNG, pour les ressources Texture (OTEX) de SoH.

Corps d'une ressource Texture (version 0, après l'en-tête de 64 octets) :
  u32 format, u32 largeur, u32 hauteur, u32 taille, puis les octets N64 bruts (gros-boutiste, comme dans la ROM).
Formats : 1 rgba32, 2 rgba16, 3 ci4, 4 ci8, 5 i4, 6 i8, 7 ia4, 8 ia8, 9 ia16.
Les textures ci4/ci8 ont leur palette (TLUT) dans une AUTRE ressource Texture rgba16 : voir config.py.
"""
import struct

import numpy as np
from PIL import Image

from .archive import CODES, TAILLE_ENTETE, Entete

FORMATS = {1: "rgba32", 2: "rgba16", 3: "ci4", 4: "ci8", 5: "i4", 6: "i8", 7: "ia4", 8: "ia8", 9: "ia16"}
NUMEROS = {v: k for k, v in FORMATS.items()}


# ------------------------------------------------------------------ lecture
def lire_ressource(data):
    """-> (format, largeur, hauteur, octets bruts)"""
    fmt, w, h, n = struct.unpack_from("<IIII", data, TAILLE_ENTETE)
    brut = data[TAILLE_ENTETE + 16: TAILLE_ENTETE + 16 + n]
    return FORMATS.get(fmt, f"?{fmt}"), w, h, brut


def _nibbles(brut, n):
    b = np.frombuffer(brut, dtype=np.uint8)
    out = np.empty(b.size * 2, dtype=np.uint8)
    out[0::2], out[1::2] = b >> 4, b & 0xF
    return out[:n]


def rgba16_vers_rgba(v):
    v = v.astype(np.uint32)
    r, g, b = (v >> 11) & 31, (v >> 6) & 31, (v >> 1) & 31
    a = (v & 1) * 255
    return np.stack([(r << 3) | (r >> 2), (g << 3) | (g >> 2), (b << 3) | (b >> 2), a], -1).astype(np.uint8)


def decoder(fmt, w, h, brut, palette=None):
    """octets N64 -> image PIL. Pour ci4/ci8 : palette = octets rgba16 de la TLUT (sinon niveaux de gris)."""
    n = w * h
    if fmt == "rgba32":
        return Image.fromarray(np.frombuffer(brut, np.uint8)[: n * 4].reshape(h, w, 4), "RGBA")
    if fmt == "rgba16":
        return Image.fromarray(rgba16_vers_rgba(np.frombuffer(brut, ">u2")[:n]).reshape(h, w, 4), "RGBA")
    if fmt in ("ci8", "ci4"):
        idx = np.frombuffer(brut, np.uint8)[:n] if fmt == "ci8" else _nibbles(brut, n)
        im = Image.fromarray(idx.reshape(h, w), "P")
        if palette:
            pal = rgba16_vers_rgba(np.frombuffer(palette, ">u2"))
            pal = np.concatenate([pal, np.zeros((256 - len(pal), 4), np.uint8)]) if len(pal) < 256 else pal[:256]
            im.putpalette(pal[:, :3].reshape(-1).tolist())
            im.info["transparency"] = bytes(pal[:, 3].tolist())
        else:
            im.putpalette([v for i in range(256) for v in (i, i, i)])
        return im
    if fmt == "i8":
        return Image.fromarray(np.frombuffer(brut, np.uint8)[:n].reshape(h, w), "L")
    if fmt == "i4":
        return Image.fromarray((_nibbles(brut, n).astype(np.uint16) * 17).astype(np.uint8).reshape(h, w), "L")
    if fmt == "ia16":
        return Image.fromarray(np.frombuffer(brut, np.uint8)[: n * 2].reshape(h, w, 2), "LA")
    if fmt == "ia8":
        b = np.frombuffer(brut, np.uint8)[:n].astype(np.uint16)
        return Image.fromarray(np.stack([(b >> 4) * 17, (b & 15) * 17], -1).astype(np.uint8).reshape(h, w, 2), "LA")
    if fmt == "ia4":
        v = _nibbles(brut, n).astype(np.uint16)
        i = (v >> 1) * 255 // 7
        a = (v & 1) * 255
        return Image.fromarray(np.stack([i, a], -1).astype(np.uint8).reshape(h, w, 2), "LA")
    raise ValueError(f"format inconnu : {fmt}")


# ------------------------------------------------------------------ écriture
def _rgba16(px):
    px = px.astype(np.uint16)
    r, g, b, a = (px[..., i] for i in range(4))
    return (((r >> 3) << 11) | ((g >> 3) << 6) | ((b >> 3) << 1) | (a >= 128)).astype(">u2").tobytes()


def _gris_alpha(im):
    if im.mode == "L":
        i = np.array(im, dtype=np.uint16)
        return i, np.full_like(i, 255)
    if im.mode == "LA":
        px = np.array(im, dtype=np.uint16)
        return px[..., 0], px[..., 1]
    px = np.array(im.convert("RGBA"), dtype=np.uint16)
    i = (px[..., 0] * 299 + px[..., 1] * 587 + px[..., 2] * 114) // 1000
    return i, px[..., 3]


def _paquet4(v):
    v = v.reshape(-1).astype(np.uint8)
    if v.size % 2:
        v = np.append(v, 0)
    return ((v[0::2] << 4) | (v[1::2] & 15)).astype(np.uint8).tobytes()


def encoder(im, fmt):
    """image PIL -> octets N64."""
    if fmt in ("ci8", "ci4"):
        if im.mode != "P":
            raise ValueError("une texture ci4/ci8 doit être un PNG en couleurs indexées (mode P)")
        idx = np.array(im, dtype=np.uint8)
        return idx.tobytes() if fmt == "ci8" else _paquet4(idx & 15)
    if fmt == "rgba32":
        return np.array(im.convert("RGBA"), dtype=np.uint8).tobytes()
    if fmt == "rgba16":
        return _rgba16(np.array(im.convert("RGBA")))
    i, a = _gris_alpha(im)
    if fmt == "i8":
        return i.astype(np.uint8).tobytes()
    if fmt == "i4":
        return _paquet4(i >> 4)
    if fmt == "ia16":
        return np.stack([i, a], -1).astype(np.uint8).tobytes()
    if fmt == "ia8":
        return (((i >> 4) << 4) | (a >> 4)).astype(np.uint8).tobytes()
    if fmt == "ia4":
        return _paquet4(((i >> 5) << 1) | (a >= 128))
    raise ValueError(f"format inconnu : {fmt}")


def palette_rgba16(im, n):
    """palette d'un PNG indexé -> octets rgba16 (n couleurs) pour la ressource TLUT."""
    pal = list(im.getpalette() or [])[:768]
    pal += [0] * (768 - len(pal))
    rgb = np.array(pal, dtype=np.uint16).reshape(256, 3)
    alpha = np.full(256, 255, dtype=np.uint16)
    t = im.info.get("transparency")
    if isinstance(t, (bytes, bytearray)):
        alpha[: len(t)] = np.frombuffer(bytes(t), np.uint8)
    elif isinstance(t, int):
        alpha[t] = 0
    return _rgba16(np.concatenate([rgb, alpha[:, None]], 1)[:n])


def ressource(fmt, w, h, brut):
    return Entete(CODES["Texture"]).octets() + struct.pack("<IIII", NUMEROS[fmt], w, h, len(brut)) + brut


def sauver_png(im, chemin):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    if im.mode == "P" and isinstance(im.info.get("transparency"), (bytes, bytearray)):
        im.save(chemin, transparency=im.info["transparency"])
    else:
        im.save(chemin)
