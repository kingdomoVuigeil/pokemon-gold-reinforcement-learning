"""Bounded search-only setup; caller keeps the existing ordinary combat policy.

The matching Gold source gives Smokescreen one accuracy drop. Two successful
drops reduce neutral accuracy to 60%; Rollout's chain ends when it misses.
These are candidate tactics, not a claim of verified improved gameplay.
"""

SMOKESCREEN = 108
TARGETS = {'AZALEA_TOWN': 159, 'GOLDENROD_GYM': 241}  # Croconaw, Miltank


def sudowoodo_skip_action(env, info):
    """Hybrid-only optional quest skip: Gold clears this roadblock after RUN.

    The caller must explicitly enable this candidate. Keep raw flee metrics;
    this is an intentional quest skip, never a battle victory. Two failed RUN
    attempts fall back to ordinary combat. Every trainer fight is excluded.
    """
    if (env.state.get('battle') != 1 or env.state.get('map_name') != 'ROUTE_36'
            or env.read('wEnemyMonSpecies') != 185 or info.get('hp', 0) <= 0
            or info.get('forced_party_slot') or info.get('naming')):
        return None
    from policy_lab.navigation import event_set
    if (not event_set(env, 'EVENT_GOT_SQUIRTBOTTLE')
            or event_set(env, 'EVENT_FOUGHT_SUDOWOODO')
            or (getattr(env, 'current_battle', None) or {}).get('run_attempts', 0) >= 2):
        return None
    if info.get('main'):
        if info.get('y') != 2:return 0 if info.get('y', 1) < 2 else 3
        if info.get('x') != 2:return 2 if info.get('x', 1) < 2 else 1
        return 4
    if info.get('moves') or info.get('bag') or info.get('party'):return 5
    return 4


class BattleTactics:
    """Observe every guided battle step, and return a button or None.

Observe even when another handler has priority so PP expenditure is not lost.
Buttons navigate actual FIGHT/move menus; no game state is written.
"""
    def __init__(self):
        self.total_pp_uses = 0
        self._reset_opponent()

    def _reset_opponent(self, key=None):
        self.key = key
        self.attempts = 0
        self.accuracy_drops = 0
        self._previous_pp = None
        self._previous_accuracy = None
        self._previous_own_slot = None
        self._previous_move_slot = None

    def _observe(self, env, info):
        battle = getattr(env, 'current_battle', None)
        if (env.state.get('battle') != 2 or not battle
                or battle.get('mode') != 'trainer' or battle.get('start_action') is None):
            self._reset_opponent()
            return False
        key = (battle['start_action'], env.read('wCurOTMon'))
        if key != self.key:
            self._reset_opponent(key)
        accuracy = env.read('wEnemyAccLevel')
        own_slot = env.read('wCurBattleMon')
        ids, pp = info.get('ids', ()), info.get('pp', ())
        smoke = next((i for i, move in enumerate(ids) if move == SMOKESCREEN and i < len(pp)), None)
        current_pp = (int(pp[smoke]) & 63) if smoke is not None else None
        if (self._previous_pp is not None and current_pp is not None
                and own_slot == self._previous_own_slot and smoke == self._previous_move_slot):
            # Count actual PP consumption, not held-A calls or menu navigation.
            spent = max(0, self._previous_pp - current_pp)
            self.attempts += spent
            self.total_pp_uses += spent
        if self._previous_accuracy is not None:
            self.accuracy_drops += max(0, self._previous_accuracy - accuracy)
        self._previous_pp = current_pp
        self._previous_accuracy = accuracy
        self._previous_own_slot = own_slot
        self._previous_move_slot = smoke
        return True

    def action(self, env, info):
        if not self._observe(env, info):
            return None
        if (TARGETS.get(env.state.get('map_name')) != env.read('wEnemyMonSpecies')
                or info.get('hp', 0) <= .60
                or info.get('naming') or info.get('party') or info.get('bag')
                or info.get('forced_party_slot')
                or self.attempts >= 3 or self.accuracy_drops >= 2
                or not 6 <= self._previous_accuracy <= 13):
            return None
        ids, pp = info.get('ids', ()), info.get('pp', ())
        slot = next((i for i, move in enumerate(ids) if move == SMOKESCREEN and i < len(pp)
                     and (int(pp[i]) & 63) > 0), None)
        if slot is None or info.get('disabled_move') == SMOKESCREEN:
            return None
        if info.get('main'):
            if info.get('y') != 1: return 3 if info.get('y', 1) > 1 else 0
            if info.get('x') != 1: return 1 if info.get('x', 1) > 1 else 2
            return 4
        if info.get('moves'):
            cursor = int(info.get('y', 0)) - 1
            if not 0 <= cursor < len(ids):
                return None
            return 0 if cursor < slot else 3 if cursor > slot else 4
        return None  # Dialogue and ambiguous screens belong to normal combat.

    __call__ = action
