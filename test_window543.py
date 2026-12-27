import tempfile,types,sys,struct
from pathlib import Path
from unittest.mock import patch

def test_window():
 with tempfile.TemporaryDirectory() as tmp:
  up=types.SimpleNamespace(STORE=Path(tmp),cfg={},atomic=lambda p,data:p.write_bytes(data))
  with patch.dict(sys.modules,updates=up):
   import editor as e
   for l,t,r,b in [(0,0,1920,1032),(-1280,0,0,720),(0,40,1080,1920),(0,0,1366,720)]:
    x,y,w,h=e.landscape_bounds543(l,t,r,b)
    assert abs(w/h-420/297)<.003 and l<x<r-w and t<y<b-h
    assert abs(x-l-(r-x-w))<=1 and abs(y-t-(b-y-h))<=1
   data=e.task_icon().read_bytes()
   assert struct.unpack('<HHH',data[:6])==(0,1,9)
   for i,(n,img) in enumerate(e.HORNET_FACE.items()):
    size,offset=struct.unpack_from('<II',data,6+16*i+8)
    assert data[offset:offset+size]==img and struct.unpack('>II',img[16:24])==(n,n)
   assert e.appicon(False)!=e.appicon(True)
   assert e.appicon(True,16)==e.HORNET_FACE[16]
 html=Path('index.html').read_text(encoding='utf8')
 assert '#desk.simple540 #player{grid-row:1/4}' in html
 assert '#desk.simple540>section:not(#player){grid-column:2;' in html
 print('A3, ICO, theme and digital grid checks passed')
if __name__=='__main__':test_window()
