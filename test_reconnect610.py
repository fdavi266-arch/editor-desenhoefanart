from pathlib import Path
import json,sys,tempfile,types,urllib.parse
from unittest.mock import patch
def test_reconnect():
 with tempfile.TemporaryDirectory() as tmp:
  root=Path(tmp);cfg={}
  up=types.SimpleNamespace(STORE=root,cfg=cfg,working=False,save=cfg.update,encode=lambda d:json.dumps(d).encode())
  with patch.dict(sys.modules,updates=up),patch.object(Path,'home',return_value=root):
   import editor as e
   for area,owner,dpi in [((0,0,1920,1040),(80,40,1440,1000),96),((-1280,0,0,720),(-1410,100,-70,940),144),((0,30,800,600),(0,0,1900,1080),192)]:
    x,y,w,h=e.bounds610(area,owner,dpi)
    assert area[0]<=x<x+w<=area[2] and area[1]<=y<y+h<=area[3]
    if dpi==96:assert (x+w/2,y+h/2)==(760,520)
   download=root/'Downloads';download.mkdir()
   pictures=root/'Fotos';pictures.mkdir()
   videos=root/'Vídeos';videos.mkdir()
   with patch.object(e,'native610',side_effect=[[pictures/'a.png'],[videos/'1.mp4',videos/'2.mp4'],[root],[]]):
    e.pick('art');assert len(e.pick('add'))==2
    e.pick('folder');assert e.pick('add')==[]
    assert e.start610('google')==download and e.start610('add')==videos and e.start610('art')==pictures
    assert e.start610('folder')==root
    videos.rmdir();assert e.start610('add')==root
   print('Monitor bounds, remembered folders, cancel and missing device OK')
   old=dict(client_id='test.apps.googleusercontent.com',client_secret='dummy',refresh_token='old')
   aid='account'
   e.accounts[aid]=dict(client=old,label='simulated')
   with patch.object(e,'commit_accounts'),patch.object(e,'pick',side_effect=AssertionError('unexpected JSON prompt')),patch.object(e,'authorize_drive') as auth:
    with patch.object(e,'identify_drive',return_value=(aid,dict(client=old,label='ok'),None)):
     e.reconnect610(aid)
     assert e.accounts[aid]['label']=='ok'
    with patch.object(e,'google_http',return_value=(503,{},b'{}')):
     try:e.reconnect610(aid)
     except e.DriveTransient:pass
     else:assert False
    auth.assert_not_called()
    with patch.object(e,'google_http',return_value=(400,{},b'{"error":"invalid_grant"}')):
     e.reconnect610(aid)
     auth.assert_called_once_with(None,aid)
   # Simulate the browser redirect and Google replies without real credentials.
   class Listener:
    server_port=12345
    def __init__(self,addr,cb):self.cb=cb
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def handle_request(self):
     obj=types.SimpleNamespace(path='/?code=test&state='+nonce[0],send_response=lambda *a:None,send_header=lambda *a:None,end_headers=lambda:None,wfile=types.SimpleNamespace(write=lambda *a:None))
     self.cb.do_GET(obj)
   nonce=[]
   def browser(url):
    nonce[:]=urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)['state']
    assert 'client_secret' not in url and 'refresh_token' not in url
    return True
   def identify(c):
    if c['refresh_token']=='old':raise e.Consent610()
    return key,dict(client=c,label='new'),None
   with patch.object(e,'ThreadingHTTPServer',Listener),patch.object(e.webbrowser,'open',browser),patch.object(e,'identify_drive',identify),patch.object(e,'oauth_token',return_value={'refresh_token':'fresh'}),patch.object(e,'commit_accounts') as commit:
    key='wrong'
    try:e.reconnect610(aid)
    except e.CloudError:pass
    else:assert False
    assert list(e.accounts)==[aid] and e.accounts[aid]['client']==old
    commit.assert_not_called()
    key=aid;e.reconnect610(aid)
    assert e.accounts[aid]['client']['refresh_token']=='fresh'
    commit.assert_called_once()
   print('Silent reconnect, outage, browser consent and account mismatch OK')
if __name__=='__main__':test_reconnect()
