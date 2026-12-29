import hashlib,sys,tempfile,types,json,subprocess as sp
from pathlib import Path
from unittest.mock import patch
import engine as eng

def run():
 with tempfile.TemporaryDirectory() as td:
  root=Path(td);cfg={}
  def atomic(p,data):p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(data)
  up=types.SimpleNamespace(STORE=root,cfg=cfg,working=False,save=cfg.update,atomic=atomic,encode=lambda x:json.dumps(x).encode())
  with patch.dict(sys.modules,updates=up),patch.object(Path,'home',return_value=root):
   import editor as e
   e.newproject('Kenshin',dict(e.defaults,seconds=10,ending=2));pid=e.current;p=e.projects[pid]
   f=root/'record.mp4'
   sp.run([eng.FF,'-v','error','-filter_threads','1','-f','lavfi','-i','color=white:s=1280x720:r=30:d=16,drawbox=x=480:y=100:w=305:h=532:t=7:color=black,drawbox=x=530:y=140:w=150:h=100:t=9:color=black','-threads','2',f],check=True)
   sig=e.stamp(f);data=f.read_bytes();sha=hashlib.sha256(data).hexdigest()
   e.files.append(f);e.stamps[f]=sig;e.meta[f]=dict(duration=16)
   rec=dict(original=sig,sha=sha,id='test',account='A',checked=True)
   p.update(copies={str(f):rec});e.accounts['A']={}
   e.saveproject()
   with patch.object(e.shutil,'disk_usage',return_value=types.SimpleNamespace(free=20*1024**3)):
    assert e.make_proxy611(pid,f,f,sig,16,lambda:True)
    proxy=e.proxy611(f);assert eng.samples526(proxy)==480
    f.unlink()
    e.activate(pid)
    assert e.proxy611(f)==proxy and not e.source(f) and e.meta[f]['duration']==16
    opts=dict(cfg['prefs'])
    class Drive:
     downloads=0
     def meta(self,key):return dict(size=len(data),sha256Checksum=sha)
     def download(self,id,tmp,size,name,temporary):
      self.downloads+=1;tmp.write_bytes(data)
    drive=Drive()
    with patch.object(e,'refresh_drives',return_value={'A':drive}):
     with patch.object(eng,'scan_cached',side_effect=AssertionError('Full scan during comparison')):
      e.compare546({f:None},dict(opts),e.timeline(True),'a'*32,0)
      assert e.state.get('compare546') and drive.downloads==0,e.state
     e.work(dict(opts,quality='preview'))
     assert e.preview_info() and not drive.downloads,e.state
     ids=e.preview_info()['ids']
     with patch.object(eng,'scan_cached',side_effect=AssertionError('Repeated score calculation')):
      e.work(dict(opts,quality='full'))
     assert p.get('final525') and eng.samples526(e.result)==300,e.state
     assert e.preview_info()['ids']==ids and drive.downloads==1
     original=e.durable(f)
     assert original.read_bytes()==data and original!=proxy
     e.activate(pid)
     assert e.MediaResolver({f:None},root)(f)==original and drive.downloads==1
     rows,kept=e.candidates525(Path(p['final525']),{},'pc')
     assert proxy in [Path(x['path']) for x in rows] and original in [Path(x['path']) for x in rows],(rows,kept)
     proxy.write_bytes(b'changed')
     assert e.proxy611(f) is None and not e.extra549(proxy,None,e.stamp(proxy),'Cache')
     print('Drive only: zero downloads for compare and preview, one verified original for export, reused on reopen. Cleanup OK')
if __name__=='__main__':run()
