// ============================================================================
//  FICHIER GÉNÉRÉ PAR SOHMODDER (onglet « Quêtes et cinématiques ») : NE PAS MODIFIER À LA MAIN.
//  Il est réécrit à chaque enregistrement.
//
//  Comment ça marche :
//   - les « événements » de tes quêtes sont des lignes de tableau (gEvts) : QUAND (déclencheur), SI (conditions),
//     ALORS (une séquence d'étapes). Les cinématiques sont aussi des séquences d'étapes.
//   - de petits « hooks » de SoH (GameInteractor) préviennent ce fichier quand il se passe quelque chose
//     (on parle à quelqu'un, on ouvre un coffre, on entre dans un lieu...). Il cherche les événements qui
//     correspondent, vérifie les conditions et lance la séquence.
//   - une séquence avance étape par étape, 20 fois par seconde (hook OnPlayerUpdate) : un message attend
//     d'être fermé, un déplacement attend l'arrivée, etc.
//   - les drapeaux sont ceux de sohmod_perso_api.h (partagés avec les personnages créés).
//   - les cinématiques utilisent une caméra « de secours » (Play_CreateSubCamera, comme le combat contre Ganondorf)
//     et figent Link (Player_SetCsActionWithHaltedActors).
// ============================================================================
#include "sohmod_perso_api.h"
#include "soh/Enhancements/item-tables/ItemTableManager.h"
#include <cmath>
#include <cstring>
#include <deque>
#include <vector>

@@LIEUX_MOD@@
@@ENUMS@@

struct Etape {
    int type;
    int i[4];
    float f[16];
};
struct Seq {
    int n;
    const Etape* etapes;
};
struct Cond {
    int type;
    int a, b;
};
struct Evt {
    int declencheur;
    int a, b;
    int unefois;
    int drapeauFait;   // numéro du drapeau qui retient « déjà fait » (si une seule fois)
    int stop;          // 1 : les événements suivants du même déclencheur sont ignorés
    int nbCond;
    const Cond* conds;
    int sequence;
};

@@TABLES@@

static const int NB_EVTS = (int)(sizeof(gEvts) / sizeof(gEvts[0]));
static const int NB_SEQS = (int)(sizeof(gSeqs) / sizeof(gSeqs[0]));

// ---------------------------------------------------------------- l'état de l'exécution
struct Cadre {
    int seq;
    int pos;
    int attend;                                // 1 : attendre que le dialogue en cours soit fermé avant de commencer
};
static std::vector<Cadre> gPile;               // séquences en cours (une cinématique peut en appeler une autre)
static std::deque<Cadre> gAttente;             // séquences à lancer dès que la pile est vide
static bool gDebut = true;                     // vrai à la première image d'une étape
static int gT = 0;                             // images écoulées depuis le début de l'étape
static bool gSauter = false;                   // la cinématique est en train d'être passée (bouton Start)
static int gScene = -1;
static bool gPrec[256];                        // pour les événements qui regardent un changement (drapeau, conditions)

struct Camera3 {
    bool actif;
    s16 id;
    Vec3f eye, at;
    float fov;
    int gelee;                                 // images pendant lesquelles on garde la cinématique active
};
static Camera3 gCs = { false, 0, { 0, 0, 0 }, { 0, 0, 0 }, 60.0f, 0 };

struct Mouv {
    bool actif;
    int qui;                                   // -1 = Link, sinon numéro du personnage créé
    float x, z, vitesse;
    bool marche;
};
static Mouv gMouv[4];
static int gFondu = 0;                         // 0 = rien, 255 = tout noir
static int gFonduBut = 0;
static float gFonduPas = 0;
static float gFonduVal = 0;

// ---------------------------------------------------------------- petits outils
static bool JeuPret() {
    if (gPlayState == NULL || gSaveContext.gameMode != GAMEMODE_NORMAL) {
        return false;
    }
    if (GET_PLAYER(gPlayState) == NULL) {
        return false;
    }
    return (gSaveContext.fileNum >= 0 && gSaveContext.fileNum <= 2) || gSaveContext.fileNum == 0xFF;
}

static bool MessageLibre() {
    return gPlayState->msgCtx.msgMode == MSGMODE_NONE && Message_GetState(&gPlayState->msgCtx) == TEXT_STATE_NONE;
}

