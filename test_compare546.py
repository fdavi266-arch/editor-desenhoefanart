import subprocess as sp,tempfile,types,sys,json
from pathlib import Path
import engine as e
from unittest.mock import patch
import numpy as np
def run():
 with tempfile.TemporaryDirectory() as td:
  root=Path(td)
  sys.modules['updates']=types.SimpleNamespace(STORE=root,cfg={},encode=lambda v:json.dumps(v).encode(),atomic=lambda p,b:None)
  import editor as ed
  ed.up.save=ed.up.cfg.update
  def ff(*args):return sp.check_output([e.FF,'-v','error','-filter_threads','1',*map(str,args)])
  def frames(f):return np.frombuffer(ff('-i',f,'-vf','scale=90:160,format=gray','-frames:v',90,'-threads','1','-f','rawvideo','-'),'u1').reshape(-1,160,90)
  f=root/'draw.mp4';art=root/'art.png'
  ff('-f','lavfi','-i','color=white:s=720x720:r=30:d=14,drawbox=x=120:y=112:w=300:h=210:t=7:color=black,drawbox=x=350:y=440:w=220:h=180:t=12:color=black','-c:v','libx264','-threads','2',f)
  ff('-i',f,'-frames:v',1,'-threads','1',art)
  ed.newproject('Teste')
  ed.files.append(f);ed.stamps[f]=ed.stamp(f);ed.meta[f]=dict(duration=14)
  opts=dict(seconds=10,ending=2,mode='motion',fit='center')
  for digital in (False,True):
   pair={str(f):dict(path=str(f),stamp=ed.stamp(f),begin=0,end=13,speed=1,shift=0)} if digital else {}
   p=ed.projects[ed.current]
   if digital:
    p['art534']=str(art)
    ed.audio=root/'test.wav'
    ff('-f','lavfi','-i','sine=duration=4',ed.audio)
   with patch.object(ed,'pairs531',return_value=pair),patch.object(e,'scan_cached',wraps=e.scan_cached) as scans:
    sig=ed.timeline(True)
    key='b'*32 if digital else 'a'*32
    folder=ed.session549()/'compare546'/key
    for rep in range(2):
     ed.compare546({f:f},dict(opts),sig,key,int(digital))
     assert ed.state.get('compare546')==key,ed.state
    assert scans.call_count==0 # direct sampling, even without a saved preview
    assert ed.result is None and not p.get('preview')
    assert set(ed.state['skipped612'])=={'1','2'},ed.state
    for i in [0]:
     path=folder/(str(i)+'.mp4')
     assert e.samples526(path)==90
     assert ed.state['sound546']==digital
     if digital:
      samples=np.frombuffer(ff('-i',path,'-map','0:a:0','-ar','8000','-f','s16le','-'),'<i2')
      assert len(samples)>=23900 and samples.std()>100
     choice=e.OPENINGS546[i+3*int(digital)]
     st=dict(auto600=True,pairs531=dict(pair),art534=p.get('art534'))
     out,n=e.export([f],root,quality='preview',opening545=choice,stats=st,**opts)
     a,b=frames(path),frames(out)
     diff=np.abs(a.astype(float)-b).mean()
     print(digital,i,n,diff)
     assert n==300 and diff<2
if __name__=='__main__':run()
