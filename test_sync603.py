import json,sys,tempfile,types
from pathlib import Path
from unittest.mock import patch
import subprocess as sp
import engine

def run():
 with tempfile.TemporaryDirectory() as d:
  root=Path(d);cfg={}
  def atomic(f,b):
   f.parent.mkdir(exist_ok=True,parents=True);f.write_bytes(b)
  up=types.SimpleNamespace(STORE=root,cfg=cfg,save=cfg.update,working=False,atomic=atomic,encode=lambda x:json.dumps(x).encode())
  with patch.dict(sys.modules,updates=up):
   import editor as e
   cues=[[0,4,'O próprio irmão.'],[4.4,5,'O personagem que'],[5,7,'eu tô desenhando hoje é o Killua.']]
   assert e.transition603(cues)==4.4
   assert e.transition603([[6,9,'Hoje estou desenhando...']])==6
   assert e.transition603([[1,3,'O irmão. Hoje vou desenhar o Killua']])>1
   assert e.transition603([[13,15,'Hoje vou desenhar']]) is None
   assert e.intro601(dict(seconds=5.47,mode='manual'))['seconds']==164/30
   f=root/'draw.mp4';track=root/'voice.wav'
   def ff(*args):sp.run([engine.FF,'-v','error','-filter_threads','1',*map(str,args)],check=True)
   ff('-f','lavfi','-i','color=white:s=720x720:r=30:d=25,drawbox=x=120:y=112:w=300:h=210:t=7:color=black,drawbox=x=350:y=440:w=220:h=180:t=12:color=black','-threads','2',f)
   ff('-f','lavfi','-i','sine=duration=8',track)
   e.newproject('Teste',dict(e.defaults,seconds=10,ending=2))
   p=e.projects[e.current];e.files.append(f);e.stamps[f]=e.stamp(f);e.meta[f]=dict(duration=25)
   e.saveproject();e.audio=track
   prefs=dict(cfg['prefs'],opening545='auto')
   e.save601(dict(pid=e.current,intro601=dict(mode='sync')),prefs)
   assert e.resolved603(p)['fallback']
   for digital in (False,True):
    pair={str(f):dict(path=str(f),stamp=e.stamp(f),begin=0,end=24,speed=1,shift=0)} if digital else {}
    with patch.object(e,'pairs531',return_value=pair):
     p.update(cueKey=e.cap_key(p),cues=cues,showCaps=True)
     head=e.resolved603(p)
     assert head['seconds']==4.4
     key=('d' if digital else 'c')*32
     e.compare546({f:f},dict(prefs),e.timeline(True),key,0,head)
     assert e.state.get('compare546')==key,e.state
     assert engine.samples526(e.session549()/'compare546'/key/'0.mp4')==132
     assert set(e.state['skipped612'])=={'1','2'}
     e.work(dict(prefs,quality='preview'))
     prev=e.preview_info()
     assert prev and prev['frames603']==132 and prev['seconds']==10,e.state
     assert not e.ai_panel()['pending601']
     assert len(prev['clock534']['plan601'])>=2
     e.work(dict(prefs,quality='full'))
     assert e.state.get("progress")==100 and p.get('final525') and engine.samples526(e.result)==300,e.state
     p['cues']=[[5,7,'Hoje estou desenhando']]
     assert e.ai_panel()['pending601']
if __name__=='__main__':run()
