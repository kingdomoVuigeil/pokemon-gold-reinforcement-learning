"""STAGED, NOT LIVE-VALIDATED: at most two real Full Heals per Clair attempt.

Explicit caller enable; actual Gold trainer8/id1 in Blackthorn Gym1F only.
Ordinary PACK/item/party buttons. Inventory debit and observed status clear are
both required. A cure costs a battle turn and is not a claimed winning policy.
"""
from policy_lab.surf_acquisition import SurfAcquisition, screen_lines, select_row

FULL_HEAL=38


def item_inventory(env):
    count=min(20,max(0,env.read('wNumItems')))
    raw=env.read('wItems',max(2,2*count))
    return [(raw[2*i],raw[2*i+1]) for i in range(count)]


class ClairStatusCure:
    def __init__(self,max_actions=200,max_uses=2):
        self.max_actions=max(0,min(200,int(max_actions)))
        self.max_uses=max(0,min(2,int(max_uses)))
        self.owns_menu=False;self.phase='inactive';self.failure=None
        self.buttons=self.uses=self.total_uses=0
        self.encounter=None;self.pending=False;self.before_count=None;self.lead_species=None
        self.saw_status_clear=False;self.selected_party=False;self.history=[]

    def telemetry(self):
        return dict(phase=self.phase,failure=self.failure,encounter=self.encounter,
            buttons=self.buttons,buttons_remaining=max(0,self.max_actions-self.buttons),
            uses=self.uses,uses_remaining=max(0,self.max_uses-self.uses),total_uses=self.total_uses,
            pending=self.pending,saw_status_clear=self.saw_status_clear,history=list(self.history))

    def _button(self,action):
        self.buttons+=1;self.owns_menu=True;return action

    def _fail(self,reason):
        self.failure=reason;self.phase='blocked';self.owns_menu=False;return None

    def action(self,env,info=None,enabled=False):
        info=info or {};self.owns_menu=False
        actual=(env.state.get('battle')==2 and env.state.get('map_name')=='BLACKTHORN_GYM_1F'
                and env.read('wOtherTrainerClass')==8 and env.read('wOtherTrainerID')==1)
        if not actual:
            if self.pending:self._fail('battle_ended_during_status_cure')
            return None
        key=(getattr(env,'current_battle',None) or {}).get('start_action','unidentified_attempt')
        if key!=self.encounter:
            self.encounter=key;self.buttons=self.uses=0;self.pending=False
            self.failure=None;self.phase='inactive';self.saw_status_clear=False
        if not enabled and not self.pending:return None
        stock=item_inventory(env);count=sum(n for item,n in stock if item==FULL_HEAL)
        party_species=env.read('wPartySpecies',6)[0]
        active_lead=(env.read('wCurBattleMon')==0 and env.read('wBattleMonSpecies')==party_species
                     and party_species not in (0,253,255))
        status=env.read('wBattleMonStatus');party_status=env.read('wPartyMon1Status')
        hp=int.from_bytes(bytes(env.read('wBattleMonHP',2)),'big')
        if self.pending:
            if not active_lead or party_species!=self.lead_species:
                return self._fail('active_lead_identity_changed')
            if not (status&64) and not (party_status&64):self.saw_status_clear=True
            debit=self.before_count-count
            if debit:
                if debit!=1 or not self.saw_status_clear:return self._fail('full_heal_debit_without_status_clear')
                self.uses+=1;self.total_uses+=1;self.pending=False
                self.history.append(dict(encounter=key,item=FULL_HEAL,lead_species=self.lead_species,
                    status_cleared=True,used=self.uses))
                self.phase='used'
        if self.failure:return None
        if not active_lead or not hp or info.get('forced_party_slot'):return None
        if self.buttons>=self.max_actions:return self._fail('clair_status_action_budget_exhausted')
        rows=screen_lines(env);text=' '.join(rows)
        pack=SurfAcquisition._pack_visible(env,rows);submenu=SurfAcquisition._submenu(rows)
        if not self.pending:
            # Begin only at the real battle command menu; no narrative/menu
            # guessing and no item use on a currently healthy lead.
            if not info.get('main') or not status&64:return None
            if self.uses>=self.max_uses:return self._fail('clair_status_use_budget_exhausted')
            if not count:return self._fail('no_existing_full_heal')
            self.pending=True;self.before_count=count;self.lead_species=party_species
            self.saw_status_clear=False;self.selected_party=False;self.phase='opening_pack'
        if info.get('main'):
            # PACK at(1,2), RUN is(2,2) and is never selected.
            if info.get('y')!=2:return self._button(0 if info.get('y',1)<2 else 3)
            if info.get('x')!=1:return self._button(1)
            return self._button(4)
        if info.get('moves'):return self._button(5)
        party=('USE ON WHICH' in text and 'CANCEL' in text and
               env.read('wPartyMenuActionText')==1 and any('>' in row and row.index('>')<4 for row in rows))
        if party:
            if env.read('wCurItem')!=FULL_HEAL:return self._fail('wrong_item_in_status_party_menu')
            cursor=env.read('wMenuCursorY')
            if cursor==1:self.selected_party=True
            self.phase='selecting_actual_lead'
            return self._button(3 if cursor>1 else 4 if cursor==1 else 5)
        if submenu:
            if env.read('wCurItem')!=FULL_HEAL:return self._button(5)
            action=select_row(rows,'USE')
            self.phase='using_full_heal'
            return self._button(action if action is not None else 5)
        if pack:
            if env.read('wCurPocket')!=0:return self._button(SurfAcquisition._pocket_button(env,0))
            index=next((i for i,(item,n) in enumerate(stock) if item==FULL_HEAL and n),None)
            if index is None:return self._fail('full_heal_disappeared')
            return self._button(SurfAcquisition._list_button(env,rows,'FULL HEAL',index))
        if info.get('party') or 'CANCEL' in text:return self._button(5)
        # Healing status text uses the party screen with its cursor removed.
        # Only the previously selected lead may reach this confirmation path.
        if self.selected_party and env.read('wCurPartyMon')!=0:
            return self._fail('wrong_actual_party_after_status_selection')
        self.phase='waiting_status_clear_and_debit'
        return self._button(4)

    __call__=action
