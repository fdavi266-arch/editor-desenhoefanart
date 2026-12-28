import tempfile,sys,types,json,subprocess as sp
from pathlib import Path
from unittest.mock import patch
import numpy as np
import engine

def run():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp);cfg={}
  def atomic(f,data):
   f.parent.mkdir(exist_ok=True,parents=True);f.write_bytes(data)
  up=types.SimpleNamespace(STORE=root,cfg=cfg,working=False,save=cfg.update,atomic=atomic,encode=lambda x:json.dumps(x).encode())
  with patch.dict(sys.modules,updates=up):
   import editor as e
   assert engine.gaps600([.1]*6+[0,0]+[.1]*4).sum()==2
   assert not engine.gaps600([0]*6+[.1]*6).any()
   assert not engine.stable600([[.1,.2,.5,.8],[.4,.2,.8,.9]])
   def ff(*args):sp.run([engine.FF,'-v','error','-filter_threads','1',*map(str,args)],check=True)
   f=root/'draw.mp4'
   ff('-f','lavfi','-i','color=white:s=720x540:d=14:r=30,drawbox=x=290:y=90:w=160:h=320:t=6:color=black,drawbox=x=310:y=140:w=80:h=30:t=7:color=black','-threads','2',f)
   track=root/'sound.wav'
   ff('-f','lavfi','-i','sine=duration=8',track)
   e.newproject('Drawing',dict(e.defaults,seconds=10,ending=2))
   p=e.projects[e.current]
   p.update(voice='Charon',director=dict(speed=120,feel='Sutil',gaps='Reduzidas'),fontSize=63)
   e.files.append(f);e.stamps[f]=e.stamp(f);e.meta[f]=dict(duration=14)
   e.saveproject()
   e.work(dict(cfg['prefs'],quality='preview'))
   prev=e.preview_info()
   assert prev,e.state
   e.audio=track
   p.update(mixTimeline=e.edit_signature(),cueKey=e.cap_key(p),mixTrack=str(track),cues=[[0,2,'Detalhe']],showCaps=True)
   ids=prev['ids']
   for seconds,variant in enumerate(('alt','third','auto'),1):
    prefs=dict(cfg['prefs'],opening545=variant)
    e.save601(dict(pid=e.current,intro601=dict(seconds=seconds)),prefs)
    assert e.preview_info()['pending601']
    assert p['cueKey']==e.cap_key(p) and p['mixTimeline']==e.edit_signature()
    e.work(dict(prefs,quality='preview'))
    prev=e.preview_info()
    assert prev and prev['ids']==ids and not prev.get('pending601'),e.state
    assert prev['clock534']['style601'][1]==seconds*30
    assert p['cueKey']==e.cap_key(p) and p['mixTimeline']==e.edit_signature()
   e.work(dict(prefs,quality='full'))
   assert p.get('final525') and engine.samples526(e.result)==300,e.state

if __name__=='__main__':run()
