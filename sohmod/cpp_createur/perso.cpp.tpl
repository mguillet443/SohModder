// ============================================================================
//  FICHIER GÉNÉRÉ PAR SOHMODDER (onglet « Créer un personnage ») : NE PAS MODIFIER À LA MAIN.
//  Il est réécrit à chaque enregistrement. Tes scripts sont dans personnages_crees/<nom>.cpp.
//
//  Un seul acteur « SohModPerso » est ajouté au jeu. Son paramètre (params) est le numéro du personnage :
//  c'est lui qui choisit la ligne de la table gDefs ci-dessous. Dans les scènes, l'acteur a toujours le même
//  numéro (ACTOR_ID_MAX + 2), donc les scènes sauvegardées dans le mod marchent à chaque lancement.
// ============================================================================
#include "sohmod_perso_api.h"
#include "soh/ActorDB.h"
#include "soh/frame_interpolation.h" // pour OPEN_DISPS / CLOSE_DISPS en C++ (sinon : référence indéfinie à FrameInterpolation_...)
#include <cmath>
#include <cstring>

// l'acteur ajouté par SoH pour le mode « Ivan » est ACTOR_ID_MAX + 1 : le nôtre est le suivant
static_assert(ACTOR_ID_EXTRA_MAX == ACTOR_ID_MAX + 2, "SoH a changé ses numéros d'acteurs ajoutés : mets à jour SohModder");
// le numéro écrit dans les scènes par SohModder doit être celui-là
static_assert(ACTOR_ID_EXTRA_MAX == @@ID_ACTEUR@@, "Le numéro d'acteur utilisé par SohModder dans les scènes n'est pas le bon");

extern int gSohModMemoire[512];

enum {
    C_PARLER = 1, C_REGARDER = 2, C_HASARD = 4, C_SUIVRE = 8, C_DONNER = 16, C_ENNEMI = 32, C_ENCHAINER = 64,
};

struct AnimDef {
    const char* nom;
    const char* chemin;
};

struct DefPerso {
    const char* nom;
    int numero;                 // = params de l'acteur dans la scène
    const char* squelette;      // chemin d'un squelette du jeu (NULL si modèle fait dans Blender)
    int flex;                   // squelette « flex » (1) ou normal (0)
    const char* modele;         // display list faite dans Blender (NULL si squelette)
    float echelle;
    float ombre;                // rayon de l'ombre (0 = pas d'ombre)
    float rayon, hauteur;       // cylindre de collision
    unsigned comportements;
    float vitesse;
    int nbTextes;
    const unsigned short* textes;
    int objet;                  // objet donné (GI_...), 0 = aucun
    int pv;
    int degats;                 // en 1/16 de cœur
    int nbAnims;
    const AnimDef* anims;
    void (*apparait)(Perso*);
    void (*image)(Perso*);
    void (*parle)(Perso*);
    void (*meurt)(Perso*);
};

// ---------------------------------------------------------------- les scripts de l'utilisateur
@@DECLARATIONS@@

// ---------------------------------------------------------------- les personnages
@@TABLES@@

// ---------------------------------------------------------------- l'acteur
struct Perso {
    Actor actor;
    SkelAnime skel;
    ColliderCylinder col;
    const DefPerso* def;
    int parle;            // > 0 : une conversation est en cours (nombre d'images depuis le début)
    int dialogueForce;    // 1 si le script a choisi le dialogue pendant cette conversation
    int donnerGI;         // objet à donner dès que possible
    int minuteur;         // pour la marche au hasard
    int marche;           // marche au hasard : 1 = en train de marcher
    s16 dirHasard;
    int etatAnim;         // 0 repos, 1 marche, 2 parole (pour savoir quand changer d'animation)
    const char* animActuelle;
    float vitesseVoulue;
    s16 yawVoulu;
    int regarde;          // 1 : se tourne vers Link cette image
    int tourne;           // 1 : le script fait tourner le personnage
    int mort;
    float tailleScript;
};

static u8 sSegmentVide[16384] __attribute__((aligned(16))); // pour les squelettes qui attendent des textures (yeux...) en segment 8 à 11

static ColliderCylinderInit sColPNJ = {
    { COLTYPE_NONE, AT_NONE, AC_NONE, OC1_ON | OC1_TYPE_ALL, OC2_TYPE_2, COLSHAPE_CYLINDER },
    { ELEMTYPE_UNK0, { 0x00000000, 0x00, 0x00 }, { 0x00000000, 0x00, 0x00 }, TOUCH_NONE, BUMP_NONE, OCELEM_ON },
    { 20, 46, 0, { 0, 0, 0 } },
};

