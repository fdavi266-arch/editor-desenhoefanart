import engine as e
from pathlib import Path
import tempfile,time,subprocess as sp
from unittest.mock import patch

def run():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp);f=root/'source.mp4'
  def ff(*args):
   return sp.check_output([e.FF,'-v','error','-filter_threads','1',*map(str,args)])
  ff('-f','lavfi','-i','color=white:s=720x720:r=30:d=42,drawbox=x=120:y=112:w=300:h=210:t=7:color=black,drawbox=x=350:y=440:w=220:h=180:t=12:color=black','-threads','2',f)
  for digital in (False,True):
   bank={};cache=root/str(digital);cache.mkdir()
   pairs={str(f):dict(path=str(f),shift=0,speed=1,begin=0,end=42)} if digital else {}
   ids=[list(range(0,1200,2))]
   def render(style,compare=False):
    st=dict(pairs531=pairs,auto600=True,seconds601=3,previewCache=cache,heads604=(bank,cache,'a'))
    if compare:st.update(compare546={})
    out,n=e.export([f],root,quality='preview',stats=st,frame_plan=ids,identities=['clip'],opening545=style,seconds=20,ending=2)
    assert e.samples526(out)==n==(90 if compare else 600)
    if not compare:assert st['segments']==[600] and st['ids']==ids
    return st,out
   first,_=render('auto')
   assert first['cachedFrames']==0
   _,clip=render('more1',True)
   with patch.object(e,'plan601',side_effect=AssertionError('repeated probe')):
    st,out=render('more1')
   print(digital,st['cachedFrames'],flush=True)
   assert st['cachedFrames']==600
   def data(p):return ff('-i',p,'-frames:v','90','-pix_fmt','yuv420p','-f','rawvideo','-')
   assert data(clip)==data(out)
   ids[0][93]+=1;ids[0][400]+=1
   st,out=render('more1')
   assert st['cachedFrames']==360,st['cachedFrames']
   ff('-xerror','-i',out,'-f','null','-')
   for path in cache.glob('*_120.mp4'):path.write_bytes(b'bad')
   st,_=render('more1')
   assert st['cachedFrames']==120,st['cachedFrames']
if __name__=='__main__':run()
