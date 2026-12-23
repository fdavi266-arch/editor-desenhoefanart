import tempfile,subprocess as sp
from pathlib import Path
import engine as e
def probe(out):
 import json
 return json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(out)]))['streams']
def test():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp)
  f=root/'teste com acento é.mp4'
  sp.run([e.FF,'-v','error','-f','lavfi','-i','testsrc2=size=640x360:rate=30:duration=11','-f','lavfi','-i','sine=frequency=441:duration=4','-c:v','libx264','-threads','2','-preset','ultrafast',str(f)],check=True)
  plans=[list(range(0,315,2)),[],list(range(210)),list(range(30)),[9]]
  def partial(p,n):
   assert int(probe(p)[0]['nb_frames'])==n;seen.append(n)
  def step(plan):
   stats=dict(previewCache=root/'cache',partial=partial)
   calls=[]
   out,n=e.export([f]*len(plan),root,frame_plan=plan,audio=f,quality='preview',stats=stats,resolve=lambda src:calls.append(src) or src,identities=[('test',i) for i in range(len(plan))])
   v,a=probe(out)
   assert (v['width'],v['height'],v['r_frame_rate'])==(360,640,'30/1')
   assert n==sum(map(len,plan))==int(v['nb_frames'])
   assert abs(float(a['duration'])-n/30)<.04
   assert stats['segments']==list(map(len,plan))
   sp.run([e.FF,'-v','error','-xerror','-i',str(out),'-f','null','-'],check=True)
   return len(calls)
  seen=[];assert step(plans)==4 and seen
  assert step(plans)==0
  plans[2][-1]=301
  assert step(plans)==1
  def cancel(p,n):e.stop.set()
  try:
   e.export([f],root,frame_plan=[list(range(200))],quality='preview',stats={'partial':cancel})
   raise AssertionError('missing cancellation')
  except e.Cancelled:pass
  finally:e.stop.clear()
  print('OK segments, audio, live, cache, cancellation')
if __name__=='__main__':test()
