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
   assert prev and prev['review600']['samples']==20,e.state
   print(prev['review600'])
   assert prev['review600']['crops']==1
   e.audio=track;e.check600()
   assert 7.8<prev['review600']['voiceEnd']<8.2,e.state
   assert engine.samples526(e.result)==300
   e.work(dict(cfg['prefs'],quality='full'))
   assert p.get('final525'),e.state
   assert engine.samples526(e.result)==300
   e.newproject('Digital',digital=True)
   assert e.projects[e.current].get('fontSize')!=63
   cfg['prefs']=dict(e.defaults,ending=5)
   e.projects[e.current].update(fontSize=47,position539='middle')
   e.remember600(e.projects[e.current])
   for digital,size,ending in ((False,63,2),(True,47,5)):
    e.newproject('Next',digital=digital)
    q=e.projects[e.current]
    assert q['fontSize']==size and cfg['prefs']['ending']==ending and not q.get('script')
    assert not e.files and not e.audio
    if not digital:assert q['director']['speed']==120
   text=' '.join(['desenhando']*18)
   cues=e.balance600([[0,5,text]],58)
   assert len(cues)==2 and ' '.join(x[2] for x in cues)==text and cues[0][1]==cues[1][0]
   print('Review, local audio recovery, cuts, 1080p, captions and profiles OK')
if __name__=='__main__':run()
