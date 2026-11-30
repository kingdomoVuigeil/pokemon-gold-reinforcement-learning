"""Bounded Gold Surf bootstrap, ordinary buttons and read-only observations.

Call before guided combat/navigation, only in explicitly scripted lanes. Caller
routes to Olivine (15,23), facing down, and suspends healing/exploration while
``owns_menu`` is true. No ball purchasing is attempted: ``needs_balls`` and
``failure`` explain that prerequisite. None yields control to the caller.

Source: matching pokegold engine/items/{pack,tmhm,item_effects}.asm,
engine/pokemon/{party_menu,learn}.asm, engine/events/overworld.asm. Pocket/cursor
RAM is used only with visible menu evidence; it is stale during dialogue.
"""

SURF = 57
GOOD_ROD = 59
SURF_HM_INDEX = 52  # 50 TMs, then HM01, HM02, HM03; zero based.
TARGETS = frozenset((98, 120))  # Catch rate225; Corsola60 exhausted two ball batches.
COMPATIBLE = TARGETS | {60, 222}  # Already-owned Poliwag/Corsola remain teachable.
BALL_NAMES = {2: 'ULTRA BALL', 4: 'GREAT BALL', 5: 'POKE BALL'}
HM_MOVES = frozenset((15, 19, 57, 70, 148, 250, 127))


def screen_lines(env):
    def char(n):
        if 0x80 <= n <= 0x99: return chr(65 + n - 0x80)
        if 0xa0 <= n <= 0xb9: return chr(65 + n - 0xa0)
        if 0xf6 <= n <= 0xff: return str(n - 0xf6)
        return {0xed: '>', 0xe3: '-', 0xea: 'E', 0xf3: '/', 0xe6: '?'}.get(n, ' ')
    raw = env.read('wTilemap', 360)
    return [''.join(map(char, raw[y*20:y*20+20])) for y in range(18)]


def select_row(lines, label):
    """Never interpret a hollow saved cursor as the active submenu cursor."""
    arrow = next((y for y, line in enumerate(lines) if '>' in line), None)
    row = next((y for y, line in enumerate(lines) if label in line), None)
    if arrow is None or row is None: return None
    return 0 if arrow < row else 3 if arrow > row else 4


def ball_inventory(env):
    count = min(12, env.read('wNumBalls'))
    if not count: return []
    raw = env.read('wBalls', count*2)
    return [(raw[i], raw[i+1]) for i in range(0, len(raw), 2)]


def party_surf(env):
    """Return actual learned slot and a supported teaching slot, both 1-based."""
    count = min(6, env.read('wPartyCount'))
    species = env.read('wPartySpecies', 6)
    learned = candidate = None
    for i in range(count):
        if species[i] == 253: continue  # Egg's hidden moves are not usable.
        if SURF in env.read(f'wPartyMon{i+1}Moves', 4): learned = i+1
        if candidate is None and species[i] in COMPATIBLE: candidate = i+1
    return learned, candidate


