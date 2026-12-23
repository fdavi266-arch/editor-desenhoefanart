from pathlib import Path
from unittest.mock import patch
import engine as e
def test_devices():
 p=Path(__file__)
 with patch.object(e,'sample',side_effect=[(None,'incompatível'),(['a']*12,''),(['a']*12,'')]) as probe:
  stats={}
  assert e.choose_device(p,stats)=='D3D11VA'
  assert e.choose_device(p,stats)=='D3D11VA' and probe.call_count==3
 with patch.object(e,'sample',side_effect=[(['b']*12,''),(['a']*12,''),(['b']*12,'')]):
  assert not e.choose_device(p,{})
 with patch.object(e,'free_mb',side_effect=[300,800,1200,3000]),patch.object(e.os,'cpu_count',return_value=12):
  assert [e.decode_threads() for i in range(4)]==[2,3,4,6]
if __name__=='__main__':test_devices()

def test_sample_args():
 with patch.object(e.sp,'run',return_value=e.sp.CompletedProcess([],0,b'0,abc\n'*12,b'')) as run:
  for device in ('Quick Sync','D3D11VA'):
   assert e.sample(Path('test.mp4'),device)[0]
   assert all(isinstance(x,str) for x in run.call_args.args[0])
if __name__=='__main__':test_sample_args()
