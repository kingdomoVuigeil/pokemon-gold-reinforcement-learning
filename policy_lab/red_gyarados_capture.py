"""Optional, bounded ordinary-button capture of Gold's scripted shiny Gyarados.

Caller must disable RUN in fallback combat for this encounter. None yields to
that combat policy, including when the optional capture budget is exhausted.
No emulator state is written. A Red Scale or quest flag is not catch evidence.
"""
from policy_lab.surf_acquisition import (BALL_NAMES, SurfAcquisition,
    ball_inventory, screen_lines, select_row)


def _word(env, name):
    return int.from_bytes(bytes(env.read(name, 2)), 'big')


def _count_gyarados(env):
    return list(env.read('wPartySpecies', 6))[:min(6, env.read('wPartyCount'))].count(130)


def red_encounter(env):
    return (env.state.get('map_name') == 'LAKE_OF_RAGE'
            and env.state.get('battle') == 1
            and env.read('wEnemyMonSpecies') == 130
            and env.read('wBattleType') == 7)  # BATTLETYPE_FORCESHINY, Gold.


class RedGyaradosCapture:
    def __init__(self, max_balls=6, max_actions=400):
        self.max_balls = min(6, max(0, max_balls))
        self.max_actions = max(0, max_actions)
        self.phase = 'waiting'
        self.owns_menu = self.caught = False
        self.failure = None
        self.total_ball_uses = self.buttons = self.weaken_calls = 0
        self._engaged = self._weaken_done = False
        self._previous_total = self._party_before = self._start_hp = None
        self._pp_before = None
        self._last_button = None
        self._clean = 0
        self._encounter_closed = False

    def _button(self, value):
        self.buttons += 1
        self._last_button = value
        self.owns_menu = True
        return value

    def _fail(self, reason):
        self.failure = reason
        self.phase = 'yield_combat'
        self.owns_menu = False
        return None

    @staticmethod
    def _pp(env, info):
        return (env.read('wCurBattleMon'), tuple(info.get('ids', ())),
                tuple(int(p) & 63 for p in info.get('pp', ())))

    @staticmethod
    def _safe_weakening(env, info):
        # Conservative risk screen, not a damage guarantee. Bound every usable
        # ordinary damaging move with the larger stat ratio, STAB, and critical
        # factor. Missing observations or unusual moves mean throw at full HP.
        known = {15: 50, 33: 35, 52: 40, 53: 95, 70: 80, 98: 40,
                 172: 60, 9: 75, 11: 55, 145: 20, 55: 40}
        hp = env.state.get('enemy_hp', 0)
        level = env.read('wBattleMonLevel')
        atk, spa = _word(env, 'wBattleMonAttack'), _word(env, 'wBattleMonSpclAtk')
        defense, spd = _word(env, 'wEnemyMonDefense'), _word(env, 'wEnemyMonSpclDef')
        if min(hp, level, atk, spa, defense, spd) <= 0 or info.get('hp', 0) <= .6:
            return False
        upper = []
        for move, pp, power, effect in zip(info.get('ids', ()), info.get('pp', ()),
                                         info.get('power', ()), info.get('effect', ())):
            if not pp or power <= 0 or effect <= 0: continue
            if move not in known: return False
            damage = ((2*level/5+2)*known[move]*max(atk/defense, spa/spd)/50+2)
            upper.append(damage*1.5*effect*2+2)
        return bool(upper) and max(upper) < hp*.9

    def action(self, env, info=None):
        info = info or {}
        self.owns_menu = False
        active = red_encounter(env)
        if self.phase == 'complete' or (self._encounter_closed and not self.caught):
            return None  # A later unrelated capture cannot satisfy this encounter.
        if self._engaged and not active:
            self._encounter_closed = True  # Inspect this final frame exactly once.
        inventory = ball_inventory(env)
        total = sum(n for item, n in inventory if item in BALL_NAMES)
        if not self._engaged:
            if not active: return None
            self._engaged = True
            self._party_before = _count_gyarados(env)
            self._previous_total = total
            self._start_hp = env.state.get('enemy_hp', 0)
            self._pp_before = self._pp(env, info)
            if env.read('wPartyCount') >= 6: return self._fail('party_full_optional_capture_skipped')
            self.phase = 'weaken' if info.get('enemy_hp', 1) > .55 and self._safe_weakening(env, info) else 'capture'
        # Debit can arrive on the final frame after battle mode becomes zero.
        if self._previous_total is not None:
            self.total_ball_uses += max(0, self._previous_total-total)
        self._previous_total = total
        if _count_gyarados(env) > self._party_before:
            self.caught = True
        if self.phase == 'complete': return None
        if self.buttons >= self.max_actions: return self._fail('optional_capture_button_budget_exhausted')
        lines = screen_lines(env)
        text = ' '.join(lines)
        # Only an engaged encounter may finish its own capture UI.
        if self.caught:
            self.phase = 'cleanup'
            if 'DEL' in text and 'END' in text:
                return self._button(4 if self._last_button == 6 else 6)
            if 'NICKNAME' in text and 'YES' in text and 'NO' in text:
                choice = select_row(lines, 'NO')
                return self._button(choice if choice is not None else 0)
            if env.state.get('battle') or env.read('wScriptMode'):
                self._clean = 0
                return self._button(4)
            self._clean += 1
            if self._clean < 3: return self._button(5)
            self.phase = 'complete'
            return None
        if self.phase == 'yield_combat': return None
        if not active:
            return self._fail('encounter_ended_without_new_party_gyarados')
        if info.get('forced_party_slot') or info.get('hp', 1) <= 0:
            return None  # Existing forced-switch controller owns this UI.
        if self.total_ball_uses >= self.max_balls:
            return self._fail('optional_capture_ball_budget_exhausted')
        if not total: return self._fail('existing_capture_balls_exhausted')
        if self.phase == 'weaken':
            now = self._pp(env, info)
            before = self._pp_before
            consumed = (now[:2] == before[:2] and any(a > b for a, b in zip(before[2], now[2])))
            changed = now[:2] != before[:2]
            damaged = env.state.get('enemy_hp', 0) < self._start_hp
            self.weaken_calls += 1
            if consumed or damaged or changed or info.get('enemy_hp', 1) <= .55 or self.weaken_calls >= 24:
                self._weaken_done = True
                self.phase = 'capture'
            elif info.get('main') or info.get('moves'):
                return None  # One ordinary combat turn; caller forbids RUN.
            else:
                return self._button(4)
        if info.get('main'):
            if info.get('y') != 2: return self._button(0 if info.get('y', 1) < 2 else 3)
            if info.get('x') != 1: return self._button(1)
            return self._button(4)  # PACK, never bottom-right RUN.
        if info.get('moves'): return self._button(5)
        if SurfAcquisition._submenu(lines):
            if env.read('wCurItem') not in BALL_NAMES: return self._button(5)
            choice = select_row(lines, 'USE')
            return self._button(choice if choice is not None else 5)
        if SurfAcquisition._pack_visible(env, lines):
            if env.read('wCurPocket') != 1:
                return self._button(SurfAcquisition._pocket_button(env, 1))
            preferred = next(item for item in (4, 2, 5) if any(i == item and n for i, n in inventory))
            index = next(i for i, (item, _) in enumerate(inventory) if item == preferred)
            return self._button(SurfAcquisition._list_button(env, lines, BALL_NAMES[preferred], index))
        if info.get('party'): return self._button(5)
        return self._button(4)

    __call__ = action