static void JouerSon(int son) {
    Audio_PlaySfxGeneral((u16)son, &gSfxDefaultPos, 4, &gSfxDefaultFreqAndVolScale, &gSfxDefaultFreqAndVolScale,
                         &gSfxDefaultReverb);
}

static bool Condition(const Cond& c) {
    switch (c.type) {
        case K_DRAPEAU:
            return drapeau(c.a) == (c.b != 0);
        case K_OBJET:
            return INV_CONTENT(c.a) == c.a;
        case K_EQUIPEMENT:
            return CHECK_OWNED_EQUIP(c.a, c.b) != 0;
        case K_QUETE:
            return CHECK_QUEST_ITEM(c.a) != 0;
        case K_AGE:
            return c.a ? LINK_IS_ADULT : !LINK_IS_ADULT;
        case K_RUBIS:
            return gSaveContext.rupees >= c.a;
        case K_COEURS:
            return gSaveContext.healthCapacity >= c.a * 16;
        case K_HEURE: {
            int h = (int)(((unsigned)gSaveContext.dayTime * 24u) / 0x10000u);
            return c.a <= c.b ? (h >= c.a && h < c.b) : (h >= c.a || h < c.b);
        }
        case K_LIEU:
            return gScene == c.a;
    }
    return false;
}

static bool Conditions(const Evt& e) {
    for (int k = 0; k < e.nbCond; k++) {
        if (!Condition(e.conds[k])) {
            return false;
        }
    }
    return true;
}

static Actor* TrouverPerso(int numero) {
    if (gPlayState == NULL) {
        return NULL;
    }
    for (int cat = 0; cat < ACTORCAT_MAX; cat++) {
        for (Actor* a = gPlayState->actorCtx.actorLists[cat].head; a != NULL; a = a->next) {
            if (a->id == ACTOR_ID_EXTRA_MAX && a->params == numero) {
                return a;
            }
        }
    }
    return NULL;
}

static Actor* Acteur(int qui) {
    if (qui < 0) {
        return &GET_PLAYER(gPlayState)->actor;
    }
    return TrouverPerso(qui);
}

static s16 Angle(float degres) {
    return (s16)(int)(degres * 65536.0f / 360.0f);
}

static void PoserAuSol(Actor* a) {
    Vec3f p = { a->world.pos.x, a->world.pos.y + 60.0f, a->world.pos.z };
    CollisionPoly* poly = NULL;
    float y = BgCheck_EntityRaycastFloor1(&gPlayState->colCtx, &poly, &p);
    if (poly != NULL && y > BGCHECK_Y_MIN && fabsf(y - a->world.pos.y) < 120.0f) {
        a->world.pos.y = y;
    }
}

// ---------------------------------------------------------------- les séquences
static void LancerSeq(int seq, int depart, int attend) {
    if (seq < 0 || seq >= NB_SEQS) {
        return;
    }
    gAttente.push_back({ seq, depart, attend });
}

static void ToutArreter() {
    gPile.clear();
    gAttente.clear();
    gDebut = true;
    gT = 0;
    gSauter = false;
    gCs.actif = false;
    gFondu = 0;
    gFonduBut = 0;
    for (int i = 0; i < 4; i++) {
        gMouv[i].actif = false;
    }
}

// Cherche les événements qui correspondent. textId != NULL : on est en train d'ouvrir un dialogue (on peut le remplacer).
static void Declencher(int decl, int a, int b, uint16_t* textId) {
    for (int k = 0; k < NB_EVTS; k++) {
        const Evt& e = gEvts[k];
        if (e.declencheur != decl) {
            continue;
        }
        if ((e.a != -1 && e.a != a) || (e.b != -1 && e.b != b)) {
            continue;
        }
        if (e.unefois && drapeau(e.drapeauFait)) {
            continue;
        }
        if (!Conditions(e)) {
            continue;
        }
        if (e.unefois) {
            mettre_drapeau(e.drapeauFait, true);
        }
        int depart = 0;
        if (textId != NULL && e.sequence >= 0 && e.sequence < NB_SEQS && gSeqs[e.sequence].n > 0 &&
            gSeqs[e.sequence].etapes[0].type == E_MESSAGE) {
            *textId = (uint16_t)gSeqs[e.sequence].etapes[0].i[0]; // le dialogue qui s'ouvre est remplacé
            depart = 1;
        }
        if (e.sequence >= 0 && e.sequence < NB_SEQS && depart < gSeqs[e.sequence].n) {
            LancerSeq(e.sequence, depart, textId != NULL ? 1 : 0);
        }
        if (e.stop) {
            break;
        }
    }
}

