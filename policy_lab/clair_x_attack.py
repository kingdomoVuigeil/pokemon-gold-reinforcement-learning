"""Live-validated bounded candidate: one actual X Attack early in each Clair attempt.

Two matched earned-state comparisons verified ordinary purchase/use and Clair wins. Matching Gold item49 costs
500 and raises Attack ONE stage (7->8), not two. UseItemText consumes the item
before RaiseStat: debit and stage proof may arrive on different observations.
"""
from policy_lab.surf_acquisition import SurfAcquisition,screen_lines,select_row

X_ATTACK=49


def x_attack_inventory(env):
    count=env.read('wNumItems')
    if not 0<=count<=20:return None
    raw=env.read('wItems',2*count) if count else []
    if len(raw)!=2*count:return None
    result=[]
    for i in range(count):
        item,n=raw[2*i:2*i+2]
        if item in (0,255) or not 1<=n<=99:return None
        result.append((item,n))
    return result


def _word(env,name):return int.from_bytes(bytes(env.read(name,2)),'big')


class ClairXAttack:
    def __init__(self,max_actions=120):
        self.max_actions=max(0,min(120,int(max_actions)))
        self.encounter=None;self.buttons=0;self.total_spent=0;self.total_proven=0
        self.phase='inactive';self.failure=None;self.owns_menu=False;self.complete=False
        self.attempted=False;self.spent=False;self.pending=False;self.saw_stage_increase=False
        self.before_count=self.before_stage=self.lead_species=None
        self.confirmed_use=False;self._debit_recorded=False;self.history=[]

    def _button(self,button):self.buttons+=1;self.owns_menu=True;return button
    def _fail(self,reason):
        self.failure=reason;self.phase='blocked';self.pending=False;self.owns_menu=False
        return None

    def telemetry(self):
        return dict(phase=self.phase,failure=self.failure,encounter=self.encounter,
            buttons=self.buttons,buttons_remaining=max(0,self.max_actions-self.buttons),
            attempted=self.attempted,spent=self.spent,complete=self.complete,
            pending=self.pending,saw_stage_increase=self.saw_stage_increase,
            before_stage=self.before_stage,uses_remaining=0 if self.attempted else 1,
            total_spent=self.total_spent,total_proven=self.total_proven,history=list(self.history))

    def action(self,env,info=None,enabled=False):
        info=info or {};self.owns_menu=False
        actual=(env.state.get('battle')==2 and env.state.get('map_name')=='BLACKTHORN_GYM_1F'
                and env.read('wOtherTrainerClass')==8 and env.read('wOtherTrainerID')==1)
        if not actual:
            if self.pending:self._fail('battle_ended_during_x_attack')
            return None
        key=(getattr(env,'current_battle',None) or {}).get('start_action','unidentified_attempt')
        if key!=self.encounter:
            self.encounter=key;self.buttons=0;self.phase='waiting_first_command';self.failure=None
            self.attempted=self.spent=self.pending=self.complete=False
            self.saw_stage_increase=self.confirmed_use=self._debit_recorded=False
            self.before_count=self.before_stage=self.lead_species=None
        if not enabled and not self.pending:return None
        stock=x_attack_inventory(env)
        if stock is None:return self._fail('invalid_actual_item_pocket')
        count=sum(n for item,n in stock if item==X_ATTACK)
        species=env.read('wPartySpecies',6)[0]
        active=(env.read('wCurBattleMon')==0 and env.read('wBattleMonSpecies')==species
                and species in (156,157))
        stage=env.read('wPlayerAtkLevel')
        if self.pending:
            if not active or species!=self.lead_species:return self._fail('active_lead_identity_changed')
            if stage>self.before_stage:
                if not self.confirmed_use:return self._fail('attack_stage_changed_before_confirmed_use')
                if stage!=self.before_stage+1:return self._fail('unexpected_attack_stage_change')
                self.saw_stage_increase=True
            debit=self.before_count-count
            if debit:
                if debit!=1 or not self.confirmed_use:return self._fail('unexpected_x_attack_inventory_change')
                self.spent=True
                if not self._debit_recorded:self.total_spent+=1;self._debit_recorded=True
            if self.spent and self.saw_stage_increase:
                self.complete=True;self.pending=False;self.phase='proved_attack_boost';self.total_proven+=1
                self.history.append(dict(encounter=key,item=X_ATTACK,lead_species=species,
                                         attack_stage_before=self.before_stage,attack_stage_after=stage))
                return None
        if self.failure or self.complete:return None
        if self.buttons>=self.max_actions:return self._fail('x_attack_action_budget_exhausted')
        if not self.pending:
            if self.attempted or not info.get('main'):return None
            # This is an early-turn candidate, never a late Kingdra panic item.
            self.attempted=True
            hp,maximum=_word(env,'wBattleMonHP'),_word(env,'wBattleMonMaxHP')
            moves=env.read('wBattleMonMoves',4);pp=env.read('wBattleMonPP',4)
            if (not active or not maximum or hp<.9*maximum or env.read('wBattleMonStatus') or
                    env.read('wPlayerSubStatus3')&128 or env.read('wPlayerSubStatus5')&24 or
                    env.read('wCurOTMon')!=0 or env.read('wEnemyMonSpecies')!=148 or
                    not _word(env,'wEnemyMonHP') or _word(env,'wEnemyMonHP')!=_word(env,'wEnemyMonMaxHP') or
                    stage!=7 or not any(m==70 and (n&63)>0 for m,n in zip(moves,pp))):
                self.phase='skipped_ineligible_first_command';return None
            if not count:return self._fail('no_existing_x_attack')
            self.pending=True;self.before_count=count;self.before_stage=stage;self.lead_species=species
            self.phase='opening_pack'
        rows=screen_lines(env);text=' '.join(rows)
        pack=SurfAcquisition._pack_visible(env,rows);submenu=SurfAcquisition._submenu(rows)
        if info.get('main'):
            if self.confirmed_use:
                return self._fail('returned_to_battle_without_debit_and_stage_proof')
            if info.get('y')!=2:return self._button(0 if info.get('y',1)<2 else 3)
            if info.get('x')!=1:return self._button(1)
            return self._button(4)  # PACK, never RUN.
        if info.get('moves'):return self._button(5)
        if 'USE ON WHICH' in text:
            # X Attack targets the active battler directly; a party selector
            # indicates another item/context, and must never be confirmed.
            return self._fail('unexpected_party_menu_for_x_attack')
        if submenu:
            if env.read('wCurItem')!=X_ATTACK:return self._button(5)
            if self.confirmed_use:return self._button(5)  # Never issue a second USE.
            action=select_row(rows,'USE')
            if action==4:self.confirmed_use=True;self.phase='waiting_attack_stage_and_debit'
            return self._button(action if action is not None else 5)
        if pack:
            if self.confirmed_use:return self._button(5)
            if env.read('wCurPocket')!=0:return self._button(SurfAcquisition._pocket_button(env,0))
            index=next((i for i,(item,n) in enumerate(stock) if item==X_ATTACK and n),None)
            if index is None:return self._fail('planned_x_attack_disappeared')
            return self._button(SurfAcquisition._list_button(env,rows,'X ATTACK',index))
        if self.confirmed_use:
            if env.read('wCurItem')!=X_ATTACK:return self._fail('wrong_item_during_x_attack_effect')
            return self._button(4)
        # Transitional blank/narrative screens only, still bounded and never
        # authorized to open a different item or select an unproved party.
        return self._button(4)

    __call__=action
