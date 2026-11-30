"""Narrow search-only protection against optional Swift deleting a Fire move.

Gold LearnMove uses wCurPartyMon and wPutativeTMHMMove. Only genuine visible
forget/stop menus in battle are intercepted; stale memory alone is insufficient.
No RAM writes, automatic replacements, or changes to the frozen baseline.
"""
from policy_lab.surf_acquisition import screen_lines


def _choose(lines, label):
    rows = {line.strip(' >'): y for y, line in enumerate(lines)
            if line.strip(' >') in ('YES', 'NO')}
    arrow = next((y for y, line in enumerate(lines)
                  if '>' in line and line.strip(' >') in ('YES', 'NO')), None)
    if arrow is None or label not in rows: return None
    return 0 if arrow < rows[label] else 3 if arrow > rows[label] else 4


def preserve_fire_action(env):
    """Decline Swift129 for an actual full-moveset Fire user; otherwise None."""
    if not env.state.get('battle') or env.read('wPutativeTMHMMove') != 129:
        return None
    slot = env.read('wCurPartyMon')
    count = min(6, env.read('wPartyCount'))
    if not 0 <= slot < count: return None
    if env.read('wPartySpecies', 6)[slot] in (0, 253, 255): return None
    moves = list(env.read(f'wPartyMon{slot+1}Moves', 4))
    if not all(moves) or not any(move in (52, 172, 53) for move in moves):
        return None
    lines = screen_lines(env)
    text = ' '.join(lines)
    if 'WHICH MOVE' in text and 'FORGOTTEN' in text:
        return 5  # Cancel accidental entry to replacement selector.
    if 'STOP LEARNING' in text and 'SWIFT' in text:
        return _choose(lines, 'YES')
    if 'DELETE' in text and ('OLDER' in text or 'MAKE ROOM' in text):
        return _choose(lines, 'NO')
    return None