// ---------------------------------------------------------------- caméra, mouvements, fondu (à chaque image)
static void MajCamera() {
    if (!gCs.actif) {
        return;
    }
    Play_CameraSetAtEye(gPlayState, gCs.id, &gCs.at, &gCs.eye);
    Play_CameraSetFov(gPlayState, gCs.id, gCs.fov);
}

static void MajMouvements() {
    for (int i = 0; i < 4; i++) {
        Mouv& m = gMouv[i];
        if (!m.actif) {
            continue;
        }
        Actor* a = Acteur(m.qui);
        if (a == NULL) {
            m.actif = false;
            continue;
        }
        Vec3f but = { m.x, a->world.pos.y, m.z };
        float dx = m.x - a->world.pos.x, dz = m.z - a->world.pos.z;
        float d = sqrtf(dx * dx + dz * dz);
        Player* link = GET_PLAYER(gPlayState);
        if (d <= m.vitesse) {
            a->world.pos.x = m.x;
            a->world.pos.z = m.z;
            m.actif = false;
            if (m.qui < 0 && m.marche) {
                link->prevCsAction = 0; // Link reprend sa position « au repos » (l'action est relancée)
            }
        } else {
            s16 yaw = Actor_WorldYawTowardPoint(a, &but);
            a->world.pos.x += dx / d * m.vitesse;
            a->world.pos.z += dz / d * m.vitesse;
            a->world.rot.y = a->shape.rot.y = yaw;
            if (m.qui < 0) {
                link->yaw = yaw;
                if (!m.marche) {
                    m.marche = true;
                    LinkAnimation_PlayLoop(gPlayState, &link->skelAnime,
                                           (LinkAnimationHeader*)"__OTR__objects/gameplay_keep/gPlayerAnim_link_normal_walk");
                }
            }
        }
        PoserAuSol(a);
    }
}

static bool MouvementsEnCours() {
    for (int i = 0; i < 4; i++) {
        if (gMouv[i].actif) {
            return true;
        }
    }
    return false;
}

static void MajFondu() {
    if (gFondu != gFonduBut) {
        gFonduVal += (gFonduBut > gFondu) ? gFonduPas : -gFonduPas;
        if ((gFonduPas > 0 && ((gFonduBut > gFondu && gFonduVal >= gFonduBut) || (gFonduBut < gFondu && gFonduVal <= gFonduBut))) ||
            gFonduPas <= 0) {
            gFondu = gFonduBut;
            gFonduVal = (float)gFondu;
        } else {
            gFondu = (int)gFonduVal;
        }
    }
    if (gFondu > 0) {
        gPlayState->envCtx.fillScreen = true;
        gPlayState->envCtx.screenFillColor[0] = 0;
        gPlayState->envCtx.screenFillColor[1] = 0;
        gPlayState->envCtx.screenFillColor[2] = 0;
        gPlayState->envCtx.screenFillColor[3] = (u8)gFondu;
    } else if (gPlayState->envCtx.fillScreen && gPlayState->envCtx.screenFillColor[0] == 0 &&
               gPlayState->envCtx.screenFillColor[1] == 0 && gPlayState->envCtx.screenFillColor[2] == 0) {
        gPlayState->envCtx.fillScreen = false;
    }
}

// ---------------------------------------------------------------- début / fin d'une cinématique
static bool DebutCinematique() {
    Player* link = GET_PLAYER(gPlayState);
    if (gCs.actif) {
        return true;
    }
    if (gPlayState->csCtx.state != CS_STATE_IDLE || Player_InCsMode(gPlayState) || !MessageLibre() ||
        (link->stateFlags1 & (PLAYER_STATE1_TALKING | PLAYER_STATE1_GETTING_ITEM | PLAYER_STATE1_IN_ITEM_CS))) {
        return false; // on attend que Link soit libre
    }
    Camera* principale = Play_GetCamera(gPlayState, CAM_ID_MAIN);
    gCs.eye = principale->eye;
    gCs.at = principale->at;
    gCs.fov = principale->fov;
    func_80064520(gPlayState, &gPlayState->csCtx);                         // bandes noires, cœurs et boutons cachés
    Player_SetCsActionWithHaltedActors(gPlayState, NULL, 8);               // Link ne bouge plus, les autres non plus
    gCs.id = Play_CreateSubCamera(gPlayState);
    Play_ChangeCameraStatus(gPlayState, CAM_ID_MAIN, CAM_STAT_WAIT);
    Play_ChangeCameraStatus(gPlayState, gCs.id, CAM_STAT_ACTIVE);
    gCs.actif = true;
    gSauter = false;
    return true;
}

