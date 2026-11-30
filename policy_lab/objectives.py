"""Read-only, event-grounded Gold League measurement for policy search.

Source of truth is the matching local pret/pokegold disassembly:
* maps/{Wills,Kogas,Brunos,Karens}Room.asm set their win flag after battle.
* maps/IndigoPlateauPokecenter1F.asm clears all five League win flags.
* maps/LancesRoom.asm sets Lance's flag after battle and leads to Hall of Fame.
* maps/HallOfFame.asm sets EVENT_BEAT_ELITE_FOUR during the induction script.
* engine/events/halloffame.asm sets status bit 6 and increments wHallOfFameCount.

Thus a lone EVENT_BEAT_ELITE_FOUR, high reward, map visit, or preloaded completed
save is insufficient. We observe ordered trainer battles/win transitions, then
the Hall of Fame room, script event, status bit, and newly increased entry count.
No function in this module writes to emulator RAM or sends game input.
"""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
import re
from typing import Any

from gold_env import EVENTS, ROOT

GAMEBOY_FPS = 4194304 / 70224
LEAGUE = (
    ("will", "EVENT_BEAT_ELITE_4_WILL", "WILLS_ROOM"),
    ("koga", "EVENT_BEAT_ELITE_4_KOGA", "KOGAS_ROOM"),
    ("bruno", "EVENT_BEAT_ELITE_4_BRUNO", "BRUNOS_ROOM"),
    ("karen", "EVENT_BEAT_ELITE_4_KAREN", "KARENS_ROOM"),
    ("lance", "EVENT_BEAT_CHAMPION_LANCE", "LANCES_ROOM"),
)
EARLY_EVENTS = {
    "starter": "EVENT_GOT_A_POKEMON_FROM_ELM",
    "egg_received": "EVENT_GOT_MYSTERY_EGG_FROM_MR_POKEMON",
    "egg_delivered": "EVENT_GAVE_MYSTERY_EGG_TO_ELM",
}
STORY_EVENTS = {
    "togepi_egg_received": "EVENT_GOT_TOGEPI_EGG_FROM_ELMS_AIDE",
    "slowpoke_well_cleared": "EVENT_CLEARED_SLOWPOKE_WELL",
    "cut_obtained": "EVENT_GOT_HM01_CUT",
    "squirtbottle_obtained": "EVENT_GOT_SQUIRTBOTTLE",
    "sudowoodo_fought": "EVENT_FOUGHT_SUDOWOODO",
    "surf_obtained": "EVENT_GOT_HM03_SURF",
    "good_rod_obtained": "EVENT_GOT_GOOD_ROD",
    "strength_obtained": "EVENT_GOT_HM04_STRENGTH",
    "amphy_medicine_requested": "EVENT_JASMINE_EXPLAINED_AMPHYS_SICKNESS",
    "secretpotion_received": "EVENT_GOT_SECRETPOTION_FROM_PHARMACY",
    "jasmine_returned_to_gym": "EVENT_JASMINE_RETURNED_TO_GYM",
    "fly_obtained": "EVENT_GOT_HM02_FLY",
    "lance_help_agreed": "EVENT_DECIDED_TO_HELP_LANCE",
    "hideout_password_slowpoketail": "EVENT_LEARNED_SLOWPOKETAIL",
    "hideout_password_raticate_tail": "EVENT_LEARNED_RATICATE_TAIL",
    "hideout_password_hail_giovanni": "EVENT_LEARNED_HAIL_GIOVANNI",
    "hideout_office_opened": "EVENT_OPENED_DOOR_TO_GIOVANNIS_OFFICE",
    "hideout_transmitter_opened": "EVENT_OPENED_DOOR_TO_ROCKET_HIDEOUT_TRANSMITTER",
    "rocket_hideout_cleared": "EVENT_CLEARED_ROCKET_HIDEOUT",
    "whirlpool_obtained": "EVENT_GOT_HM06_WHIRLPOOL",
    "basement_key_received": "EVENT_BEAT_ROCKET_EXECUTIVEM_3",
    "underground_basement_opened": "EVENT_USED_BASEMENT_KEY",
    "card_key_received": "EVENT_RECEIVED_CARD_KEY",
    "radio_tower_card_door_opened": "EVENT_USED_THE_CARD_KEY_IN_THE_RADIO_TOWER",
    "radio_tower_cleared": "EVENT_CLEARED_RADIO_TOWER",
    "waterfall_obtained": "EVENT_GOT_HM07_WATERFALL",
    "dragon_fang_received": "EVENT_DRAGONS_DEN_B1F_DRAGON_FANG",
}
RADIO_TRAINERS = {
    "radio_tower_fake_director_defeated": ("RADIO_TOWER_5F", 0x33, 3, "EVENT_BEAT_ROCKET_EXECUTIVEM_3"),
    "underground_rival_defeated": ("GOLDENROD_UNDERGROUND_SWITCH_ROOM_ENTRANCES", 0x09, None,
                                    "EVENT_RIVAL_GOLDENROD_UNDERGROUND"),
    "radio_tower_final_executive_defeated": ("RADIO_TOWER_5F", 0x33, 1, "EVENT_BEAT_ROCKET_EXECUTIVEM_1"),
}
STORY_TRAINERS = {**RADIO_TRAINERS,
                  "clair_defeated": ("BLACKTHORN_GYM_1F", 8, 1, "EVENT_BEAT_CLAIR")}
# Gold UndergroundRivalBattleScript selects the opponent from our starter.
RIVAL_STARTERS = {"EVENT_GOT_TOTODILE_FROM_ELM": 10,
                  "EVENT_GOT_CHIKORITA_FROM_ELM": 11,
                  "EVENT_GOT_CYNDAQUIL_FROM_ELM": 12}
# Gold InitializeEventsScript sets these as initial open-door/hidden-NPC state,
# not earned progress (engine/events/std_scripts.asm:461/464). Takeover closes
# the door; rival appearance clears its hide flag before the scripted battle.
# Only these source-verified defaults are allowed, and earning their milestone
# later requires observing the flag clear within the uninterrupted run.
INITIAL_NON_PROGRESS_FLAGS = frozenset((
    "EVENT_USED_THE_CARD_KEY_IN_THE_RADIO_TOWER", "EVENT_RIVAL_GOLDENROD_UNDERGROUND"))
ELECTRODE_EVENTS = tuple(f"EVENT_TEAM_ROCKET_BASE_B2F_ELECTRODE_{i}" for i in range(1, 4))
ELECTRODE_MILESTONES = tuple(f"hideout_electrode_{i}_resolved" for i in range(1, 4))
RED_GYARADOS_EVENT = "EVENT_LAKE_OF_RAGE_RED_GYARADOS"
DERIVED_STORY_MILESTONES = ("surf_learned", "surf_used", "strength_learned",
                            "whirlpool_learned", "whirlpool_used", "waterfall_learned", "waterfall_used",
                            "rising_badge_earned", "red_gyarados_resolved", "red_gyarados_caught") + ELECTRODE_MILESTONES + tuple(STORY_TRAINERS)
