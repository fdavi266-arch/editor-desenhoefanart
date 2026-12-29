import tempfile,subprocess as sp
from pathlib import Path
import numpy as np
import engine as e

def run():
 a=np.full((27,160,160),240,'u1')
 for i in range(14):
  a[i:,78:81,69+i*2:71+i*2]=32
 for digital in (True,False):
  track=e.track608(a,(.5,.5),digital)
  assert track[13,0]-track[3,0]>.06
  assert np.max(abs(np.diff(track,axis=0)))<=.01201
  assert abs(track[-1,0]-.5)<.004
  assert np.allclose(e.track608(a*0,(.5,.5),digital),.5)
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp)
  art=root/'test.png';film=root/'movie.mp4'
  def ff(*args):sp.run([e.FF,'-loglevel','error','-filter_threads','1',*map(str,args)],check=True)
  ff('-f','lavfi','-i','color=white:s=3000x4000,drawgrid=w=210:h=265:t=9:c=black','-frames:v','1','-threads','1',art)
  boxes=e.photo608(art,0,None)
  assert len(boxes)>=2 and all(720<=w<=1080 and w*16==h*9 for *_,w,h in boxes),boxes
  for width in [270,1080]:
   raw=e.still608(art,boxes[0][2:],width)
   assert len(raw)==width*(width*16//9)*3//2 and np.std(np.frombuffer(raw,'u1')[:width*width])>10
  ff('-f','lavfi','-i','color=white:s=1280x720:r=30:d=2,drawgrid=w=80:h=80:t=5:c=black','-threads','2',film)
  long=root/'long.mp4'
  ff('-stream_loop','6','-i',film,'-c','copy',long)
  stats=dict(auto600=True,art534=str(art))
  out,count=e.export([long],root,seconds=10,ending=2,quality='full',stats=stats,opening545='auto')
  assert e.samples526(out)==300 and stats['clock534']['plan601'][0][0]==-1
  for pair in [None,dict(speed=1,shift=0,path=film)]:
   for mode in [0,1,2]:
    p=e.video608(film,0,'',12,270,pair,(.5,.5),mode)
    frames,_=p.communicate(timeout=20)
    assert not p.returncode and len(frames)==270*480*12*3//2
    y=np.frombuffer(frames,'u1').reshape(12,-1)[:,:270*480].reshape(12,480,270)
    if pair:assert y[:,-70:].mean()>150
    else:
     band=np.ptp(np.flatnonzero(y[0].mean(1)>80))+1
     assert (112<=band<=121 if mode==0 else 146<=band<=154),band
  print('Photo detail, pencil motion, lost contact, digital split and framing OK')
if __name__=='__main__':run()
