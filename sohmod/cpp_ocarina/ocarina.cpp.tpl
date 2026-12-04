// ============================================================================
//  FICHIER GÉNÉRÉ PAR SOHMODDER (onglet « Chants d'ocarina ») : NE PAS MODIFIER À LA MAIN.
//  Il est réécrit à chaque enregistrement.
//
//  Comment ça marche :
//   - le jeu n'a de place que pour ses 12 chants (tableau figé dans le code du jeu) : un NOUVEAU chant ne peut donc pas
//     être ajouté à la liste sans modifier le code du jeu. À la place, on écoute les notes jouées en MODE LIBRE
//     (hook OnOcarinaNote, appelé à chaque image avec la hauteur de la note en cours) :
//       * on ne regarde que quand Link joue librement de l'ocarina (msgMode = MSGMODE_OCARINA_PLAYING, action FREE_PLAY) ;
//       * chaque nouvelle note (A, C-bas, C-droite, C-gauche, C-haut) est ajoutée à un petit historique (8 notes) ;
//       * si la fin de l'historique est un de tes chants (et qu'on est dans le bon lieu), l'effet est mis en attente ;
//       * l'effet se déclenche dès que Link range son ocarina (bouton B), pour ne pas gêner la musique.
//   - un chant déjà dans le jeu (Berceuse...) continue de marcher comme d'habitude : évite les mêmes suites de notes.
// ============================================================================
#include "sohmod_perso_api.h"
#include <cmath>
#include <deque>
#include <utility>
#include <cstring>

@@LIEUX_MOD@@

enum { E_FIN = 0, E_APPARAITRE = 1, E_HEURE = 2, E_DRAPEAU = 3, E_IMPULSION = 4, E_TELEPORTER = 5, E_SOIGNER = 6,
       E_SON = 7, E_MESSAGE = 8 };

struct Effet {
    int type;
    int a, b;
    int acteur;        // ACTOR_... (apparaître)
};
struct Chant {
    int nbNotes;
    int notes[8];      // 0 = A, 1 = C-bas, 2 = C-droite, 3 = C-gauche, 4 = C-haut
    int nbLieux;       // 0 = partout
    const int* lieux;
    int drapeauFait;   // -1 : peut se rejouer ; sinon numéro du drapeau « déjà fait »
    const Effet* effets;
};

@@TABLES@@

static const Chant gChants[] = {
@@CHANTS@@
};
static const int NB_CHANTS = (int)(sizeof(gChants) / sizeof(gChants[0]));

static int gHisto[8];
static int gNbHisto = 0;
static int gPrecedente = 0xFF;
static std::deque<int> gEnAttente;               // chants reconnus, effets à lancer quand l'ocarina est rangée
static std::deque<std::pair<int, int>> gRetombe; // drapeaux « impulsion » à remettre à zéro : (drapeau, images restantes)

static bool JeuPret() {
    return gPlayState != NULL && gSaveContext.gameMode == GAMEMODE_NORMAL && GET_PLAYER(gPlayState) != NULL;
}

// hauteur de note du jeu -> bouton (-1 : note modifiée par R / Z ou inconnue)
static int Bouton(int hauteur) {
    switch (hauteur) {
        case OCARINA_PITCH_D4: return 0;
        case OCARINA_PITCH_F4: return 1;
        case OCARINA_PITCH_A4: return 2;
        case OCARINA_PITCH_B4: return 3;
        case OCARINA_PITCH_D5: return 4;
    }
    return -1;
}

static bool BonLieu(const Chant& c) {
    if (c.nbLieux == 0) {
        return true;
    }
    for (int i = 0; i < c.nbLieux; i++) {
        if (ContexteScene(gPlayState->sceneNum) == c.lieux[i]) {
            return true;
        }
    }
    return false;
}

static void JouerSon(int son) {
    Audio_PlaySfxGeneral((u16)son, &gSfxDefaultPos, 4, &gSfxDefaultFreqAndVolScale, &gSfxDefaultFreqAndVolScale,
                         &gSfxDefaultReverb);
}