STORY_MILESTONES = tuple(STORY_EVENTS) + DERIVED_STORY_MILESTONES

# Matching Gold sources: constants/{ram,move,pokemon}_constants.asm;
# engine/events/overworld.asm:CheckPartyMove/TrySurfOW; home/map_objects.asm:
# GetTilePermission masks CollisionPermissionTable to its low nibble. These
# are exactly its WATER_TILE entries, including water with the TALK flag.
SURF_MOVE = 57
STRENGTH_MOVE = 70
WHIRLPOOL_MOVE = 250
WATERFALL_MOVE = 127
GLACIER_BADGE_MASK = 1 << 6
RISING_BADGE_MASK = 1 << 7
DRAGON_FANG_ITEM = 0x90
HM07_ITEM = 0xf9
WATERFALL_COLLISIONS = frozenset((0x33, 0x3b))
# constants/item_constants.asm:75 and item_data_constants.asm:49;
# ram/wram.asm:2512-2513 and engine/items/items.asm:ReceiveKeyItem.
# This pocket is a count plus flat IDs and an FF terminator, not ID/quantity pairs.
SECRETPOTION_ITEM = 0x43
BASEMENT_KEY_ITEM = 0x85
CARD_KEY_ITEM = 0x7f
MAX_KEY_ITEMS = 25
SURF_PLAYER_STATES = frozenset((4, 8))
FOG_BADGE_MASK = 1 << 3
PLAIN_BADGE_MASK = 1 << 2
# RAM bit order, not the order in which a route chooses to defeat leaders.
# Gold constants/ram_constants.asm:wJohtoBadges places Mineral before Storm.
JOHTO_BADGE_NAMES = ("zephyr", "hive", "plain", "fog", "mineral", "storm", "glacier", "rising")
WATER_COLLISIONS = frozenset((*range(0x20, 0x23), *range(0x24, 0x27),
                              *range(0x28, 0x2b), *range(0x2c, 0x2f),
                              *range(0x30, 0x40), *range(0xc0, 0xd0)))
GYM_EVENTS = {
    name: "EVENT_BEAT_" + name.upper()
    for name in ("falkner", "bugsy", "whitney", "morty", "chuck", "jasmine", "pryce", "clair")
}
TRACKED_EVENTS = tuple(dict.fromkeys(
    list(EARLY_EVENTS.values()) + list(STORY_EVENTS.values()) + list(GYM_EVENTS.values())
    + [row[1] for row in LEAGUE] + ["EVENT_BEAT_ELITE_FOUR"]
    + [RED_GYARADOS_EVENT] + list(ELECTRODE_EVENTS)
    + [row[3] for row in RADIO_TRAINERS.values()] + list(RIVAL_STARTERS)
))
for _event in TRACKED_EVENTS:
    if _event not in EVENTS:
        raise RuntimeError(f"Required Gold event is absent from the matching source: {_event}")


