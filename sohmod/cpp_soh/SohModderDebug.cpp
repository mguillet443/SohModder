// SohModder : lancement en debug à un endroit et un niveau d'avancement choisis.
// Si le fichier <dossier de SoH>/sohmod_debug.json existe au démarrage, on saute l'écran titre et on démarre
// directement la partie décrite dedans :
//   { "entree": 238, "age": "enfant", "niveau": 1, "heure": 12, "outils_dev": true }
// SohModder écrit ce fichier pour « Lancer en debug » et l'efface pour un lancement normal.

#include <libultraship/bridge/consolevariablebridge.h>
#include <libultraship/libultraship.h>
#include <nlohmann/json.hpp>

#include <filesystem>
#include <fstream>

#include "soh/Enhancements/game-interactor/GameInteractor.h"
#include "soh/Enhancements/game-interactor/GameInteractor_Hooks.h"
#include "soh/ShipInit.hpp"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
void Sram_InitDebugSave(void);
void Sram_InitNewSave(void);
}

static void Donner(InventorySlot slot, ItemID item, int munitions = -1) {
    gSaveContext.inventory.items[slot] = item;
    if (munitions >= 0) {
        gSaveContext.inventory.ammo[slot] = munitions;
    }
}

static void Equipement(EquipmentType type, int inv) {
    gSaveContext.inventory.equipment |= OWNED_EQUIP_FLAG(type, inv);
}

static void Quete(QuestItem q) {
    gSaveContext.inventory.questItems |= 1 << q;
}

// Niveaux d'avancement (cumulatifs) :
// 0 tout début, 1 épée et bouclier, 2 trois pierres, 3 adulte (début), 4 fin du jeu (sauvegarde debug complète)
static void AppliquerNiveau(int niveau) {
    if (niveau >= 4) {
        return; // Sram_InitDebugSave a déjà tout donné
    }
    if (niveau >= 1) {
        Equipement(EQUIP_TYPE_SWORD, EQUIP_INV_SWORD_KOKIRI);
        Equipement(EQUIP_TYPE_SHIELD, EQUIP_INV_SHIELD_DEKU);
        Inventory_ChangeEquipment(EQUIP_TYPE_SWORD, EQUIP_VALUE_SWORD_KOKIRI);
        Inventory_ChangeEquipment(EQUIP_TYPE_SHIELD, EQUIP_VALUE_SHIELD_DEKU);
        gSaveContext.equips.buttonItems[0] = ITEM_SWORD_KOKIRI;
        Donner(SLOT_STICK, ITEM_STICK, 10);
        Donner(SLOT_NUT, ITEM_NUT, 20);
        Donner(SLOT_SLINGSHOT, ITEM_SLINGSHOT, 30);
        Inventory_ChangeUpgrade(UPG_BULLET_BAG, 1);
        Inventory_ChangeUpgrade(UPG_STICKS, 1);
        Inventory_ChangeUpgrade(UPG_NUTS, 1);
        gSaveContext.healthCapacity = gSaveContext.health = 4 * 0x10;
        SET_EVENTCHKINF(EVENTCHKINF_SHOWED_MIDO_SWORD_SHIELD);
        SET_EVENTCHKINF(EVENTCHKINF_FIRST_SPOKE_TO_MIDO);
    }
    if (niveau >= 2) {
        Donner(SLOT_OCARINA, ITEM_OCARINA_FAIRY);
        Donner(SLOT_BOMB, ITEM_BOMB, 20);
        Donner(SLOT_BOOMERANG, ITEM_BOOMERANG);
        Inventory_ChangeUpgrade(UPG_BOMB_BAG, 1);
        Quete(QUEST_KOKIRI_EMERALD);
        Quete(QUEST_GORON_RUBY);
        Quete(QUEST_ZORA_SAPPHIRE);
        Quete(QUEST_SONG_LULLABY);
        Quete(QUEST_SONG_SARIA);
        Quete(QUEST_SONG_EPONA);
        gSaveContext.healthCapacity = gSaveContext.health = 6 * 0x10;
        gSaveContext.isMagicAcquired = true;
        gSaveContext.magicLevel = 1;
        gSaveContext.magic = 0x30;
        SET_EVENTCHKINF(EVENTCHKINF_OBTAINED_KOKIRI_EMERALD_DEKU_TREE_DEAD);
        SET_EVENTCHKINF(EVENTCHKINF_OBTAINED_ZELDAS_LETTER);
        SET_EVENTCHKINF(EVENTCHKINF_LEARNED_ZELDAS_LULLABY);
    }
    if (niveau >= 3) {
        Donner(SLOT_OCARINA, ITEM_OCARINA_TIME);
        Donner(SLOT_HOOKSHOT, ITEM_HOOKSHOT);
        Donner(SLOT_BOW, ITEM_BOW, 30);
        Inventory_ChangeUpgrade(UPG_QUIVER, 1);
        Equipement(EQUIP_TYPE_SWORD, EQUIP_INV_SWORD_MASTER);
        Equipement(EQUIP_TYPE_SHIELD, EQUIP_INV_SHIELD_HYLIAN);
        Quete(QUEST_SONG_TIME);
        Quete(QUEST_MEDALLION_LIGHT);
        gSaveContext.healthCapacity = gSaveContext.health = 8 * 0x10;
        SET_EVENTCHKINF(EVENTCHKINF_OPENED_THE_DOOR_OF_TIME);
        SET_EVENTCHKINF(EVENTCHKINF_PULLED_MASTER_SWORD_FROM_PEDESTAL);
        SET_EVENTCHKINF(EVENTCHKINF_TIME_TRAVELED_TO_ADULT);
        SET_EVENTCHKINF(EVENTCHKINF_ZELDA_FLED_HYRULE_CASTLE);
    }
}

