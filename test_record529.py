import tempfile,sys,types,time,subprocess,json
from pathlib import Path
from unittest.mock import patch
def test529():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp)
  import engine
  with patch.dict(sys.modules,updates=types.SimpleNamespace(STORE=root,cfg={})):
   import editor as e
   area=(4,2,714,602)
   enc=[e.encoder528(),e.cpu528()]
   def select(rates):
    with patch.object(e,'probe529',side_effect=rates):
     return e.choose529(area,None,['DXGI','GDI'],enc)
   assert select([4,29])[0][1]==enc[1]
   assert select([0,0,29,30])[0][:2]==('GDI',enc[0])
   assert not select([4,12,6,20])
   assert e.fps529(176,43.63)<4.1
   args=e.capture_args528(area,enc[0],None,'mic','DXGI')
   assert 'ddagrab=' in ' '.join(args) and args.count('-thread_queue_size')==2
   orig=e.capture_args528
   def synthetic(rect,codec,dest,mic,backend):
    args=orig(rect,codec,dest,mic,backend)
    args[5:args.index('desktop')+1]=['-re','-f','lavfi','-i',f'testsrc2=size=714x602:rate={rate}']
    return args
   with patch.object(e,'capture_args528',synthetic):
    for rate in (4,30):
     measured=e.probe529(area,enc[1],None,'GDI')
     print(rate,measured)
     assert abs(rate-measured)<2
    dest=root/'real.mp4'
    import threading
    timer=threading.Timer(4,e.screen528.set);timer.start()
    try:assert not e.run528(area,enc[1],dest,None)
    finally:timer.cancel();e.screen528.clear()
    frames=int(subprocess.check_output(['ffprobe','-v','error','-count_packets','-select_streams','v','-show_entries','stream=nb_read_packets','-of','csv=p=0',dest]))
    print(frames,e.state['frames529'])
    assert frames==e.state['frames529'] and frames>90
if __name__=='__main__':test529()
