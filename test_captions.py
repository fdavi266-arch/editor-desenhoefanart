import numpy as np
import editor as e

def test_captions():
 text='Esse personagem que eu tô desenhando hoje se disfarçou pra derrotar os próprios alunos. E sabe por quê? Ele não queria que seus alunos vencessem tão cedo.'
 raw=np.concatenate([np.full(80*n,x,'<i2') for n,x in [(20,0),(220,200),(40,0),(210,200),(40,0),(110,200),(32,0),(290,200),(50,0)]]).tobytes()
 cues=e.make_cues(raw,text)
 assert [round(a,2) for a,b,t in cues]==[.17,2.77,5.27,6.69]
 assert cues[2][2]=='E sabe por quê?'
 for size in [42,58,76]:
  for track in [raw,np.frombuffer(raw,'<i2')[::2].tobytes(),np.full(8000*9,320,'<i2').tobytes()]:
   rows=e.make_cues(track,text,size)
   assert ' '.join(t for a,b,t in rows)==text
   prev=0
   for a,b,t in rows:
    assert prev<=a<b<=len(track)/16000
    assert e.layout(t.split(),list(map(e.textwidth,t.split())),850/size) is not None
    prev=b
 try:e.make_cues(bytes(32000),text)
 except ValueError:pass
 else:raise AssertionError
if __name__=='__main__':test_captions()

def test_alignment_and_fit():
 text='E o motivo é melhor do que você imagina.'
 assert e.fit524(text,58)[1]=='E o motivo é melhor\ndo que você imagina.'
 for size in (42,58,76):
  for sample in (text,'Mestre Kame','Quando chegou a hora de entrar no torneio de artes marciais'):
   font,lines=e.fit524(sample,size)
   assert 0<font<=size and len(lines.splitlines())<=2
   assert ' '.join(lines.splitlines())==sample
   for line in lines.splitlines():
    assert font*(sum(map(e.textwidth,line.split()))+.3*line.count(' '))<=760.01
 rng=np.random.default_rng(1)
 guides=[];audio=[];expected=[];rows=[]
 for i,speed in enumerate([1.25,.85,1.12,.9,1.05]):
  wave=np.concatenate([np.sin(np.arange(800)*hz*np.pi/4000) for hz in rng.integers(130,3200,16)])
  guides.append((wave*6000).astype('<i2').tobytes())
  expected.append(sum(map(len,audio))/16000)
  altered=np.interp(np.arange(0,len(wave),speed),np.arange(len(wave)),wave)
  audio.append((altered*5000).astype('<i2').tobytes()+bytes(4000))
  rows.append([0,0,str(i)])
 cues=e.align524(b''.join(audio),rows,guides)
 for i,(a,b,t) in enumerate(cues):
  assert abs(a-expected[i])<.15 and t==str(i) and a<b
  if i:assert a>=cues[i-1][1]
if __name__=='__main__':test_alignment_and_fit()
