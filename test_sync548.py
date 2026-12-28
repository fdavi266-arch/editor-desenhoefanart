import sys,types,tempfile,json
from pathlib import Path
from unittest.mock import patch

def run():
 with tempfile.TemporaryDirectory() as td:
  r=Path(td)
  sys.modules['updates']=types.SimpleNamespace(STORE=r,cfg={},encode=lambda v:json.dumps(v).encode(),atomic=lambda p,b:p.write_bytes(b))
  import editor as e
  e.up.save=e.up.cfg.update
  e.newproject('59 s')
  p=e.projects[e.current]
  f=r/'silent.mp4'
  e.ai_ff(['-f','lavfi','-i','color=white:s=180x320:r=30:d=59','-c:v','libx264',f])
  wav=r/'voice.wav'
  e.ai_ff(['-f','lavfi','-i','sine=duration=56:sample_rate=24000',wav])
  p.update(script='Teste de voz.',preview=dict(path=str(f),stamp=e.stamp(f),timeline=e.timeline(),sound=None,seconds=59))
  track,mix,*_=e.sync_voice(p['preview'],wav.read_bytes(),56)
  e.audio=track
  p.update(mixTrack=str(track),mixTimeline=e.edit_signature(),mix=str(mix))
  e.saveproject()
  e.activate(e.current)
  assert e.preview_info() and e.current_mix(p)==mix
  with patch.object(e,'make_cues',return_value=[[0,2,'Teste de voz.']]):
   for expected in [mix,None]:
    if expected is None:mix.unlink()
    e.result=None
    p['showCaps']=False
    e.caption_job(p,59)
    assert p['showCaps'] and p['cueKey']==e.cap_key(p),e.state['msg']
    assert e.result and (e.result==expected if expected else e.result!=f)
    assert e.engine.samples526(e.result)==1770
    for start in [1,30,54]:
     raw=e.ai_ff(['-ss',start,'-i',e.result,'-map','0:a','-t',1,'-f','s16le','pipe:1'])
     assert any(raw)
  print('59s playback, saved mix, captions flag and missing mix recovery OK')
if __name__=='__main__':run()
