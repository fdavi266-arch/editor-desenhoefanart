from pathlib import Path
import subprocess as sp,sys,types,tempfile
from unittest.mock import patch
import numpy as np

def test_captions():
 with tempfile.TemporaryDirectory() as tmp:
  folder=Path(tmp)
  sys.modules.setdefault('updates',types.SimpleNamespace(STORE=folder,cfg={}))
  import editor as e
  path=folder/'test.mp4'
  ff=[e.engine.FF,'-v','error','-filter_threads','1']
  sp.check_call(ff+['-f','lavfi','-i',"color=black:s=360x640:r=30,drawbox=y=96:w=360:h=224:color=white:t=fill,drawbox=y=416:w=360:h=224:color=blue:t=fill:enable='lt(n,30)',drawbox=y=180:w=360:h=320:color=white:t=fill:enable='gte(n,30)'",'-frames:v','60','-threads','2',str(path)])
  p=dict(showCaps=True,art534='a.png',cueKey='ok',cues=[[0,2,'A Hornet está pronta para o próximo desafio']],preview=dict(path=str(path),stamp=e.stamp(path),clock534=dict(left=list(range(60,0,-1)),end=30)))
  with patch.object(e,'pairs531',return_value={'screen':{}}),patch.object(e,'audio',True),patch.object(e,'cap_key',return_value='ok'):
   assert e.position539(p)=='middle'
   size,events=e.placements539(p,'middle')
   assert len(events)==2 and events[0][1]==events[1][0]==1
   assert events[0][3]==1104 and events[1][3]==1710
   assert all(row[2].count('\n')==1 for row in events)
   (folder/'voz.ass').write_text(e.caption_sheet(p),encoding='utf-8-sig')
   raw=sp.check_output(ff+['-f','lavfi','-i','color=black:s=1080x1920:r=1','-vf','ass=voz.ass','-frames:v','2','-threads','1','-f','rawvideo','-pix_fmt','gray','-'],cwd=folder)
   for img,center in zip(np.frombuffer(raw,'u1').reshape(2,1920,1080),[1104,1710]):
    y,x=np.where(img>120)
    assert abs(int(y.min()+y.max())/2-center)<18 and np.ptp(y)<210 and x.min()>90 and x.max()<990
   for pos in ['top','bottom']:
    p['position539']=pos
    assert r'\pos' not in e.caption_sheet(p)
  with patch.object(e,'pairs531',return_value={}):
   assert e.position539(p)=='bottom'
  print('Center, PNG transition and 1080p subtitles OK')
if __name__=='__main__':test_captions()
