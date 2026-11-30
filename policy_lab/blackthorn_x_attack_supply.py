"""Live-validated: separate one-X-Attack Blackthorn purchase candidate.
Item0x31 costs500; city door15,29; clerk1,3 approached3,3 LEFT.
Matching local Gold marts/maps. No item or money writes. Not an Attack boost or win claim.
Only explicit guided activation; baseline unchanged. Keep3000cash and buy once.
"""
from policy_lab.surf_acquisition import screen_lines, select_row


def x_attack_count(env):
    count=env.read('wNumItems')
    if not 0 <= count <= 20:return None
    raw=env.read('wItems',count*2) if count else []
    if len(raw)!=count*2 or any(raw[i] in (0,255) or not 1<=raw[i+1]<=99 for i in range(0,len(raw),2)):return None
    return sum(raw[i+1] for i in range(0,len(raw),2) if raw[i]==0x31)


class BlackthornXAttackSupply:
    def __init__(self, quantity=1, max_actions=600, pathfinder=None, reserve=3000):
        self.quantity = 1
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
        self.before_money = self.before_items = None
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
        if self.buttons >= self.max_actions: return self._fail('x_attack_supply_button_budget_exhausted')
        name = env.state.get('map_name')
        if name not in ('BLACKTHORN_CITY', 'BLACKTHORN_MART'): return None
        money = int.from_bytes(bytes(env.read('wMoney', 3)), 'big')  # Not BCD.
        stock = x_attack_count(env)
        if stock is None: return self._fail('invalid_actual_item_pocket')
        if self.before_money is None:
            self.before_money, self.before_items = money, stock
            if stock >= self.quantity:
                self.completed = True; self.active = False; self.phase = 'already_stocked'; return None
            self.planned_quantity = min(self.quantity-stock, max(0, money-self.reserve)//500, 99-stock)
            if self.planned_quantity < 1: return self._fail('cannot_afford_x_attack_above_reserve_or_stack_full')
        delta = stock-self.before_items
        if delta > 0 and not self.bought:
            if not (self.phase == 'confirming' and delta <= self.planned_quantity
                    and self.before_money-money == delta*500):
                return self._fail('unexpected_inventory_or_money_change')
            self.bought = delta; self.phase = 'exit_mart'
        lines = screen_lines(env); text = ' '.join(lines)
        if name == 'BLACKTHORN_CITY':
            if self.bought:
                self.completed = True; self.active = False; self.phase = 'complete'
                return None
            self.phase = 'to_mart'
            return self._button(self._path(env, ((15, 29),), 3))
        # Visible nested UI takes priority over wScriptMode, which stays set
        # throughout the mart. Never A-spam a top menu merely because it is1.
        top = all(word in text for word in ('BUY', 'SELL', 'QUIT'))
        yesno = 'YES' in text and 'NO' in text
        if self.bought:
            if top or yesno or 'X ATTACK' in text or env.read('wScriptMode'):
                self.owns_menu = True; return self._button(5)
            return self._button(self._path(env, ((2, 7), (3, 7)), 0))
        if 'ENOUGH MONEY' in text or 'MORE ITEMS' in text:
            return self._fail('mart_rejected_money_or_bag_capacity')
        if yesno:
            self.owns_menu = True
            if env.read('wCurItem') != 0x31 or env.read('wItemQuantityChange') != self.planned_quantity:
                return self._button(select_row(lines, 'NO') if select_row(lines, 'NO') is not None else 5)
            action = select_row(lines, 'YES')
            if action == 4: self.phase = 'confirming'
            return self._button(action if action is not None else 5)
        raw = env.read('wTilemap', 360)
        if 'HOW MANY' in text:
            self.owns_menu = True; self.phase = 'quantity'
            if env.read('wCurItem') != 0x31: return self._button(5)
            current = env.read('wItemQuantityChange')
            # UP increases quantity; DOWN decreases. Read after each press to
            # handle held-button repeat and avoid wrapping from1 to99.
            return self._button(3 if current < self.planned_quantity else 0 if current > self.planned_quantity else 4)
        if top:
            self.owns_menu = True; self.phase = 'buy_menu'
            action = select_row(lines, 'BUY')
            return self._button(action if action is not None else 5)
        if any(item in text for item in ('ULTRA BALL','HYPER POTION','MAX POTION','X ATTACK','REVIVE')) and any('>' in row for row in lines):
            self.owns_menu = True; self.phase = 'choose_x_attack'
            action = select_row(lines, 'X ATTACK')
            return self._button(action if action is not None else 0)
        if env.read('wScriptMode'):
            self.owns_menu = True
            return self._button(4 if any(t in text for t in ('HELP YOU','HERE YOU ARE','ANYTHING ELSE','THANK YOU')) else 5)
        if (env.state['x'], env.state['y']) == (3, 3):
            return self._button(4 if env.read('wPlayerDirection') & 12 == 8 else 1)
        return self._button(self._path(env, ((3, 3),), 1))

    def telemetry(self):
        return {**{k:getattr(self,k) for k in ('phase','failure','completed','active','owns_menu','buttons','bought','planned_quantity','before_money','before_items')}, 'buttons_remaining':max(0,self.max_actions-self.buttons), 'cost_limit':500, 'reserve':self.reserve}

    __call__ = action
