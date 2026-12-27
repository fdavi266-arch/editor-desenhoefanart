from pathlib import Path
import tempfile,subprocess as sp
import numpy as np
import engine as e

def test_layout():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp)
  screen,cam=root/'screen.mp4',root/'camera.mp4'
  for path,src in [(screen,"color=white:s=1280x800:r=30,drawbox=x=540:y=300:w=200:h=200:c=black:t=fill,drawbox=x=30:y=40:w=40:h=40:c=black:t=fill:enable='gte(t,0.2)'"),(cam,"color=blue:s=1280x720:r=30,drawbox=x=540:y=260:w=200:h=200:c=white:t=fill")]:
   sp.run([e.FF,'-v','error','-f','lavfi','-i',src,'-frames:v','12','-threads','2',str(path)],check=True)
  for quality,w in [('preview',360),('full',1080)]:
   pair=dict(path=str(cam),shift=0,speed=1,begin=0,end=.4)
   out,n=e.export([screen],root,ending=0,quality=quality,frame_plan=[list(range(10))],stats=dict(pairs531={str(screen):pair}))
   b=sp.check_output([e.FF,'-v','error','-i',str(out),'-pix_fmt','gray','-f','rawvideo','-'])
   h=w*16//9;t=h*13//20
   a=np.frombuffer(b,'u1').reshape(-1,h,w)
   assert n==len(a)==10 and a[0,0].max()<10 and a[0,t-1].max()<10 and a[0,t//2,5]>230 and a[0,t:,0].max()<55
   def strokes(panel):return (panel<80)&(panel>200).any(1)[:,None]&(panel>200).any(0)[None,:]
   for mask,size in [(strokes(a[0,:t]),w*200/1080),(a[0,t:]>200,(h-t)*200/720)]:
    y,x=np.where(mask)
    assert abs(np.ptp(x)+1-size)<3 and abs(np.ptp(y)+1-size)<3
   edge=strokes(a[-1,:t])[:,:w//3]
   assert edge.sum()>=(40*w/1280-2)**2
   assert strokes(a[-1,:t]).sum()>0.95*(40**2+200**2)*(w/1280)**2
   print(quality,'65/35, square geometry, edge retention OK')
if __name__=='__main__':test_layout()
