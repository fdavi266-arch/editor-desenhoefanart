import tempfile,subprocess as sp
from pathlib import Path
import engine as e
import numpy as np

def run():
 with tempfile.TemporaryDirectory() as td:
  image=Path(td)/'art.png'
  sp.run([e.FF,'-v','error','-filter_threads','1','-f','lavfi','-i','color=white:s=3000x4000,drawgrid=w=97:h=3900:t=9:c=black','-frames:v','1','-threads','1',image],check=True)
  boxes=e.photo608(image,0,None,[[.5,.5],[0,0],[1,1]],[3,4,6])
  assert boxes[0]==[-1,0,1130,1344,738,1312]
  for _,_,x,y,w,h in boxes:
   assert 16*w==9*h and 0<=x<=3000-w and 0<=y<=4000-h
  assert boxes[0][-1]>boxes[1][-1]>boxes[2][-1]
  for width in (270,1080):
   height=width*16//9
   for i,data in enumerate(e.photo700(image,boxes[0][2:],width,15)):
    frame=np.frombuffer(data,'u1')[:width*height].reshape(height,width)
    assert frame[:8].mean()>90 and frame[-8:].mean()>90
    if not i:first=frame.copy()
   assert i==14 and np.abs(first.astype(float)-frame).mean()>2
  print('Bounds, aspect, motion and no black bands OK')
if __name__=='__main__':run()