static void DemarrerEnDebug(void* gameState, const nlohmann::json& cfg) {
    int niveau = cfg.value("niveau", 0);
    bool adulte = cfg.value("age", std::string("enfant")) == "adulte";

    gSaveContext.gameMode = GAMEMODE_NORMAL;
    gSaveContext.fileNum = 0xFE;
    if (niveau >= 4) {
        Sram_InitDebugSave();
    } else {
        Sram_InitNewSave();
    }
    gSaveContext.fileNum = 0xFF; // partie temporaire : rien n'est sauvegardé tant qu'on ne choisit pas un fichier
    AppliquerNiveau(niveau);

    // l'adulte garde son épée de légende et son bouclier hylien équipés
    gSaveContext.linkAge = adulte ? LINK_AGE_ADULT : LINK_AGE_CHILD;
    if (adulte && niveau >= 3) {
        Inventory_ChangeEquipment(EQUIP_TYPE_SWORD, EQUIP_VALUE_SWORD_MASTER);
        Inventory_ChangeEquipment(EQUIP_TYPE_SHIELD, EQUIP_VALUE_SHIELD_HYLIAN);
        gSaveContext.equips.buttonItems[0] = ITEM_SWORD_MASTER;
    }
    int heure = cfg.value("heure", 12);
    gSaveContext.skyboxTime = gSaveContext.dayTime = (u16)(heure * 0x10000 / 24);
    gSaveContext.nightFlag = (heure < 6 || heure >= 18) ? 1 : 0;
    gSaveContext.sceneLayer = 0;
    gSaveContext.cutsceneIndex = 0;
    gSaveContext.respawnFlag = 0;
    for (int i = 0; i < ARRAY_COUNT(gSaveContext.buttonStatus); i++) {
        gSaveContext.buttonStatus[i] = BTN_ENABLED;
    }
    gSaveContext.nextHudVisibilityMode = gSaveContext.hudVisibilityMode = gSaveContext.hudVisibilityModeTimer = 0;
    gSaveContext.forceRisingButtonAlphas = 0;
    gSaveContext.entranceIndex = cfg.value("entree", 0xEE);
    gSaveContext.seqId = (u8)NA_BGM_DISABLED;
    gSaveContext.natureAmbienceId = 0xFF;
    gSaveContext.showTitleCard = true;
    gWeatherMode = 0;
    if (cfg.value("outils_dev", true)) {
        CVarSetInteger(CVAR_DEVELOPER_TOOLS("DebugEnabled"), 1);
    }
    GameState* state = (GameState*)gameState;
    state->running = false;
    SET_NEXT_GAMESTATE(state, Play_Init, PlayState);
    GameInteractor_ExecuteOnLoadGame(gSaveContext.fileNum);
}

static void RegisterSohModderDebug() {
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnZTitleUpdate>([](void* gameState) {
        static bool fait = false;
        if (fait) {
            return;
        }
        fait = true;
        std::string chemin = Ship::Context::LocateFileAcrossAppDirs("sohmod_debug.json");
        if (!std::filesystem::exists(chemin)) {
            return;
        }
        try {
            std::ifstream f(chemin);
            nlohmann::json cfg = nlohmann::json::parse(f);
            SPDLOG_INFO("[SohModder] démarrage en debug : {}", cfg.dump());
            DemarrerEnDebug(gameState, cfg);
        } catch (const std::exception& e) {
            SPDLOG_ERROR("[SohModder] sohmod_debug.json illisible : {}", e.what());
        }
    });
}

static RegisterShipInitFunc initSohModderDebug(RegisterSohModderDebug);
