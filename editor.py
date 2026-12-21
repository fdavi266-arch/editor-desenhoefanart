import json,os,secrets,threading,webbrowser,subprocess as sp,base64
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
import engine,updates as up
token=secrets.token_urlsafe(24)
files=[];audio=None;folder=None;result=None
state=dict(busy=False,msg='',progress=0)
lock=threading.Lock()
def pick(kind):
 cmd="""Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$owner=New-Object System.Windows.Forms.Form
$owner.TopMost=$true
$owner.ShowInTaskbar=$false
$owner.Opacity=0
$owner.Show()
"""
 if kind=='folder':cmd+='$p=New-Object System.Windows.Forms.FolderBrowserDialog\nif($p.ShowDialog($owner) -eq "OK"){$p.SelectedPath}'
 else:
  cmd+='$p=New-Object System.Windows.Forms.OpenFileDialog\n'
  cmd+=('$p.Filter="Videos|*.mp4;*.m4v;*.mov;*.mkv;*.webm;*.avi"\n$p.Multiselect=$true\n' if kind=='add' else '$p.Filter="Atualizacao|*.zip"\n' if kind=='update' else '$p.Filter="Audio|*.mp3;*.wav;*.m4a;*.aac;*.flac"\n')
  cmd+='if($p.ShowDialog($owner) -eq "OK"){$p.FileNames}'
 cmd+='\n$owner.Dispose()'
 path=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
 out=sp.check_output([str(path),'-NoProfile','-STA','-NonInteractive','-Command',cmd],creationflags=sp.CREATE_NO_WINDOW)
 return [Path(x) for x in out.decode('utf-8-sig').splitlines() if x]
import re,time
meta={};images={};cuts={}
def inspect(f):
 try:
  p=sp.run([engine.FF,'-hide_banner','-nostdin','-threads','2','-i',str(f),'-map','0:v:0','-vf',"showinfo,scale=min(960\\,iw):-2",'-frames:v','1','-c:v','mjpeg','-q:v','3','-f','image2pipe','-'],capture_output=True,timeout=25)
  s=p.stderr.decode(errors='replace')
  h,m,sec=map(float,re.search(r'Duration: (\d+):(\d+):([\d.]+)',s).groups())
  w,height=map(int,re.search(r'Parsed_showinfo.*? s:(\d+)x(\d+)',s).groups())
  fps=re.search(r'Video: .*?([\d.]+) fps',s)
  if not p.stdout:raise ValueError()
  key=secrets.token_hex(8);images[key]=p.stdout
  meta[f]=dict(key=key,duration=h*3600+m*60+sec,w=w,h=height,fps=fps[1] if fps else '?',mb=round(f.stat().st_size/1e6,1))
 except Exception:meta[f]=dict(error=True)
def media(handler):
 path=result
 if not path or not path.is_file():return handler.send_error(404)
 size=path.stat().st_size;start=0;end=size-1
 r=re.fullmatch(r'bytes=(\d+)-(\d*)',handler.headers.get('Range',''))
 if r:start=int(r[1]);end=min(end,int(r[2] or end))
 if start>end:return handler.send_error(416)
 handler.send_response(206 if r else 200)
 if r:handler.send_header('Content-Range',f'bytes {start}-{end}/{size}')
 handler.send_header('Accept-Ranges','bytes');handler.send_header('Content-Type','video/mp4')
 handler.send_header('Cache-Control','no-store');handler.send_header('Content-Length',str(end-start+1));handler.end_headers()
 try:
  with path.open('rb') as fp:
   fp.seek(start);left=end-start+1
   while left:
    b=fp.read(min(left,262144))
    if not b:break
    handler.wfile.write(b);left-=len(b)
 except OSError:pass
def launch():
 if os.name=='nt' and up.cfg.get('window',False):
  for root in ['ProgramFiles(x86)','ProgramFiles','LOCALAPPDATA']:
   if not os.getenv(root):continue
   for exe in ['Microsoft/Edge/Application/msedge.exe','Google/Chrome/Application/chrome.exe']:
    path=Path(os.environ[root])/exe
    if path.is_file():
     try:sp.Popen([str(path),'--app='+url]);return
     except OSError:pass
 webbrowser.open(url)

