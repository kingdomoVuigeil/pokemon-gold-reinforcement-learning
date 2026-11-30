"""STAGED, NOT REPLAY-VALIDATED: finite ordinary-menu lead recovery.

No integration/import from active policies. Caller must run an earned-save menu
replay before promotion. Explicit activate(checkpoint) once per safe room;
shared lifetime action/item budgets never reset. No money or RAM writes.
"""
from functools import lru_cache
from policy_lab.common import ROOT
from policy_lab.surf_acquisition import SurfAcquisition, screen_lines, select_row

ITEMS = {9:'ANTIDOTE',10:'BURN HEAL',11:'ICE HEAL',12:'AWAKENING',13:'PARLYZ HEAL',
         14:'FULL RESTORE',15:'MAX POTION',16:'HYPER POTION',17:'SUPER POTION',
         18:'POTION',21:'MAX ELIXER',38:'FULL HEAL',39:'REVIVE',40:'MAX REVIVE',
         63:'ETHER',64:'MAX ETHER',65:'ELIXER'}
PP_ITEMS = (63,64,65,21)
HEAL_AMOUNT = {18:20,17:50,16:200}


@lru_cache(maxsize=1)
def move_table():
    result = {}
    for line in (ROOT/'vendor/pokegold/data/moves/moves.asm').read_text().splitlines():
        if not line.lstrip().startswith('move '): continue
        fields = [s.strip() for s in line.strip()[5:].split(',')]
        result[len(result)+1] = {'name':fields[0].replace('_',' '),
                                 'power':int(fields[2]), 'pp':int(fields[5])}
    return result


def inventory(env):
    count = env.read('wNumItems')
    if not 0<=count<=20:return None
    raw = env.read('wItems', count*2) if count else []
    if len(raw)!=count*2:return None
    values=[(raw[2*i],raw[2*i+1]) for i in range(count)]
    if any(i in (0,255) or not 1<=n<=99 for i,n in values) or len({i for i,n in values})!=len(values):return None
    return values


