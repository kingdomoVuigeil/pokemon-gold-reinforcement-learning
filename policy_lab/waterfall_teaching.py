"""Bounded ordinary-button HM07 Waterfall teaching for the guided route.

Forks the proven Strength menu sequence without changing that helper. Actual
HM07 inventory and non-egg move127 are separate from successful field use.
Supported carriers are source-verified; every HM, Fire move and Smokescreen is
preserved. No emulator memory or objective flags are written.
"""
from policy_lab.surf_acquisition import SurfAcquisition, screen_lines, select_row, HM_MOVES

WATERFALL = 127
HM07_ITEM = 0xf9
HM07_INDEX = 56
PREFERRED_SPECIES = (60, 61, 62, 186, 120, 121, 130, 118, 119)
# Keep Smokescreen and every HM. Prefer expendable status moves. Waterfall can
# replace a redundant weak Normal attack if all four slots are already filled.
REPLACEMENTS = (106, 43, 45, 39, 111, 33, 10, 11, 98, 145)


def replacement_slot(moves):
    """Zero-based safe replacement; None means no permitted deletion."""
    return next((moves.index(move) for move in REPLACEMENTS
                 if move in moves and move not in HM_MOVES), None)


def party_waterfall(env):
    """Actual learned slot and safe teaching candidate, both one-based."""
    count = min(6, env.read('wPartyCount'))
    species = env.read('wPartySpecies', 6)
    learned = None
    options = []
    for i in range(count):
        if species[i] in (0, 253, 255): continue
        moves = list(env.read(f'wPartyMon{i+1}Moves', 4))
        if WATERFALL in moves and learned is None: learned = i+1
        if species[i] in PREFERRED_SPECIES and (0 in moves or replacement_slot(moves) is not None):
            options.append((PREFERRED_SPECIES.index(species[i]), i+1))
    return learned, min(options)[1] if options else None


class WaterfallTeaching:
    def __init__(self, max_actions=500):
        self.max_actions = max_actions
        self.phase = 'waiting_hm07'
        self.failure = None
        self.complete = False
        self.owns_menu = False
        self.learned_slot = self.target_slot = self.target_species = None
        self.buttons = self._clean = 0
        self._engaged = False

    def _button(self, action):
        self.buttons += 1
        return action

    def _block(self, reason):
        self.failure = reason
        self.phase = 'blocked'
        self.owns_menu = False
        return None

    def action(self, env):
        self.owns_menu = False
        learned, candidate = party_waterfall(env)
        self.learned_slot = learned
        if env.state.get('battle'):
            return None  # Battle menus and move learning from XP have another owner.
        if self.failure: return None
        if learned and not self._engaged:
            self.complete = True; self.phase = 'complete'; return None
        if self.complete:
            if learned: return None
            # Do not report current ability after its actual user left the party.
            self.complete = False; self._engaged = False; self.target_slot = None
        if not env.read('wTMsHMs', 57)[HM07_INDEX]:
            if self._engaged: return self._block('hm07_missing_during_teaching')
            self.phase = 'waiting_hm07'; return None
        lines = screen_lines(env); text = ' '.join(lines)
        pack = SurfAcquisition._pack_visible(env, lines)
        submenu = SurfAcquisition._submenu(lines)
        start = all(word in text for word in ('PACK', 'SAVE', 'OPTION'))
        if learned:
            self.phase = 'cleanup'; self.owns_menu = True
            party_menu = 'CANCEL' in text and ('ABLE' in text or 'TEACH WHICH' in text)
            self._clean = 0 if pack or submenu or start or party_menu or env.read('wScriptMode') else self._clean+1
            if self._clean >= 3:
                self.complete = True; self.phase = 'complete'; self.owns_menu = False
                return None
            if self.buttons >= self.max_actions: return self._block('waterfall_cleanup_budget_exhausted')
            return self._button(5)
        if self.buttons >= self.max_actions: return self._block('waterfall_teaching_button_budget_exhausted')
        if not self._engaged:
            if candidate is None: return self._block('no_compatible_party_slot_with_safe_move_space')
            self.target_slot = candidate
            self.target_species = env.read('wPartySpecies', 6)[candidate-1]
            self._engaged = True
        count = min(6, env.read('wPartyCount'))
        if (self.target_slot > count or
                env.read('wPartySpecies', 6)[self.target_slot-1] != self.target_species):
            return self._block('teaching_target_party_identity_changed')
        self.owns_menu = True; self.phase = 'teaching'
        moves = list(env.read(f'wPartyMon{self.target_slot}Moves', 4))
        if 'WHICH MOVE' in text and 'FORGOTTEN' in text:
            if env.read('wPutativeTMHMMove') != WATERFALL:
                return self._block('unexpected_pending_move_in_forget_menu')
            if env.read('wCurPartyMon') != self.target_slot-1:
                return self._block('unexpected_party_slot_in_forget_menu')
            slot = replacement_slot(moves)
            if slot is None: return self._block('no_safe_waterfall_replacement')
            cursor = env.read('wMenuCursorY')-1
            return self._button(0 if cursor < slot else 3 if cursor > slot else 4)
        if 'YES' in text and 'NO' in text:
            # The move-selection screen itself can retain stale party labels.
            # Approve only the intended HM question or its delete-a-move prompt.
            intended = ('TEACH WATERFALL' in text or
                        (('DELETE' in text or 'MAKE ROOM' in text) and 'WATERFALL' in text))
            label = 'YES' if intended and 'STOP' not in text else 'NO'
            row=next((i for i,line in enumerate(lines) if line[14:].strip(' >')==label),None)
            arrow=next((i for i,line in enumerate(lines) if '>' in line and line.index('>')>=12),None)
            action=0 if row is not None and arrow is not None and arrow<row else 3 if row is not None and arrow is not None and arrow>row else 4 if row is not None and arrow==row else 5
            return self._button(action)
        active_party = any('>' in row and row.index('>') < 6 for row in lines)
        if (active_party and env.read('wPartyMenuActionText') == 3 and
                ('TEACH WHICH' in text or ('ABLE' in text and 'CANCEL' in text))):
            cursor = env.read('wMenuCursorY')
            return self._button(0 if cursor < self.target_slot else 3 if cursor > self.target_slot else 4)
        if start:
            action = select_row(lines, 'PACK')
            return self._button(action if action is not None else 0)
        if submenu:
            if env.read('wCurItem') != HM07_ITEM: return self._button(5)
            action = select_row(lines, 'USE')
            return self._button(action if action is not None else 0)
        if pack:
            if env.read('wCurPocket') != 3:
                return self._button(SurfAcquisition._pocket_button(env, 3))
            held = env.read('wTMsHMs', 57)
            index = sum(bool(n) for n in held[:HM07_INDEX])
            return self._button(SurfAcquisition._list_button(env, lines, 'H7 WATERFALL', index, tm=True))
        if any(word in text for word in ('BOOTED', 'CONTAINED', 'LEARN', 'WATERFALL', 'FORGET', 'COMPATIBLE')):
            return self._button(4)
        # Proven Surf repair: START/Pack set ScriptMode too. Inspect visible
        # menus first; A during a blank START transition selects Pokedex.
        if env.read('wScriptMode'):
            return self._button(4 if text.strip() else 0)
        return self._button(6)

    __call__ = action
