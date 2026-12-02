"""Onglet « 🔎 Tout le jeu » : explorer toutes les ressources du jeu (~37 000)."""
import io
import shutil
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image

from . import sons, textes, textures
from . import noms
from .archive import Entete

MAX_RESULTATS = 3000
FAUX = "~~vide~~"


def creer(app, notebook):
    return Explorateur(app, notebook)


class Explorateur:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.types = {}          # nom -> type (rempli en tâche de fond)
        self.remplaces = set()   # ressources que le mod remplace
        self.dossiers_remplaces = set()
        self.enfants = {}        # dossier -> (sous-dossiers triés, fichiers triés)
        self.noeuds = {}         # iid -> chemin complet
        self.courant = None
        self.lecture = None
        self._gen = 0
        self._file = []      # résultats des threads, lus par le fil principal
        self._job = None
        app.after(300, self._surveiller)
        self._construire(notebook)

    # ------------------------------------------------------------ interface
    def _construire(self, notebook):
        f = ttk.Frame(notebook, padding=6)
        notebook.add(f, text="  🔎 Tout le jeu  ")
        self.cadre = f
        gauche = ttk.Frame(f)
        gauche.pack(side="left", fill="both", expand=True)
        haut = ttk.Frame(gauche)
        haut.pack(fill="x")
        ttk.Label(haut, text="Chercher :").pack(side="left")
        self.var_q = tk.StringVar()
        e = ttk.Entry(haut, textvariable=self.var_q, width=34)
        e.pack(side="left", padx=4)
        e.bind("<KeyRelease>", lambda _e: self._planifier())
        ttk.Label(haut, text="Type :").pack(side="left", padx=(8, 0))
        self.var_type = tk.StringVar(value="(tous)")
        self.combo = ttk.Combobox(haut, textvariable=self.var_type, values=["(tous)"], width=16, state="readonly")
        self.combo.pack(side="left", padx=4)
        self.combo.bind("<<ComboboxSelected>>", lambda _e: self.rechercher())
        self.var_mod = tk.BooleanVar()
        ttk.Checkbutton(haut, text="★ seulement ceux de mon mod", variable=self.var_mod,
                        command=self.rechercher).pack(side="left", padx=6)
        self.lbl_nb = ttk.Label(gauche, text="", foreground="#555")
        self.lbl_nb.pack(anchor="w", pady=2)

        zone = ttk.Frame(gauche)
        zone.pack(fill="both", expand=True)
        self.arbre = ttk.Treeview(zone, columns=("type",), selectmode="browse")
        self.arbre.heading("#0", text="Chemin")
        self.arbre.heading("type", text="Type")
        self.arbre.column("#0", width=420, stretch=True)
        self.arbre.column("type", width=110, stretch=False)
        sb = ttk.Scrollbar(zone, orient="vertical", command=self.arbre.yview)
        self.arbre.configure(yscrollcommand=sb.set)
        self.arbre.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.arbre.bind("<<TreeviewOpen>>", self._ouvrir_noeud)
        self.arbre.bind("<<TreeviewSelect>>", lambda _e: self._choisir())

        droite = ttk.Frame(f, padding=(10, 0, 0, 0), width=420)
        droite.pack(side="left", fill="y")
        droite.pack_propagate(False)
        self.lbl_nom = ttk.Label(droite, text="Choisis une ressource à gauche.", wraplength=400,
                                 font=("TkDefaultFont", 10, "bold"))
        self.lbl_nom.pack(anchor="w")
        self.lbl_info = ttk.Label(droite, text="", wraplength=400, justify="left")
        self.lbl_info.pack(anchor="w", pady=4)
        self.zone_apercu = ttk.Frame(droite)
        self.zone_apercu.pack(fill="both", expand=True)
        self.lbl_img = ttk.Label(self.zone_apercu)
        self.lbl_img.pack(anchor="w")
        self.texte = tk.Text(self.zone_apercu, height=14, width=50, wrap="none", font=("TkFixedFont", 8))
        self.barre = ttk.Frame(droite)
        self.barre.pack(fill="x", pady=4)
        self.b_special = ttk.Button(self.barre, text="", command=lambda: None)
        bas = ttk.Frame(droite)
        bas.pack(fill="x", side="bottom")
        for txt, cmd in (("Exporter…", self.exporter), ("Copier le chemin", self.copier),
                         ("Remplacer par un fichier brut…", self.remplacer)):
            ttk.Button(bas, text=txt, command=cmd).pack(fill="x", pady=1)

    # ------------------------------------------------------------ chargement
    def charger(self, projet):
        self.projet = projet
        self._gen += 1
        gen = self._gen
        A = projet.archive
        self.types, self.remplaces, self.dossiers_remplaces = {}, set(), set()
        self.combo.config(values=["(tous)"])
        self.var_type.set("(tous)")
        self.noms = A.noms()
        self.enfants = {"": (set(), [])}
        for n in self.noms:
            parts = n.split("/")
            for i in range(len(parts) - 1):
                pere, d = "/".join(parts[:i]), "/".join(parts[:i + 1])
                self.enfants.setdefault(pere, (set(), []))[0].add(d)
                self.enfants.setdefault(d, (set(), []))
            self.enfants["/".join(parts[:-1])][1].append(n)
        self.enfants = {d: (sorted(s), fi) for d, (s, fi) in self.enfants.items()}
        self.rechercher()
        self.lbl_nb.config(text=f"{len(self.noms)} ressources — lecture des types en cours…")
        threading.Thread(target=self._thread_types, args=(A, gen), daemon=True).start()
        threading.Thread(target=self._thread_mod, args=(projet, gen), daemon=True).start()

    def _thread_types(self, A, gen):
        types = {}
        for n, z in list(A._index.items()):
            if gen != self._gen:
                return
            try:
                with z.open(n) as fh:
                    e = Entete.lire(fh.read(64))
                types[n] = e.nom_type if e else "?"
            except Exception:
                types[n] = "?"
        self._file.append(("types", types, gen))

    def _surveiller(self):
        while self._file:
            quoi, val, gen = self._file.pop(0)
            (self._types_prets if quoi == "types" else self._mod_pret)(val, gen)
        self.app.after(300, self._surveiller)

    def _types_prets(self, types, gen):
        if gen != self._gen:
            return
        self.types = types
        self.combo.config(values=["(tous)"] + sorted(set(types.values())))
        self.rechercher()

    def _thread_mod(self, projet, gen):
        try:
            res, _ = projet.ressources()
            noms = set(res)
        except Exception:
            noms = set()
            for sous in ("textures", "brut"):
                d = projet.dossier / sous
                for p in d.rglob("*"):
                    if p.is_file():
                        rel = p.relative_to(d).as_posix()
                        if sous == "textures":
                            rel = rel.rsplit(".", 2)[0]
                        noms.add(rel)
        self._file.append(("mod", noms, gen))

    def _mod_pret(self, noms, gen):
        if gen != self._gen:
            return
        self.remplaces = noms
        self.dossiers_remplaces = set()
        for n in noms:
            parts = n.split("/")
            for i in range(1, len(parts)):
                self.dossiers_remplaces.add("/".join(parts[:i]))
        self.rechercher()

    # ------------------------------------------------------------ arbre / recherche
    def _planifier(self):
        if self._job:
            self.app.after_cancel(self._job)
        self._job = self.app.after(250, self.rechercher)

    def _etoile(self, nom, dossier=False):
        return ("★ " if nom in (self.dossiers_remplaces if dossier else self.remplaces) else "")

    def rechercher(self):
        self._job = None
        if not self.projet:
            return
        self.arbre.delete(*self.arbre.get_children())
        self.noeuds = {}
        q = self.var_q.get().lower().split()
        typ = self.var_type.get()
        if not q and typ == "(tous)" and not self.var_mod.get():
            self._remplir("")
            self.lbl_nb.config(text=f"{len(self.noms)} ressources" + ("" if self.types else " — lecture des types en cours…"))
            return
        res = []
        for n in self.noms:
            if q and not noms.correspond_souple(n, q):
                continue
            if typ != "(tous)" and self.types.get(n) != typ:
                continue
            if self.var_mod.get() and n not in self.remplaces:
                continue
            res.append(n)
        for n in res[:MAX_RESULTATS]:
            self._ajouter_fichier("", n, noms.nom_ressource_complet(n))
        plus = f" (les {MAX_RESULTATS} premiers sont affichés — précise ta recherche)" if len(res) > MAX_RESULTATS else ""
        att = "" if self.types or typ == "(tous)" else " — types pas encore lus, patiente"
        self.lbl_nb.config(text=f"{len(res)} résultat(s){plus}{att}")

    def _ajouter_fichier(self, parent, nom, texte):
        iid = self.arbre.insert(parent, "end", text=self._etoile(nom) + texte, values=(self.types.get(nom, ""),))
        self.noeuds[iid] = nom
        return iid

    def _remplir(self, dossier, parent=""):
        sous, fichiers = self.enfants.get(dossier, ([], []))
        for d in sous:
            joli = noms.nom_dossier(d)
            iid = self.arbre.insert(parent, "end", text=self._etoile(d, True) + "📁 " + d.split("/")[-1] + (f"  —  {joli}" if joli else ""),
                                    values=("",))
            self.noeuds[iid] = d + "/"
            self.arbre.insert(iid, "end", text=FAUX)
        for n in fichiers:
            self._ajouter_fichier(parent, n, noms.nom_sans_objet(n) if noms.a_un_nom(n) else n.split("/")[-1])

    def _ouvrir_noeud(self, _e):
        iid = self.arbre.focus()
        kids = self.arbre.get_children(iid)
        if len(kids) == 1 and self.arbre.item(kids[0], "text") == FAUX:
            self.arbre.delete(kids[0])
            self._remplir(self.noeuds[iid].rstrip("/"), iid)

    # ------------------------------------------------------------ aperçu
    def _vider_apercu(self):
        self.lbl_img.config(image="", text="")
        self.texte.pack_forget()
        for w in self.barre.winfo_children():
            w.destroy()

    def _bouton(self, txt, cmd):
        ttk.Button(self.barre, text=txt, command=cmd).pack(side="left", padx=2)

    def _choisir(self):
        sel = self.arbre.selection()
        if not sel or not self.projet:
            return
        nom = self.noeuds.get(sel[0])
        self._vider_apercu()
        if not nom or nom.endswith("/"):
            self.courant = None
            self.lbl_nom.config(text=nom or "")
            self.lbl_info.config(text="Dossier : ouvre-le avec la flèche pour voir son contenu.")
            return
        self.courant = nom
        A = self.projet.archive
        try:
            data = A.lire(nom)
        except Exception as e:
            self.lbl_info.config(text=f"Lecture impossible : {e}")
            return
        ent = Entete.lire(data[:64])
        typ = ent.nom_type if ent else "?"
        etoile = "\n★ Ton mod remplace cette ressource." if nom in self.remplaces else ""
        info = f"Type : {typ} — {len(data)} octets{etoile}"
        self.lbl_nom.config(text=nom)
        try:
            info += self._apercu(nom, typ, data, ent)
        except Exception as e:
            info += f"\n(Aperçu impossible : {e})"
            self._hex(data)
        self.lbl_info.config(text=info)

    def _hex(self, data, debut=0):
        lignes = []
        part = data[debut:debut + 256]
        for i in range(0, len(part), 16):
            b = part[i:i + 16]
            lignes.append(f"{debut + i:04X}  " + " ".join(f"{x:02X}" for x in b).ljust(47) + "  "
                          + "".join(chr(x) if 32 <= x < 127 else "." for x in b))
        self._texte("\n".join(lignes))

    def _texte(self, s):
        self.texte.config(state="normal")
        self.texte.delete("1.0", "end")
        self.texte.insert("1.0", s)
        self.texte.config(state="disabled")
        self.texte.pack(fill="both", expand=True)

    def _apercu(self, nom, typ, data, ent):
        if typ == "Texture":
            fmt, w, h, im = self.app._decoder(nom)
            self.lbl_img.config(image=self.app._vignette(im))
            self._bouton("✏️ Modifier dans l'onglet Textures", lambda: self.vers_textures(nom))
            return f"\nFormat {fmt} — {w}×{h} pixels"
        if typ in ("DisplayList", "Skeleton"):
            self._bouton("🧊 Ouvrir en 3D", lambda: self.app.ouvrir_blender(nom))
            self._hex(data, 64)
            return "\nUn modèle 3D : clique pour l'ouvrir dans Blender."
        if typ == "AudioSample":
            self._bouton("▶ Écouter", lambda: self.ecouter(nom))
            self._hex(data, 64)
            return ""
        if typ == "Text":
            msgs = textes.lire_ressource(data)
            self._bouton("💬 Aller à l'onglet Textes", lambda: self.vers_onglet("Textes"))
            self._texte("\n\n".join(f"[{m[0]:04X}] {textes.decoder_message(m[3])[:300]}" for m in msgs[:8]))
            return f"\n{len(msgs)} messages (les 8 premiers ci-dessous)."
        if typ == "Background":
            i = data.find(b"\xff\xd8", 64)
            im = Image.open(io.BytesIO(data[i:]))
            im.load()
            im.thumbnail((400, 300))
            from PIL import ImageTk
            ph = ImageTk.PhotoImage(im)
            self.app._images.append(ph)
            self.lbl_img.config(image=ph)
            return f"\nImage de fond (JPEG)."
        self._hex(data)
        return (f"\nEn-tête : version {ent.version}, identifiant {ent.ident:#x}"
                f"{', ressource personnalisée' if ent.personnalise else ''}\nAperçu des 256 premiers octets :") if ent else \
            "\nEn-tête non reconnu. Aperçu des 256 premiers octets :"

    # ------------------------------------------------------------ actions
    def vers_onglet(self, mot):
        nb = self.app.onglets
        for t in nb.tabs():
            if mot in nb.tab(t, "text"):
                nb.select(t)
                return True
        return False

    def vers_textures(self, nom):
        a = self.app
        a.var_tex.set(nom)
        if hasattr(a, "var_modifiees"):
            a.var_modifiees.set(False)
        a.filtrer_textures()
        if nom in a._tex_affichees:
            a.liste_tex.selection_clear(0, "end")
            a.liste_tex.selection_set(a._tex_affichees.index(nom))
            a.voir_texture()
        self.vers_onglet("Textures")

    def ecouter(self, nom):
        try:
            f = Path(tempfile.gettempdir()) / "sohmod_explorateur.wav"
            sons.exporter_wav(self.projet.archive, nom, f)
            self.lecture = sons.jouer(f)
            self.app.dire("Lecture du son…")
        except Exception as e:
            messagebox.showinfo("Écouter", f"Impossible de jouer ce son : {e}")

    def exporter(self):
        nom = self.courant
        if not nom:
            return
        A = self.projet.archive
        typ = self.types.get(nom) or A.entete(nom).nom_type
        court = nom.split("/")[-1]
        try:
            if typ == "Texture":
                f = filedialog.asksaveasfilename(initialfile=court + ".png", defaultextension=".png")
                if f:
                    textures.sauver_png(self.app._decoder(nom)[3], f)
            elif typ == "AudioSample":
                f = filedialog.asksaveasfilename(initialfile=court + ".wav", defaultextension=".wav")
                if f:
                    sons.exporter_wav(A, nom, f)
            else:
                f = filedialog.asksaveasfilename(initialfile=court)
                if f:
                    Path(f).write_bytes(A.lire(nom))
        except Exception as e:
            messagebox.showerror("Exporter", f"Échec : {e}")
            return
        if f:
            self.app.dire(f"Exporté : {f}")

    def copier(self):
        if self.courant:
            self.app.clipboard_clear()
            self.app.clipboard_append(self.courant)
            self.app.dire("Chemin copié.")

    def remplacer(self):
        nom = self.courant
        if not nom:
            return
        if not messagebox.askyesno(
                "Mode avancé",
                "Tu vas remplacer cette ressource par un fichier brut (octets du jeu, en-tête de 64 octets compris).\n\n"
                "Si le fichier n'est pas au bon format, le jeu peut planter.\n\nContinuer ?"):
            return
        f = filedialog.askopenfilename(title="Fichier brut à mettre à la place")
        if not f:
            return
        dest = self.projet.dossier / "brut" / nom
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, dest)
        self.remplaces.add(nom)
        self.app.dire(f"Copié vers {dest} — il sera pris en compte au prochain « Empaqueter ».")
