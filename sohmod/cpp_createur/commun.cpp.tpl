// ============================================================================
//  FICHIER GÉNÉRÉ PAR SOHMODDER : NE PAS MODIFIER À LA MAIN.
//  La « mémoire » des scripts : 512 cases gardées dans la sauvegarde du jeu (section « sohmod »).
//    cases 0 à 255   : les drapeaux (drapeau / mettre_drapeau)
//    cases 256 à 511 : 4 cases par personnage créé (fois_parle, cadeau donné...)
// ============================================================================
#include "sohmod_perso_api.h"
#include "soh/SaveManager.h"
#include <cstring>

int gSohModMemoire[512];

static void MemoireInit(bool estDebug) {
    memset(gSohModMemoire, 0, sizeof(gSohModMemoire));
}

static void MemoireCharger() {
    SaveManager::Instance->LoadArray("memoire", 512, [](size_t i) {
        int v = 0;
        SaveManager::Instance->LoadData("", v);
        gSohModMemoire[i] = v;
    });
}

static void MemoireSauver(const SaveContext& saveContext, int sectionID, bool fullSave) {
    SaveManager::Instance->SaveArray("memoire", 512, [](size_t i) {
        SaveManager::Instance->SaveData("", gSohModMemoire[i]);
    });
}

bool drapeau(int numero) {
    return numero >= 0 && numero < 256 && gSohModMemoire[numero] != 0;
}

void mettre_drapeau(int numero, bool valeur) {
    if (numero >= 0 && numero < 256) {
        gSohModMemoire[numero] = valeur ? 1 : 0;
    }
}

static void EnregistrerMemoire() {
    static bool fait = false; // cette fonction peut être appelée plusieurs fois par SoH
    if (fait) {
        return;
    }
    fait = true;
    SaveManager::Instance->AddInitFunction(MemoireInit);
    SaveManager::Instance->AddLoadFunction("sohmod", 1, MemoireCharger);
    SaveManager::Instance->AddSaveFunction("sohmod", 1, MemoireSauver, true, SECTION_PARENT_NONE);
}
static RegisterShipInitFunc initMemoire(EnregistrerMemoire);
