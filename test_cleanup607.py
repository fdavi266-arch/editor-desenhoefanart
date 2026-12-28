import json,sys,tempfile,types
from pathlib import Path
from unittest.mock import patch

def test_purge():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp);cfg={}
  up=types.SimpleNamespace(STORE=root,cfg=cfg,working=False,save=cfg.update,atomic=lambda p,b:p.write_bytes(b),encode=lambda x:json.dumps(x).encode())
  with patch.dict(sys.modules,updates=up),patch.object(Path,'home',return_value=root):
   import editor as e
   e.newproject('Teste',digital=True);pid=e.current;p=e.projects[pid]
   clip=root/'camera.mp4';clip.write_bytes(b'123')
   e.files.append(clip);e.stamps[clip]=e.stamp(clip)
   rec=dict(id='file',original=e.stamps[clip],sha='hash',account='a',checked=True)
   p.update(copies={str(clip):rec},final525=str(root/'missing.mp4'))
   e.saveproject()
   deleted=[]
   class MockDrive:
    def __init__(self,client):pass
    def api(self,url):
     if url.startswith('about'):return dict(storageQuota=dict(usage='7'))
     if url.startswith('files/folder'):return dict(appProperties=dict(dfProject=pid))
     return dict(id='file',name='camera.mp4',ownedByMe=True,shared=False,parents=['folder'],size=3,sha256Checksum='hash')
    def call(self,method,url):
     deleted.append((method,url))
     return 204,None,None
   def review(scope):
    e.cleanjob525('review525',dict(scope=scope,purge=True),[])
    return e.cleanup525
   def erase(plan):
    e.cleanjob525('erase525',plan,plan['rows'])
   with patch.object(e,'Drive',MockDrive),patch.object(e,'pick') as picker:
    assert review('both')['rows'] and not deleted
    e.accounts['a']=dict(label='teste',client='mock')
    assert [x['kind'] for x in review('pc')['rows']]==['Vídeo original']
    plan=review('drive')
    assert [x['kind'] for x in plan['rows']]==['Drive']
    erase(plan)
    assert deleted==[('DELETE','/drive/v3/files/file')] and clip.exists() and pid in e.projects,e.state
    assert e.accounts['a']['used']==7
    final=root/'Desenho_20261228_140000.mp4';final.write_bytes(b'final')
    e.remember_export606(p,final)
    plan=review('both')
    assert {x['kind'] for x in plan['rows']}=={'Vídeo original','Exportação final'},e.state
    final.write_bytes(b'changed')
    erase(plan)
    assert final.exists() and clip.exists()
    final.unlink()
    erase(review('both'))
    assert not clip.exists() and pid not in e.projects and e.current!=pid,e.state
    picker.assert_not_called()
    print('Purge, simulated Drive, quota, scope, changed and missing MP4 OK')

if __name__=='__main__':test_purge()