static ColliderCylinderInit sColEnnemi = {
    { COLTYPE_HIT0, AT_ON | AT_TYPE_ENEMY, AC_ON | AC_TYPE_PLAYER, OC1_ON | OC1_TYPE_ALL, OC2_TYPE_1, COLSHAPE_CYLINDER },
    { ELEMTYPE_UNK0, { 0xFFCFFFFF, 0x00, 0x08 }, { 0xFFCFFFFF, 0x00, 0x00 }, TOUCH_ON | TOUCH_SFX_NORMAL, BUMP_ON, OCELEM_ON },
    { 20, 46, 0, { 0, 0, 0 } },
};

static const char* CheminAnim(const DefPerso* d, const char* nom) {
    if (nom == NULL) {
        return NULL;
    }
    for (int i = 0; i < d->nbAnims; i++) {
        if (strcmp(d->anims[i].nom, nom) == 0) {
            return d->anims[i].chemin;
        }
    }
    return NULL;
}

static void ChangerAnim(Perso* p, const char* nom) {
    const DefPerso* d = p->def;
    const char* chemin = CheminAnim(d, nom);
    if (d->squelette == NULL || chemin == NULL) {
        return;
    }
    f32 derniere = Animation_GetLastFrame((void*)chemin);
    Animation_Change(&p->skel, (AnimationHeader*)chemin, 1.0f, 0.0f, derniere, ANIMMODE_LOOP, -6.0f);
    p->animActuelle = nom;
}

static int IndiceMemoire(Perso* p, int i) {
    return 256 + (p->def->numero & 63) * 4 + (i & 3);
}

static int TextId(Perso* p, int numero) {
    const DefPerso* d = p->def;
    if (d->nbTextes <= 0) {
        return 0;
    }
    int i = numero - 1;
    if (i < 0) {
        i = 0;
    }
    if (i >= d->nbTextes) {
        i = d->nbTextes - 1;
    }
    return d->textes[i];
}

static void Perso_Init(Actor* thisx, PlayState* play) {
    Perso* p = (Perso*)thisx;
    p->def = NULL;
    for (size_t i = 0; i < sizeof(gDefs) / sizeof(gDefs[0]); i++) {
        if (gDefs[i].numero == thisx->params) {
            p->def = &gDefs[i];
        }
    }
    if (p->def == NULL) {
        Actor_Kill(thisx); // numéro inconnu : ce personnage a été supprimé du mod
        return;
    }
    const DefPerso* d = p->def;
    Actor_SetScale(thisx, d->echelle);
    ActorShape_Init(&thisx->shape, 0.0f, d->ombre > 0.0f ? ActorShadow_DrawCircle : NULL, d->ombre);
    thisx->gravity = -1.0f;
    thisx->colChkInfo.mass = MASS_IMMOVABLE;
    thisx->colChkInfo.health = d->pv > 255 ? 255 : d->pv;
    thisx->colChkInfo.damage = 0;
    p->tailleScript = 1.0f;

    Collider_InitCylinder(play, &p->col);
    Collider_SetCylinder(play, &p->col, thisx, (d->comportements & C_ENNEMI) ? &sColEnnemi : &sColPNJ);
    p->col.dim.radius = (s16)d->rayon;
    p->col.dim.height = (s16)d->hauteur;
    p->col.dim.yShift = 0;
    if (d->comportements & C_ENNEMI) {
        p->col.info.toucher.damage = (u8)d->degats;
    }

    if (d->comportements & (C_PARLER | C_ENNEMI)) {
        thisx->flags |= ACTOR_FLAG_ATTENTION_ENABLED;
    }
    if (!(d->comportements & C_ENNEMI)) {
        thisx->flags |= ACTOR_FLAG_FRIENDLY;
    }
    Actor_SetFocus(thisx, d->hauteur);

    if (d->squelette != NULL) {
        const char* repos = CheminAnim(d, "repos");
        if (d->flex) {
            SkelAnime_InitFlex(play, &p->skel, (FlexSkeletonHeader*)d->squelette, (AnimationHeader*)repos, NULL, NULL, 0);
        } else {
            SkelAnime_Init(play, &p->skel, (SkeletonHeader*)d->squelette, (AnimationHeader*)repos, NULL, NULL, 0);
        }
        if (repos == NULL) { // pas d'animation : on met les articulations à zéro (sinon le squelette est tout tordu)
            memset(p->skel.jointTable, 0, p->skel.limbCount * sizeof(Vec3s));
            memset(p->skel.morphTable, 0, p->skel.limbCount * sizeof(Vec3s));
        }
        p->animActuelle = "repos";
    }

    // dialogue de départ : le premier, ou le suivant si on lui a déjà parlé et qu'il enchaîne
    int dejaParle = gSohModMemoire[IndiceMemoire(p, 0)];
    thisx->textId = TextId(p, (d->comportements & C_ENCHAINER) ? dejaParle + 1 : 1);
    if (d->apparait != NULL) {
        d->apparait(p);
    }
}

