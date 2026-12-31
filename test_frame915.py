import sys, tempfile, types, subprocess as sp
from pathlib import Path
from unittest.mock import patch
import numpy as np
import engine as e

def run():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp)
  with patch.dict(sys.modules,updates=types.SimpleNamespace(STORE=root,cfg={})):
   import editor as ed
   boxes=[[.4,.2,.6,.8]]*3
   assert e.stable600(boxes,720)==[125,750]
   assert e.stable600(boxes,480) is None
   assert e.stable600(boxes,1080)==[170,660]
   for digital in (False,True):
    stats=dict(digital600=digital,dimensions915={'clip':(1280,720)},compare546=dict(boxes600={0:[125,750]}))
    args=(['clip'],[list(range(90))],stats)
    assert e.prepare600(*args,{},'center',None,None)['clip']==('auto600',125,750)
    manual={'clip':[10,0,980,1000]}
    assert e.prepare600(*args,manual,'center',None,None)==manual
   row=dict(track=[[200,96,2]]*30,pad905=[0,6],detail914=[1]*30)
   def camera(w,h,cut='whole',r=row):
    return ed.camera908(r,0,30,dict(w=w,h=h),cut)
   info=dict(shots=[[0,0,.5,.5,'whole',False]],story905=True)
   hd=camera(1280,720)
   assert abs(hd['field915'][0]*1280-540)<.01
   assert camera(1280,720,r=dict(row,detail914=[0]*30))['field915'][0] > hd['field915'][0]
   assert camera(1280,720,[0,0,400,1000])['field915']==[1.,1.]
   assert camera(720,1280)['field915']==[.82,.82]
   assert camera(0,0)['field915']==[1.,1.]
   path=root/'sample.mp4'
   sp.run([e.FF,'-v','error','-f','lavfi','-i','color=white:s=1280x720:r=30:d=1,drawbox=x=750:y=310:w=100:h=100:color=black:t=fill','-threads','2',path],check=True)
   info['cameras908']=[hd]
   for w in (270,360,1080):
    h=w*16//9
    frames=list(e.labframe901(None,info,0,w,3,lambda i:path))
    assert len(frames)==3
    y=np.frombuffer(frames[0],'u1')[:w*h].reshape(h,w)
    active=y.max(1)>200
    assert abs(active.mean()-.75)<.01
    yy,xx=np.where((y<80)&active[:,None])
    assert abs(np.ptp(xx)-np.ptp(yy))<3 and abs(xx.mean()-w/2)<4
    assert abs(np.ptp(xx)+1-w*100/540)<3
    print(w,h,active.mean(),np.ptp(xx)+1,np.ptp(yy)+1)
   # The split phone panel must keep the outer markers in portrait.
   raw=sp.check_output([e.FF,'-v','error','-filter_threads','1','-f','lavfi','-i',
    'color=white:s=720x1280,drawbox=x=320:y=170:w=80:h=80:c=black:t=fill,drawbox=x=320:y=1030:w=80:h=80:c=black:t=fill',
    '-vf',e.phone915(1080,672,'lanczos'),'-frames:v','1','-threads','1','-f','rawvideo','-'])
   phone=np.frombuffer(raw,'u1')[:1080*672].reshape(672,1080)
   assert phone[50,540]<60 and phone[-50,540]<60 and phone[330,540]>200
   info['cameras908']=[dict(ratio=.8,anchors=[[.5,.5]]*3)]
   assert len(list(e.labframe901(None,info,0,360,3,lambda i:path)))==3
if __name__=='__main__':run()