static void FinCinematique() {
    if (!gCs.actif) {
        return;
    }
    gCs.actif = false;
    gSauter = false;
    gFonduBut = gFondu = 0;
    gFonduVal = 0;
    gPlayState->envCtx.fillScreen = false;
    for (int i = 0; i < 4; i++) {
        gMouv[i].actif = false;
    }
    Camera* principale = Play_GetCamera(gPlayState, CAM_ID_MAIN);
    principale->eye = gCs.eye;
    principale->eyeNext = gCs.eye;
    principale->at = gCs.at;
    func_800C08AC(gPlayState, gCs.id, 0);                                  // détruit la caméra de la cinématique
    func_80064534(gPlayState, &gPlayState->csCtx);                         // fin des bandes noires
    Player_SetCsActionWithHaltedActors(gPlayState, NULL, 7);               // Link est de nouveau libre
    Interface_ChangeHudVisibilityMode(HUD_VISIBILITY_ALL);
}

// ---------------------------------------------------------------- les étapes
// Rend 0 : pas fini (on rappelle à l'image suivante) ; 1 : fini ; 2 : fini et tout le reste est annulé (téléportation)
static int Executer(const Etape& e) {
    Player* link = GET_PLAYER(gPlayState);
    bool debut = gDebut;
    gDebut = false;
    gT++;
    switch (e.type) {
        case E_MESSAGE:
            if (debut) {
                if (!MessageLibre()) {
                    gDebut = true;
                    gT = 0;
                    return 0;
                }
                Message_StartTextbox(gPlayState, (u16)e.i[0], NULL);
                gT = 0;
                return 0;
            }
            return gT > 3 && MessageLibre();

        case E_DONNER:
            if (debut || gT == 1) {
                GetItemEntry ge = ItemTableManager::Instance->RetrieveItemEntry(MOD_NONE, (uint16_t)e.i[0]);
                if (!MessageLibre() || !GiveItemEntryWithoutActor(gPlayState, ge)) {
                    gDebut = true;
                    gT = 0;
                    return 0;
                }
                gT = 1;
                return 0;
            }
            return gT > 4 && !(link->stateFlags1 & (PLAYER_STATE1_GETTING_ITEM | PLAYER_STATE1_IN_ITEM_CS)) && MessageLibre();

        case E_DRAPEAU:
            mettre_drapeau(e.i[0], e.i[1] != 0);
            return 1;

        case E_RUBIS:
            Rupees_ChangeBy((s16)e.i[0]);
            return 1;

        case E_TELEPORTER: {
            int entree = e.i[0];
            if (e.i[1] > 0) {   // un départ de Link dans un de tes lieux (« Mes lieux ») : on passe par l'aiguillage
                entree = EntreeLieuMod(e.i[1], e.i[2]);
                if (entree < 0) {
                    return 1;
                }
            }
            gPlayState->nextEntranceIndex = entree;
            gPlayState->transitionTrigger = TRANS_TRIGGER_START;
            gPlayState->transitionType = TRANS_TYPE_FADE_BLACK;
            return 2;
        }

        case E_APPARAITRE_PERSO:
            Actor_Spawn(&gPlayState->actorCtx, gPlayState, ACTOR_ID_EXTRA_MAX, e.f[0], e.f[1], e.f[2], 0, Angle(e.f[3]), 0,
                        (s16)e.i[0]);
            return 1;

        case E_APPARAITRE_ACTEUR:
            Actor_Spawn(&gPlayState->actorCtx, gPlayState, (s16)e.i[0], e.f[0], e.f[1], e.f[2], 0, Angle(e.f[3]), 0,
                        (s16)e.i[1]);
            return 1;

        case E_DISPARAITRE_PERSO: {
            Actor* a = TrouverPerso(e.i[0]);
            if (a != NULL) {
                Actor_Kill(a);
            }
            return 1;
        }

        case E_INTERRUPTEUR:
            if (e.i[1]) {
                Flags_SetSwitch(gPlayState, e.i[0]);
            } else {
                Flags_UnsetSwitch(gPlayState, e.i[0]);
            }
            return 1;

        case E_SON:
            JouerSon(e.i[0]);
            return 1;

        case E_MUSIQUE:
            Audio_QueueSeqCmd(e.i[0] < 0 ? NA_BGM_STOP : (u32)e.i[0]);
            return 1;

        case E_ATTENDRE:
            return gT > (int)(e.f[0] * 20.0f);

        case E_CS_DEBUT:
            return DebutCinematique() ? 1 : (gDebut = true, gT = 0, 0);

        case E_CS_FIN:
            FinCinematique();
            return 1;

        case E_CAMERA: {
            if (!gCs.actif) {
                return 1;
            }
            int total = (int)(e.f[13] * 20.0f);
            if (total < 1) {
                total = 1;
            }
            if (debut) {
                gT = 0;
            }
            float t = e.i[0] ? (float)gT / (float)total : 0.0f;
            if (t > 1.0f) {
                t = 1.0f;
            }
            if (e.i[1]) {
                t = t * t * (3.0f - 2.0f * t); // départ et arrivée en douceur
            }
            gCs.eye.x = e.f[0] + (e.f[6] - e.f[0]) * t;
            gCs.eye.y = e.f[1] + (e.f[7] - e.f[1]) * t;
            gCs.eye.z = e.f[2] + (e.f[8] - e.f[2]) * t;
            gCs.at.x = e.f[3] + (e.f[9] - e.f[3]) * t;
            gCs.at.y = e.f[4] + (e.f[10] - e.f[4]) * t;
            gCs.at.z = e.f[5] + (e.f[11] - e.f[5]) * t;
            gCs.fov = e.f[12];
            return gT >= total;
        }

        case E_DEPLACER: {
            if (debut) {
                int k = 0;
                for (; k < 4 && gMouv[k].actif; k++) {
                }
                if (k < 4) {
                    gMouv[k] = { true, e.i[0], e.f[0], e.f[2], e.f[3] < 0.5f ? 0.5f : e.f[3], false };
                }
                if (!e.i[1]) {
                    return 1;
                }
                return 0;
            }
            return !MouvementsEnCours() || gT > 20 * 30;
        }

        case E_TOURNER: {
            Actor* a = Acteur(e.i[0]);
            if (a != NULL) {
                s16 yaw = a->shape.rot.y;
                if (e.i[1] == 0) {
                    yaw = a->yawTowardsPlayer;
                } else if (e.i[1] == 1) {
                    Vec3f p = { e.f[0], 0, e.f[2] };
                    yaw = Actor_WorldYawTowardPoint(a, &p);
                } else {
                    yaw = Angle(e.f[3]);
                }
                a->shape.rot.y = a->world.rot.y = yaw;
                if (e.i[0] < 0) {
                    link->yaw = yaw;
                }
            }
            return 1;
        }

        case E_FONDU: {
            if (debut) {
                gFonduBut = e.i[0] == 0 ? 255 : 0;
                float images = e.f[0] * 20.0f;
                gFonduPas = images < 1.0f ? 255.0f : 255.0f / images;
                gFonduVal = (float)gFondu;
                if (e.i[0] == 1 && gFondu == 0) {
                    return 1;
                }
                return 0;
            }
            return gFondu == gFonduBut;
        }
    }
    return 1;
}

