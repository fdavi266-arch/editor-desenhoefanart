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
   assert [i['kind'] for i in e.candidates525(final,{})[0]]==['Prévia','Vídeo original']
   del e.projects['other']
   assert not e.local542(preview,preview,e.stamp(preview),'Prévia')
   e.cleanjob525('review525',{},[])
   plan=e.cleanup525
   assert [r['kind'] for r in plan['rows']]==['Captura original','Prévia','Vídeo original'],e.state
   preview.write_bytes(b'changed')
   e.cleanjob525('erase525',plan,plan['rows'])
   assert all(f.exists() for f in [preview,phone,screen,final])
   e.cleanjob525('erase525',plan,plan['rows'][:1])
   assert not screen.exists() and final.exists() and preview.exists() and phone.exists(),e.state
   assert not p['finished'] and e.appicon(True)!=e.appicon(False)
   folder=root/'narracoes';folder.mkdir()
   pending=e.pending549(e.current);pending.write_bytes(b'pending')
   old=folder/'Voz_0000000000000000.wav';old.write_bytes(b'old')
   p.update(mixTrack=str(old));e.saveproject()
   raw,track,mix=[folder/('Voz_abcdef0123456789'+ext) for ext in ('.original.wav','.wav','.mp4')]
   for path in (raw,track,mix):path.write_bytes(b'voice')
   e.audio=track;e.result=mix
   p.update(mixTrack=str(track),mix=str(mix),originalSpeech=str(raw))
   e.saveproject()
   e.projects['other']=dict(audio=str(old))
   e.cleanjob525('review525',{},[])
   plan=e.cleanup525
   selection=[i for i in plan['rows'] if i['kind']=='Narração']
   assert {Path(i['path']) for i in selection}=={pending,raw,track,mix}
   raw.write_bytes(b'modified')
   e.cleanjob525('erase525',plan,selection)
   assert all(i.exists() for i in (pending,raw,track,mix))
   e.cleanjob525('erase525',plan,[i for i in selection if i['path']!=str(raw)])
   assert all(i.exists() for i in (final,phone,old,raw))
   assert not any(i.exists() for i in (pending,track,mix)),e.state
   assert e.audio is None and e.result is None
   graphic=root/'drawing.png';sound=root/'audio.wav';cache=e.session549()/'live-abc.mp4'
   opened=e.session549()/'abertura-1.mp4'
   block=e.session549()/'parts526'/'cache_120.mp4'
   block.parent.mkdir(exist_ok=True)
   e.intro_cache604()[0]['tail']=b'cached'
   for path in (graphic,sound,cache,opened,block):path.write_bytes(b'original')
   p.update(art534=str(graphic),cues=[[0,2,'hello']])
   e.audio=sound
   e.saveproject()
   e.cleanjob525('review525',{},[])
   plan=e.cleanup525
   selected=[row for row in plan['rows'] if row.get('extra')]
   assert {Path(row['src']) for row in selected}=={phone,graphic,sound,cache,opened,block}
   e.projects['other']['clips']=[dict(path=str(phone))]
   e.cleanjob525('erase525',plan,selected)
   assert all(x.exists() for x in (graphic,phone,sound,cache,opened,block))
   e.projects['other']['clips']=[]
   e.cleanjob525('erase525',plan,selected)
   assert not any(x.exists() for x in (graphic,phone,sound,cache,opened,block)),e.state
   assert e.current not in e.heads604
   assert final.exists() and old.exists() and raw.exists()
   e.newproject('Tradicional')
   project=e.projects[e.current]
   original=root/'camera.mp4';original.write_bytes(b'camera')
   e.files.append(original);e.stamps[original]=e.stamp(original)
   project.update(final525=str(final),cues=[[0,1,'teste']])
   e.saveproject()
   e.cleanjob525('review525',{},[])
   plan=e.cleanup525
   assert [r['kind'] for r in plan['rows']]==['Vídeo original']
   e.cleanjob525('erase525',plan,plan['rows'])
   assert final.exists() and not original.exists() and not project.get('cues')
   print('Cleanup protection and selective erase OK')
if __name__=='__main__':test_cleanup()
