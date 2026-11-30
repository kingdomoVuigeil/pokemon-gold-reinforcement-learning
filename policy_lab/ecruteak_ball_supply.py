"""One explicitly activated, bounded Ecruteak Poke Ball shopping trip.

For catch-rate255 Poliwag, matching Gold caps the Great/Ultra multiplier before
HP scaling: Poke Ball has the same odds. One12-ball purchase costs2400,
less than old five Great Balls3000. This is finite, not a shopping loop.
Ordinary buttons only. Matching source: maps/EcruteakMart.asm, data/items/
marts.asm and attributes.asm, engine/items/{mart,buy_sell_toss}.asm.
Caller adds ECRUTEAK_MART to its navigation graph and calls activate() when
capture supplies are exhausted. Completion requires inventory AND money proof. The default3000 reserve is
strict; insufficient money yields an explicit failure, never hidden overspending.
"""
from policy_lab.surf_acquisition import screen_lines, select_row, ball_inventory


class EcruteakBallSupply:
    def __init__(self, quantity=12, max_actions=600, pathfinder=None, reserve=3000):
        self.quantity = min(12, max(1, quantity))
        self.reserve = max(0, int(reserve))
        self.max_actions = max_actions
        self.pathfinder = pathfinder
        self.phase = 'inactive'
        self.failure = None
        self.completed = False
        self.owns_menu = False
        self.active = False
        self.buttons = 0
        self.bought = 0
        self.before_money = self.before_balls = None
        self.planned_quantity = 0

    def activate(self):
        if self.completed or self.failure: return False
        self.active = True
        if self.phase == 'inactive': self.phase = 'to_mart'
        return True

    def _button(self, action):
        if action is None: return None
        self.buttons += 1
        return action

    def _fail(self, reason):
        self.failure = reason; self.phase = 'blocked'; self.active = False
        self.owns_menu = False
        return None

    def _path(self, env, targets, exit_action):
        if self.pathfinder is None:
            from policy_lab.navigation import live_path
            return live_path(env, targets, exit_action)
        return self.pathfinder(env, targets, exit_action)

    def action(self, env, info=None, enabled=False):
        if enabled: self.activate()
        self.owns_menu = False
        if not self.active or self.completed or self.failure: return None
        if env.state.get('battle'): return None  # Finish ordinary combat first.
        if self.buttons >= self.max_actions: return self._fail('ball_supply_button_budget_exhausted')
        name = env.state.get('map_name')
        if name not in ('ECRUTEAK_CITY', 'ECRUTEAK_MART'): return None
        money = int.from_bytes(bytes(env.read('wMoney', 3)), 'big')  # Not BCD.
        poke = sum(n for item, n in ball_inventory(env) if item == 5)
        if self.before_money is None:
            self.before_money, self.before_balls = money, poke
            self.planned_quantity = min(self.quantity, max(0, money-self.reserve)//200, 99-poke)
            if self.planned_quantity < 1: return self._fail('cannot_afford_poke_ball_above_reserve_or_stack_full')
        delta = poke-self.before_balls
        if delta > 0 and not self.bought:
            if not (self.phase == 'confirming' and delta <= self.planned_quantity
                    and self.before_money-money == delta*200):
                return self._fail('unexpected_inventory_or_money_change')
            self.bought = delta; self.phase = 'exit_mart'
        lines = screen_lines(env); text = ' '.join(lines)
        if name == 'ECRUTEAK_CITY':
            if self.bought:
                self.phase = 'return_shore'
                if (env.state['x'], env.state['y']) == (27, 16):
                    if env.read('wPlayerDirection') & 12 != 4: return self._button(3)
                    self.completed = True; self.active = False; self.phase = 'complete'
                    return None
                return self._button(self._path(env, ((27, 16),), 3))
            self.phase = 'to_mart'
            return self._button(self._path(env, ((29, 21),), 3))
        # Visible nested UI takes priority over wScriptMode, which stays set
        # throughout the mart. Never A-spam a top menu merely because it is1.
        top = all(word in text for word in ('BUY', 'SELL', 'QUIT'))
        yesno = 'YES' in text and 'NO' in text
        if self.bought:
            if top or yesno or 'POKE BALL' in text or env.read('wScriptMode'):
                self.owns_menu = True; return self._button(5)
            return self._button(self._path(env, ((2, 7), (3, 7)), 0))
        if 'ENOUGH MONEY' in text or 'MORE ITEMS' in text:
            return self._fail('mart_rejected_money_or_bag_capacity')
        if yesno:
            self.owns_menu = True
            if env.read('wCurItem') != 5 or env.read('wItemQuantityChange') != self.planned_quantity:
                return self._button(select_row(lines, 'NO') if select_row(lines, 'NO') is not None else 5)
            action = select_row(lines, 'YES')
            if action == 4: self.phase = 'confirming'
            return self._button(action if action is not None else 5)
        raw = env.read('wTilemap', 360)
        if 'HOW MANY' in text and raw[16*20+8] == 0xf1:
            self.owns_menu = True; self.phase = 'quantity'
            if env.read('wCurItem') != 5: return self._button(5)
            current = env.read('wItemQuantityChange')
            # UP increases quantity; DOWN decreases. Read after each press to
            # handle held-button repeat and avoid wrapping from1 to99.
            return self._button(3 if current < self.planned_quantity else 0 if current > self.planned_quantity else 4)
        if top:
            self.owns_menu = True; self.phase = 'buy_menu'
            action = select_row(lines, 'BUY')
            return self._button(action if action is not None else 5)
        if 'POKE BALL' in text and any('>' in row for row in lines):
            self.owns_menu = True; self.phase = 'choose_poke_ball'
            action = select_row(lines, 'POKE BALL')
            return self._button(action if action is not None else 3)
        if env.read('wScriptMode'):
            self.owns_menu = True
            return self._button(4)
        if (env.state['x'], env.state['y']) == (3, 3):
            return self._button(4 if env.read('wPlayerDirection') & 12 == 8 else 1)
        return self._button(self._path(env, ((3, 3),), 1))

    __call__ = action
