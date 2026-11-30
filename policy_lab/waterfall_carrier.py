"""Bounded Ecruteak Good Rod Poliwag acquisition, not Waterfall teaching.

Caller explicitly enables this optional detour and routes to (27,16). No shop,
RAM writes, or fabricated success flags. Honor owns_menu; fallback combat must
not flee unnecessarily. A compatible party member is not learned/used Waterfall.
"""
from policy_lab.surf_acquisition import (SurfAcquisition, GOOD_ROD, BALL_NAMES,
    ball_inventory, screen_lines, select_row)
from math import ceil

# Poliwag has base catch rate255: Great/Ultra already saturate before HP
# scaling. Prefer cheaper existing Poke Balls, at most12 actual debits.
# Matching Gold base_stats learnsets; Magikarp/Krabby/Corsola are not eligible.
COMPATIBLE = frozenset((60, 61, 62, 186, 118, 119, 120, 121, 130))
# Single-hit attacks only. Whirlpool is excluded because residual trapping
# damage can KO after a failed throw. Gen II Water uses Special Attack.
WEAKEN_MOVES = {145: (20, True), 55: (40, True), 57: (95, True),
                11: (55, False), 70: (80, False)}


def _word(env, name):
    return int.from_bytes(bytes(env.read(name, 2)), 'big')


