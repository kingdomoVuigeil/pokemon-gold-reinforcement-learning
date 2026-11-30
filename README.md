# Pokémon Gold reinforcement learning

A Pokémon Gold agent learned to collect the Mystery Egg using screenshots, a local map of visited tiles, and game-state observations. Reaching the Hall of Fame took a different controller. The later experiments paired frozen neural policies with code for route planning, battles, recovery, and field moves.

[Watch the documentary on YouTube](https://www.youtube.com/watch?v=tjbK8AQWauo) · [Watch the featured full-game replay](https://drive.google.com/file/d/1YEwRxVUka061PbhLL8NWI5ZiITyXBJG7/view) · [Read the final experiment report](FINAL_RESULTS_20261105_SEVEN_HOURS.txt) · [Download the training archive](https://github.com/kingdomoVuigeil/pokemon-gold-reinforcement-learning/releases/tag/training-archive-v1)

## What happened in training

| Experiment | Recorded result |
| --- | --- |
| Early neural training | The selected checkpoint manifest records 18,429,080 training actions across the early experiment. The saved agent switches between an early policy and a return policy. [Checkpoint manifest](best_agent/manifest.json) |
| Seven-hour controller comparison | Five workers completed 228 full-start trials across four revisions. The controllers registered 56 Hall of Fame finishes. A further 19 trials ended at an interruption and are excluded from that count. [Window results](campaigns/20261104_policy_search/windows/20261105_093428_seven_hours/FINAL_RESULTS.json) |
| Final repaired revision | 33 Hall of Fame finishes in 107 completed trials. The hybrid controller finished 18 of its 25 completed trials. [Final report](FINAL_RESULTS_20261105_SEVEN_HOURS.txt) |
| Featured run | The repaired hybrid took 56,443 actions from the shared post-introduction save, with zero Pokémon and zero badges, through Champion Lance and Hall registration. An earlier revision finished in 56,087 actions. [Verification records](campaigns/20261104_policy_search/windows/20261105_093428_seven_hours/BEST_VERIFIED_RUNS.json) |

The five controller families shared some route and battle helpers. Each generation informed later choices, and some starting timings repeated. The counts above describe the recorded development trials.

## Explore the project

| Location | Contents |
| --- | --- |
| [gold_env.py](gold_env.py) and [experiment.py](experiment.py) | PyBoy environment, seven button actions, observations, reward function, PPO feature extractor, training and four-game evaluation |
| [runs](runs) and [best_agent](best_agent) | Per-trial source snapshots, configurations, evaluation summaries, selected pair of checkpoints, and a short recorded success |
| [v2](v2), [v3](v3), and [policy_lab](policy_lab) | Reliability and combat experiments, full-game controllers, and checks for route and battle behavior |
| [reports](reports) and [dashboard](dashboard) | Recorded assessments and the original local dashboard |
| [Film evidence](film) | English captions, network measurements, and the per-game table used in the documentary |
| [Training archive](https://github.com/kingdomoVuigeil/pokemon-gold-reinforcement-learning/releases/tag/training-archive-v1) | Remaining checkpoints, curricula, TensorBoard events, emulator states, rollout videos, per-game logs, and diagnostics |

## Run a short evaluation on Windows

The recorded environment used Python 3.11, PyBoy 2.5.3, Stable-Baselines3 2.3.2, and PyTorch 2.5.1. Use PowerShell from the repository root. Clone with submodules to fetch the exact map and event definitions used by the experiment.

```powershell
git clone --recurse-submodules https://github.com/kingdomoVuigeil/pokemon-gold-reinforcement-learning.git
cd pokemon-gold-reinforcement-learning
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --extra-index-url https://download.pytorch.org/whl/cu124 -r requirements-lock.txt
```

Supply your own copy of Pokémon Gold at `assets/PokemonGold.gbc`. The environment expects SHA-1 `d8b8a3600a465308c9953dfa04f0081c05bdcb94`. The repository includes the post-introduction start state, the symbol table, and both selected neural checkpoints.

```powershell
New-Item -ItemType Directory -Force local-runs/demo | Out-Null
Copy-Item best_agent/config.json local-runs/demo/config.json
.\.venv\Scripts\python.exe experiment.py evaluate --run local-runs/demo --model best_agent/return_policy.zip --horizon 256
```

Open `local-runs/demo/evaluation.mp4` to watch four games, or `local-runs/demo/evaluation.json` for their measurements. The short horizon exercises the evaluation pipeline. The archived full-game results used the policy-search controllers. [Controller experiment notes](policy_lab/README.txt)

To start a new PPO trial using the first trial's configuration, run these commands from the same directory. The configuration sets a training duration of 1,200 seconds.

```powershell
New-Item -ItemType Directory -Force local-runs/first-trial | Out-Null
Copy-Item runs/001_trial/config.json local-runs/first-trial/config.json
.\.venv\Scripts\python.exe experiment.py train --run local-runs/first-trial
```

## Restore the training files

Each ZIP on the release page is independently extractable and preserves repository-relative paths. Extract the volumes you need into the repository root. For a complete copy, extract all the ZIP volumes there. `FILE-INDEX.tsv.gz` lists each training file, its location in Git or a named volume, its uncompressed size, and its SHA-256. `SHA256SUMS.txt` lists the release downloads so you can verify them. [Release downloads](https://github.com/kingdomoVuigeil/pokemon-gold-reinforcement-learning/releases/tag/training-archive-v1)

The archive preserves **177,587 training files**. The 133 ZIP volumes total **26.65 GiB**. A full checkout with extracted data takes about 33 GiB, plus space for the downloads. For a single trial, look up its path in the file index and download the named volume.

To fetch the full set with GitHub CLI and extract it from the repository root in PowerShell, run the following. Checksums cover the ZIPs and the file index. [GitHub CLI download reference](https://cli.github.com/manual/gh_release_download)

```powershell
gh release download training-archive-v1 --dir ../gold-training-downloads --skip-existing
if ($LASTEXITCODE -ne 0) { throw "Download interrupted. Run the download command again." }
$downloads = Get-Item ../gold-training-downloads
Get-Content (Join-Path $downloads.FullName SHA256SUMS.txt) | ForEach-Object {
    $expected, $name = $_ -split '  ', 2
    $file = Join-Path $downloads.FullName $name
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $expected) {
        throw "Checksum mismatch for $name"
    }
}
Get-ChildItem -LiteralPath $downloads.FullName -Filter '*.zip' | ForEach-Object {
    tar -xf $_.FullName
    if ($LASTEXITCODE -ne 0) { throw "Extraction failed for $($_.Name)" }
}
```

The archive covers experimental inputs, code, and saved outputs. Machine-specific path prefixes were shortened in text files. Original machines' Python installations, transient locks and caches, personal automation settings, the commercial ROM, and documentary editing workspaces are outside the training archive. Pokémon and the game assets belong to their respective owners. Third-party reference code is pinned to the original repositories. [pret/pokegold](https://github.com/pret/pokegold) · [gymboy](https://github.com/nobodyPerfecZ/gymboy)
