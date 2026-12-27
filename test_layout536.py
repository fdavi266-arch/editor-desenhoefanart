import tempfile, subprocess as sp
from pathlib import Path
import numpy as np
import engine as e

def test_layout536():
 with tempfile.TemporaryDirectory() as tmp:
  path=Path(tmp)/'final.png'
  sp.check_call([e.FF,'-v','error','-f','lavfi','-i','color=white:s=2000x1200,drawbox=x=1200:y=40:w=600:h=600:c=black:t=fill,drawbox=x=1150:y=620:w=50:h=2:c=black:t=fill','-frames:v','1','-threads','1',str(path)])
  for w in [360,1080]:
   c=e.Compose534(w,True,None,30)
   h,t=c.h,c.top
   art=np.frombuffer(e.art534(path,w),'u1')[:w*h].reshape(h,w)
   rows=(art>200).any(1)
   assert art[0].max()==16 and art[-1].max()==16
   y,x=np.where((art<130)&rows[:,None])
   assert .86*w<np.ptp(x)<.93*w and abs(x.min()+x.max()-w)<5 and abs(y.min()+y.max()-h)<5
   assert abs(np.ptp(x)/np.ptp(y)-650/600)<.015
   frame=np.full(c.inputSize,128,'u1')
   a=frame[:(h+t)*w].reshape(h+t,w)
   a[:]=235
   a[t:h]=np.random.default_rng(35).integers(40,150,(h-t,w))
   chroma=frame[(h+t)*w:].reshape(2,(h+t)//2,w//2)
   chroma[0,t//2:h//2]=110;chroma[1,t//2:h//2]=145
   a[h+t//4:h+t//2,w//4:w//2]=16
   a[t//4:t//2,w*35//100:w//2]=16
   for left in [40,39,38,37,1]:
    out=c(frame,left)[:w*h].reshape(h,w)
    assert np.array_equal(out[t:],a[t:h])
    yy,xx=np.where(e.canvas538(out[:t].copy())<100)
    assert abs(xx.mean()-w/2)<2 and abs(yy.mean()-t/2)<2
   print(w,'PNG, fine tip, centering, continuous camera OK')
if __name__=='__main__':test_layout536()
