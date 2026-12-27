from pathlib import Path
import sys,tempfile,types,json,subprocess as sp,io,wave,shutil
import numpy as np
import engine
from unittest.mock import patch
def test():
 with tempfile.TemporaryDirectory() as d:
  root=Path(d)
  up=types.SimpleNamespace(STORE=root,cfg={},atomic=lambda p,b:p.write_bytes(b),encode=lambda x:json.dumps(x).encode())
  with patch.dict(sys.modules,updates=up):
   import editor as e
   e.current='abc';e.projects['abc']=dict(name='test',clips=[])
   key=[3,0,6,2,1]
   a=np.random.default_rng(20).normal(0,1000,24000*25)
   with wave.open(io.BytesIO(e.wave531(key,False))) as w:b=np.frombuffer(w.readframes(w.getnframes()),'<i2')
   a[72000:72000+len(b)]+=b
   audio=root/'mic.wav'
   with wave.open(str(audio),'wb') as w:
    w.setparams((1,2,24000,0,'NONE','NONE'));w.writeframes(a.astype('<i2').tobytes())
   screen=root/'Tela_0.mp4';cam=root/'phone0.mp4'
   for dest,color,dur in [(screen,'red',16),(cam,'blue',25)]:
    args=['ffmpeg','-loglevel','error','-f','lavfi','-i',f'color={color}:size=320x180:duration={dur}:rate=30']
    if dest==cam:args+=['-i',str(audio),'-c:a','aac']
    sp.run(args+['-c:v','libx264','-threads','2','-preset','ultrafast',str(dest)],check=True)
   rows=[]
   for i in range(4):
    f=root/f'Tela_{i}.mp4';g=root/f'phone{i}.mp4'
    if i:shutil.copy2(screen,f);shutil.copy2(cam,g)
    e.files.extend([f,g]);e.stamps.update({f:e.stamp(f),g:e.stamp(g)})
    rows.append((f,g,None,i==0))
   e.write533(e.files[2],key,1.45)
   with patch.object(e,'measure532',return_value=None):
    e.recoveryjob533(rows)
   print(e.state['msg'],e.rows533()[0])
   pairs=e.pairs531()
   assert len(pairs)==4 and abs(pairs[str(screen)]['shift']-2)<.03
   order,tails=e.render533(pairs)
   assert order==[screen,cam,*e.files[2::2]] and abs(tails[str(cam)]-18)<.03
   base=e.adjust533(pairs[str(screen)],3,0)
   assert base['tailStart']==19
   short=e.calc533(dict(base,phoneDuration=12))
   assert short['end']==9
   assert len(e.files)==8 and all(e.stamp(f)==e.stamps[f] for f in e.files)
   ids=None
   for quality in ['preview','full']:
    stats=dict(pairs531=pairs,tails533=tails)
    resolver=e.MediaResolver({f:f for f in e.files},root)
    out,n=engine.export(order,root,seconds=10,ending=1,durations=[16,25,16,16,16],quality=quality,stats=stats,frame_plan=ids,resolve=resolver)
    print(quality,n,stats['segments'])
    assert n==300 and all(stats['segments'])
    assert stats['ids'][1][0]>=18*30
    ids=stats['ids']
   assert e.adjust533(base,2,100)['speed']>1
   e.screen528.clear()
   with patch.object(e,'seen528',0),patch.object(e.time,'monotonic',return_value=1.e8):
    assert not e.stop529()
if __name__=='__main__':test()
