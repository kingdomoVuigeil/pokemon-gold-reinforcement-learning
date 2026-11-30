"""Explicit candidate: at most two existing Full Heals for actual Lance paralysis, HP above half.

No emulator writes. Exact observed status clear and inventory debit are required.
Existing HP healing keeps priority at or below half HP. Each cure costs a turn;
this candidate does not claim an immediate win or protection from re-paralysis.
"""
from policy_lab.surf_acquisition import SurfAcquisition,screen_lines,select_row
from policy_lab.league_recovery import inventory

FULL_HEAL=38


class LanceStatusCure:
    def __init__(self,max_actions=160,max_uses=2,hp_fraction=.5):
        self.max_actions=max(0,min(160,int(max_actions)))
        self.max_uses=max(0,min(2,int(max_uses)))
        self.hp_fraction=max(.5,min(.9,float(hp_fraction)))
        self.phase='inactive';self.failure=None;self.owns_menu=False
        self.encounter=None;self.buttons=self.uses=self.total_uses=0
        self.pending=self.cleaning=False;self.before=None;self.before_stock=None
        self.lead_species=None;self.selected_party=False;self.hp_peak=0
        self.history=[];self.saw_status_clear=False

    def telemetry(self):
        return dict(phase=self.phase,failure=self.failure,encounter=self.encounter,
            buttons=self.buttons,buttons_remaining=max(0,self.max_actions-self.buttons),
            uses=self.uses,uses_remaining=max(0,self.max_uses-self.uses),
            total_uses=self.total_uses,pending=self.pending,cleaning=self.cleaning,
            minimum_hp_fraction=self.hp_fraction,saw_status_clear=self.saw_status_clear,history=list(self.history))

    def _button(self,b):
        self.buttons+=1;self.owns_menu=True;return b

    def _fail(self,reason):
        self.failure=reason;self.phase='blocked';self.owns_menu=False;return None

    def action(self,env,info=None,enabled=False):
        info=info or {};self.owns_menu=False
        actual=(env.state.get('battle')==2 and env.state.get('map_name')=='LANCES_ROOM'
                and env.read('wOtherTrainerClass')==16 and env.read('wOtherTrainerID')==1)
        if not actual:
            if self.pending:self._fail('lance_ended_during_status_cure')
            return None
        key=(getattr(env,'current_battle',None) or {}).get('start_action')
        if key is None:return None
        if key!=self.encounter:
            self.encounter=key;self.buttons=self.uses=0;self.pending=self.cleaning=False
            self.failure=None;self.phase='inactive';self.before=self.before_stock=None
        if not enabled and not (self.pending or self.cleaning):return None
        species=env.read('wPartySpecies',6)[0]
        active=(env.read('wCurBattleMon')==0 and env.read('wBattleMonSpecies')==species
                and species not in (0,253,255))
        hp=int.from_bytes(bytes(env.read('wBattleMonHP',2)),'big')
        max_hp=int.from_bytes(bytes(env.read('wBattleMonMaxHP',2)),'big')
        party_hp=int.from_bytes(bytes(env.read('wPartyMon1HP',2)),'big')
        status=env.read('wBattleMonStatus');party_status=env.read('wPartyMon1Status')
        if not active or hp<=0 or info.get('forced_party_slot'):
            if self.pending:self._fail('active_living_lead_changed_during_status_cure')
            return None
        if self.failure:return None
        stock=inventory(env)
        if stock is None:return self._fail('invalid_actual_item_pocket')
        stock=dict(stock);count=stock.get(FULL_HEAL,0)
        if self.pending:
            if species!=self.lead_species:return self._fail('lead_identity_changed')
            if self.selected_party and env.read('wCurPartyMon')!=0:
                return self._fail('wrong_actual_party_after_selection')
            if self.selected_party and not(status&64) and not(party_status&64):self.saw_status_clear=True
            debit=self.before_stock.get(FULL_HEAL,0)-count
            unchanged=all(stock.get(k,0)==v for k,v in self.before_stock.items() if k!=FULL_HEAL)
            unchanged=unchanged and all(k in self.before_stock for k in stock)
            if debit not in (0,1) or not unchanged:return self._fail('unexpected_inventory_change')
            if debit==1 and self.saw_status_clear:
                if not self.selected_party:return self._fail('debit_without_observed_lead_selection')
                self.uses+=1;self.total_uses+=1;self.pending=False;self.cleaning=True
                self.history.append(dict(encounter=key,item=FULL_HEAL,lead_species=species,
                    hp_before=self.before['hp'],hp_observed_now=hp,status_before=self.before['status'],status_cleared=True,
                    max_hp=max_hp,stock_before=self.before_stock[FULL_HEAL],stock_after=count,
                    opponent_species=self.before['enemy'],used=self.uses))
                self.phase='proved_status_clear_and_debit'
        if self.buttons>=self.max_actions:return self._fail('lance_status_cure_action_budget_exhausted')
        rows=screen_lines(env);text=' '.join(rows)
        pack=SurfAcquisition._pack_visible(env,rows);submenu=SurfAcquisition._submenu(rows)
        if self.cleaning:
            if info.get('main'):
                self.cleaning=False;self.phase='used';return None
            return self._button(5 if pack or submenu or 'CANCEL' in text else 4)
        if not self.pending:
            # Never claim menus from a forced switch or mid-attack narrative.
            if not info.get('main') or max_hp<=0 or hp<=max_hp*self.hp_fraction or not(status&64):return None
            if self.uses>=self.max_uses:self.phase='use_budget_exhausted';return None
            if not count:self.phase='no_existing_full_heal';return None
            self.pending=True;self.selected_party=False;self.before_stock=stock;self.saw_status_clear=False
            self.lead_species=species;self.hp_peak=hp
            self.before=dict(hp=hp,party_hp=party_hp,max_hp=max_hp,status=status,enemy=env.read('wEnemyMonSpecies'))
            self.phase='opening_pack'
        if info.get('main'):
            # PACK is bottom-left; RUN bottom-right must never be selected.
            if info.get('y')!=2:return self._button(0 if info.get('y',1)<2 else 3)
            if info.get('x')!=1:return self._button(1)
            return self._button(4)
        if info.get('moves'):return self._button(5)
        party=('USE ON WHICH' in text and 'CANCEL' in text and
               env.read('wPartyMenuActionText')==1 and
               any('>' in row and row.index('>')<4 for row in rows))
        if party:
            if env.read('wCurItem')!=FULL_HEAL:return self._fail('wrong_item_in_status_cure_party_menu')
            cursor=env.read('wMenuCursorY')
            if cursor==1:self.selected_party=True
            self.phase='selecting_actual_lead'
            return self._button(3 if cursor>1 else 4 if cursor==1 else 5)
        if submenu:
            if env.read('wCurItem')!=FULL_HEAL:return self._button(5)
            b=select_row(rows,'USE');self.phase='using_full_heal'
            return self._button(b if b is not None else 5)
        if pack:
            if env.read('wCurPocket')!=0:return self._button(SurfAcquisition._pocket_button(env,0))
            index=next((i for i,(item,n) in enumerate(inventory(env)) if item==FULL_HEAL and n),None)
            if index is None:return self._fail('full_heal_disappeared_before_use')
            return self._button(SurfAcquisition._list_button(env,rows,'FULL HEAL',index))
        if info.get('party') or 'CANCEL' in text:return self._button(5)
        self.phase='waiting_status_clear_and_debit'
        return self._button(4)

    __call__=action
