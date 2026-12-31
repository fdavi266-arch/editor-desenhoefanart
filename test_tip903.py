import numpy as np
import engine as e

def run():
 for color in ([28,46,119],[40,42,44],[148,43,35]):
  frames=np.full((30,192,320,3),218,'u1')
  for i,a in enumerate(frames):
   x=145
   a[96-2*i:96,145:147]=105
   a[73:128,x+16:x+64]=[180,112,80]
   a[93:100,x+10:x+105]=color
   a[93:100,x+100:x+110]=23
   for j in range(10):
    a[96-j//3:97+j//3,x+j]=35 if j<4 else [175,147,103]
   frames[i]=np.roll(a,2*i,axis=0)
  for mirror in (True,False):
   p=e.track903(frames[:,:,::-1] if mirror else frames,False)
   good=[v for i,v in enumerate(p) if v and np.hypot(v[0]-((174) if mirror else (145)),v[1]-96-2*i)<6]
   assert len(good)>=24
   assert sum(v[2]==2 for v in good)>=12
   assert not any(e.track903(np.repeat(frames[:1],8,axis=0),False))
  for i,a in enumerate(frames):a[96:96+2*i,145:147]=218
  assert not any(v and v[2]==2 for v in e.track903(frames,False))
 digital=np.full_like(frames,245)
 cursor=digital.copy()
 for i,a in enumerate(digital):
  x=39+3*i
  a[74:76,39:x]=[35,77,205]
  cursor[i,73:78,x:x+4]=15
 assert not any(e.track903(cursor,True))
 path=e.track903(digital,True)
 assert sum(bool(p and p[2]==2 and abs(p[0]-39-3*i)<5) for i,p in enumerate(path))>=23
 print('Digital strokes and cursor-only rejection OK')
if __name__=='__main__':run()
