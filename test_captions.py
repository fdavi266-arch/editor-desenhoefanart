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
