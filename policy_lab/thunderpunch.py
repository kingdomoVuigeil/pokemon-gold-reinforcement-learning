"""Bounded normal-menu TM41 purchase and lead Cut replacement.

Matching Gold: GoldenrodDeptStore5F, MoveDeletersHouse, move_deleter.asm,
tmhm.asm and Typhlosion's base stats. Only reads plus ordinary buttons.
Purchasing a TM, deleting Cut and learning move9 are separately observed.
"""
from policy_lab.surf_acquisition import SurfAcquisition, screen_lines, select_row

TM_INDEX, TM_ITEM, MOVE = 40, 0xe9, 9


def yes_no(lines, yes):
    label='YES' if yes else 'NO'
    # Right overlay takes precedence over underlying party/Pack labels.
    row=next((i for i,s in enumerate(lines) if s[14:].strip(' >')==label),None)
    arrow=next((i for i,s in enumerate(lines) if '>' in s and s.index('>')>=12),None)
    if row is not None and arrow is not None:return 0 if arrow<row else 3 if arrow>row else 4
    result=select_row(lines,label)
    return result if result is not None else 5


class ThunderPunchSupply:
    """One TM, exactly3000 cash, keep3000 reserve; no repeated purchase."""
    def __init__(self,max_actions=900,pathfinder=None,reserve=3000):
        self.max_actions=max_actions;self.pathfinder=pathfinder;self.reserve=reserve
        self.phase='inactive';self.failure=None;self.active=self.completed=self.owns_menu=False
        self.buttons=self.bought=0;self.before_money=self.before_tm=None

    def _path(self,env,targets,button):
        if self.pathfinder:return self.pathfinder(env,targets,button)
        from policy_lab.navigation import live_path
        return live_path(env,targets,button)

    def _button(self,b):
        if b is not None:self.buttons+=1
        return b

    def _fail(self,why):
        self.failure=why;self.phase='blocked';self.active=self.owns_menu=False
        return None

    def action(self,env,enabled=False):
        self.owns_menu=False
        if enabled and not(self.completed or self.failure):self.active=True
        if not self.active or env.state.get('battle'):return None
        if self.buttons>=self.max_actions:return self._fail('tm41_supply_budget_exhausted')
        name=env.state['map_name'];held=env.read('wTMsHMs',57)[TM_INDEX]
        money=int.from_bytes(bytes(env.read('wMoney',3)),'big')
        if self.before_money is None:
            if held or MOVE in env.read('wPartyMon1Moves',4):
                self.completed=True;self.active=False;self.phase='already_available';return None
            if money<3000+self.reserve:return self._fail('tm41_cash_reserve')
            self.before_money=money;self.before_tm=held
        if held>self.before_tm and not self.bought:
            if self.phase!='confirming' or held!=self.before_tm+1 or self.before_money-money!=3000:
                return self._fail('tm41_inventory_cash_mismatch')
            self.bought=1;self.phase='return_city'
        lines=screen_lines(env);text=' '.join(lines)
        if name=='GOLDENROD_CITY':
            if self.bought:self.completed=True;self.active=False;self.phase='complete';return None
            self.phase='to_department_store';return self._button(self._path(env,((24,27),),3))
        if not name.startswith('GOLDENROD_DEPT_STORE_'):return None
        floor=int(name[-2])
        if self.bought:
            if env.read('wScriptMode') or any(w in text for w in ('BUY','SELL','HOW MANY','YES','TM41')):
                self.owns_menu=True;return self._button(5)
            targets,button=(((7,7),(8,7)),0) if floor==1 else ((((15,0),) if floor in (2,4) else ((12,0),)),3)
            return self._button(self._path(env,targets,button))
        if floor<5:
            return self._button(self._path(env,((15 if floor in (1,3) else 12,0),),3))
        if 'ENOUGH MONEY' in text or 'MORE ITEMS' in text:return self._fail('tm41_shop_rejected')
        if 'YES' in text and 'NO' in text:
            self.owns_menu=True
            correct=env.read('wCurItem')==TM_ITEM and env.read('wItemQuantityChange')==1
            b=yes_no(lines,correct)
            if correct and b==4:self.phase='confirming'
            return self._button(b)
        if 'HOW MANY' in text:
            self.owns_menu=True
            if env.read('wCurItem')!=TM_ITEM:return self._button(5)
            n=env.read('wItemQuantityChange');return self._button(0 if n>1 else 4)
        if all(w in text for w in ('BUY','SELL','QUIT')):
            self.owns_menu=True;b=select_row(lines,'BUY');return self._button(b if b is not None else 5)
        if 'TM41' in text and any('>' in s for s in lines):
            self.owns_menu=True;b=select_row(lines,'TM41');return self._button(b if b is not None else 3)
        if env.read('wScriptMode'):
            self.owns_menu=True
            return self._button(4 if any(w in text for w in ('HELP YOU','HERE YOU ARE','ANYTHING ELSE','THANK YOU')) else 5)
        if (env.state['x'],env.state['y'])==(8,3):
            return self._button(4 if env.read('wPlayerDirection')&12==0 else 0)
        return self._button(self._path(env,((8,3),),0))

    __call__=action

    def telemetry(self):
        return {k:getattr(self,k) for k in ('phase','failure','active','completed','owns_menu','buttons','bought','before_money','before_tm')}


