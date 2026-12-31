import numpy as np
import engine as e

def run():
 for digital in (True,False):
  base=np.full((160,160),200,'f')
  weights=[]
  for tone in (193,140,45):
   result=base.copy()
   result[54:56,42:74]=tone
   marks=e.stroke904(base,result,digital)
   weights.append(e.weight904(marks))
   assert base.min()==200 and result[54,42]==tone
  assert 1<weights[0]<weights[1]<weights[2],weights
  assert e.weight904(e.stroke904(base,base-20,digital))==1
  frames=np.full((15,192,320,3),200,'u1')
  frames[6:,54:56,42:74]=193
  assert e.change902(frames,digital)
  weak=e.change902(frames,digital)[0]
  frames[6:,54:56,42:74]=45
  assert e.change902(frames,digital)[0]>weak
 for direction in (1,-1):
  profile=[]
  for i in range(8):
   a=np.full((192,320,3),195,'u1')
   x=100+i
   a[77:85,x+18:x+134]=27
   a[61:110,x+62:x+98]=[205,133,92]
   a[79:82,x+110:x+116]=205
   for k in range(18):
    a[81-k//5:82+k//5,x+k]=45 if k<4 else [174,129,90]
   p=e.pencil903(a[:,::direction],calibration=profile)
   assert p and abs(p[0]-(x if direction==1 else 319-x))<5,p
  assert len(profile)>=3
 print('Long cone, lettering, grip, calibration, weak and strong strokes OK')
if __name__=='__main__':run()
