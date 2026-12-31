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
   sp.run([e.FF,'-v','error','-f','lavfi','-i','color=white:size=640x360:rate=30:duration=12,drawbox=x=100:y=100:w=110:h=6:c=black:t=fill:enable=gte(t\\,1.5),drawbox=x=150:y=180:w=150:h=8:c=black:t=fill:enable=gte(t\\,4.4),drawbox=x=200:y=210:w=100:h=6:c=black:t=fill:enable=gte(t\\,8.8)','-threads','1',f],check=True)
   if not photo:
    photo=root/'art.png'
    sp.run([e.FF,'-v','error','-f','lavfi','-i','testsrc2=size=1600x1200,format=gray','-frames:v','1','-threads','1',photo],check=True)
   assert e.change902(e.np.zeros((15,192,320,3),'u1'),False) is None
   for raw in ['[]','[{"id":0}]','[{"id":1,"elemento":"x","evidencia":"y"},{"id":1}]']:
    try:ed.labels902(dict(output_text=raw),2)
    except (ValueError,KeyError):pass
    else:raise AssertionError(raw)
   for digital in (False,True):
    ed.newproject('Test',dict(ed.defaults,fit='whole'),digital)
    p=ed.projects[ed.current]
    p.update(art534=str(photo),impact900={'ids':[2,5,11,24]})
    ed.files.append(f);ed.stamps[f]=ed.stamp(f);ed.meta[f]=dict(duration=12)
    ed.saveproject()
    def mock(path,body):
     assert path=='interactions' and not body['store'] and body['input'][1]['mime_type']=='image/jpeg'
     return dict(steps=[dict(type='model_output',content=[dict(type='text',text='[{"id":1,"elemento":"linha","evidencia":"nova linha"}]')])])
    with patch.object(ed,'google_call',side_effect=mock) as call,patch.object(ed,'proxy611',return_value=f):
     key=ed.key902(p)
     for online in (False,True,True):
      ed.run902(ed.current,key,online)
      print(digital,ed.state['msg'],flush=True)
      assert ed.state['progress']==100 and call.call_count==int(online)
      v=ed.visual902
      assert v['pid']==ed.current and len(v['rows'])>=2
      assert v['rows'][0]['label']==('Linha' if online else 'A conferir')
      if online:assert v['rows'][1]['label']=='Incerto'
      assert p['impact900']['ids']==[2,5,11,24]
      for i in range(len(v['rows'])):
       file=ed.session549()/f"visual-{v['tag']}-{i}.mp4"
       assert e.samples526(file)==90 and file.with_suffix('.jpg').read_bytes().startswith(b'\xff\xd8')
     ed.cuts[f]=[0,0,500,500]
     assert key!=ed.key902(p)
     ed.cuts.clear()
if __name__=='__main__':run(*sys.argv[1:])
