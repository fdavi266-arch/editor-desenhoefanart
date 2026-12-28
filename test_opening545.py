import sys,tempfile,types,subprocess as sp
from pathlib import Path
from unittest.mock import patch
import numpy as np
import engine as e

def test():
 with tempfile.TemporaryDirectory() as td:
  root=Path(td)
  sys.modules.setdefault('updates',types.SimpleNamespace(STORE=root,cfg={}))
  import editor
  def ff(*args):return sp.check_output([e.FF,'-v','error','-filter_threads','1',*map(str,args)])
  f=root/'drawing.mp4';art=root/'drawing.png'
  ff('-f','lavfi','-i',"color=white:s=720x720:r=30:d=16,drawbox=x=170:y=120:w=300:h=200:t=7:color=black,drawbox=x=350:y=440:w=220:h=180:t=10:color=black:enable='gte(t,6)'",'-c:v','libx264','-threads','2',f)
  ff('-ss',12,'-i',f,'-frames:v',1,'-threads','1',art)
  assert not e.assess545(np.full((96,96,3),255,dtype='u1'),False)
  for digital in (False,True):
   st={}
   if digital:st.update(art534=str(art),pairs531={str(f):dict(path=str(f),begin=0,end=15,speed=1,shift=0)})
   out,n=e.export([f],root,seconds=10,ending=2,mode='motion',quality='preview',stats=st,opening545='auto')
   print(digital,n,st.get('clock534',{}).get('points545'))
   assert n==300 and not any(60<k<=105 for k in st['frames545']) and st['frames545'][300]!=st['frames545'][270]
   def read(path):
    return np.frombuffer(ff('-i',path,'-vf','scale=90:160,format=gray','-threads','1','-f','rawvideo','-'),'u1').reshape(-1,160,90)
   prev=read(out)
   assert len(prev)==n and np.abs(prev[0].astype(float)-prev[28]).mean()>1
   p=dict(showCaps=True,prefs=dict(opening545='auto'),cueKey='ok',cues=[[0,3.5,'Ela enfrentou o próprio irmão?'],[4,5,'Depois veio o desafio.']])
   with patch.object(editor,'audio',True),patch.object(editor,'cap_key',return_value='ok'):
    sheet=editor.caption_sheet(p)
    assert sheet.count('Dialogue:')==3 and '00E8FF' in sheet
   out2,n2=e.export([f],root,seconds=10,ending=2,quality='full',frame_plan=st['ids'],stats=st,opening545='auto',captions=sheet)
   full=read(out2)
   assert n2==n==len(full) and (np.abs(prev.astype(float)-full).mean(axis=(1,2))[[0,28,200,220,290]]<12).all()
   print('Preview and full export OK')
if __name__=='__main__':test()
