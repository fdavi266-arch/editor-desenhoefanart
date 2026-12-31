import tempfile,subprocess as sp,types,sys,json
from unittest.mock import patch
from pathlib import Path
import engine as e

def run(photo=None,voice=None,script=None):
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp);cfg={}
  up=types.SimpleNamespace(STORE=root,cfg=cfg,working=False,save=cfg.update,atomic=lambda f,data:None,encode=lambda x:json.dumps(x).encode())
  with patch.dict(sys.modules,updates=up):
   import editor as ed
   f=root/'clip.mp4'
   sp.run([e.FF,'-v','error','-f','lavfi','-i','testsrc2=size=1280x720:rate=30:duration=12','-threads','1',f],check=True)
   if not photo:
    photo=root/'art.png'
    sp.run([e.FF,'-v','error','-f','lavfi','-i','testsrc2=size=1600x1200,format=gray','-frames:v','1','-threads','1',photo],check=True)
   for bad in ['1 1 2 3','25 3 2 1','1 2','1 2 3 4 5','Use 1 2 3 4']:
    try:ed.numbers900(dict(output_text=bad))
    except ValueError:pass
    else:raise AssertionError(bad)
   for digital in (False,True):
    ed.newproject('Test',dict(ed.defaults,fit='whole'),digital)
    p=ed.projects[ed.current]
    p.update(art534=str(photo),intro601=dict(mode='manual',seconds=5.98),script='Um detalhe que mudou tudo.')
    ed.audio=Path(voice) if voice else None
    ed.files.append(f);ed.stamps[f]=ed.stamp(f);ed.meta[f]=dict(duration=12,w=1280,h=720)
    ed.saveproject()
    p['script']=Path(script).read_text(encoding='utf8') if script else 'Esse desgraçado era um dos assassinos mais temidos do Japão, até que decidiu virar a lâmina da própria espada. Hoje eu tô desenhando Kenshin.'
    if not voice:
     sound=root/'test.wav'
     if not sound.exists():sp.run([e.FF,'-v','error','-f','lavfi','-i','sine=duration=10',sound],check=True)
     ed.audio=sound
     p['cues']=[[0,1.2,'Esse desgraçado'],[1.2,3.6,'era um dos assassinos mais temidos do Japão,'],[3.6,4.5,'até que decidiu'],[4.5,6,'virar a lâmina da própria espada.'],[6,8,'Hoje eu tô desenhando Kenshin.']]
     p['cueKey']=ed.cap_key(p)
    rows=[dict(label=name,reason=name,track=[[160,96,2]]*30,mid=1.4,number=1,at=3*i) for i,name in enumerate(['Olho','Cicatriz','Mão','Espada'])]
    # The same HD/30 fps selection policy applies with and without Gemini.
    moving=[[140+n,96,2] for n in range(30)]
    clear=e.np.full((30,192,320,3),220,dtype='u1')
    blank=ed.detail914(clear,moving)
    clear[:,80:110,128:192:5]=25
    sharp=ed.detail914(clear,moving)
    assert min(sharp)>max(blank)
    active=dict(rows[0],label='Cabelo',track=moving,visible907=160,ink905=1.6,detail914=sharp)
    for weak in (dict(active,label='Olho',track=rows[0]['track']),dict(active,detail914=blank),
                 dict(active,track=[[n+1,3,2] for n in range(30)]),
                 dict(active,track=[[140+100*(n%2),96,2] for n in range(30)])):
     assert ed.match905([(30,'Esse desgraçado')],[weak,active],[],[1])[0][0]==1
    delayed=dict(active,track=[None]*6+moving[6:])
    selected=ed.make905(p,ed.audio,[delayed]+rows[1:],[])
    assert selected['shots'][0][1]>=18 and selected['ends']==[36,108,135,180]
    assert ed.match905([(24,'Esse'),(48,'decidiu')],[rows[0],rows[1],dict(active,at=6)],[],[1,2])[-1][0]==2
    assert ed.match905([(24,'Esse'),(48,'espada')],[rows[0],dict(active,at=10),rows[3]],[])[0][0]==0
    local=ed.match905(ed.phrases905(p,ed.audio),rows,[])
    assert [v[0] for v in local]==[0,1,2,3],local
    assert ed.targets906([(1,'a sua máscara'),(2,'uma flauta')],['','flauta'])==['mascara','flauta']
    assert not ed.fits906('espada',dict(label='Cabelo',reason='perto da espada'))
    assert ed.fits906('espada',dict(label='Katana'))
    # A one-second stroke fits from "lâmina", but not from "virar".
    short=rows[:3]+[dict(rows[3],contact908=[2,3])]
    plan=ed.make905(p,ed.audio,short,[])
    assert plan['ends']==[36,108,146,180],plan['ends']
    assert plan['story905'][-1]['phrase'].startswith('lâmina')
    assert plan['shots'][-1][1]==300
    assert ed.make905(p,ed.audio,rows,[])['ends']==[36,108,135,180]
    for bad,reason in [(dict(short[-1],noContact908=True),'contato'),
                       (dict(short[-1],contact908=[5,5]),'contato'),
                       (dict(rows[-1],at=0),'ordem das gravações')]:
     try:ed.make905(p,ed.audio,rows[:3]+[bad],[])
     except ed.Sequence907 as exc:assert reason in str(exc),exc
     else:raise AssertionError(bad)
    lines=[(36,'A força do destino'),(108,'o relógio de bolso'),(135,'seu olho de vidro'),(180,'a runa 星')]
    result=dict(ids=[1,2,3,4],alvos=['','relógio de bolso','olho de vidro','runa 星'],
                equivalentes=[[],['Pocket watch'],['prótese ocular'],['estrela inscrita']])
    def recognize(data):
     with patch.object(ed,'google_call',return_value=dict(output_text=json.dumps(data))) as api:
      _,extra=ed.direct905(lines,rows)
      assert api.call_count==1
      return ed.targets906(lines,json.loads(json.dumps(extra)))
    targets=recognize(result)
    assert targets==result['alvos']
    opts=[dict(row,label=l) for row,l in zip(rows,['Rosto','Pocket watch','Prótese ocular','Estrela inscrita'])]
    assert [i for i,_ in ed.match905(lines,opts,[],targets=targets)]==[0,1,2,3]
    assert not ed.fits906(targets[2],dict(label='olho',reason='olho de vidro'))
    assert not ed.fits906(targets[1],dict(label='bolso'))
    assert ed.fits906(targets[3],dict(label='Runa 星'))
    assert not ed.fits906(targets[3],dict(label='Runa 月'))
    try:recognize(dict(result,alvos=['','pêndulo','olho de vidro','runa 星']))
    except ValueError:pass
    else:raise AssertionError('invented target')
    with patch.object(ed,'google_call',return_value=dict(output_text=json.dumps(dict(ids=[1,2,3,4],alvos=['','','','espada'],equivalentes=[[],[],[],['lâmina','katana']])))) as api:
     assert ed.make905(p,ed.audio,short,[],True)['ends']==plan['ends']
     assert api.call_count==1
    for last,bans,msg in [(dict(rows[-1],label='Manga',reason='perto da espada'),[],'não identificado'),
                          (dict(rows[-1],visible907=2),[],'visibilidade'),
                          (dict(rows[-1],stage907=1),[],'etapas iniciais'),
                          (rows[-1],[3],'revisão visual')]:
     try:ed.match905(ed.phrases905(p,ed.audio),rows[:3]+[last],[],banned=bans)
     except ed.Sequence907 as exc:assert msg in str(exc),exc
     else:raise AssertionError(msg)
    # Replay the observed five caption intervals. Never split "mais temidos".
    cues=[[0,.87,'Esse desgraçado'],[.87,2.2,'era um dos assassinos mais'],[2.2,3.33,'temidos do Japão,'],[3.33,4.07,'até que decidiu'],[4.07,5.57,'virar a lâmina da própria espada.'],[5.57,8,'Hoje eu tô desenhando Kenshin.']]
    with patch.object(ed,'cap_key',return_value='case'):
     testphrases=ed.phrases905(dict(p,cues=cues,cueKey='case'),ed.audio)
     assert len(testphrases)==4 and 'mais temidos' in testphrases[1][1],testphrases
    try:ed.match905(testphrases,rows[:3]+[dict(rows[3],label='Cabelo')],[],[1,2,3,4])
    except ValueError as exc:assert 'espada' in str(exc)
    else:raise AssertionError('unrelated shot')
    # The old sequence was 5 -> 2 (guide) -> 5 -> 6. A later high-scoring
    # close-up must not prevent a complete chronological sequence.
    def shot(i,n,t,stage,**changes):
     return dict(dict(rows[i],number=n,at=t,stage907=stage),**changes)
    pool=[shot(0,5,308,3),shot(1,2,1841,0,label='Guia'),shot(2,5,1855,3),shot(3,6,532,4),
          shot(1,5,600,3),shot(0,6,700,4),shot(1,5,810,2),shot(0,5,550,3,label='Esboço')]
    def ids97(options):
     return [i for i,_ in ed.match905(testphrases,options,[],[6,2,3,4])]
    assert ids97(pool)==[0,4,2,3]
    assert ids97(pool[:4]+[shot(0,5,620,3)])==[0,4,2,3]
    assert ids97(pool[:4]+[shot(0,5,620,3),shot(0,5,650,3,label='Roupa')])==[0,4,2,3]
    for bad in [pool[1],pool[6],pool[7],shot(1,5,307,3),shot(1,5,310,3),
                shot(1,5,600,3,reason='linhas-guia'),shot(1,5,600,3,reason='medição de proporções'),
                shot(1,5,600,3,track=[None]*30,ink905=1),shot(1,5,600,3,visible907=2)]:
     try:ids97(pool[:4]+[bad])
     except ed.Sequence907:pass
     else:raise AssertionError(bad)
    assert 'cota' in ed.failure907(ValueError('Gemini HTTP 429.'))
    assert 'conexão' in ed.failure907(TimeoutError())
    assert 'inválida' in ed.failure907(ValueError())
    assert ed.labels902(dict(output_text='[{"id":1,"elemento":"olho","etapa":3,"evidencia":"pupila"}]'),1)[0]['stage907']==3
    guide=e.np.full((30,64,64,3),240,dtype='u1')
    guide[:,:,32]=45
    assert not ed.visibility907(guide,32,32)
    guide[:,22:35,12:19]=45
    assert ed.visibility907(guide,32,32)>20
    # Hands and sword in one clip. Reject a last-second contact for a long line.
    late=dict(rows[3],contact908=[5,5])
    assert ed.window908(late,45,'espada') is None
    actual=dict(rows[3],contact908=[3,5],track=[[115+i,90,2] for i in range(30)])
    assert ed.window908(actual,45,'espada')[1]==15
    assert ed.window908(dict(actual,noContact908=True),45,'espada') is None
    assert ed.window908(dict(actual,track=[None]*30),45,'espada') is None
    parsed=ed.labels902(dict(output_text=json.dumps([dict(id=1,elemento='espada',evidencia='lâmina',contato=[3,5])])),1)
    assert parsed[0]['contact908']==[3,5]
    for pair in ([],[1,6],[3,2],['1',4],[False,3]):
     assert ed.labels902(dict(output_text=json.dumps([dict(id=1,elemento='espada',evidencia='x',contato=pair)])),1)[0]['noContact908']
    cam=ed.camera908(actual,15,45,dict(w=1280,h=720),'whole')
    assert .45<cam['field915'][0]<.47 and cam['field915'][1]==1 and cam['anchors'][0][0]<cam['anchors'][2][0]
    assert ed.camera908(actual,15,45,dict(w=640,h=360),'whole')['field915'][1]==1
    assert all(0<=v<=1 for pair in cam['anchors'] for v in pair)
    noise=dict(actual,track=list(actual['track']))
    noise['track'][21]=[315,5,2]
    robust=ed.camera908(noise,15,45,dict(w=1280,h=720),'whole')
    assert e.np.max(e.np.abs(e.np.array(cam['anchors'])-robust['anchors']))<.01
    assert ed.match905([(24,'Esse desgraçado')],[dict(rows[0],label='Roupa'),rows[0]],[],[1])[0][0]==1
    def extra(path,body):
     assert 'espada' in body['input'][0]['text']
     return dict(output_text=json.dumps([dict(id=1,elemento='espada',evidencia='linha na lâmina')]))
    with patch.object(ed,'google_call',side_effect=extra),patch.object(e,'change902',return_value=(1,4,160,96)):
     found=ed.search906(p,rows[:2],['espada'])
     assert found and found[0]['label']=='Espada'
    original=[e.np.arange(120)*120,e.np.arange(600)*30]
    e.reserve905(original,180,60)
    assert sum(map(len,original))==720 and original[0][180]==240 and original[-1][-1]==599*30
    assert all(e.np.all(e.np.diff(r)>0) for r in original)
    fallback=rows[:3]+[dict(rows[3],label='Punho',reason='Mão fechada')]
    def suggest(path,body):
     if len(body['input'])>1:
      assert json.loads(body['input'][-2]['text'])['alternativa']
      return dict(output_text='[1,1,1,1]')
     return dict(output_text=json.dumps(dict(ids=[1,2,3,0],alvos=['','','','espada'],alternativas=[[],[],[],[0,99,False,4]])))
    ed.visual902=dict(pid=ed.current,tag='alt',key=ed.key902(p),origin='Gemini',rows=fallback)
    with patch.object(ed,'google_call',side_effect=suggest) as api,patch.object(ed,'search906',return_value=[]) as search:
     ed.run905(ed.current,(ed.signature900(p),ed.media901()),True,False)
     assert ed.state['progress']==100,ed.state
     alt=ed.story905['plan']
     assert alt['verified906'] and alt['extra'][-1]['alternatives']==[4]
     assert [r['alternative'] for r in alt['story905']]==[False,False,False,True]
     assert alt['story905'][-1]['element']=='Punho' and 'espada' in alt['story905'][-1]['reason']
     assert api.call_count==2 and search.call_count==1 and not p.get('impact900')
     try:ed.make905(p,ed.audio,rows[:3]+[dict(fallback[-1],noContact908=True)],[],True)
     except ed.Sequence907:pass
     else:raise AssertionError('No contact')
    with patch.object(ed,'google_call',side_effect=suggest),patch.object(ed,'search906',return_value=[dict(rows[-1],extra906=True)]):
     exact=ed.make905(p,ed.audio,list(fallback),[],True)
     assert exact['ids'][-1]==4 and not exact['story905'][-1]['alternative']
    ed.story905={}
    strong=fallback+[dict(rows[3],label='Cabelo',reason='Mecha')]
    def best(path,body):
     if len(body['input'])>1:
      last=json.loads(body['input'][-2]['text'])
      assert last['destaque'] and not last['alternativa'] and last['detalhe']=='Cabelo'
      return dict(output_text='[1,1,1,1]')
     return dict(output_text=json.dumps(dict(ids=[1,2,3,0],alvos=['','','','espada'],destaques=[False,500,5,5])))
    ed.visual902=dict(pid=ed.current,tag='best',key=ed.key902(p),origin='Gemini',rows=strong)
    with patch.object(ed,'google_call',side_effect=best) as api,patch.object(ed,'search906',return_value=[]) as search:
     ed.run905(ed.current,(ed.signature900(p),ed.media901()),True,False)
     assert ed.state['progress']==100,ed.state
     chosen=ed.story905['plan']
     assert chosen['verified906'] and chosen['ids']==[0,1,2,4]
     assert chosen['extra'][0]['highlights']==[5] and 'Destaque visual' in ed.story905['note']
     assert search.call_count==1 and api.call_count==2 and not p.get('impact900')
     options=[[],[],[],[4]]
     assert ed.match905(chosen['phrases906'],strong,[],alternatives=options,highlights=[5])[-1][0]==3
     assert ed.match905(chosen['phrases906'],strong,[],banned=[4],highlights=[5])[-1][0]==3
    ed.story905={}
    # Only two chronological shots before the sword. The third line has no target.
    scarce=[dict(rows[0],stage907=2),dict(rows[1],stage907=3),dict(rows[3],stage907=2)]
    scarce[1]['stage907']=2
    scarce[2].update(stage907=3,contact908=[0,5])
    def join(path,body):
     if len(body['input'])>1:
      assert len(body['input'])==7
      return dict(output_text='[1,1,1]')
     return dict(output_text=json.dumps(dict(ids=[1,2,0,3],alvos=['','','','espada'])))
    ed.visual902=dict(pid=ed.current,tag='join',key=ed.key902(p),origin='Gemini',rows=scarce)
    with patch.object(ed,'google_call',side_effect=join),patch.object(ed,'search906',return_value=[]):
     ed.run905(ed.current,(ed.signature900(p),ed.media901()),True,False)
     assert ed.state['progress']==100,ed.state
     joined=ed.story905['plan']
     assert joined['ends']==[36,108,180] and joined['ids']==[0,1,2]
     assert len(p['matches905']['ids'])==4 and joined['verified906']
    ed.story905={}
    with patch.object(ed,'direct905',return_value=([1,0,0,2],['','','','espada'])),patch.object(ed,'search906',return_value=[]):
     pair=ed.make905(p,ed.audio,[scarce[0],scarce[-1]],[],True)
     assert pair['ends']==[90,180] and pair['ids']==[0,1]
     assert pair['transition913']=='até que decidiu'
    ed.visual902=dict(pid=ed.current,tag='mock',key=ed.key902(p),origin='Gemini',rows=rows)
    def mock(path,body):
     assert not body['store']
     if len(body['input'])>1:
      assert len(body['input'])==9
      return dict(output_text='[1,1,1,1]')
     return dict(output_text=json.dumps(dict(ids=[4,2,3,1],alvos=['','','','espada'])))
    with patch.object(ed,'google_call',side_effect=mock) as call:
     for _ in range(2):
      ed.run905(ed.current,(ed.signature900(p),ed.media901()),True,False)
      print(ed.state['msg'],flush=True)
      assert ed.state['progress']==100 and not p.get('impact900')
     assert call.call_count==2
    # A rejected wide shot is replaced once and the replacement reviewed.
    ed.visual902['rows']=rows+[dict(rows[1],label='Cabelo',reason='franja')]
    with patch.object(ed,'direct905',return_value=([1,2,3,4],['','','','espada'])),patch.object(ed,'verify906',side_effect=[[1,2,1,1],[1,1,1,1]]) as review:
     ed.story905={}
     ed.run905(ed.current,(ed.signature900(p),ed.media901()),True,False)
     assert review.call_count==2 and ed.story905['plan']['ids']==[0,4,2,3],(review.call_count,ed.story905.get('plan',{}).get('ids'),ed.state['msg'])
     ed.visual902['rows']=rows
     ed.story905={}
     with patch.object(ed,'verify906',return_value=[1]*4):
      ed.run905(ed.current,(ed.signature900(p),ed.media901()),True,False)
    try:ed.act('use905',dict(pid=ed.current,tag='invalid'))
    except ValueError:pass
    else:raise AssertionError('stale tag')
    ed.act('use905',dict(pid=ed.current,tag=ed.story905['tag']))
    info=json.loads(json.dumps(p['impact900']))
    print(info['story905'],flush=True)
    assert len(info['cameras908'])==4 and info['ids']==[0,1,2,3] and all(not s[-1] for s in info['shots'])
    nframes=info['ends'][-1]
    assert e.samples526(ed.session549()/('story-'+ed.story905['tag']+'.mp4'))==nframes
    pair={str(f):dict(path=f,speed=1,shift=0,begin=0,end=11)} if digital else {}
    for quality in ('preview','full'):
     st=dict(auto600=True,pairs531=pair,art534=str(photo),original701=str(photo),digital600=digital,impact900=info,seconds601=nframes/30)
     if quality=='preview':st['compare546']={}
     out,n=e.export([f],root,quality=quality,audio=ed.audio,stats=st,opening545='impact900',frame_plan=[list(range(300))],seconds=10,ending=1)
     assert e.samples526(out)==n==(nframes if quality=='preview' else 300)
     print(digital,quality,n,flush=True)
if __name__=='__main__':run(*sys.argv[1:])
