import json,sys,tempfile,types,subprocess
from pathlib import Path
from unittest.mock import patch

def test_cleanup():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp);cfg={}
  up=types.SimpleNamespace(STORE=root,cfg=cfg,working=False,save=cfg.update,atomic=lambda p,b:p.write_bytes(b),encode=lambda x:json.dumps(x).encode())
  with patch.dict(sys.modules,updates=up),patch.object(Path,'home',return_value=root):
   import editor as e
   e.newproject('Mesa');p=e.projects[e.current]
   base=e.capture_dir528();base.mkdir(parents=True)
   screen=base/'Tela_20261227_140000_abcdef.mp4'
   phone=root/'Tela_20261227_140010_000000.mp4'
   preview=base/'Desenho_Previa_20261227_141000_123456.mp4'
   final=base/'Desenho_20261227_141500.mp4'
   subprocess.run([e.engine.FF,'-loglevel','error','-f','lavfi','-i','color=black:s=1080x1920:r=30','-t','1','-threads','2',str(final)],check=True)
   for f in [screen,phone,preview]:f.write_bytes(b'test')
   for f in [screen,phone]:e.files.append(f);e.stamps[f]=e.stamp(f)
   p.update(preview=dict(path=str(preview),stamp=e.stamp(preview)),final525=str(final))
   e.saveproject()
   e.projects['other']=dict(clips=[dict(path=str(screen))])
   assert [i['kind'] for i in e.candidates525(final,{})[0]]==['Prévia']
   del e.projects['other']
   assert not e.local542(preview,preview,e.stamp(preview),'Prévia')
   e.cleanjob525('review525',{},[])
   plan=e.cleanup525
   assert [r['kind'] for r in plan['rows']]==['Captura original','Prévia'],e.state
   preview.write_bytes(b'changed')
   e.cleanjob525('erase525',plan,plan['rows'])
   assert all(f.exists() for f in [preview,phone,screen,final])
   e.cleanjob525('erase525',plan,plan['rows'][:1])
   assert not screen.exists() and final.exists() and preview.exists() and phone.exists(),e.state
   assert p['finished'] and e.appicon(True)!=e.appicon(False)
   print('Cleanup protection and selective erase OK')
if __name__=='__main__':test_cleanup()