def lead(env):
    def word(name): return int.from_bytes(bytes(env.read(name,2)),'big')
    moves = tuple(env.read('wPartyMon1Moves',4))
    packed = tuple(env.read('wPartyMon1PP',4))
    maximum = tuple(min(61,move_table().get(m,{'pp':0})['pp'] * (5+(p>>6))//5)
                    for m,p in zip(moves,packed))
    return dict(species=env.read('wPartySpecies',6)[0],hp=word('wPartyMon1HP'),
                max_hp=word('wPartyMon1MaxHP'),status=env.read('wPartyMon1Status'),
                moves=moves,pp=tuple(p&63 for p in packed),max_pp=maximum)


class LeagueRecovery:
    def __init__(self,max_actions=800,max_items=12):
        self.max_actions=max(0,int(max_actions));self.max_items=max(0,int(max_items))
        self.buttons=self.items_used=0
        self.phase='inactive';self.failure=None;self.complete=False;self.owns_menu=False
        self.active=False;self.checkpoint=None;self.target_item=self.target_move=None
        self.before=None;self.before_count=None;self.selected_party=False
        self._clean=0;self._pending_buttons=0;self.history=[]

    def activate(self,checkpoint):
        if self.active or checkpoint==self.checkpoint:return False
        if self.buttons>=self.max_actions or self.items_used>=self.max_items:return False
        self.checkpoint=checkpoint;self.active=True;self.complete=False;self.failure=None
        self.target_item=self.target_move=None;self.before=None;self._clean=0
        self.phase='assessing';return True

    def telemetry(self):
        return dict(phase=self.phase,failure=self.failure,complete=self.complete,
                    checkpoint=self.checkpoint,buttons=self.buttons,
                    buttons_remaining=max(0,self.max_actions-self.buttons),items_used=self.items_used,
                    items_remaining=max(0,self.max_items-self.items_used),target_item=self.target_item,
                    target_move=self.target_move,pending_buttons=self._pending_buttons,history=list(self.history))

    def assess(self,env):
        """Read-only readiness for the caller before committing to a boss trigger."""
        actual=lead(env);items=inventory(env)
        if items is None:return dict(ready=False,reason='invalid_actual_item_pocket',lead=actual)
        choice,reason=self._choose(actual,dict(items))
        return dict(ready=choice is None and not reason,reason=reason,
                    next_item=choice[0] if choice else None,lead=actual)

    def _button(self,b):
        self.buttons+=1;self.owns_menu=True
        if self.target_item is not None:self._pending_buttons+=1
        return b

    def _fail(self,reason):
        self.failure=reason;self.phase='blocked';self.active=False;self.owns_menu=False
        return None

    def _choose(self,current,stock):
        has=lambda i:stock.get(i,0)>0
        hp,max_hp,status=current['hp'],current['max_hp'],current['status']
        if hp==0:
            item=next((i for i in (40,39) if has(i)),None)
            return ((item,None) if item else None,'lead_fainted_no_revive')
        missing=max_hp-hp
        if status:
            if missing>max_hp*.1 and has(14):return ((14,None),'')
            specific=12 if status&7 else 9 if status&8 else 10 if status&16 else 11 if status&32 else 13 if status&64 else None
            item=next((i for i in (specific,38,14) if i and has(i)),None)
            return ((item,None) if item else None,'lead_status_no_cure')
        if missing>max_hp*.1:
            sufficient=[i for i in (18,17,16) if has(i) and HEAL_AMOUNT[i]>=missing]
            item=sufficient[0] if sufficient else next((i for i in (15,14,16,17,18) if has(i)),None)
            return ((item,None) if item else None,'lead_hp_no_healing_item')
        needed=[i for i,m in enumerate(current['moves']) if move_table().get(m,{}).get('power',0)>0
                and current['pp'][i]<min(5,current['max_pp'][i])]
        if needed:
            slot=max(needed,key=lambda i:current['max_pp'][i]-current['pp'][i])
            preferences=(65,21,63,64) if len(needed)>1 else (63,64,65,21)
            item=next((i for i in preferences if has(i)),None)
            return ((item,slot if item in (63,64) else None) if item else None,'lead_attack_pp_no_restore_item')
        return None,''

    def _proved(self,current):
        before=self.before;item=self.target_item
        if item in PP_ITEMS:
            indices=range(4) if self.target_move is None else (self.target_move,)
            return any(current['pp'][i]>before['pp'][i] for i in indices)
        if item in (39,40):return before['hp']==0 and current['hp']>0
        if item in (9,10,11,12,13,38):return before['status']!=0 and current['status']==0
        if item==14:return current['hp']>before['hp'] or (before['status'] and not current['status'])
        return current['hp']>before['hp']

    def action(self,env,info=None,enabled=False,checkpoint=None):
        self.owns_menu=False
        if enabled:self.activate(checkpoint if checkpoint is not None else 'explicit')
        if not self.active or self.failure or self.complete:return None
        if env.state.get('battle'):return None
        if self.buttons>=self.max_actions:return self._fail('recovery_action_budget_exhausted')
        current=lead(env)
        if (not env.read('wPartyCount') or current['species'] in (0,253,255) or
                not current['max_hp']):return self._fail('invalid_actual_lead')
        rows=screen_lines(env);text=' '.join(rows)
        pack=SurfAcquisition._pack_visible(env,rows);submenu=SurfAcquisition._submenu(rows)
        start=all(word in text for word in ('PACK','SAVE','OPTION'))
        actual_inventory=inventory(env)
        if actual_inventory is None:return self._fail('invalid_actual_item_pocket')
        stock=dict(actual_inventory)
        if self.target_item is not None:
            if current['species']!=self.before['species'] or current['moves']!=self.before['moves']:
                return self._fail('lead_identity_or_moves_changed')
            debit=self.before_count-stock.get(self.target_item,0)
            if debit:
                if debit!=1 or not self._proved(current):return self._fail('item_debit_without_exact_lead_effect')
                self.items_used+=1
                self.history.append(dict(item=self.target_item,move_slot=self.target_move,
                    hp_before=self.before['hp'],hp_after=current['hp'],status_before=self.before['status'],
                    status_after=current['status'],pp_before=list(self.before['pp']),pp_after=list(current['pp'])))
                self.target_item=self.target_move=None;self.before=None;self.phase='settling';self._clean=0
            elif self._pending_buttons>=160:return self._fail('item_menu_budget_exhausted')
        if self.target_item is None:
            # Close every old item/party/Pack menu before selecting another item.
            if self.phase=='settling':
                menu=pack or submenu or start or 'CANCEL' in text or env.read('wScriptMode')
                self._clean=0 if menu else self._clean+1
                if self._clean<3:return self._button(5)
                self.phase='assessing'
            choice,missing=self._choose(current,stock)
            if choice is None:
                if missing:return self._fail(missing)
                self.complete=True;self.active=False;self.phase='complete';return None
            if self.items_used>=self.max_items:return self._fail('recovery_item_budget_exhausted')
            # Revive uses the same item/party path; normalize its simple result.
            if isinstance(choice,int):choice=(choice,None)
            self.target_item,self.target_move=choice
            self.before=current;self.before_count=stock[self.target_item]
            self.selected_party=False;self._pending_buttons=0;self.phase='selecting_item'
        item=self.target_item
        # Ether's cursor occupies x5,y9..12. A stale menu-type byte alone is
        # insufficient; require its real prompt and solid move-list cursor.
        move_menu=(env.read('wMoveSelectionMenuType')==2 and 'RESTORE THE PP' in text
                   and 'WHICH MOVE' in text and any(len(row)>5 and row[5]=='>' for row in rows[9:13]))
        if move_menu:
            if (item not in (63,64) or env.read('wTempRestorePPItem')!=item or
                    env.read('wCurPartyMon')!=0 or not self.selected_party):
                return self._fail('wrong_item_or_party_in_pp_move_menu')
            if tuple(env.read('wListMoves_MoveIndicesBuffer',4))!=self.before['moves']:
                return self._fail('wrong_move_list_in_pp_menu')
            cursor=env.read('wMenuCursorY')-1
            return self._button(0 if cursor<self.target_move else 3 if cursor>self.target_move else 4)
        party=('USE ON WHICH' in text and 'CANCEL' in text and
               env.read('wPartyMenuActionText')==1 and any('>' in row and row.index('>')<4 for row in rows))
        if party:
            if env.read('wCurItem')!=item:return self._fail('wrong_item_in_party_menu')
            cursor=env.read('wMenuCursorY')
            if cursor==1:self.selected_party=True
            self.phase='selecting_lead'
            return self._button(3 if cursor>1 else 4 if cursor==1 else 5)
        if submenu:
            if env.read('wCurItem')!=item:return self._button(5)
            action=select_row(rows,'USE')
            return self._button(action if action is not None else 5)
        if pack:
            if env.read('wCurPocket')!=0:return self._button(SurfAcquisition._pocket_button(env,0))
            ordered=inventory(env)
            index=next((i for i,(held,n) in enumerate(ordered) if held==item and n),None)
            if index is None:return self._fail('planned_item_disappeared')
            return self._button(SurfAcquisition._list_button(env,rows,ITEMS[item],index))
        if start:
            action=select_row(rows,'PACK')
            return self._button(action if action is not None else 0)
        if 'CANCEL' in text:return self._button(5)  # Unproved party/list: never confirm.
        if self.selected_party:
            self.phase='waiting_actual_effect'
            return self._button(4)  # Effect animation/text; actual debit+effect required.
        if env.read('wScriptMode'):return self._button(4 if text.strip() else 0)
        return self._button(6)

    __call__=action