class SurfAcquisition:
    def __init__(self, max_actions=1800, max_casts=30, max_balls=12, per_encounter_balls=6):
        self.max_actions = max_actions
        self.max_casts = max_casts
        self.max_balls = max_balls
        self.per_encounter_balls = per_encounter_balls
        self.phase = 'waiting'
        self.owns_menu = False
        self.failure = None
        self.needs_balls = False
        self.casts = self.total_ball_uses = self.encounter_ball_uses = 0
        self.buttons = self._clean = 0
        self._last_button = None
        self._last_ball_total = None
        self._encounter = None
        self._engaged = False
        self.surf_slot = None

    def _button(self, button):
        self.buttons += 1
        self._last_button = button
        return button

    def _block(self, reason, needs_balls=False):
        self.failure = reason
        self.needs_balls = needs_balls
        self.phase = 'needs_balls' if needs_balls else 'blocked'
        self.owns_menu = False
        return None

    @staticmethod
    def _pack_visible(env, lines):
        # Pack_InitGFX draws a graphics-only header, not ordinary text. The
        # exact 20-tile row is 0x28..0x3b. CANCEL may be scrolled off screen.
        return (list(env.read('wTilemap', 360)[:20]) == list(range(0x28, 0x3c))
                and any('>' in line for line in lines))

    @staticmethod
    def _submenu(lines):
        return any(line.lstrip(' >').startswith('USE') for line in lines) and any('QUIT' in line for line in lines)

    @staticmethod
    def _pocket_button(env, target):
        pocket = env.read('wCurPocket')
        return 2 if (target-pocket) % 4 in (1, 2) else 1

    @staticmethod
    def _list_button(env, lines, label, index, tm=False):
        selected = select_row(lines, label)
        if selected is not None: return selected
        # Only called within a proven pocket list. These are live scrolling
        # coordinates, unlike saved wBallsPocketCursor during the open menu.
        scroll = env.read('wTMHMPocketScrollPosition' if tm else 'wMenuScrollPosition')
        current = scroll + env.read('wMenuCursorY') - 1
        return 0 if current < index else 3 if current > index else 4

    def _observe_balls(self, env, inventory):
        total = sum(n for item, n in inventory if item in BALL_NAMES)
        battle = getattr(env, 'current_battle', None) or {}
        key = (battle.get('start_action'), env.read('wEnemyMonSpecies')) if env.state.get('battle') == 1 else None
        if key != self._encounter:
            self.encounter_ball_uses = 0
            self._encounter = key
        if self._engaged and self._last_ball_total is not None and (key is not None or self.phase=='capture'):
            spent = max(0, self._last_ball_total-total)
            self.total_ball_uses += spent
            self.encounter_ball_uses += spent
        self._last_ball_total = total
        return total

    def action(self, env, info=None):
        info = info or {}
        lines = screen_lines(env)
        text = ' '.join(lines)
        battle = env.state.get('battle', 0)
        inventory = ball_inventory(env)
        total = self._observe_balls(env, inventory)
        learned, candidate = party_surf(env)
        self.surf_slot = learned
        self.owns_menu = False
        # Permanent bounds require a new helper/review, never silent retries.
        if self.phase == 'blocked': return None
        if self.phase == 'needs_balls':
            if not total: return None
            self.phase = 'waiting'; self.failure = None; self.needs_balls = False
        if self.phase == 'complete': return None
        if not battle and env.state.get('map_name') in ('OLIVINE_POKECENTER_1F','OLIVINE_MART'):
            return None  # Authorized ordinary supply/healing detour; resume at shore.
        # Yield between casts for ordinary Center healing. Never interrupt a
        # visible menu/capture dialogue or let low-health fishing own every turn.
        hp = env.state.get('hp', [1]); maximum = env.state.get('max_hp', [1])
        if (not battle and not learned and candidate is None and not env.read('wScriptMode')
                and not self._pack_visible(env, lines) and not self._submenu(lines)
                and not ('PACK' in text and 'SAVE' in text) and hp[0] < .95*max(1, maximum[0])):
            return None
        if self.buttons >= self.max_actions: return self._block('acquisition_button_budget_exhausted')
        # Never intercept trainer battles, even if menu memory resembles a bag.
        if battle == 2: return None
        if not self._engaged:
            if learned: self.phase = 'complete'; return None
            if env.state.get('map_name') != 'OLIVINE_CITY': return None
            if not env.read('wJohtoBadges') & 8: self.phase = 'waiting_fog_badge'; return None
            if not env.read('wTMsHMs', 57)[SURF_HM_INDEX]: self.phase = 'waiting_hm03'; return None
            key_count = min(25, env.read('wNumKeyItems'))
            keys = env.read('wKeyItems', key_count) if key_count > 1 else [env.read('wKeyItems')] if key_count else []
            if GOOD_ROD not in keys: self.phase = 'waiting_good_rod'; return None
            if candidate is None:
                if env.read('wPartyCount') >= 6: return self._block('party_full_no_supported_surf_user')
                if not total: return self._block('no_capture_balls_buy_at_mart', True)
                if (env.state.get('x'), env.state.get('y')) != (15, 23): self.phase = 'waiting_shore'; return None
            self._engaged = True
            self.phase = 'teaching' if candidate else 'fishing_menu'

        # Finish real capture screens before teaching, including accidental YES.
        if 'DEL' in text and 'END' in text:
            self.owns_menu = True
            return self._button(4 if self._last_button == 6 else 6)
        if 'NICKNAME' in text and 'YES' in text and 'NO' in text:
            self.owns_menu = True
            action = select_row(lines, 'NO')
            return self._button(action if action is not None else 0)

        if battle:
            if env.read('wEnemyMonSpecies') not in TARGETS or info.get('forced_party_slot'):
                return None  # Let normal combat deal with Magikarp/fainting.
            if candidate is not None: return self._button(4)  # Catch aftermath/Pokedex.
            if self.total_ball_uses >= self.max_balls: return self._block('total_ball_budget_exhausted')
            if self.encounter_ball_uses >= self.per_encounter_balls:
                self.phase = 'fishing_wait'; return None  # Normal battle, no repeated spending.
            if not total: return self._block('capture_balls_exhausted_buy_at_mart', True)
            self.phase = 'capture'; self.owns_menu = True
            if info.get('main'):
                if info.get('y') != 2: return self._button(0 if info.get('y', 1) < 2 else 3)
                if info.get('x') != 1: return self._button(1)
                return self._button(4)  # PACK, never RUN.
            if info.get('moves'): return self._button(5)
            if self._submenu(lines):
                action = select_row(lines, 'USE') if env.read('wCurItem') in BALL_NAMES else 5
                return self._button(action if action is not None else 4)
            if self._pack_visible(env, lines):
                if env.read('wCurPocket') != 1: return self._button(self._pocket_button(env, 1))
                preferred = next(item for item in (2, 4, 5) if any(i == item and n for i, n in inventory))
                index = next(i for i, (item, _) in enumerate(inventory) if item == preferred)
                return self._button(self._list_button(env, lines, BALL_NAMES[preferred], index))
            if info.get('party'): return self._button(5)
            return self._button(4)  # Animation/battle text, not a menu guess.

        if learned:
            self.phase = 'cleanup'; self.owns_menu = True
            menu = self._pack_visible(env, lines) or self._submenu(lines) or ('PACK' in text and 'SAVE' in text)
            self._clean = 0 if menu or env.read('wScriptMode') else self._clean+1
            if self._clean >= 3:
                self.phase = 'complete'; self.owns_menu = False; return None
            return self._button(5)
        if candidate is not None:
            self.phase = 'teaching'; self.owns_menu = True
            return self._teach(env, lines, candidate)
        if env.state.get('map_name') != 'OLIVINE_CITY': return self._block('left_olivine_before_capture')
        if self.casts >= self.max_casts: return self._block('fishing_cast_budget_exhausted')
        if self.phase in ('capture', 'fishing_wait'):
            if self._submenu(lines): return self._button(4)  # USE still completing.
            self.phase = 'fishing_menu'
        self.owns_menu = True
        if (env.state.get('x'), env.state.get('y')) != (15, 23):
            self.phase = 'waiting_shore'; self.owns_menu = False; return None
        if env.read('wPlayerDirection') & 12:
            return self._button(0)  # Turn down toward water before START.
        if 'PACK' in text and 'SAVE' in text and 'OPTION' in text:
            action = select_row(lines, 'PACK')
            return self._button(action if action is not None else 4)
        if self._submenu(lines):
            if env.read('wCurItem') != GOOD_ROD: return self._button(5)
            action = select_row(lines, 'USE')
            if action == 4:
                self.casts += 1; self.phase = 'fishing_wait'
            return self._button(action if action is not None else 4)
        if self._pack_visible(env, lines):
            if env.read('wCurPocket') != 2: return self._button(self._pocket_button(env, 2))
            count = min(25, env.read('wNumKeyItems'))
            keys = env.read('wKeyItems', max(2, count))[:count]
            if GOOD_ROD not in keys: return self._block('good_rod_missing_from_key_items')
            return self._button(self._list_button(env, lines, 'GOOD ROD', keys.index(GOOD_ROD)))
        # START and PACK themselves set ScriptMode. Inspect their visible
        # menus first; confirming a blank transition opens Pokedex by default.
        if env.read('wScriptMode'):
            return self._button(4 if text.strip() else 0)
        return self._button(6)

    def _teach(self, env, lines, slot):
        text = ' '.join(lines)
        moves = env.read(f'wPartyMon{slot}Moves', 4)
        active_party_cursor=any('>' in line and line.index('>')<6 for line in lines)
        if 'WHICH MOVE' in text and 'FORGOTTEN' in text:
            if env.read('wCurPartyMon') != slot-1: return self._block('unexpected_teaching_party_slot')
            # Preserve every HM. Prefer a known status move, then any non-HM.
            target = next((i for i, m in enumerate(moves) if m in (43, 106, 45, 39)), None)
            if target is None: target = next((i for i, m in enumerate(moves) if m and m not in HM_MOVES), None)
            if target is None: return self._block('no_replaceable_move_for_surf')
            current = env.read('wMenuCursorY')-1
            return self._button(0 if current < target else 3 if current > target else 4)
        if 'YES' in text and 'NO' in text:
            # Never approve a wrong TM or stop learning the intended move.
            label = 'NO' if ('TEACH ' in text and 'TEACH SURF' not in text) or 'STOP' in text else 'YES'
            action = select_row(lines, label)
            return self._button(action if action is not None else 4)
        if 'TEACH WHICH' in text or ('ABLE' in text and 'CANCEL' in text and active_party_cursor and env.read('wPartyMenuActionText') == 3):
            cursor = env.read('wMenuCursorY')
            return self._button(0 if cursor < slot else 3 if cursor > slot else 4)
        if 'PACK' in text and 'SAVE' in text and 'OPTION' in text:
            action = select_row(lines, 'PACK')
            return self._button(action if action is not None else 4)
        if self._submenu(lines):
            if env.read('wCurItem') != 0xf5: return self._button(5)
            action = select_row(lines, 'USE')
            return self._button(action if action is not None else 4)
        if self._pack_visible(env, lines):
            if env.read('wCurPocket') != 3: return self._button(self._pocket_button(env, 3))
            held = env.read('wTMsHMs', 57)
            index = sum(bool(n) for n in held[:SURF_HM_INDEX])
            return self._button(self._list_button(env, lines, 'H3 SURF', index, tm=True))
        # Text such as 'learned SURF!' must advance, not reopen START.
        if any(t in text for t in ('BOOTED', 'CONTAINED', 'LEARN', 'SURF', 'FORGET', 'COMPATIBLE')):
            return self._button(4)
        if env.read('wScriptMode'):
            return self._button(4 if text.strip() else 0)
        return self._button(6)

    __call__ = action
