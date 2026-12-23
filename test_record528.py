import tempfile,sys,types,json,subprocess as sp
from pathlib import Path
from unittest.mock import patch
def test_capture():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp)
  import engine
  up=types.SimpleNamespace(STORE=root,cfg={},atomic=lambda f,b:(f.parent.mkdir(exist_ok=True),f.write_bytes(b)),encode=lambda d:json.dumps(d).encode())
  with patch.dict(sys.modules,updates=up):
   import editor as e
   assert e.parse528('') is None
   assert e.parse528('15,20,641,361')==(15,20,640,360)
   for bad in ['-1,0,128,128','0,0,4,3','0,0,600,440;echo']:
    try:e.parse528(bad)
    except ValueError:continue
    raise AssertionError(bad)
   e.current='abc';e.projects['abc']=dict(clips=[],name='teste')
   e.act('digital528',dict(enabled=True))
   assert json.loads(e.catalog.read_bytes())['items']['abc']['digital528']
   def fake(rect,codec,dest,mic,backend):
    args=e.capture_args528(rect,codec,dest,mic)
    i=args.index('desktop')
    args[5:i+1]=['-f','lavfi','-i','testsrc2=size=640x360:rate=30:duration=12']
    if mic:
     j=args.index('dshow')
     args[j:j+3]=['lavfi','-i','sine=frequency=440:duration=12']
    sp.run(args,check=True)
    e.state.update(frames529=360,source529=backend)
    return ''
   with patch.object(e,'probe529',return_value=30),patch.object(e,'region528',return_value=(0,0,640,360)),patch.object(e,'encoder528',e.cpu528),patch.object(e,'capture_dir528',return_value=root),patch.object(e,'mic528',return_value='Microfone'),patch.object(e,'run528',fake),patch.object(e.screen528,'wait',return_value=False):
    for mic in [False,True]:
     e.record528(mic)
     print(e.state['msg'])
     assert '30.0 FPS' in e.state['msg']
     f=e.files[-1]
     assert 11.9<e.meta[f]['duration']<12.2
     assert len(json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',f]))['streams'])==1+int(mic)
    assert len(e.files)==2
    for quality,width in [('preview',360),('full',1080)]:
     out,n=engine.export([f],root,seconds=10,ending=1,durations=[12],stats={},quality=quality)
     assert n==300 and json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',out]))['streams'][0]['width']==width
     print(quality,width,n)
if __name__=='__main__':test_capture()
