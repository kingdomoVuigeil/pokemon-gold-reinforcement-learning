"""Select actual fresh-run footage and verify its milestone frames."""
from pathlib import Path
import json,subprocess,shutil
from PIL import Image,ImageDraw
import imageio_ffmpeg,numpy as np
from policy_lab.common import HOME,read_json,write_json


def main():
    report=HOME/'hourly_reviews/20261105_073654_review08'
    summary=read_json(report/'after_summary.json');assert summary['ready']
    # Prefer the fastest observed eight-badge completion that also retained next-stage readiness.
    # A faster eight-badge completion without a Waterfall-compatible carrier is disclosed separately.
    candidates=[r for r in summary['runs'] if r['field_milestones']['rising_badge_earned']
                and r['field_milestones']['waterfall_learned'] and r['field_milestones']['whirlpool_used']]
    def surf_action(r):return next(t['action'] for t in r['milestone_timeline'] if t['milestone']=='rising_badge_earned')
    row=min(candidates,key=lambda r:(surf_action(r),r['losses']))
    folder=Path(row['evaluation']).parent;video=row['video'];images=[];matches=[]
    for stem in ('story_waterfall_obtained','story_waterfall_learned','story_clair_defeated','story_whirlpool_used','story_rising_badge_earned'):
        proof=read_json(folder/'milestones'/f'{stem}.json')
        action=proof['objective']['steps'];start=max(0,action/60-3)
        reference=np.asarray(Image.open(folder/'milestones'/f'{stem}.png').convert('RGB'),dtype=np.float32)
        g=imageio_ffmpeg.read_frames(video,input_params=['-ss',str(start)])
        m=next(g);best=None
        for n,raw in enumerate(g):
            frame=np.frombuffer(raw,np.uint8).reshape(m['size'][1],m['size'][0],3)
            mse=float(np.mean((frame.astype(np.float32)-reference)**2))
            if best is None or mse<best[0]:best=(mse,n,frame.copy())
            if n>=149:break
        g.close();assert best[0]<250,(stem,best[0])
        images.append((stem,Image.fromarray(best[2])))
        matches.append(dict(milestone=stem,action=action,actual_video_seconds=start+best[1]/15,mse=best[0],checkpoint=str(folder/'milestones'/f'{stem}.json')))
    sheet=Image.new('RGB',(320*len(images),360),'white');draw=ImageDraw.Draw(sheet)
    for i,(stem,im) in enumerate(images):sheet.paste(im,(320*i,0));draw.text((320*i+3,339),stem,fill='black')
    sheet.save(report/'fresh_milestones_actual.png')
    seconds=matches[-1]['actual_video_seconds']+4;out=report/'after_verified_rollout.mp4'
    assert not out.exists(),'Do not overwrite previously selected evidence'
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-y','-i',video,'-t',str(seconds),'-c','copy','-movflags','+faststart',str(out)],check=True)
    g=imageio_ffmpeg.read_frames(str(out));meta=next(g);count=sum(1 for _ in g)
    assert count>0
    selection=dict(review_video=str(out),source_video=video,source_notes=row['notes'],source_evaluation=row['evaluation'],
        lane=row['lane'],run=row['run'],first_verified_rising_action=surf_action(row),
        trim_seconds=seconds,decoded_frames=count,video_seconds=meta['duration'],matches=matches,
        selection_rule='Fastest verified eight-badge completion among games with learned Whirlpool and actual learned Waterfall and proved Whirlpool crossing.',
        disclosure='Actual uninterrupted canonical fresh-game footage from first action through first verified Rising Badge award. Original full action-budget MP4 retained.24x playback,no audio. Adaptive development sample,not optimality.')
    write_json(report/'video_selection.json',selection)
    shutil.copy2(row['notes'],report/'after_run_notes.txt')
    print(json.dumps(selection,indent=2))


if __name__=='__main__':main()
