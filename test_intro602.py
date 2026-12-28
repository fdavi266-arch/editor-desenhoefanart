import numpy as np
from unittest.mock import patch
import engine as e

def run():
 y,x=np.indices((160,160))
 ink=(x>23)&(x<137)&(y>16)&(y<144)&((x+y)%8==0)
 empty=np.zeros_like(ink)
 def probe(path,at,crop,digital):
  motion=ink*(.4 if 900<at<1100 else .01)
  return ink,motion,empty,1280,720,ink,empty
 def plan(v):
  return e.plan601(['drawing'],[np.arange(1770)],{},'whole',stats,None,v,None)
 for digital in (False,True):
  stats={'compare546':{},'pairs531':{'drawing':{}} if digital else {}}
  with patch.object(e,'probe601',side_effect=probe) as p:
   plans=[plan(i) for i in range(3)]
   assert p.call_count==9
   assert all(plans) and 900<plans[1][0][1]<1100
   assert len(plans[2])>=2 and plans[2]==sorted(plans[2])
   shots=sum(plans,[])
   assert len({shot[1] for shot in shots})==len(shots)
   for _,_,l,t,w,h in shots:
    assert w*1280/(h*720)<.8
    assert ink[t:t+h,l:l+w].sum()<ink.sum()*.46
 stats={}
 with patch.object(e,'probe601',return_value=(ink,empty,empty,160,100,ink,empty)):
  assert not plan(0)
 with patch.object(e,'probe601',return_value=(ink,empty,empty,1280,720,empty,empty)):
  assert not plan(1)

if __name__=='__main__':run()