@lru_cache(None)
def _source_terrain(map_name):
    """Decode immutable Gold terrain independently of navigation/controller code.

    Unknown/shared-layout maps or malformed source fail closed. Runtime tile
    collision alone is insufficient: it can already describe destination water
    while the player's coordinate still describes the departing shore tile.
    """
    source = ROOT / "vendor/pokegold"
    try:
        dimensions = re.search(r"^\s*map_const\s+" + re.escape(map_name)
                               + r",\s*(\d+),\s*(\d+)",
                               (source / "constants/map_constants.asm").read_text(), re.M)
        attributes = re.search(r"^\s*map_attributes\s+(\w+),\s*"
                               + re.escape(map_name) + r",",
                               (source / "data/maps/attributes.asm").read_text(), re.M)
        if not dimensions or not attributes:
            return None
        width, height = map(int, dimensions.groups())
        stem = attributes.group(1)
        tileset = re.search(r"^\s*map\s+" + re.escape(stem) + r",\s*TILESET_(\w+),",
                            (source / "data/maps/maps.asm").read_text(), re.M)
        if not tileset:
            return None
        constants = {name: int(value, 16) for name, value in re.findall(
            r"^DEF COLL_(\w+)\s+EQU \$([0-9a-fA-F]+)",
            (source / "constants/collision_constants.asm").read_text(), re.M)}
        entries = []
        for line in (source / f"data/tilesets/{tileset.group(1).lower()}_collision.asm").read_text().splitlines():
            code = line.split(";", 1)[0].strip()
            if code.startswith("tilecoll "):
                values = tuple(constants[token.strip()] for token in code[9:].split(","))
                if len(values) != 4:
                    return None
                entries.append(values)
        blocks = (source / f"maps/{stem}.blk").read_bytes()
        if len(blocks) != width * height:
            return None
        grid = tuple(tuple(entries[blocks[(y // 2) * width + x // 2]][(y % 2) * 2 + x % 2]
                           for x in range(width * 2)) for y in range(height * 2))
        return {"grid": grid, "width": width, "height": height,
                "tileset": tileset.group(1), "blocks": blocks}
    except (OSError, ValueError, KeyError, IndexError):
        return None


def _source_collision_grid(map_name):
    terrain = _source_terrain(map_name)
    return terrain["grid"] if terrain else None


def source_collision_at(map_name, x, y):
    """Read matching source collision at an actual map coordinate, or None."""
    grid = _source_collision_grid(map_name)
    if grid is None or not (0 <= y < len(grid) and 0 <= x < len(grid[0])):
        return None
    return grid[y][x]


def _read_nearby_whirlpools(env, map_name, position):
    """Read a bounded, source-corroborated loaded-map neighborhood, never write.

    Gold's only Whirlpool replacement is JOHTO block07 ->36. The map buffer is
    a shared UNION, so require exact dimensions and neighboring source blocks;
    an arbitrary menu/decompression byte or stale Cut pointer is not evidence.
    """
    terrain = _source_terrain(map_name)
    if not terrain or terrain["tileset"] != "JOHTO":
        return []
    width, height = terrain["width"], terrain["height"]
    x, y = position
    targets = [(tx, ty) for ty in range(max(0, y - 2), min(height * 2, y + 3))
               for tx in range(max(0, x - 2), min(width * 2, x + 3))
               if abs(tx - x) + abs(ty - y) <= 2
               and terrain["grid"][ty][tx] == 0x24
               and terrain["blocks"][(ty // 2) * width + tx // 2] == 7]
    if not targets or int(env.read("wMapWidth")) != width or int(env.read("wMapHeight")) != height:
        return []
    stride = width + 6
    indices = {}
    for tx, ty in targets:
        for by in range(max(0, ty // 2 - 1), min(height, ty // 2 + 2)):
            for bx in range(max(0, tx // 2 - 1), min(width, tx // 2 + 2)):
                indices[(by + 3) * stride + bx + 3] = terrain["blocks"][by * width + bx]
    if not indices or max(indices) >= 1300:
        return []
    loaded = env.read("wOverworldMapBlocks", max(indices) + 1)
    if len(loaded) <= max(indices) or any(
            loaded[index] not in ((7, 0x36) if original == 7 else (original,))
            for index, original in indices.items()):
        return []
    return [{"position": (tx, ty), "block_position": (tx // 2, ty // 2),
             "buffer_index": (ty // 2 + 3) * stride + tx // 2 + 3,
             "block": int(loaded[(ty // 2 + 3) * stride + tx // 2 + 3])}
            for tx, ty in targets]


@lru_cache(None)
def _waterfall_compatible(species):
    """Read matching Gold base-stat HM compatibility; unknown data fails closed."""
    source = ROOT / "vendor/pokegold"
    try:
        files = re.findall(r'^INCLUDE "(data/pokemon/base_stats/[^\"]+)"',
                           (source / "data/pokemon/base_stats.asm").read_text(), re.M)
        if len(files) != 251 or not 1 <= species <= 251:
            return False
        content = (source / files[species - 1]).read_text()
        line = re.search(r'^\s*tmhm\s+([^;\n]+)', content, re.M)
        return bool(line and "WATERFALL" in {move.strip() for move in line.group(1).split(",")})
    except (OSError, ValueError, IndexError):
        return False


def _read_state(env) -> dict[str, Any]:
    raw = env.read("wEventFlags", 256)
    bits = {name: bool(raw[EVENTS[name] // 8] & (1 << (EVENTS[name] % 8))) for name in TRACKED_EVENTS}
    state = env.state
    party = min(6, max(0, int(state["party"])))
    species = env.read("wPartySpecies", 6) if party else []
    party_moves = {slot + 1: env.read(f"wPartyMon{slot + 1}Moves", 4)
                   for slot in range(party) if 1 <= int(species[slot]) <= 251}
    surf_slots = [slot for slot, moves in party_moves.items() if SURF_MOVE in moves]
    strength_slots = [slot for slot, moves in party_moves.items() if STRENGTH_MOVE in moves]
    whirlpool_slots = [slot for slot, moves in party_moves.items() if WHIRLPOOL_MOVE in moves]
    key_count = int(env.read("wNumKeyItems"))
    key_items = env.read("wKeyItems", MAX_KEY_ITEMS + 1)
    key_layout_valid = (0 <= key_count <= MAX_KEY_ITEMS
                        and len(key_items) == MAX_KEY_ITEMS + 1
                        and int(key_items[key_count]) == 0xff
                        and all(0 < int(item) < 0xff for item in key_items[:key_count]))
    tmhms = env.read("wTMsHMs", 57)
    hm07_quantity = int(tmhms[56]) if len(tmhms) == 57 else 0
    item_count = int(env.read("wNumItems"))
    items = env.read("wItems", 41)
    items_layout_valid = (0 <= item_count <= 20 and len(items) == 41
                          and items[item_count * 2] == 0xff
                          and all(0 < int(items[i * 2]) < 0xff and 1 <= int(items[i * 2 + 1]) <= 99
                                  for i in range(item_count))
                          and len({items[i * 2] for i in range(item_count)}) == item_count)
    fang_quantity = (sum(int(items[i * 2 + 1]) for i in range(item_count)
                         if items[i * 2] == DRAGON_FANG_ITEM) if items_layout_valid else 0)
    collision = int(env.read("wPlayerTileCollision"))
    position = (int(env.read("wXCoord")), int(env.read("wYCoord")))
    source_collision = source_collision_at(str(state["map_name"]), *position)
    return {
        "events": bits,
        "map": str(state["map_name"]),
        "battle": int(state["battle"]),
        "party": int(state["party"]),
        "position": position,
        "player_state": int(env.read("wPlayerState")),
        "tile_collision": collision,
        "water_tile": collision in WATER_COLLISIONS,
        "source_tile_collision": source_collision,
        "source_water_tile": source_collision in WATER_COLLISIONS,
        "nearby_whirlpools": (_read_nearby_whirlpools(env, str(state["map_name"]), position)
                               if whirlpool_slots and not int(state["battle"]) else []),
        "hm07_quantity": hm07_quantity,
        "hm07_held": 1 <= hm07_quantity <= 99,
        "items_layout_valid": items_layout_valid,
        "dragon_fang_quantity": fang_quantity,
        "surf_party_slots": surf_slots,
        "strength_party_slots": strength_slots,
        "whirlpool_party_slots": whirlpool_slots,
        "waterfall_party_slots": [slot for slot, moves in party_moves.items() if WATERFALL_MOVE in moves],
        "waterfall_compatible_slots": [slot for slot in party_moves if _waterfall_compatible(int(species[slot - 1]))],
        "trainer_class": int(env.read("wOtherTrainerClass")),
        "trainer_id": int(env.read("wOtherTrainerID")),
        "enemy_species": int(env.read("wEnemyMonSpecies")),
        "enemy_hp": int.from_bytes(bytes(env.read("wEnemyMonHP", 2)), "big"),
        "battle_type": int(env.read("wBattleType")),
        "battle_result": int(env.read("wBattleResult")) & 0x7f,
        "wild_capture_species": int(env.read("wWildMon")),
        "pokedex_caught": env.read("wPokedexCaught", 32),
        "key_items_layout_valid": key_layout_valid,
        "secretpotion_held": bool(key_layout_valid and SECRETPOTION_ITEM in key_items[:key_count]),
        "basement_key_held": bool(key_layout_valid and BASEMENT_KEY_ITEM in key_items[:key_count]),
        "card_key_held": bool(key_layout_valid and CARD_KEY_ITEM in key_items[:key_count]),
        "johto_mask": int(env.read("wJohtoBadges")),
        "kanto_mask": int(env.read("wKantoBadges")),
        "hall_count": int(env.read("wHallOfFameCount")),
        "hall_status": bool(int(env.read("wStatusFlags")) & (1 << 6)),
    }


def _frame_count(env):
    value = getattr(getattr(env, "pyboy", None), "frame_count", None)
    try:
        return int(value) if value is not None and not callable(value) else None
    except (TypeError, ValueError):
        return None


class ObjectiveTracker:
    """Measure one uninterrupted run from the canonical zero-progress start.

    Construct immediately after env.reset(), then update after EVERY env.step().
    The caller owns the horizon and recording. Reaching the horizon is never a
    completion. A reset invalidates the proof. Frame timing starts after reset's
    seeded idle frames, as the first policy action is chosen.
    """

    def __init__(self, env, goal="hall_of_fame", strict_start=True):
        if goal not in ("hall_of_fame", "elite_four"):
            raise ValueError("Goal must be hall_of_fame or elite_four")
        self.goal = goal
        self.action_frames = int(env.action_frames)
        self.initial_steps = int(env.steps)
        self.initial_frames = _frame_count(env)
        self.steps = 0
        self.frames = 0
        self.last_steps = int(env.steps)
        self.initial = _read_state(env)
        self.previous = deepcopy(self.initial)
        self.current = deepcopy(self.initial)
        self.events_seen_clear = {name for name, value in self.initial["events"].items() if not value}
        self.proof_errors: list[str] = []
        self.timeline: list[dict[str, Any]] = []
        self.achieved: dict[str, int] = {}
        self.chain: list[str] = []
        self.best_chain = 0
        self.battle_seen: set[str] = set()
        self.league_resets = 0
        self.champion = False
        self.hall = False
        self.elite_four = False
        self.completion_frames = None
        self.johto_mask = 0
        self.kanto_mask = 0
        self.gym_wins: set[str] = set()
        self.surf_usage_evidence = None
        self.secretpotion_observation = None
        self.wild_story_encounter = None
        self.pending_wild_story = None
        self.wild_story_evidence = {}
        self.radio_trainer_encounter = None
        self.pending_radio_win = None
        self.radio_trainer_evidence = {}
        self.radio_key_observations = {}
        self.hm07_observation = None
        self.dragon_fang_observation = None
        self.whirlpool_pending = None
        self.whirlpool_usage_evidence = None
        self.waterfall_usage_evidence = None
        self.rising_badge_evidence = None
        issues = []
        if self.initial_steps != 0:
            issues.append("tracker must start immediately after reset at action zero")
        if getattr(env, "start_state", None) != "new_bark.state":
            issues.append("canonical start_state must be new_bark.state")
        if self.initial["map"] != "NEW_BARK_TOWN":
            issues.append("canonical start must be in New Bark Town")
        if self.initial["party"] or self.initial["johto_mask"] or self.initial["kanto_mask"]:
            issues.append("canonical start must have zero Pokemon and zero badges")
        preloaded = [name for name, value in self.initial["events"].items()
                     if value and name not in INITIAL_NON_PROGRESS_FLAGS]
        if preloaded or self.initial["hall_count"] or self.initial["hall_status"]:
            issues.append("canonical start contains prior story/League/Hall of Fame progress")
        if self.initial["secretpotion_held"]:
            issues.append("canonical start contains a preloaded SecretPotion key item")
        if self.initial["basement_key_held"] or self.initial["card_key_held"]:
            issues.append("canonical start contains a preloaded Radio Tower key item")
        if self.initial["hm07_quantity"] or self.initial["dragon_fang_quantity"]:
            issues.append("canonical start contains preloaded HM07 or Dragon Fang progress")
        if self.initial["battle"]:
            issues.append("canonical start is not in a battle")
        self.start_verified = not issues
        self.proof_errors.extend(issues)
        if issues and strict_start:
            raise ValueError("Invalid policy-search start: " + "; ".join(issues))

    def _mark(self, name, source):
        if name not in self.achieved:
            self.achieved[name] = self.frames
            self.timeline.append({"milestone": name, "action": self.steps,
                                  "emulator_frames": self.frames, "map": self.current["map"],
                                  "evidence": source})

    def _error(self, text):
        if text not in self.proof_errors:
            self.proof_errors.append(text)

    def _observe_radio_trainers(self, current):
        """Require actual matching Gold trainer wins, never rival's early flag.

        The Underground rival flag is set BEFORE startbattle. Conversely,
        Executive flags follow reloadmapafterbattle (and may lag battle end).
        Gold cleanup preserves enemy HP/result but clears trainer class, so
        retain identity while in battle and require the last enemy's zero HP.
        """
        if not self.start_verified:
            self.radio_trainer_encounter = self.pending_radio_win = None
            return
        matched = None
        if current["battle"] == 2:
            starters = [trainer_id for event, trainer_id in RIVAL_STARTERS.items()
                        if current["events"][event]]
            for name, (room, trainer_class, trainer_id, _) in STORY_TRAINERS.items():
                if trainer_id is None:
                    trainer_id = starters[0] if len(starters) == 1 else None
                if (current["map"] == room and current["trainer_class"] == trainer_class
                        and trainer_id is not None and current["trainer_id"] == trainer_id):
                    matched = name
                    break
        encounter = self.radio_trainer_encounter
        if matched:
            if encounter is None or encounter["milestone"] != matched:
                encounter = self.radio_trainer_encounter = {
                    "milestone": matched, "map": current["map"],
                    "trainer_class": current["trainer_class"], "trainer_id": current["trainer_id"],
                    "start_action": self.steps, "positive_hp_seen": False,
                }
                self.pending_radio_win = None
            encounter["positive_hp_seen"] |= current["enemy_hp"] > 0
        elif encounter is not None:
            self.radio_trainer_encounter = None
            if (current["battle"] == 0 and current["map"] == encounter["map"]
                    and current["battle_result"] == 0 and current["enemy_hp"] == 0
                    and encounter["positive_hp_seen"]):
                self.pending_radio_win = dict(encounter, ended_action=self.steps,
                                              ended_frame=self.frames, battle_result=0,
                                              final_enemy_hp=0)
        pending = self.pending_radio_win
        if pending and (current["battle"] or current["map"] != pending["map"]):
            self.pending_radio_win = None
            return
        if pending:
            name = pending["milestone"]
            event = STORY_TRAINERS[name][3]
            if current["events"][event] and event in self.events_seen_clear:
                self._mark(name, "Observed matching trainer identity, positive enemy HP, "
                           "WIN battle end with final enemy HP zero, and " + event)
                self.radio_trainer_evidence[name] = deepcopy(pending)
                self.pending_radio_win = None

    @staticmethod
    def _field_ready(point, move_slots, badge):
        return (not point["battle"] and point[move_slots]
                and point["johto_mask"] & badge and point["player_state"] in SURF_PLAYER_STATES
                and point["water_tile"] and point["source_water_tile"])

    def _observe_field_traversal(self, current, consecutive_action):
        previous = self.previous
        if (not self.start_verified or not consecutive_action
                or current["map"] != previous["map"] or current["battle"] or previous["battle"]):
            self.whirlpool_pending = None
            return
        ready = self._field_ready(current, "whirlpool_party_slots", GLACIER_BADGE_MASK)
        if not ready:
            self.whirlpool_pending = None
        else:
            pos = current["position"]
            candidates = {tuple(row["position"]): row for row in current["nearby_whirlpools"]}
            pending = self.whirlpool_pending
            if pending:
                row = candidates.get(pending["tile"])
                if row is None:
                    # A transient map-buffer redraw may occur while stationary.
                    # Never bridge unseen coordinate movement across that redraw.
                    if pos != pending["last_position"]:
                        self.whirlpool_pending = None
                elif row["block"] == 7:
                    if pending["replacement_action"] is not None or pos != pending["entry"]:
                        self.whirlpool_pending = None
                else:
                    if pending["replacement_action"] is None:
                        pending["replacement_action"] = self.steps
                        pending["replacement_frame"] = self.frames
                    if pos == pending["tile"]:
                        pending["tile_action"] = self.steps
                    elif pos == pending["entry"]:
                        # Returning to the starting side cancels that crossing
                        # attempt, but allows a later observed crossing retry.
                        pending["tile_action"] = None
                    elif pos == pending["exit"] and pending["tile_action"] is not None:
                        evidence = dict(pending, exit_action=self.steps, exit_frame=self.frames,
                                        before_block=7, after_block=0x36,
                                        party_slots=list(current["whirlpool_party_slots"]),
                                        glacier_badge=True)
                        if self.whirlpool_usage_evidence is None:
                            self.whirlpool_usage_evidence = evidence
                        self._mark("whirlpool_used", "Observed source Whirlpool block07->36 replacement "
                                   "and entry/obstacle/opposite-water crossing with move250 and Glacier Badge")
                        self.whirlpool_pending = None
                    elif pos != pending["entry"]:
                        self.whirlpool_pending = None
                    pending["last_position"] = pos
            if self.whirlpool_pending is None and "whirlpool_used" not in self.achieved:
                for tile, row in candidates.items():
                    if row["block"] != 7 or abs(pos[0] - tile[0]) + abs(pos[1] - tile[1]) != 1:
                        continue
                    opposite = (2 * tile[0] - pos[0], 2 * tile[1] - pos[1])
                    if source_collision_at(current["map"], *opposite) not in WATER_COLLISIONS:
                        continue
                    self.whirlpool_pending = {
                        "map": current["map"], "entry": pos, "tile": tile, "exit": opposite,
                        "block_position": row["block_position"], "buffer_index": row["buffer_index"],
                        "original_action": self.steps, "original_frame": self.frames,
                        "replacement_action": None, "tile_action": None, "last_position": pos,
                    }
                    break
        # DOWN is an automatic current, not HM use. At 24-frame sampling Gold's
        # fast UP script can move water -> middle of waterfall -> water. Require
        # a bounded upward segment entirely on source water, crossing at least
        # one actual waterfall tile AFTER its origin (not merely standing on it).
        if all(self._field_ready(point, "waterfall_party_slots", RISING_BADGE_MASK)
               for point in (previous, current)):
            x0, y0 = previous["position"]
            x1, y1 = current["position"]
            segment = ([source_collision_at(current["map"], x0, y)
                        for y in range(y0, y1 - 1, -1)]
                       if x0 == x1 and 1 <= y0 - y1 <= 4 else [])
            crossed = [[x0, y0 - offset] for offset, collision in enumerate(segment)
                       if offset and collision in WATERFALL_COLLISIONS]
            if segment and crossed and all(collision in WATER_COLLISIONS for collision in segment):
                if self.waterfall_usage_evidence is None:
                    self.waterfall_usage_evidence = {
                        "map": current["map"], "from": previous["position"], "to": current["position"],
                        "action": self.steps, "emulator_frames": self.frames,
                        "source_collisions": list(reversed(segment)),
                        "source_path": [[x0, y0 - offset, collision]
                                        for offset, collision in enumerate(segment)],
                        "crossed_waterfall_tiles": crossed,
                        "from_action": self.steps - 1,
                        "from_emulator_frames": self.frames - self.action_frames,
                        "party_slots": list(current["waterfall_party_slots"]), "rising_badge": True,
                        "scope": "Actual upward waterfall movement; not a claim of completing the whole ascent",
                    }
                self._mark("waterfall_used", "Observed upward same-map movement on source waterfall "
                           "terrain with actual move127, Rising Badge and Surf state")

    def _observe_wild_story(self, current):
        """Gold WIN also includes player RUN: require faint/capture evidence.

        LakeOfRage.asm uses FORCESHINY=7. BallEffect sets wWildMon to species
        only on capture success, and then registers that species in the Dex.
        Require a fresh not-species -> species signal within this encounter;
        stale capture RAM or an object-removal flag alone is insufficient.
        """
        if not self.start_verified:
            self.wild_story_encounter = self.pending_wild_story = None
            return
        kind = None
        if current["battle"] == 1:
            if (current["map"] == "LAKE_OF_RAGE" and current["enemy_species"] == 130
                    and current["battle_type"] == 7):
                kind = "red_gyarados"
            elif current["map"] == "TEAM_ROCKET_BASE_B2F" and current["enemy_species"] == 101:
                kind = "hideout_electrode"
        if kind:
            encounter = self.wild_story_encounter
            if encounter is None or encounter["kind"] != kind:
                encounter = self.wild_story_encounter = {
                    "kind": kind, "map": current["map"], "species": current["enemy_species"],
                    "start_action": self.steps, "positive_hp_seen": False, "faint_seen": False,
                    "capture_reset_seen": False, "capture_seen": False,
                    "initial_removed": {event: current["events"][event]
                                        for event in (RED_GYARADOS_EVENT,) + ELECTRODE_EVENTS},
                }
                self.pending_wild_story = None
            encounter["positive_hp_seen"] |= current["enemy_hp"] > 0
            encounter["faint_seen"] |= encounter["positive_hp_seen"] and current["enemy_hp"] == 0
            encounter["capture_reset_seen"] |= current["wild_capture_species"] != encounter["species"]
            encounter["capture_seen"] |= (encounter["capture_reset_seen"]
                                          and current["wild_capture_species"] == encounter["species"])
        elif self.wild_story_encounter is not None:
            encounter = self.wild_story_encounter
            self.wild_story_encounter = None
            species = encounter["species"]
            caught = (encounter["capture_reset_seen"]
                      and current["wild_capture_species"] == species
                      and bool(current["pokedex_caught"][(species - 1) // 8] & (1 << ((species - 1) % 8))))
            fainted = encounter["faint_seen"] or (encounter["positive_hp_seen"] and current["enemy_hp"] == 0)
            if (current["battle"] == 0 and current["map"] == encounter["map"]
                    and current["battle_result"] == 0 and encounter["positive_hp_seen"]
                    and (caught or fainted)):
                encounter["capture_seen"] |= caught
                self.pending_wild_story = dict(encounter, outcome="caught" if caught else "defeated",
                                              ended_action=self.steps, ended_frame=self.frames)
        pending = self.pending_wild_story
        if not pending or current["battle"] or current["map"] != pending["map"]:
            return
        if pending["kind"] == "red_gyarados":
            if current["events"][RED_GYARADOS_EVENT] and not pending["initial_removed"][RED_GYARADOS_EVENT]:
                self._mark("red_gyarados_resolved", "Observed forced-shiny Lake Gyarados "
                           + pending["outcome"] + "; nonloss battle end and object removed")
                if pending["outcome"] == "caught":
                    self._mark("red_gyarados_caught", "Fresh capture-success wWildMon species 130 signal, "
                               "Dex registration and completed forced-shiny Lake battle")
                self.wild_story_evidence["red_gyarados"] = deepcopy(pending)
                self.pending_wild_story = None
        else:
            newly_removed = [i for i, event in enumerate(ELECTRODE_EVENTS)
                             if current["events"][event] and not pending["initial_removed"][event]]
            if len(newly_removed) == 1:
                name = ELECTRODE_MILESTONES[newly_removed[0]]
                self._mark(name, "Observed Hideout Electrode " + pending["outcome"]
                           + "; nonloss battle end and its object-removal flag")
                self.wild_story_evidence[name] = deepcopy(pending)
                self.pending_wild_story = None

    def update(self, env):
        raw_steps = int(env.steps)
        consecutive_action = raw_steps == self.last_steps + 1
        if raw_steps < self.last_steps:
            self.start_verified = False
            self._error("Environment action count decreased: an in-run reset invalidated the result")
        elif raw_steps > self.last_steps + 1:
            self.start_verified = False
            self._error("Missing per-action observations: uninterrupted League proof cannot be verified")
        self.last_steps = raw_steps
        self.steps = max(0, raw_steps - self.initial_steps)
        actual_frame = _frame_count(env)
        self.frames = (actual_frame - self.initial_frames
                       if actual_frame is not None and self.initial_frames is not None
                       else self.steps * self.action_frames)
        if self.frames < 0:
            self.start_verified = False
            self._error("Emulator frame counter decreased")
        current = _read_state(env)
        self.current = current
        bits, before = current["events"], self.previous["events"]
        self.events_seen_clear.update(name for name, value in bits.items() if not value)
        self._observe_wild_story(current)
        self._observe_radio_trainers(current)
        if (self.start_verified and not current["battle"] and current["map"] == "ICE_PATH_1F"
                and current["hm07_held"] and self.hm07_observation is None):
            self.hm07_observation = {
                "action": self.steps, "emulator_frames": self.frames, "map": current["map"],
                "item_id": HM07_ITEM, "pocket": "wTMsHMs", "zero_based_index": 56,
                "quantity": current["hm07_quantity"],
            }
        if (self.start_verified and consecutive_action and not current["battle"]
                and not self.previous["battle"] and current["map"] == "DRAGONS_DEN_B1F"
                and self.previous["map"] == current["map"]
                and abs(current["position"][0] - 35) + abs(current["position"][1] - 16) == 1
                and self.previous["items_layout_valid"] and current["items_layout_valid"]
                and current["dragon_fang_quantity"] > self.previous["dragon_fang_quantity"]
                and self.dragon_fang_observation is None):
            self.dragon_fang_observation = {
                "action": self.steps, "emulator_frames": self.frames, "map": current["map"],
                "item_id": DRAGON_FANG_ITEM, "pocket": "wItems",
                "before_quantity": self.previous["dragon_fang_quantity"],
                "after_quantity": current["dragon_fang_quantity"],
            }
        for name, item_id, room in (("basement_key", BASEMENT_KEY_ITEM, "RADIO_TOWER_5F"),
                                    ("card_key", CARD_KEY_ITEM, "GOLDENROD_UNDERGROUND_WAREHOUSE")):
            if (self.start_verified and not current["battle"] and current["map"] == room
                    and current[name + "_held"] and name not in self.radio_key_observations):
                self.radio_key_observations[name] = {
                    "action": self.steps, "emulator_frames": self.frames, "map": current["map"],
                    "item_id": item_id, "pocket": "wKeyItems",
                    "evidence": "Observed in validated counted key-item pocket at gift location",
                }
        if self.start_verified and current["secretpotion_held"] and self.secretpotion_observation is None:
            self.secretpotion_observation = {
                "action": self.steps, "emulator_frames": self.frames,
                "map": current["map"], "item_id": SECRETPOTION_ITEM,
                "pocket": "wKeyItems", "evidence": "Observed in validated counted key-item pocket",
            }
        for name, event in {**EARLY_EVENTS, **STORY_EVENTS}.items():
            if bits[event] and event in self.events_seen_clear:
                # Pharmacy sets its event even if giveitem fails with a full
                # key pocket. Item receipt must be observed independently;
                # giveitem precedes the flag, so remember earlier possession.
                if name == "secretpotion_received":
                    if self.start_verified and self.secretpotion_observation is not None:
                        self._mark(name, event + "; actual SecretPotion observed in wKeyItems")
                elif name == "rocket_hideout_cleared":
                    if all(milestone in self.achieved for milestone in ELECTRODE_MILESTONES):
                        self._mark(name, event + "; three individually verified Electrode resolutions")
                elif name == "basement_key_received":
                    if ("basement_key" in self.radio_key_observations
                            and "radio_tower_fake_director_defeated" in self.achieved):
                        self._mark(name, event + "; actual Basement Key pocket observation and Fake Director win")
                elif name == "card_key_received":
                    if "card_key" in self.radio_key_observations:
                        self._mark(name, event + "; actual Card Key observed in Warehouse key-item pocket")
                elif name == "underground_basement_opened":
                    if (self.start_verified and "basement_key_received" in self.achieved
                            and current["map"] == "GOLDENROD_UNDERGROUND" and not current["battle"]
                            and current["basement_key_held"]):
                        self._mark(name, event + "; earned Basement Key still held at Underground door")
                elif name == "radio_tower_card_door_opened":
                    if (self.start_verified and "card_key_received" in self.achieved
                            and current["map"] == "RADIO_TOWER_3F" and not current["battle"]
                            and current["card_key_held"]):
                        self._mark(name, event + "; earned Card Key still held at Radio Tower 3F door")
                elif name == "radio_tower_cleared":
                    if self.start_verified and "radio_tower_final_executive_defeated" in self.achieved:
                        self._mark(name, event + "; actual final Executive win, independently of Wing gift")
                elif name == "waterfall_obtained":
                    if self.start_verified and self.hm07_observation is not None:
                        self._mark(name, event + "; actual HM07 quantity observed in wTMsHMs[56] at Ice Path1F")
                elif name == "dragon_fang_received":
                    if self.start_verified and self.dragon_fang_observation is not None:
                        self._mark(name, event + "; actual Dragon Fang quantity increased in valid Items pocket at Dragon Den")
                else:
                    self._mark(name, event)
        # HM possession alone does not prove either a learned move or use.
        # Only a canonical, continuously observed run earns these milestones;
        # advanced-save diagnostics expose current status without earning them.
        if self.start_verified and current["surf_party_slots"] and not current["battle"]:
            self._mark("surf_learned", "Non-egg party member knows Gold move 57 (Surf); "
                       f"one-based slots {current['surf_party_slots']}")
        if self.start_verified and current["strength_party_slots"] and not current["battle"]:
            self._mark("strength_learned", "Non-egg party member knows Gold move 70 (Strength); "
                       f"one-based slots {current['strength_party_slots']}")
        if self.start_verified and current["whirlpool_party_slots"] and not current["battle"]:
            self._mark("whirlpool_learned", "Non-egg party member knows Gold move 250 (Whirlpool); "
                       f"one-based slots {current['whirlpool_party_slots']}")
        if self.start_verified and current["waterfall_party_slots"] and not current["battle"]:
            self._mark("waterfall_learned", "Non-egg party member knows Gold move127 (Waterfall); "
                       f"one-based slots {current['waterfall_party_slots']}")
        if (self.start_verified and "clair_defeated" in self.achieved
                and "dragon_fang_received" in self.achieved and not current["battle"]
                and current["map"] == "DRAGONS_DEN_B1F"
                and current["johto_mask"] & RISING_BADGE_MASK
                and not self.previous["johto_mask"] & RISING_BADGE_MASK):
            self.rising_badge_evidence = {
                "action": self.steps, "emulator_frames": self.frames, "map": current["map"],
                "badge_bit": 7, "badge_mask": current["johto_mask"],
                "clair_win_frame": self.achieved["clair_defeated"],
                "dragon_fang_receipt_frame": self.achieved["dragon_fang_received"],
            }
            self._mark("rising_badge_earned", "Actual Clair win + Dragon Den Fang receipt + new Rising Badge bit7")
        self._observe_field_traversal(current, consecutive_action)
        previous = self.previous
        surf_endpoints = all(
            not point["battle"] and point["surf_party_slots"]
            and point["johto_mask"] & FOG_BADGE_MASK
            and point["player_state"] in SURF_PLAYER_STATES and point["water_tile"]
            and point["source_water_tile"]
            for point in (previous, current)
        )
        if (self.start_verified and consecutive_action and "surf_learned" in self.achieved
                and surf_endpoints and previous["map"] == current["map"]
                and previous["position"] != current["position"]):
            if self.surf_usage_evidence is None:
                self.surf_usage_evidence = {
                    "map": current["map"], "from": list(previous["position"]),
                    "to": list(current["position"]), "action": self.steps,
                    "emulator_frames": self.frames,
                    "player_states": [previous["player_state"], current["player_state"]],
                    "tile_collisions": [previous["tile_collision"], current["tile_collision"]],
                    "source_tile_collisions": [previous["source_tile_collision"], current["source_tile_collision"]],
                    "party_slots": list(current["surf_party_slots"]),
                    "fog_badge": True, "battle_at_both_endpoints": False,
                }
            self._mark("surf_used", "Observed consecutive same-map water-to-water movement "
                       "corroborated by source-coordinate water tiles, in Gold Surf player "
                       "state with FogBadge and a non-egg Surf user: "
                       f"{previous['position']} -> {current['position']}")
        if current["map"] == "VIOLET_CITY" and "egg_delivered" in self.achieved:
            self._mark("violet_reached", "Visited VIOLET_CITY after observed egg delivery")
        for name, event in GYM_EVENTS.items():
            if bits[event] and not self.initial["events"][event]:
                if name == "clair" and "clair_defeated" not in self.achieved:
                    continue
                self.gym_wins.add(name)
                self._mark("gym_" + name, event)
        new_johto = current["johto_mask"] & ~self.johto_mask
        for number in range(8):
            if new_johto & (1 << number):
                self._mark(f"johto_badge_{number + 1}", f"wJohtoBadges bit {number} rose from zero")
        self.johto_mask |= current["johto_mask"]
        self.kanto_mask |= current["kanto_mask"]

        # Indigo Plateau's callback resets flags after a failed/restarted attempt.
        # Keep historical milestones but require a new contiguous chain for Lance.
        if any(before[event] and not bits[event] for _, event, _ in LEAGUE):
            self.chain.clear()
            self.battle_seen.clear()
            self.league_resets += 1
        for name, event, room in LEAGUE:
            if current["map"] == room and current["battle"] == 2:
                self.battle_seen.add(name)
            if not bits[event] or before[event]:
                continue
            index = next(i for i, row in enumerate(LEAGUE) if row[0] == name)
            valid = (current["map"] == room and current["battle"] == 0
                     and name in self.battle_seen and len(self.chain) == index
                     and self.chain == [row[0] for row in LEAGUE[:index]]
                     and all(bits[row[1]] for row in LEAGUE[:index]))
            if valid:
                self.chain.append(name)
                self.best_chain = max(self.best_chain, min(4, len(self.chain)))
                self._mark("defeated_" + name, event + "; observed trainer battle in " + room)
            else:
                self._error(f"Unverified {name} flag transition: missing ordered room/battle evidence")
        if len(self.chain) >= 4:
            self.elite_four = True
            self._mark("elite_four_complete", "Observed ordered Will, Koga, Bruno, Karen wins in one attempt")
        if len(self.chain) == 5:
            self.champion = True
            self._mark("champion_defeated", "Observed Lance win after the four ordered Elite Four wins")
        if (len(self.chain) == 5 and self.champion
                and current["map"] == "HALL_OF_FAME"
                and bits["EVENT_BEAT_ELITE_FOUR"]
                and current["hall_status"]
                and current["hall_count"] > self.initial["hall_count"]):
            self.hall = True
            self._mark("hall_of_fame", "HALL_OF_FAME + EVENT_BEAT_ELITE_FOUR + status bit 6 + increased entry count after verified Lance")
        reached = self.hall if self.goal == "hall_of_fame" else self.elite_four
        if self.start_verified and reached and self.completion_frames is None:
            self.completion_frames = self.frames
        self.previous = current
        return self.result()

    def result(self):
        complete = self.start_verified and (self.hall if self.goal == "hall_of_fame" else self.elite_four)
        data = {
            "goal": self.goal, "success": bool(complete),
            "start_verified": self.start_verified,
            "starter": "starter" in self.achieved,
            "egg_received": "egg_received" in self.achieved,
            "egg_delivered": "egg_delivered" in self.achieved,
            "violet_reached": "violet_reached" in self.achieved,
            "badges": self.johto_mask.bit_count() + self.kanto_mask.bit_count(),
            "johto_badges": self.johto_mask.bit_count(),
            "kanto_badges": self.kanto_mask.bit_count(),
            "johto_badge_mask": self.johto_mask,
            "johto_badge_names": [name for bit, name in enumerate(JOHTO_BADGE_NAMES)
                                  if self.johto_mask & (1 << bit)],
            "gym_leaders_defeated": sorted(self.gym_wins),
            "elite_four_defeated": self.best_chain,
            "elite_four_complete": self.elite_four,
            "current_league_chain": list(self.chain),
            "league_attempt_resets": self.league_resets,
            "champion_defeated": self.champion,
            "hall_of_fame": self.hall,
            "hall_of_fame_entries": self.current["hall_count"],
            "story_milestones": [name for name in STORY_MILESTONES if name in self.achieved],
            "surf_obtained": "surf_obtained" in self.achieved,
            "surf_learned": "surf_learned" in self.achieved,
            "surf_used": "surf_used" in self.achieved,
            "good_rod_obtained": "good_rod_obtained" in self.achieved,
            "strength_obtained": "strength_obtained" in self.achieved,
            "strength_learned": "strength_learned" in self.achieved,
            "amphy_medicine_requested": "amphy_medicine_requested" in self.achieved,
            "secretpotion_received": "secretpotion_received" in self.achieved,
            "secretpotion_receipt_evidence": (deepcopy(self.secretpotion_observation)
                                              if "secretpotion_received" in self.achieved else None),
            "secretpotion_status": {
                "currently_held": self.current["secretpotion_held"],
                "key_items_layout_valid": self.current["key_items_layout_valid"],
                "gift_event": self.current["events"]["EVENT_GOT_SECRETPOTION_FROM_PHARMACY"],
                "observed_in_run": self.secretpotion_observation is not None,
            },
            "jasmine_returned_to_gym": "jasmine_returned_to_gym" in self.achieved,
            **{name: name in self.achieved for name in (
                "lance_help_agreed", "hideout_password_slowpoketail", "hideout_password_raticate_tail",
                "hideout_password_hail_giovanni", "hideout_office_opened", "hideout_transmitter_opened",
                "rocket_hideout_cleared", "whirlpool_obtained", "whirlpool_learned",
                "red_gyarados_resolved", "red_gyarados_caught") + ELECTRODE_MILESTONES},
            "hideout_electrodes_resolved": sum(name in self.achieved for name in ELECTRODE_MILESTONES),
            "wild_story_evidence": deepcopy(self.wild_story_evidence),
            "wild_story_status": {
                "red_gyarados_object_removed": self.current["events"][RED_GYARADOS_EVENT],
                "electrode_object_flags": [self.current["events"][event] for event in ELECTRODE_EVENTS],
                "hideout_cleared_event": self.current["events"]["EVENT_CLEARED_ROCKET_HIDEOUT"],
            },
            "whirlpool_status": {
                "party_slots": list(self.current["whirlpool_party_slots"]),
                "glacier_badge": bool(self.current["johto_mask"] & GLACIER_BADGE_MASK),
                "nearby_source_blocks": deepcopy(self.current["nearby_whirlpools"]),
            },
            **{name: name in self.achieved for name in tuple(RADIO_TRAINERS) + (
                "basement_key_received", "underground_basement_opened", "card_key_received",
                "radio_tower_card_door_opened", "radio_tower_cleared")},
            "radio_trainer_evidence": {name: deepcopy(proof) for name, proof in self.radio_trainer_evidence.items()
                                       if name in RADIO_TRAINERS},
            "clair_battle_evidence": deepcopy(self.radio_trainer_evidence.get("clair_defeated")),
            **{name: name in self.achieved for name in ("waterfall_obtained", "waterfall_learned", "waterfall_used",
                "whirlpool_used", "clair_defeated", "dragon_fang_received", "rising_badge_earned")},
            "waterfall_receipt_evidence": (deepcopy(self.hm07_observation)
                                            if "waterfall_obtained" in self.achieved else None),
            "dragon_fang_receipt_evidence": (deepcopy(self.dragon_fang_observation)
                                              if "dragon_fang_received" in self.achieved else None),
            "dragon_fang_status": {"quantity": self.current["dragon_fang_quantity"],
                                   "items_layout_valid": self.current["items_layout_valid"],
                                   "object_removed": self.current["events"]["EVENT_DRAGONS_DEN_B1F_DRAGON_FANG"]},
            "rising_badge_evidence": deepcopy(self.rising_badge_evidence),
            "whirlpool_usage_evidence": deepcopy(self.whirlpool_usage_evidence),
            "waterfall_usage_evidence": deepcopy(self.waterfall_usage_evidence),
            "radio_key_receipt_evidence": {
                name: deepcopy(evidence) for name, evidence in self.radio_key_observations.items()
                if name + "_received" in self.achieved
            },
            "radio_tower_status": {
                "basement_key_held": self.current["basement_key_held"],
                "card_key_held": self.current["card_key_held"],
                "key_items_layout_valid": self.current["key_items_layout_valid"],
                "raw_events": {event: self.current["events"][event]
                               for event in [row[3] for row in RADIO_TRAINERS.values()] + [
                                   "EVENT_RECEIVED_CARD_KEY", "EVENT_USED_BASEMENT_KEY",
                                   "EVENT_USED_THE_CARD_KEY_IN_THE_RADIO_TOWER", "EVENT_CLEARED_RADIO_TOWER"]},
            },
            "waterfall_status": {
                "learned_party_slots": list(self.current["waterfall_party_slots"]),
                "compatible_party_slots": list(self.current["waterfall_compatible_slots"]),
                "hm07_quantity": self.current["hm07_quantity"],
                "hm07_held": self.current["hm07_held"],
                "rising_badge": bool(self.current["johto_mask"] & RISING_BADGE_MASK),
                "evidence": "Actual non-egg party and matching Gold base-stat HM compatibility; not story completion",
            },
            "strength_status": {
                "party_slots": list(self.current["strength_party_slots"]),
                "plain_badge": bool(self.current["johto_mask"] & PLAIN_BADGE_MASK),
            },
            "surf_usage_evidence": deepcopy(self.surf_usage_evidence),
            "surf_status": {
                "party_slots": list(self.current["surf_party_slots"]),
                "player_state": self.current["player_state"],
                "tile_collision": self.current["tile_collision"],
                "water_tile": self.current["water_tile"],
                "source_tile_collision": self.current["source_tile_collision"],
                "source_water_tile": self.current["source_water_tile"],
                "fog_badge": bool(self.current["johto_mask"] & FOG_BADGE_MASK),
            },
            "steps": self.steps, "emulator_frames": self.frames,
            "emulated_seconds": self.frames / GAMEBOY_FPS,
            "completion_frames": self.completion_frames if complete else None,
            "completion_actions": self.completion_frames / self.action_frames if complete else None,
            "milestone_timeline": deepcopy(self.timeline),
            "proof_errors": list(self.proof_errors),
            "last_milestone_frame": max(self.achieved.values(), default=0),
            "final_goal_proven": bool(complete),
            "timing_basis": "Emulator frames since first policy action after canonical reset; seeded pre-action idle excluded",
            "score_warning": "Intermediate progress is not game completion. Search trials are development evidence, not independent confirmation.",
        }
        data["progress_rank"] = list(rank(data))
        return data

    snapshot = result


def rank(result: dict[str, Any]) -> tuple:
    """Lexicographic objective ranking; larger is better, no shaped reward.

    Full completion always outranks every partial trajectory; among completions
    only speed matters. Partial runs rank by League wins, Johto badges, actual
    story/HM milestones and early progress, then first attainment time. Generic
    map visits, XP farming and battle counts never outrank story advancement.
    """
    if not result.get("start_verified", False):
        return (-1, 0, 0, 0, 0, 0, 0)
    if result.get("success") and result.get("completion_frames") is not None:
        return (1, 0, 0, 0, 0, 0, -int(result["completion_frames"]))
    early = (4 if result.get("violet_reached") else 3 if result.get("egg_delivered")
             else 2 if result.get("egg_received") else 1 if result.get("starter") else 0)
    return (0, int(bool(result.get("champion_defeated"))),
            int(result.get("elite_four_defeated", 0)), int(result.get("johto_badges", 0)),
            len(set(result.get("story_milestones", []))), early,
            -int(result.get("last_milestone_frame", 0)))


ProgressTracker = ObjectiveTracker
rank_result = rank
