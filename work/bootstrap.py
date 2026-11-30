import argparse, json, sys
from pathlib import Path
from pyboy import PyBoy
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument('actions', nargs='*', help='button:frames or wait:frames; e.g. a:60')
p.add_argument('--fresh', action='store_true')
p.add_argument('--save-as')
args=p.parse_args()
game=PyBoy(str(ROOT/'assets/PokemonGold.gbc'),window='null',sound_emulated=False)
game.set_emulation_speed(0)
game.rtc_lock_experimental(True)
state=ROOT/'work/bootstrap.state'
if state.exists() and not args.fresh:
    with state.open('rb') as f: game.load_state(f)
for item in args.actions:
    key,frames=item.split(':'); frames=int(frames)
    if key != 'wait': game.button(key,8)
    game.tick(frames,True)
with state.open('wb') as f: game.save_state(f)
if args.save_as:
    with (ROOT/'assets'/args.save_as).open('wb') as f: game.save_state(f)
game.screen.image.resize((640,576),Image.Resampling.NEAREST).save(ROOT/'work/bootstrap.png')
print(json.dumps({hex(a):game.memory[a] for a in [0xda00,0xda01,0xda02,0xda03,0xda22,0xd116,0xcee0]}))
game.stop(save=False)
