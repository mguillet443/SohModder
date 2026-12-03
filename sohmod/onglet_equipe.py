"""Onglet « 👥 Équipe » : travailler à plusieurs sur un mod sans terminal (git en français + tâches kanban)."""
import queue
import threading
import tkinter as tk
import webbrowser
from tkinter import ttk

from . import equipe

INTERVALLE_FETCH = 120_000   # ms : vérification des nouveautés en tâche de fond


def creer(app, notebook):
    return OngletEquipe(app, notebook)


class OngletEquipe:
    def __init__(self, app, notebook):
        self.app = app
        self.projet = None
        self.etat = None
        self.alertes = []
        self.occupe = False
        self.q = queue.Queue()
        self.taches = []
        self.sel_tache = None
        self.cartes = {}        # id tâche -> widget carte
        self.colonnes = {}      # statut -> frame
        self.drag = None
        self.commits = []

        self.f = ttk.Frame(notebook, padding=8)
        notebook.add(self.f, text="  👥 Équipe  ")
        haut = ttk.Frame(self.f)
        haut.pack(fill="x")
        self.lbl_etat = ttk.Label(haut, text="Ouvre un projet.", font=("", 12, "bold"))
        self.lbl_etat.pack(side="left")
        self.btn_actu = ttk.Button(haut, text="🔄 Actualiser", command=self.actualiser)
        self.btn_actu.pack(side="right")
        self.btn_envoyer = ttk.Button(haut, text="⬆️ Envoyer", command=self.envoyer)
        self.btn_envoyer.pack(side="right", padx=4)
        self.btn_recup = ttk.Button(haut, text="⬇️ Récupérer", command=self.recuperer)
        self.btn_recup.pack(side="right", padx=4)
        self.lbl_alerte = ttk.Label(self.f, text="", foreground="#b45309", wraplength=900, justify="left")
        self.lbl_alerte.pack(fill="x", pady=(2, 0))
        self.lbl_info = ttk.Label(self.f, text="", foreground="#666", wraplength=900, justify="left")
        self.lbl_info.pack(fill="x")

        self.nb = ttk.Notebook(self.f)
        self.nb.pack(fill="both", expand=True, pady=(6, 0))
        self._onglet_changements()
        self._onglet_taches()
        self._onglet_historique()
        self.nb.bind("<<NotebookTabChanged>>", lambda _e: self._maj_onglet())
        self.f.after(200, self._boucle)
        self.f.after(INTERVALLE_FETCH, self._fetch_periodique)

    # ================================================================ tâches de fond
    def _fond(self, travail, fin, texte=None):
        """Lance travail() dans un thread ; fin(resultat, erreur) est appelé dans Tk. Un seul travail à la fois."""
        if self.occupe:
            return False
        self.occupe = True
        self._boutons("disabled")
        if texte:
            self.lbl_info.config(text="⏳ " + texte)

        def run():
            try:
                self.q.put((fin, travail(), None))
            except Exception as e:  # noqa
                self.q.put((fin, None, e))
        threading.Thread(target=run, daemon=True).start()
        return True

    def _boucle(self):
        try:
            while True:
                fin, res, err = self.q.get_nowait()
                self.occupe = False
                self._boutons("normal")
                self.lbl_info.config(text="")
                fin(res, err)
        except queue.Empty:
            pass
        try:
            self.f.after(200, self._boucle)
        except tk.TclError:
            pass

    def _boutons(self, etat):
        for b in (self.btn_actu, self.btn_envoyer, self.btn_recup):
            b.config(state=etat)

    def _fetch_periodique(self):
        try:
            if self.projet and not self.occupe and self.etat and self.etat["depot"] and self.etat["adresse"]:
                d = self.projet.dossier

                def tr():
                    ok = equipe.fetch(d)
                    return equipe.etat(d), (equipe.alertes(d) if ok else []), ok
                self._lancer_silencieux(tr)
            self.f.after(INTERVALLE_FETCH, self._fetch_periodique)
        except tk.TclError:
            pass

    def _lancer_silencieux(self, travail):
        """Fetch de fond : ne bloque ni ne grise rien ; si une action de l'utilisateur démarre, elle passe devant."""
        def run():
            try:
                res = travail()
            except Exception:
                return
            self.q.put((lambda r, e: self._appliquer_etat(*r) if not self.occupe else None, res, None))
        threading.Thread(target=run, daemon=True).start()

    # ================================================================ chargement / état
    def charger(self, projet):
        self.projet = projet
        self.actualiser(fetch=True)
        self._maj_taches()

    def actualiser(self, fetch=False):
        if not self.projet:
            return
        d = self.projet.dossier

        def tr():
            ok = equipe.fetch(d) if fetch else False
            e = equipe.etat(d)
            return e, (equipe.alertes(d) if e["depot"] else []), ok
        self._fond(tr, lambda r, err: self._erreur(err) if err else self._appliquer_etat(*r),
                   "Vérification…" if fetch else None)

    def _appliquer_etat(self, e, alertes, _ok=True):
        self.etat, self.alertes = e, alertes
        self.lbl_etat.config(text=equipe.resume(e) if e["depot"] else "Ce mod n'est pas encore partagé.")
        self.lbl_alerte.config(text="" if not alertes else "⚠️ " + " · ".join(
            f"{a} modifie aussi « {equipe.nom_lisible(f)} »" for f, a in alertes[:4]) +
            ("…" if len(alertes) > 4 else "") + " — pense à « Récupérer » : on te laissera choisir.")
        depot = e["depot"]
        self.btn_envoyer.config(state="normal" if depot else "disabled")
        self.btn_recup.config(state="normal" if depot else "disabled")
        self.cadre_partage.pack_forget()
        self.cadre_depot.pack_forget()
        (self.cadre_depot if depot else self.cadre_partage).pack(fill="both", expand=True)
        if depot:
            self._remplir_fichiers()
        elif not self.var_nom.get() and self.projet:
            self.var_nom.set(equipe.identite(self.projet.dossier)[0])
            self.var_mail.set(equipe.identite(self.projet.dossier)[1])
        self._maj_onglet()

    def _erreur(self, err):
        if isinstance(err, equipe.ErreurEquipe):
            if err.code == "identite":
                return self._demander_identite(lambda: self.app.notifier("Identité réglée : recommence.", "ok"))
            self.app.notifier(str(err), "erreur")
            self._fenetre_aide(str(err), err.aide) if err.aide else None
        else:
            self.app.notifier(f"Erreur : {err}", "erreur")

    def _maj_onglet(self):
        try:
            cur = self.nb.tab(self.nb.select(), "text")
        except tk.TclError:
            return
        if "Historique" in cur:
            self._maj_historique()
        elif "Tâches" in cur:
            self._maj_taches()

    # ================================================================ onglet Mes changements
    def _onglet_changements(self):
        f = ttk.Frame(self.nb, padding=6)
        self.nb.add(f, text="  📦 Mes changements  ")
        # --- pas encore partagé
        self.cadre_partage = c = ttk.Frame(f)
        ttk.Label(c, text="Partager ce mod avec ton équipe", font=("", 11, "bold")).pack(anchor="w")
        ttk.Label(c, wraplength=800, justify="left", text=(
            "1) Crée un dépôt vide sur github.com (bouton « New », sans rien cocher), puis colle son adresse ici.\n"
            "2) SohModder prépare ton mod et fait le premier envoi. Tes réglages de PC (dossier de SoH) ne sont jamais partagés.\n"
            "Ton ami qui veut te rejoindre : il crée un projet vide, puis colle ton adresse dans « Rejoindre un mod »."
        )).pack(anchor="w", pady=4)
        g = ttk.Frame(c)
        g.pack(anchor="w", pady=4)
        self.var_url, self.var_nom, self.var_mail = tk.StringVar(), tk.StringVar(), tk.StringVar()
        for i, (t, v) in enumerate((("Adresse du dépôt GitHub :", self.var_url), ("Ton nom ou pseudo :", self.var_nom),
                                    ("Ton e-mail :", self.var_mail))):
            ttk.Label(g, text=t).grid(row=i, column=0, sticky="e", padx=4, pady=2)
            ttk.Entry(g, textvariable=v, width=60).grid(row=i, column=1, pady=2)
        b = ttk.Frame(c)
        b.pack(anchor="w", pady=6)
        ttk.Button(b, text="🚀 Partager ce mod", command=self.partager).pack(side="left", padx=4)
        ttk.Button(b, text="🤝 Rejoindre un mod (récupérer celui d'un ami)", command=self.rejoindre).pack(side="left", padx=4)
        # --- dépôt
        self.cadre_depot = c = ttk.Frame(f)
        ttk.Label(c, text="Fichiers modifiés (pas encore envoyés) :").pack(anchor="w")
        cad = ttk.Frame(c)
        cad.pack(fill="both", expand=True)
        self.arbre = ttk.Treeview(cad, columns=("etat", "fichier", "alerte"), show="tree headings", selectmode="browse")
        self.arbre.heading("#0", text="Quoi")
        self.arbre.heading("etat", text="État")
        self.arbre.heading("fichier", text="Fichier")
        self.arbre.heading("alerte", text="Attention")
        self.arbre.column("#0", width=320)
        self.arbre.column("etat", width=120)
        self.arbre.column("fichier", width=330)
        self.arbre.column("alerte", width=240)
        self.arbre.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(cad, command=self.arbre.yview)
        sb.pack(side="left", fill="y")
        self.arbre.config(yscrollcommand=sb.set)
        self.arbre.tag_configure("alerte", foreground="#b45309")
        self.arbre.tag_configure("conflit", foreground="#b91c1c")
        self.lbl_adresse = ttk.Label(c, foreground="#666")
        self.lbl_adresse.pack(anchor="w", pady=(4, 0))
        b = ttk.Frame(c)
        b.pack(anchor="w", pady=4)
        self.btn_conflits = ttk.Button(b, text="⚔️ Résoudre les conflits", command=self.ecran_conflits)
        self.btn_conflits.pack(side="left", padx=4)
        ttk.Button(b, text="🔗 Changer l'adresse du dépôt", command=self.changer_adresse).pack(side="left", padx=4)
        ttk.Button(b, text="🪪 Mon identité", command=lambda: self._demander_identite(self.actualiser)).pack(side="left", padx=4)

    def _remplir_fichiers(self):
        e = self.etat
        self.arbre.delete(*self.arbre.get_children())
        al = dict(self.alertes)
        vus = set()
        for code, ch in e["fichiers"]:
            vus.add(ch)
            tags = ("conflit",) if code == "U" else (("alerte",) if ch in al else ())
            self.arbre.insert("", "end", text=equipe.nom_lisible(ch), tags=tags,
                              values=(equipe.ETATS.get(code, code), ch,
                                      f"{al[ch]} modifie aussi ce fichier" if ch in al else ""))
        for ch in e["fichiers_envoi"]:
            if ch not in vus:
                self.arbre.insert("", "end", text=equipe.nom_lisible(ch), values=("prêt à envoyer", ch, ""),
                                  tags=("alerte",) if ch in al else ())
        self.lbl_adresse.config(text="Dépôt : " + (e["adresse"] or "(aucune adresse : « Changer l'adresse du dépôt »)") +
                                f"   ·   branche « {e['branche']} »   ·   toi : {e['identite'][0] or '?'}")
        if e["conflits"] or e["rebase"]:
            self.btn_conflits.state(["!disabled"])
        else:
            self.btn_conflits.state(["disabled"])

    # ================================================================ actions git
    def _demander_identite(self, apres):
        d = self.projet.dossier
        n, m = equipe.identite(d)
        w = tk.Toplevel(self.f)
        w.title("Qui es-tu ?")
        w.transient(self.f.winfo_toplevel())
        ttk.Label(w, padding=8, wraplength=380, text="Git signe chaque envoi avec ton nom : ainsi l'équipe voit qui a fait quoi. "
                  "Ce réglage reste dans ce mod seulement.").pack()
        vn, vm = tk.StringVar(value=n), tk.StringVar(value=m)
        for t, v in (("Nom ou pseudo :", vn), ("E-mail :", vm)):
            r = ttk.Frame(w, padding=4)
            r.pack(fill="x")
            ttk.Label(r, text=t, width=16).pack(side="left")
            ttk.Entry(r, textvariable=v, width=34).pack(side="left")
        msg = ttk.Label(w, foreground="#b91c1c")
        msg.pack()

        def ok():
            try:
                equipe.regler_identite(d, vn.get(), vm.get())
            except equipe.ErreurEquipe as e:
                msg.config(text=str(e))
                return
            w.destroy()
            apres()
        ttk.Button(w, text="✅ Enregistrer", command=ok).pack(pady=8)
        w.grab_set()
        return w

    def partager(self):
        d = self.projet.dossier
        url, nom, mail = self.var_url.get(), self.var_nom.get(), self.var_mail.get()

        def fin(r, err):
            if err:
                return self._erreur(err)
            self.app.notifier(r, "ok")
            self.actualiser()
        n0, m0 = equipe.identite(d)
        if not (nom.strip() or n0) or not (mail.strip() or m0):
            return self.app.notifier("Indique ton nom et ton e-mail.", "erreur")
        self._fond(lambda: equipe.partager(d, url, nom, mail), fin, "Préparation du partage…")

    def rejoindre(self):
        d = self.projet.dossier
        url = self.var_url.get()

        def fin(r, err):
            if err:
                return self._erreur(err)
            self.app.notifier(r, "ok")
            try:
                self.app.dire("Mod récupéré : rouvre le projet pour tout recharger.")
            except Exception:
                pass
            self.actualiser()
        self._fond(lambda: equipe.rejoindre(d, url), fin, "Récupération du mod…")

    def changer_adresse(self):
        d = self.projet.dossier
        w = tk.Toplevel(self.f)
        w.title("Adresse du dépôt GitHub")
        w.transient(self.f.winfo_toplevel())
        v = tk.StringVar(value=equipe.adresse(d))
        ttk.Label(w, padding=8, text="Adresse du dépôt (https://github.com/... ou git@github.com:...) :").pack()
        ttk.Entry(w, textvariable=v, width=60).pack(padx=8)

        def ok():
            try:
                equipe.regler_adresse(d, v.get())
            except equipe.ErreurEquipe as e:
                return self.app.notifier(str(e), "erreur")
            w.destroy()
            self.actualiser(fetch=True)
        ttk.Button(w, text="✅ Enregistrer", command=ok).pack(pady=8)
        w.grab_set()

    def recuperer(self):
        d = self.projet.dossier
        if self.alertes:
            self.lbl_info.config(text="Attention : " + ", ".join(equipe.nom_lisible(f) for f, _ in self.alertes[:3]) +
                                 " a changé des deux côtés ; on te demandera quoi garder.")

        def fin(r, err):
            if err:
                self._erreur(err)
            elif r[0] == "conflits":
                self.app.notifier("Des fichiers sont modifiés des deux côtés : choisis quoi garder.", "info")
                self.actualiser()
                self.f.after(300, self.ecran_conflits)
                return
            else:
                self.app.notifier(r[1], "ok")
            self._maj_taches()
            self.actualiser()
        self._fond(lambda: equipe.recuperer(d), fin, "Récupération des nouveautés…")

    def envoyer(self):
        d = self.projet.dossier
        e = self.etat or equipe.etat(d)
        if e["conflits"] or e["rebase"]:
            return self.ecran_conflits()
        if not equipe.nb_changements(e):
            return self.app.notifier("Rien à envoyer : tout est déjà à jour.", "info")
        n, m = e["identite"]
        if not n or not m:
            return self._demander_identite(self.envoyer)
        w = tk.Toplevel(self.f)
        w.title("Envoyer mes changements")
        w.transient(self.f.winfo_toplevel())
        ttk.Label(w, padding=8, wraplength=480, text="Décris en quelques mots ce que tu as fait (proposé automatiquement) :").pack(anchor="w")
        v = tk.StringVar(value=equipe.message_propose(e["fichiers"]))
        en = ttk.Entry(w, textvariable=v, width=70)
        en.pack(padx=8)
        ttk.Label(w, padding=8, foreground="#666", text=f"{equipe.nb_changements(e)} fichier(s) seront envoyés.").pack(anchor="w")

        def ok():
            msg = v.get()
            w.destroy()

            def fin(r, err):
                if err:
                    return self._erreur(err)
                if r[0] == "conflits":
                    self.app.notifier("Quelqu'un a modifié les mêmes fichiers : choisis quoi garder.", "info")
                    self.actualiser()
                    self.f.after(300, self.ecran_conflits)
                    return
                self.app.notifier(r[1], "ok")
                self._maj_taches()
                self.actualiser()
            self._fond(lambda: equipe.envoyer(d, msg), fin, "Envoi en cours…")
        ttk.Button(w, text="⬆️ Envoyer", command=ok).pack(pady=8)
        en.focus_set()
        en.bind("<Return>", lambda _e: ok())
        w.grab_set()

    def _fenetre_aide(self, msg, lien):
        w = tk.Toplevel(self.f)
        w.title("Comment te faire reconnaître par GitHub")
        w.transient(self.f.winfo_toplevel())
        ttk.Label(w, text=msg, wraplength=520, justify="left", padding=10).pack()
        r = ttk.Frame(w, padding=6)
        r.pack()
        ttk.Button(r, text="📖 Ouvrir l'aide de GitHub", command=lambda: webbrowser.open(lien)).pack(side="left", padx=4)
        ttk.Button(r, text="Fermer", command=w.destroy).pack(side="left", padx=4)

    # ================================================================ écran des conflits
    def ecran_conflits(self):
        d = self.projet.dossier
        cs = equipe.conflits(d)
        if not cs:
            st, r = equipe.terminer(d)
            self.app.notifier(r if st == "ok" else "Il reste des conflits.", "ok" if st == "ok" else "info")
            self.actualiser()
            return None
        w = tk.Toplevel(self.f)
        self.fenetre_conflits = w
        w.title("Choisir quelle version garder")
        w.geometry("980x640")
        w.transient(self.f.winfo_toplevel())
        ttk.Label(w, padding=8, wraplength=940, justify="left", text=(
            "Toi et un autre moddeur avez modifié les mêmes fichiers. Choisis, pour chaque fichier, quelle version garder. "
            "Rien n'est perdu : pour les images et les fichiers 3D / sons, l'autre version est sauvegardée à côté "
            "dans un fichier « .copie ».")).pack(anchor="w")
        corps = ttk.Frame(w, padding=6)
        corps.pack(fill="both", expand=True)
        gauche = ttk.Frame(corps)
        gauche.pack(side="left", fill="y")
        lb = tk.Listbox(gauche, width=34, exportselection=False, activestyle="none")
        lb.pack(fill="y", expand=True)
        droite = ttk.Frame(corps, padding=(8, 0))
        droite.pack(side="left", fill="both", expand=True)
        etat = {"cs": cs, "choix": [], "segs": None}
        pied = ttk.Frame(w, padding=6)
        pied.pack(fill="x")
        ttk.Button(pied, text="✋ Annuler la récupération (tout redevient comme avant)",
                   command=lambda: self._abandon(w)).pack(side="left")

        def rafraichir_liste():
            etat["cs"] = equipe.conflits(d)
            lb.delete(0, "end")
            for c in etat["cs"]:
                lb.insert("end", c["nom"])
            for x in droite.winfo_children():
                x.destroy()
            if etat["cs"]:
                lb.selection_set(0)
                montrer()
            else:
                st, r = equipe.terminer(d)
                w.destroy()
                self.app.notifier(r, "ok" if st == "ok" else "info")
                self.actualiser()

        def montrer(_e=None):
            sel = lb.curselection()
            if not sel:
                return
            c = etat["cs"][sel[0]]
            for x in droite.winfo_children():
                x.destroy()
            ttk.Label(droite, text=c["nom"] + "  (" + c["chemin"] + ")", font=("", 10, "bold")).pack(anchor="w")
            if c["genre"] == "texte":
                self._conflit_texte(droite, c, etat, rafraichir_liste)
            else:
                self._conflit_binaire(droite, c, rafraichir_liste)
        lb.bind("<<ListboxSelect>>", montrer)
        rafraichir_liste()
        return w

    def _conflit_texte(self, parent, c, etat, apres):
        d = self.projet.dossier
        segs = equipe.lire_conflit_texte(d, c["chemin"])
        confs = [s for s in segs if s[0] == "conf"]
        ttk.Label(parent, foreground="#666", text=f"{len(confs)} passage(s) à trancher.").pack(anchor="w")
        zone = ttk.Frame(parent)
        zone.pack(fill="both", expand=True)
        cv = tk.Canvas(zone, highlightthickness=0)
        sb = ttk.Scrollbar(zone, command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        inner = ttk.Frame(cv)
        cv.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: cv.configure(scrollregion=cv.bbox("all")))
        vars_ = []
        for i, (_, sien, mien) in enumerate(confs, 1):
            lf = ttk.LabelFrame(inner, text=f"Passage {i}", padding=4)
            lf.pack(fill="x", pady=4, padx=2)
            cols = ttk.Frame(lf)
            cols.pack(fill="x")
            for t, txt, col in (("Ma version", mien, 0), ("Sa version", sien, 1)):
                b = ttk.Frame(cols)
                b.grid(row=0, column=col, sticky="nsew", padx=3)
                ttk.Label(b, text=t, font=("", 9, "bold")).pack(anchor="w")
                tx = tk.Text(b, width=44, height=min(8, max(2, txt.count("\n") + 1)), wrap="word")
                tx.insert("1.0", txt.rstrip("\n") or "(rien)")
                tx.config(state="disabled")
                tx.pack(fill="x")
                cols.columnconfigure(col, weight=1)
            v = tk.StringVar(value="")
            vars_.append(v)
            r = ttk.Frame(lf)
            r.pack(anchor="w", pady=2)
            for t, val in (("Garder le mien", "mien"), ("Prendre le sien", "sien"), ("Les deux", "deux")):
                ttk.Radiobutton(r, text=t, value=val, variable=v).pack(side="left", padx=6)
        etat["vars"] = vars_
        msg = ttk.Label(parent, foreground="#b91c1c")
        msg.pack(anchor="w")

        def valider():
            ch = [v.get() for v in vars_]
            if "" in ch:
                return msg.config(text="Choisis une version pour chaque passage.")
            try:
                equipe.resoudre_texte(d, c["chemin"], segs, ch)
            except equipe.ErreurEquipe as e:
                return msg.config(text=str(e))
            apres()
        ttk.Button(parent, text="✅ C'est réglé pour ce fichier", command=valider).pack(anchor="e", pady=4)

    def _conflit_binaire(self, parent, c, apres):
        d = self.projet.dossier
        ttk.Label(parent, wraplength=600, justify="left", padding=(0, 8), text=(
            "Ce fichier ne peut pas être fusionné (image, son, modèle 3D…). Il faut en garder une seule version. "
            "L'autre est sauvegardée à côté, dans « " + c["chemin"] + ".copie », pour que tu puisses la récupérer.")).pack(anchor="w")
        v = tk.StringVar(value="")
        for t, val in (("Garder ma version", "mien"), ("Prendre sa version", "sien")):
            ttk.Radiobutton(parent, text=t, value=val, variable=v).pack(anchor="w", padx=10)
        msg = ttk.Label(parent, foreground="#b91c1c")
        msg.pack(anchor="w")

        def valider():
            if not v.get():
                return msg.config(text="Choisis une version.")
            try:
                equipe.resoudre_binaire(d, c["chemin"], v.get())
            except equipe.ErreurEquipe as e:
                return msg.config(text=str(e))
            apres()
        ttk.Button(parent, text="✅ C'est réglé pour ce fichier", command=valider).pack(anchor="e", pady=8)

    def _abandon(self, w):
        try:
            self.app.notifier(equipe.abandonner(self.projet.dossier), "ok")
        except equipe.ErreurEquipe as e:
            self.app.notifier(str(e), "erreur")
        w.destroy()
        self.actualiser()
        self._maj_taches()

    # ================================================================ tâches (kanban)
    def _onglet_taches(self):
        f = ttk.Frame(self.nb, padding=6)
        self.nb.add(f, text="  📋 Tâches  ")
        b = ttk.Frame(f)
        b.pack(fill="x")
        for t, cmd in (("➕ Nouvelle tâche", self.nouvelle_tache), ("✋ Je prends", self.je_prends),
                       ("✏️ Modifier", self.modifier_tache), ("🗑️ Supprimer", self.supprimer_tache)):
            ttk.Button(b, text=t, command=cmd).pack(side="left", padx=3)
        ttk.Label(b, foreground="#666", text="   Glisse une carte d'une colonne à l'autre. Les tâches arrivent chez les autres au « Récupérer ».").pack(side="left")
        self.kanban = ttk.Frame(f)
        self.kanban.pack(fill="both", expand=True, pady=6)
        for i, st in enumerate(equipe.STATUTS):
            col = ttk.LabelFrame(self.kanban, text=f" {st.capitalize()} ", padding=4)
            col.grid(row=0, column=i, sticky="nsew", padx=4)
            self.kanban.columnconfigure(i, weight=1, uniform="k")
            self.colonnes[st] = col
        self.kanban.rowconfigure(0, weight=1)

    def _maj_taches(self):
        if not self.projet:
            return
        try:
            self.taches = equipe.charger_taches(self.projet.dossier)
        except equipe.ErreurEquipe as e:
            self.app.notifier(str(e), "erreur")
            return
        for st, col in self.colonnes.items():
            for x in col.winfo_children():
                x.destroy()
        self.cartes = {}
        for t in self.taches:
            col = self.colonnes.get(t["statut"], self.colonnes["à faire"])
            cadre = tk.Frame(col, bd=1, relief="solid", bg="#fff7d6" if t["id"] != self.sel_tache else "#bfdbfe", padx=4, pady=3)
            cadre.pack(fill="x", pady=3)
            txt = t["titre"] + (f"\n👤 {t['qui']}" if t.get("qui") else "\n👤 personne")
            if t.get("lieu"):
                txt += f"\n📍 {t['lieu']}"
            if t.get("commentaire"):
                txt += f"\n💬 {t['commentaire'][:60]}"
            lab = tk.Label(cadre, text=txt, justify="left", anchor="w", wraplength=240, bg=cadre["bg"], fg="#222")
            lab.pack(fill="x")
            for wd in (cadre, lab):
                wd.bind("<ButtonPress-1>", lambda e, i=t["id"]: self._drag_debut(e, i))
                wd.bind("<B1-Motion>", self._drag_bouge)
                wd.bind("<ButtonRelease-1>", self._drag_fin)
                wd.bind("<Double-Button-1>", lambda e, i=t["id"]: (self._choisir(i), self.modifier_tache()))
            self.cartes[t["id"]] = cadre
        if not self.taches:
            ttk.Label(self.colonnes["à faire"], text="Aucune tâche : clique sur « Nouvelle tâche ».",
                      foreground="#666").pack()

    def _choisir(self, i):
        self.sel_tache = i
        for k, c in self.cartes.items():
            col = "#bfdbfe" if k == i else "#fff7d6"
            c.config(bg=col)
            for x in c.winfo_children():
                x.config(bg=col)

    def _drag_debut(self, e, i):
        self._choisir(i)
        self.drag = {"id": i, "x": e.x_root, "y": e.y_root, "bouge": False}

    def _drag_bouge(self, e):
        if not self.drag:
            return
        if abs(e.x_root - self.drag["x"]) + abs(e.y_root - self.drag["y"]) > 6:
            self.drag["bouge"] = True
            self.f.config(cursor="fleur")
            cible = self._colonne_sous(e.x_root)
            for st, col in self.colonnes.items():
                col.config(text=f" {st.capitalize()} " + (" ⬅ ici" if st == cible else ""))

    def _colonne_sous(self, x_root):
        for st, col in self.colonnes.items():
            if col.winfo_rootx() <= x_root < col.winfo_rootx() + col.winfo_width():
                return st
        return None

    def _drag_fin(self, e):
        d, self.drag = self.drag, None
        self.f.config(cursor="")
        for st, col in self.colonnes.items():
            col.config(text=f" {st.capitalize()} ")
        if d and d["bouge"]:
            st = self._colonne_sous(e.x_root)
            if st:
                self.deplacer(d["id"], st)

    def deplacer(self, i, statut):
        for t in self.taches:
            if t["id"] == i and t["statut"] != statut:
                t["statut"] = statut
                if statut == "en cours" and not t.get("qui"):
                    t["qui"] = equipe._qui_defaut(self.projet.dossier)
                t["modifie"] = int(__import__("time").time())
        self._sauver_taches()

    def _sauver_taches(self):
        equipe.sauver_taches(self.projet.dossier, self.taches)
        self._maj_taches()
        self.actualiser()

    def je_prends(self):
        t = next((t for t in self.taches if t["id"] == self.sel_tache), None)
        if not t:
            return self.app.notifier("Clique d'abord sur une carte.", "info")
        t["qui"] = equipe._qui_defaut(self.projet.dossier)
        if t["statut"] == "à faire":
            t["statut"] = "en cours"
        self._sauver_taches()

    def supprimer_tache(self):
        if not any(t["id"] == self.sel_tache for t in self.taches):
            return self.app.notifier("Clique d'abord sur une carte.", "info")
        self.taches = [t for t in self.taches if t["id"] != self.sel_tache]
        self.sel_tache = None
        self._sauver_taches()

    def nouvelle_tache(self):
        self._form_tache(equipe.nouvelle_tache("", ""), True)

    def modifier_tache(self):
        t = next((t for t in self.taches if t["id"] == self.sel_tache), None)
        if not t:
            return self.app.notifier("Clique d'abord sur une carte.", "info")
        self._form_tache(dict(t), False)

    def _form_tache(self, t, nouvelle):
        w = tk.Toplevel(self.f)
        w.title("Nouvelle tâche" if nouvelle else "Modifier la tâche")
        w.transient(self.f.winfo_toplevel())
        vs = {k: tk.StringVar(value=t.get(k, "")) for k in ("titre", "qui", "statut", "lieu", "commentaire")}
        if nouvelle and not vs["qui"].get():
            vs["qui"].set("")
        for i, (k, lab) in enumerate((("titre", "Titre :"), ("qui", "Qui s'en occupe :"), ("statut", "Statut :"),
                                      ("lieu", "Lieu / fichier lié :"), ("commentaire", "Commentaire :"))):
            ttk.Label(w, text=lab).grid(row=i, column=0, sticky="e", padx=6, pady=3)
            if k == "statut":
                ttk.Combobox(w, textvariable=vs[k], values=equipe.STATUTS, state="readonly", width=20).grid(row=i, column=1, sticky="w")
            else:
                ttk.Entry(w, textvariable=vs[k], width=52).grid(row=i, column=1, padx=4)

        def ok():
            if not vs["titre"].get().strip():
                return self.app.notifier("Donne un titre à la tâche.", "erreur")
            for k, v in vs.items():
                t[k] = v.get().strip()
            t["modifie"] = int(__import__("time").time())
            if nouvelle:
                self.taches.append(t)
            else:
                self.taches = [t if x["id"] == t["id"] else x for x in self.taches]
            w.destroy()
            self._sauver_taches()
        ttk.Button(w, text="✅ Enregistrer", command=ok).grid(row=6, column=1, sticky="e", pady=8, padx=4)
        w.grab_set()

    # ================================================================ historique
    def _onglet_historique(self):
        f = ttk.Frame(self.nb, padding=6)
        self.nb.add(f, text="  🕒 Historique  ")
        pan = ttk.PanedWindow(f, orient="horizontal")
        pan.pack(fill="both", expand=True)
        g = ttk.Frame(pan)
        self.arbre_h = ttk.Treeview(g, columns=("qui", "quand", "msg"), show="headings", selectmode="browse")
        for c, t, w in (("qui", "Qui", 100), ("quand", "Quand", 110), ("msg", "Ce qui a été fait", 330)):
            self.arbre_h.heading(c, text=t)
            self.arbre_h.column(c, width=w)
        self.arbre_h.pack(fill="both", expand=True)
        self.arbre_h.bind("<<TreeviewSelect>>", lambda _e: self._voir_commit())
        d = ttk.Frame(pan, padding=(8, 0))
        ttk.Label(d, text="Fichiers touchés par cette version :").pack(anchor="w")
        self.arbre_hf = ttk.Treeview(d, columns=("etat", "fichier"), show="tree headings", selectmode="browse")
        self.arbre_hf.heading("#0", text="Quoi")
        self.arbre_hf.heading("etat", text="État")
        self.arbre_hf.heading("fichier", text="Fichier")
        self.arbre_hf.column("#0", width=220)
        self.arbre_hf.column("etat", width=80)
        self.arbre_hf.column("fichier", width=220)
        self.arbre_hf.pack(fill="both", expand=True)
        ttk.Button(d, text="↩️ Remettre ce fichier tel qu'il était alors", command=self.revenir).pack(anchor="w", pady=6)
        pan.add(g, weight=3)
        pan.add(d, weight=2)

    def _maj_historique(self):
        if not self.projet or not self.etat or not self.etat["depot"]:
            return
        d = self.projet.dossier
        self._fond(lambda: equipe.historique(d), self._hist_pret)

    def _hist_pret(self, r, err):
        if err:
            return self._erreur(err)
        self.commits = r
        self.arbre_h.delete(*self.arbre_h.get_children())
        for i, c in enumerate(r):
            self.arbre_h.insert("", "end", iid=str(i), values=(
                c["auteur"], c["quand"], c["message"] + ("  (pas encore envoyé)" if c["pas_envoye"] else "")))

    def _voir_commit(self):
        sel = self.arbre_h.selection()
        self.arbre_hf.delete(*self.arbre_hf.get_children())
        if not sel:
            return
        c = self.commits[int(sel[0])]
        for etat, ch in equipe.fichiers_du_commit(self.projet.dossier, c["hash"]):
            self.arbre_hf.insert("", "end", text=equipe.nom_lisible(ch), values=(etat, ch))

    def revenir(self):
        s, sf = self.arbre_h.selection(), self.arbre_hf.selection()
        if not s or not sf:
            return self.app.notifier("Choisis une version puis un fichier.", "info")
        c = self.commits[int(s[0])]
        ch = self.arbre_hf.item(sf[0], "values")[1]
        try:
            self.app.notifier(equipe.revenir(self.projet.dossier, c["hash"], ch), "ok")
        except equipe.ErreurEquipe as e:
            self.app.notifier(str(e), "erreur")
        self.actualiser()
