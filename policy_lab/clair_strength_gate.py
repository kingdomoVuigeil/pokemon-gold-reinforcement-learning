"""Guided candidate: activate the existing guarded teacher for Clair readiness.
No menu implementation, no RAM writes. The main policy owner must add this
predicate to the existing teacher's enable condition with the existing guarded teacher.
"""
from policy_lab.hm_teaching import HM04_INDEX


def should_prepare_clair_strength(env, guided=False):
    if not guided or env.state.get('battle'):
        return False
    if env.state.get('map_name') not in (
            'BLACKTHORN_CITY','BLACKTHORN_POKECENTER_1F',
            'BLACKTHORN_GYM_1F','BLACKTHORN_GYM_2F'):
        return False
    if env.read('wJohtoBadges') != 127 or not env.read('wPartyCount'):
        return False
    if env.read('wPartySpecies',6)[0] not in (156,157):
        return False
    moves=env.read('wPartyMon1Moves',4)
    return bool(env.read('wTMsHMs',57)[HM04_INDEX] and 70 not in moves and
                52 in moves and any(m in moves for m in (172,53)))
