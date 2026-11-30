"""Finite Indigo supplies plus one observed-loss/Center-heal refill.

Ordinary menus/read-only RAM. Existing stock offsets modest target quantities;
exact inventory AND cash debit prove each transaction. The initial shop has
earned-save validation; the new retry path still requires its own live replay.
"""
from policy_lab.surf_acquisition import screen_lines,select_row

PRICES={16:1200,38:600,39:1500}
NAMES={16:'HYPER POTION',38:'FULL HEAL',39:'REVIVE'}
SHOP_NAMES=('ULTRA BALL','MAX REPEL','HYPER POTION','MAX POTION','FULL RESTORE','REVIVE','FULL HEAL')


def stock_items(env):
    count=env.read('wNumItems')
    if not 0<=count<=20:return None
    raw=env.read('wItems',2*count) if count else []
    if len(raw)!=2*count:return None
    result={}
    for i in range(count):
        item,n=raw[2*i:2*i+2]
        if item in (0,255) or not 1<=n<=99 or item in result:return None
        result[item]=n
    return result


def supply_plan(stock,money,lead_max_hp,reserve=3000,max_spend=7500,hp_recoveries=4):
    """Four/five HP recoveries, two status cures, one revive; credit stock."""
    if lead_max_hp<=0:raise ValueError('actual lead maximum HP required')
    if type(hp_recoveries) is not int or hp_recoveries not in (4,5):
        raise ValueError('HP recovery target must be four or five')
    big_heals=sum(stock.get(i,0) for i in (14,15,16))
    small_hp=sum(stock.get(i,0)*n for i,n in ((18,20),(17,50),(46,50),(47,60),(48,80),(72,100)))
    hp_equivalents=big_heals+small_hp//max(1,int(lead_max_hp*.9))
    needs={16:max(0,hp_recoveries-hp_equivalents),38:max(0,2-stock.get(38,0)-stock.get(14,0)),
           39:max(0,1-stock.get(39,0)-stock.get(40,0))}
    budget=min(max_spend,max(0,money-reserve));plan=[];shortfalls={}
    free_slots=20-len(stock)
    for item in (16,38,39):
        wanted=needs[item]
        if not wanted:continue
        if item not in stock and free_slots<=0:
            shortfalls[item]=wanted;continue
        quantity=min(wanted,budget//PRICES[item],99-stock.get(item,0))
        if quantity:
            plan.append(dict(item=item,quantity=quantity,price=PRICES[item]))
            budget-=quantity*PRICES[item]
            if item not in stock:free_slots-=1
        if quantity<wanted:shortfalls[item]=wanted-quantity
    return plan,shortfalls


class IndigoSupply:
    def __init__(self,max_actions=700,reserve=3000,max_spend=7500,pathfinder=None,
                 refill_max_spend=6000,initial_hp_recoveries=4,refill_hp_recoveries=4):
        if type(initial_hp_recoveries) is not int or initial_hp_recoveries not in (4,5):
            raise ValueError('initial HP recovery target must be four or five')
        if type(refill_hp_recoveries) is not int or refill_hp_recoveries not in (4,5):
            raise ValueError('refill HP recovery target must be four or five')
        self.max_actions=max(0,min(700,int(max_actions)))
        self.reserve=max(3000,int(reserve));self.max_spend=max(0,min(7500,int(max_spend)))
        self.refill_max_spend=max(0,min(6000,int(refill_max_spend)))
        self.initial_hp_recoveries=initial_hp_recoveries
        self.refill_hp_recoveries=refill_hp_recoveries
        self.pathfinder=pathfinder;self.buttons=0;self.spent=0
        self.trip='initial';self.trip_buttons=0;self.trip_spent=0
        self.refills_used=0;self.refill_loss=None;self.trips=[]
        self.observed_league_losses=None;self.retry_pending_loss=None
        self.retry_saw_unhealed=False;self.retry_reason='no_observed_new_league_loss'
        self.active=self.completed=self.ready=self.owns_menu=False
        self.phase='inactive';self.failure=None;self.plan=None;self.shortfalls={}
        self.index=0;self.before_money=None;self.before_stock=None;self.confirmed=False
        self.history=[];self._settled=0

    def activate(self):
        if self.completed or self.failure:return False
        self.active=True;return True

    @property
    def trip_spend_limit(self):
        return self.max_spend if self.trip=='initial' else self.refill_max_spend

    def observe_retry(self,env,league_losses,center_healed=False):
        """Observe every guided action; never infer a loss from a return warp.

        The caller supplies its count of actual completed losses whose battle
        starts were observed in League rooms, and its ordinary nurse-heal proof.
        We also require a new count, an unhealed observation after that loss,
        full actual lead HP/status/PP, and the correct map before rearming once.
        A helper first attached to an old save treats its count as a baseline.
        """
        if type(league_losses) is not int or league_losses<0:
            self.retry_reason='invalid_league_loss_count';return False
        if self.observed_league_losses is None:
            self.observed_league_losses=league_losses;return False
        if league_losses<self.observed_league_losses:
            self.retry_reason='league_loss_count_regressed';return False
        if league_losses>self.observed_league_losses:
            self.observed_league_losses=league_losses
            self.retry_pending_loss=league_losses;self.retry_saw_unhealed=False
        if self.refills_used:
            self.retry_reason='refill_allowance_used';return False
        if league_losses>=3:
            self.retry_reason='league_loss_cap_reached';return False
        if self.retry_pending_loss is None:
            return False
        if not center_healed:self.retry_saw_unhealed=True
        if not (self.completed and self.ready) or self.active or self.failure:
            self.retry_reason='initial_supply_not_complete';return False
        if (env.state.get('battle') or
                env.state.get('map_name')!='INDIGO_PLATEAU_POKECENTER_1F'):
            self.retry_reason='awaiting_indigo_return';return False
        if not center_healed or not self.retry_saw_unhealed:
            self.retry_reason='awaiting_new_center_heal';return False
        from policy_lab.league_recovery import lead
        actual=lead(env)
        if (not env.read('wPartyCount') or actual['species'] in (0,253,255) or
                not actual['max_hp'] or actual['hp']!=actual['max_hp'] or
                actual['status'] or actual['pp']!=actual['max_pp']):
            self.retry_reason='actual_lead_not_fully_restored';return False
        stock=stock_items(env)
        if stock is None:
            self.retry_reason='invalid_actual_item_pocket';return False
        money=int.from_bytes(bytes(env.read('wMoney',3)),'big')
        plan,missing=supply_plan(stock,money,actual['max_hp'],self.reserve,
                                 self.refill_max_spend,self.refill_hp_recoveries)
        if not plan and not missing:
            # A loss before spending supplies must not consume the only refill.
            self.retry_pending_loss=None;self.retry_reason='already_stocked_after_loss'
            return False
        self.trips.append(dict(trip=self.trip,spent=self.trip_spent,buttons=self.trip_buttons,
                               ready=self.ready,shortfalls=dict(self.shortfalls)))
        self.refills_used=1;self.refill_loss=self.retry_pending_loss;self.retry_pending_loss=None
        self.trip='refill';self.trip_buttons=self.trip_spent=0
        self.active=True;self.completed=self.ready=self.owns_menu=False
        self.phase='refill_assessing';self.failure=None;self.plan=None;self.shortfalls={}
        self.index=0;self.before_money=self.before_stock=None;self.confirmed=False;self._settled=0
        self.retry_reason='refill_authorized_after_observed_loss_and_heal'
        return True

    def telemetry(self):
        return dict(phase=self.phase,failure=self.failure,active=self.active,
            completed=self.completed,ready=self.ready,buttons=self.buttons,
            buttons_remaining=max(0,self.max_actions-self.trip_buttons),spent=self.spent,
            spending_remaining=max(0,self.trip_spend_limit-self.trip_spent),reserve=self.reserve,
            total_spend_limit=self.max_spend+self.refill_max_spend,
            total_spending_remaining=max(0,self.max_spend+self.refill_max_spend-self.spent),
            lifetime_button_limit=2*self.max_actions,trip=self.trip,trip_buttons=self.trip_buttons,
            trip_spent=self.trip_spent,trip_spend_limit=self.trip_spend_limit,
            initial_hp_recoveries=self.initial_hp_recoveries,
            refill_hp_recoveries=self.refill_hp_recoveries,refills_used=self.refills_used,
            refills_remaining=1-self.refills_used,refill_loss=self.refill_loss,
            observed_league_losses=self.observed_league_losses,retry_pending_loss=self.retry_pending_loss,
            retry_reason=self.retry_reason,trips=list(self.trips),
            plan=self.plan,index=self.index,shortfalls=self.shortfalls,history=list(self.history))

    def _button(self,b):
        if b is None:return None
        self.buttons+=1;self.trip_buttons+=1;self.owns_menu=True;return b
    def _fail(self,reason):
        self.failure=reason;self.phase='blocked';self.active=self.owns_menu=False;return None
    def _path(self,env):
        if self.pathfinder:return self.pathfinder(env,((11,9),),3)
        from policy_lab.navigation import live_path
        return live_path(env,((11,9),),3)

    def action(self,env,info=None,enabled=False):
        if enabled:self.activate()
        self.owns_menu=False
        if not self.active or self.completed or self.failure:return None
        if env.state.get('battle') or env.state.get('map_name')!='INDIGO_PLATEAU_POKECENTER_1F':return None
        if (self.trip_buttons>=self.max_actions or
                self.buttons>=(1+self.refills_used)*self.max_actions):
            return self._fail('indigo_supply_action_budget_exhausted')
        stock=stock_items(env)
        if stock is None:return self._fail('invalid_actual_item_pocket')
        money=int.from_bytes(bytes(env.read('wMoney',3)),'big')
        if self.plan is None:
            maximum=int.from_bytes(bytes(env.read('wPartyMon1MaxHP',2)),'big')
            if not maximum:return self._fail('unknown_actual_lead_hp')
            target=self.initial_hp_recoveries if self.trip=='initial' else self.refill_hp_recoveries
            self.plan,self.shortfalls=supply_plan(stock,money,maximum,self.reserve,
                                                 self.trip_spend_limit,target)
            if not self.plan:
                if self.shortfalls:return self._fail('insufficient_money_or_bag_space_for_supplies')
                self.completed=self.ready=True;self.active=False;self.phase='already_stocked';return None
        rows=screen_lines(env);text=' '.join(rows)
        top=all(word in text for word in ('BUY','SELL','QUIT'))
        yesno='YES' in text and 'NO' in text
        if self.before_stock is not None:
            current=self.plan[self.index];item=current['item'];quantity=current['quantity'];cost=current['price']*quantity
            delta=stock.get(item,0)-self.before_stock.get(item,0)
            if delta or money!=self.before_money:
                if (not self.confirmed or delta!=quantity or self.before_money-money!=cost or
                        any(stock.get(i,0)!=n for i,n in self.before_stock.items() if i!=item) or
                        any(i not in self.before_stock and i!=item for i in stock)):
                    return self._fail('unexpected_inventory_or_money_change')
                self.spent+=cost;self.trip_spent+=cost
                self.history.append(dict(item=item,quantity=quantity,cost=cost,money_after=money,
                                         trip=self.trip,league_loss=self.refill_loss))
                self.index+=1;self.before_stock=None;self.before_money=None;self.confirmed=False
                self.phase='settling_purchase'
        if self.phase=='settling_purchase':
            # Return to BUY/SELL/QUIT after each actual transaction. This avoids
            # treating the old selected item's retained text as the next item.
            if top:self.phase='next_item'
            elif not env.read('wScriptMode') and not yesno and not any(n in text for n in SHOP_NAMES):
                self.phase='next_item'
            else:return self._button(5)
        if self.index>=len(self.plan):
            if env.read('wScriptMode') or top or yesno or any(n in text for n in SHOP_NAMES):return self._button(5)
            self._settled+=1
            if self._settled<2:return self._button(5)
            self.completed=True;self.ready=not self.shortfalls;self.active=False;self.phase='complete';return None
        current=self.plan[self.index];item=current['item'];quantity=current['quantity']
        if self.before_stock is None:
            if (self.trip_spent+current['price']*quantity>self.trip_spend_limit or
                    self.spent+current['price']*quantity>self.max_spend+self.refill_max_spend):
                return self._fail('indigo_supply_spending_budget_exhausted')
            if money-current['price']*quantity<self.reserve:return self._fail('reserve_changed_before_purchase')
            self.before_stock=dict(stock);self.before_money=money
        if 'ENOUGH MONEY' in text or 'MORE ITEMS' in text:return self._fail('mart_rejected_money_or_bag_capacity')
        if yesno:
            if env.read('wCurItem')!=item or env.read('wItemQuantityChange')!=quantity:
                b=select_row(rows,'NO');return self._button(b if b is not None else 5)
            if self.confirmed:return self._button(5)
            b=select_row(rows,'YES')
            if b==4:self.confirmed=True;self.phase='confirming'
            return self._button(b if b is not None else 5)
        if 'HOW MANY' in text:
            self.phase='quantity'
            if env.read('wCurItem')!=item:return self._button(5)
            n=env.read('wItemQuantityChange')
            return self._button(3 if n<quantity else 0 if n>quantity else 4)
        if top:
            self.phase='buy_menu';b=select_row(rows,'BUY')
            return self._button(b if b is not None else 5)
        if any(n in text for n in SHOP_NAMES) and any('>' in row for row in rows):
            self.phase='choosing_item';b=select_row(rows,NAMES[item])
            return self._button(b if b is not None else 0)
        if env.read('wScriptMode'):
            return self._button(4 if any(n in text for n in ('HELP YOU','HERE YOU ARE','ANYTHING ELSE','THANK YOU')) else 5)
        self.phase='to_clerk'
        if (env.state.get('x'),env.state.get('y'))==(11,9):
            return self._button(4 if env.read('wPlayerDirection')&12==4 else 3)
        return self._button(self._path(env))

    __call__=action
