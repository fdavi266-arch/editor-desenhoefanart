import tempfile,subprocess as sp,time,json
from pathlib import Path
from unittest.mock import patch
import editor as e

def test():
 with tempfile.TemporaryDirectory() as d:
  root=Path(d)
  src=root/'três cores.mp4'
  args=[]
  for c in ['red','lime','blue']:
   args+=['-f','lavfi','-i',f'color={c}:s=320x180:r=30:d=3']
  sp.run([e.engine.FF,'-v','error',*args,'-filter_complex','[0:v][1:v][2:v]concat=n=3:v=1:a=0','-c:v','libx264','-threads','2',str(src)],check=True)
  e.up.STORE=root/'app';e.up.load();e.catalog=root/'projects.json';e.newproject('Teste')
  e.files.append(src);e.stamps[src]=e.stamp(src);e.inspect(src)
  e.result=root/'preservar.mp4';e.saveproject()
  before=e.catalog.read_bytes()
  def run(remote=False):
   with e.lock:e.act('peek526',dict(pid=e.current,index=0,download=remote))
   deadline=time.monotonic()+12
   while e.state['busy'] and time.monotonic()<deadline:time.sleep(.02)
   assert not e.state['busy'] and e.state.get('peek526'),e.state
   return Path(e.scratch.name)/'amostras526'/e.state['peek526']
  dest=run()
  for i in range(3):
   f=dest/f'{i}.mp4'
   assert e.engine.samples526(f)==60
   rgb=sp.check_output([e.engine.FF,'-v','error','-i',str(f),'-frames:v','1','-vf','crop=12:12,scale=1:1','-pix_fmt','rgb24','-f','rawvideo','-'])
   assert rgb[i]>200 and sum(rgb)-rgb[i]<30
  with patch.object(e,'glimpses526',side_effect=AssertionError()):assert run()==dest
  assert e.result==root/'preservar.mp4' and e.catalog.read_bytes()==before
  e.cuts[src]=[0,0,500,500]
  assert run()!=dest
  with patch.object(e,'source',return_value=None),patch.object(e,'drive_ready',return_value=True),patch.object(e.MediaResolver,'obtain',return_value=src) as obtain:
   try:run()
   except ValueError:pass
   else:raise AssertionError()
   obtain.assert_not_called()
   e.cuts[src]=[100,100,600,600]
   run(True);obtain.assert_called_once()
  print('OK samples, three positions, duration, cache, crop, project, mocked Drive')
if __name__=='__main__':test()