def work(options):
 global result
 try:
  begin=time.monotonic()
  def notify(a,b):
   elapsed=time.monotonic()-begin
   left=round(elapsed*(100-a)/max(a,1))
   eta=f' · Restam ~{left//60} min {left%60} s' if a>=2 and elapsed>2 else ' · Estimando tempo…'
   state.update(progress=a,msg=b+eta)
  stats={}
  result,count=engine.export(files,folder or files[0].parent,audio=audio,notify=notify,stats=stats,**options)
  detail=(" · Pausas cortadas: %d (%.1f s das gravações)"%(stats["cuts"],stats["removed"])) if stats else ""
  state.update(progress=100,msg=f'Pronto · {count/30:.1f} segundos · {result.name}{detail}')
 except engine.Cancelled:state.update(msg='Operação cancelada.',progress=0)
 except Exception as e:state.update(msg='Falha: '+str(e),progress=0)
 finally:state.update(busy=False)
def manage(op,d):
 if up.working:return
 try:
  if op=='undo':
   up.undo();return
  if up.active!=up.cfg['next']:return
  if op=='channel':
   up.message=up.configure(d['repo'],d['auto'],d['pub'])
  elif op=='check':
   if not up.cfg['repo']:raise ValueError('Salve o repositório antes de verificar.')
   up.task(up.remote)
  elif op=='zip':
   f=pick('update')
   if f:up.task(lambda:up.install(*up.local_package(f[0],d['sha'])))
  elif op=='prepare':
   folder=up.prepare(*up.read(up.active))
   os.startfile(str(folder))
   up.message='Anexe somente os quatro arquivos dessa pasta à versão no GitHub.'
 except Exception as exc:up.message=str(exc)[:160]
def preferences(d):
 if d['mode'] not in ('motion','uniform','pauses') or d['fit'] not in ('center','whole'):raise ValueError('Opção inválida.')
 return dict(seconds=max(10,min(60,int(d['seconds']))),ending=max(0,min(8,int(d['ending']))),mode=d['mode'],fit=d['fit'])
def backup(dest):
 import hashlib,tempfile,shutil
 count=0
 try:
  if any(f.resolve().anchor.lower()==dest.resolve().anchor.lower() for f in files) and os.name=='nt':
   raise ValueError('Escolha outro disco, por exemplo uma pasta do PC fora do pendrive.')
  total=sum(f.stat().st_size for f in files)
  if shutil.disk_usage(dest).free<total:raise ValueError('Espaço insuficiente no destino.')
  folder=Path(tempfile.mkdtemp(prefix='DesenhoFanart_',dir=dest))
  done=0
  for i,f in enumerate(files):
   target=folder/(str(i+1).zfill(2)+'_'+f.name)
   part=target.with_name(target.name+'.part')
   try:
    hashes=[]
    for source,label in [(f,'Copiando'),(part,'Verificando')]:
     h=hashlib.sha256()
     with source.open('rb') as inp:
      out=part.open('xb') if source==f else None
      try:
       while True:
        engine.check()
        b=inp.read(2**20)
        if not b:break
        h.update(b)
        if out:out.write(b)
        done+=len(b)
        state.update(progress=int(done*100/max(1,total*2)),msg=f'{label} {i+1}/{len(files)} · {f.name}')
       if out:out.flush();os.fsync(out.fileno())
      finally:
       if out:out.close()
     hashes.append(h.digest())
    if hashes[0]!=hashes[1] or not part.stat().st_size or f.stat().st_size!=part.stat().st_size:raise ValueError('Falha ao verificar a cópia.')
    part.rename(target);count+=1
   finally:part.unlink(missing_ok=True)
  state.update(progress=100,msg=f'{count} cópia(s) local(is) verificada(s) em {folder}. Envio à nuvem não verificado. Para usar as cópias, abra os arquivos dessa pasta.')
 except Exception as exc:state.update(msg=f'Cópia interrompida. {count} arquivo(s) concluído(s). {exc} Mantenha os originais.',progress=0)
 finally:state.update(busy=False)