static void Perso_Destroy(Actor* thisx, PlayState* play) {
    Perso* p = (Perso*)thisx;
    if (p->def == NULL) {
        return;
    }
    Collider_DestroyCylinder(play, &p->col);
    if (p->def->squelette != NULL) {
        SkelAnime_Free(&p->skel, play);
    }
}

// Fin de la conversation : cadeau, dialogue suivant
static void FinConversation(Perso* p) {
    const DefPerso* d = p->def;
    p->parle = 0;
    if ((d->comportements & C_DONNER) && d->objet > 0 && gSohModMemoire[IndiceMemoire(p, 1)] == 0) {
        p->donnerGI = d->objet;
    }
    if ((d->comportements & C_ENCHAINER) && !p->dialogueForce) {
        p->actor.textId = TextId(p, gSohModMemoire[IndiceMemoire(p, 0)] + 1);
    }
}

static void Perso_Update(Actor* thisx, PlayState* play) {
    Perso* p = (Perso*)thisx;
    const DefPerso* d = p->def;
    Player* link = GET_PLAYER(play);
    if (d == NULL || link == NULL) {
        return;
    }
    if (d->squelette != NULL) {
        SkelAnime_Update(&p->skel);
    }

    // ---- ennemi : coup reçu
    if (d->comportements & C_ENNEMI) {
        if (p->col.base.acFlags & AC_HIT) {
            p->col.base.acFlags &= ~AC_HIT;
            Actor_ApplyDamage(thisx);
            Actor_SetColorFilter(thisx, 0x4000, 0xFF, 0, 8);
            thisx->colChkInfo.damage = 0;
        }
        if (thisx->colChkInfo.health == 0 && !p->mort) {
            p->mort = 1;
            if (d->meurt != NULL) {
                d->meurt(p);
            }
            Actor_Kill(thisx);
            return;
        }
    }

    p->vitesseVoulue = 0.0f;
    p->yawVoulu = thisx->shape.rot.y;
    p->regarde = 0;
    p->tourne = 0;
    int enBouge = 0;

    // ---- conversation
    if ((d->comportements & C_PARLER) && d->nbTextes > 0) {
        if (p->parle > 0) {
            p->parle++;
            p->regarde = 1;
            if (p->parle > 5 && (!(link->stateFlags1 & PLAYER_STATE1_TALKING) ||
                                 Message_GetState(&play->msgCtx) == TEXT_STATE_NONE)) {
                FinConversation(p);
            }
        } else if (Actor_ProcessTalkRequest(thisx, play)) {
            p->parle = 1;
            p->dialogueForce = 0;
            int* n = &gSohModMemoire[IndiceMemoire(p, 0)];
            (*n)++;
            if (d->parle != NULL) {
                d->parle(p);
            }
        } else {
            Actor_OfferTalk(thisx, play, d->rayon + 60.0f);
        }
    }

    // ---- cadeau
    if (p->donnerGI > 0 && p->parle == 0) {
        if (Actor_HasParent(thisx, play)) {
            thisx->parent = NULL;
            p->donnerGI = 0;
            gSohModMemoire[IndiceMemoire(p, 1)] = 1;
        } else {
            Actor_OfferGetItem(thisx, play, p->donnerGI, d->rayon + 60.0f, 100.0f);
        }
    }

    // ---- déplacements prévus
    if (p->parle == 0 && !p->mort) {
        if (d->comportements & C_ENNEMI) {
            if (thisx->xzDistToPlayer < 500.0f && thisx->xzDistToPlayer > d->rayon + 10.0f) {
                p->yawVoulu = thisx->yawTowardsPlayer;
                p->vitesseVoulue = d->vitesse;
                enBouge = 1;
            } else {
                p->regarde = 1;
            }
        } else if (d->comportements & C_SUIVRE) {
            if (thisx->xzDistToPlayer > d->rayon + 50.0f) {
                p->yawVoulu = thisx->yawTowardsPlayer;
                p->vitesseVoulue = d->vitesse;
                enBouge = 1;
            } else if (d->comportements & C_REGARDER) {
                p->regarde = 1;
            }
        } else if (d->comportements & C_HASARD) {
            if ((thisx->bgCheckFlags & 8) && p->marche) { // un mur : on s'arrête
                p->minuteur = 0;
            }
            if (p->minuteur <= 0) {
                if (p->marche) {
                    p->marche = 0;
                    p->minuteur = 40 + (int)(Rand_ZeroOne() * 80.0f);
                } else {
                    Vec3f maison = thisx->home.pos;
                    p->marche = 1;
                    p->minuteur = 40 + (int)(Rand_ZeroOne() * 60.0f);
                    // direction au hasard, ou vers le point de départ si on s'en est trop éloigné
                    p->dirHasard = Actor_WorldDistXZToPoint(thisx, &maison) > 200.0f
                                       ? Actor_WorldYawTowardPoint(thisx, &maison)
                                       : (s16)(Rand_ZeroOne() * 65535.0f);
                }
            }
            p->minuteur--;
            if (p->marche) {
                p->yawVoulu = p->dirHasard;
                p->vitesseVoulue = d->vitesse;
            }
        } else if ((d->comportements & C_REGARDER) && thisx->xzDistToPlayer < 250.0f) {
            p->regarde = 1;
        }
    }

    // ---- le script de l'utilisateur, à chaque image (il peut changer tout ça)
    if (d->image != NULL) {
        d->image(p);
    }

    // ---- mouvement
    if (p->vitesseVoulue > 0.0f) {
        thisx->world.rot.y = p->yawVoulu;
        enBouge = 1;
    } else {
        enBouge = 0;
    }
    thisx->speedXZ = p->vitesseVoulue;
    if (p->regarde || p->parle > 0) {
        Math_SmoothStepToS(&thisx->shape.rot.y, thisx->yawTowardsPlayer, 4, 0x1000, 0x100);
    } else if (enBouge) {
        Math_SmoothStepToS(&thisx->shape.rot.y, thisx->world.rot.y, 4, 0x1000, 0x100);
    }
    Actor_MoveXZGravity(thisx);
    Actor_UpdateBgCheckInfo(play, thisx, 20.0f, d->rayon, 0.0f, 5);

    // ---- animation : on change quand l'état change (repos / marche / parole). Celle que le script lance
    //      avec jouer_animation reste jusqu'au prochain changement d'état.
    if (d->squelette != NULL) {
        int etat = p->parle > 0 ? 2 : (enBouge ? 1 : 0);
        if (etat != p->etatAnim) {
            p->etatAnim = etat;
            const char* nom = etat == 2 ? "parole" : (etat == 1 ? "marche" : "repos");
            ChangerAnim(p, CheminAnim(d, nom) != NULL ? nom : "repos");
        }
    }

    // ---- collisions
    Collider_UpdateCylinder(thisx, &p->col);
    CollisionCheck_SetOC(play, &play->colChkCtx, &p->col.base);
    if (d->comportements & C_ENNEMI) {
        CollisionCheck_SetAC(play, &play->colChkCtx, &p->col.base);
        CollisionCheck_SetAT(play, &play->colChkCtx, &p->col.base);
    }
    Actor_SetFocus(thisx, d->hauteur * p->tailleScript);
}

