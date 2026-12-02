"""Widget 3D (OpenGL) pour Tk : afficher un lieu du jeu, y bouger la caméra, choisir et déplacer des objets.

Choix technique : PyOpenGL + pyopengltk (un widget Tk qui contient une fenêtre OpenGL), car ça marche avec le Tk
de Python tel quel sous Linux (X11/XWayland) ET sous Windows, sans installer d'autre grosse bibliothèque.
On n'utilise que l'OpenGL « classique » (tampons VBO + pipeline fixe), accepté par toutes les cartes graphiques.

La géométrie (lieu, décors) est construite UNE fois en tampons ; ensuite chaque image n'est qu'une série de dessins.
"""
import ctypes
import math
import tkinter as tk

import numpy as np
from OpenGL import GL
from pyopengltk import OpenGLFrame
from PIL import Image

from . import monde

SENS_SOURIS = 0.005
CTRL, ALT, MAJ = 0x4, 0x8 | 0x20000, 0x1


# ------------------------------------------------------------------ matrices
def perspective(fov, aspect, near, far):
    f = 1 / math.tan(math.radians(fov) / 2)
    m = np.zeros((4, 4))
    m[0, 0], m[1, 1] = f / aspect, f
    m[2, 2], m[2, 3] = (far + near) / (near - far), 2 * far * near / (near - far)
    m[3, 2] = -1
    return m


def regarder(eye, cible, haut=(0, 1, 0)):
    eye, cible, haut = (np.asarray(v, float) for v in (eye, cible, haut))
    f = cible - eye
    f /= np.linalg.norm(f) or 1
    s = np.cross(f, haut)
    s /= np.linalg.norm(s) or 1
    u = np.cross(s, f)
    m = np.eye(4)
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def mat_modele(pos, ry, echelle):
    a = math.radians(ry)
    c, s = math.cos(a), math.sin(a)
    m = np.eye(4)
    m[:3, :3] = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]) * echelle
    m[:3, 3] = pos
    return m


def vers_gl(m):
    return np.ascontiguousarray(m.T, dtype=np.float32)


# ------------------------------------------------------------------ maillage -> tampons GL
def maillage_gl(mail, tex_gl):
    """dict {"lots": [(tex, pos, uv, col)]} -> [(vbo, n sommets, texture GL ou 0)] (contexte GL actif)"""
    sortie = []
    for tex, pos, uv, col in mail["lots"]:
        n = len(pos)
        if not n:
            continue
        buf = np.zeros(n, dtype=[("p", "<f4", 3), ("uv", "<f4", 2), ("c", "u1", 4)])
        buf["p"], buf["uv"], buf["c"] = pos, uv, col
        vbo = GL.glGenBuffers(1)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, vbo)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, buf.nbytes, buf, GL.GL_STATIC_DRAW)
        sortie.append((vbo, n, tex_gl(tex)))
    GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
    return sortie


def dessiner_lots(lots):
    GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
    GL.glEnableClientState(GL.GL_TEXTURE_COORD_ARRAY)
    GL.glEnableClientState(GL.GL_COLOR_ARRAY)
    for vbo, n, tex in lots:
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, vbo)
        GL.glVertexPointer(3, GL.GL_FLOAT, 24, ctypes.c_void_p(0))
        GL.glTexCoordPointer(2, GL.GL_FLOAT, 24, ctypes.c_void_p(12))
        GL.glColorPointer(4, GL.GL_UNSIGNED_BYTE, 24, ctypes.c_void_p(20))
        if tex:
            GL.glEnable(GL.GL_TEXTURE_2D)
            GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        else:
            GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDrawArrays(GL.GL_TRIANGLES, 0, n)
    GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
    GL.glDisableClientState(GL.GL_VERTEX_ARRAY)
    GL.glDisableClientState(GL.GL_TEXTURE_COORD_ARRAY)
    GL.glDisableClientState(GL.GL_COLOR_ARRAY)
    GL.glDisable(GL.GL_TEXTURE_2D)


