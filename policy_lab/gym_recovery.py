"""Bounded, search-only recovery from repeated underlevelled Violet Gym losses.

Call once on every guided-policy step, including battle and healing steps, to
attribute completed battle records to their observed starting map. Use a returned
button only after the existing battle and healing handlers. This helper never
changes game memory or the neural baseline.
"""
from policy_lab.navigation import live_path


CYNDAQUIL_LINE = frozenset((155, 156, 157))
EMBER = 52
# Matching Gold Route31.blk + johto_collision.asm: both tiles are TALL_GRASS
# (0x18), connected in both directions, west of Wade's trainer sight line.
# The gap at x=9 provides a return path to the gate without climbing a ledge.
GRASS_PAIR = ((8, 10), (9, 10))
RECOVERY_MAPS = frozenset(('VIOLET_GYM', 'VIOLET_POKECENTER_1F',
                         'VIOLET_CITY', 'ROUTE_31_VIOLET_GATE', 'ROUTE_31'))


class GymRecovery:
    def __init__(self):
        self._env = None
        self._last_step = -1
        self._record_count = 0
        self._gym_battles = set()
        self.gym_losses = 0
        self.active = False
        self.activations = 0
        self.phase = 'inactive'
        self.buttons = 0

    def _observe(self, env):
        records = getattr(env, 'battle_records', ())
        steps = int(env.steps)
        if (self._env is not env or steps < self._last_step
                or len(records) < self._record_count):
            self.__init__()
            self._env = env
        self._last_step = steps
        current = getattr(env, 'current_battle', None)
        if (env.state['map_name'] == 'VIOLET_GYM' and env.state['battle'] == 2
                and current and current.get('mode') == 'trainer'
                and current.get('start_action') is not None):
            self._gym_battles.add(current['start_action'])
        for record in records[self._record_count:]:
            start = record.get('start_action')
            if (start in self._gym_battles and record.get('mode') == 'trainer'
                    and record.get('outcome') == 'loss'):
                self.gym_losses += 1
            self._gym_battles.discard(start)
        self._record_count = len(records)

    def recovery_action(self, env):
        """Return one ordinary button or None; caller retains combat/heal priority."""
        self._observe(env)
        s = env.state
        eligible = (s.get('party', 0) > 0 and s.get('badges', 0) == 0
                    and s.get('levels', [0])[0] < 12
                    and env.read('wPartyMon1Species') in CYNDAQUIL_LINE
                    and EMBER not in env.read('wPartyMon1Moves', 4))
        if not eligible:
            self.active = False
            self.phase = 'ready' if self.gym_losses >= 2 else 'inactive'
            return None
        if not self.active and self.gym_losses >= 2:
            self.active = True
            self.activations += 1
        if not self.active:
            return None
        # Never select a combat move, escape, or dismiss a learning prompt here.
        if s['battle']:
            self.phase = 'training_battle'
            return None
        name = s['map_name']
        if name not in RECOVERY_MAPS:
            self.phase = 'outside_recovery_route'
            return None
        if env.read('wScriptMode'):
            self.phase = 'dialogue'
            action = 4
        else:
            from v3.combat import word
            if any(word(env, text) for text in ('SAVE', 'OPTION', 'ITEMS', 'CANCEL')):
                self.phase = 'close_menu'
                action = 5
            else:
                self.phase = 'train_to_ember' if name == 'ROUTE_31' else 'reach_route31_grass'
                if name == 'VIOLET_GYM':
                    targets, exit_action = ((4, 15), (5, 15)), 0
                elif name == 'VIOLET_POKECENTER_1F':
                    targets, exit_action = ((3, 7), (4, 7)), 0
                elif name == 'VIOLET_CITY':
                    targets, exit_action = ((39, 24), (39, 25)), 2
                elif name == 'ROUTE_31_VIOLET_GATE':
                    targets, exit_action = ((9, 4), (9, 5)), 2
                else:
                    point = (s['x'], s['y'])
                    target = GRASS_PAIR[1] if point == GRASS_PAIR[0] else GRASS_PAIR[0]
                    targets, exit_action = (target,), 4
                action = live_path(env, targets, exit_action, weighted=True)
        if action is not None:
            self.buttons += 1
        return action

    __call__ = recovery_action