class ThunderPunchUpgrade:
    """Delete only Cut from actual lead Typhlosion, then teach into empty slot.

    Requires an owned TM41 BEFORE any deletion. Fire, Smoke, Strength and every
    other party member must remain unchanged. Explicit enable latches once.
    """
    def __init__(self,max_actions=700,pathfinder=None):
        self.max_actions=max_actions;self.pathfinder=pathfinder
        self.phase='inactive';self.failure=None;self.enabled=self.complete=self.owns_menu=False
        self.buttons=self._clean=0;self.before=None;self.other_moves=None;self.before_tm=None
        self.deleted=self.learned=False;self._delete_confirmed=False;self._teaching=False

    def _path(self,env,targets,b):
        if self.pathfinder:return self.pathfinder(env,targets,b)
        from policy_lab.navigation import live_path
        return live_path(env,targets,b)

    def _button(self,b):
        if b is not None:self.buttons+=1
        return b

    def _fail(self,why):
        self.failure=why;self.phase='blocked';self.owns_menu=False;return None

    def action(self,env,enabled=False):
        if enabled:self.enabled=True
        self.owns_menu=False
        if not self.enabled or self.failure or self.complete or env.state.get('battle'):return None
        if self.buttons>=self.max_actions:return self._fail('thunderpunch_upgrade_budget')
        name=env.state['map_name'];moves=list(env.read('wPartyMon1Moves',4));held=env.read('wTMsHMs',57)[TM_INDEX]
        species=env.read('wPartySpecies',6)[0]
        if species!=157:return self._fail('actual_lead_typhlosion_required')
        if self.before is None:
            if MOVE in moves:self.complete=True;self.learned=True;self.phase='already_learned';return None
            if not held:return self._fail('owned_tm41_required_before_deletion')
            if not all(m in moves for m in (15,108,70)) or not any(m in moves for m in (52,172,53)):
                return self._fail('expected_fire_cut_smoke_strength_loadout_required')
            self.before=moves;self.before_tm=held
            self.other_moves=[list(env.read(f'wPartyMon{i+1}Moves',4)) for i in range(1,env.read('wPartyCount'))]
        current_others=[list(env.read(f'wPartyMon{i+1}Moves',4)) for i in range(1,env.read('wPartyCount'))]
        if current_others!=self.other_moves:return self._fail('other_party_moves_changed')
        expected=[m for m in self.before if m!=15]
        if 15 not in moves and not self.deleted:
            if not self._delete_confirmed or moves!=expected+[0]:return self._fail('unexpected_cut_deletion')
            self.deleted=True;self.phase='close_deleter'
        if MOVE in moves:
            if not self.deleted or moves!=expected+[MOVE] or held not in (self.before_tm,self.before_tm-1):
                return self._fail('learned_move_or_tm_debit_mismatch')
            if held==self.before_tm:
                # LearnMove updates the party before its success text returns
                # to TMHMAction and consumes the ordinary single-use TM.
                self.phase='await_actual_tm_debit';self.owns_menu=True
                return self._button(4)
            self.learned=True;self.phase='cleanup'
        lines=screen_lines(env);text=' '.join(lines)
        pack=SurfAcquisition._pack_visible(env,lines);submenu=SurfAcquisition._submenu(lines)
        start=all(w in text for w in ('PACK','SAVE','OPTION'))
        if self.learned:
            self.owns_menu=True
            visible=pack or submenu or start or env.read('wScriptMode') or 'CANCEL' in text
            self._clean=0 if visible else self._clean+1
            if self._clean>=3:
                if name=='MOVE_DELETERS_HOUSE':return self._button(self._path(env,((2,7),(3,7)),0))
                self.complete=True;self.phase='complete';self.owns_menu=False;return None
            return self._button(5)
        if not self.deleted:
            self.phase='delete_only_cut'
            if name=='BLACKTHORN_CITY':
                if env.read('wScriptMode'):
                    self.owns_menu=True;return self._button(4)  # Elm's genuine post-Rising phone call.
                return self._button(self._path(env,((9,31),),3))
            if name!='MOVE_DELETERS_HOUSE':return None
            if 'YES' in text and 'NO' in text:
                self.owns_menu=True
                final='MAKE IT FORGET' in text
                safe=(final and 'CUT' in text and env.read('wCurPartyMon')==0) or ('SHALL I MAKE' in text and not final)
                b=yes_no(lines,safe)
                if final and safe and b==4:self._delete_confirmed=True
                return self._button(b)
            active=any('>' in s for s in lines)
            if active and 'CUT' in text and ('PP' in text or 'TYPE' in text):
                self.owns_menu=True
                if env.read('wCurPartyMon')!=0:return self._fail('deleter_wrong_party_slot')
                slot=moves.index(15)+1;cur=env.read('wMenuCursorY')
                return self._button(0 if cur<slot else 3 if cur>slot else 4)
            if active and 'CANCEL' in text and ('WHICH' in text or 'HP' in text):
                self.owns_menu=True
                return self._button(3 if env.read('wMenuCursorY')>1 else 4)
            if env.read('wScriptMode'):
                self.owns_menu=True;return self._button(4)
            if (env.state['x'],env.state['y'])==(2,4):
                return self._button(4 if env.read('wPlayerDirection')&12==4 else 3)
            return self._button(self._path(env,((2,4),),3))
        self.owns_menu=True
        if not self._teaching:
            if env.read('wScriptMode'):return self._button(5)
            self._teaching=True;self.phase='teach_thunderpunch'
        if not held:return self._fail('tm41_disappeared_without_learning')
        if 'WHICH MOVE' in text and 'FORGOTTEN' in text:return self._fail('unexpected_full_moveset_after_deletion')
        if 'YES' in text and 'NO' in text:
            return self._button(yes_no(lines,'TEACH THUNDERPUNCH' in text and 'STOP' not in text))
        active_party=any('>' in s and s.index('>')<6 for s in lines)
        if active_party and env.read('wPartyMenuActionText')==3 and ('TEACH WHICH' in text or ('ABLE' in text and 'CANCEL' in text)):
            return self._button(3 if env.read('wMenuCursorY')>1 else 4)
        if start:
            b=select_row(lines,'PACK');return self._button(b if b is not None else 0)
        if submenu:
            if env.read('wCurItem')!=TM_ITEM:return self._button(5)
            b=select_row(lines,'USE');return self._button(b if b is not None else 0)
        if pack:
            if env.read('wCurPocket')!=3:return self._button(SurfAcquisition._pocket_button(env,3))
            index=sum(bool(x) for x in env.read('wTMsHMs',57)[:TM_INDEX])
            return self._button(SurfAcquisition._list_button(env,lines,'41 THUNDERPUNCH',index,tm=True))
        if any(w in text for w in ('BOOTED','CONTAINED','LEARN','THUNDERPUNCH','FORGET','COMPATIBLE')):return self._button(4)
        if env.read('wScriptMode'):return self._button(4 if text.strip() else 0)
        return self._button(6)

    __call__=action

    def telemetry(self):
        return {k:getattr(self,k) for k in ('phase','failure','enabled','complete','owns_menu','buttons','deleted','learned','before','before_tm')}
