import tempfile,subprocess as sp
from pathlib import Path
import engine as e
import numpy as np

def run():
 with tempfile.TemporaryDirectory() as td:
  root=Path(td);movie=root/'motion.mp4'
  # Build a stroke at a time. The existing marks remain on the paper.
  page=np.full((540,540),230,'u1')
  page[40:500,130:135]=35;page[40:500,395:400]=35
  for y in range(40,500,70):page[y:y+4,130:400]=35
  with sp.Popen([e.FF,'-v','error','-f','rawvideo','-pix_fmt','gray','-s','540x540','-r','30','-i','-','-threads','2','-pix_fmt','yuv420p',str(movie)],stdin=sp.PIPE) as writer:
   for i in range(720):
    x=138+(i%40)*6;y=50+(i//40)*24
    page[y:y+5,x:x+6]=35
    writer.stdin.write(page.tobytes())
  for digital in (False,True):
   pairs={str(movie):dict(path=str(movie),speed=1,shift=0,begin=0,end=24)} if digital else {}
   shared={}
   for mode in (0,1,2):
    st=dict(pairs531=pairs,compare546=shared,auto600=True,seconds601=5.7)
    out,n=e.export([movie],root,quality='preview',stats=st,opening545=e.OPENINGS546[mode],frame_plan=[list(range(0,600,2))],seconds=10,ending=2)
    shots=st['clock534']['plan601']
    print(mode,n,shots,flush=True)
    assert n==171 and e.samples526(out)==171
    if mode==2:assert len(shots)==3 and shots==sorted(shots)
    if mode==1:assert len(shots)==1
   assert len(shared['probe601'])==9
if __name__=='__main__':run()