static void Perso_Draw(Actor* thisx, PlayState* play) {
    Perso* p = (Perso*)thisx;
    const DefPerso* d = p->def;
    if (d == NULL) {
        return;
    }
    OPEN_DISPS(play->state.gfxCtx);
    Gfx_SetupDL_25Opa(play->state.gfxCtx);
    for (int s = 8; s <= 11; s++) {
        gSPSegment(POLY_OPA_DISP++, s, sSegmentVide);
    }
    CLOSE_DISPS();
    if (d->squelette != NULL) {
        if (d->flex) {
            SkelAnime_DrawFlexOpa(play, p->skel.skeleton, p->skel.jointTable, p->skel.dListCount, NULL, NULL, p);
        } else {
            SkelAnime_DrawOpa(play, p->skel.skeleton, p->skel.jointTable, NULL, NULL, p);
        }
    } else if (d->modele != NULL) {
        Gfx_DrawDListOpa(play, (Gfx*)d->modele);
    }
}

static void EnregistrerActeur() {
    static bool fait = false; // SoH peut appeler cette fonction plusieurs fois : on n'ajoute l'acteur qu'une fois
    if (fait) {
        return;
    }
    fait = true;
    ActorDBInit e;
    e.name = "SohModPerso";
    e.desc = "Personnage créé avec SohModder";
    e.id = ACTOR_ID_EXTRA_MAX;       // numéro fixe : c'est celui qu'on écrit dans les scènes
    e.category = ACTORCAT_NPC;
    e.flags = 0;
    e.objectId = OBJECT_GAMEPLAY_KEEP; // toujours chargé : l'acteur ne dépend d'aucun objet
    e.instanceSize = sizeof(Perso);
    e.init = (ActorFunc)Perso_Init;
    e.destroy = (ActorFunc)Perso_Destroy;
    e.update = (ActorFunc)Perso_Update;
    e.draw = (ActorFunc)Perso_Draw;
    e.reset = nullptr;
    ActorDB::Instance->AddEntry(e);
}
static RegisterShipInitFunc initActeur(EnregistrerActeur);

