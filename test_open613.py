from unittest.mock import patch
import numpy as np
import engine as e

def run():
 y,x=np.indices((160,160))
 ink=(x>23)&(x<137)&(y>16)&(y<144)&((x+y)%8==0)
 empty=np.zeros_like(ink)
 frames=np.full((6,160,160),236,dtype=np.uint8)
 frames[1:,70,70:76]=225
 assert e.contact612(frames,np.zeros_like(frames,bool)).sum()==6
 frames[2:]=236
 assert not e.contact612(frames,np.zeros_like(frames,bool)).any()
 rows=[np.arange(18001)]
 def plan(state,v=1):
  return e.plan601(['clip'],rows,{},'whole',state,None,v,None)
 for batch in (18,36,72):
  progress=[];state=dict(compare546={},seconds601=5.7,search613=progress.append)
  times=[]
  def probe(path,t,crop,digital):
   times.append(t)
   active=len(times)>batch//2
   return ink,ink*(.3 if active else 0),empty,1280,720,ink,ink&(x==65)&active
  with patch.object(e,'probe601',side_effect=probe):
   shots=plan(state)
   assert len(shots)>=2 and len(set(times))==len(times)==batch,(batch,shots,len(times))
   assert progress[-1]==batch
   assert plan(state)==shots and len(times)==batch
   assert not plan(state,2) # identical ink at every stage
   assert len(times)==72
  print('Search, reuse, rejection',batch)
 def stages(path,t,crop,digital):
  lines=ink&(x<65+int(t/6000)*34)
  return lines,empty,empty,1280,720,lines,empty
 with patch.object(e,'probe601',side_effect=stages):
  assert [box[1]//6000 for box in plan({},2)]==[0,1,2]
 with patch.object(e.worker,'idle',True,create=True),patch.object(e.worker,'allowed',lambda:True,create=True),patch.object(e,'probe601',return_value=None) as sample:
  assert not plan({}) and sample.call_count==9
 print('Three phases and bounded idle OK')
if __name__=='__main__':run()
