"""Read-only observed boulder routing; ordinary buttons, no progress writes."""
PLANS = {'ICE_PATH_B1F': [(4, (7, 9), (8, 9), (9, 9), (1, 0)), (4, (9, 8), (9, 9), (9, 10), (0, 1)), (4, (9, 9), (9, 10), (9, 11), (0, 1)), (4, (9, 10), (9, 11), (9, 12), (0, 1)), (4, (9, 11), (9, 12), (9, 13), (0, 1)), (4, (9, 12), (9, 13), (9, 14), (0, 1)), (4, (9, 13), (9, 14), (9, 15), (0, 1)), (4, (10, 15), (9, 15), (8, 15), (-1, 0)), (4, (9, 15), (8, 15), (7, 15), (-1, 0)), (4, (8, 15), (7, 15), (6, 15), (-1, 0)), (4, (6, 16), (6, 15), (6, 14), (0, -1)), (4, (7, 14), (6, 14), (5, 14), (-1, 0)), (4, (5, 15), (5, 14), (5, 13), (0, -1)), (4, (5, 14), (5, 13), (5, 12), (0, -1)), (2, (11, 8), (11, 7), (11, 6), (0, -1)), (2, (11, 7), (11, 6), (11, 5), (0, -1)), (2, (12, 5), (11, 5), (10, 5), (-1, 0)), (2, (10, 6), (10, 5), (10, 4), (0, -1)), (2, (10, 5), (10, 4), (10, 3), (0, -1)), (2, (10, 4), (10, 3), (10, 2), (0, -1)), (2, (9, 2), (10, 2), (11, 2), (1, 0)), (3, (8, 8), (7, 8), (6, 8), (-1, 0)), (3, (6, 9), (6, 8), (6, 7), (0, -1)), (3, (6, 8), (6, 7), (6, 6), (0, -1)), (3, (6, 7), (6, 6), (6, 5), (0, -1)), (3, (6, 6), (6, 5), (6, 4), (0, -1)), (3, (6, 5), (6, 4), (6, 3), (0, -1)), (3, (7, 3), (6, 3), (5, 3), (-1, 0)), (3, (5, 2), (5, 3), (5, 4), (0, 1)), (3, (5, 3), (5, 4), (5, 5), (0, 1)), (3, (5, 4), (5, 5), (5, 6), (0, 1)), (3, (5, 5), (5, 6), (5, 7), (0, 1)), (3, (6, 7), (5, 7), (4, 7), (-1, 0)), (5, (18, 7), (17, 7), (16, 7), (-1, 0)), (5, (16, 6), (16, 7), (16, 8), (0, 1)), (5, (16, 7), (16, 8), (16, 9), (0, 1)), (5, (16, 8), (16, 9), (16, 10), (0, 1)), (5, (16, 9), (16, 10), (16, 11), (0, 1)), (5, (15, 11), (16, 11), (17, 11), (1, 0)), (5, (17, 10), (17, 11), (17, 12), (0, 1)), (5, (17, 11), (17, 12), (17, 13), (0, 1)), (5, (18, 13), (17, 13), (16, 13), (-1, 0)), (5, (17, 13), (16, 13), (15, 13), (-1, 0)), (5, (16, 13), (15, 13), (14, 13), (-1, 0)), (5, (15, 13), (14, 13), (13, 13), (-1, 0)), (5, (14, 13), (13, 13), (12, 13), (-1, 0))], 'BLACKTHORN_GYM_2F': [(9, (8, 13), (8, 14), (8, 15), (0, 1)), (9, (8, 14), (8, 15), (8, 16), (0, 1)), (9, (8, 15), (8, 16), (8, 17), (0, 1)), (6, (6, 17), (6, 16), (6, 15), (0, -1)), (6, (6, 16), (6, 15), (6, 14), (0, -1)), (6, (6, 15), (6, 14), (6, 13), (0, -1)), (6, (6, 14), (6, 13), (6, 12), (0, -1)), (6, (6, 13), (6, 12), (6, 11), (0, -1)), (6, (6, 12), (6, 11), (6, 10), (0, -1)), (6, (6, 11), (6, 10), (6, 9), (0, -1)), (6, (6, 10), (6, 9), (6, 8), (0, -1)), (6, (6, 9), (6, 8), (6, 7), (0, -1)), (6, (5, 7), (6, 7), (7, 7), (1, 0)), (6, (6, 7), (7, 7), (8, 7), (1, 0)), (7, (3, 4), (3, 3), (3, 2), (0, -1)), (7, (3, 3), (3, 2), (3, 1), (0, -1)), (5, (2, 2), (2, 3), (2, 4), (0, 1)), (5, (2, 3), (2, 4), (2, 5), (0, 1)), (8, (5, 1), (6, 1), (7, 1), (1, 0)), (8, (6, 1), (7, 1), (8, 1), (1, 0)), (8, (7, 1), (8, 1), (9, 1), (1, 0)), (4, (8, 1), (8, 2), (8, 3), (0, 1))]}

class StrengthPuzzle:
    def __init__(self):
        self.map_name=None;self.index=0;self.failure=None;self.phase='inactive'

    def action(self,env):
        from policy_lab.navigation import occupied_tiles,event_set,live_path,face_then_talk
        name=env.state['map_name'];plan=PLANS.get(name)
        if plan is None:return None
        if self.map_name!=name:self.map_name=name;self.index=0;self.failure=None
        self.phase='pushing'
        occupied_tiles(env)
        raw=env.read('wObjectStructs',13*40)
        observed={o[1]:((o[0x10]-4)&255,(o[0x11]-4)&255) for n in range(40,len(raw),40) if (o:=raw[n:n+40])[0] and not o[4]&0x80}
        def fallen(oid):
            if name=='ICE_PATH_B1F':return event_set(env,f'EVENT_BOULDER_IN_ICE_PATH_{oid-1}')
            return oid in (4,5,6) and event_set(env,f'EVENT_BOULDER_IN_BLACKTHORN_GYM_{oid-3}')
        while self.index<len(plan):
            oid,stand,source,dest,direction=plan[self.index]
            if fallen(oid):self.index+=1;continue
            actual=observed.get(oid)
            if actual==dest:self.index+=1;continue
            if actual is not None and actual!=source:
                matches=[i for i,p in enumerate(plan) if p[0]==oid and p[2]==actual]
                if matches:self.index=min(matches);continue
                self.failure=f'unexpected_boulder_{oid}_at_{actual}';self.phase='blocked';return 5
            point=(env.state['x'],env.state['y'])
            action={(0,1):0,(0,-1):3,(-1,0):1,(1,0):2}[direction]
            if point==stand:
                if actual is None:self.failure=f'boulder_{oid}_not_visible_at_push';return 5
                self.failure=None
                return action if env.read('wBikeFlags')&1 else face_then_talk(env,action)
            button=live_path(env,(stand,),5)
            if button is None:self.failure=f'cannot_reach_push_{self.index}_stand_{stand}'
            else:self.failure=None
            return button if button is not None else 5
        self.phase='complete';self.failure=None;return None
