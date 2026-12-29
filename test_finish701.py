import engine as e, tempfile,subprocess as sp
from pathlib import Path
import numpy as np
def run():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp)
  def ff(*args):
   return sp.check_output([e.FF,'-v','error','-filter_threads','1','-threads','2',*map(str,args)])
  photo=root/'sheet.jpg';film=root/'clip.mp4'
  ff('-f','lavfi','-i','color=0x674331:s=1800x1200,drawbox=x=120:y=70:w=1560:h=1060:c=0xcacaca:t=fill,drawbox=x=630:y=184:w=380:h=818:c=black:t=10,drawbox=x=650:y=240:w=220:h=345:c=black:t=18,drawbox=x=1490:y=380:w=220:h=540:c=0xc78053:t=fill','-frames:v',1,'-threads','1',photo)
  initial=photo.read_bytes()
  vf,w,h,rect=e.framing701(photo)
  print(vf,w,h,rect,flush=True)
  assert 'perspective' in vf and 'curves' in vf and rect[2]<.8
  assert not e.framing701(photo,True)[0]
  bounds,png=e.preview701(photo,False,True)
  assert bounds==rect and png.startswith(b'\x89PNG')
  ff('-f','lavfi','-i','color=blue:s=640x480:d=8:r=30','-threads','2',film)
  for digital,quality in [(False,'preview'),(True,'preview'),(False,'full')]:
   pair={str(film):dict(path=str(film),shift=0,speed=1,begin=0,end=7)} if digital else {}
   stats=dict(auto600=True,art534=str(photo),original701=str(photo),digital600=digital,pairs531=pair,finish701=dict(rect=[.31,.1,.60,.9]) if digital else {})
   d=root/(str(digital)+quality);d.mkdir()
   out,n=e.export([film],d,seconds=10,ending=1,frame_plan=[list(range(180))],stats=stats,quality=quality)
   frames=np.frombuffer(ff('-i',out,'-vf','scale=90:160','-pix_fmt','rgb24','-threads','1','-f','rawvideo','-'),'u1').reshape(-1,160,90,3)
   assert len(frames)==n==180
   assert frames[-1,70,45].min()>155 and frames[-1].mean()>110
   assert np.ptp(frames[-1],axis=2).mean()<8
   assert abs(frames[-1].astype(float)-frames[-21]).mean()>2
   print(digital,quality,'ok',flush=True)
  assert initial==photo.read_bytes()
  import sys,types,json
  from unittest.mock import patch
  cfg={}
  up=types.SimpleNamespace(STORE=root,cfg=cfg,working=False,save=cfg.update,atomic=lambda f,data:None,encode=lambda x:json.dumps(x).encode())
  with patch.dict(sys.modules,updates=up):
   import editor as ed
   ed.newproject('Test',dict(ed.defaults,seconds=10,ending=2))
   project=ed.projects[ed.current]
   project.update(art534=str(photo),photo609=dict(points=[[.5,.5]],zooms=[3]),preview=dict(layout602=True,layout701=True,ids=[[1,2]]))
   ed.act('finish701',dict(pid=ed.current,art=photo.name,rect=[.3,.05,.7,.95],motion=False,correct=True))
   assert project['finish701']['rect']==[.3,.05,.7,.95] and project['photo609']['zooms']==[3]
   assert ed.pending603(project,project['preview']) and project['preview']['ids']==[[1,2]]
   print('Independent edits and preview invalidation OK')
if __name__=='__main__':run()