// Quand la cinématique est passée avec Start : on fait quand même les étapes qui changent le jeu (drapeaux, rubis...)
static int ExecuterRapide(const Etape& e) {
    switch (e.type) {
        case E_MESSAGE:
        case E_CAMERA:
        case E_ATTENDRE:
        case E_FONDU:
        case E_DONNER:
            return 1;
        case E_DEPLACER: {
            Actor* a = Acteur(e.i[0]);
            if (a != NULL) {
                a->world.pos.x = e.f[0];
                a->world.pos.z = e.f[2];
                PoserAuSol(a);
            }
            return 1;
        }
        default:
            return Executer(e);
    }
}

static void Tick() {
    if (!JeuPret()) {
        return;
    }
    gScene = ContexteScene(gPlayState->sceneNum);
    // événements qui regardent un changement
    for (int k = 0; k < NB_EVTS && k < 256; k++) {
        const Evt& e = gEvts[k];
        if (e.declencheur != D_DRAPEAU && e.declencheur != D_CONDITION) {
            continue;
        }
        bool vrai = Conditions(e) && (e.declencheur != D_DRAPEAU || drapeau(e.a));
        if (vrai && !gPrec[k] && !(e.unefois && drapeau(e.drapeauFait))) {
            if (e.unefois) {
                mettre_drapeau(e.drapeauFait, true);
            }
            LancerSeq(e.sequence, 0, 0);
        }
        gPrec[k] = vrai;
    }
    MajCamera();
    MajMouvements();
    MajFondu();
    if (gCs.actif) {
        gCs.gelee++;
        if (!gSauter && gCs.gelee > 30 && MessageLibre() &&
            CHECK_BTN_ALL(gPlayState->state.input[0].press.button, BTN_START)) {
            gSauter = true;
        }
    } else {
        gCs.gelee = 0;
    }
    if (gPlayState->transitionTrigger != TRANS_TRIGGER_OFF) {
        return;
    }
    for (int garde = 0; garde < 16; garde++) {
        if (gPile.empty()) {
            if (gAttente.empty()) {
                return;
            }
            gPile.push_back(gAttente.front());
            gAttente.pop_front();
            gDebut = true;
            gT = 0;
        }
        if (gPile.back().attend) {
            if (!MessageLibre()) {
                return;
            }
            gPile.back().attend = 0;
        }
        Cadre c = gPile.back();
        const Seq& s = gSeqs[c.seq];
        if (c.pos >= s.n) {
            gPile.pop_back();
            gDebut = true;
            gT = 0;
            continue;
        }
        const Etape& e = s.etapes[c.pos];
        if (e.type == E_CINEMATIQUE) {
            gPile.back().pos++;
            if (e.i[0] >= 0 && e.i[0] < NB_SEQS) {
                gPile.push_back({ e.i[0], 0, 0 });
            }
            gDebut = true;
            gT = 0;
            continue;
        }
        int r = gSauter ? ExecuterRapide(e) : Executer(e);
        if (r == 0) {
            return;
        }
        if (r == 2) {
            ToutArreter();
            return;
        }
        gPile.back().pos++;
        gDebut = true;
        gT = 0;
        if (gSauter && e.type == E_CS_FIN) {
            gSauter = false;
        }
    }
}

