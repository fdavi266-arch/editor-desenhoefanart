from pathlib import Path
import tempfile,sys,types,json
from unittest.mock import patch
import engine
def test_latency():
 np=engine.np
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp)
  up=types.SimpleNamespace(STORE=root,cfg={},encode=lambda v:json.dumps(v).encode(),atomic=lambda p,b:p.write_bytes(b))
  with patch.dict(sys.modules,updates=up):
   import editor as e
   rng=np.random.default_rng(11)
   a=np.repeat(rng.uniform(0,1,255)**3*2500,4)
   for frames in [13,0,-8]:
    b=np.roll(a,-frames)+rng.uniform(0,120,len(a))
    assert abs(e.estimate532(e.votes532(a,b))-frames*1000/30)<1
   assert e.estimate532(e.votes532(a,np.zeros_like(a))) is None
   assert e.estimate532(e.votes532(a,rng.permutation(a))) is None
   assert e.estimate532([(0,10,.8),(190,9,.9),(500,-10,.65),(910,-11,.7)]) is None
   f=root/'capture.mp4';cam=root/'phone.mp4'
   f.write_bytes(b'screen');cam.write_bytes(b'phone')
   e.current='d';item={'stamp':e.stamp(f),'output532':'box'}
   e.projects['d']=dict(signals531={str(f):item},clips=[])
   e.files.append(f);e.stamps[f]=e.stamp(f)
   def pair(*args):return dict(path=str(cam),stamp=e.stamp(cam),delay=0)
   with patch.object(e,'find531',side_effect=pair),patch.object(e,'measure532',return_value=433) as measure:
    e.pairjob531(f,cam)
    assert e.panel531(f)['delay']==433 and e.profile532('box')==433
    assert e.profile532('other') is None
    item.pop('pair');e.pairjob531(f,cam)
    assert measure.call_count==1 and e.panel531(f)['delay']==433
    e.pairaction531('delay531',dict(index=0,delay=410))
    assert e.profile532('box')==433 and e.panel531(f)['delay']==410
    measure.return_value=None;e.pairjob531(f,cam,True)
    assert e.panel531(f)['delay']==410
    measure.return_value=427;e.pairjob531(f,cam,True)
    assert e.profile532('box')==427 and e.panel531(f)['delay']==427
    engine.stop.set();e.pairjob531(f,cam,True);engine.stop.clear()
    assert e.panel531(f)['delay']==427
   print('OK latency sign, confidence, device reuse, manual adjustment, recalibration and cancellation')
if __name__=='__main__':test_latency()
