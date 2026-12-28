import tempfile,sys,types,json,subprocess as sp,shutil,re
from pathlib import Path
from unittest.mock import patch

def test_tablet():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp);cfg={}
  up=types.SimpleNamespace(STORE=root,cfg=cfg,working=False,save=cfg.update,atomic=lambda p,b:p.write_bytes(b),encode=lambda x:json.dumps(x).encode())
  with patch.dict(sys.modules,updates=up):
   import editor as e
   e.newproject('Papel');paper=e.current
   cfg['prefs']=dict(e.defaults,seconds=38);e.saveproject()
   e.act('new',dict(name='Mesa',digital=True));tablet=e.current
   assert e.projects[tablet]['digital528'] and cfg['prefs']['seconds']==59
   e.projects[tablet]['area540']=[10,10,840,720]
   screens=[];phones=[]
   for i,key in enumerate(([2,4,6,3,0],[1,2,5,7,3])):
    screen=root/f'Tela_{i}.mp4';phone=root/f'phone{i}.mp4'
    audio=root/'tone.wav';audio.write_bytes(e.wave531(key,False))
    for path,color in [(screen,'white'),(phone,'blue')]:
     options=['-i',str(audio),'-af','adelay=1000:all=1,apad','-c:a','aac'] if path==phone else []
     sp.run([e.engine.FF,'-loglevel','error','-f','lavfi','-i',f'color={color}:size=320x180:rate=30',*options,'-t','10','-c:v','libx264','-threads','2',str(path)],check=True)
     e.stamps[path]=e.stamp(path)
    e.write533(screen,key,1.45)
    screens.append(screen);phones.append(phone)
   e.files.extend(screens+phones[::-1])
   duplicate=root/'duplicate.mp4'
   shutil.copyfile(phones[0],duplicate);e.stamps[duplicate]=e.stamp(duplicate)
   matches=e.automatic540(screens,phones+[duplicate])
   assert len(matches)==1 and matches[0][:2]==(screens[1],phones[1])
   e.sync540(screens,phones[::-1])
   assert len(e.pairs531())==2,e.state
   assert e.render533(e.pairs531())[0]==screens
   for f,g in zip(screens,phones):assert e.pairs531()[str(f)]['path']==str(g)
   e.act('frame',dict(index=2,rect=[120,0,760,900],all540=True))
   assert e.cuts[phones[0]]==e.cuts[phones[1]] and not set(screens)&set(e.cuts)
   e.saveproject();e.activate(paper)
   assert not e.projects[paper]['digital528'] and cfg['prefs']['seconds']==38 and not e.files
   e.activate(tablet);assert len(e.pairs531())==2 and e.cuts[phones[0]]==[120,0,760,900]
   e.act('new',dict(name='Mesa 2',digital=True))
   assert e.projects[e.current]['area540']==[10,10,840,720] and not e.cuts
   e.act('new',dict(name='Novo padrão'))
   assert not e.projects[e.current]['digital528']
   e.act('digital528',dict(enabled=True,project=e.current))
   assert e.projects[e.current]['area540']==[10,10,840,720]
   loaded=e.current
   e.files.append(phones[0]);e.stamps[phones[0]]=e.stamp(phones[0])
   e.projects[loaded]['script']='Roteiro em andamento'
   e.act('digital528',dict(enabled=False,project=loaded))
   assert not json.loads(e.catalog.read_bytes())['items'][loaded]['digital528']
   e.activate(paper);e.activate(loaded)
   assert not e.projects[loaded]['digital528'] and e.files==[phones[0]]
   assert e.projects[loaded]['script']=='Roteiro em andamento'
   e.act('digital528',dict(enabled=True,project=loaded))
   assert json.loads(e.catalog.read_bytes())['items'][loaded]['digital528']
   e.activate(tablet)
   try:e.act('digital528',dict(enabled=False,project=tablet))
   except ValueError:pass
   else:raise AssertionError('Pares ativos devem permanecer vinculados')
   e.act('digital528',dict(enabled=True,project=tablet))
   assert len(e.pairs531())==2 and e.cuts[phones[1]]==[120,0,760,900]
   print('Two modes, reversed import, interrupted sessions, duplicate marker, crop and reopen OK')
 html=Path('index.html').read_text(encoding='utf8')
 ids=re.findall(' id="([^"]+)"',html)
 assert len(set(ids))==len(ids) and not set(re.findall(r"el\('([^']+)'\)",html))-set(ids)
 rail=html.split('<nav id="rail">')[1].split('</nav>')[0]
 assert re.findall('title="(.*?)"',rail)==['Menu','Projetos','Edição','Narração','Legendas da narração','Preparar para o TikTok','Armazenamento','Ajustes']
 assert 'id="digital541"' in html and 'id="format540"' not in html and 'e.submitter.value' not in html
 assert html.count('class="postGroup"')==2
if __name__=='__main__':test_tablet()