static void QuandUneNote(uint8_t hauteur, float modulation, int8_t bend) {
    if (!JeuPret()) {
        return;
    }
    MessageContext* m = &gPlayState->msgCtx;
    if (m->msgMode != MSGMODE_OCARINA_PLAYING || m->ocarinaAction != OCARINA_ACTION_FREE_PLAY) {
        gNbHisto = 0;
        gPrecedente = 0xFF;
        return;
    }
    if (hauteur == gPrecedente) {
        return;                                  // même note tenue : on ne compte qu'une fois
    }
    gPrecedente = hauteur;
    if (hauteur == 0xFF) {
        return;                                  // plus de note
    }
    int b = Bouton(hauteur);
    if (b < 0) {
        gNbHisto = 0;                            // une note modifiée casse la suite
        return;
    }
    if (gNbHisto == 8) {
        for (int i = 1; i < 8; i++) {
            gHisto[i - 1] = gHisto[i];
        }
        gNbHisto--;
    }
    gHisto[gNbHisto++] = b;
    for (int k = 0; k < NB_CHANTS; k++) {
        const Chant& c = gChants[k];
        if (c.nbNotes == 0 || c.nbNotes > gNbHisto) {
            continue;
        }
        bool ok = true;
        for (int i = 0; i < c.nbNotes && ok; i++) {
            ok = gHisto[gNbHisto - c.nbNotes + i] == c.notes[i];
        }
        if (ok && BonLieu(c) && !(c.drapeauFait >= 0 && drapeau(c.drapeauFait))) {
            gEnAttente.push_back(k);
            gNbHisto = 0;
            JouerSon(NA_SE_SY_CORRECT_CHIME);    // « ding » : le chant est reconnu
            return;
        }
    }
}

static void Lancer(const Chant& c) {
    Player* link = GET_PLAYER(gPlayState);
    if (c.drapeauFait >= 0) {
        mettre_drapeau(c.drapeauFait, true);
    }
    for (const Effet* e = c.effets; e->type != E_FIN; e++) {
        switch (e->type) {
            case E_APPARAITRE: {
                s16 yaw = link->actor.shape.rot.y;
                float x = link->actor.world.pos.x + Math_SinS(yaw) * 60.0f;
                float z = link->actor.world.pos.z + Math_CosS(yaw) * 60.0f;
                Actor_Spawn(&gPlayState->actorCtx, gPlayState, (s16)e->acteur, x, link->actor.world.pos.y + 20.0f, z, 0, yaw,
                            0, (s16)e->a);
                break;
            }
            case E_HEURE:
                gSaveContext.dayTime = (u16)((e->a * 0x10000) / 24);
                gSaveContext.skyboxTime = gSaveContext.dayTime;
                break;
            case E_DRAPEAU:
                mettre_drapeau(e->a, e->b != 0);
                break;
            case E_IMPULSION:
                mettre_drapeau(e->a, true);
                gRetombe.push_back({ e->a, 20 });
                break;
            case E_TELEPORTER:
                {
                    int entree = e->a;
                    if (e->b > 0) {   // un départ de Link dans un de tes lieux (« Mes lieux ») : on passe par l'aiguillage
                        entree = EntreeLieuMod(e->b, e->a);
                        if (entree < 0) {
                            return;
                        }
                    }
                    gPlayState->nextEntranceIndex = entree;
                }
                gPlayState->transitionTrigger = TRANS_TRIGGER_START;
                gPlayState->transitionType = TRANS_TYPE_FADE_BLACK;
                return;
            case E_SOIGNER:
                Health_ChangeBy(gPlayState, 0x140);
                if (gSaveContext.magicLevel > 0) {
                    gSaveContext.magic = gSaveContext.magicCapacity;
                }
                break;
            case E_SON:
                JouerSon(e->a);
                break;
            case E_MESSAGE:
                Message_StartTextbox(gPlayState, (u16)e->a, NULL);
                return;
        }
    }
}

static void Tick() {
    if (!JeuPret()) {
        return;
    }
    for (auto it = gRetombe.begin(); it != gRetombe.end();) {
        if (--it->second <= 0) {
            mettre_drapeau(it->first, false);
            it = gRetombe.erase(it);
        } else {
            ++it;
        }
    }
    if (gEnAttente.empty()) {
        return;
    }
    MessageContext* m = &gPlayState->msgCtx;
    Player* link = GET_PLAYER(gPlayState);
    if (m->msgMode != MSGMODE_NONE || Message_GetState(m) != TEXT_STATE_NONE ||
        (link->stateFlags1 & (PLAYER_STATE1_TALKING | PLAYER_STATE1_GETTING_ITEM | PLAYER_STATE1_IN_ITEM_CS)) ||
        gPlayState->transitionTrigger != TRANS_TRIGGER_OFF) {
        return;                                  // l'ocarina est encore sortie : on attend
    }
    int k = gEnAttente.front();
    gEnAttente.pop_front();
    Lancer(gChants[k]);
}

static void QuandOnEntre(int16_t scene) {
    gNbHisto = 0;
    gEnAttente.clear();
}

static void EnregistrerChants() {
    static bool fait = false; // SoH peut appeler cette fonction plusieurs fois
    if (fait) {
        return;
    }
    fait = true;
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnOcarinaNote>(QuandUneNote);
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnSceneInit>(QuandOnEntre);
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnPlayerUpdate>(Tick);
}
static RegisterShipInitFunc initChants(EnregistrerChants);