// ---------------------------------------------------------------- l'API française (voir sohmod_perso_api.h)
float distance_link(Perso* moi) { return moi->actor.xzDistToPlayer; }
void regarder_link(Perso* moi) { moi->regarde = 1; }

void dire(Perso* moi, int numero) {
    int id = TextId(moi, numero);
    if (id == 0) {
        return;
    }
    if (moi->parle > 0 && gPlayState != NULL) {
        Message_ContinueTextbox(gPlayState, (u16)id);
        moi->dialogueForce = 1;
    } else {
        moi->actor.textId = id;
        moi->dialogueForce = 1;
    }
}

int fois_parle(Perso* moi) { return gSohModMemoire[IndiceMemoire(moi, 0)]; }
void donner(Perso* moi, int objet) { moi->donnerGI = objet; }

void aller_vers_link(Perso* moi, float vitesse) {
    moi->yawVoulu = moi->actor.yawTowardsPlayer;
    moi->vitesseVoulue = vitesse;
}
void aller_vers(Perso* moi, float x, float z, float vitesse) {
    Vec3f cible = { x, moi->actor.world.pos.y, z };
    moi->yawVoulu = Actor_WorldYawTowardPoint(&moi->actor, &cible);
    moi->vitesseVoulue = vitesse;
}
void arreter(Perso* moi) { moi->vitesseVoulue = 0.0f; }
void tourner(Perso* moi, float degres) { moi->actor.shape.rot.y += (s16)(degres * 65536.0f / 360.0f); }
void placer(Perso* moi, float x, float y, float z) {
    moi->actor.world.pos.x = x;
    moi->actor.world.pos.y = y;
    moi->actor.world.pos.z = z;
}
float position_x(Perso* moi) { return moi->actor.world.pos.x; }
float position_y(Perso* moi) { return moi->actor.world.pos.y; }
float position_z(Perso* moi) { return moi->actor.world.pos.z; }
void changer_taille(Perso* moi, float taille) {
    moi->tailleScript = taille;
    Actor_SetScale(&moi->actor, moi->def->echelle * taille);
}

void jouer_animation(Perso* moi, const char* nom) {
    ChangerAnim(moi, nom);
}
void jouer_son(Perso* moi, int son) { Audio_PlayActorSound2(&moi->actor, (u16)son); }
int vie(Perso* moi) { return moi->actor.colChkInfo.health; }
void mettre_vie(Perso* moi, int pv) { moi->actor.colChkInfo.health = pv < 0 ? 0 : (pv > 255 ? 255 : pv); }
void disparaitre(Perso* moi) { Actor_Kill(&moi->actor); }
int memoire(Perso* moi, int c) { return gSohModMemoire[IndiceMemoire(moi, c)]; }
void mettre_memoire(Perso* moi, int c, int v) { gSohModMemoire[IndiceMemoire(moi, c)] = v; }