def conservative_damage_bound(env, move):
    """Upper bound including critical hit; None means do not attack.

    Matching effect_commands.asm DamageCalc/TruncateHL_BC: use the larger
    modified/base attacking stat and smaller defending stat because a critical
    can ignore stages. Include max rain, held-type, badge and STAB multipliers
    even when absent, and full random damage. Only actual Krabby/Kingler versus
    actual Poliwag is supported; no weather/item/type assumptions escape here.
    """
    if (move not in WEAKEN_MOVES or env.read('wBattleMonSpecies') not in (98, 99)
            or env.read('wEnemyMonSpecies') != 60): return None
    power, water = WEAKEN_MOVES[move]
    names = ('wBattleMonSpclAtk', 'wPlayerSpAtk', 'wEnemyMonSpclDef', 'wEnemySpDef') if water else (
        'wBattleMonAttack', 'wPlayerAttack', 'wEnemyMonDefense', 'wEnemyDefense')
    values = [_word(env, name) for name in names]
    level = env.read('wBattleMonLevel')
    if not all(values) or not 1 <= level <= 100: return None
    attack, defense = max(values[:2]), min(values[2:])
    # At >255 the actual engine truncates both stats. Unsupported extremes
    # are safer handled by balls; normal level20 Krabby stats are below this.
    if max(values) > 255: return None
    raw = ((2*level//5+2)*power*attack/defense/50*1.1*2+2)
    # Water: rain1.5, badge1.125, STAB1.5, resistance0.5. Normal has no
    # STAB or weather multiplier. Ceil at the end overbounds all truncation.
    return ceil(raw * 1.125 * (1.5*1.5*.5 if water else 1)) + 1


class _SafeWeakening:
    """One bounded actual-party switch and up to six PP-consuming attacks."""
    def __init__(self):
        self.target_slot = None
        self.done = False
        self.reason = 'not_started'
        self.buttons = self.pp_uses = self.switches_observed = 0
        self.last_bound = self.last_move = self.start_hp = self.latest_hp = None
        self._pp_identity = self._last_pp = None

    def _stop(self, reason):
        self.done = True; self.reason = reason
        return None

    def _button(self, button):
        self.buttons += 1
        return button

    def action(self, env, info, lines):
        active = env.read('wCurBattleMon') + 1
        species = env.read('wBattleMonSpecies')
        ids = tuple(env.read('wBattleMonMoves', 4))
        pp = tuple(n & 63 for n in env.read('wBattleMonPP', 4))
        identity = (active, species, ids)
        if identity == self._pp_identity and self._last_pp is not None:
            self.pp_uses += sum(max(0, before-after) for move, before, after
                                in zip(ids, self._last_pp, pp) if move in WEAKEN_MOVES)
        self._pp_identity, self._last_pp = identity, pp
        enemy_hp, enemy_max = _word(env, 'wEnemyMonHP'), _word(env, 'wEnemyMonMaxHP')
        self.latest_hp = enemy_hp
        if self.start_hp is None: self.start_hp = enemy_hp
        if self.done: return None
        if not enemy_hp or not enemy_max: return self._stop('unknown_enemy_hp')
        if enemy_hp <= enemy_max*.5: return self._stop('target_half_hp_reached')
        if self.buttons >= 120 or self.pp_uses >= 6: return self._stop('weakening_budget_reached')
        if info.get('forced_party_slot') or info.get('hp', 1) <= 0:
            return self._stop('active_fainted_yield_forced_switch')
        if self.target_slot is None:
            party = env.read('wPartySpecies', 6)
            for i in range(min(6, env.read('wPartyCount'))):
                if party[i] not in (98, 99): continue
                prefix = f'wPartyMon{i+1}'
                hp, maximum = _word(env, prefix+'HP'), _word(env, prefix+'MaxHP')
                moves, party_pp = env.read(prefix+'Moves', 4), env.read(prefix+'PP', 4)
                if (maximum and hp >= .6*maximum and not env.read(prefix+'Status') and
                        any(move in WEAKEN_MOVES and (n & 63) for move, n in zip(moves, party_pp))):
                    self.target_slot = i+1; break
            if self.target_slot is None: return self._stop('no_healthy_krabby_with_pp')
        text = ' '.join(lines)
        if active != self.target_slot or species not in (98, 99):
            self.reason = 'switching_to_actual_krabby'
            # Once a switch was observed, never repeatedly switch back after a
            # faint or another controller's forced replacement.
            if self.switches_observed: return self._stop('active_battler_changed')
            if info.get('main'):
                if info.get('y') != 1: return self._button(3)
                if info.get('x') != 2: return self._button(2)
                return self._button(4)  # PKMN, never RUN at (2,2).
            if info.get('moves') or SurfAcquisition._pack_visible(env, lines): return self._button(5)
            if 'SWITCH' in text and 'STATS' in text:
                action = select_row(lines, 'SWITCH')
                return self._button(action if action is not None else 5)
            if info.get('party') and any('>' in row for row in lines):
                cursor = env.read('wMenuCursorY')
                return self._button(0 if cursor < self.target_slot else 3 if cursor > self.target_slot else 4)
            return self._button(4)
        self.switches_observed = 1
        hp, maximum = _word(env, 'wBattleMonHP'), _word(env, 'wBattleMonMaxHP')
        # Sleep/poison/burn/freeze/paralysis, confusion, Encore or transformation
        # invalidate the controlled attack plan. Capture immediately instead.
        if (not maximum or hp < .4*maximum or env.read('wBattleMonStatus') or
                env.read('wEnemyMonStatus') or env.read('wPlayerSubStatus3') & 128 or
                env.read('wPlayerSubStatus5') & 24):
            return self._stop('health_or_status_requires_balls')
        choices = []
        disabled = info.get('disabled_move', env.read('wDisabledMove'))
        for i, (move, n) in enumerate(zip(ids, pp)):
            if not n or move == disabled: continue
            bound = conservative_damage_bound(env, move)
            # A two-HP margin remains even at maximum critical damage.
            if bound is not None and bound < enemy_hp-2:
                choices.append((bound, i, move))
        if not choices: return self._stop('no_safe_usable_attack')
        self.last_bound, selected, self.last_move = max(choices)
        self.reason = 'controlled_weakening'
        if info.get('main'):
            if info.get('y') != 1: return self._button(3)
            if info.get('x') != 1: return self._button(1)
            return self._button(4)
        if info.get('moves'):
            cursor = info.get('y', env.read('wMenuCursorY'))-1
            return self._button(0 if cursor < selected else 3 if cursor > selected else 4)
        if info.get('party') or SurfAcquisition._pack_visible(env, lines): return self._button(5)
        return self._button(4)

    def telemetry(self):
        return dict(done=self.done, reason=self.reason, target_slot=self.target_slot,
                    buttons=self.buttons, buttons_remaining=max(0, 120-self.buttons),
                    pp_uses=self.pp_uses, pp_uses_remaining=max(0, 6-self.pp_uses),
                    switches_observed=self.switches_observed, last_bound=self.last_bound,
                    last_move=self.last_move, start_hp=self.start_hp, latest_hp=self.latest_hp)


def compatible_party_slot(env):
    species = env.read('wPartySpecies', 6)
    for i in range(min(6, env.read('wPartyCount'))):
        if species[i] in (0, 253, 255): continue
        if species[i] in COMPATIBLE or 127 in env.read(f'wPartyMon{i+1}Moves', 4):
            return i+1
    return None


class WaterfallCarrierAcquisition:
    def __init__(self, max_actions=1600, max_casts=20, max_balls=12, max_targets=2):
        self.max_actions = max(0, max_actions)
        self.max_casts = min(20, max(0, max_casts))
        self.max_balls = min(12, max(0, max_balls))
        self.max_targets = min(2, max(0, max_targets))
        self.enabled = self.owns_menu = self.complete = self.needs_balls = False
        self.phase = 'inactive'
        self.failure = None
        self.compatible_slot = None
        self.buttons = self.casts = self.total_ball_uses = self.target_encounters = 0
        self._engaged = self._cast_pending = False
        self._last_total = self._last_button = self._encounter = None
        self._clean = 0
        self.weakening = None

    def telemetry(self):
        return dict(phase=self.phase, failure=self.failure, complete=self.complete,
                    needs_balls=self.needs_balls, compatible_slot=self.compatible_slot,
                    buttons=self.buttons, buttons_remaining=max(0, self.max_actions-self.buttons),
                    casts=self.casts, casts_remaining=max(0, self.max_casts-self.casts),
                    balls_used=self.total_ball_uses, balls_remaining=max(0, self.max_balls-self.total_ball_uses),
                    targets=self.target_encounters, targets_remaining=max(0, self.max_targets-self.target_encounters),
                    weakening=self.weakening.telemetry() if self.weakening else None)

    def _button(self, button):
        self.buttons += 1; self._last_button = button; self.owns_menu = True
        return button

    def _fail(self, reason, balls=False):
        self.failure = reason; self.needs_balls = balls
        self.phase = 'blocked'; self.owns_menu = False
        return None

    def action(self, env, info=None, enabled=False):
        info = info or {}
        self.owns_menu = False
        self.compatible_slot = compatible_party_slot(env)
        if enabled: self.enabled = True
        if self.complete:
            if self.compatible_slot: return None
            self.complete = False
            return self._fail('compatible_carrier_left_party')
        if self.compatible_slot and not self._engaged:
            self.complete = True; self.phase = 'complete'; return None
        if not self.enabled: return None
        battle = env.state.get('battle', 0)
        inventory = ball_inventory(env)
        total = sum(n for item, n in inventory if item in BALL_NAMES)
        if self._engaged and self._last_total is not None:
            self.total_ball_uses += max(0, self._last_total-total)
        self._last_total = total
        if self.failure and not self.compatible_slot: return None
        if self.buttons >= self.max_actions: return self._fail('carrier_button_budget_exhausted')
        lines = screen_lines(env); text = ' '.join(lines)
        pack = SurfAcquisition._pack_visible(env, lines)
        submenu = SurfAcquisition._submenu(lines)
        start = all(word in text for word in ('PACK', 'SAVE', 'OPTION'))
        if self.compatible_slot:
            self.phase = 'cleanup'
            if 'DEL' in text and 'END' in text:
                return self._button(4 if self._last_button == 6 else 6)
            if 'NICKNAME' in text and 'YES' in text and 'NO' in text:
                button = select_row(lines, 'NO')
                return self._button(button if button is not None else 0)
            self._clean = 0 if battle or env.read('wScriptMode') or pack or submenu or start else self._clean+1
            if self._clean >= 3:
                self.complete = True; self.phase = 'complete'; self.failure = None; self.needs_balls = False
                return None
            return self._button(4 if battle or env.read('wScriptMode') else 5)
        if battle:
            if (battle != 1 or env.state.get('map_name') != 'ECRUTEAK_CITY'
                    or env.read('wBattleType') != 4 or env.read('wEnemyMonSpecies') != 60):
                self._encounter = None
                return None
            if not self._engaged: return None
            current = getattr(env, 'current_battle', None) or {}
            key = current.get('start_action', 'current')
            if self._encounter != key:
                if self.target_encounters >= self.max_targets:
                    return self._fail('carrier_target_encounter_budget_exhausted')
                self.target_encounters += 1; self._encounter = key
                self.weakening = _SafeWeakening()
            self._cast_pending = False
            if info.get('forced_party_slot') or info.get('hp', 1) <= 0: return None
            if self.total_ball_uses >= self.max_balls: return self._fail('carrier_ball_budget_exhausted')
            if not total: return self._fail('carrier_needs_existing_balls', True)
            action = self.weakening.action(env, info, lines) if self.weakening else None
            if action is not None:
                self.phase = 'weakening'
                return self._button(action)
            self.phase = 'capture'
            if info.get('main'):
                if info.get('y') != 2: return self._button(0 if info.get('y', 1) < 2 else 3)
                if info.get('x') != 1: return self._button(1)
                return self._button(4)
            if info.get('moves'): return self._button(5)
            if submenu:
                if env.read('wCurItem') not in BALL_NAMES: return self._button(5)
                button = select_row(lines, 'USE')
                return self._button(button if button is not None else 5)
            if pack:
                if env.read('wCurPocket') != 1: return self._button(SurfAcquisition._pocket_button(env, 1))
                preferred = next(item for item in (5, 4, 2) if any(i == item and n for i, n in inventory))
                index = next(i for i, (item, _) in enumerate(inventory) if item == preferred)
                return self._button(SurfAcquisition._list_button(env, lines, BALL_NAMES[preferred], index))
            if info.get('party'): return self._button(5)
            return self._button(4)
        self._encounter = None
        if env.state.get('map_name') != 'ECRUTEAK_CITY':
            self.phase = 'waiting_ecruteak'; return None
        if (env.state.get('x'), env.state.get('y')) != (27, 16):
            self.phase = 'waiting_shore'; return None
        if env.read('wPlayerState') in (4, 8):
            self.phase = 'waiting_land'; return None
        if env.read('wPartyCount') >= 6: return self._fail('party_full_no_waterfall_carrier')
        keys_count = min(25, env.read('wNumKeyItems'))
        keys = list(env.read('wKeyItems', max(2, keys_count)))[:keys_count]
        if GOOD_ROD not in keys: return self._fail('actual_good_rod_missing')
        if not total: return self._fail('carrier_needs_existing_balls', True)
        if self.total_ball_uses >= self.max_balls: return self._fail('carrier_ball_budget_exhausted')
        if self.target_encounters >= self.max_targets: return self._fail('carrier_target_encounter_budget_exhausted')
        if self.casts >= self.max_casts and not self._cast_pending:
            return self._fail('carrier_cast_budget_exhausted')
        self._engaged = True
        if start:
            button = select_row(lines, 'PACK')
            return self._button(button if button is not None else 0)
        if submenu:
            if env.read('wCurItem') != GOOD_ROD: return self._button(5)
            button = select_row(lines, 'USE')
            if button == 4 and not self._cast_pending:
                if self.casts >= self.max_casts: return self._fail('carrier_cast_budget_exhausted')
                self.casts += 1; self._cast_pending = True; self.phase = 'fishing_wait'
            return self._button(button if button is not None else 5)
        if pack:
            if env.read('wCurPocket') != 2: return self._button(SurfAcquisition._pocket_button(env, 2))
            return self._button(SurfAcquisition._list_button(env, lines, 'GOOD ROD', keys.index(GOOD_ROD)))
        if env.read('wScriptMode'): return self._button(4 if text.strip() else 0)
        self._cast_pending = False
        if self.casts >= self.max_casts: return self._fail('carrier_cast_budget_exhausted')
        if env.read('wPlayerDirection') & 12 != 4: return self._button(3)
        self.phase = 'fishing_menu'
        return self._button(6)

    __call__ = action
