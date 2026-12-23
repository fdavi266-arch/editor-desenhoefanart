# Isolated fixture: no real Drive, user projects or videos.
import tempfile,hashlib,subprocess,time,copy
from pathlib import Path
from unittest.mock import patch
import editor as e

def test_cleanup():
 with tempfile.TemporaryDirectory() as d:
  root=Path(d).resolve()
  with patch.object(e,'archive_dir',return_value=root/'owned'),patch.object(e,'catalog',root/'projects.json'),patch.object(e.up,'STORE',root/'data'):
   e.up.load()
   e.projects.clear();e.newproject('Mestre Kame')
   p=e.projects[e.current]
   final=root/'finished.mp4'
   subprocess.run([e.engine.FF,'-v','error','-f','lavfi','-i','color=s=1080x1920:r=30:d=1','-threads','2','-c:v','libx264','-preset','ultrafast',str(final)],check=True)
   assert e.final525(final)[1]==1
   p.update(burnedPath=str(final),script='Mestre Kame',clips=[])
   f=root/'original.mp4';f.write_bytes(b'original')
   e.files.append(f);e.stamps[f]=e.stamp(f)
   folder=e.archive_dir();folder.mkdir()
   local=folder/('a'*16+'-'+f.name);local.write_bytes(f.read_bytes())
   key=hashlib.sha256(e.up.encode([str(f),e.stamps[f]])).hexdigest()[:16]
   tmp=folder/(key+'.partial');tmp.write_bytes(b'o')
   extra=folder/'outro.partial';extra.write_bytes(b'outra')
   r=dict(original=e.stamps[f],sha=hashlib.sha256(f.read_bytes()).hexdigest(),pc=str(local),stored=e.stamp(local),checked=True,id='abc',account='a')
   p['copies']={str(f):r};e.saveproject()
   obj=dict(id='abc',name=f.name,ownedByMe=True,shared=False,parents=['dir'],version='1',size=8,sha256Checksum=r['sha'],trashed=False)
   removed=[]
   class Fake:
    def __init__(self,client):pass
    def api(self,path):
     if path.startswith('about'):return dict(storageQuota={'usage':0})
     if path.startswith('files/dir?'):return dict(appProperties=dict(dfProject=e.current))
     assert path.startswith('files/abc?')
     return obj
    def call(self,method,path):
     assert method=='DELETE' and path=='/drive/v3/files/abc'
     removed.append(path);return 204,{},b''
   e.accounts.clear();e.accounts['a']=dict(client={},label='conta teste')
   with patch.object(e,'Drive',Fake):
    def run(op='review525',**kw):
     with e.lock:e.act(op,dict(pid=e.current,**kw))
     for _ in range(500):
      if not e.state['busy']:return
      time.sleep(.01)
     raise AssertionError('timeout')
    def review():
     run();assert 'review525' in e.state,e.state;return e.state['review525']
    first=review()
    assert len(first['rows'])==3 and not removed and local.exists()
    try:run('erase525',nonce=first['nonce'],items=[0],confirmed=False)
    except ValueError:pass
    else:raise AssertionError()
    assert not removed
    e.projects['other']=copy.deepcopy(p)
    assert not review()['rows']
    del e.projects['other']
    obj['shared']=True
    assert all(row['kind']!='Drive' for row in review()['rows'])
    obj['shared']=False
    first=review();obj['version']='2'
    run('erase525',nonce=first['nonce'],items=[0,1,2],confirmed=True)
    assert local.exists() and tmp.exists() and not removed
    first=review();final.rename(root/'moved.mp4')
    run('erase525',nonce=first['nonce'],items=[0],confirmed=True)
    assert not removed
    (root/'moved.mp4').rename(final)
    first=review()
    run('erase525',nonce=first['nonce'],items=[1],confirmed=True)
    assert not tmp.exists() and local.exists() and not removed and r['checked']
    first=review()
    assert len(first['rows'])==2
    run('erase525',nonce=first['nonce'],items=[0,1],confirmed=True)
    assert p['finished'] and p['script']=='Mestre Kame' and final.exists(),e.state
    assert not local.exists() and not tmp.exists() and extra.exists() and f.exists()
    assert len(removed)==1 and not r.get('checked') and 'pc' not in r
    assert not review()['rows']
    print('OK')
if __name__=='__main__':test_cleanup()
