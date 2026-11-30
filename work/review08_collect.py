"""Collect current-session review-eight evidence without touching live workers."""
from pathlib import Path
import json
from PIL import Image, ImageDraw
import imageio_ffmpeg
import numpy as np
from policy_lab.common import HOME, read_json, write_json


FIELD_FIELDS=('waterfall_obtained','waterfall_learned','waterfall_used','whirlpool_used','clair_defeated','dragon_fang_received','rising_badge_earned')
RADIO_FIELDS=('radio_tower_fake_director_defeated', 'basement_key_received', 'underground_basement_opened', 'underground_rival_defeated', 'card_key_received', 'radio_tower_card_door_opened', 'radio_tower_final_executive_defeated', 'radio_tower_cleared')

def main():
    report=HOME/'hourly_reviews/20261105_073654_review08'
    session=Path(read_json(HOME/'control.json')['session'])
    rows=[]; validation={}; images=[]; ready=True
    for lane in ('baseline','temperature','exploration','battle','hybrid'):
        ds=[]
        for run in (1,2):
            folder=session/'lanes'/lane/'generation_0001'/f'run_{run:02d}'/'attempt_01'
            d=read_json(folder/'evaluation.json')
            if not d.get('completed'):
                ready=False
                continue
            assert d.get('start_verified') and not d.get('proof_errors'),folder
            assert d.get('video_verified') and Path(d['video']).is_file(),folder
            notes=Path(d['notes']).read_text(encoding='utf-8')
            assert notes.strip(),folder
            ds.append(d)
            rows.append(dict(lane=lane,run=run,evaluation=str(folder/'evaluation.json'),
                notes=d['notes'],video=d['video'],badges=d['badges'],story=d['story_milestones'],
                badge_mask=d['johto_badge_mask'],badge_names=d.get('johto_badge_names',[]),
                strength_learned=d.get('strength_learned',False),
                radio_milestones={key:bool(d.get(key)) for key in RADIO_FIELDS},
                radio_trainer_evidence=d.get('radio_trainer_evidence'),radio_key_receipt_evidence=d.get('radio_key_receipt_evidence'),
                waterfall_status=d.get('waterfall_status'),whirlpool_learned=d.get('whirlpool_learned',False),
                field_milestones={key:bool(d.get(key)) for key in FIELD_FIELDS},
                field_evidence={key:d.get(key) for key in ('waterfall_receipt_evidence','waterfall_usage_evidence','whirlpool_usage_evidence','clair_battle_evidence','dragon_fang_receipt_evidence','rising_badge_evidence')},
                policy_diagnostics=d.get('policy_diagnostics',{}),
                wild_story_evidence=d.get('wild_story_evidence'),
                red_gyarados_resolved=d.get('red_gyarados_resolved',False),red_gyarados_caught=d.get('red_gyarados_caught',False),
                hideout_electrodes_resolved=d.get('hideout_electrodes_resolved',0),
                whirlpool_status=d.get('whirlpool_status'),
                end_map=d.get('map'),seed=d.get('seed'),steps=d.get('steps'),
                secretpotion_receipt_evidence=d.get('secretpotion_receipt_evidence'),
                losses=d['battles_lost'],flees=d['battles_fled'],
                raw_unnecessary_flees=d['unnecessary_flees'],surf_used=d.get('surf_used',False),
                surf_usage_evidence=d.get('surf_usage_evidence'),
                hall_of_fame=d['hall_of_fame'],champion_defeated=d['champion_defeated'],
                elite_four_defeated=d['elite_four_defeated'],
                milestone_timeline=d['milestone_timeline'],policy_actions=d.get('policy_actions',{}),
                note_header=notes[:1600]))
        validation[lane]=dict(trials=len(ds),badge6=sum(d['badges']>=6 for d in ds),
            badge7=sum(d['badges']>=7 for d in ds),
            badge8=sum(d['badges']>=8 for d in ds),
            fields={key:sum(bool(d.get(key)) for d in ds) for key in FIELD_FIELDS},
            radio={key:sum(bool(d.get(key)) for d in ds) for key in RADIO_FIELDS},
            radio_clear=sum(bool(d.get('radio_tower_cleared')) for d in ds),
            whirlpool_learned=sum(bool(d.get('whirlpool_learned')) for d in ds),
            waterfall_compatible=sum(bool(d.get('waterfall_status',{}).get('compatible_party_slots')) for d in ds),
            glacier=sum(bool(d['johto_badge_mask']&0x40) for d in ds),
            hideout=sum('rocket_hideout_cleared' in d['story_milestones'] for d in ds),
            hm06=sum('whirlpool_obtained' in d['story_milestones'] for d in ds),
            gyarados_resolved=sum(d.get('red_gyarados_resolved',False) for d in ds),
            gyarados_caught=sum(d.get('red_gyarados_caught',False) for d in ds),
            electrodes=[d.get('hideout_electrodes_resolved',0) for d in ds],
            new_story=[d['story_milestones'] for d in ds],
            storm=sum(bool(d['johto_badge_mask']&0x20) for d in ds),
            mineral=sum(bool(d['johto_badge_mask']&0x10) for d in ds),
            strength=sum(d.get('strength_learned',False) for d in ds),
            medicine=sum('secretpotion_received' in d['story_milestones'] for d in ds),
            jasmine_return=sum('jasmine_returned_to_gym' in d['story_milestones'] for d in ds),
            hm03=sum(d.get('surf_obtained',False) for d in ds),
            rod=sum(d.get('good_rod_obtained',False) for d in ds),
            surf_learned=sum(d.get('surf_learned',False) for d in ds),
            surf_used=sum(d.get('surf_used',False) for d in ds),
            hall_finishes=sum(d['hall_of_fame'] for d in ds),
            losses=[d['battles_lost'] for d in ds],flees=[d['battles_fled'] for d in ds])
        if ready and len(ds)==2:
            d=ds[-1]
            g=imageio_ffmpeg.read_frames(d['video'],input_params=['-ss',str(max(0,d['video_seconds']-.6))])
            m=next(g)
            for raw in g:last=raw
            im=Image.fromarray(np.frombuffer(last,np.uint8).reshape(m['size'][1],m['size'][0],3))
            images.append((lane,im))
    summary=dict(session=str(session),ready=ready,validation=validation,runs=rows,
        full_game_success=any(r['hall_of_fame'] for r in rows),
        evidence_kind='Two canonical fresh development games per family, not held-out confirmation or optimality')
    write_json(report/'after_summary.json',summary)
    if ready:
        sheet=Image.new('RGB',(320*5,360),'white');draw=ImageDraw.Draw(sheet)
        for i,(lane,im) in enumerate(images):
            sheet.paste(im,(320*i,0));draw.text((320*i+4,339),lane+' fresh game2',fill='black')
        sheet.save(report/'fresh_family_endings_actual.png')
    print(json.dumps(dict(ready=ready,session=str(session),validation={k:{name:v[name] for name in ('trials','badge8','fields','waterfall_compatible','hall_finishes','losses','flees')} for k,v in validation.items()}),indent=2))


if __name__=='__main__':main()
