import argparse,json
from v2.common import CAMPAIGN

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['stop','resume','status']);a=p.parse_args()
    if a.action=='stop':
        CAMPAIGN.mkdir(parents=True,exist_ok=True)
        (CAMPAIGN/'STOP.flag').write_text('User requested stop via Gold v2 controls. Save the latest checkpoint and stop.\n')
        print('Stop requested. Training saves its latest checkpoint; evaluation stops at the next status boundary.')
    elif a.action=='resume':
        marker=CAMPAIGN/'STOP.flag'
        if marker.exists():marker.unlink()
        print('Campaign stop marker cleared by explicit Resume command. Global Gold STOP.flag is still respected.')
    elif (CAMPAIGN/'status.json').exists():print((CAMPAIGN/'status.json').read_text())
    else:print('Campaign has not started.')
