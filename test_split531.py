import sys,types,tempfile,subprocess as sp,json,wave,io
from pathlib import Path
import numpy as np
import engine
def test_split():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp)
  sys.modules.setdefault('updates',types.SimpleNamespace(STORE=root,cfg={}))
  import editor as e
  key=[2,6,3,0,4]
  marks=dict(code=key,points=[1.5,15])
  screen=root/'screen.mp4';phone=root/'phone.mp4';audio=root/'tones.wav'
  a=np.random.default_rng(8).normal(0,1300,24000*21)
  for i,at in enumerate([3.7,17.24]):
   with wave.open(io.BytesIO(e.wave531(key,i))) as f:
    b=np.frombuffer(f.readframes(f.getnframes()),'<i2')
   start=round((at-.45)*24000);a[start:start+len(b)]+=b
  with wave.open(str(audio),'wb') as f:
   f.setparams((1,2,24000,0,'NONE','NONE'));f.writeframes(a.astype('<i2').tobytes())
  for dest,src in [(screen,'color=red:size=360x416:rate=30:duration=17'),(phone,"color=blue:size=640x360:rate=30:duration=21")]:
   src+=",drawbox=color=white:t=fill:enable='between(t,"+("7,9" if dest==screen else "9.22,11.226")+")'"
   cmd=[engine.FF,'-v','error','-f','lavfi','-i',src]
   if dest==phone:cmd+=['-i',str(audio),'-c:a','aac','-b:a','96k']
   sp.run(cmd+['-c:v','libx264','-threads','2','-preset','ultrafast',str(dest)],check=True)
  pair=e.find531(phone,marks);print(pair)
  assert abs(pair['shift']-2.2)<.03 and abs(pair['speed']-1.003)<.002
  try:e.find531(phone,dict(code=[5]*5,points=marks['points']))
  except ValueError:pass
  else:raise AssertionError
  ids=None
  for quality,w,h in [('preview',360,640),('full',1080,1920)]:
   stats=dict(pairs531={str(screen):pair})
   out,n=engine.export([screen],root,seconds=10,ending=1,durations=[17],quality=quality,stats=stats,frame_plan=ids)
   assert n==300 and (not ids or ids==stats['ids'])
   ids=stats['ids']
   assert ids[0][0]>=90 and ids[0][-1]<450
   frame=sp.check_output([engine.FF,'-v','error','-i',str(out),'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'])
   img=np.frombuffer(frame,'u1').reshape(h,w,3)
   assert img[h*13//20-4,w//2,0]>220 and img[h*13//20+4,w//2,2]>220
   raw=sp.check_output([engine.FF,'-v','error','-i',str(out),'-vf','scale=18:32','-pix_fmt','gray','-f','rawvideo','-'])
   small=np.frombuffer(raw,'u1').reshape(-1,32,18)
   upper=small[:-30,10,9]>180;lower=small[:-30,27,9]>180
   # Last second is the screen alone on white, without the camera.
   assert np.all(small[-30:,30,9]>230) and np.all(small[-30:,10,9]<150)
   print(quality,w,h,n,'transition mismatch',np.count_nonzero(upper!=lower))
   assert len(small)==300 and upper.sum()>10 and np.count_nonzero(upper!=lower)<=2
if __name__=='__main__':test_split()
