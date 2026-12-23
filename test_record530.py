import sys,types,tempfile,threading,time
from pathlib import Path
from unittest.mock import patch
def test530():
 with tempfile.TemporaryDirectory() as tmp,patch.dict(sys.modules,updates=types.SimpleNamespace(STORE=Path(tmp),cfg={})):
  import editor as e
  for delay in [0,1.5,5]:
   assert e.measured530(dict(frames=105,first=delay,last=delay+3.45))==30
  assert e.measured530(dict(frames=14,first=1,last=4))==4
  assert 'áudio' in e.problem530({'error':'[dshow] no device'},1)
  def select(rates,mic='Mic',index=0):
   with patch.object(e,'probe529',side_effect=rates),patch.object(e.screen528,'wait',return_value=False),patch.object(e,'confirm530',side_effect=lambda opts:opts[index][1:]) as ask:
    result=e.select530((0,0,714,602),True,mic,['GDI'],[e.encoder528(),e.cpu528()],[])
    return result,ask.call_count
  assert select([30,24])[1]==0
  for rates,mic in [([0,0,30,27],'Mic'),([30,30],None),([4,3,0,15],'Mic')]:
   (rows,device),count=select(rates,mic,-1)
   assert count==1 and device is None
  assert select([14,5,29,30])[0][1]=='Mic'
  try:select([0]*4)
  except ValueError as x:assert 'Nenhuma captura' in str(x)
  else:raise AssertionError
  for cancel in [True,False]:
   out=[]
   e.state.update(record528=True,busy=True)
   t=threading.Thread(target=lambda:out.append(e.confirm530([('sem som',123,None)])),daemon=True);t.start()
   for _ in range(100):
    if e.state.get('ask530'):break
    time.sleep(.01)
   req=e.state['ask530']
   e.act('accept530',dict(request='invalid',option=0));assert not e.decision530.is_set()
   e.act('cancel' if cancel else 'accept530',dict(request=req,option=0))
   t.join(2);e.screen528.clear()
   assert out==([None] if cancel else [(123,None)]) and 'ask530' not in e.state
  print('OK startup, low FPS, silent fallback, microphone, errors, approval, cancellation')
if __name__=='__main__':test530()
