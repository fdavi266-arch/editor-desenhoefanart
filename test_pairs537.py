import engine as e, numpy as np, tempfile,subprocess as sp
from pathlib import Path
from unittest.mock import patch

def test_pairs():
 c=e.Compose534(360,True,None,0)
 def frame(hair=False,mark=False):
  f=np.full(c.inputSize,128,'u1')
  y=f[:360*1056].reshape(1056,360);y[:]=235
  y[416:640]=40
  if mark:y[160:180,180:188]=22
  if hair:
   y[460:640]=np.random.default_rng(2).integers(35,150,(180,360))
   u,v=f[360*1056:].reshape(2,528,180)
   u[230:320]=108;v[230:320]=144
  return f
 assert not e.choose537(frame(True),frame(),c)
 assert e.choose537(frame(True,True),frame(),c)
 assert e.choose537(frame(),frame(True),c)
 assert e.workspace537(np.pad(np.full((40,90),235),((3,3),(0,0)),constant_values=120))
 with tempfile.TemporaryDirectory() as tmp:
  d=Path(tmp);s=d/'s.mp4';p=d/'p.mp4'
  for f,src in [(s,"color=white:s=320x200:r=30,drawbox=x=0:y=0:w=320:h=40:c=gray:t=fill:enable='lt(mod(n,30),10)'"),(p,'color=blue:s=320x180:r=30')]:
   sp.check_call([e.FF,'-v','error','-f','lavfi','-i',src,'-t','4','-threads','2',str(f)])
  stats=dict(pairs531={str(s):dict(path=str(p),shift=0,speed=1,begin=0,end=4)},previewCache=d/'cache')
  def render(q,ids=None):
   with patch.object(e,'scan_cached',return_value=np.ones(8)),patch.object(e,'plan',return_value=[np.array([0,30,60,90])]):
    out,n=e.export([s],d,quality=q,stats=stats,ending=0,frame_plan=ids,identities=['clip'])
    assert n==4 and stats['ids']==[[15,45,75,90]],stats['ids']
    out.unlink()
  render('preview')
  render('preview',stats['ids'])
  assert stats['cachedFrames']==4
  render('full',stats['ids'])
  render('full')
  print('Paired substitutions, cache, protected strokes and 1080p OK')
if __name__=='__main__':test_pairs()
