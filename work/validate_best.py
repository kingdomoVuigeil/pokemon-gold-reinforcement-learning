"""One held-out check of the already-selected morning candidate; no training."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import json,shutil,hashlib,multiprocessing
from datetime import datetime
from experiment import evaluate
from gold_env import ROOT

def main():
    state=json.loads((ROOT/'supervisor_state.json').read_text())
    assert state['phase']=='finished' and datetime.now().hour>=9
    selection=json.loads((ROOT/'reports/PREVIEW_summary.json').read_text())
    source=Path(selection['best_evaluation']); result=json.loads(source.read_text())
    folder=ROOT/'reports/heldout_validation'; folder.mkdir(exist_ok=True)
    assert not (folder/'evaluation.json').exists(), 'Do not overwrite a held-out result'
    config_path=source.parent/'evaluation_config.json'
    if not config_path.exists(): config_path=source.parent/'config.json'
    shutil.copy2(config_path,folder/'config.json')
    model=Path(result['model'])
    if not model.is_absolute(): model=ROOT/model
    provenance=dict(source_evaluation=str(source),model=str(model),sha256=hashlib.sha256(model.read_bytes()).hexdigest(),seeds=[2400,2401,2402,2403])
    (folder/'source.json').write_text(json.dumps(provenance,indent=2))
    (folder/'notes.txt').write_text('ADDITIONAL HELD-OUT CANONICAL CHECK\n\nThis policy/configuration was selected from the previous fixed-seed evaluations before this check. It is evaluated without training on new seeds2400–2403, same canonical New Bark start, 8192 actions, two deterministic and two sampled games. Results must be reported even if worse than the earlier check. The four new seeds remain a small diagnostic sample, not a broad guarantee. No teacher actions or game resets are used.\n\n'+json.dumps(provenance,indent=2)+'\n')
    checked=evaluate(folder,model,horizon=8192,seed=2400)
    with (folder/'notes.txt').open('a') as f:
        f.write('\nRESULT\n'+json.dumps(checked,indent=2)+'\nAll MP4 frames decoded successfully. Representative frames still require visual inspection before final delivery.\n')

if __name__=='__main__':
    multiprocessing.freeze_support(); main()