CUBE = np.array([  # 6 faces, 4 sommets (cube de -1 à 1 sur x/z, 0 à 1 sur y)
    (-1, 0, -1), (1, 0, -1), (1, 1, -1), (-1, 1, -1), (-1, 0, 1), (-1, 1, 1), (1, 1, 1), (1, 0, 1),
    (-1, 0, -1), (-1, 1, -1), (-1, 1, 1), (-1, 0, 1), (1, 0, -1), (1, 0, 1), (1, 1, 1), (1, 1, -1),
    (-1, 1, -1), (1, 1, -1), (1, 1, 1), (-1, 1, 1), (-1, 0, -1), (-1, 0, 1), (1, 0, 1), (1, 0, -1)], dtype=np.float32)
ARETES = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]


class Vue3D(OpenGLFrame):
    """Rappels attendus de `app` (tous facultatifs) : avant_modif(), modifie(kind), selectionne(sel), poser(x,y,z),
    annuler(), supprimer(), dupliquer(), couleur_acteur(a) -> ((r,g,b), hauteur, rayon), maillage_decor(d) -> dict|None,
    texture(nom) -> image PIL RGBA ou None, miniature_prete()."""

    def __init__(self, master, app, **kw):
        super().__init__(master, **kw)
        self.app = app
        self.animate = 0
        self.width, self.height = 800, 600
        # contenu
        self.mail_lieu = None
        self.lots_lieu = []
        self._lieu_a_envoyer = False
        self.sol = monde.Sol([])
        self.acteurs, self.decors = [], []
        self.sel = None                      # ("a", i) ou ("d", i)
        self.mode_pose = False
        self.grille = 0                      # pas d'aimantation (0 = aucune)
        self.coller_au_sol = True
        self.afficher_acteurs = True
        self._tex = {}
        self._lots_decor = {}
        self._miniatures = []
        # caméra
        self.eye = np.array([0.0, 800.0, 1500.0])
        self.yaw, self.pitch = 0.0, -0.4
        self.vitesse = 600.0
        self._touches = set()
        self._relache = {}
        self._boucle_on = False
        self._rd = False
        self._action = None
        self._dernier = None
        self.fond = (0.62, 0.74, 0.88)
        self._init_ok = False
        for ev, f in (("<ButtonPress-1>", self._g_appui), ("<B1-Motion>", self._g_bouge),
                      ("<ButtonRelease-1>", self._g_relache), ("<ButtonPress-3>", self._d_appui),
                      ("<B3-Motion>", self._d_bouge), ("<ButtonRelease-3>", self._d_relache),
                      ("<ButtonPress-2>", self._m_appui), ("<B2-Motion>", self._m_bouge),
                      ("<ButtonRelease-2>", self._m_relache), ("<MouseWheel>", self._roulette),
                      ("<Button-4>", self._roulette), ("<Button-5>", self._roulette),
                      ("<KeyPress>", self._touche), ("<KeyRelease>", self._touche_off),
                      ("<Enter>", self._entre)):
            self.bind(ev, f)
        self.configure(takefocus=1)

    def _entre(self, e):
        f = self.focus_get()
        if not isinstance(f, (tk.Entry, tk.Text, tk.Spinbox)) and "entry" not in str(getattr(f, "winfo_class", lambda: "")()).lower() \
                and "combobox" not in str(getattr(f, "winfo_class", lambda: "")()).lower():
            self.focus_set()

    # ================================================================ GL : initialisation, redessin
    def initgl(self):
        self._init_ok = True
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glDisable(GL.GL_CULL_FACE)
        GL.glEnable(GL.GL_ALPHA_TEST)
        GL.glAlphaFunc(GL.GL_GREATER, 0.4)
        GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_TEXTURE_ENV_MODE, GL.GL_MODULATE)
        GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, 1)

    def tkResize(self, evt):
        self.width, self.height = max(1, evt.width), max(1, evt.height)
        self.demander()

    def demander(self):
        """demande un redessin (regroupe les demandes : jamais plus de ~100 par seconde)"""
        if not self._rd:
            self._rd = True
            self.after(8, self._faire)

    def _faire(self):
        self._rd = False
        if self._init_ok and self.winfo_ismapped():
            self._display()

    def _tex_gl(self, nom):
        if not nom:
            return 0
        if nom in self._tex:
            return self._tex[nom]
        im = self.app.texture(nom) if hasattr(self.app, "texture") else None
        if im is None:
            self._tex[nom] = 0
            return 0
        im = im.convert("RGBA")
        t = GL.glGenTextures(1)
        GL.glBindTexture(GL.GL_TEXTURE_2D, t)
        GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, im.width, im.height, 0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE,
                        im.tobytes())
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_NEAREST)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_NEAREST)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_REPEAT)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_REPEAT)
        self._tex[nom] = t
        return t

    def _lots_de(self, mail):
        cle = id(mail)
        if cle not in self._lots_decor:
            self._lots_decor[cle] = (mail, maillage_gl(mail, self._tex_gl))  # (mail gardé : l'id reste valable)
        return self._lots_decor[cle][1]

    def liberer_cache(self):
        """à appeler quand un décor est remplacé (les anciens maillages ne servent plus)"""
        self._vider = True

    # ---------------------------------------------------------------- matrices de la caméra
    def avant(self):
        cp = math.cos(self.pitch)
        return np.array([cp * math.sin(self.yaw), math.sin(self.pitch), -cp * math.cos(self.yaw)])

    def droite(self):
        return np.array([math.cos(self.yaw), 0.0, math.sin(self.yaw)])

    def matrices(self):
        P = perspective(60, self.width / self.height, 4.0, 60000.0)
        V = regarder(self.eye, self.eye + self.avant())
        return P, V

    def rayon_ecran(self, x, y):
        P, V = self.matrices()
        inv = np.linalg.inv(P @ V)
        ndc = np.array([2 * x / self.width - 1, 1 - 2 * y / self.height])
        a = inv @ np.array([ndc[0], ndc[1], -1, 1])
        b = inv @ np.array([ndc[0], ndc[1], 1, 1])
        a, b = a[:3] / a[3], b[:3] / b[3]
        d = b - a
        return a, d / np.linalg.norm(d)

    # ---------------------------------------------------------------- dessin
    def redraw(self):
        if getattr(self, "_vider", False):
            self._vider = False
            for _, lots in self._lots_decor.values():
                for vbo, _, _ in lots:
                    GL.glDeleteBuffers(1, [vbo])
            self._lots_decor = {}
        if self._lieu_a_envoyer:
            self._lieu_a_envoyer = False
            self.lots_lieu = maillage_gl(self.mail_lieu, self._tex_gl) if self.mail_lieu else []
        self._vider_miniatures()
        GL.glViewport(0, 0, self.width, self.height)
        GL.glClearColor(*self.fond, 1)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
        P, V = self.matrices()
        GL.glMatrixMode(GL.GL_PROJECTION)
        GL.glLoadMatrixf(vers_gl(P))
        GL.glMatrixMode(GL.GL_MODELVIEW)
        GL.glLoadMatrixf(vers_gl(V))
        GL.glColor4f(1, 1, 1, 1)
        dessiner_lots(self.lots_lieu)
        for i, d in enumerate(self.decors):
            mail = self.app.maillage_decor(d)
            if not mail:
                continue
            GL.glPushMatrix()
            GL.glMultMatrixf(vers_gl(mat_modele((d["x"], d["y"], d["z"]), d.get("ry", 0), d.get("echelle", 1.0))))
            dessiner_lots(self._lots_de(mail))
            GL.glPopMatrix()
        GL.glDisable(GL.GL_ALPHA_TEST)
        if self.afficher_acteurs:
            self._dessiner_acteurs()
        GL.glDisable(GL.GL_DEPTH_TEST)
        self._dessiner_selection()
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glEnable(GL.GL_ALPHA_TEST)

    def _boite_acteur(self, a):
        (r, g, b), h, ray = self.app.couleur_acteur(a)
        return (r, g, b), h, ray

    def _dessiner_acteurs(self):
        GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
        GL.glVertexPointer(3, GL.GL_FLOAT, 0, CUBE)
        for i, a in enumerate(self.acteurs):
            (r, g, b), h, ray = self._boite_acteur(a)
            GL.glPushMatrix()
            GL.glTranslatef(a["x"], a["y"], a["z"])
            GL.glRotatef(a.get("ry", 0) * 360 / 65536, 0, 1, 0)
            GL.glScalef(ray, h, ray)
            GL.glColor3f(r, g, b)
            GL.glDrawArrays(GL.GL_QUADS, 0, 24)
            GL.glPopMatrix()
            # petit museau pour voir où il regarde
            GL.glPushMatrix()
            GL.glTranslatef(a["x"], a["y"] + h * 0.6, a["z"])
            GL.glRotatef(a.get("ry", 0) * 360 / 65536, 0, 1, 0)
            GL.glScalef(ray * 0.25, h * 0.25, ray * 1.25)
            GL.glColor3f(r * 0.5, g * 0.5, b * 0.5)
            GL.glTranslatef(0, -0.5, 0.8)
            GL.glDrawArrays(GL.GL_QUADS, 0, 24)
            GL.glPopMatrix()
        GL.glDisableClientState(GL.GL_VERTEX_ARRAY)

    def _dessiner_selection(self):
        s = self._selection_boite()
        if not s:
            return
        (mn, mx), M = s
        GL.glPushMatrix()
        GL.glMultMatrixf(vers_gl(M))
        GL.glColor3f(1, 0.9, 0.1)
        GL.glLineWidth(3)
        pts = [(x, y, z) for x in (mn[0], mx[0]) for y in (mn[1], mx[1]) for z in (mn[2], mx[2])]
        # ordre des 8 coins : index = 4*ix + 2*iy + iz
        paires = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
        GL.glBegin(GL.GL_LINES)
        for a, b in paires:
            GL.glVertex3f(*pts[a])
            GL.glVertex3f(*pts[b])
        GL.glEnd()
        GL.glPopMatrix()
        GL.glLineWidth(1)

    def _selection_boite(self):
        """((min, max) en coordonnées locales, matrice du modèle) de l'objet choisi"""
        if not self.sel:
            return None
        k, i = self.sel
        if k == "a" and i < len(self.acteurs):
            a = self.acteurs[i]
            _, h, ray = self._boite_acteur(a)
            M = mat_modele((a["x"], a["y"], a["z"]), a.get("ry", 0) * 360 / 65536, 1.0)
            return ((-ray * 1.1, -2, -ray * 1.1), (ray * 1.1, h + 2, ray * 1.1)), M
        if k == "d" and i < len(self.decors):
            d = self.decors[i]
            mail = self.app.maillage_decor(d)
            if not mail:
                return None
            return (mail["mn"], mail["mx"]), mat_modele((d["x"], d["y"], d["z"]), d.get("ry", 0), d.get("echelle", 1.0))
        return None

    # ================================================================ contenu
    def charger_lieu(self, maillage, sol, remettre_camera=True):
        self.mail_lieu = maillage
        self._lieu_a_envoyer = True
        self.sol = sol
        if remettre_camera and maillage and len(maillage["lots"]):
            pts = np.concatenate([l[1] for l in maillage["lots"]])
            self.cadrer(np.percentile(pts, 2, axis=0), np.percentile(pts, 98, axis=0))
        self.demander()

    def cadrer(self, mn, mx):
        mn, mx = np.asarray(mn, float), np.asarray(mx, float)
        centre = (mn + mx) / 2
        rayon = float(np.linalg.norm(mx - mn)) / 2 or 500
        self.yaw, self.pitch = 0.5, -0.55
        self.eye = centre - self.avant() * rayon * 1.6
        self.vitesse = max(100.0, rayon * 0.6)
        self.demander()

    def aller_a(self, p, dist=400):
        self.eye = np.asarray(p, float) - self.avant() * dist
        self.demander()

    def poser_sur_sol(self, o):
        """('a'|'d', i) -> ajuste y pour que l'objet touche le sol"""
        k, i = o
        e = (self.acteurs if k == "a" else self.decors)[i]
        h = self.sol.sol_sous(e["x"], e["y"], e["z"])
        if h is not None:
            e["y"] = round(h)
            return True
        return False

    def centre_vue_sol(self):
        """point du sol au milieu de l'écran (pour placer un objet sans cliquer)"""
        return self.point_sol(self.width / 2, self.height / 2)

    def point_sol(self, px, py):
        o, d = self.rayon_ecran(px, py)
        t = self.sol.rayon(o, d)
        if t is not None:
            return o + d * t
        if d[1] < -1e-4:  # sinon : le plan horizontal à la hauteur du lieu
            y0 = float(self.sol.mn[1]) if len(self.sol.t) else 0.0
            t = (y0 - o[1]) / d[1]
            return o + d * t
        return None

    # ================================================================ sélection par clic
    def objet_sous(self, px, py):
        o, d = self.rayon_ecran(px, py)
        meilleur, tmin = None, 1e18
        if self.afficher_acteurs:
            for i, a in enumerate(self.acteurs):
                _, h, ray = self._boite_acteur(a)
                t = self._rayon_boite(o, d, (-ray * 1.2, 0, -ray * 1.2), (ray * 1.2, h, ray * 1.2),
                                      mat_modele((a["x"], a["y"], a["z"]), a.get("ry", 0) * 360 / 65536, 1.0))
                if t is not None and t < tmin:
                    meilleur, tmin = ("a", i), t
        for i, dd in enumerate(self.decors):
            mail = self.app.maillage_decor(dd)
            if not mail:
                continue
            t = self._rayon_boite(o, d, mail["mn"], mail["mx"],
                                  mat_modele((dd["x"], dd["y"], dd["z"]), dd.get("ry", 0), dd.get("echelle", 1.0)))
            if t is not None and t < tmin:
                meilleur, tmin = ("d", i), t
        return meilleur

    @staticmethod
    def _rayon_boite(o, d, mn, mx, M):
        inv = np.linalg.inv(M)
        ol = (inv @ np.append(o, 1))[:3]
        dl = inv[:3, :3] @ d
        t0, t1 = 0.0, 1e18
        for k in range(3):
            if abs(dl[k]) < 1e-9:
                if ol[k] < mn[k] or ol[k] > mx[k]:
                    return None
            else:
                a, b = (mn[k] - ol[k]) / dl[k], (mx[k] - ol[k]) / dl[k]
                if a > b:
                    a, b = b, a
                t0, t1 = max(t0, a), min(t1, b)
                if t0 > t1:
                    return None
        return t0

    def _objet(self, sel):
        k, i = sel
        L = self.acteurs if k == "a" else self.decors
        return L[i] if i < len(L) else None

    def choisir(self, sel, notifier=True):
        self.sel = sel
        if notifier and hasattr(self.app, "selectionne"):
            self.app.selectionne(sel)
        self.demander()

    # ================================================================ souris
    def _etat(self, e):
        return e.state

    def _g_appui(self, e):
        self.focus_set()
        self._dernier = (e.x, e.y)
        if self.mode_pose:
            self._action = {"type": "pose", "x": e.x, "y": e.y, "bouge": False}
            return
        s = self.objet_sous(e.x, e.y)
        self.choisir(s)
        if not s:
            self._action = None
            return
        obj = self._objet(s)
        o, d = self.rayon_ecran(e.x, e.y)
        plan = obj["y"]
        t = (plan - o[1]) / d[1] if abs(d[1]) > 1e-6 else 0
        p = o + d * t
        self._action = {"type": "deplace", "plan": plan, "dx": obj["x"] - p[0], "dz": obj["z"] - p[2], "debut": False,
                        "y0": obj["y"], "py": e.y}

    def _g_bouge(self, e):
        a = self._action
        if not a:
            return
        if a["type"] == "pose":
            a["bouge"] = a["bouge"] or abs(e.x - a["x"]) + abs(e.y - a["y"]) > 4
            return
        obj = self._objet(self.sel) if self.sel else None
        if obj is None:
            return
        if not a["debut"]:
            a["debut"] = True
            if hasattr(self.app, "avant_modif"):
                self.app.avant_modif()
        if e.state & ALT:  # hauteur
            dist = float(np.linalg.norm(np.array([obj["x"], obj["y"], obj["z"]]) - self.eye))
            obj["y"] = round(a["y0"] - (e.y - a["py"]) * max(0.5, dist * 0.003))
            a["plan"] = obj["y"]
        else:
            o, d = self.rayon_ecran(e.x, e.y)
            if abs(d[1]) > 1e-6:
                t = (a["plan"] - o[1]) / d[1]
                if 0 < t < 60000:
                    p = o + d * t
                    x, z = p[0] + a["dx"], p[2] + a["dz"]
                    if self.grille:
                        x, z = round(x / self.grille) * self.grille, round(z / self.grille) * self.grille
                    obj["x"], obj["z"] = round(x), round(z)
                    if self.coller_au_sol:
                        h = self.sol.sol_sous(obj["x"], a["plan"], obj["z"], 60)
                        if h is not None:
                            obj["y"] = round(h)
                            a["y0"], a["py"] = obj["y"], e.y
                            a["plan"] = obj["y"]
        if hasattr(self.app, "modifie"):
            self.app.modifie("deplace")
        self.demander()

    def _g_relache(self, e):
        a, self._action = self._action, None
        if a and a["type"] == "pose" and not a["bouge"]:
            p = self.point_sol(e.x, e.y)
            if p is not None and hasattr(self.app, "poser"):
                x, z = p[0], p[2]
                if self.grille:
                    x, z = round(x / self.grille) * self.grille, round(z / self.grille) * self.grille
                self.app.poser(round(x), round(p[1]), round(z))
        elif a and a["type"] == "deplace" and a["debut"] and hasattr(self.app, "modifie"):
            self.app.modifie("fin")

    def _d_appui(self, e):
        self.focus_set()
        self._dernier = (e.x, e.y)
        self._touches_souris = True
        self._droit = True

    def _d_bouge(self, e):
        if self._dernier:
            self.yaw += (e.x - self._dernier[0]) * SENS_SOURIS
            self.pitch = max(-1.5, min(1.5, self.pitch - (e.y - self._dernier[1]) * SENS_SOURIS))
            self._dernier = (e.x, e.y)
            self.demander()

    def _d_relache(self, e):
        self._droit = False

    def _m_appui(self, e):
        self.focus_set()
        self._dernier = (e.x, e.y)
        # pivot = ce qu'on regarde au centre de l'écran
        o, d = self.rayon_ecran(self.width / 2, self.height / 2)
        t = self.sol.rayon(o, d)
        dist = t if t else 800.0
        if self.sel and self._objet(self.sel):
            ob = self._objet(self.sel)
            dist = float(np.linalg.norm(np.array([ob["x"], ob["y"], ob["z"]]) - self.eye))
            self._pivot = np.array([ob["x"], ob["y"] + 20, ob["z"]], float)
        else:
            self._pivot = self.eye + self.avant() * dist
        self._dist_pivot = max(50.0, dist)

    def _m_bouge(self, e):
        if self._dernier is None:
            return
        dx, dy = e.x - self._dernier[0], e.y - self._dernier[1]
        self._dernier = (e.x, e.y)
        if e.state & MAJ:  # glisser le décor (translation de la caméra)
            k = self._dist_pivot * 0.0012
            haut = np.cross(self.droite(), self.avant())
            self.eye += -self.droite() * dx * k + haut * dy * k
            self._pivot += -self.droite() * dx * k + haut * dy * k
        else:
            self.yaw += dx * SENS_SOURIS
            self.pitch = max(-1.5, min(1.5, self.pitch - dy * SENS_SOURIS))
            self.eye = self._pivot - self.avant() * self._dist_pivot
        self.demander()

    def _m_relache(self, e):
        self._dernier = None

    def _roulette(self, e):
        sens = 1 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else -1
        if "r" in self._touches and self.sel and self._objet(self.sel):
            self.tourner(15 * sens)
            return
        if getattr(self, "_droit", False):  # clic droit tenu : molette = vitesse de la caméra
            self.vitesse = max(30.0, min(20000.0, self.vitesse * (1.25 if sens > 0 else 0.8)))
            if hasattr(self.app, "dire"):
                self.app.dire(f"Vitesse de la caméra : {int(self.vitesse)}")
            return
        self.eye = self.eye + self.avant() * sens * max(30.0, self.vitesse * 0.25)  # zoom
        self.demander()

    # ================================================================ clavier
    def _touche(self, e):
        k = e.keysym
        kl = k.lower()
        if kl in self._relache:
            self.after_cancel(self._relache.pop(kl))
        ctrl = e.state & CTRL
        if ctrl and kl == "z":
            return self.app.annuler() if hasattr(self.app, "annuler") else None
        if ctrl and kl == "d":
            return self.app.dupliquer() if hasattr(self.app, "dupliquer") else None
        if k in ("Delete", "BackSpace"):
            return self.app.supprimer() if hasattr(self.app, "supprimer") else None
        if k == "Escape":
            if hasattr(self.app, "echap"):
                self.app.echap()
            return
        if kl == "f" and self.sel and self._objet(self.sel):
            o = self._objet(self.sel)
            self.aller_a((o["x"], o["y"], o["z"]), 500)
            return
        if kl == "g" and self.sel and self._objet(self.sel):
            self._modif_sel(lambda o: self.poser_sur_sol(self.sel))
            return
        if self.sel and self._objet(self.sel) and not ctrl:
            pas = 25 if e.state & MAJ else 5
            if k in ("Up", "Prior"):
                return self._modif_sel(lambda o: o.__setitem__("y", o["y"] + pas * (4 if k == "Prior" else 1)))
            if k in ("Down", "Next"):
                return self._modif_sel(lambda o: o.__setitem__("y", o["y"] - pas * (4 if k == "Next" else 1)))
            if k == "Left":
                return self.tourner(-15)
            if k == "Right":
                return self.tourner(15)
        if kl in ("z", "w", "s", "q", "a", "d", "e", "c", "r", "shift_l", "shift_r") and not ctrl:
            self._touches.add(kl)
            if kl not in ("r", "shift_l", "shift_r") and not self._boucle_on:
                self._boucle_on = True
                self._temps = None
                self._boucle()

    def _touche_off(self, e):
        kl = e.keysym.lower()
        # sous Linux, la répétition clavier envoie relâché+appuyé : on attend un peu avant de lâcher vraiment
        self._relache[kl] = self.after(40, lambda: (self._touches.discard(kl), self._relache.pop(kl, None)))

    def _boucle(self):
        import time
        maintenant = time.time()
        dt = min(0.05, maintenant - self._temps) if self._temps else 0.016
        self._temps = maintenant
        t = self._touches
        v = self.vitesse * (4 if ({"shift_l", "shift_r"} & t) else 1) * dt
        m = np.zeros(3)
        if t & {"z", "w"}:
            m += self.avant()
        if "s" in t:
            m -= self.avant()
        if t & {"q", "a"}:
            m -= self.droite()
        if "d" in t:
            m += self.droite()
        if "e" in t:
            m += np.array([0, 1.0, 0])
        if "c" in t:
            m -= np.array([0, 1.0, 0])
        if np.any(m):
            self.eye = self.eye + m * v
            self.demander()
        if t & {"z", "w", "s", "q", "a", "d", "e", "c"}:
            self.after(16, self._boucle)
        else:
            self._boucle_on = False

    # ================================================================ modifications de l'objet choisi
    def _modif_sel(self, f):
        o = self._objet(self.sel) if self.sel else None
        if o is None:
            return
        if hasattr(self.app, "avant_modif"):
            self.app.avant_modif()
        f(o)
        if hasattr(self.app, "modifie"):
            self.app.modifie("fin")
        self.demander()

    def tourner(self, deg):
        k = self.sel[0] if self.sel else None

        def f(o):
            if k == "a":
                r = (o.get("ry", 0) + round(deg * 65536 / 360)) & 0xFFFF
                o["ry"] = r - 0x10000 if r >= 0x8000 else r
            else:
                o["ry"] = round(((o.get("ry", 0) + deg + 180) % 360) - 180)

        self._modif_sel(f)

    # ================================================================ miniatures (rendu hors écran)
    def demander_miniature(self, mail, taille, rappel):
        """met en file un rendu : rappel(image PIL RGB) sera appelé quand c'est fait"""
        self._miniatures.append((mail, taille, rappel))
        self.demander()

    def _vider_miniatures(self):
        if not self._miniatures:
            return
        try:
            self._miniatures_tout()
        except Exception:
            import traceback
            traceback.print_exc()
            self._miniatures = []
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, 0)

    def _miniatures_tout(self):
        from time import time
        debut = time()
        fait = 0
        while self._miniatures and (time() - debut < 0.05 or not fait):
            mail, taille, rappel = self._miniatures.pop(0)
            im = self.rendre_miniature(mail, taille)
            fait += 1
            self.after(1, lambda im=im, r=rappel: r(im))
        if self._miniatures:
            self.demander()

    def rendre_miniature(self, mail, taille=96):
        fbo = GL.glGenFramebuffers(1)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, fbo)
        tex = GL.glGenTextures(1)
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, taille, taille, 0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, None)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
        GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT0, GL.GL_TEXTURE_2D, tex, 0)
        rb = GL.glGenRenderbuffers(1)
        GL.glBindRenderbuffer(GL.GL_RENDERBUFFER, rb)
        GL.glRenderbufferStorage(GL.GL_RENDERBUFFER, GL.GL_DEPTH_COMPONENT24, taille, taille)
        GL.glFramebufferRenderbuffer(GL.GL_FRAMEBUFFER, GL.GL_DEPTH_ATTACHMENT, GL.GL_RENDERBUFFER, rb)
        try:
            GL.glViewport(0, 0, taille, taille)
            GL.glClearColor(0.78, 0.84, 0.9, 1)
            GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
            mn, mx = np.asarray(mail["mn"], float), np.asarray(mail["mx"], float)
            c = (mn + mx) / 2
            r = float(np.linalg.norm(mx - mn)) / 2 or 1.0
            d = np.array([0.55, 0.45, 0.8])
            d /= np.linalg.norm(d)
            P = perspective(40, 1.0, r * 0.1, r * 10)
            V = regarder(c + d * r * 2.7, c)
            GL.glMatrixMode(GL.GL_PROJECTION)
            GL.glLoadMatrixf(vers_gl(P))
            GL.glMatrixMode(GL.GL_MODELVIEW)
            GL.glLoadMatrixf(vers_gl(V))
            GL.glEnable(GL.GL_DEPTH_TEST)
            GL.glEnable(GL.GL_ALPHA_TEST)
            GL.glColor4f(1, 1, 1, 1)
            lots = maillage_gl(mail, self._tex_gl)
            dessiner_lots(lots)
            for vbo, _, _ in lots:
                GL.glDeleteBuffers(1, [vbo])
            GL.glPixelStorei(GL.GL_PACK_ALIGNMENT, 1)
            data = GL.glReadPixels(0, 0, taille, taille, GL.GL_RGB, GL.GL_UNSIGNED_BYTE)
            im = Image.frombytes("RGB", (taille, taille), data if isinstance(data, bytes) else bytes(data))
            return im.transpose(Image.FLIP_TOP_BOTTOM)
        finally:
            GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, 0)
            GL.glDeleteRenderbuffers(1, [rb])
            GL.glDeleteTextures([tex])
            GL.glDeleteFramebuffers(1, [fbo])
