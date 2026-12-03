// ============================================================================
//  FICHIER GÉNÉRÉ PAR SOHMODDER (onglet « Arbres de dialogue ») : NE PAS MODIFIER À LA MAIN.
//  Il est réécrit à chaque enregistrement.
//
//  Comment ça marche :
//   - chaque bulle de ton arbre est un message du jeu (ses numéros sont dans les textes du mod). Les bulles sans
//     choix s'enchaînent toutes seules ({TEXTID} dans le texte : le jeu s'en occupe).
//   - quand le jeu ouvre le dialogue d'origine du personnage (hook OnOpenText), on le remplace par la première bulle.
//   - quand une bulle a un choix, le jeu passe en état TEXT_STATE_CHOICE et play->msgCtx.choiceIndex donne la réponse
//     sous le curseur. Le hook OnPlayerUpdate (qui tourne avant Message_Update, comme les vrais PNJ) attend le bouton A
//     (Message_ShouldAdvance), lit choiceIndex, vérifie les conditions, applique les actions, puis ouvre la bulle
//     suivante avec Message_ContinueTextbox (ou ferme la bulle).
//   - les drapeaux sont ceux de sohmod_perso_api.h (partagés avec les personnages et les quêtes).
// ============================================================================
#include "sohmod_perso_api.h"
#include "soh/Enhancements/item-tables/ItemTableManager.h"
#include <deque>

enum { A_FIN = 0, A_DRAPEAU = 1, A_DONNER = 2, A_RUBIS = 3 };
enum { K_FIN = 0, K_DRAPEAU = 1, K_RUBIS = 2 };

struct Act {
    int type;
    int a, b;
};
struct Cond {
    int type;
    int a, b;
};
struct Rep {
    int vers;              // numéro de la bulle suivante (-1 : la conversation s'arrête)
    const Cond* si;        // terminé par { 0, 0, 0 }
    const Act* actions;    // terminé par { 0, 0, 0 }
};
struct Noeud {
    unsigned short id;     // numéro du message dans les textes du mod
    int nbChoix;           // 0 (pas de choix), 2 ou 3
    int suite;             // bulle suivante (sans choix) : le jeu l'enchaîne seul, on s'en sert pour les actions
    const Act* actions;    // appliquées quand la bulle s'affiche
    Rep reps[3];
};
struct Arbre {
    unsigned short cible;  // dialogue remplacé (0 : aucun)
    int racine;            // première bulle
};

@@TABLES@@

static const Noeud gNoeuds[] = {
@@NOEUDS@@
};
static const Arbre gArbres[] = {
@@ARBRES@@
};
static const int NB_NOEUDS = (int)(sizeof(gNoeuds) / sizeof(gNoeuds[0]));
static const int NB_ARBRES = (int)(sizeof(gArbres) / sizeof(gArbres[0]));

static std::deque<int> gDons;    // objets à donner dès que Link est libre
static int gDernier = -1;        // dernière bulle vue (pour appliquer ses actions une seule fois)

static bool JeuPret() {
    return gPlayState != NULL && gSaveContext.gameMode == GAMEMODE_NORMAL && GET_PLAYER(gPlayState) != NULL;
}

static int TrouverNoeud(unsigned short id) {
    for (int i = 0; i < NB_NOEUDS; i++) {
        if (gNoeuds[i].id == id && id != 0) {
            return i;
        }
    }
    return -1;
}

static bool Conditions(const Cond* c) {
    for (; c != NULL && c->type != K_FIN; c++) {
        if (c->type == K_DRAPEAU && drapeau(c->a) != (c->b != 0)) {
            return false;
        }
        if (c->type == K_RUBIS && gSaveContext.rupees < c->a) {
            return false;
        }
    }
    return true;
}

static void Actions(const Act* a) {
    for (; a != NULL && a->type != A_FIN; a++) {
        if (a->type == A_DRAPEAU) {
            mettre_drapeau(a->a, a->b != 0);
        } else if (a->type == A_RUBIS) {
            Rupees_ChangeBy((s16)a->a);
        } else if (a->type == A_DONNER) {
            gDons.push_back(a->a);
        }
    }
}

static void JouerSon(int son) {
    Audio_PlaySfxGeneral((u16)son, &gSfxDefaultPos, 4, &gSfxDefaultFreqAndVolScale, &gSfxDefaultFreqAndVolScale,
                         &gSfxDefaultReverb);
}

// Le jeu ouvre un dialogue : si c'est celui d'un arbre, on le remplace par la première bulle.
static void QuandOnOuvreUnDialogue(uint16_t* textId, bool* depuisLaTable) {
    if (!JeuPret()) {
        return;
    }
    for (int i = 0; i < NB_ARBRES; i++) {
        if (gArbres[i].cible != 0 && gArbres[i].cible == *textId && gArbres[i].racine >= 0) {
            *textId = gNoeuds[gArbres[i].racine].id;
            return;
        }
    }
}

static void Tick() {
    if (!JeuPret()) {
        return;
    }
    MessageContext* m = &gPlayState->msgCtx;
    Player* link = GET_PLAYER(gPlayState);
    u8 etat = Message_GetState(m);

    // objets à donner : quand plus aucune bulle n'est ouverte
    if (!gDons.empty() && etat == TEXT_STATE_NONE && m->msgMode == MSGMODE_NONE &&
        !(link->stateFlags1 & (PLAYER_STATE1_TALKING | PLAYER_STATE1_GETTING_ITEM | PLAYER_STATE1_IN_ITEM_CS))) {
        GetItemEntry ge = ItemTableManager::Instance->RetrieveItemEntry(MOD_NONE, (uint16_t)gDons.front());
        if (GiveItemEntryWithoutActor(gPlayState, ge)) {
            gDons.pop_front();
        }
    }

    if (etat == TEXT_STATE_NONE) {
        gDernier = -1;
        return;
    }
    int n = TrouverNoeud(m->textId);
    if (n != gDernier) {                     // une nouvelle bulle de l'arbre vient de s'afficher
        gDernier = n;
        if (n >= 0) {
            Actions(gNoeuds[n].actions);
        }
    }
    if (n < 0 || gNoeuds[n].nbChoix == 0 || etat != TEXT_STATE_CHOICE) {
        return;
    }
    if (!Message_ShouldAdvance(gPlayState)) {
        return;
    }
    int k = m->choiceIndex;
    if (k < 0 || k >= gNoeuds[n].nbChoix) {
        k = 0;
    }
    const Rep& r = gNoeuds[n].reps[k];
    if (!Conditions(r.si)) {                 // condition pas remplie (ex. pas assez de rubis) : on repose la question
        JouerSon(NA_SE_SY_ERROR);
        Message_ContinueTextbox(gPlayState, gNoeuds[n].id);
        gDernier = n;                        // (ses actions ne sont pas refaites)
        return;
    }
    Actions(r.actions);
    if (r.vers >= 0) {
        Message_ContinueTextbox(gPlayState, gNoeuds[r.vers].id);
    } else {
        Message_CloseTextbox(gPlayState);
    }
    gDernier = -1;
}

static void EnregistrerDialogues() {
    static bool fait = false; // SoH peut appeler cette fonction plusieurs fois
    if (fait) {
        return;
    }
    fait = true;
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnOpenText>(QuandOnOuvreUnDialogue);
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnPlayerUpdate>(Tick);
}
static RegisterShipInitFunc initDialogues(EnregistrerDialogues);
