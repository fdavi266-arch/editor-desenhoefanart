import json,sys,tempfile,types,subprocess
from pathlib import Path
from unittest.mock import patch

def test_auto_cleanup():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp);cfg={}
  up=types.SimpleNamespace(STORE=root,cfg=cfg,working=False,save=cfg.update,atomic=lambda p,b:p.write_bytes(b),encode=lambda x:json.dumps(x).encode())
  with patch.dict(sys.modules,updates=up),patch.object(Path,'home',return_value=root):
   import editor as e
   e.newproject('Teste');p=e.projects[e.current]
   old,final,other=[root/f'Desenho_20261228_14000{i}.mp4' for i in range(3)]
   old.write_bytes(b'old');other.write_bytes(b'unrelated')
   subprocess.run([e.engine.FF,'-loglevel','error','-f','lavfi','-i','color=black:s=1080x1920:r=30','-t','1','-threads','2',str(final)],check=True)
   e.remember_export606(p,old);e.remember_export606(p,final)
   moved=root/'Downloads'/final.name
   moved.parent.mkdir();final.rename(moved)
   assert e.find_final606(p)==moved
   e.projects['other']=dict(clips=[dict(path=str(old))])
   assert not e.candidates525(moved,{})[0]
   del e.projects['other']
   e.cleanjob525('review525',{},[])
   plan=e.cleanup525
   assert [r['name'] for r in plan['rows']]==[old.name],e.state
   moved.rename(other.parent/'hidden.mp4')
   e.cleanjob525('erase525',plan,plan['rows'])
   assert old.exists()
   with patch.object(e,'pick') as pick:
    e.cleanjob525('review525',{},[])
    pick.assert_not_called()
    assert 'Escolher MP4' in e.state['msg']
   (root/'hidden.mp4').rename(moved)
   e.cleanjob525('erase525',plan,plan['rows'])
   assert moved.exists() and other.exists() and not old.exists(),e.state
   print('Moved, missing, shared and unrelated files OK')

if __name__=='__main__':test_auto_cleanup()
