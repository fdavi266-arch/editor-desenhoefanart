import tempfile,subprocess as sp,types,sys,json
from unittest.mock import patch
from pathlib import Path
import engine as e

def run(photo=None,voice=None):
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp);cfg={}
  up=types.SimpleNamespace(STORE=root,cfg=cfg,working=False,save=cfg.update,atomic=lambda f,data:None,encode=lambda x:json.dumps(x).encode())
  with patch.dict(sys.modules,updates=up):
   import editor as ed
   f=root/'clip.mp4'
   sp.run([e.FF,'-v','error','-f','lavfi','-i','testsrc2=size=640x360:rate=30:duration=12','-threads','1',f],check=True)
   if not photo:
    photo=root/'art.png'
    sp.run([e.FF,'-v','error','-f','lavfi','-i','testsrc2=size=1600x1200,format=gray','-frames:v','1','-threads','1',photo],check=True)
   for bad in ['1 1 2 3','25 3 2 1','1 2','1 2 3 4 5','Use 1 2 3 4']:
    try:ed.numbers900(dict(output_text=bad))
    except ValueError:pass
    else:raise AssertionError(bad)
   for digital in (False,True):
    ed.newproject('Test',dict(ed.defaults,fit='whole'),digital)
    p=ed.projects[ed.current]
    p.update(art534=str(photo),intro601=dict(mode='manual',seconds=5.98),script='Um detalhe que mudou tudo.')
    ed.audio=Path(voice) if voice else None
    ed.files.append(f);ed.stamps[f]=ed.stamp(f);ed.meta[f]=dict(duration=12)
    ed.saveproject()
    def mock(path,body):
     assert path=='interactions' and body['store']==False and body['input'][1]['mime_type']=='image/jpeg'
     return dict(steps=[dict(type='model_output',content=[dict(type='text',text='09 22 13 04')])])
    with patch.object(ed,'google_call',side_effect=mock) as call:
     for _ in range(2):
      ed.run900(ed.current,ed.signature900(p),True,False)
      print(ed.state['msg'],flush=True)
      assert p.get('impact900',{}).get('ids')==[9,22,13,4]
     assert call.call_count==1
    info=json.loads(json.dumps(p['impact900']))
    assert info['count']==120 and info['ends']==[42,109,138,179]
    pair={str(f):dict(path=f,speed=1,shift=0,begin=0,end=11)} if digital else {}
    for quality in ('preview','full'):
     st=dict(auto600=True,pairs531=pair,art534=str(photo),original701=str(photo),digital600=digital,impact900=info,seconds601=179/30)
     if quality=='preview':st['compare546']={}
     out,n=e.export([f],root,quality=quality,stats=st,opening545='impact900',frame_plan=[list(range(300))],seconds=10,ending=1)
     assert e.samples526(out)==n==(179 if quality=='preview' else 300)
     print(digital,quality,n,flush=True)
    with patch.object(ed,'google_call',side_effect=AssertionError('unexpected request')):
     ed.run900(ed.current,ed.signature900(p),False,True)
     assert p['impact900']['source']=='Local'
if __name__=='__main__':run(*sys.argv[1:])
