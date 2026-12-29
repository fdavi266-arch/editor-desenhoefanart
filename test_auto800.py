import engine as e
import numpy as np
import tempfile
from pathlib import Path
import subprocess as sp

def run():
 images=np.full((60,160,160,3),215,'u1')
 for i,a in enumerate(images):
  x=50+i//2
  a[67:92,x+22:x+60]=[185,116,89]
  a[79:82,x:x+23]=35
  a[80,40:x]=147
  a[:5]=0
 p,q=e.tip800(images,(.3,.5))
 assert q>.8 and np.max(abs(p[:,0]*160-50-np.arange(60)//2))<5
 assert not e.tip800(images[:1].repeat(50,0),(.3,.5))[1]>.35
 with tempfile.TemporaryDirectory() as folder:
  path=Path(folder)/'test.mp4'
  sp.run([e.FF,'-v','error','-f','lavfi','-i','color=white:s=720x480:r=30:d=3,drawbox=x=320:y=100:w=24:h=250:c=black:t=fill','-threads','2',str(path)],check=True)
  for pair in [None,dict(path=path,speed=1,shift=0)]:
   proc=e.video608(path,0,'',57,270,pair,(.5,.5),2,[.6,0,0,0,1.,.018])
   frames=np.frombuffer(proc.communicate()[0],'u1').reshape(57,720,270)
   spans=[]
   for frame in frames[::8]:
    y,x=np.where(frame[115:195,75:195]<50)
    spans.append((x.min(),np.ptp(x)))
   assert abs(spans[-1][0]-spans[0][0])>5 and np.ptp([w for x,w in spans])<=2
 print('Tracking, confidence, constant scale and paired timing OK')
if __name__=='__main__':run()
