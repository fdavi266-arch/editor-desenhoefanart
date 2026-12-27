from pathlib import Path
import tempfile, subprocess as sp
import numpy as np
import engine as e

def test_digital():
 def ff(*args):
  return sp.check_output([e.FF,'-v','error','-threads','1','-filter_threads','1',*map(str,args)])
 with tempfile.TemporaryDirectory() as tmp:
  d=Path(tmp)
  screen,phone,pic=[d/name for name in ('s.mp4','p.mp4','final.png')]
  for path,src in [(screen,'color=white:s=320x180'),(phone,'color=blue:s=320x180,drawbox=x=0:y=0:w=160:h=180:color=red:t=fill')]:
   ff('-f','lavfi','-i',src,'-t',5,'-c:v','libx264',path)
  ff('-f','lavfi','-i','color=green@0:s=160x160,format=rgba,drawbox=x=40:y=40:w=80:h=80:color=red:t=fill:replace=1','-frames:v',1,'-threads',1,pic)
  pair=dict(path=str(phone),shift=0,speed=1,begin=0,end=4.9)
  for quality in ['preview','full']:
   stats=dict(pairs531={str(screen):pair},art534=str(pic))
   out,n=e.export([screen],d,seconds=10,ending=1,frame_plan=[list(range(120))],cuts={phone:[0,0,500,1000]},stats=stats,quality=quality)
   frames=np.frombuffer(ff('-i',out,'-vf','scale=90:160','-pix_fmt','rgb24','-f','rawvideo','-'),'u1').reshape(-1,160,90,3)
   assert n==len(frames)==120
   assert frames[0,135,52,0]>215 and frames[0,135,52,2]<30
   assert frames[-1,80,45,0]>210 and frames[-1,80,45,2]<30
   assert frames[-1,80,2].min()>220 and frames[-1,135,52].max()<20
   print(quality,'crop, alpha, framing and duration OK')
  sub=d/'trim';sub.mkdir()
  stats['clock534']['left']=stats['clock534']['left'][:100]
  out,n=e.export([screen],sub,ending=1,frame_plan=[list(range(100))],stats=stats)
  raw=ff('-i',out,'-vf','scale=90:160','-pix_fmt','rgb24','-f','rawvideo','-')
  frames=np.frombuffer(raw,'u1').reshape(-1,160,90,3)
  assert frames[85,80,45].max()<25 and frames[85,50,45].min()>215 and frames[-1,80,45,2]<30
  print('trim timing OK')
  a=np.full((72,96),115);a[24:46,35:55]=240
  assert e.interface534(a)
  a=np.random.default_rng(1).integers(45,145,(32,80))
  assert e.covered534(a,a*0+110,a*0+145)
  assert not e.covered534(a,a*0+128,a*0+128)
  import sys,types
  from unittest.mock import patch
  with patch.dict(sys.modules,updates=types.SimpleNamespace(STORE=d,cfg={})):
   import editor
   assert 'variação' in editor.report534([20,105,250])
   assert 'insuficiente' in editor.report534([None,0,None])
   assert 'Sem desvio' in editor.report534([10,-25,22])
if __name__=='__main__':test_digital()
