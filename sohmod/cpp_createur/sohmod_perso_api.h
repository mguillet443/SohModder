#pragma once
// ============================================================================
//  API SohModder pour les scripts de personnages (en français).
//  FICHIER GÉNÉRÉ PAR SOHMODDER : il est réécrit à chaque enregistrement, ne le modifie pas.
//
//  Deux sortes de personnages :
//   - Perso* moi : un personnage que tu as créé (onglet « Créer un personnage »)
//   - Actor* moi : un personnage du jeu auquel tu as ajouté un script (onglet « Personnages »)
//  Les fonctions qui ont le même nom marchent pour les deux.
// ============================================================================
#include "soh/Enhancements/game-interactor/GameInteractor.h"
#include "soh/ShipInit.hpp"

extern "C" {
#include "functions.h"
#include "variables.h"
#include "macros.h"
extern PlayState* gPlayState;
}

struct Perso; // le personnage créé avec SohModder (on n'a pas besoin de savoir ce qu'il y a dedans)

// ---------------------------------------------------------------- les drapeaux (mémoire du jeu, gardée dans la sauvegarde)
// Un drapeau = une case « oui / non » numérotée de 0 à 255. Tous les scripts se partagent les mêmes numéros :
// choisis des numéros différents pour des choses différentes !
bool drapeau(int numero);
void mettre_drapeau(int numero, bool valeur = true);

// ---------------------------------------------------------------- Link
float distance_link(Perso* moi);                 // distance entre le personnage et Link (en unités du jeu ; 100 = environ 1 mètre)
void  regarder_link(Perso* moi);                 // le personnage se tourne vers Link (à appeler à chaque image)

// ---------------------------------------------------------------- parler
void dire(Perso* moi, int numero_du_dialogue);   // 1 = premier dialogue de la liste, 2 = deuxième...
                                                 // Pendant quand_on_lui_parle : remplace le dialogue qui s'ouvre.
                                                 // Ailleurs : choisit le dialogue de la prochaine conversation.
int  fois_parle(Perso* moi);                     // combien de fois Link lui a parlé (garde en mémoire dans la sauvegarde)
void donner(Perso* moi, int objet);              // donne un objet à Link (numéro GI_..., ex. GI_RUPEE_BLUE)

// ---------------------------------------------------------------- bouger
void aller_vers_link(Perso* moi, float vitesse); // avance vers Link (à appeler à chaque image ; vitesse 1 = lent, 4 = rapide)
void aller_vers(Perso* moi, float x, float z, float vitesse);
void arreter(Perso* moi);                        // ne bouge plus
void tourner(Perso* moi, float degres);          // tourne sur lui-même
void placer(Perso* moi, float x, float y, float z); // téléporte le personnage
float position_x(Perso* moi);
float position_y(Perso* moi);
float position_z(Perso* moi);
void changer_taille(Perso* moi, float taille);   // 1 = taille choisie dans l'onglet

// ---------------------------------------------------------------- animations, sons, vie
void jouer_animation(Perso* moi, const char* nom); // le nom donné dans l'onglet : "repos", "marche", "parole", "mort"...
void jouer_son(Perso* moi, int son);             // numéro NA_SE_...
int  vie(Perso* moi);                            // points de vie
void mettre_vie(Perso* moi, int pv);
void disparaitre(Perso* moi);                    // le personnage disparaît
int  memoire(Perso* moi, int case_);             // 4 petites cases de mémoire (0 à 3) qui restent dans la sauvegarde
void mettre_memoire(Perso* moi, int case_, int valeur); // (la case 0 compte les paroles, la case 1 le cadeau déjà donné)

// ---------------------------------------------------------------- pour les personnages du jeu (Actor* moi)
// (même idée, avec un numéro de dialogue du jeu : le même que dans l'onglet Textes)
static inline float distance_link(Actor* moi) { return moi->xzDistToPlayer; }
static inline void  regarder_link(Actor* moi) {
    Math_SmoothStepToS(&moi->shape.rot.y, moi->yawTowardsPlayer, 4, 0x1000, 0x100);
}
static inline void dire(Actor* moi, int message) {
    if (gPlayState != NULL) {
        Message_ContinueTextbox(gPlayState, (u16)message); // remplace le dialogue qui vient de s'ouvrir
    }
}
static inline void aller_vers_link(Actor* moi, float vitesse) {
    moi->world.rot.y = moi->yawTowardsPlayer;
    moi->speedXZ = vitesse;
    Actor_MoveXZGravity(moi);
}
static inline void arreter(Actor* moi) { moi->speedXZ = 0.0f; }
static inline void disparaitre(Actor* moi) { Actor_Kill(moi); }
static inline void placer(Actor* moi, float x, float y, float z) {
    moi->world.pos.x = x; moi->world.pos.y = y; moi->world.pos.z = z;
}
static inline float position_x(Actor* moi) { return moi->world.pos.x; }
static inline float position_y(Actor* moi) { return moi->world.pos.y; }
static inline float position_z(Actor* moi) { return moi->world.pos.z; }
static inline void changer_taille(Actor* moi, float taille) { Actor_SetScale(moi, 0.01f * taille); }
static inline void jouer_son(Actor* moi, int son) { Audio_PlayActorSound2(moi, (u16)son); }
