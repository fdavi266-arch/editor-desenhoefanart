import tempfile,subprocess as sp,types,sys,json
from unittest.mock import patch
from pathlib import Path
import engine as e

def run():
 with tempfile.TemporaryDirectory() as td:
  root=Path(td)
  cfg={}
  up=types.SimpleNamespace(STORE=root,cfg=cfg,working=False,save=cfg.update,atomic=lambda f,data:None,encode=lambda x:json.dumps(x).encode())
  with patch.dict(sys.modules,updates=up):
   import editor as ed
   ed.newproject('Teste',dict(ed.defaults,seconds=10,ending=1,fit='center'))
   for i in range(2):
    f=root/('%s.mp4'%i)
    sp.run([e.FF,'-v','error','-f','lavfi','-i','testsrc2=size=480x360:rate=30:duration=9','-threads','1',f],check=True)
    ed.files.append(f);ed.stamps[f]=ed.stamp(f);ed.meta[f]=dict(duration=9)
   ed.saveproject()
   key=ed.key702()
   assert ed.image702(1,30,key,True).startswith(b'\xff\xd8')
   assert ed.image702(0,45,key,False).startswith(b'\xff\xd8')
   def save(style,rows):ed.act('manual702',dict(pid=ed.current,key=key,style=style,rows=rows))
   save('alt',[[1,36,.34,.55,.5,.78,0]])
   stages=[[0,12,.4,.5,.45,.8,-4],[0,105,.45,.55,.5,.81,2],[1,127,.45,.6,.47,.76,0]]
   save('third',stages)
   try:save('third',stages[::-1]);raise AssertionError()
   except ValueError:pass
   ed.activate(ed.current)
   manual=ed.settings702()
   assert len(manual)==2
   movies=list(ed.files)
   for style in ('alt','third'):
    for digital in (False,True):
     pairs={str(f):dict(path=str(f),speed=1,shift=0,begin=0,end=9) for f in movies} if digital else {}
     expected=None
     for quality in ('preview','full'):
      path=root/(style+str(digital)+quality);path.mkdir()
      st=dict(auto600=True,manual702=manual,seconds601=5.7,pairs531=pairs)
      if quality=='preview':st['compare546']={}
      with patch.object(e,'plan601',side_effect=AssertionError('manual ignored')):
       out,n=e.export(movies,path,quality=quality,stats=st,frame_plan=[list(range(150))]*2,seconds=10,ending=1,opening545=style,fit='center')
      clock=st['clock534']
      assert [v[:2] for v in clock['plan601']]==[v[:2] for v in manual[style]]
      assert n==e.samples526(out)==(171 if quality=='preview' else 300)
      if expected:assert expected==clock['layout609']
      expected=clock['layout609']
      print(style,digital,quality,'ok',flush=True)
   save('alt',[])
   assert list(ed.settings702())==['third']
   ed.files.reverse();assert not ed.settings702()
if __name__=='__main__':run()
