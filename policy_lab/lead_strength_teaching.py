"""Explicitly enabled readiness: redundant lead Ember -> Strength.

Caller enables after an observed Chuck loss or the guarded seven-badge
Blackthorn readiness predicate (or an explicitly labelled earned replay). This does not change ordinary HM carrier selection.
All observations are read-only; every action is an ordinary menu button.
"""
from policy_lab.hm_teaching import StrengthTeaching, HM04_INDEX, HM04_ITEM
from policy_lab.surf_acquisition import SurfAcquisition, screen_lines, select_row


class LeadStrengthTeaching(StrengthTeaching):
    def __init__(self, max_actions=500):
        super().__init__(max_actions)
        self.phase = 'inactive'
        self.enabled = False

    def action(self, env, enabled=False):
        if enabled: self.enabled = True
        self.owns_menu = False
        if not self.enabled or self.failure: return None
        if env.state.get('battle'): return None
        count = min(6, env.read('wPartyCount'))
        species = env.read('wPartySpecies', 6)[0] if count else 0
        moves = list(env.read('wPartyMon1Moves', 4)) if count else []
        self.learned_slot = 1 if species in (156, 157) and 70 in moves else None
        if self.complete:
            if self.learned_slot: return None
            return self._block('lead_strength_user_changed_after_completion')
        if species not in (156, 157): return self._block('lead_is_not_quilava_or_typhlosion')
        if self._engaged and species != self.target_species:
            return self._block('lead_identity_changed_during_teaching')
        if self.learned_slot and not self._engaged:
            self.complete = True; self.phase = 'complete'; return None
        if not env.read('wTMsHMs', 57)[HM04_INDEX]: return self._block('actual_hm04_required')
        if not self.learned_slot and not (52 in moves and any(m in moves for m in (172, 53))):
            return self._block('redundant_ember_and_stronger_fire_move_required')
        lines = screen_lines(env); text = ' '.join(lines)
        pack = SurfAcquisition._pack_visible(env, lines)
        submenu = SurfAcquisition._submenu(lines)
        start = all(word in text for word in ('PACK', 'SAVE', 'OPTION'))
        if self.learned_slot:
            self.owns_menu = True; self.phase = 'cleanup'
            party_menu = 'CANCEL' in text and ('ABLE' in text or 'TEACH WHICH' in text)
            self._clean = 0 if pack or submenu or start or party_menu or env.read('wScriptMode') else self._clean+1
            if self._clean >= 3:
                self.complete = True; self.phase = 'complete'; self.owns_menu = False
                return None
            if self.buttons >= self.max_actions: return self._block('lead_strength_cleanup_budget_exhausted')
            return self._button(5)
        if self.buttons >= self.max_actions: return self._block('lead_strength_button_budget_exhausted')
        if not self._engaged:
            self.target_slot = 1; self.target_species = species; self._engaged = True
        self.owns_menu = True; self.phase = 'teaching_lead_strength'
        if 'WHICH MOVE' in text and 'FORGOTTEN' in text:
            if env.read('wPutativeTMHMMove') != 70: return self._block('unexpected_pending_move')
            if env.read('wCurPartyMon') != 0: return self._block('unexpected_forget_party_slot')
            # The only permitted deletion. Never use the generic fallback list.
            slot = moves.index(52)
            current = env.read('wMenuCursorY')-1
            return self._button(0 if current < slot else 3 if current > slot else 4)
        if 'YES' in text and 'NO' in text:
            intended = 'TEACH STRENGTH' in text or ('DELETE' in text and 'STRENGTH' in text)
            label = 'YES' if intended and 'STOP' not in text else 'NO'
            button = select_row(lines, label)
            return self._button(button if button is not None else 5)
        active_party = any('>' in row and row.index('>') < 6 for row in lines)
        if (active_party and env.read('wPartyMenuActionText') == 3 and
                ('TEACH WHICH' in text or ('ABLE' in text and 'CANCEL' in text))):
            return self._button(3 if env.read('wMenuCursorY') > 1 else 4)
        if start:
            button = select_row(lines, 'PACK')
            return self._button(button if button is not None else 0)
        if submenu:
            if env.read('wCurItem') != HM04_ITEM: return self._button(5)
            button = select_row(lines, 'USE')
            return self._button(button if button is not None else 0)
        if pack:
            if env.read('wCurPocket') != 3: return self._button(SurfAcquisition._pocket_button(env, 3))
            index = sum(bool(n) for n in env.read('wTMsHMs', 57)[:HM04_INDEX])
            return self._button(SurfAcquisition._list_button(env, lines, 'H4 STRENGTH', index, tm=True))
        if any(word in text for word in ('BOOTED', 'CONTAINED', 'LEARN', 'STRENGTH', 'FORGET', 'COMPATIBLE')):
            return self._button(4)
        if env.read('wScriptMode'): return self._button(4 if text.strip() else 0)
        return self._button(6)

    __call__ = action
