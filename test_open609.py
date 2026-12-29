import numpy as np,engine as e,subprocess as sp,tempfile
from pathlib import Path

def run():
 a=np.full((22,160,160),230,'u1')
 for k in range(22):a[k,55:82,55+k*2:75+k*2]=20
 assert np.ptp(e.track608(a,(.5,.5),False),axis=0).max()<.001
 a.fill(230)
 for k in range(22):a[k:,80,46+k]=32
 t=e.track608(a,(.30,.5),False,.5)
 assert t[-1,0]>t[0,0]+.08
 print('Lateral stroke and obstruction OK')
 y,x=np.indices((160,160))
 ink=((x-77)**2+(y-68)**2<32**2)&((x*7+y*5)%17<3)
 ink[10:135,44:46]=True
 shift=np.roll(ink,(6,-8),(0,1))
 off=e.align609(ink,shift,1)
 print('Registration',off)
 assert np.allclose(off,[-8/160,6/160,0],atol=.01)
 with tempfile.TemporaryDirectory() as td:
  pic=Path(td)/'test.jpg';out=Path(td)/'prepared.png'
  sp.run([e.FF,'-v','error','-filter_threads','1','-f','lavfi','-i','color=gray:s=1600x1200,drawbox=x=280:y=110:w=1040:h=980:color=white:t=fill,drawbox=x=420:y=250:w=750:h=650:t=8:color=black','-frames:v','1','-threads','1',str(pic)],check=True)
  raw=pic.read_bytes()
  assert 'perspective' in e.photo_filter609(pic)
  assert e.prepare609(pic,True).startswith(b'\x89PNG')
  e.prepare609(pic,True,out)
  assert pic.read_bytes()==raw and out.stat().st_size
  boxes=e.photo608(out,0,None,[[.2,.22],[.5,.42],[.8,.67]])
  assert len(boxes)==3 and boxes[0][2]<boxes[-1][2]
  print('Page detection, correction and three details OK')
  film=Path(td)/'film.mp4'
  sp.run([e.FF,'-v','error','-f','lavfi','-i','color=white:s=1280x720:r=30:d=1','-threads','2',str(film)],check=True)
  for fit in ('whole','center'):
   sample=(ink,None,np.zeros_like(ink),1280 if fit=='whole' else 720,720,ink,None)
   for mode in (0,1,2):
    layout=e.layout609([(0,0)],{(0,0,''):sample},mode)[0]
    proc=e.video608(film,0,e.framing(fit),6,1080,None,(.5,.5),mode,layout)
    y=np.frombuffer(proc.communicate()[0],'u1')[:1080*1920].reshape(1920,1080)
    print(fit,mode,round(100*(y<30).mean(),1))
    assert (y<30).mean()<(.65 if mode==0 else .47)
if __name__=='__main__':run()