def act(op,d):
 global audio,folder,result
 if op=='cancel':engine.stop.set();return
 if state['busy']:return
 if op in ('undo','channel','check','zip','prepare'):manage(op,d);return
 if op=='backup':
  if not files:raise ValueError('Adicione vídeos antes de copiar.')
  dest=pick('folder')
  if dest:
   engine.stop.clear();state.update(busy=True,msg='Iniciando cópia…',progress=0);result=None
   threading.Thread(target=backup,args=(dest[0],)).start()
  return
 if op=='style':up.save(dark=bool(d['dark']),window=bool(d['window']));return
 if op=='frame':
  f=files[int(d['index'])]
  if d.get('reset'):cuts.pop(f,None)
  else:
   rect=[int(x) for x in d['rect']]
   if len(rect)!=4 or any(x<0 or x>1000 for x in rect) or min(rect[2:])<100 or rect[0]+rect[2]>1000 or rect[1]+rect[3]>1000:raise ValueError('Recorte inválido.')
   cuts[f]=rect
  result=None;state.update(msg='');return
 if op=='prefs':up.save(prefs=preferences(d));return
 if op=='exit':threading.Thread(target=server.shutdown).start();return
 if op=='show' and result:os.startfile(str(result.parent));return
 if op=='play' and result:os.startfile(str(result));return
 if op in ['add','audio','folder']:
  chosen=pick(op)
  if not chosen:return
  if op=='add':
   for f in chosen:
    if f not in files:inspect(f);files.append(f)
  elif op=='audio':audio=chosen[0]
  else:folder=chosen[0]
 elif op=='mute':audio=None
 elif op in ['up','down','remove']:
  i=int(d['index']);j=i+(1 if op=='down' else -1)
  if op=='remove':
   f=files.pop(i);images.pop(meta.pop(f,{}).get('key'),None);cuts.pop(f,None)
  elif 0<=j<len(files):files[i],files[j]=files[j],files[i]
 elif op=='run':
  if not files:raise ValueError('Selecione seus vídeos.')
  opts=preferences(d);up.save(prefs=opts);opts=dict(opts,quality=d['quality'],cuts=cuts,durations=[meta[f].get('duration',0) for f in files])
  engine.stop.clear();state.update(busy=True,progress=0,msg='Preparando os arquivos…');result=None
  threading.Thread(target=work,args=(opts,)).start();return
 result=None;state.update(msg='',progress=0)
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def reply(self,data,mime):
  self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def do_GET(self):
  if self.headers.get('Host')!=host:return self.send_error(404)
  if self.path=='/'+token+'/video':return media(self)
  if self.path.startswith('/'+token+'/img/') and self.path.split('/')[-1] in images:return self.reply(images[self.path.split('/')[-1]],'image/jpeg')
  if self.path!='/'+token or self.headers.get('Host')!=host:return self.send_error(404)
  self.reply((engine.ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
 def do_POST(self):
  if self.path!='/'+token or self.headers.get('Origin')!='http://'+host or self.headers.get('Host')!=host or self.headers.get('X-Editor')!='local':return self.send_error(403)
  with lock:
   try:
    d=json.loads(self.rfile.read(min(2048,int(self.headers['Content-Length']))))
    if d['op']!='state':act(d['op'],d)
   except Exception as e:state.update(msg=str(e))
   res=dict(state,dark=up.cfg.get("dark",False),window=up.cfg.get("window",False),meta=[dict(meta[f],rect=cuts.get(f)) for f in files],updates=up.status(),files=[f.name for f in files],audio=audio.name if audio else '',folder=str(folder or (files[0].parent if files else 'Pasta do primeiro vídeo')),ready=bool(result))
   self.reply(json.dumps(res).encode(),'application/json')
if __name__=='__main__':
 server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
 host='127.0.0.1:'+str(server.server_port);url='http://'+host+'/'+token
 print('Mantenha esta janela aberta. Se o navegador nao abrir, copie este endereco:',url,flush=True)
 if up.cfg['auto'] and up.cfg['repo']:up.task(up.remote)
 launch();server.serve_forever()