// ---------------------------------------------------------------- les hooks de SoH
static void QuandOnOuvreUnDialogue(uint16_t* textId, bool* depuisLaTable) {
    if (!JeuPret()) {
        return;
    }
    Declencher(D_PARLER, *textId, 0, textId);
}

static void QuandOnEntre(int16_t scene) {
    ToutArreter();
    memset(gPrec, 0, sizeof(gPrec));
    gScene = ContexteScene(scene);
    Declencher(D_ENTRER, gScene, 0, NULL);
}

static void QuandUnDrapeauDeScene(int16_t sceneJeu, int16_t type, int16_t flag) {
    int scene = ContexteScene(sceneJeu);
    if (type == FLAG_SCENE_TREASURE) {
        Declencher(D_COFFRE, scene, flag, NULL);
    } else if (type == FLAG_SCENE_SWITCH) {
        Declencher(D_INTERRUPTEUR, scene, flag, NULL);
    } else if (type == FLAG_SCENE_CLEAR) {
        Declencher(D_SALLE, scene, flag, NULL);
    }
}

static void QuandUnEnnemiMeurt(void* actor) {
    Actor* a = (Actor*)actor;
    if (a != NULL) {
        Declencher(D_ENNEMI, a->id, gScene, NULL);
    }
}

static void QuandOnRecoitUnObjet(GetItemEntry objet) {
    Declencher(D_OBJET, objet.getItemId, 0, NULL);
}

static void QuandOnJoueUnChant() {
    if (gPlayState != NULL) {
        Declencher(D_CHANT, gPlayState->msgCtx.lastPlayedSong, 0, NULL);
    }
}

static void EnregistrerQuetes() {
    static bool fait = false; // SoH peut appeler cette fonction plusieurs fois
    if (fait) {
        return;
    }
    fait = true;
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnOpenText>(QuandOnOuvreUnDialogue);
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnSceneInit>(QuandOnEntre);
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnSceneFlagSet>(QuandUnDrapeauDeScene);
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnEnemyDefeat>(QuandUnEnnemiMeurt);
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnItemReceive>(QuandOnRecoitUnObjet);
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnOcarinaSongAction>(QuandOnJoueUnChant);
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnPlayerUpdate>(Tick);
}
static RegisterShipInitFunc initQuetes(EnregistrerQuetes);
