import functools,json,os,secrets,threading,webbrowser,subprocess as sp,base64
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
  cmd+=('$p.Filter="Google OAuth|*.json"\n' if kind=='google' else '$p.Filter="Imagem|*.png;*.jpg;*.jpeg;*.webp"\n' if kind=='icon' else '$p.Filter="Video|*.mp4;*.mov;*.mkv;*.m4v;*.avi;*.webm"\n' if kind=='locate' else '$p.Filter="Videos|*.mp4;*.m4v;*.mov;*.mkv;*.webm;*.avi"\n$p.Multiselect=$true\n' if kind=='add' else '$p.Filter="Atualizacao|*.zip"\n' if kind=='update' else '$p.Filter="Audio|*.mp3;*.wav;*.m4a;*.aac;*.flac"\n')
  cmd+='if($p.ShowDialog($owner) -eq "OK"){$p.FileNames}'
 cmd+='\n$owner.Dispose()'
 path=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
 out=sp.check_output([str(path),'-NoProfile','-STA','-NonInteractive','-Command',cmd],creationflags=sp.CREATE_NO_WINDOW)
 return [Path(x) for x in out.decode('utf-8-sig').splitlines() if x]
import re,time
meta={};images={};cuts={}
def inspect(f):
 try:
  p=sp.run([engine.FF,'-hide_banner','-nostdin','-threads','2','-i',str(f),'-map','0:v:0','-vf',"showinfo,scale=min(960\\,iw):-2",'-frames:v','1','-c:v','mjpeg','-q:v','3','-f','image2pipe','-'],capture_output=True,timeout=25,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
  s=p.stderr.decode(errors='replace')
  h,m,sec=map(float,re.search(r'Duration: (\d+):(\d+):([\d.]+)',s).groups())
  w,height=map(int,re.search(r'Parsed_showinfo.*? s:(\d+)x(\d+)',s).groups())
  fps=re.search(r'Video: .*?([\d.]+) fps',s)
  if not p.stdout:raise ValueError()
  key=secrets.token_hex(8);images[key]=p.stdout
  meta[f]=dict(key=key,thumb=cache_thumb(p.stdout),duration=h*3600+m*60+sec,w=w,h=height,fps=fps[1] if fps else '?',mb=round(f.stat().st_size/1e6,1))
 except Exception:meta[f]=dict(error=True)
def media(handler,sample=None,video=None):
 path=sample or video or result
 if not path or not path.is_file():return handler.send_error(404)
 size=path.stat().st_size;start=0;end=size-1
 r=re.fullmatch(r'bytes=(\d+)-(\d*)',handler.headers.get('Range',''))
 if r:start=int(r[1]);end=min(end,int(r[2] or end))
 if start>end:return handler.send_error(416)
 handler.send_response(206 if r else 200)
 if r:handler.send_header('Content-Range',f'bytes {start}-{end}/{size}')
 handler.send_header('Accept-Ranges','bytes');handler.send_header('Content-Type','audio/wav' if sample else 'video/mp4')
 handler.send_header('Cache-Control','no-store');handler.send_header('Content-Length',str(end-start+1));handler.end_headers()
 try:
  with path.open('rb') as fp:
   fp.seek(start);left=end-start+1
   while left:
    b=fp.read(min(left,262144))
    if not b:break
    handler.wfile.write(b);left-=len(b)
 except OSError:pass
window_tag=''
def task_icon():
 dark=up.cfg.get('dark',False)
 try:
  import winreg
  with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k:
   dark=not winreg.QueryValueEx(k,'SystemUsesLightTheme')[0]
 except (ImportError,OSError):pass
 if custom_icon():
  path=icon.with_suffix('.ico')
  data=icon_file({256:icon.read_bytes()})
 else:
  path=up.STORE/('dragao047-branco.ico' if dark else 'dragao047-preto.ico')
  data=icon_file({n:pair[bool(dark)] for n,pair in DRAGON.items()})
 if not path.exists() or path.read_bytes()!=data:up.atomic(path,data)
 return path

def identify_window(hwnd,path):
 # Set window-specific Shell properties, leaving other browser windows alone.
 import uuid
 c=ctypes
 ptr=c.c_void_p
 ole=c.windll.ole32
 if ole.CoInitializeEx(None,2)<0:return
 try:
  store=ptr()
  iid=uuid.UUID('886d8eeb-8cf2-4446-8d02-cdba1dbdcf99').bytes_le
  if c.windll.shell32.SHGetPropertyStoreForWindow(ptr(hwnd),iid,c.byref(store))<0:return
  table=c.cast(store,c.POINTER(c.POINTER(ptr))).contents
  release=c.WINFUNCTYPE(c.c_ulong,ptr)(table[2])
  try:
   set_value=c.WINFUNCTYPE(c.c_long,ptr,ptr,ptr)(table[6])
   fmt=uuid.UUID('9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3').bytes_le
   exe,args=window_launcher()
   command=sp.list2cmdline([str(exe)])+' '+args
   for pid,value in [(2,command),(3,str(path)+',0'),(4,'Desenho & Fanart'),(5,'DesenhoFanart.Editor.Windows')]:
    key=c.create_string_buffer(fmt+struct.pack('<I',pid))
    string=c.create_unicode_buffer(value)
    # VT_LPWSTR, borrowed for this synchronous SetValue call.
    variant=(c.c_uint64*3)(31,c.addressof(string),0)
    if set_value(store,key,variant)<0:return
  finally:release(store)
 finally:ole.CoUninitialize()

def decorate_window(tag):
 try:
  c=ctypes
  from ctypes import wintypes as w
  u=c.windll.user32
  path=task_icon()
  def matches(h):
   buf=c.create_unicode_buffer(512)
   u.GetClassNameW(h,buf,512)
   if not buf.value.startswith('Chrome_WidgetWin_'):return False
   u.GetWindowTextW(h,buf,512)
   return tag in buf.value
  found=[]
  @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
  def visit(h,_):
   if matches(w.HWND(h)):
    found.append(w.HWND(h))
    return False
   return True
  for _ in range(40):
   time.sleep(.25)
   u.EnumWindows(visit,0)
   if found:break
  if not found:return
  h=found[0]
  u.LoadImageW.restype=w.HANDLE
  icons=[]
  for kind,metric in [(1,11),(0,49)]:
   size=u.GetSystemMetrics(metric)
   handle=u.LoadImageW(None,str(path),1,size,size,16)
   if handle:icons.append((kind,w.LPARAM(handle)))
  # Keep HICONs alive until editor exit. No ongoing polling.
  for delay in (0,.7,2):
   time.sleep(delay)
   if not matches(h):return
   for kind,handle in icons:
    u.SendMessageTimeoutW(h,0x80,kind,handle,2,250,None)
   if delay==0:identify_window(h.value,path)
 except Exception:
  print('Não foi possível aplicar o ícone da janela.',flush=True)

def editor_page():
 page=(engine.ROOT/'index.html').read_bytes()
 if window_tag:
  page=page.replace(b'</title>',b' '+window_tag.encode()+b'</title><script>setTimeout(()=>{document.title=document.title.split(" [DF-")[0]},15000)</script>',1)
  key='white' if up.cfg.get('dark',False) else 'black'
  page=page.replace(b'<title>',f'<link rel="icon" href="/{token}/icon?small={key}"><title>'.encode(),1)
 return page

def launch():
 global window_tag
 if os.name=='nt' and up.cfg.get('window',False):
  for root in ['ProgramFiles(x86)','ProgramFiles','LOCALAPPDATA']:
   if not os.getenv(root):continue
   for exe in ['Microsoft/Edge/Application/msedge.exe','Google/Chrome/Application/chrome.exe']:
    path=Path(os.environ[root])/exe
    if path.is_file():
     window_tag='[DF-'+secrets.token_hex(6)+']'
     try:sp.Popen([str(path),'--app='+url])
     except OSError:
      window_tag=''
      continue
     threading.Thread(target=decorate_window,args=(window_tag,),daemon=True).start()
     return
 webbrowser.open(url)

def audio_id(track):
 return [str(track),stamp(track)] if track else None

def reuse_preview(prev,track):
 global result
 if not prev or projects[current].get('manual'):return False
 path=Path(prev['path'])
 if prev.get('sound','unknown')==audio_id(track):
  result=path
 else:
  # Copy the already encoded picture verbatim. Replace only the audio stream.
  out=target()/('Desenho_Previa_'+time.strftime('%Y%m%d_%H%M%S')+'_'+secrets.token_hex(3)+'.mp4')
  with tempfile.TemporaryDirectory(dir=out.parent) as d:
   tmp=Path(d)/'preview.mp4'
   audioArgs=['-i',track,'-map','0:v:0','-map','1:a:0','-c:a','aac','-b:a','192k','-af','apad','-shortest'] if track else ['-an']
   ai_ff(['-i',path,*audioArgs,'-c:v','copy','-movflags','+faststart',tmp],'atualização do áudio')
   tmp.rename(out)
  result=out
  with lock:
   prev.update(path=str(out),stamp=stamp(out),sound=audio_id(track));saveproject()
 state.update(progress=100,msg='Prévia reutilizada · '+result.name)
 return True

def drive_ready(f):
 r=archive_record(f)
 return bool(r.get('checked') and r.get('id') and r.get('sha') and accounts)

class MediaResolver:
 # Only files inside the private render directory are disposable.
 def __init__(self,local,root):
  self.local=local;self.root=root;self.pool=None
  self.downloads=0;self.paths={};self.waited=0
  self.pin533=None
  self.remote=any(not v for v in local.values())
  self.faster=up.cfg.get('fastTemp514',False)
 def __call__(self,f):
  start=time.monotonic()
  try:return self.obtain(f)
  finally:
   self.waited+=time.monotonic()-start
   if hasattr(self,'clock'):self.clock.skip+=time.monotonic()-start
 def paired533(self,f,pair):
  if not pair or not pair.get('recovered533'):return pair
  self.pin533=f
  try:return dict(pair,path=str(self(Path(pair['path']))))
  finally:self.pin533=None
 def obtain(self,f):
  engine.check()
  if self.local[f]:return self.local[f]
  if f in self.paths:return self.paths[f]
  if not drive_ready(f):raise ValueError('Reconecte a conta ou localize '+f.name)
  r=archive_record(f);size=stamps[f][0]
  while self.paths and (not self.faster or shutil.disk_usage(self.root).free<size+6*1024**3):
   drop=next((k for k in self.paths if k!=self.pin533),None)
   if drop is None:break
   self.paths.pop(drop).unlink(missing_ok=True)
  if shutil.disk_usage(self.root).free<size+2*1024**3:raise ValueError('Espaço insuficiente para uma gravação temporária mais 2 GB de reserva.')
  state.update(msg='Preparando download temporário · '+f.name)
  if self.pool is None:self.pool=refresh_drives()
  aid,drive=drive_for(r,size,self.pool)
  if not drive_matches(drive.meta(r['id']),size,r['sha']):raise ValueError('Original indisponível ou alterado no Drive · '+f.name)
  path=self.root/(secrets.token_hex(10)+f.suffix)
  drive.download(r['id'],path,size,f.name,True)
  state.update(msg='Verificando temporário · '+f.name)
  pos=state['progress']
  if hash_copy(path,size,pos,pos)!=r['sha']:raise ValueError('Conteúdo divergente no download · '+f.name)
  self.paths[f]=path;self.downloads+=1
  return path

idleLabel=''
def idle_ok():
 if os.name!='nt' or not up.cfg.get('idle514') or state['busy'] or activeJob or state.get('closing') or up.working:return False
 try:
  last=(ctypes.c_uint32*2)(8,0)
  return bool(ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last)) and
    ((ctypes.windll.kernel32.GetTickCount()-last[1])&0xffffffff)>45000 and not engine.economical())
 except Exception:return False
def idle_loop():
 global idleLabel
 # No downloads in background. Stop decoding on input or low memory.
 engine.worker.idle=True;prepared=set()
 while True:
  time.sleep(8)
  if not idle_ok():continue
  with lock:
   pid=current;prefs=up.cfg.get('prefs') or defaults
   batch=[(source(f),f,stamps.get(f),cuts.get(f,prefs['fit'])) for f in files]
  for path,f,before,fit in batch:
   if not path or not before:continue
   key=repr((pid,f,before,fit,prefs,up.cfg.get('gpu514')))
   if key in prepared:continue
   def allowed():
    return idle_ok() and pid==current and up.cfg.get('prefs')==prefs
   if not allowed():break
   engine.worker.allowed=allowed
   try:
    def progress(t):
     global idleLabel
     idleLabel='Preparando análise · '+f.name
    if stamp(path) is None:continue
    engine.scan_cached(path,progress,fit,prefs['mode'],prefs.get('strength','off'),(str(f),before),None,gpu=up.cfg.get('gpu514',False))
    if len(prepared)>512:prepared.clear()
    prepared.add(key)
   except engine.Cancelled:break
   except Exception:prepared.add(key)
   finally:idleLabel=''

class StageClock:
 # Source seconds during analysis, normalized source frames during assembly.
 def __init__(self):
  self.phase=None;self.rate=None;self.skip=0
 def estimate(self,phase,pos,total):
  now=time.monotonic()-self.skip
  if self.phase!=phase or pos<self.pos:
   self.phase=phase;self.pos=pos;self.at=now;self.rate=None
  dt=now-self.at
  if dt>=2 and pos>self.pos:
   sample=(pos-self.pos)/dt
   self.rate=sample if self.rate is None else .7*self.rate+.3*sample
   self.pos=pos;self.at=now
  if total<=0:return ''
  if pos>=total:return ' · Concluindo '+phase+'…'
  if not self.rate:return ' · Estimando '+phase+'…'
  left=max(1,round((total-pos)/self.rate))
  return f' · ~{left//60} min {left%60} s de {phase} (sem downloads)'

# At most two recent snapshots in the private session directory.
def partial526(path,count):
 key=secrets.token_hex(10)
 dst=Path(scratch.name)/('live-'+key+'.mp4')
 shutil.copyfile(path,dst)
 state.update(partial526=dict(key=key,seconds=round(count/30,1)))
 clean_live526(2)

def clean_live526(keep=0):
 try:
  for path in sorted(Path(scratch.name).glob('live-*.mp4'),key=lambda x:x.stat().st_mtime_ns,reverse=True)[keep:]:
   try:path.unlink()
   except OSError:pass
 except OSError:pass

def work(options):
 global result
 try:
  clock=StageClock()
  def notify(a,b):state.update(progress=int(a),msg=b)
  notify.estimate=clock.estimate
  prev=preview_info()
  track=None if ai_panel()['stale'] else audio
  refresh=(options['quality']=='preview' and options['mode']=='motion'
           and options.get('strength') in ('balanced','strong','focus')
           and (prev or {}).get('selection')!=521
           and all(source(f) or drive_ready(f) for f in files))
  if options['quality']=='preview' and not refresh and reuse_preview(prev,track):return
  if any(not source(f) and not drive_ready(f) for f in files):
   raise ValueError('Localize os vídeos ausentes ou reconecte o Drive.')
  state.update(diagnostic522='Preparando análise…')
  pairs=pairs531()
  order,tails=render533(pairs)
  for pair in pairs.values():
   if pair.get('recovered533'):continue
   if stamp(Path(pair['path']))!=pair['stamp']:raise ValueError('Vídeo do celular ausente ou alterado. Reconecte a unidade ou vincule o celular novamente.')
  stats={'pairs531':pairs,'tails533':tails,'report':lambda text:state.update(diagnostic522=text)}
  art=projects[current].get('art534')
  if art and options.get('ending',4):
   if not stamp(Path(art)):raise ValueError('Localize o desenho final ou retire a imagem.')
   stats.update(art534=art,artKey534=(art,stamp(Path(art))))
  if options['quality']=='preview':
   stats.update(partial=partial526,previewCache=Path(scratch.name)/'parts526')
  if options['quality']=='full':options['captions']=caption_sheet(projects[current])
  inputs={f:source(f) for f in files}
  options['cuts']=dict(cuts)
  options['identities']=[(str(f),stamps.get(f)) for f in order]
  options['durations']=[meta.get(f,{}).get('duration',0) for f in order]
  options['render_gpu']=up.cfg.get('render517',False)
  options['gpu']=up.cfg.get('gpu514',False)
  saved=projects[current].get('preview') or {}
  if not refresh and saved.get('timeline')==timeline() and saved.get('ids') and not (projects[current].get('manual') and options['quality']=='preview'):
   options['frame_plan']=saved['ids']
   if saved.get('clock534'):stats['clock534']=saved['clock534']
  with tempfile.TemporaryDirectory(dir=scratch.name) as tmp:
   resolver=MediaResolver(inputs,Path(tmp));resolver.clock=clock
   result,count=engine.export(order,target(),audio=track,notify=notify,stats=stats,resolve=resolver,**options)
  if options['quality']=='full':
   with lock:
    projects[current].update(final525=str(result),finalStamp525=stamp(result))
    if options.get('captions'):projects[current]['burnedPath']=str(result)
    saveproject()
  if resolver.downloads:
   stats['downloads']=resolver.downloads
   engine.record(stats,f'Downloads e verificação incluídos nos tempos · {resolver.downloads} arquivos · {resolver.waited:.1f} s')
  if options['quality']=='preview':
   with lock:
    projects[current].update(basePreview=None,manual=[])
    projects[current]['preview']=dict(selection=521,clock534=stats.get('clock534'),sound=audio_id(track),ids=[row[:n] for row,n in zip(stats['ids'],stats['segments'])],path=str(result),stamp=stamp(result),timeline=timeline(),seconds=count/30,segments=stats.get('segments',[]))
    saveproject()
  detail=(" · Pausas cortadas: %d (%.1f s das gravações)"%(stats["cuts"],stats["removed"])) if "cuts" in stats else ""
  if stats.get('downloads'):detail+=' · Temporários do Drive liberados'
  if any('Gravação ' in line and ('Quick Sync' in line or 'D3D11VA' in line) for line in stats.get('diagnostics',[])):detail+=' · GPU na montagem'
  if stats.get('renderFallback'):detail+=' · CPU em gravações incompatíveis'
  if stats.get('hits'):engine.record(stats,f"Análises reutilizadas · {stats['hits']}")
  if stats.get('fallback'):detail+=' · Análise pela CPU'
  if stats.get('hits'):detail+=f" · Análises reutilizadas: {stats['hits']}"
  if stats.get('cachedFrames'):detail+=f" · {stats['cachedFrames']/30:.1f} s de prévia reutilizados"
  if options.get('frame_plan'):detail+=' · Quadros da prévia reutilizados'
  state.update(progress=100,msg=f'Pronto · {count/30:.1f} segundos · {result.name}{detail}')
 except engine.Cancelled:state.update(msg='Operação cancelada.',progress=0)
 except Exception as e:state.update(msg='Falha: '+str(e),progress=0)
 finally:
  with lock:
   state.pop('partial526',None);state.update(busy=False)
  clean_live526()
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
 strength=d.get('strength','off') if d['mode']=='motion' else 'off'
 if strength not in ('off','soft','balanced','strong','focus'):raise ValueError('Intensidade inválida.')
 return dict(**({'strength':strength} if strength!='off' else {}),seconds=max(10,min(60,int(d['seconds']))),ending=max(0,min(8,int(d['ending']))),mode=d['mode'],fit=d['fit'])
import hashlib,http.client,urllib.parse,shutil,tempfile
class CloudError(Exception):pass
# Single persistent upload queue. Keep the renderer and transfer state independent.
transfer=threading.local()
activeJob={}
def netcheck():
 if not getattr(transfer,'job',None):engine.check()
 elif state['busy']:time.sleep(.012)
def report(**kw):
 getattr(transfer,'job',state).update(kw)
def pump():
 if state['busy'] or activeJob or state.get('closing'):return
 pump_drive()
def summary(p):
 return dict(total=sum((c.get('stamp') or [0])[0] for c in p['clips']),driveCount=sum(bool(p.get('copies',{}).get(c['path'],{}).get('checked') and p['copies'][c['path']]['original']==c['stamp']) for c in p['clips']))
import ctypes,struct
catalog=up.STORE/'projetos.json'
icon=up.STORE/'icone.png'
defaults=dict(seconds=59,ending=4,strength='balanced',mode='motion',fit='center')
projects={};current='';links={};stamps={};revision=0
scratch=tempfile.TemporaryDirectory(prefix='Fanart_')
def protect(data,opening=False):
 if os.name!='nt':raise ValueError('Disponível no Windows.')
 class Blob(ctypes.Structure):
  _fields_=[('size',ctypes.c_uint32),('data',ctypes.c_void_p)]
 buf=ctypes.create_string_buffer(data)
 src=Blob(len(data),ctypes.addressof(buf));dst=Blob()
 api=ctypes.windll.crypt32
 fn=api.CryptUnprotectData if opening else api.CryptProtectData
 if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dst)):raise ValueError('Não consegui acessar a proteção do Windows.')
 try:return ctypes.string_at(dst.data,dst.size)
 finally:ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.data))
def stamp(f):
 try:
  s=f.stat();return [s.st_size,s.st_mtime_ns]
 except OSError:return None
# Personal desktop OAuth client. No account secrets go to the page or project.
def drive_file():return up.STORE/'drive.dpapi'
class DriveTransient(CloudError):pass
def google_http(host,method,path,body=None,headers=None):
 # One connection per worker. Never carry credentials between hosts.
 keep=host=='www.googleapis.com'
 conn=getattr(transfer,'https',None) if keep else None
 if conn is None:conn=http.client.HTTPSConnection(host,timeout=75)
 if keep:transfer.https=None
 try:
  conn.request(method,path,body,headers or {})
  res=conn.getresponse()
  raw=res.read(16*1024**2+1)
  result=res.status,{k.lower():v for k,v in res.getheaders()},raw
  if keep and not res.will_close and res.isclosed() and res.status<500:
   transfer.https=conn;conn=None
  return result
 finally:
  if conn:conn.close()
def drive_block():
 if engine.economical():return 4*1024**2
 if os.name=='nt':
  st=(ctypes.c_ulonglong*8)();st[0]=64
  if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)) and st[2]>3*1024**3:return 16*1024**2
 return 8*1024**2
def retry_delay(attempt):
 for _ in range(5*2**attempt):drive_check();time.sleep(.1)
def rate_text(start,sent,remaining):
 elapsed=time.monotonic()-start
 if sent<=0 or elapsed<.3:return ' · estimando…'
 rate=sent/elapsed;eta=round(remaining/rate)
 return f' · {rate/1e6:.2f} MB/s · ~{eta//60} min {eta%60} s'
def oauth_token(client,**params):
 params.update(client_id=client['client_id'],client_secret=client['client_secret'])
 status,_,raw=google_http('oauth2.googleapis.com','POST','/token',urllib.parse.urlencode(params),{'Content-Type':'application/x-www-form-urlencoded'})
 if status!=200:raise CloudError('Autorização recusada ou vencida. Conecte o Drive novamente.')
 return json.loads(raw)
def authorize_drive(path):
 try:
  config=json.loads(path.read_text(encoding='utf-8-sig'))['installed']
  client={k:config[k] for k in ('client_id','client_secret')}
  if not client['client_id'].endswith('.apps.googleusercontent.com'):raise ValueError()
 except Exception:raise CloudError('Selecione o JSON de um cliente OAuth para computador.')
 nonce=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(56);answer={}
 class Callback(BaseHTTPRequestHandler):
  def log_message(self,*a):pass
  def setup(self):
   self.request.settimeout(3);super().setup()
  def do_GET(self):
   u=urllib.parse.urlsplit(self.path);q=urllib.parse.parse_qs(u.query)
   if u.path!='/' or q.get('state')!=[nonce]:return self.send_error(403)
   answer.update(q);self.send_response(200);self.send_header('Content-Type','text/plain');self.end_headers()
   self.wfile.write(b'Volte ao editor para conferir a conexao. Pode fechar esta aba.')
 with ThreadingHTTPServer(('127.0.0.1',0),Callback) as listener:
  listener.timeout=.4;redirect='http://127.0.0.1:'+str(listener.server_port)+'/'
  challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
  params=dict(client_id=client['client_id'],redirect_uri=redirect,response_type='code',access_type='offline',prompt='select_account consent',scope='https://www.googleapis.com/auth/drive.file',state=nonce,code_challenge=challenge,code_challenge_method='S256')
  state.update(msg='Autorize o Google Drive no navegador.')
  webbrowser.open('https://accounts.google.com/o/oauth2/v2/auth?'+urllib.parse.urlencode(params))
  until=time.monotonic()+240
  while not answer and time.monotonic()<until:engine.check();listener.handle_request()
  if not answer.get('code'):raise CloudError('Conexão cancelada ou tempo esgotado.')
  result=oauth_token(client,code=answer['code'][0],redirect_uri=redirect,code_verifier=verifier,grant_type='authorization_code')
  client.update(refresh_token=result['refresh_token'])
  engine.check()
  aid,row,_=identify_drive(client)
  with lock:
   if aid in accounts and accounts[aid]['client']['client_id']!=client['client_id']:raise CloudError('Use o mesmo JSON da conexão original desta conta.')
   previous=accounts.get(aid)
   accounts[aid]=row
   try:commit_accounts()
   except Exception:
    if previous:accounts[aid]=previous
    else:accounts.pop(aid,None)
    raise
class Drive:
 fields='id,size,sha256Checksum,trashed'
 def __init__(self,client):
  self.client=client
  self.until=0
 def auth(self):
  if time.monotonic()>=self.until:
   data=oauth_token(self.client,grant_type='refresh_token',refresh_token=self.client['refresh_token'])
   self.authz='Bearer '+data['access_token'];self.until=time.monotonic()+int(data['expires_in'])-90
  return self.authz
 def call(self,method,path,data=None,**headers):
  for attempt in range(4):
   drive_check()
   try:
    s,h,b=google_http('www.googleapis.com',method,path,data,dict(headers,Authorization=self.auth()))
    if s==401 and attempt==0:self.until=0;continue
    if s==204 and method=='DELETE':return s,h,b
    if s in (200,201,206,308,404,410):return s,h,b
    if s not in (408,429,500,502,503,504):raise CloudError(f'Drive HTTP {s}. Confira a permissão e o espaço disponível.')
   except (OSError,http.client.HTTPException):pass
   if attempt==3 or (method!='GET' and not (method=='PUT' and not data)):
    raise DriveTransient('Conexão interrompida. Tente retomar a transferência.')
   retry_delay(attempt)
 def api(self,path,body=None):
  s,_,b=self.call('POST' if body else 'GET','/drive/v3/'+path,up.encode(body) if body else None,**{'Content-Type':'application/json'})
  if s==404:return {}
  if s!=200:raise CloudError('Resposta inesperada do Drive.')
  return json.loads(b)
 def folder(self,pid,name):
  query="trashed=false and mimeType='application/vnd.google-apps.folder' and appProperties has { key='dfProject' and value='"+pid+"' }"
  rows=self.api('files?'+urllib.parse.urlencode(dict(q=query,fields='files(id)')))['files']
  return rows[0]['id'] if rows else self.api('files?fields=id',dict(name='DesenhoFanart - '+name,mimeType='application/vnd.google-apps.folder',appProperties=dict(dfProject=pid)))['id']
 def meta(self,id):
  return self.api('files/'+urllib.parse.quote(id,safe='')+'?fields='+self.fields)
 def upload(self,f,size,digest,p,record):
  # Preallocate the ID so a lost final response cannot cause a duplicate.
  if record.get('id'):
   info=self.meta(record['id'])
   if info:
    if drive_matches(info,size,digest):return
    raise CloudError('Cópia alterada ou na lixeira do Drive. Confira o arquivo antes de continuar.')
  else:
   new_id=self.api('files/generateIds?count=1&space=drive')['ids'][0]
   with lock:record.update(id=new_id);saveproject()
  session=up.STORE/('sessao-'+hashlib.sha256(record['id'].encode()).hexdigest()+'.dpapi')
  offset=0;path=None
  if session.exists():
   path=protect(session.read_bytes(),True).decode()
   s,h,b=self.call('PUT',path,b'',**{'Content-Range':f'bytes */{size}'})
   if s in (404,410):path=None
   elif s==308:offset=drive_offset(h)
   else:return
  if not path:
   parent=self.folder(current,p['name'])
   s,h,b=self.call('POST','/upload/drive/v3/files?uploadType=resumable&fields=id',up.encode(dict(id=record['id'],name=f.name,parents=[parent])),**{'Content-Type':'application/json; charset=UTF-8','X-Upload-Content-Length':str(size),'X-Upload-Content-Type':'application/octet-stream'})
   u=urllib.parse.urlsplit(h['location'])
   if u.scheme!='https' or u.netloc!='www.googleapis.com' or not u.path.startswith('/upload/'):raise CloudError('Endereço de envio inesperado.')
   path=u.path+'?'+u.query;up.atomic(session,protect(path.encode()))
  began=time.monotonic();initial=offset;failures=0
  with f.open('rb') as fp:
   while offset<size:
    drive_check();fp.seek(offset);block=fp.read(min(drive_block(),size-offset))
    if not block:raise CloudError('Original incompleto.')
    end=offset+len(block)
    report(progress=10+int(88*offset/size),msg=f"Drive · {f.name} · {offset/size:.0%}"+rate_text(began,offset-initial,size-offset))
    try:
     s,h,b=self.call('PUT',path,block,**{'Content-Range':f'bytes {offset}-{end-1}/{size}','Content-Type':'application/octet-stream'})
    except DriveTransient:
     if failures>=3:raise
     retry_delay(failures);failures+=1
     # A dropped response may hide a successful write. Query before retrying.
     s,h,b=self.call('PUT',path,b'',**{'Content-Range':f'bytes */{size}'})
     if s==308 and drive_offset(h)==offset:continue
    finally:del block
    failures=0
    if s in (200,201):break
    if s!=308:
     session.unlink(missing_ok=True);raise CloudError('Sessão vencida. Clique em enviar novamente.')
    new=drive_offset(h)
    if not offset<new<=end:raise CloudError('Drive não confirmou o bloco. Tente retomar.')
    offset=new
  if drive_matches(self.meta(record['id']),size,digest):session.unlink(missing_ok=True)
 def download(self,id,tmp,size,label='Drive',temporary=False):
  with tmp.open('ab') as out:
   began=time.monotonic();initial=out.tell()
   while out.tell()<size:
    start=out.tell();end=min(size,start+drive_block())-1
    s,h,b=self.call('GET','/drive/v3/files/'+urllib.parse.quote(id,safe='')+'?alt=media',Range=f'bytes={start}-{end}')
    if s!=206 or h.get('content-range')!=f'bytes {start}-{end}/{size}' or len(b)!=end-start+1:raise CloudError('Download incompleto. Tente recuperar novamente.')
    out.write(b);del b
    done=out.tell()
    state.update(msg=f'Baixando · {label} · {done/size:.0%}'+rate_text(began,done-initial,size-done))
    if not temporary:state.update(progress=int(80*done/size))
def drive_offset(h):
 return int(h['range'].split('-')[-1])+1 if h.get('range') else 0
def drive_matches(info,size,digest):
 return bool(info and not info.get('trashed') and info.get('sha256Checksum')==digest and int(info.get('size',0))==size)
# Keep credentials under Windows user protection, never in project metadata.
accounts={}
drivePause=threading.Event()
def load_accounts():
 if accounts or not drive_file().exists():return
 saved=json.loads(protect(drive_file().read_bytes(),True))
 if 'profiles' in saved:accounts.update(saved['profiles'])
 else:accounts['legacy']=dict(client=saved,label='Drive da v0.5.12')
 for row in accounts.values():row['status']='Atualize o espaço'
def commit_accounts():
 if accounts:up.atomic(drive_file(),protect(up.encode(dict(profiles=accounts))))
 else:drive_file().unlink(missing_ok=True)
def drive_check():
 if getattr(transfer,'job',None):
  if drivePause.is_set():raise engine.Cancelled()
  netcheck()
 else:engine.check()
def identify_drive(client):
 d=Drive(client)
 info=d.api('about?fields=user(permissionId,emailAddress,displayName),storageQuota')
 user=info['user'];quota=info['storageQuota']
 aid=hashlib.sha256(user['permissionId'].encode()).hexdigest()
 limit=int(quota.get('limit',0));used=int(quota.get('usage',0))
 row=dict(client=client,label=user.get('emailAddress') or user.get('displayName') or 'Drive '+aid[:6],limit=limit,used=used,status='' if limit else 'Cota indisponível')
 return aid,row,d
def refresh_drives():
 pool={}
 for old,item in list(accounts.items()):
  try:
   aid,row,client=identify_drive(item['client'])
   if old not in ('legacy',aid):raise CloudError('Conta diferente.')
   with lock:
    if old=='legacy':
     accounts.pop(old,None)
     if aid in accounts:continue
    accounts[aid]=row;pool[aid]=client
  except engine.Cancelled:raise
  except Exception:
   with lock:item['status']='Indisponível · reconecte'
 with lock:commit_accounts()
 return pool
def drive_for(r,size,pool):
 aid=r.get('account')
 if aid:
  if aid not in pool:raise CloudError('Reconecte o Drive original deste vídeo.')
  return aid,pool[aid]
 if r.get('id'):
  for key,d in pool.items():
   if drive_matches(d.meta(r['id']),size,r.get('sha')):return key,d
  if r.get('checked'):raise CloudError('Cópia antiga não localizada. Confira a conta original.')
  # An unfinished legacy session cannot be attributed safely.
  r.pop('id',None)
 candidates=[(accounts[k]['limit']-accounts[k]['used'],k) for k in pool if accounts[k]['limit']-accounts[k]['used']>=size]
 if not candidates:raise CloudError('Nenhuma conta disponível com espaço para este vídeo inteiro. Atualize o espaço ou conecte outra conta.')
 aid=max(candidates)[1]
 return aid,pool[aid]
def drive_auto():return bool(accounts and up.cfg.get('driveAuto',True))
def queue_drive(f,manual=False):
 if not stamps.get(f):return
 r=archive_record(f) or dict(original=stamps[f])
 projects[current].setdefault('copies',{})[str(f)]=r
 r.update(pending=True,manualDrive=manual,driveError='')
def drive_status(f):
 r=archive_record(f)
 if activeJob.get('drive') and activeJob.get('path')==str(f):
  v=activeJob['progress'];return dict(label=f'Drive · {v}%',tone='live',pct=v)
 if r.get('driveError'):return dict(label='Drive · '+r['driveError'],tone='bad')
 if r.get('pending'):return dict(label='Drive · na fila' if accounts and (drive_auto() or r.get('manualDrive')) else 'Drive · pausado',tone='wait')
 if r.get('checked'):
  item=accounts.get(r.get('account'))
  return dict(label='Drive conferido no envio · '+(item['label'] if item else 'reconecte a conta'),tone='ok' if item else 'wait')
def pump_drive():
 if not accounts:return False
 for f in sorted(files,key=lambda x:(stamps.get(x) or [0])[0],reverse=True):
  r=archive_record(f)
  if not r.get('pending') or r.get('driveError') or not (drive_auto() or r.get('manualDrive')):continue
  drivePause.clear()
  activeJob.update(id=secrets.token_hex(8),drive=True,path=str(f),pid=current,progress=0,msg='Consultando contas do Drive…')
  threading.Thread(target=drive_worker,args=(f,source(f),projects[current],r),daemon=True).start()
  return True
 return False
def drive_worker(f,src,p,r):
 transfer.job=activeJob
 error=''
 try:
  size=r['original'][0];pool=refresh_drives()
  if not pool:raise CloudError('Nenhum Drive acessível. Verifique a conexão e as autorizações.')
  aid,d=drive_for(r,size,pool)
  with lock:
   r['account']=aid;saveproject()
  if r.get('checked'):
   if drive_matches(d.meta(r['id']),size,r['sha']):return
   with lock:r['checked']=False
   raise CloudError('Cópia ausente ou alterada no Drive. Confira a lixeira e mantenha o original.')
  if not src or not stamp(src):raise CloudError('Reconecte o original.')
  before=stamp(src)
  if src==f and before!=r['original']:raise CloudError('Original alterado.')
  report(msg='Conferindo · '+f.name)
  digest=hash_copy(src,size,0,10)
  if digest!=r.get('sha',digest) or stamp(src)!=before:raise CloudError('O original mudou. Confira o arquivo.')
  with lock:r['sha']=digest;saveproject()
  d.upload(src,size,digest,p,r)
  report(msg='Verificando no Drive · '+f.name,progress=99)
  if not drive_matches(d.meta(r['id']),size,digest) or stamp(src)!=before:raise CloudError('Drive sem confirmação de integridade. Mantenha o original.')
  with lock:
   r['checked']=True
   accounts[aid]['used']+=size
  try:
   quota=d.api('about?fields=storageQuota')['storageQuota']
   with lock:accounts[aid]['used']=int(quota.get('usage',0))
  except Exception:pass
 except engine.Cancelled:error='Pausado · use Enviar ou retomar'
 except CloudError as exc:error=str(exc)
 except Exception:error='Falha no Drive. Confira sua conexão e use Enviar ou retomar.'
 finally:
  with lock:
   r.update(pending=False,driveError=error)
   try:saveproject()
   except OSError:state.update(msg='Falha ao salvar o projeto. Mantenha os originais.')
   activeJob.clear();pump()

def archive_dir():return Path.home()/'Videos'/'DesenhoFanart'/current
def archive_record(f):
 r=projects.get(current,{}).get('copies',{}).get(str(f),{})
 return r if r.get('original')==stamps.get(f) else {}
def durable(f):
 r=archive_record(f)
 if r.get('pc') and stamp(Path(r['pc']))==r.get('stored') and r.get('stored'):return Path(r['pc'])
def archive_panel():
 profiles=[dict(id=k,label=v['label'],used=v.get('used',0),limit=v.get('limit',0),status=v.get('status','')) for k,v in accounts.items()]
 return dict(auth=bool(accounts),profiles=profiles,automatic=drive_auto(),rows=[dict(pc=bool(durable(f)),drive=bool(archive_record(f).get('checked')),status=drive_status(f)) for f in files])
def hash_copy(f,size,start,end,out=None):
 h=hashlib.sha256()
 with f.open('rb') as fp:
  while b:=fp.read(1024**2):
   drive_check();h.update(b)
   if out:
    # Hash the entire source, appending only bytes beyond the saved prefix.
    skip=out.tell()-(fp.tell()-len(b))
    if skip<len(b):out.write(b[max(0,skip):])
   report(progress=start+int((end-start)*fp.tell()/size))
  if fp.tell()!=size:raise CloudError('Tamanho incorreto. Mantenha o original.')
 return h.hexdigest()
def local_archive(f,src,r,size,drive=None):
 base=archive_dir();base.mkdir(parents=True,exist_ok=True)
 if os.name=='nt' and ctypes.windll.kernel32.GetDriveTypeW(str(base.resolve().anchor))!=3:raise CloudError('A pasta Vídeos precisa estar em um disco local fixo.')
 key=hashlib.sha256(up.encode([str(f),stamps[f]])).hexdigest()[:16]
 dst=base/(key+'-'+f.name);tmp=base/(key+('.download' if drive else '.partial'))
 if dst.exists():dst=base/(secrets.token_hex(8)+'-'+f.name)
 if tmp.exists() and tmp.stat().st_size>size:raise CloudError('Confira a cópia parcial em Vídeos.')
 if shutil.disk_usage(base).free<size-(stamp(tmp) or [0])[0]+2*1024**3:raise CloudError('Espaço insuficiente em Vídeos. Reserve mais 2 GB livres.')
 if drive:
  if not drive_matches(drive.meta(r['id']),size,r['sha']):raise CloudError('Cópia no Drive indisponível ou alterada.')
  drive.download(r['id'],tmp,size,f.name);digest=r['sha']
 else:
  with tmp.open('ab') as out:
   digest=hash_copy(src,size,0,70,out);out.flush();os.fsync(out.fileno())
  if stamp(src)!=stamps[f] and src==f:raise CloudError('Original alterado.')
  if r.get('sha',digest)!=digest:raise CloudError('Vídeo diferente da cópia anterior.')
 state.update(msg='Conferindo cópia no PC · '+f.name)
 if hash_copy(tmp,size,80,99)!=digest:
  tmp.unlink();raise CloudError('Cópia divergente. Repita o processo com o original.')
 tmp.rename(dst);r.update(sha=digest,pc=str(dst),stored=stamp(dst))
 if meta.get(f,{}).get('error'):
  inspect(dst);meta[f]=meta.pop(dst)
def archive_work(op,path):
 try:
  if op=='driveAuth':
   authorize_drive(path);state.update(msg='Drive conectado neste usuário do Windows.',progress=100);return
  pool=refresh_drives() if op!='pcCopy' else {}
  if op=='driveRefresh':
   state.update(msg=f'{len(pool)} de {len(accounts)} contas disponíveis.',progress=100);return
  p=projects[current];done=0
  for i,f in enumerate(files):
   engine.check()
   state.update(progress=0,msg=f'{i+1}/{len(files)} · {f.name}')
   src=durable(f) or source(f)
   r=archive_record(f) or dict(original=stamps[f])
   p.setdefault('copies',{})[str(f)]=r
   if not stamps[f] or not stamps[f][0]:raise CloudError('Localize o original.')
   size=stamps[f][0]
   if op=='driveRestore':
    if src or not r.get('checked'):continue
    aid,drive=drive_for(r,size,pool)
    r['account']=aid
    local_archive(f,None,r,size,drive)
   elif op=='pcCopy':
    if durable(f):continue
    if not src:raise CloudError('Reconecte o pendrive ou recupere pelo Drive.')
    local_archive(f,src,r,size)
   saveproject();done+=1
  state.update(progress=100,msg=(f'{done} cópia(s) conferida(s). Guarde outro backup.' if done else 'Nenhuma gravação pendente para esta ação.'))
 except engine.Cancelled:state.update(msg='Pausado. Use o mesmo botão para retomar.')
 except CloudError as exc:state.update(msg=str(exc))
 except Exception:state.update(msg='Falha na cópia. Confira espaço, conexão e autorização. Repita para retomar.')
 finally:
  with lock:state.update(busy=False)
def archive_start(op,d):
 if op=='drivePause':
  if activeJob.get('drive'):drivePause.set()
  for f in files:
   r=archive_record(f)
   if r.get('pending'):r.update(pending=False,driveError='Pausado · use Enviar ou retomar')
  saveproject();return
 if activeJob:raise ValueError('Aguarde a transferência atual ou pause o Drive.')
 if op=='driveAuto':
  up.save(driveAuto=bool(d.get('enabled')));return
 if op=='driveSend':
  if not accounts or not files:raise ValueError('Conecte uma conta e adicione vídeos.')
  for f in files:queue_drive(f,True)
  saveproject();state.update(msg='Fila do Drive atualizada. Guarde os originais.');return
 if op=='driveForget':
  if d.get('id') in accounts:
   accounts.pop(d['id']);commit_accounts()
  state.update(msg='Autorização removida deste PC. Os arquivos permanecem no Drive.');return
 if op=='pcOpen':
  archive_dir().mkdir(parents=True,exist_ok=True);os.startfile(str(archive_dir()));return
 path=None
 if op=='driveAuth':
  if not accounts and drive_file().exists():raise ValueError('Não foi possível ler as autorizações. Confira o usuário do Windows.')
  chosen=pick('google')
  if not chosen:return
  path=chosen[0]
 elif op!='driveRefresh' and not files:raise ValueError('Adicione vídeos ao projeto primeiro.')
 engine.stop.clear();state.update(taskKind='cloud',taskLabel='Cópia no PC' if op=='pcCopy' else 'Google Drive',busy=True,progress=0,msg='Preparando…')
 threading.Thread(target=archive_work,args=(op,path)).start()

def source(f):
 if local:=durable(f):return local
 s=stamp(f)
 if s and s==stamps.get(f):return f
def cache_thumb(raw):
 key=hashlib.sha256(raw).hexdigest()
 path=up.STORE/'miniaturas'/(key+'.jpg')
 try:
  if not path.exists():up.atomic(path,raw)
  return key
 except OSError:return ''
def cover(pr):
 return next((c['thumb'] for c in reversed(pr.get('clips',[])) if c.get('thumb')),'')
def saveproject():
 if not current:return
 p=projects[current]
 p.update(prefs=up.cfg.get('prefs') or defaults,audio=str(audio or ''),folder=str(folder or ''),
  clips=[dict(path=str(f),thumb=meta.get(f,{}).get('thumb',''),rect=cuts.get(f),remote=links.get(f),stamp=stamps.get(f)) for f in files])
 data=up.encode(dict(active=current,items=projects))
 if catalog.exists():
  previous=catalog.read_bytes()
  if previous==data:return
  try:json.loads(previous)
  except ValueError:pass
  else:up.atomic(catalog.with_suffix('.bak'),previous)
 up.atomic(catalog,data)
def activate(id):
 global current,audio,folder,result,revision
 p=projects[id]
 current=id;revision+=1;result=None;state.pop('report530',None)
 audio=Path(p['audio']) if p.get('audio') else None
 folder=Path(p['folder']) if p.get('folder') else None
 up.save(prefs=p.get('prefs') or defaults)
 files.clear();cuts.clear();stamps.clear();links.clear();meta.clear();images.clear()
 for clip in p.get('clips',[]):
  f=Path(clip['path']);files.append(f);stamps[f]=clip['stamp']
  if clip.get('remote'):links[f]=clip['remote']
  if clip['rect']:cuts[f]=clip['rect']
  meta[f]=dict(error=True,thumb=clip.get('thumb',''))
  actual=source(f)
  if actual:
   inspect(actual)
   if actual!=f:meta[f]=meta.pop(actual)
 state.update(msg='',progress=0)
def newproject(name,prefs=None,digital=False):
 ident=secrets.token_hex(8)
 projects[ident]=dict(name=name,finished=False,digital528=digital,prefs=prefs or defaults,clips=[],**voice_defaults())
 activate(ident)
def boot():
 try:load_accounts()
 except Exception:state.update(msg='Não foi possível abrir as contas protegidas do Drive.')
 if catalog.exists():
  try:doc=json.loads(catalog.read_bytes())
  except (ValueError,OSError):
   doc=json.loads(catalog.with_suffix('.bak').read_bytes())
   state.update(msg='Biblioteca recuperada da última cópia.')
  projects.update(doc['items'])
  for item in projects.values():
   item.setdefault('digital528',bool(item.get('signals531') or item.get('capture529')))
   # Keep prior WAVs and scripts usable without requiring another generation.
   if isinstance(item.get('direction518'),list) and len(item['direction518'])==2:
    item['direction518']=['voz',item['direction518'][1]]
   for field in ('delivery','pause','effect','level','classic512'):item.pop(field,None)
  activate(doc['active'])
 else:newproject('Meu desenho',up.cfg.get('prefs'))
 saveproject()
def replaceclip(i,f):
 old=files[i]
 if old!=f and any(Path(v['path'])==old for v in recovered533().values()):raise ValueError('Desvincule o par antes de trocar o caminho da câmera.')
 if old!=f and f in files:raise ValueError('Arquivo já adicionado.')
 if old in links:
  h=hashlib.sha256()
  with f.open('rb') as fp:
   while b:=fp.read(1024**2):h.update(b)
  if h.hexdigest()!=links[old]['key'].split('/')[-2]:raise ValueError('O vídeo escolhido difere da cópia verificada.')
  links[f]=links.pop(old)
 if signalinfo531(old) and old!=f:
  if stamp(f)[0]!=stamps[old][0]:raise ValueError('Localize a captura original para manter a sincronização.')
  record=projects[current]['signals531'].pop(str(old));record['stamp']=stamp(f)
  projects[current]['signals531'][str(f)]=record
 if old in cuts:cuts[f]=cuts.pop(old)
 files[i]=f;stamps[f]=stamp(f);inspect(f)
def target():
 if folder and folder.is_dir():return folder
 if files and source(files[0])==files[0]:return files[0].parent
 out=up.STORE/'Exportados';out.mkdir(parents=True,exist_ok=True);return out
# Transparent dragon packaged with the signed editor.
# Pre-rendered transparent sizes, with simpler silhouettes through 32 px.
DRAGON = {
 16:tuple(map(base64.b64decode,['iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAACXBIWXMAAAPoAAAD6AG1e1JrAAABaklEQVQ4jZ3Sz4uNcRQG8I9ZkB87WUmNFSXsrFiIGiVZkBRFUi4lNCXZsNL8AxJlpJAVdsyCLDRJdmY0NbIg+RFXITQ1zXTqufV2p8nNU299z3nPec45zznMjwV4iV2x+3ALD/SI9ZgMUeEcnmFxrwQHUrGwDp+xspfErbiDJ3iFUfzFBDY14uq9sWOcSdIOfMAhnMYv7MFS7MUn9ONI/l3sEAwl8XuSCydwAwsbVW+nm4d4isFm228wgsNYlAo38RibEzeMUziKj92aHMQ7fA3JYEj2Yxn24Rveo50tzcGWjDGSdltZ3c8k78bqCFzirmkmtxJ4GRviW4FVOIb7jdi+jDLecRTTNGbyPcdY3lP4jbsZZQ7O4k/UvYcXDaLRjLUW1/AWA90E7ahZilebj3AVO6ND6VFbKWzPeZcuVex1OX+E4Auu4zguRe2yl3QVrLvYlgNbXo46iGIuwU7iCi40hPwnzmcD/4VZsp5Z/gY4WVAAAAAASUVORK5CYII=', 'iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAACXBIWXMAAAPoAAAD6AG1e1JrAAABgElEQVQ4jY3Sy0uWURAG8DcXRZddtIrAVgph7VzVQgoUIlwUEhQYEaRCVAgRbnIl/gMSBimCRatqpy6KFiER7boQFC6U6EIpVKQI8YuB+fDwpdYL5+XMnGeemXlmKlQbnC14gRNpN2ASD0tctQlBC94lUdjX8RTb/5fgTGaM+wF8xt56XLVOYBvu4jFeYhYreIvWAhf3QzXjagZ14AO6cQU/cRI7cQqf0Ijz+TZYIxjOwKUMDl8fxrG1yHonq5nCE/SXZb/HDM5hW2aYwCMcTtwYLuMCPoYmVcF+FvP4miT9SXIau9CFb1jAYk6pqhfwSLYxk+X25Oh+ZHAn9qfAIW5TGdyTwBEcTN8e7MNFPCiwDdnK65qjCb+tfc/wKu+r+IV72cpfe3ANy6nufTwviGazrWbcwhza6wkWc8NC8ShzGqM4njqEHjGVwB7L9Q5dItmbcH5Pgi+4jV4Mpdph76grO/biaC7Y7nDEQgRzCHYJN3GjEHLTE7+BnMA/weudP3RKVyvloddLAAAAAElFTkSuQmCC'])),
 20:tuple(map(base64.b64decode,['iVBORw0KGgoAAAANSUhEUgAAABQAAAAUCAYAAACNiR0NAAAACXBIWXMAAAPoAAAD6AG1e1JrAAAB6UlEQVQ4jZ3UWYiNcRgG8F/GNHGBbFlqkhLuMU0USdlyQS6IC0qUC/sSZZcsJe4sF1LuMGUpocgSZZcsJXuylnAhhdFb79FxfEcz89RX5/+e7/8uz/O8Hy3DJYypiK3GRdRoJYbgWkVsBm6jszZgBdaWnQfiJfppI3Zgdv6uw2nMbG2SvtiNMziPg7iMd/iCQ+hecWcSOpUHjqE+k73AQgzFOnzGuHyvJgWJAu3yvBS/0FhK1h7fM9FVLC4rtBmrCqa4gBN4hCN5b0Tpz6j0DA24k50FhuN6WmZahXW24gAGoCdeV6o+F7fQhEUZCzFu5ojbsaDs/RBnCuZkl/OKxAieTuENlmFYcvgJE8roWZ/ePI6vBab/Cz3wEGdT5V0YnVvxFh/wHN1Qi5V5DpX/QXDxAMurFKtLAaYXbNO95PUPpuIHmvP5iP4YiSXJY3D4KjsrKtZQOnTFjbJkzTne09zZn+m7MPh77MmRCzE+q8blu9l2bMk3XMntCAr6oDc6YA2eYFRRwnPptyB1W3YSFjqM/algbM39TFhCY/LWhPnYhL3SyPX5EdiQ9niMiWmZk1k01K9ELSZjS6rdK4JHMTZ53JmOjxUMLwYFswo+BP9FbEXsazm6oCP2YWO1LaiGwTl/EQYlny3Gb0ylc8s9i3wgAAAAAElFTkSuQmCC', 'iVBORw0KGgoAAAANSUhEUgAAABQAAAAUCAYAAACNiR0NAAAACXBIWXMAAAPoAAAD6AG1e1JrAAACAUlEQVQ4jY3UWaiNURQH8JPrduMB4cpQNynhHbcbRVKm7gN5IB4oUR7MQ5RZMpR4MzxIecMtQwlFhiizZCiZk7GEByn8tGudfE771PfVdzp77bX/a6//+v+/Ciol3isYXxNbi8toKMbLgA3HjZrYLNxF99r8MoCrsL6wHoLXGJjLr5QA3IW58b8JZzG7Xn6lzsYA7MU5XMRhXMUHfMMR9K45045uxcAJtATYKyzGCGzAV0yMvIYYSCrQKdbL8QdtVbDO+BlA17G0UGgr1mS6uIRTeIJjcW50dTNVeoFW3Iubpfgo3AzJzKiRznYcwmD0wds09WLF+biDDiyJWBrG7WhxJxYV8tNwpmFe3HJBbiiJpzN4hxUYGRx+weQCPRtDmyfxvXjz3ISb8RjnY8p7MC5c8R6f8BK90IjVsW7PASYuHmFlHTk1xQBmZtz0IPFaDE7HL/+ezxiEMVgWPCYO38TNcsVaq4ueuOX/J7X3PDz7O3SXBP4R+6LlSs4pk6JqOnw/5JBc8gPXwh2Jgv7ohy5Yh2cYmwO8EHpLpO6ImyQJHcXBmGByzcMArB5uC946sBBbsL8SQm6Jj8CmkMdTTAnJnI6izZkWGzEV22LafVPwOCYEj7tD8cmCSYuJgjmZD0HdN/0kVyS/Fjd6oCsOYHPVBWUBh0X/uYShwWcpsJT3F4s0H2Zw50wmAAAAAElFTkSuQmCC'])),
 24:tuple(map(base64.b64decode,['iVBORw0KGgoAAAANSUhEUgAAABgAAAAYCAYAAADgdz34AAAACXBIWXMAAAPoAAAD6AG1e1JrAAAChUlEQVRIia3VXahXVRAF8J+aIJooJT1EIWLkg5g9hFAEBRWmRCBIgUYaROaD+SJBIfRF9lREpV6FQA0/UjIyRMgwwchEMBDSUlAzCUHFPrRQS2NiXTkd/3+5XF2wOefsvWf27Flr5tB3DMIBPN1h7WUcx22uAU/gMAa35mfjNO52jViBN1tzE3EGj7gO2IfHGt91k+/xquuE/Ym0HN+HHhzskLI+42YsTeQ1jmB5nify/BtLcGPLdihexMDm5DNRQ6/zn/EJpmRsx3nMwYDsG40d2NDwMwLbcAm3Nw/oyWRPDDa2oipHr3S46SicxEt4I++b8Q/uaG78EGuwDr/h0cbaTTEYnXoY1jpkddK2LjzdhT8xpLnpKRyKs31JS2E4zuJiDliFn1wp4dfzXnx8Fb7+h0HJ+THswqeZr3y/hu8iybrZ/FaKKvrnkqLi7ssOxF929njyfyK5nJpRUZ3D8w11jMHucLYyHL7XVk8nDA2pR5OuKqj3c/ihELk/Mt0TTgbkFr9jWVLbEcMiye0dyCzcgHsxIzca11ofG9vqWw+2jUsBvzSkthgTugRSfGzpslYpmod3m5N1xQvJY3OsxQJ8ncZ2KdGVlBfqI+5MHZxrOf8rjsr5zsyV/B7C2xHCtnZBtXE//sjGM4l4blrHWXyTvnMsaroV48NFtYUP8CtmdjtgQ6Pllt6/xY9YhE2Yhr3R9bMJZnLLx7RwV1KehYdj/x8Hu/K3GomtqeS3QuBHWI8XUq2n8ECXQEekWZa/HxL4pFr4IsVTff2zRFjt4OMYrE6qPu/vP/eddNBe3JOSX59RRfNkiJzenwN6q7MbbgkvpaKrqqUbqlqrqEoV3VDE9cv5vxvupyTAX8ciAAAAAElFTkSuQmCC', 'iVBORw0KGgoAAAANSUhEUgAAABgAAAAYCAYAAADgdz34AAAACXBIWXMAAAPoAAAD6AG1e1JrAAACnElEQVRIiZ3VW6hVVRQG4GMmiBeMjB6ikFDyISwfIiiCgopUIhCkQKMLSOmD9hJBEXSjeioi7aIQqGGaklEhQUUKiSmCQpBX0DSJwKLyUmTZF0P/DcvlXqdzWjBZa885x+3//zH2AAaGuEZiPx7oc/YUfsSV7bOhOh/AvTiEUa39h/ALpvezG06AFXixtXc9TuLOLrvhBNiNuxu/q5Jv8exgdsMJsCeZluOb8TYO9IFsyAEm4q1kXus7LM/7WN5/402Ma9mOwRO4qLn5cNTQc/49PsDMrM04jUcxIvcm4Susb/iZgC+de65qBqiS5V0GG1pZlaNn+lR6GX7Ck3gh3xtxBlOaF9/Be1iL3zCjcXZpDCalH8a2gqwObGvD03X4HaObl+7HwTjbHVgGMB6n8E8CrMLhPhJ+Pt/Fx6bwdR7JI4P5UWzHh9kvvJ/DrkiyKnusBVFl/0ggKu6+6BHfxrOc3RP8jwXLWVmV1Z9YUOrI/auxI5ytDIevN847ZTompB4JXNVQSxL8YIjcE5nuDCcjUsVxLAu0fQOMjSQ39yGz1sW4CXNT0dTW+eTY1ty6rW1cCvihIbU3MK2jyuLj046zgmgRXmvj/5cLnzV4HFsy2CS7kvLT/zVieh/XpA+q5ObzRxyV86+zV/K7Ha9ECNW1UwYLcAtO5OLJZLwwo+MUtmbuHI2arsC14aLGwlL8inldAdY3Rm7pfRv24SV8jNn4Jrqen2TuajmaHe5Kyg/ijtif5WB7/q0uwefp5JdD4LtYh8Xp1p9xawccEzIsy9/eJH5jHXyW5qm5/lEyrHHwfgxWB6pP+v3nDoXkVzNBe5s3pOXXZVXT3Bci5/yfAL3u7Lp0eXgpFXWqZbAA1a3VVKWKrotF3LCdl+2/kmdgzZjXU9wAAAAASUVORK5CYII='])),
 32:tuple(map(base64.b64decode,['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'])),
 40:tuple(map(base64.b64decode,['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'])),
 48:tuple(map(base64.b64decode,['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'])),
 64:tuple(map(base64.b64decode,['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'])),
 128:tuple(map(base64.b64decode,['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'])),
 256:tuple(map(base64.b64decode,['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'])),
}

def custom_icon():
 return up.cfg.get('custom_icon_047',False) and icon.is_file()

def appicon(dark,size=256):
 return icon.read_bytes() if custom_icon() else DRAGON[size][bool(dark)]

def icon_file(layers):
 offset=6+16*len(layers)
 table=struct.pack('<HHH',0,1,len(layers))
 for size,png in layers.items():
  table+=struct.pack('<BBBBHHII',size%256,size%256,0,0,1,32,len(png),offset)
  offset+=len(png)
 return table+b''.join(layers.values())

def chooseicon():
 sel=pick('icon')
 if not sel:return
 png=sp.check_output([engine.FF,'-nostdin','-v','error','-i',str(sel[0]),'-frames:v','1','-vf','scale=256:256:force_original_aspect_ratio=decrease,format=rgba,pad=256:256:(ow-iw)/2:(oh-ih)/2:color=black@0','-c:v','png','-f','image2pipe','-'],timeout=20,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 if not png.startswith(b'\x89PNG'):raise ValueError('Escolha outra imagem.')
 up.atomic(icon,png)
 up.save(custom_icon_047=True)
 up.atomic(icon.with_suffix('.ico'),struct.pack('<HHHBBBBHHII',0,1,1,0,0,0,0,1,32,len(png),22)+png)
 state.update(msg='Ícone salvo. Reabra a janela para aplicar.')
def window_launcher():
 exe=up.BASE/'pythonw.exe'
 # Preserve the portable launcher's thread limit before importing NumPy.
 code="import os,sys,runpy;os.environ['OPENBLAS_NUM_THREADS']='1';runpy.run_path(sys.argv[1],run_name='__main__')"
 args=sp.list2cmdline(['-c',code,str(up.BASE/'start.py')])
 return exe,args

def shortcut():
 exe,args=window_launcher()
 if not exe.is_file():raise ValueError('pythonw.exe ausente. Confira a pasta app.')
 cmd="""$ErrorActionPreference='Stop'
 $desktop=[Environment]::GetFolderPath('DesktopDirectory')
 if(!$desktop){throw 'Desktop unavailable'}
 $shell=New-Object -ComObject WScript.Shell
 foreach($name in @('DesenhoFanart.lnk','DesenhoFanart - Editor.lnk')){
  $file=Join-Path $desktop $name
  $exists=Test-Path -LiteralPath $file
  $s=$shell.CreateShortcut($file)
  if($exists -and !(($s.TargetPath -eq $env:FANOLD -and !$s.Arguments) -or
    ($s.TargetPath -eq $env:FANSTART -and $s.Arguments -eq $env:FANARGS))){continue}
  $s.TargetPath=$env:FANSTART
  $s.Arguments=$env:FANARGS
  $s.WorkingDirectory=$env:FANROOT
  $s.IconLocation=$env:FANICO+',0'
  $s.Description='DesenhoFanart'
  $s.Save()
  if(!(Test-Path -LiteralPath $file)){throw 'Shortcut unavailable'}
  exit 0
 }
 exit 2"""
 ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
 env=dict(os.environ,FANSTART=str(exe),FANARGS=args,FANROOT=str(up.BASE.parent),
          FANOLD=str(up.BASE.parent/'Abrir.bat'),FANICO=str(task_icon()))
 sp.run([str(ps),'-NoProfile','-NonInteractive','-Command',cmd],check=True,timeout=20,
        creationflags=sp.CREATE_NO_WINDOW,env=env)
 up.atomic(up.STORE/'atalho-047.txt',str(exe).encode())
 state.update(msg='Atalho DesenhoFanart disponível na Área de Trabalho.')

def install_shortcut():
 if os.name!='nt':return
 marker=up.STORE/'atalho-047.txt'
 try:
  if marker.exists() and marker.read_bytes()==str(window_launcher()[0]).encode():return
  shortcut()
 except Exception:
  state.update(msg='Não foi possível criar o atalho. Tente em Meus projetos → Personalizar ícone.')

# Optional narration. Only a registered, unchanged local preview can supply images.
import io,wave
ai_key=''
ai_sample=None
ai_vault=up.STORE/'gemini.dpapi'
voices=('Puck','Kore','Charon','Aoede','Achird','Zubenelgenubi','Sadachbia','Sulafat')
def profile(data):
 d=data or {}
 def choice(k,options,default):
  return d.get(k) if d.get(k) in options else default
 return dict(speed=max(90,min(130,int(d.get('speed',100)))),
  gaps=choice('gaps',('Naturais','Reduzidas','Mínimas'),'Reduzidas'),
  feel=choice('feel',('Sutil','Equilibrada','Marcante'),'Equilibrada'))
def voice_defaults():
 d=up.cfg.get('voice520',up.cfg.get('narration519',{}))
 return dict(director=profile(d.get('director')),tail=d.get('tail',2),voice=up.cfg.get('favorite','Puck'))
def delivery(p):
 return ['voz',profile(p.get('director'))['feel']]
def treatment(p):
 v=profile(p.get('director'))
 return [v['speed'],v['gaps']]
def style_for(p):
 _,feel=delivery(p)
 emphasis={'Sutil':'Pouca variação de tom, quase confidencial.','Equilibrada':'Varie a entonação como numa conversa.','Marcante':'Destaque palavras importantes com emoção, sem teatralizar.'}
 return 'Português brasileiro coloquial. Fala fluida, conecte as frases, sem pausas longas ou cadência de locutor. '+emphasis[feel]
def timeline():
 data=[up.cfg.get('prefs') or defaults,[[str(f),stamps.get(f),cuts.get(f)] for f in files]]
 pairs=pairs531()
 if pairs:data.append([538,pairs])
 art=projects.get(current,{}).get('art534')
 if art:data.append([538,art,stamp(Path(art))])
 return hashlib.sha256(up.encode(data)).hexdigest()
def preview_info():
 p=projects.get(current,{}).get('preview') or {}
 if not p or p.get('timeline')!=timeline() or not p.get('stamp') or stamp(Path(p['path']))!=p['stamp']:return None
 return p
def edit_signature():
 history=projects[current].get('manual',[])
 return hashlib.sha256(up.encode([timeline(),history])).hexdigest() if history else timeline()

def trim_preview(p,base,history):
 global result
 try:
  ids=base['ids']
  keep=list(range(sum(map(len,ids))))
  for a,b in history:del keep[a:b]
  if not keep:raise ValueError('Mantenha pelo menos um quadro.')
  if stamp(Path(base['path']))!=base['stamp']:raise ValueError('Restaure a prévia original ou gere outra.')
  prev=base
  if history:
   folder=Path(base['path']).parent
   out=folder/('Desenho_Corte_'+secrets.token_hex(6)+'.mp4')
   with tempfile.TemporaryDirectory(dir=folder) as t:
    script=Path(t)/'corte.txt'
    script.write_text("select='"+engine.expr(keep)+"',setpts=N/(30*TB)",encoding='ascii')
    tmp=Path(t)/'corte.mp4'
    ai_ff(['-i',base['path'],'-an','-filter_script:v',script,'-c:v','libx264','-threads',3,'-preset','veryfast','-crf',18,'-movflags','+faststart',tmp],'corte da prévia')
    tmp.rename(out)
   mask=set(keep);offset=0;rows=[]
   for row in ids:
    rows.append([v for i,v in enumerate(row,offset) if i in mask])
    offset+=len(row)
   prev=dict(base,path=str(out),stamp=stamp(out),seconds=len(keep)/30,segments=list(map(len,rows)),ids=rows)
   if base.get('clock534'):
    clock=base['clock534']
    prev['clock534']=dict(clock,left=[clock['left'][i] for i in keep])
  with lock:
   p.update(preview=prev,manual=history,basePreview=base if history else None)
   result=Path(prev['path']);saveproject()
   state.update(progress=100,msg=f"Prévia com {prev['seconds']:.2f} s · {len(history)} corte(s)."+(' Reajuste a voz salva antes de exportar.' if ai_panel()['stale'] else ''))
 except engine.Cancelled:state.update(msg='Corte cancelado.')
 except Exception as exc:state.update(msg=str(exc))
 finally:state.update(busy=False)

def start_trim(op,d):
 prev=preview_info();p=projects[current]
 if not prev or not prev.get('ids') or d.get('id')!=ai_panel()['previewID']:raise ValueError('Confira a prévia atual antes de marcar os cortes.')
 history=list(p.get('manual',[]))
 if op=='trim':
  a,b=round(float(d['a'])*30),round(float(d['b'])*30)
  if not 0<=a<b<=sum(prev['segments']):raise ValueError('Marque o início antes do fim, dentro da prévia.')
  history.append([a,b])
 elif history:history.pop()
 else:return
 engine.stop.clear();state.update(taskKind='video',taskLabel='Cortes',busy=True,progress=10,msg='Aplicando cortes na prévia…')
 threading.Thread(target=trim_preview,args=(p,p.get('basePreview') or prev,history),daemon=True).start()

# Short-form captions are derived locally from an existing recording and script.
def cap_key(p):
 return hashlib.sha256(up.encode([edit_signature(),str(audio),stamp(audio) if audio else None,p.get('script','')])).hexdigest()

# Caption boundaries follow the spoken rhythm, not a fixed word count.
LINKS=set('o a os as um uma uns umas de do da dos das ao aos à às que no na nos nas em por pra pro para com sem seu sua seus suas meu minha e mas se não tô'.split())
def boundary(words,i):
 if i==len(words):return 0
 left=words[i-1].lower();right=words[i].lower()
 if left.endswith(('.', '!', '?','…')):return -2.8
 if left.endswith((',',':',';')):return -1.4
 if left in LINKS:return 4
 if left=='mestre' or (words[i-1][:1].isupper() and words[i][:1].isupper()):return 3
 if right in ('que','mas','porque','quando','pra','para','e','só','enquanto'):return -.7
 return 0

def textwidth(word):
 return sum(.31 if c in "ilIjt.,:;!'" else .91 if c in 'mwMW' else .74 if c.isupper() else .59 for c in word)

def layout(words,widths,limit):
 total=sum(widths)+.3*(len(words)-1)
 if total<=limit:return 0
 left=0;best=1000;split=None
 for k,x in enumerate(widths[:-1],1):
  left+=x+(.3 if k>1 else 0)
  right=total-left-.3
  if max(left,right)>limit:continue
  cost=abs(left-right)*.35+boundary(words,k)
  if cost<best:best=cost;split=k
 return split

def make_cues(raw,text,size=58):
 np=engine.np
 signal=np.frombuffer(raw[:len(raw)//160*160],'<i2').astype('float32')
 if signal.size<800:raise ValueError('Áudio curto demais.')
 energy=np.sqrt((signal.reshape(-1,80)**2).mean(axis=1))
 active=energy>max(18,float(np.percentile(energy,95))*.055)
 spoken=np.flatnonzero(np.convolve(active.astype(int),[1,1,1],'same')>=2)
 if len(spoken)<20:raise ValueError('Não detectei fala. Confira o áudio.')
 words=text.split();n=len(words)
 if not n or n>600:raise ValueError('Confira o roteiro e a duração da voz.')
 widths=list(map(textwidth,words));limit=850/size
 weights=[.45+max(1,len(re.findall('[aeiouáéíóúâêôãõü]+',w.lower())))+.055*len(w) for w in words]
 # Compress pauses out of the speech clock. Retain short unvoiced sounds.
 gaps=np.diff(spoken)
 edges=np.flatnonzero(gaps>=10)
 clock=np.r_[0,np.cumsum(np.where(gaps>=10,1,gaps))]
 expected=np.r_[0,np.cumsum(weights)]*clock[-1]/sum(weights)
 cuts=clock[edges]
 # Jointly choose phrase boundaries and matching breaths. A punctuation
 # break may move farther than an ordinary split, but never reverse time.
 states=[{} for _ in range(n+1)]
 states[0][0]=(0,None)
 for j in range(1,n+1):
  if j%20==0:engine.check()
  score=boundary(words,j)
  end=len(spoken)
  options={end:0}
  if j<n:
   target=expected[j];radius=85 if score<-1 else 43
   options={int(np.searchsorted(clock,target)):0}
   for h in range(int(np.searchsorted(cuts,target-radius)),int(np.searchsorted(cuts,target+radius))):
    edge=edges[h]
    options[int(edge+1)]=((cuts[h]-target)/radius)**2*3-min(3.8,gaps[edge]/9)
  for i in range(j-1,-1,-1):
   if sum(widths[i:j])+.3*(j-i-1)>2*limit+.3 and j-i>1:break
   if not states[i] or (j-i>1 and layout(words[i:j],widths[i:j],limit) is None):continue
   if i<j-1 and boundary(words,i+1)<-2:break
   for k,offset in options.items():
    if k<1 or (j<n and k>=end):continue
    for prev,(cost,_) in states[i].items():
     if prev>=k:continue
     dur=spoken[k-1]-spoken[prev]+1
     if dur<12 and n>1:continue
     deviation=(clock[k-1]-clock[prev])-(expected[j]-expected[i])
     value=cost+1.8+score+offset+((dur-195)/150)**2+(deviation/58)**2
     if dur<85:value+=(85-dur)/14
     if j-i==1 and n>1:value+=3
     if value<states[j].get(k,(float('inf'),))[0]:states[j][k]=(value,(i,prev))
 if end not in states[n]:raise ValueError('Confira se o roteiro corresponde ao áudio.')
 cues=[];j=n;k=end
 while j:
  i,prev=states[j][k][1]
  start=max(0,int(spoken[prev])-3)
  stop=min(len(energy),int(spoken[k-1])+15,cues[-1][0] if cues else len(energy))
  if cues and cues[-1][0]-stop<18:stop=cues[-1][0]
  cues.append([start,stop,' '.join(words[i:j])])
  j,k=i,prev
 if len(cues)>160:raise ValueError('Roteiro longo demais.')
 return [[a/100,b/100,t] for a,b,t in reversed(cues)]

# Offline forced alignment. Each guide is read locally, never mixed into the project.
GUIDE524=r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
 $voice=$s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'pt-BR' } | Select-Object -First 1
 if (!$voice) { exit 4 }
 $s.SelectVoice($voice.VoiceInfo.Name)
 $s.Rate=2
 $fmt=[System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(8000,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono)
 $rows=ConvertFrom-Json -InputObject ([IO.File]::ReadAllText((Join-Path $pwd 'phrases.json')))
 $i=0
 foreach($line in $rows){
  $buf=New-Object IO.MemoryStream
  try {
   $s.SetOutputToAudioStream($buf,$fmt)
   $s.Speak([string]$line)
   $s.SetOutputToNull()
   [IO.File]::WriteAllBytes((Join-Path $pwd ([string]$i+'.pcm')),$buf.ToArray())
  } finally { $buf.Dispose() }
  $i++
 }
} finally { $s.Dispose() }
"""

def guides524(rows):
 if os.name!='nt':raise ValueError('Referência do Windows indisponível')
 ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
 with tempfile.TemporaryDirectory() as d:
  folder=Path(d)
  (folder/'phrases.json').write_text(json.dumps([t for _,_,t in rows]),encoding='utf-8')
  with sp.Popen([str(ps),'-NoProfile','-NonInteractive','-Command',GUIDE524],cwd=d,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,creationflags=sp.CREATE_NO_WINDOW) as proc:
   deadline=time.monotonic()+35
   try:
    while proc.poll() is None:
     engine.check()
     if time.monotonic()>deadline:raise ValueError('Tempo de referência excedido')
     time.sleep(.08)
   finally:
    if proc.poll() is None:proc.kill();proc.wait()
   if proc.returncode==4:raise ValueError('Voz local pt-BR não encontrada')
   if proc.returncode:raise ValueError('Síntese local indisponível')
  if sum(f.stat().st_size for f in folder.glob('*.pcm'))>4000000:raise ValueError('Referência longa demais')
  return [(folder/f'{i}.pcm').read_bytes() for i in range(len(rows))]

def acoustic524(raw):
 # 32 ms windows every 20 ms. Exclude long silences, retaining the time map.
 np=engine.np
 x=np.frombuffer(raw,dtype='<i2')
 if len(x)<640:raise ValueError('Fala curta demais')
 frames=np.lib.stride_tricks.sliding_window_view(x,256)[::160]
 level=np.sqrt(np.mean(frames.astype('f')**2,axis=1))
 mask=level>max(20,np.percentile(level,94)*.045)
 idx=np.flatnonzero(np.convolve(mask.astype(int),[1,1,1],'same')>0)
 if len(idx)<3:raise ValueError('Trecho sem fala')
 bands=[]
 window=np.hanning(256)
 for start in range(0,len(idx),128):
  spec=np.abs(np.fft.rfft(frames[idx[start:start+128]]*window))
  bands.append(np.log1p(np.add.reduceat(spec,[2,6,10,14,19,25,32,40,50,62,77,95,112],axis=1)))
 return np.vstack(bands).astype('f'),idx

def standard524(x):
 np=engine.np
 x=x-x.mean(1,keepdims=True)
 x=(x-x.mean(0))/np.maximum(.25,x.std(0))
 return x/np.maximum(.01,np.linalg.norm(x,axis=1,keepdims=True))

def align524(raw,rows,guides):
 # Banded dynamic time warping. Match speech features rather than wall-clock
 # duration, allowing adjacent regions to run at different speaking rates.
 np=engine.np
 target,times=acoustic524(raw)
 parts=[acoustic524(g)[0] for g in guides]
 a,b=standard524(np.vstack(parts)),standard524(target)
 m,n=len(a),len(b)
 if not .52<n/m<1.92:raise ValueError('Duração da referência incompatível')
 radius=min(230,max(36,round(n*.16)))
 path=np.zeros((m,2*radius+1),dtype=np.uint8)
 centers=np.rint(np.linspace(0,n-1,m)).astype(int)
 prev=np.full(n+3,np.inf);older=prev.copy();prev[1]=0
 for i,c in enumerate(centers):
  if not i%64:engine.check()
  lo=max(0,c-radius);hi=min(n,c+radius+1)
  dist=1-(a[i]*b[lo:hi]).sum(1)
  # Steps (1,1), (1,2), (2,1); charge skipped frames too.
  choices=np.stack([prev[lo+1:hi+1],prev[lo:hi]+.15+.5*dist,older[lo+1:hi+1]+.15+.5*dist])
  path[i,lo-c+radius:hi-c+radius]=choices.argmin(0)
  older.fill(np.inf);older[lo+2:hi+2]=choices.min(0)+dist
  older,prev=prev,older
 if not np.isfinite(prev[n+1]):raise ValueError('Alinhamento inconclusivo')
 i,j=m-1,n-1;trace=[];similarity=[]
 while i>=0 and j>=0:
  trace.append((i,j));similarity.append(float(a[i]@b[j]))
  step=path[i,j-centers[i]+radius]
  i-=2 if step==2 else 1
  j-=2 if step==1 else 1
 if np.mean(similarity)<.32:raise ValueError('Correspondência acústica fraca')
 xx,yy=zip(*reversed(trace))
 boundaries=np.rint(np.interp(np.cumsum(list(map(len,parts)))[:-1],xx,yy)).astype(int)
 marks=[int(times[0])]
 for k in boundaries:
  # Snap only to nearby breaths; never carry a global offset forward.
  nearby=range(max(1,k-4),min(n,k+5))
  breakpoints=[v for v in nearby if times[v]-times[v-1]>=4]
  if breakpoints:k=min(breakpoints,key=lambda v:abs(v-k))
  marks.append(int(times[k]))
 marks.append(int(times[-1])+1)
 result=[]
 for i,(_,_,text) in enumerate(rows):
  start,end=marks[i:i+2]
  if end-start<8:raise ValueError('Frases muito próximas')
  last=int(times[np.searchsorted(times,end)-1])
  if end-last>13:end=last+6
  result.append([start/50,min(end/50,len(raw)/16000),text])
 return result

def caption_job(p,seconds):
 global result
 try:
  raw=ai_ff(['-i',audio,'-vn','-t',f'{min(seconds,60):.3f}','-ac','1','-ar','8000','-f','s16le','pipe:1'],'leitura da voz')
  cues=make_cues(raw,p['script'],p.get('fontSize',58))
  state.update(progress=35,msg='Alinhando frases à voz definitiva…')
  try:
   if len(cues)>1:cues=align524(raw,cues,guides524(cues))
   note='Frases alinhadas ao áudio local. Confira no monitor.'
  except (OSError,ValueError,KeyError,sp.SubprocessError) as exc:
   note=(str(exc) if isinstance(exc,ValueError) else 'Referência local indisponível')+' · tempos estimados pelas pausas.'
  engine.check()
  with lock:
   p.update(captionNote=note,cueKey=cap_key(p),cues=cues,showCaps=True)
   mix=ai_panel()['mix']
   result=Path(mix) if mix and Path(mix).is_file() else None
   saveproject()
   state.update(msg=note,progress=100)
 except engine.Cancelled:state.update(msg='Legendas canceladas.')
 except Exception as exc:state.update(msg=str(exc))
 finally:state.update(busy=False)

@functools.lru_cache(maxsize=256)
def fit524(text,size):
 words=text.split();widths=list(map(textwidth,words))
 for font in range(int(size),0,-1):
  split=layout(words,widths,760/font)
  if split is not None:
   return font,(' '.join(words[:split])+'\n'+' '.join(words[split:]) if split else ' '.join(words))
 return 1,text

def position539(p):
 if pairs531():
  return p.get('position539', 'top' if p.get('capPos')=='top' else 'middle')
 return 'top' if p.get('capPos')=='top' else 'bottom'

@functools.lru_cache(maxsize=3)
def bands539(path,identity):
 # Measure only the small, already encoded preview. No source or Drive reads.
 np=engine.np
 try:
  data=sp.check_output([engine.FF,'-v','error','-nostdin','-threads','2','-filter_threads','1','-i',path,'-an','-vf','scale=36:640:flags=area,format=gray','-frames:v','1800','-threads:v','1','-f','rawvideo','-'],stderr=sp.DEVNULL,timeout=12,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
  pixels=np.frombuffer(data,'u1').reshape(-1,640,36)
  black=pixels[:,:,3:-3].max(axis=2)<18
  return tuple(np.logical_and.accumulate(black[:,end-1:end-161:-1],axis=1).sum(1) for end in (416,640))
 except (OSError,ValueError,sp.SubprocessError):return None

def geometry539(p):
 prev=p.get('preview') or {}
 if not p.get('cues') or not prev.get('path') or not prev.get('stamp'):return []
 bands=bands539(prev['path'],tuple(prev['stamp']))
 if bands is None:return []
 clock=prev.get('clock534') or {}
 left=clock.get('left',[])
 cut=next((i/30 for i,n in enumerate(left) if n<=clock.get('end',0)),61) if p.get('art534') else 61
 result=[]
 for a,b,t in p['cues']:
  parts=[]
  for start,stop,final in ((a,min(b,cut),False),(max(a,cut),b,True)):
   if stop<=start:continue
   heights=bands[int(final)][int(start*30):max(int(start*30)+1,int(stop*30+.99999))]
   if final and len(bands[1])>round(cut*30)+7:
    # Use the settled PNG margin during its eight-frame fade.
    first=round(cut*30)+7
    heights=bands[1][max(first,int(start*30)):max(first+1,int(stop*30+.99999))]
   space=int(heights.min())*3 if len(heights) else 0
   if final:space=min(space,480)
   parts.append([start,stop,(1920 if final else 1248)-space//2,space])
  result.append(parts)
 return result

def placements539(p,position):
 fitted=[fit524(row[2],p.get('fontSize',58)) for row in p.get('cues',[])]
 size=min((font for font,_ in fitted),default=58)
 geo=geometry539(p) if position=='middle' else []
 events=[]
 for i,((a,b,text),(_,lines)) in enumerate(zip(p.get('cues',[]),fitted)):
  parts=geo[i] if geo else [[a,b,0,0]]
  for start,stop,y,space in parts:
   limit=int((space-24)/(1.35*(1+lines.count(chr(10)))))
   if limit>=min(38,size):size=min(size,limit)
   else:y=0
   events.append([start,stop,lines,y,i])
 return size,events

def caption_sheet(p):
 if not p.get('showCaps'):return None
 if not audio or not p.get('cues') or p.get('cueKey')!=cap_key(p):raise ValueError('Refaça as legendas após alterar a montagem, a voz ou o roteiro, ou desative-as.')
 def fmt(sec):
  n=round(float(sec)*100)
  return f'0:{n//6000:02}:{n//100%60:02}.{n%100:02}'
 position=position539(p)
 size=int(p.get('fontSize',58));margin=205 if position=='top' else 385
 color='&H0000E8FF' if p.get('capColor')=='yellow' else '&H00FFFFFF'
 align=8 if position=='top' else 2
 body=f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Voz,Arial,{size},{color},&H00FFFFFF,&H00101010,&H70000000,-1,0,0,0,100,100,0,0,1,4,1,{align},145,145,{margin},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
 common,events=placements539(p,position)
 for a,b,lines,y,_ in events:
  if fmt(a)==fmt(b):continue
  anchor=r'\an5\pos(540,'+str(y)+')' if y else ''
  clean=lines.translate(str.maketrans({'{':'(', '}':')',chr(92):'／'}))
  clean=r'{\fs'+str(common)+anchor+'}'+clean.replace('\n',r'\N')
  body+=f'Dialogue: 0,{fmt(a)},{fmt(b)},Voz,,0,0,0,,{clean}\n'
 return body

def studio_state():
 p=projects[current]
 size=p.get('fontSize',58)
 digital=bool(pairs531())
 center=placements539(p,'middle') if digital and p.get('cues') else None
 return dict(digital=digital,center=center,formatted=[fit524(row[2],size) for row in p.get('cues',[])],captionNote=p.get('captionNote',''),post=p.get('post',{}),show=p.get('showCaps',False),size=p.get('fontSize',58),color=p.get('capColor','white'),position=position539(p),cues=p.get('cues',[]),valid=bool(p.get('cues') and p.get('cueKey')==cap_key(p)),burned=bool(result and str(result)==p.get('burnedPath')))

def save_studio(d):
 if d.get('pid')!=current:raise ValueError('Abra o projeto novamente.')
 p=projects[current]
 cues=d.get('cues',[])
 if not isinstance(cues,list) or len(cues)>160:raise ValueError('Confira as legendas.')
 rows=[];last=0
 for a,b,t in cues:
  a,b=round(float(a),2),round(float(b),2)
  if not last<=a<b<=60.1 or not t.strip() or len(t)>200:raise ValueError('Confira a ordem, o texto e os tempos das legendas.')
  rows.append([a,b,t.strip()]);last=b
 post={k:str(d.get('post',{}).get(k,''))[:1600] for k in ('subject','description','tags','comment')}
 if pairs531() and d.get('position') in ('middle','top','bottom'):p['position539']=d['position']
 p.update(post=post,showCaps=bool(d.get('show')),fontSize=max(42,min(76,int(d.get('size',58)))),capPos='top' if d.get('position')=='top' else 'bottom',capColor='yellow' if d.get('color')=='yellow' else 'white')
 if p.get('cues') and rows:p['cues']=rows
 saveproject()

film_lock=threading.Lock()
film_cache={}
def filmstrip(pr,key):
 with film_lock:
  if key not in film_cache:
   fps=12/pr['seconds']
   vf=f'fps={fps:.7f},scale=90:160:flags=fast_bilinear,tile=12x1'
   pic=sp.run([engine.FF,'-v','error','-nostdin','-threads','1','-filter_threads','1','-i',str(pr['path']),'-an','-vf',vf,'-frames:v','1','-q:v','4','-c:v','mjpeg','-f','image2pipe','-'],capture_output=True,timeout=45,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
   if pic.returncode or not pic.stdout:raise ValueError()
   film_cache.clear();film_cache[key]=pic.stdout
  return film_cache[key]

def ai_panel():
 p=projects.get(current,{})
 prev=preview_info()
 return dict(canTrim=bool(prev and prev.get('ids')),manual=len(p.get('manual',[])),tail=p.get('tail',2),reuse=bool(p.get('mixTrack')),segments=prev.get('segments',[]) if prev and not recovered533() else [],previewID=hashlib.sha256(up.encode(prev)).hexdigest()[:20] if prev else '',key=bool(ai_key),saved=ai_vault.exists(),length=prev['seconds'] if prev else 0,
  script=p.get('script',''),voice=p.get('voice',up.cfg.get('favorite','Puck')),
  director=profile(p.get('director')),sample=ai_sample.name if ai_sample else '',
  spoken=p.get('spoken','') if p.get('mixTrack') else '',speaker=p.get('speaker'),savedFeel=p.get('direction518',delivery(p))[-1],
  track=audio.name if audio and str(audio)==p.get('mixTrack') and audio.is_file() else '',
  mix=p.get('mix','') if prev and p.get('mixTimeline')==edit_signature() and p.get('mixTrack')==str(audio) else '',
  stale=bool(audio and str(audio)==p.get('mixTrack') and (p.get('mixTimeline')!=edit_signature() or p.get('mixTail',2)!=p.get('tail',2) or p.get('script')!=p.get('spoken') or p.get('voice')!=p.get('speaker') or p.get('direction518',delivery(p))!=delivery(p) or p.get('timing518',[100,'Reduzidas'])!=treatment(p))))
def ai_connect(d):
 global ai_key
 key=d.get('key','').strip()
 if not key:raise ValueError('Cole a chave completa do AI Studio.')
 if len(key)<20 or len(key)>4096 or not re.fullmatch(r'[!-~]+',key):
  raise ValueError('Copie a chave completa pelo botão de copiar do AI Studio, sem espaços internos ou quebras de linha.')
 if d.get('keep'):
  try:
   sealed=protect(key.encode())
   if protect(sealed,True)!=key.encode():raise ValueError
   up.atomic(ai_vault,sealed)
  except Exception:raise ValueError('Falha ao salvar com a proteção do Windows. Desmarque Guardar e clique novamente para usar só nesta sessão.') from None
 else:
  try:ai_vault.unlink(missing_ok=True)
  except OSError:raise ValueError('Não foi possível remover a chave anterior do Windows.') from None
 ai_key=key
 state.update(msg='Chave configurada. O Google vai validá-la na primeira solicitação.')
def ai_load():
 global ai_key
 if ai_vault.is_file():
  try:ai_key=protect(ai_vault.read_bytes(),True).decode()
  except Exception:state.update(msg='Não foi possível ler a chave salva do Gemini. Configure novamente.')
def google_call(path,payload):
 # Fixed HTTPS destination, no redirects, secrets in headers only, no automatic retry.
 engine.check()
 limit=300 if path=='interactions' else 100
 conn=http.client.HTTPSConnection('generativelanguage.googleapis.com',timeout=limit)
 try:
  conn.request('POST','/v1beta/'+path,body=up.encode(payload),headers={'Content-Type':'application/json','x-goog-api-key':ai_key})
  response=conn.getresponse()
  if response.status!=200:
   reason={400:'Confira a chave e a compatibilidade do modelo.',401:'Chave inválida ou ainda em ativação.',403:'Confira a chave, as permissões e o acesso gratuito.',404:'Modelo indisponível. Confira o acesso no AI Studio.',429:'Cota ou limite de solicitações atingido. Aguarde e tente mais tarde.'}
   raise ValueError('Gemini HTTP %d. '%response.status+reason.get(response.status,'Serviço indisponível. Tente mais tarde.'))
  data=response.read(12*1024*1024+1)
  if len(data)>12*1024*1024:raise ValueError('Resposta do Gemini muito grande.')
  engine.check()
  return json.loads(data)
 except TimeoutError:
  raise ValueError(f'Gemini · tempo esgotado após {limit}s de espera pela resposta. Roteiro mantido. Não houve nova solicitação automática.') from None
 finally:conn.close()
def ai_ff(args,stage="extração de imagens"):
 engine.check()
 try:
  proc=sp.run([engine.FF,'-nostdin','-hide_banner','-v','error','-threads','2','-filter_threads','1',*map(str,args)],stdout=sp.PIPE,stderr=sp.PIPE,timeout=180,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 except sp.TimeoutExpired:
  raise ValueError(f'PC · {stage} excedeu 180s. Confira o disco e o arquivo da prévia.') from None
 engine.check()
 if proc.returncode:raise ValueError(f'PC · falha na etapa de {stage}. Confira o espaço em disco e o arquivo.')
 return proc.stdout
def speak(text,voice,style=None):
 style=style or 'Português brasileiro, voz leve, direta e natural. Ritmo animado de vídeo curto, com pausas breves.'
 data=google_call('interactions',dict(model='gemini-3.8-flash-lite-tts',store=False,
  input=[dict(type='user_input',content=[dict(type='text',text=text,annotations=[dict(type='speech_metadata',style=style)])])],
  response_format=dict(type='audio'),generation_config=dict(speech_config=[dict(voice=voice)])))
 chunks=[part['data'] for step in data.get('steps',[]) if step.get('type')=='model_output' for part in step.get('content',[]) if part.get('type')=='audio' and part.get('data')]
 if len(chunks)!=1:raise ValueError('O Gemini não retornou uma faixa de voz completa.')
 try:
  raw=base64.b64decode(chunks[0],validate=True)
  duration=voice_length(raw)
 except Exception:raise ValueError('Formato de voz inesperado. A narração anterior foi mantida.')
 return raw,duration
def voice_length(raw):
  with wave.open(io.BytesIO(raw),'rb') as w:
   duration=w.getnframes()/w.getframerate()
   if w.getsampwidth()!=2 or not .2<duration<160 or len(w.readframes(w.getnframes()))!=w.getnframes()*2*w.getnchannels():raise ValueError
  return duration

def pending_voice(p):
 # One recoverable audio per project. Match the exact text, voice and WAV bytes.
 folder=up.STORE/'narracoes'
 filename=hashlib.sha256(str(current).encode()).hexdigest()[:24]
 key=hashlib.sha256(up.encode([p['voice'],p['script'],delivery(p)])).digest()
 return folder/('pendente-'+filename+'.bin'),key

def narrate(prev,p):
 pending,key=pending_voice(p)
 raw=None
 if pending.is_file() and pending.stat().st_size<12*1024*1024:
  data=pending.read_bytes()
  if data[:32]==key and hashlib.sha256(data[64:]).digest()==data[32:64]:
   duration=voice_length(data[64:])
   raw=data[64:]
 if raw is None:
  raw,duration=speak(p['script'],p['voice'],style_for(p))
  up.atomic(pending,key+hashlib.sha256(raw).digest()+raw)
 try:
  result=sync_voice(prev,raw,duration)
 except ValueError as exc:
  if str(exc).startswith(('PC ·','A fala dura')):
   raise ValueError(str(exc)+' Voz salva. Repita com o mesmo texto e voz para sincronizar sem novo envio.') from None
  raise
 return result

def fit_speech(raw,window,words,speed=100,gaps="Reduzidas"):
 np=engine.np
 with wave.open(io.BytesIO(raw),'rb') as w:
  rate=w.getframerate();channels=w.getnchannels()
  pcm=np.frombuffer(w.readframes(w.getnframes()),'<i2').reshape(-1,channels)
 step=max(1,rate//100)
 blocks=pcm[:len(pcm)//step*step].reshape(-1,step*channels).astype('float32')
 rms=np.sqrt((blocks**2).mean(axis=1))
 active=np.flatnonzero(rms>max(20,rms.max()*.013))
 if not len(active):raise ValueError('Voz sem fala detectável.')
 lo=max(0,int(active[0])-6);hi=int(active[-1])+7
 samples=pcm[lo*step:hi*step]
 # Keep both breath edges. Only shorten the quiet middle of long gaps.
 if gaps!='Naturais':
  cap=32 if gaps=='Reduzidas' else 18
  pieces=[];start=0
  for a,b in zip(active,active[1:]):
   if b-a<=cap+3:continue
   end=(int(a)-lo+1+cap//2)*step
   resume=(int(b)-lo-cap//2)*step
   # Crossfade 5 ms inside silence to avoid clicks.
   n=step//2
   blend=np.linspace(0,1,n)[:,None]
   join=(samples[end-n:end]*(1-blend)+samples[resume:resume+n]*blend).astype('<i2')
   pieces.extend([samples[start:end-n],join]);start=resume+n
  if pieces:samples=np.concatenate(pieces+[samples[start:]])
 length=len(samples)/rate
 tempo=max(speed/100,length/window)
 if tempo>1.30:raise ValueError(f'A fala dura {length:.1f}s. Encurte o texto, reduza as pausas ou diminua o silêncio final.')
 buf=io.BytesIO()
 with wave.open(buf,'wb') as w:
  w.setparams((channels,2,rate,0,'NONE',''));w.writeframes(samples.tobytes())
 return buf.getvalue(),tempo,max(1,round(words*max(0,window-length/tempo)*tempo/length))

def sync_voice(prev,raw,duration):
 secs=prev['seconds'];p=projects[current]
 window=secs-p.get('tail',2)-.12
 if window<1:raise ValueError('Reduza o silêncio final para deixar espaço para a fala.')
 raw,tempo,more=fit_speech(raw,window,len(p['script'].split()),*treatment(p))
 state.update(progress=75,msg='PC · Voz salva. Ajustando a duração da fala…')
 dest=up.STORE/'narracoes'
 dest.mkdir(parents=True,exist_ok=True)
 basename='Voz_'+secrets.token_hex(8)
 final=dest/(basename+'.wav')
 mix=dest/(basename+'.mp4')
 with tempfile.TemporaryDirectory(dir=dest) as tmp:
  src=Path(tmp)/'original.wav';src.write_bytes(raw)
  track=Path(tmp)/'voz.wav'
  ai_ff(['-i',src,'-af',f'atempo={tempo:.6f},adelay=120:all=1','-c:a','pcm_s16le',track],'ajuste da voz')
  with wave.open(str(track),'rb') as w:
   actual=w.getnframes()/w.getframerate()
   if actual>secs+.02:raise ValueError('Encurte o roteiro para a voz caber na prévia.')
  state.update(progress=90,msg='PC · Combinando a voz com a prévia…')
  out=Path(tmp)/'mix.mp4'
  ai_ff(['-i',prev['path'],'-i',track,'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k','-af',f'apad=whole_dur={secs:.6f}','-t',f'{secs:.6f}','-movflags','+faststart',out],'montagem da prévia narrada')
  track.rename(final);out.rename(mix)
 return final,mix,secs-actual,more
def ai_job(op,prev,p):
 global audio,result,ai_sample
 try:
  if op=='aiSample':
   raw,_=speak('Será que você reconhece esse personagem antes de eu terminar o desenho?',p['voice'])
   sample=up.STORE/('amostra-'+p['voice']+'.wav')
   up.atomic(sample,raw)
   with lock:
    ai_sample=sample
    state.update(progress=100,msg='Amostra pronta para ouvir.')
  else:
   if op=='aiRefit':
    src=Path(p.get('originalSpeech') or p['mixTrack'])
    if not src.is_file():raise ValueError('Voz salva ausente. Gere outra voz.')
    raw=src.read_bytes()
    track,mix,tail,more=sync_voice(prev,raw,voice_length(raw))
   else:
    track,mix,tail,more=narrate(prev,p)
    src=track.with_suffix('.original.wav')
    up.atomic(src,pending_voice(p)[0].read_bytes()[64:])
   with lock:
    audio=track;result=mix
    p.update(direction518=delivery(p),timing518=treatment(p),mix=str(mix),mixTrack=str(track),originalSpeech=str(src),mixTreatment=[],mixTail=p['tail'],mixTimeline=edit_signature(),spoken=p['script'],speaker=p['voice'])
    saveproject()
    try:pending_voice(p)[0].unlink(missing_ok=True)
    except OSError:pass
    state.update(progress=100,msg=f'Prévia narrada pronta · cerca de {max(0,tail):.1f} s finais sem fala.'+(f' Acrescente cerca de {more} palavras e gere outra voz para preencher o tempo.' if tail>p['tail']+.5 else ''))
 except engine.Cancelled:state.update(msg='Geração cancelada.',progress=0)
 except (json.JSONDecodeError,UnicodeError):state.update(msg='Resposta inválida do serviço.',progress=0)
 except (TimeoutError,sp.TimeoutExpired):state.update(msg='Tempo esgotado em '+state['msg'],progress=0)
 except ValueError as exc:state.update(msg=str(exc)[:220],progress=0)
 except Exception:state.update(msg='Falha na narração. Confira a conexão, o espaço em disco e a disponibilidade do Gemini.',progress=0)
 finally:
  with lock:state.update(busy=False,aiStarted=None)
def save_draft(d):
 if d.get('projectId')!=current:raise ValueError('Reabra o projeto para continuar.')
 if d.get('voice') not in voices:raise ValueError('Escolha uma voz.')
 p=projects[current]
 script=str(d.get('script','')).strip()
 if len(script)>2000:raise ValueError('O roteiro ultrapassa 2.000 caracteres.')
 p.update(director=profile(d.get('director')),tail=max(0,min(5,int(d.get('tail',2)))),script=script,voice=d['voice'])
 saveproject()
 return p

def ai_act(op,d):
 global ai_key,result,ai_sample
 if op=='aiReload':
  ai_load()
  if ai_key:state.update(msg='Chave do Gemini recuperada neste PC.')
  return
 if op=='aiKey':ai_connect(d);return
 if op=='aiForget':
  ai_key='';ai_vault.unlink(missing_ok=True);state.update(msg='Chave do Gemini removida deste PC.');return
 if op not in ('aiSample','aiVoice','aiRefit','aiSave','aiDefaults'):return
 p=save_draft(d)
 if op=='aiDefaults':
  up.save(favorite=p['voice'],voice520=dict(director=p['director'],tail=p['tail']))
  state.update(msg='Voz favorita e ajustes salvos para os próximos projetos.');return
 if op=='aiSave':state.update(msg='Narração salva neste projeto.');return
 if op=='aiSample':
  sample=up.STORE/('amostra-'+p['voice']+'.wav')
  if sample.exists():ai_sample=sample;state.update(msg='Amostra disponível neste PC.');return
 if op=='aiRefit':
  if not p.get('mixTrack') or p.get('spoken')!=p['script'] or p.get('speaker')!=p['voice'] or p.get('direction518',delivery(p))!=delivery(p):raise ValueError('Para trocar expressão, texto ou voz, gere uma nova narração.')
 elif not ai_key:raise ValueError('Configure a chave do Gemini primeiro.')
 prev=preview_info()
 if op!='aiSample' and (not prev or not 4<=prev['seconds']<=60):raise ValueError('Gere uma prévia rápida de 4 a 60 segundos com a montagem atual.')
 if op=='aiVoice' and not p['script']:raise ValueError('Revise o roteiro primeiro.')
 engine.stop.clear();state.update(taskKind="voice",taskLabel={"aiSample":"Amostra","aiRefit":"Ajuste"}.get(op,"Narração"),aiStarted=time.monotonic(),busy=True,progress=5,msg='Reajustando neste PC…' if op=='aiRefit' else 'Gerando voz no Gemini…')
 threading.Thread(target=ai_job,args=(op,prev,p),daemon=True).start()

# Cleanup is two separate user actions. Paths and Drive identifiers are never
# accepted from the web view. Only the last reviewed snapshot is actionable.
cleanup525={}
def final525(path):
 if path.suffix.lower()!='.mp4' or not path.is_file() or path.is_symlink():
  raise ValueError('Selecione o MP4 final salvo no computador.')
 before=stamp(path)
 cmd=[engine.FF,'-nostdin','-hide_banner','-v','info','-xerror','-threads','2','-i',str(path),'-map','0:v:0','-map','0:a?','-f','null','-']
 res=sp.run(cmd,capture_output=True,timeout=120,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 log=res.stderr.decode(errors='replace')
 duration=re.search(r'Duration: (\d+):(\d+):([\d.]+)',log)
 frames=re.findall(r'frame=\s*(\d+)',log)
 if (res.returncode or not before or stamp(path)!=before or not duration or not frames or int(frames[-1])<1
     or not re.search(r'Video: [^\n]*\b1080x1920\b',log)):
  raise ValueError('Não consegui validar o vídeo final 1080 × 1920. Nenhuma cópia foi removida.')
 h,m,s=map(float,duration.groups())
 seconds=h*3600+m*60+s
 if not 0<seconds<62 or abs(int(frames[-1])/30-seconds)>.6:
  raise ValueError('Duração inesperada. Escolha a exportação final do editor.')
 return before,round(seconds,2)

def blocked525(f,path=None,remote=None):
 for pid,p in projects.items():
  for clip in p.get('clips',[]):
   src=Path(clip['path'])
   if pid!=current and src==f:return True
   if path and (src==path or src.resolve()==path.resolve()):return True
  for key,r in p.get('copies',{}).items():
   if pid==current and key==str(f):continue
   if remote and r.get('id')==remote:return True
   if path and r.get('pc') and Path(r['pc']).resolve()==path.resolve():return True
  if path:
   for item in p.get('signals531',{}).values():
    if item.get('pair') and Path(item['pair']['path']).resolve()==path.resolve():return True
   for k in ('audio','mix','mixTrack','originalSpeech','burnedPath','final525'):
    if p.get(k) and Path(p[k]).resolve()==path.resolve():return True
 return False

def safe525(path):
 base=archive_dir()
 if not re.fullmatch('[0-9a-f]{16}',current):return False
 if not path.is_absolute() or path.parent!=base or path.resolve()!=path:return False
 if path.is_symlink() or not path.is_file() or path.stat().st_nlink!=1:return False
 if os.name=='nt' and ctypes.windll.kernel32.GetDriveTypeW(str(base.anchor))!=3:return False
 return True

def remote525(d,r):
 ident=r['id']
 if not re.fullmatch('[A-Za-z0-9_-]+',ident):raise ValueError('Identificador inválido.')
 obj=d.api('files/'+ident+'?fields=id,name,size,sha256Checksum,trashed,ownedByMe,shared,parents,version')
 parents=obj.get('parents',[])
 if (not r.get('checked') or not r.get('sha') or obj.get('id')!=ident or not obj.get('ownedByMe')
     or obj.get('shared') is not False or len(parents)!=1 or not drive_matches(obj,r['original'][0],r['sha'])):
  raise ValueError('Arquivo ausente, compartilhado ou alterado no Drive.')
 parent=d.api('files/'+urllib.parse.quote(parents[0],safe='')+'?fields=appProperties,trashed')
 if parent.get('trashed') or parent.get('appProperties',{}).get('dfProject')!=current:
  raise ValueError('Pasta de outro projeto ou alterada.')
 return obj['name'],obj.get('version'),parents[0]

def candidates525(final,pool):
 rows=[];kept=[]
 for f in dict.fromkeys(files):
  engine.check()
  r=archive_record(f)
  if not stamps.get(f):continue
  if r.get('checked') and r.get('id'):
   aid=r.get('account')
   try:
    if blocked525(f,remote=r['id']):raise ValueError('Usado em outro projeto.')
    if aid not in pool:raise ValueError('Reconecte a conta.')
    remote=remote525(pool[aid],r)
    rows.append(dict(kind='Drive',name=remote[0],where=accounts[aid]['label'],size=r['original'][0],src=str(f),remote=remote,aid=aid,id=r['id']))
   except (CloudError,ValueError,OSError,KeyError) as exc:kept.append(f.name+' · Drive · '+str(exc))
  key=hashlib.sha256(up.encode([str(f),stamps[f]])).hexdigest()[:16]
  choices=[('Temporário',archive_dir()/(key+ext)) for ext in ('.download','.partial')]
  if r.get('pc'):choices.append(('PC',Path(r['pc'])))
  for kind,path in choices:
   if not path.exists():continue
   sig=stamp(path)
   if (not sig or not safe525(path) or path.samefile(final) or blocked525(f,path)
       or (kind=='PC' and (not r.get('sha') or r.get('stored')!=sig or not re.fullmatch('[a-f0-9]{16}-'+re.escape(f.name),path.name)))):
    kept.append(path.name+' · protegido ou alterado');continue
   rows.append(dict(kind=kind,name=path.name,where=str(path.parent),size=sig[0],src=str(f),path=str(path),sig=sig))
 return rows,kept

def cleanjob525(op,plan,selection):
 global cleanup525
 done=[];p=projects[current]
 try:
  if op!='erase525':
   final=Path(p.get('final525') or p.get('burnedPath') or '')
   if op=='locate525' or not final.is_file() or (p.get('finalStamp525') and stamp(final)!=p['finalStamp525']):
    chosen=pick('locate')
    if not chosen:raise ValueError('Escolha o MP4 final para continuar.')
    final=chosen[0]
   final=final.resolve()
   if any(final==f.resolve() for f in files) or any(r.get('pc') and Path(r['pc']).resolve()==final for r in p.get('copies',{}).values()):raise ValueError('Selecione a exportação, não a gravação original.')
   state.update(msg='Validando o MP4 final…')
   sig,seconds=final525(final)
  else:
   final=plan['final'];sig=plan['sig']
   if stamp(final)!=sig:raise ValueError('O MP4 final mudou. Confira novamente.')
  state.update(msg='Conferindo cópias e dependências…',progress=15)
  pool={}
  for f in files:
   r=archive_record(f);aid=r.get('account')
   if r.get('checked') and aid in accounts and aid not in pool:pool[aid]=Drive(accounts[aid]['client'])
  rows,kept=candidates525(final,pool)
  engine.check()
  if op!='erase525':
   nonce=secrets.token_hex(20)
   with lock:
    cleanup525=dict(pid=current,final=final,sig=sig,rows=rows,nonce=nonce,until=time.monotonic()+900)
    state.update(review525=dict(pid=current,nonce=nonce,final=str(final),seconds=seconds,kept=kept,
      rows=[{k:r[k] for k in ('kind','name','where','size')} for r in rows]),msg='Revise o MP4 e selecione as cópias.' if rows else 'Nenhuma cópia elegível para limpeza.',progress=100)
   return
  if any(item not in rows for item in selection):raise ValueError('A lista mudou. Revise as cópias novamente.')
  # Hash only selected PC copies, before deleting anything.
  for item in selection:
   if item['kind']=='PC':
    state.update(msg='Verificando '+item['name'])
    if hash_copy(Path(item['path']),item['size'],16,48)!=archive_record(Path(item['src']))['sha']:
     raise ValueError('Cópia local divergente. Limpeza interrompida.')
  with lock:
   p['final525']=str(final);p['finalStamp525']=sig
   for rec in p.get('copies',{}).values():rec['pending']=False
   saveproject()
  for i,item in enumerate(selection):
   engine.check()
   state.update(msg='Removendo '+item['name'],progress=50+int(49*i/len(selection)))
   f=Path(item['src']);r=archive_record(f)
   if stamp(final)!=sig:raise ValueError('O MP4 final foi movido ou alterado.')
   if item['kind']=='Drive':
    d=pool[item['aid']]
    if r.get('id')!=item['id'] or blocked525(f,remote=item['id']) or remote525(d,r)!=item['remote']:
     raise ValueError('O arquivo no Drive mudou.')
    engine.check()
    if stamp(final)!=sig:raise ValueError('O MP4 final mudou.')
    status,_,_=d.call('DELETE','/drive/v3/files/'+item['id'])
    if status not in (200,204):raise ValueError('Exclusão não confirmada pelo Drive.')
    with lock:
     for k in ('checked','id','account','manualDrive','driveError'):r.pop(k,None)
     accounts[item['aid']]['status']='Atualize o espaço'
   else:
    path=Path(item['path'])
    if not safe525(path) or stamp(path)!=item['sig'] or path.samefile(final) or blocked525(f,path):
     raise ValueError('A cópia local mudou.')
    path.unlink()
    if item['kind']=='PC':
     with lock:
      r.pop('pc',None);r.pop('stored',None)
      if not source(f):meta[f]=dict(error=True,thumb=meta.get(f,{}).get('thumb',''))
   done.append(item)
   with lock:saveproject()
  with lock:
   p['finished']=True;saveproject()
  for aid in {item['aid'] for item in done if item['kind']=='Drive'}:
   try:
    quota=pool[aid].api('about?fields=storageQuota')['storageQuota']
    with lock:accounts[aid].update(used=int(quota['usage']),status='')
   except Exception:pass
  state.update(progress=100,msg=f"Projeto finalizado · {len(done)} cópia(s) removida(s) · {sum(x['size'] for x in done)/1e9:.2f} GB no total. A cota do Drive pode demorar a atualizar.")
 except Exception as exc:
  reason='Cancelado.' if isinstance(exc,engine.Cancelled) else str(exc) if isinstance(exc,(CloudError,ValueError,OSError)) else 'Confira o MP4 e as contas do Drive.'
  state.update(msg=f'Limpeza interrompida · {len(done)} exclusão(ões) confirmada(s). '+reason,progress=0)
 finally:
  with lock:state.update(busy=False)

def cleanup_start525(op,d):
 global cleanup525
 plan=cleanup525;cleanup525={};state.pop('review525',None)
 if activeJob or up.working:raise ValueError('Pause o envio e aguarde as tarefas antes de limpar.')
 if d.get('pid')!=current:raise ValueError('Abra o projeto novamente.')
 selection=[]
 if op=='erase525':
  idx=d.get('items')
  if (not plan or plan['pid']!=current or time.monotonic()>plan['until'] or plan['nonce']!=d.get('nonce')
      or d.get('confirmed') is not True or not isinstance(idx,list) or not idx
      or not all(type(i)==int and 0<=i<len(plan['rows']) for i in idx) or len(set(idx))!=len(idx)):
   raise ValueError('Confirmação inválida ou expirada. Confira a lista novamente.')
  selection=[plan['rows'][i] for i in sorted(idx)]
 saveproject()
 engine.stop.clear();state.update(busy=True,taskKind='video',taskLabel='Limpeza',msg='Preparando limpeza…',progress=0)
 threading.Thread(target=cleanjob525,args=(op,plan,selection),daemon=True).start()

# Standalone framing samples. Never replace result, the edit plan or project media.
def probe526(src):
 cmd=[engine.FF,'-hide_banner','-nostdin','-i',str(src)]
 r=sp.run(cmd,capture_output=True,timeout=15,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 match=re.search(rb'Duration: (\d+):(\d+):([\d.]+)',r.stderr)
 if not match:raise ValueError('Não consegui identificar a duração da gravação.')
 h,m,s=map(float,match.groups())
 return h*3600+m*60+s

def glimpses526(src,duration,fit,root):
 duration=duration or probe526(src)
 length=min(2.,duration/3)
 if duration<=0:raise ValueError('Gravação sem duração.')
 vf=engine.framing(fit)+'fps=30,scale=360:640:flags=fast_bilinear:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=360:640:(ow-iw)/2:(oh-ih)/2:color=0x141414,setsar=1,format=yuv420p'
 for i,at in enumerate((0,(duration-length)/2,duration-length)):
  engine.check()
  state.update(progress=5+i*30,msg='Preparando amostra · '+('início','meio','fim')[i])
  path=root/f'{i}.mp4'
  cmd=['-v','error','-ss',f'{at:.6f}','-threads',2,'-filter_threads',1,'-i',src,'-map','0:v:0','-an','-t',f'{length:.6f}','-vf',vf,'-c:v','libx264','-threads',2,'-preset','ultrafast','-crf',22,'-movflags','+faststart',path]
  proc=engine.launch(cmd,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
  try:
   deadline=time.monotonic()+40
   while proc.poll() is None:
    engine.check()
    if time.monotonic()>deadline:raise ValueError('Tempo excedido ao ler a gravação.')
    try:proc.wait(.1)
    except sp.TimeoutExpired:pass
  finally:
   if proc.poll() is None:proc.kill();proc.wait()
  if proc.returncode or not engine.samples526(path):raise ValueError('Não consegui ler este trecho. Confira o arquivo original.')

def peek_job526(f,local,fit,duration,key):
 try:
  cache=Path(scratch.name)/'amostras526';cache.mkdir(exist_ok=True)
  dest=cache/key
  if not all((dest/f'{i}.mp4').is_file() for i in range(3)):
   with tempfile.TemporaryDirectory(dir=scratch.name) as temp:
    stage=Path(temp)/'clips';stage.mkdir()
    src=local or MediaResolver({f:None},Path(temp))(f)
    before=stamp(src)
    glimpses526(src,duration,fit,stage);engine.check()
    if not before or stamp(src)!=before:raise ValueError('A gravação mudou. Abra novamente o projeto.')
    stage.rename(dest)
  dest.touch()
  for stale in sorted(cache.iterdir(),key=lambda p:p.stat().st_mtime_ns,reverse=True)[8:]:
   if stale!=dest and re.fullmatch('[0-9a-f]{32}',stale.name):shutil.rmtree(stale,ignore_errors=True)
  engine.check()
  state.update(peek526=key,msg='Amostras prontas · '+f.name,progress=100)
 except engine.Cancelled:state.update(msg='Amostras canceladas.',progress=0)
 except Exception as exc:state.update(msg='Amostras indisponíveis · '+str(exc),progress=0)
 finally:
  with lock:state.update(busy=False)

def start_peek526(d):
 state.pop('peek526',None)
 i=d.get('index')
 if d.get('pid')!=current or type(i)!=int or not 0<=i<len(files):raise ValueError('Selecione a gravação novamente.')
 f=files[i];local=source(f)
 if not local and (not drive_ready(f) or d.get('download') is not True):raise ValueError('Conecte a gravação ou confirme o download temporário do Drive.')
 if not local and activeJob:raise ValueError('Aguarde a transferência do Drive.')
 fit=cuts.get(f,(up.cfg.get('prefs') or defaults).get('fit','center'))
 key=hashlib.sha256(up.encode([current,str(f),stamps.get(f),fit])).hexdigest()[:32]
 engine.stop.clear()
 state.update(busy=True,taskLabel='Amostras',taskKind='video',progress=0,msg='Lendo a gravação…')
 threading.Thread(target=peek_job526,args=(f,local,fit,meta.get(f,{}).get('duration'),key),daemon=True).start()

# Fixed physical desktop region. Coordinates are never accepted from the web UI.
screen528=threading.Event()
seen528=0
def parse528(raw):
 if not raw.strip():return None
 if not re.fullmatch(r'\d{1,5},\d{1,5},\d{1,5},\d{1,5}',raw.strip()):raise ValueError('Área inválida.')
 x,y,w,h=map(int,raw.strip().split(','))
 if min(w,h)<128 or max(w,h)>8192:raise ValueError('Selecione uma área de pelo menos 128 × 128 pixels.')
 return x,y,w-w%2,h-h%2

def region528():
 cmd=r"""
$ErrorActionPreference='Stop'
Add-Type -TypeDefinition 'using System.Runtime.InteropServices; public static class Screen528 { [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); [DllImport("user32.dll")] public static extern System.IntPtr SetThreadDpiAwarenessContext(System.IntPtr context); }'
[void][Screen528]::SetProcessDPIAware()
try { [void][Screen528]::SetThreadDpiAwarenessContext([IntPtr](-4)) } catch {}
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$f=New-Object System.Windows.Forms.Form
$f.FormBorderStyle='None'
$f.StartPosition='Manual'
$f.AutoScaleMode='None'
$f.Bounds=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$f.BackColor='Black'
$f.Opacity=0.38
$f.TopMost=$true
$f.KeyPreview=$true
$f.Cursor=[System.Windows.Forms.Cursors]::Cross
$script:startPoint=$null
$script:box=$null
$script:area=''
$f.Add_Shown({$f.Activate()})
$f.Add_KeyDown({if($_.KeyCode -eq 'Escape'){$f.Close()}})
$f.Add_MouseDown({
 if($_.Button -ne 'Left'){$f.Close();return}
 $script:startPoint=$_.Location
 $f.Capture=$true
})
function UpdateBox($pt){
 $a=$script:startPoint
 $x=[Math]::Min($f.ClientSize.Width,[Math]::Max(0,$pt.X))
 $y=[Math]::Min($f.ClientSize.Height,[Math]::Max(0,$pt.Y))
 $script:box=[System.Drawing.Rectangle]::FromLTRB([Math]::Min($x,$a.X),[Math]::Min($y,$a.Y),[Math]::Max($x,$a.X),[Math]::Max($y,$a.Y))
}
$f.Add_MouseMove({if($script:startPoint){UpdateBox $_.Location; $f.Invalidate()}})
$f.Add_Paint({
 $g=$_.Graphics
 $g.DrawString('Arraste para gravar a area visivel | Esc cancela',$f.Font,[Drawing.Brushes]::White,12,12)
 if($script:box){
  $g.DrawRectangle([Drawing.Pens]::White,$script:box)
  $g.DrawString(('{0} x {1}' -f $script:box.Width,$script:box.Height),$f.Font,[Drawing.Brushes]::White,$script:box.X,$script:box.Y)
 }
})
$f.Add_MouseUp({
 if($script:startPoint){
  UpdateBox $_.Location
  $b=$script:box
  $script:area='{0},{1},{2},{3}' -f $b.X,$b.Y,$b.Width,$b.Height
  $f.Close()
 }
})
[void]$f.ShowDialog()
$f.Dispose()
[Console]::WriteLine($script:area)
"""
 ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
 enc=base64.b64encode(cmd.encode('utf-16le')).decode()
 p=sp.Popen([str(ps),'-NoProfile','-STA','-NonInteractive','-EncodedCommand',enc],stdout=sp.PIPE,stderr=sp.DEVNULL,creationflags=sp.CREATE_NO_WINDOW)
 try:
  for _ in range(600):
   if p.poll()!=None:break
   if screen528.wait(.2):return None
  if p.poll()!=0:raise ValueError('Seleção indisponível ou tempo esgotado. Tente novamente e arraste na tela principal.')
  return parse528(p.stdout.read().decode('ascii'))
 finally:
  if p.poll()==None:p.kill()
  p.wait();p.stdout.close()

def encoder528():
 return ['-c:v','h264_qsv','-b:v','6M','-maxrate','10M','-bufsize','12M','-pix_fmt','nv12','-bf','0','-async_depth','2']

def cpu528():
 return ['-c:v','libx264','-preset','ultrafast','-threads','2','-crf','17','-pix_fmt','yuv420p']

def capture_args528(rect,codec,dest,mic=None,backend='GDI'):
 x,y,w,h=rect
 args=[engine.FF,'-hide_banner','-loglevel','error','-n','-thread_queue_size','4']
 if backend=='DXGI':
  args+=['-f','lavfi','-i',f'ddagrab=output_idx=0:draw_mouse=0:framerate=30:offset_x={x}:offset_y={y}:video_size={w}x{h},hwdownload,format=bgra']
 else:
  args+=['-f','gdigrab','-draw_mouse','0','-framerate','30','-offset_x',str(x),'-offset_y',str(y),'-video_size',f'{w}x{h}','-i','desktop']
 # Explicit bounded queues on each input. Keep both streams on one mux clock.
 if mic:args+=['-thread_queue_size','64','-f','dshow','-i','audio='+mic,'-map','0:v','-map','1:a','-c:a','aac','-b:a','96k','-ac','1']
 else:args+=['-an']
 args+=['-filter_threads','1','-vf',"scale=w='min(1920,iw)':h='min(1080,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",*codec,'-fps_mode:v','vfr','-g','60']
 if dest is None:return args+['-t','3.5','-f','null','-']
 return args+['-movflags','+frag_keyframe+empty_moov+default_base_moof','-flush_packets','1',str(dest)]

def stop529():
 return screen528.is_set() or (os.name=='nt' and all(ctypes.windll.user32.GetAsyncKeyState(k)&0x8000 for k in (17,16,120)))

def tag529(backend,codec):
 return backend+(' · Intel' if 'h264_qsv' in codec else ' · CPU')

def fps529(frames,seconds):
 return frames/max(.001,seconds)

trial530=threading.local()
decision530=threading.Event()
def problem530(info,code):
 err=info.get('error','')
 low=err.lower()
 for sig,label in [('permission denied','Acesso negado'),('access is denied','Acesso negado'),('no such filter','Filtro indisponível'),('unknown encoder','Codificador ausente'),('dshow','Falha do dispositivo de áudio'),('qsv','Falha do codificador Intel'),('ddagrab','DXGI indisponível'),('gdigrab','Falha na captura GDI'),('no space left','Disco cheio')]:
  if sig in low:return label+' · '+err
 return err or f'FFmpeg encerrou com código {code}'

def progress529(args):
 args=args[:1]+['-stats_period','0.5','-progress','pipe:1','-nostats']+args[1:]
 p=sp.Popen(args,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 info={'frames':0}
 def errors():
  with p.stderr:
   for line in p.stderr:
    if 'error' not in info and line.strip():
     info['error']=line.decode('utf8','replace').strip()[:180]
 def read():
  with p.stdout:
   for raw in p.stdout:
    key,_,v=raw.partition(b'=')
    if key==b'out_time_us' and v.strip().isdigit():info['anchor533']=(int(v)/1e6,time.monotonic())
    if key==b'frame' and v.strip().isdigit():
     count=int(v)
     if count and count>info['frames']:
      now=time.monotonic()
      info.setdefault('first',now)
      info['last']=now
     info['frames']=count
  err.join(1)
 err=threading.Thread(target=errors,daemon=True);err.start()
 reader=threading.Thread(target=read,daemon=True);reader.start()
 return p,info,reader

def measured530(info):
 # -t limits output media time. Never charge device initialization or teardown.
 span=info.get('last',0)-info.get('first',0)
 return min(30,fps529(info['frames'],max(3.5,span)))

def probe529(rect,codec,mic,backend):
 trial530.error=''
 try:p,info,reader=progress529(capture_args528(rect,codec,None,mic,backend))
 except OSError as exc:
  trial530.error='Erro ao abrir FFmpeg · '+str(exc)[:100];return 0
 start=time.monotonic()
 try:
  while p.poll() is None:
   if stop529():return 0
   now=time.monotonic()
   if now-info.get('first',start)>8:
    trial530.error='Tempo esgotado '+('durante a captura' if info['frames'] else 'antes do primeiro quadro')
    return 0
   time.sleep(.08)
 finally:
  code=finish528(p);reader.join(2)
 if code or not info['frames']:
  trial530.error=problem530(info,code) if code else 'Nenhum quadro recebido'
  return 0
 return measured530(info)

def choices530(rect,mic,backends,codecs,notes):
 choices=[]
 for backend in backends:
  for codec in codecs:
   if stop529():return []
   label=tag529(backend,codec)+(' com microfone' if mic else ' sem microfone')
   state.update(msg='Medindo FPS sem salvar · '+label)
   rate=probe529(rect,codec,mic,backend)
   notes.append(label+' · '+(f'{rate:.1f} FPS' if rate else getattr(trial530,'error','') or 'Sem vídeo'))
   if rate>0:choices.append((backend,codec,rate))
  if any(v[2]>=24 for v in choices):break
 choices.sort(key=lambda v:(v[2]>=24,v[2]+(1.5 if v[2]>=24 and 'h264_qsv' in v[1] else 0)),reverse=True)
 return choices

def choose529(rect,mic,backends,codecs):
 return [v for v in choices530(rect,mic,backends,codecs,[]) if v[2]>=24]

def confirm530(options):
 decision530.clear()
 request=secrets.token_hex(8)
 with lock:
  state.update(ask530=request,options530=[label for label,_,_ in options],msg='Confira os testes no modo digital e escolha como gravar.')
 tone529(390);tone529(390)
 try:
  for _ in range(900):
   if stop529():return None
   if decision530.wait(.1):return options[state['answer530']][1:]
  raise ValueError('Tempo de confirmação esgotado. Nenhuma gravação foi iniciada.')
 finally:
  with lock:
   for k in ('ask530','options530','answer530'):state.pop(k,None)

def select530(rect,use_mic,mic,backends,codecs,notes):
 def test(device):
  rows=choices530(rect,device,backends,codecs,notes)
  state['report530']='\n'.join(notes)
  return rows
 sound=test(mic) if mic else []
 if stop529():return None
 if sound and sound[0][2]>=24:return [r for r in sound if r[2]>=24],mic
 silent=test(None)
 if stop529():return None
 if not use_mic and silent and silent[0][2]>=24:return [r for r in silent if r[2]>=24],None
 options=[]
 for rows,device in ((sound,mic),(silent,None)):
  if rows:
   speed=rows[0][2]
   label='Gravar '+('com microfone' if device else 'SEM microfone')+f' · {speed:.1f} FPS'+(' · risco de travar' if speed<24 else '')
   options.append((label,[rows[0]],device))
 if not options:
  tone529(390);tone529(390)
  raise ValueError('Nenhuma captura funcionou. Veja o diagnóstico no modo digital. '+notes[-1])
 selected=confirm530(options)
 if selected:
  for i in range(5,0,-1):
   state.update(msg=f'Volte ao desenho. Gravação em {i} s…')
   if screen528.wait(1) or stop529():return None
 return selected

def tone529(hz):
 if os.name=='nt':
  try:ctypes.windll.kernel32.Beep(hz,180)
  except OSError:pass

def mic528():
 r=sp.run([engine.FF,'-hide_banner','-list_devices','true','-f','dshow','-i','dummy'],capture_output=True,timeout=8,creationflags=sp.CREATE_NO_WINDOW)
 names=re.findall(r'"([^"\r\n]+)"\s+\(audio\)',r.stderr.decode('utf8','replace'))
 m=next((n for n in names if re.search('microf|microph|^mic\\b',n,re.I)),None)
 if not m:raise ValueError('Microfone não identificado. Confira as permissões ou desmarque o microfone.')
 return m

def capture_dir528():
 return Path.home()/'Videos'/'DesenhoFanart'/'Capturas'/current

def finish528(p):
 if p.poll()==None:
  try:p.stdin.write(b'q\n');p.stdin.flush()
  except OSError:pass
  try:p.wait(timeout=12)
  except sp.TimeoutExpired:p.kill();p.wait()
 p.stdin.close()
 return p.returncode

# Acoustic slate. Both markers carry the same random take identifier.
def notes531(code,end):
 return ([6,1] if end else [1,6])+list(code)+([2,0] if end else [4,7])

def wave531(code,end):
 import io,wave
 np=engine.np
 rate=24000
 def tone(hz,duration):
  t=np.arange(round(rate*duration))/rate
  return .45*np.sin(2*np.pi*hz*t)*np.clip(np.minimum(t,duration-t)*100,0,1)
 # Pre-roll wakes the audio device before the measured sequence.
 a=[tone(600,.35),np.zeros(2400)]
 for key in notes531(code,end):
  a.extend([tone(900+key*200,.14),np.zeros(1440)])
 buf=io.BytesIO()
 with wave.open(buf,'wb') as wav:
  wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(rate)
  wav.writeframes((np.concatenate(a)*32767).astype('<i2').tobytes())
 return buf.getvalue()

def signal531(code,end):
 if os.name!='nt':return None
 try:
  data=wave531(code,end)
  fn=ctypes.windll.winmm.PlaySoundW
  fn.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint]
  before=time.monotonic()
  ok=fn(ctypes.create_string_buffer(data),None,6) # memory, synchronous, no default sound
  if ok:return before+.45
 except Exception:pass
 return None

def detect531(pcm,code,end,cache=None):
 np=engine.np
 a=np.frombuffer(pcm,'<i2')
 keys=notes531(code,end) if code else [1,6,None,None,None,None,None,4,7]
 if len(a)<len(keys)*1600:return None
 count=1+(len(a)-320)//80
 if cache is not None and 'power' in cache:power=cache['power']
 else:
  # 40 ms Fourier windows every 10 ms. Bound memory even for long takes.
  frames=np.lib.stride_tricks.as_strided(a,shape=(count,320),strides=(160,2))
  win=np.hanning(320);levels=[]
  for i in range(0,count,512):
   block=frames[i:i+512]*win
   spec=np.abs(np.fft.rfft(block,axis=1))**2
   bins=np.arange(36,93,8)
   target=spec[:,bins-1]+spec[:,bins]+spec[:,bins+1]
   levels.append(target/(spec[:,8:].sum(axis=1,keepdims=True)+1e6))
  power=np.vstack(levels)
  if cache is not None:cache['power']=power
 n=count-20*(len(keys)-1)-10
 if n<=0:return None
 scores=[]
 for j,f in enumerate(keys):
  bands=sum(power[20*j+k:20*j+k+n] for k in (1,4,7,10))/4
  scores.append(bands[:,f] if f is not None else bands.max(axis=1))
 scores=np.stack(scores)
 good=(scores>.13).all(axis=0)
 mean=scores.mean(axis=0)*good
 k=int(mean.argmax())
 if mean[k]<.36:return None
 if np.any((mean>.36)&(np.abs(np.arange(n)-k)>35)):raise ValueError('Mais de um sinal igual. Use um vídeo do celular por gravação.')
 strong=np.flatnonzero((mean>=mean[k]*.92)&(np.abs(np.arange(n)-k)<9))
 return float(np.median(strong)/100+.005)

def audio533(phone,start):
  args=['-v','error','-ss',f'{start:.6f}','-threads',1,'-i',phone,'-t','90','-map','0:a:0','-vn','-ac',1,'-af','aresample=8000:first_pts=0','-f','s16le','-']
  p=engine.launch(args,stdout=sp.PIPE,stderr=sp.DEVNULL)
  try:
   pcm=bytearray()
   while True:
    engine.check();b=p.stdout.read(32768)
    if not b:break
    pcm.extend(b)
   if p.wait():raise ValueError('Não consegui ler o áudio do celular.')
  finally:
   if p.poll() is None:p.kill();p.wait()
   p.stdout.close()
  return pcm

def initial533(phone,code=None):
 for start in (0,87):
  pcm=audio533(phone,start)
  t=detect531(pcm,code,False)
  if t is not None:return start+t
  if len(pcm)<89*16000:break
 raise ValueError('Sinal inicial não identificado. Confira o par ou use o ajuste manual.')

def find531(phone,marks):
 flags=getattr(sp,'CREATE_NO_WINDOW',0)
 desc=sp.run([engine.FF,'-hide_banner','-nostdin','-i',str(phone)],capture_output=True,timeout=20,creationflags=flags).stderr.decode(errors='replace')
 dur=re.search(r'Duration: (\d+):(\d+):([\d.]+)',desc)
 if not dur or 'Video:' not in desc or 'Audio:' not in desc:raise ValueError('Escolha o vídeo original do celular com áudio.')
 h,m,s=map(float,dur.groups());duration=h*3600+m*60+s
 times=[]
 for end in (False,True):
  engine.check()
  start=max(0,duration-90) if end else 0
  state.update(msg='Procurando o sinal '+('final' if end else 'inicial')+' no celular…')
  pcm=audio533(phone,start)
  t=detect531(pcm,marks['code'],end)
  if t is None:raise ValueError('Sinal '+('final' if end else 'inicial')+' não encontrado. Confira a tomada, o som e os primeiros e últimos 90 s.')
  times.append(start+t)
 a,b=marks['points']
 speed=(times[1]-times[0])/(b-a)
 shift=times[0]-a*speed
 if abs(speed-1)>.02 or not -2<shift<100:raise ValueError('Os sinais não correspondem à duração da tela. Confira se houve pausas.')
 return dict(path=str(phone),stamp=stamp(phone),shift=shift,speed=speed,delay=0,begin=a+1.60,end=b-.46)

def output532():
 # Identify the Windows preferred wave output without opening an audio stream.
 if os.name!='nt':return ''
 try:
  mm=ctypes.windll.winmm
  device=ctypes.c_uint();flags=ctypes.c_uint()
  if mm.waveOutMessage(ctypes.c_void_p(-1),0x2015,ctypes.byref(device),ctypes.byref(flags)):return ''
  caps=ctypes.create_string_buffer(84) # WAVEOUTCAPSW
  if mm.waveOutGetDevCapsW(ctypes.c_size_t(device.value),caps,84):return ''
  name=ctypes.wstring_at(ctypes.addressof(caps)+8,32).split('\0',1)[0]
  if name:return hashlib.sha256(name.encode('utf8')+caps.raw[:4]).hexdigest()
 except Exception:pass
 return ''

def profile532(key,delay=None):
 if not key:return None
 path=up.STORE/'latencia532.json'
 try:
  data=json.loads(path.read_bytes()) if path.exists() else {}
  if delay is not None:
   data[key]=int(delay);up.atomic(path,up.encode(data))
  value=data.get(key)
  if type(value)==int and abs(value)<=1500:return value
 except Exception:pass
 return None

def movement532(path,start,length,phone=False):
 # Decode only a few short windows and retain one grayscale frame at a time.
 np=engine.np
 vf='fps=30,scale=288:180:flags=fast_bilinear,format=gray'
 args=['-v','error','-ss',f'{start:.6f}','-threads',2,'-filter_threads',1,'-i',path,'-t',f'{length:.6f}','-map','0:v:0','-an','-vf',vf,'-threads:v',1,'-f','rawvideo','-']
 p=engine.launch(args,stdout=sp.PIPE,stderr=sp.DEVNULL)
 prev=None;trace=[]
 try:
  while True:
   engine.check()
   buf=p.stdout.read(288*180)
   if len(buf)!=288*180:break
   im=np.frombuffer(buf,np.uint8).reshape(180,288)[5:-5,6:-6].astype('int16')
   if prev is not None:
    delta=np.abs(im-prev)
    trace.append(float(np.maximum(delta-(12 if phone else 17),0).sum()))
   prev=im
  if p.wait():return np.array([])
 finally:
  if p.poll() is None:p.kill();p.wait()
  p.stdout.close()
 return np.asarray(trace)

def votes532(x,y,origin=0):
 # The phone is sampled on the uncorrected acoustic timeline.
 np=engine.np
 n=min(len(x),len(y));votes=[]
 if n<175:return votes
 def smooth(v):
  return np.convolve(np.sqrt(v[:n]),[.25,.5,.25],'same')
 x=smooth(x);y=smooth(y)
 for a in range(45,n-45-89,60):
  b=min(n-45,a+150)
  if b-a<100:continue
  u=x[a:b].copy()
  if np.count_nonzero(u>4)<25:continue
  u=np.minimum(u,np.percentile(u,97))
  if u.std()<max(1,u.mean()*.1):continue
  u-=u.mean()
  v=y[np.arange(-45,46)[:,None]+np.arange(a,b)]
  v=np.minimum(v,np.percentile(v,96,axis=1)[:,None])
  v-=v.mean(axis=1,keepdims=True)
  r=(v*u).sum(axis=1)/(np.sqrt((v*v).sum(axis=1)*(u*u).sum())+1e-8)
  k=int(r.argmax());peak=float(r[k])
  contrast=peak-max(r[np.abs(np.arange(len(r))-k)>4])
  if 0<k<90 and peak>=.35 and contrast>=.045:
   votes.append((origin+a,45-k,round(peak,3)))
 return votes

def estimate532(votes):
 # Demand agreement across different stretches. Ignore ambiguous periodic motion.
 if not votes:return None
 groups=[[v for v in votes if abs(v[1]-k)<=1] for k in range(-44,45)]
 best=max(groups,key=lambda g:(len(g),sum(v[2] for v in g)))
 if len(best)<3 or len(best)<.60*len(votes) or max(v[0] for v in best)-min(v[0] for v in best)<150:return None
 if sum(v[2] for v in best)/len(best)<.42:return None
 return int(round(float(engine.np.median([v[1] for v in best]))*100/3))

def measure532(screen,pair):
 np=engine.np
 span=pair['end']-pair['begin']
 if span<8:return None
 length=min(16,span)
 offsets=[0] if span<=16 else ([0,span-length] if span<42 else [0,(span-length)/2,span-length])
 votes=[]
 for i,off in enumerate(offsets):
  state.update(progress=int(10+75*i/len(offsets)),msg=f'Calibrando a mesa · trecho {i+1} de {len(offsets)}…')
  start=pair['begin']+off
  phone_start=pair['shift']+start*pair['speed']
  if phone_start<0:continue
  x=movement532(screen,start,length)
  y=movement532(Path(pair['path']),phone_start,length*pair['speed']+.1,True)
  if len(y)<150:continue
  y=np.interp(np.arange(min(len(x),int(len(y)/pair['speed'])))*pair['speed'],np.arange(len(y)),y)
  for vote in votes532(x,y,round(off*30)):
   if all(abs(vote[0]-v[0])>=45 for v in votes):votes.append(vote)
 result=estimate532(votes)
 return None if result is None else int(round(result*pair['speed']))

def pairjob531(f,phone,retry=False):
 global result
 try:
  before=stamp(phone)
  item=projects[current]['signals531'][str(f)]
  old=item.get('pair',{})
  if retry and (not before or before!=old['stamp']):raise ValueError('Conecte o vídeo original do celular ou use Trocar celular.')
  pair=dict(old) if retry else find531(phone,item)
  if before!=pair['stamp']:raise ValueError('O vídeo do celular mudou durante a leitura.')
  engine.check()
  key=item.get('output532')
  # Older captures predate device metadata. Only associate them on explicit calibration.
  if key is None and retry:key=output532()
  previous=profile532(key)
  same=old.get('stamp')==before and old.get('path')==str(phone)
  screen=source(f)
  method='sinais';measured=None
  if not retry and same and item.get('method532')=='manual':
   pair['delay']=old['delay'];method='manual'
  elif not retry and previous is not None:
   pair['delay']=previous;method='salva para esta saída'
  else:
   if screen:
    try:measured=measure532(screen,pair)
    except (OSError,ValueError,sp.SubprocessError):measured=None
   if measured is not None:
    method='automática';pair['delay']=measured
   elif retry:
    raise ValueError(('Não houve movimento suficiente com correspondência confiável.' if screen else 'Localize a captura da tela no PC para calibrar.')+' Compensação anterior mantida.')
   elif same:
    pair['delay']=old['delay'];method=item.get('method532','anterior')
  engine.check()
  if stamp(phone)!=before:raise ValueError('O arquivo do celular mudou durante a calibração.')
  with lock:
   engine.check()
   item['pair']=pair;item['method532']=method
   if key:item['output532']=key
   saveproject();result=None
  if measured is not None and key:
   if profile532(key,measured)!=measured:method+=' · só nesta tomada'
  msg=f"Celular sincronizado · {pair['delay']} ms · {method}. Gere a prévia para conferir."
  if method=='sinais':msg+=' Sem calibração visual confiável. Use Recalibrar ou Ajustar Bluetooth.'
 except engine.Cancelled:msg='Sincronização cancelada.'
 except ValueError as e:msg=str(e)
 except Exception:msg='Falha ao ler o celular ou salvar o projeto. Confira o arquivo e o espaço disponível.'
 finally:
  with lock:state.update(msg=msg,busy=False,taskKind='',taskLabel='',progress=0)

def signalinfo531(f):
 item=projects.get(current,{}).get('signals531',{}).get(str(f))
 return item if item and item.get('stamp')==stamps.get(f) else None

def pairs531():
 return {str(f):item['pair'] for f in files if (item:=signalinfo531(f)) and item.get('pair')}

def panel531(f):
 item=signalinfo531(f)
 if not item or not (item.get('points') or item.get('pair')) or item.get('pair',{}).get('recovered533'):return None
 pair=item.get('pair',{})
 return dict(name=Path(pair['path']).name if pair else '',delay=pair.get('delay',0),method=item.get('method532',''))

def pairaction531(op,d):
 global result
 f=files[int(d['index'])];item=signalinfo531(f)
 if not item:raise ValueError('Esta captura não tem dois sinais. Grave uma nova tomada com a versão 0.5.31.')
 if op in ('pair531','calibrate532'):
  retry=op=='calibrate532'
  if retry:
   if not item.get('pair'):raise ValueError('Sincronize o celular primeiro.')
   chosen=[Path(item['pair']['path'])]
  else:
   chosen=pick('locate')
   if not chosen:return
   if chosen[0] in files:raise ValueError('Escolha o vídeo da mesa separado da lista de gravações.')
  engine.stop.clear()
  state.update(busy=True,taskKind='video',taskLabel='Sincronizar celular',progress=0,msg='Lendo o áudio do celular…')
  threading.Thread(target=pairjob531,args=(f,chosen[0],retry),daemon=True).start()
  return
 if op=='unlink531':item.pop('pair',None)
 else:
  item['pair']['delay']=max(-1500,min(1500,int(d['delay'])))
  item['method532']='manual'
 result=None;saveproject();state.update(msg='Montagem atualizada. Gere a prévia novamente.')

# Recovery is non-destructive. A linked phone remains in the project and retains
# its original Drive identity, but is not appended as another full-length clip.
def journal533(path):
 key=hashlib.sha256(str(path).encode()).hexdigest()
 return up.STORE/'sinais533'/(key+'.json')

def write533(dest,code,position):
 try:
  path=journal533(dest);path.parent.mkdir(exist_ok=True,parents=True)
  up.atomic(path,up.encode(dict(code=code,first=position)))
 except OSError:pass

def timing533(f):
 item=signalinfo531(f)
 if item and item.get('code'):return item
 try:
  data=json.loads(journal533(f).read_bytes())
  if len(data['code'])==5 and 0<data['first']<60:return data
 except (OSError,KeyError,TypeError,ValueError):pass
 return {}

def duration533(f):
 flags=getattr(sp,'CREATE_NO_WINDOW',0)
 desc=sp.run([engine.FF,'-hide_banner','-nostdin','-i',str(f)],capture_output=True,timeout=25,creationflags=flags).stderr.decode(errors='replace')
 m=re.search(r'Duration: (\d+):(\d+):([\d.]+)',desc)
 if not m or 'Video:' not in desc:raise ValueError('Não foi possível ler '+f.name)
 return int(m[1])*3600+int(m[2])*60+float(m[3])

def recovered533():
 return {Path(k):v for k,v in pairs531().items() if v.get('recovered533')}

def calc533(pair):
 start=pair['shift']-pair.get('delay',0)/1000
 rate=pair['speed']
 a=max(0,-start/rate);b=min(pair['screenDuration'],(pair['phoneDuration']-start)/rate)
 if not -10<start<200 or not .95<=rate<=1.05 or b-a<3:raise ValueError('Confira os tempos. Sem sobreposição suficiente para a montagem.')
 pair.update(begin=a,end=b,tailStart=min(pair['phoneDuration'],start+rate*b))
 return pair

def adjust533(pair,offset,drift):
 speed=1+float(drift)/1000/pair['screenDuration']
 return calc533(dict(pair,shift=float(offset),speed=speed,delay=0,method='Ajuste manual'))

def match533(f,g,screen,phone,manual,tail):
 marks=timing533(f)
 engine.check()
 sd=duration533(screen);pd=duration533(phone)
 base=dict(recovered533=True,screenDuration=sd,phoneDuration=pd,path=str(g),stamp=stamps[g],tail=tail)
 if manual is not None:return adjust533(base,*manual)
 state.update(msg='Localizando sinal inicial · '+g.name)
 sync=None
 if marks.get('points'):
  try:sync=find531(phone,marks)
  except ValueError:pass
 if sync:
  method='Dois sinais'
 else:
  t=initial533(phone,marks.get('code'))
  origin=marks.get('first',(marks.get('points') or [1.45])[0])
  sync=dict(shift=t-origin,speed=1.,delay=0)
  method='Sinal inicial'+(' estimado' if not marks.get('code') else '')
 pair=calc533(dict(base,method=method,**{k:sync[k] for k in ('shift','speed','delay')}))
 # Measure residuals on the real files, including a check near the end.
 temp=dict(pair,path=str(phone))
 visual=measure532(screen,temp)
 if visual is not None:
  pair['delay']=visual;pair['method']+=' + ajuste visual'
  if sync.get('speed') and method=='Dois sinais' and marks.get('output532'):profile532(marks['output532'],visual)
 else:
  prior=profile532(marks.get('output532'))
  if prior is not None:pair['delay']=prior;pair['method']+=' + perfil salvo'
  pair['method']+=' · confira a prévia'
 return calc533(pair)

def automatic540(screens,phones):
 # Only one-to-one acoustic matches. Never infer a link from the import order.
 codes={f:timing533(f).get('code') for f in screens}
 edges=[]
 for i,g in enumerate(phones):
  engine.check()
  state.update(msg=f'Identificando celular {i+1} de {len(phones)}…')
  path=source(g)
  if not path:continue
  matches=set()
  try:
   for start in (0,87):
    pcm=audio533(path,start);cache={}
    for f,code in codes.items():
     engine.check()
     if code and detect531(pcm,code,False,cache) is not None:matches.add(f)
    if len(pcm)<89*16000:break
  except (ValueError,OSError,sp.SubprocessError):continue
  edges.extend((f,g) for f in matches)
 return [(f,g,None,False) for f,g in edges if sum(x==f for x,_ in edges)==1 and sum(y==g for _,y in edges)==1]

def sync540(screens,phones):
 try:
  rows=automatic540(screens,phones)
  if rows:
   recoveryjob533(rows,len(phones)-len(rows));return
  msg='Sem correspondência segura. Confira os pares em Opções avançadas.'
 except engine.Cancelled:msg='Sincronização cancelada.'
 except Exception as exc:msg='Confira os pares em Opções avançadas. '+str(exc)
 with lock:state.update(busy=False,msg=msg,progress=0,taskKind='',taskLabel='')

def recoveryjob533(rows,pending=0):
 global result
 done=0;errors=0
 try:
  for i,(f,g,manual,tail) in enumerate(rows):
   engine.check()
   state.update(msg=f'Recuperando par {i+1} de {len(rows)}…',progress=int(100*i/len(rows)))
   try:
    with tempfile.TemporaryDirectory(dir=scratch.name) as tmp:
     resolver=MediaResolver({v:source(v) for v in (f,g)},Path(tmp))
     screen=resolver(f);resolver.pin533=f
     phone=resolver(g)
     pair=match533(f,g,screen,phone,manual,tail)
     engine.check()
    with lock:
     p=projects[current]
     item=dict(signalinfo531(f) or timing533(f))
     item.update(pair=pair,stamp=stamps[f],method532=pair['method'])
     if p.get('crop540') and g not in cuts:cuts[g]=list(p['crop540'])
     p.setdefault('signals531',{})[str(f)]=item
     p.setdefault('issues533',{}).pop(str(f),None)
     result=None;saveproject()
    done+=1
   except engine.Cancelled:raise
   except Exception as exc:
    with lock:
     projects[current].setdefault('issues533',{})[str(f)]=str(exc)[:280]
     saveproject()
    errors+=1
  msg=f'{done} par(es) recuperado(s). '+(f'{errors} pendente(s). Veja Recuperar pares antes da montagem.' if errors else 'Confira os tempos e gere a prévia.')
  if pending:msg+=f' Confira {pending} vídeo(s) sem par em Opções avançadas.'
 except engine.Cancelled:msg=f'Cancelado. {done} par(es) salvo(s).'
 except Exception as exc:msg='Falha ao salvar recuperação · '+str(exc)
 finally:
  with lock:state.update(busy=False,msg=msg,progress=0,taskKind='',taskLabel='')

def screen533(f):
 return f.name.lower().startswith('tela_') or bool(signalinfo531(f))

def report534(values):
 good=[v for v in values if v is not None]
 label='Início / meio / fim · '+' / '.join('?' if v is None else f'{v:+d} ms' for v in values)
 if len(good)>=2 and max(good)-min(good)>=135:msg='Possível variação de sincronia'
 elif any(abs(v)>=135 for v in good):msg='Possível atraso constante' if len(good)==3 else 'Confira o atraso'
 elif len(good)<3:msg='Movimento insuficiente para confirmar'
 else:msg='Sem desvio evidente nas amostras'
 return label+' · '+msg

def verify534(f,pair):
 g=Path(pair['path'])
 try:
  with tempfile.TemporaryDirectory(dir=scratch.name) as tmp:
   resolver=MediaResolver({v:source(v) for v in (f,g)},Path(tmp))
   screen=resolver(f);resolver.pin533=f
   phone=resolver(g)
   span=pair['end']-pair['begin'];length=min(16,span/3)
   values=[]
   for i,off in enumerate((0,(span-length)/2,span-length)):
    engine.check()
    state.update(progress=10+30*i,msg='Conferindo movimento da caneta · '+str(i+1)+'/3')
    start=pair['begin']+off
    rate=pair['speed'];pos=max(0,pair['shift']-pair['delay']/1000+start*rate)
    value=None
    if length>=8:
     a=movement532(screen,start,length)
     b=movement532(phone,pos,length*rate+.1,True)
     if len(b)>150:
      y=engine.np.interp(engine.np.arange(min(len(a),int(len(b)/rate)))*rate,engine.np.arange(len(b)),b)
      value=estimate532(votes532(a,y))
    values.append(value)
   engine.check()
   msg=report534(values)
   with lock:
    projects[current].setdefault('checks534',{})[str(f)]=[pair,msg]
    saveproject()
 except engine.Cancelled:msg='Verificação cancelada.'
 except Exception as exc:msg='Não foi possível conferir o par. '+str(exc)[:160]
 finally:
  with lock:state.update(busy=False,msg=msg,progress=0,taskKind='',taskLabel='')

def rows533():
 out=[]
 for i,f in enumerate(files):
  if not screen533(f):continue
  row=dict(i=i,error=projects[current].get('issues533',{}).get(str(f),''))
  pair=(signalinfo531(f) or {}).get('pair',{})
  if pair.get('recovered533'):
   cam=Path(pair['path'])
   saved=projects[current].get('checks534',{}).get(str(f))
   if saved and saved[0]==pair:row['check534']=saved[1]
   row.update(j=files.index(cam) if cam in files else -1,method=pair['method'],offset=round(pair['shift']-pair['delay']/1000,3),
    drift=round((pair['speed']-1)*pair['screenDuration']*1000),common=pair['end']-pair['begin'],tail=pair['tail'],remaining=max(0,pair['phoneDuration']-pair['tailStart']),missing=max(0,pair['screenDuration']-pair['end']))
  out.append(row)
 return out

def action533(op,d):
 global result
 if activeJob:raise ValueError('Aguarde a transferência ou pause o Drive.')
 if d.get('project')!=current or d.get('names')!=[f.name for f in files]:raise ValueError('O projeto mudou. Confira os pares.')
 p=projects[current];cleanup525.clear();state.pop('review525',None)
 if op!='recover533':
  f=files[int(d['index'])];item=signalinfo531(f)
  if not item or not item.get('pair',{}).get('recovered533'):raise ValueError('Recupere o par primeiro.')
  if op=='verify534':
   pair=item['pair']
   if Path(pair['path']) not in files:raise ValueError('Localize o celular antes de conferir.')
   engine.stop.clear()
   state.update(busy=True,taskKind='video',taskLabel='Sincronia',progress=0,msg='Abrindo par…')
   threading.Thread(target=verify534,args=(f,dict(pair)),daemon=True).start();return
  if op=='split533':item.pop('pair');p.get('issues533',{}).pop(str(f),None)
  elif op=='tail533':item['pair']['tail']=bool(d['tail'])
  else:item['pair']=adjust533(item['pair'],d['offset'],d.get('drift',0))
  result=None;saveproject();state.update(msg='Projeto atualizado. Gere a prévia novamente.');return
 rows=[];used={Path(pair['path']):Path(k) for k,pair in pairs531().items()}
 for r in d['rows']:
  f=files[int(r['i'])];g=files[int(r['j'])]
  if not screen533(f) or screen533(g) or (g in used and used[g]!=f) or any(a==f for a,*_ in rows):raise ValueError('Use uma câmera diferente para cada tela. Desvincule pares antigos antes de trocá-los.')
  if not stamps.get(g) or not stamps.get(f):raise ValueError('Localize os originais do par primeiro.')
  used[g]=f
  rows.append((f,g,r.get('manual'),bool(r.get('tail'))))
 if not rows:raise ValueError('Escolha a gravação do celular de cada tela.')
 engine.stop.clear()
 state.update(busy=True,taskKind='video',taskLabel='Recuperação',msg='Preparando pares…',progress=0)
 threading.Thread(target=recoveryjob533,args=(rows,),daemon=True).start()

def render533(pairs):
 phones={Path(q['path']) for q in pairs.values() if q.get('recovered533')}
 order=[];tails={}
 for f in files:
  if f in phones:continue
  order.append(f)
  pair=pairs.get(str(f))
  if not pair or not pair.get('recovered533'):continue
  g=Path(pair['path'])
  if g not in files or stamps.get(g)!=pair['stamp']:raise ValueError('Confira a câmera em Recuperar pares.')
  if pair['tail'] and pair['phoneDuration']-pair['tailStart']>=1.5:
   order.append(g);tails[str(g)]=pair['tailStart']
 return order,tails

def run528(rect,codec,dest,mic,backend='GDI'):
 p,info,reader=progress529(capture_args528(rect,codec,dest,mic,backend))
 started=time.monotonic();last=started;reason='';size=0;tick=-1
 history=[];warned=False;mode=tag529(backend,codec)
 code531=[secrets.randbelow(8) for _ in range(5)]
 trial530.marks=None;first531=None;last531=None
 try:
  while p.poll()==None:
   if screen528.wait(.1) or stop529():
    if first531:
     state.update(msg='Sinal final · mantenha o celular gravando…')
     last531=signal531(code531,True)
    break
   now=time.monotonic();elapsed=int(now-started)
   if elapsed==tick:continue
   tick=elapsed
   # The renderer can sleep while the user draws. Only the capture process and disk decide liveness.
   if shutil.disk_usage(dest.parent).free<1024**3:reason='Pouco espaço no PC.';break
   n=dest.stat().st_size if dest.exists() else 0
   if n>size:last=now;size=n
   if now-last>16:reason='Gravação sem progresso.';break
   frames=info['frames']
   if frames and not state.get('live528'):
    state.update(live528=True,msg='Emitindo sinal inicial…')
    pos,at=info.get('anchor533',(frames/30,now))
    first531=signal531(code531,False)
    if first531:
     trial530.initial533=(code531,max(.01,pos+first531-at))
     write533(dest,*trial530.initial533)
    if first531 is None:tone529(880)
    history=[];continue
   if frames:history=(history+[(now,frames)])[-6:]
   fps='medindo FPS'
   if len(history)==6:
    rate=fps529(frames-history[0][1],now-history[0][0])
    fps=f'{rate:.1f} FPS'
    if rate<24 and elapsed>=7:
     fps+=' · Atenção, possível travamento'
     if not warned:tone529(390);tone529(390);warned=True
   state.update(msg=f'{"Gravando" if state.get("live528") else "Iniciando"} · {mode} · {fps} · {elapsed//60:02}:{elapsed%60:02} · {n/1e6:.1f} MB · Ctrl + Shift + F9 para parar')
  else:reason='Captura interrompida pelo gravador.'
 finally:
  if first531 and last531:trial530.marks=(code531,first531,last531,time.monotonic())
  code=finish528(p);reader.join(2)
  state.update(frames529=info['frames'],source529=mode+(' com microfone' if mic else ' sem microfone'),warning529=warned)
  if code:reason=problem530(info,code)
 return reason or ('Encerramento inesperado.' if code else '')

def select540():
 msg='Seleção cancelada.'
 try:
  for i in range(5,0,-1):
   state.update(msg=f'Abra o FireAlpaca. Seletor em {i} s…')
   if screen528.wait(1):return
  rect=region528()
  if rect and not screen528.is_set():
   with lock:
    projects[current]['area540']=list(rect);saveproject()
   msg='Área salva. Inicie o celular antes da captura.'
 except Exception as exc:msg='Não foi possível selecionar a área. '+str(exc)
 finally:
  with lock:state.update(busy=False,record528=False,msg=msg,taskKind='',taskLabel='')

def record528(use_mic,area=None):
 global revision,result
 msg='Seleção cancelada.';dest=None
 try:
  root=capture_dir528();root.mkdir(parents=True,exist_ok=True)
  if shutil.disk_usage(root).free<2*1024**3:raise ValueError('Libere pelo menos 2 GB no disco para iniciar.')
  notes=[];mic=None
  if use_mic:
   try:mic=mic528()
   except (OSError,sp.TimeoutExpired,ValueError) as exc:
    notes.append(str(exc) if isinstance(exc,ValueError) else 'Não foi possível consultar o microfone.')

  codec=encoder528()
  for i in (5,4,3,2,1):
   state.update(msg=f'Abra o FireAlpaca. Captura em {i} s…' if area else f'Abra o FireAlpaca. Seletor em {i} s…')
   if screen528.wait(1):return
  state.update(msg='Arraste sobre a área do desenho. Esc cancela.')
  rect=parse528(','.join(map(str,area))) if area else region528()
  if not rect or screen528.wait(.45):return
  with lock:
   projects[current]['area540']=list(rect);saveproject()
  if time.monotonic()-seen528>75 and os.name=='nt':raise ValueError('Abra o editor novamente para gravar.')
  # DXGI output 0 is unambiguous only with a single monitor.
  backends=['GDI']
  if os.name=='nt' and ctypes.windll.user32.GetSystemMetrics(80)==1:backends.insert(0,'DXGI')
  selected=select530(rect,use_mic,mic,backends,[codec,cpu528()],notes)
  if not selected or stop529():return
  choices,mic=selected
  output=output532()
  for backend,enc,rate in choices:
   dest=root/('Tela_'+time.strftime('%Y%m%d_%H%M%S')+'_'+secrets.token_hex(3)+'.mp4')
   if screen528.is_set():return
   state.update(msg=f'Iniciando · {tag529(backend,enc)} · teste {rate:.1f} FPS',frames529=0,warning529=False)
   trial530.marks=None;trial530.initial533=None
   reason=run528(rect,enc,dest,mic,backend)
   if state.get('live528') or screen528.is_set() or (dest.exists() and dest.stat().st_size>2048):break
  state.update(msg='Conferindo a gravação…')
  if not dest.exists() or not dest.stat().st_size:raise ValueError(reason or 'Nenhum arquivo foi gravado.')
  inspect(dest)
  if meta.get(dest,{}).get('error'):raise ValueError('Captura curta ou inválida. Confira o arquivo em '+str(dest))
  avg=fps529(state.get('frames529',0),meta[dest]['duration'])
  summary=f"{state.get('source529','')} · média {avg:.1f} FPS"
  if avg<24 or state.get('warning529'):reason+=' Queda de FPS detectada.'
  if trial530.marks:
   key,one,two,stopped=trial530.marks
   # Project both marker positions from the same clock onto the finalized MP4.
   origin=stopped-meta[dest]['duration']
   a,b=one-origin,two-origin
   if a>=0 and b-a>=5:
    projects[current].setdefault('signals531',{})[str(dest)]=dict(code=key,points=[a,b],stamp=stamp(dest),output532=output if output==output532() else '')
    summary+=' · Sinais registrados'
   else:summary+=' · Sinais incompletos ou tomada curta'
  elif trial530.initial533:
   key,position=trial530.initial533
   projects[current].setdefault('signals531',{})[str(dest)]=dict(code=key,first=position,stamp=stamp(dest),output532=output)
   summary+=' · Sinal inicial salvo. Use Recuperar pares.'
  else:summary+=' · Sem sinais de sincronização'
  projects[current]['capture529']=summary+(' · Confira possíveis travamentos.' if reason else '')
  with lock:
   files.append(dest);stamps[dest]=stamp(dest);revision+=1;result=None
   cleanup525.clear();state.pop('review525',None)
   if drive_auto() and not reason:queue_drive(dest)
   saveproject()
  msg=(reason+' Confira o trecho salvo. ' if reason else 'Gravação adicionada. ')+summary+' · '+str(dest)
 except ValueError as e:msg=str(e)
 except Exception:msg='Falha ao gravar ou salvar o projeto. Confira '+str(dest or capture_dir528())
 finally:
  with lock:state.update(busy=False,live528=False,record528=False,progress=0,msg=msg,taskKind='',taskLabel='')


def act(op,d):
 global audio,folder,result,current,revision
 if op=='cancel':
  if state.get('record528'):screen528.set();state.update(msg='Encerrando captura…')
  else:engine.stop.set()
  return
 if op=='accept530':
  index=d.get('option')
  if state.get('ask530') and d.get('request')==state['ask530'] and type(index)==int and 0<=index<len(state['options530']) and not decision530.is_set():
   state['answer530']=index;decision530.set()
  return
 if op in ('digital528','record528','folder528','select540'):
  if state['busy']:return
  if op=='digital528':
   if d.get('project',current)!=current:raise ValueError('Confira o projeto aberto.')
   if d.get('enabled') and not projects[current].get('area540'):
    area=next((q['area540'] for q in reversed(list(projects.values())) if q.get('area540')),None)
    if area:projects[current]['area540']=list(area)
   if not d.get('enabled') and pairs531():raise ValueError('Desvincule os pares antes de mudar para desenho tradicional.')
   projects[current]['digital528']=bool(d.get('enabled'));saveproject();return
  if os.name!='nt':raise ValueError('A captura exige Windows.')
  if op=='folder528':
   root=capture_dir528();root.mkdir(parents=True,exist_ok=True);os.startfile(str(root));return
  if not projects[current].get('digital528'):raise ValueError('Ative o modo digital.')
  if activeJob or up.working:raise ValueError('Aguarde a tarefa atual ou pause o Drive.')
  if projects[current].get('finished'):raise ValueError('Reabra o projeto antes de gravar.')
  screen528.clear();state.pop('report530',None)
  state.update(busy=True,record528=True,live528=False,taskKind='video',taskLabel='Captura',progress=0,msg='Preparando a captura…')
  if op=='select540':
   threading.Thread(target=select540,daemon=True).start();return
  threading.Thread(target=record528,args=(bool(d.get('mic')),projects[current].get('area540')),daemon=True).start();return
 if state['busy']:return
 if op in ('art534','clear534'):
  if op=='art534':
   chosen=pick('icon')
   if not chosen:return
   path=chosen[0]
   if path.suffix.lower() not in ('.png','.jpg','.jpeg','.webp'):raise ValueError('Use PNG, JPG ou WebP.')
   engine.art534(path,360)
   projects[current]['art534']=str(path)
  else:projects[current].pop('art534',None)
  result=None;saveproject();state.update(msg='Desenho final atualizado. Gere a prévia novamente.');return
 if op in ('verify534','recover533','split533','tail533','align533'):action533(op,d);return
 if op in ('pair531','delay531','unlink531','calibrate532'):
  if activeJob:raise ValueError('Aguarde a transferência ou pause o Drive.')
  cleanup525.clear();state.pop('review525',None)
  pairaction531(op,d);return
 if op=='peek526':start_peek526(d);return
 if op in ('review525','locate525','erase525'):cleanup_start525(op,d);return
 if op in ('open','new','duplicate','deleteproject','rename','add','remove','run','locate','driveAuth','driveForget'):
  cleanup525.clear();state.pop('review525',None)
 if activeJob.get('drive') and op in ('open','new','duplicate','deleteproject','locate','exit'):
  raise ValueError('Pause o Drive em Gerenciar arquivos antes de trocar de projeto ou sair.')
 if op in ('driveAuth','driveForget','pcCopy','pcOpen','driveSend','driveRestore','driveRefresh','driveAuto','drivePause'):archive_start(op,d);return
 if op=='studioSave':state.update(msg='Legendas e textos salvos no projeto.');return
 if op=='captions':
  p=projects[current];prev=preview_info()
  if not prev or not audio or not audio.is_file() or not p.get('script','').strip():raise ValueError('Gere a prévia, selecione a narração e preencha o roteiro.')
  if ai_panel()['stale']:raise ValueError('Sincronize a voz com a montagem e o roteiro atuais.')
  engine.stop.clear();state.update(taskKind='voice',taskLabel='Legendas',busy=True,progress=5,msg='Analisando os intervalos de fala…')
  threading.Thread(target=caption_job,args=(p,prev['seconds']),daemon=True).start();return
 if op=='performance':
  up.save(render517=bool(d.get('renderGPU')),fastTemp514=bool(d.get('fastTemp')),idle514=bool(d.get('idle')),gpu514=bool(d.get('gpu')))
  state.update(msg='Preferências de desempenho salvas.');return
 if op in ('trim','untrim'):start_trim(op,d);return
 if op.startswith('ai'):ai_act(op,d);return
 if op in ('undo','channel','check','zip','prepare'):manage(op,d);return
 if op in ('dragon','restoreicon'):
  if op=='restoreicon' and not icon.is_file():raise ValueError('Escolha uma imagem primeiro.')
  up.save(custom_icon_047=op=='restoreicon')
  state.update(msg='Ícone salvo. Reabra o editor para aplicar à janela. Para atualizar o atalho, clique em Criar atalho.')
  return
 if op=='icon':chooseicon();return
 if op=='shortcut':
  try:shortcut()
  except sp.CalledProcessError:state.update(msg='Confira se já existe um atalho DesenhoFanart na Área de Trabalho.')
  return
 p=projects[current]
 if op=='save':saveproject();state.update(msg='Projeto salvo neste PC.');return
 if op in ('new','rename','duplicate'):
  name=d['name'].strip()
  if not name or len(name)>60:raise ValueError('Use de 1 a 60 caracteres.')
  if op=='new':
   digital=bool(d.get('digital'))
   previous=next((q for q in [p,*reversed(list(projects.values()))] if bool(q.get('digital528'))==digital),{})
   newproject(name,previous.get('prefs'),digital)
   if digital and previous.get('area540'):projects[current]['area540']=list(previous['area540'])
  elif op=='rename':projects[current]['name']=name;revision+=1
  else:
   ident=secrets.token_hex(8);projects[ident]=json.loads(up.encode(projects[current]));projects[ident].update(name=name,finished=False)
   for field in ('jobs','offer','finalRef','finalThumb','final525','finalStamp525','burnedPath'):projects[ident].pop(field,None)
   for rec in projects[ident].get('copies',{}).values():rec['pending']=False
   projects[ident].pop('prefix',None);projects[ident].pop('export',None);activate(ident)
  return
 if op=='finish':projects[current]['finished']=not projects[current]['finished'];return
 if op=='deleteproject':
  if d.get('confirm')!=current:return
  del projects[current]
  if projects:activate(next(iter(projects)))
  else:newproject('Meu desenho')
  return
 if op=='locate':
  old=files[int(d['index'])]
  chosen=pick('locate')
  if chosen:
   replaceclip(int(d['index']),chosen[0]);result=None
   if p.get('jobs'):p['jobs']=[j for j in p['jobs'] if j['path']!=str(old) or j['final']]
  return
 if op=='open':
  activate(d['id']);saveproject()
  if activeJob or not any(not source(f) for f in files):return
  if any(not source(f) and archive_record(f).get('checked') for f in files):
   state.update(msg='Gere a prévia para usar temporários do Drive. Recuperar ausentes salva cópias permanentes.');return
  state.update(msg='Localize as gravações ausentes para continuar.');return
 if op=='style':up.save(dark=bool(d['dark']),window=bool(d['window']));return
 if op=='frame':
  f=files[int(d['index'])]
  if d.get('reset'):cuts.pop(f,None)
  else:
   rect=[int(x) for x in d['rect']]
   if len(rect)!=4 or any(x<0 or x>1000 for x in rect) or min(rect[2:])<100 or rect[0]+rect[2]>1000 or rect[1]+rect[3]>1000:raise ValueError('Recorte inválido.')
   cuts[f]=rect
  cams={Path(v['path']) for v in recovered533().values()}
  if d.get('all540') and f in cams:
   p['crop540']=cuts.get(f)
   for cam in cams:
    if cam not in files:continue
    if f in cuts:cuts[cam]=list(cuts[f])
    else:cuts.pop(cam,None)
  result=None;state.update(msg='');return
 if op=='prefs':
  if up.cfg.get('prefs')!=preferences(d):up.save(prefs=preferences(d))
  return
 if op=='exit':
  if up.working:
   state.update(msg='Aguarde a verificação de atualização antes de encerrar.')
   return
  saveproject()
  state.update(closing=True)
  return
 if op=='show' and result:os.startfile(str(result.parent));return
 if op=='play' and result:os.startfile(str(result));return
 if op in ('add','sync540') and d.get('phones540') and (activeJob or up.working):
  raise ValueError('Pause a transferência ou aguarde o fim da tarefa para sincronizar.')
 if op in ['add','audio','folder','sync540']:
  chosen=files[:] if op=='sync540' else pick(op)
  if not chosen:return
  if op in ('add','sync540'):
   if op=='add' and any(str(f)==v['path'] for f in chosen for v in pairs531().values()):raise ValueError('A câmera da mesa já está vinculada à tela.')
   if op=='add' and any(f in files and stamp(f)!=stamps.get(f) for f in chosen):raise ValueError('Há uma gravação diferente com o mesmo caminho. Renomeie o novo arquivo e adicione novamente.')
   for f in chosen:
    if f not in files:
     inspect(f);files.append(f);stamps[f]=stamp(f);links.pop(f,None)
     if not meta[f].get('error'):
      if drive_auto():queue_drive(f)
   if d.get('phones540') and p.get('digital528'):
    result=None;saveproject()
    linked=pairs531();taken={Path(v['path']) for v in linked.values()}
    screens=[f for f in files if screen533(f) and str(f) not in linked]
    phones=[g for g in files if not screen533(g) and g not in taken]
    if screens and phones:
     engine.stop.clear()
     state.update(busy=True,taskKind='video',taskLabel='Sincronia',progress=0,msg='Procurando sinais…')
     threading.Thread(target=sync540,args=(screens,phones),daemon=True).start()
    else:state.update(msg='Adicione as duas gravações de cada parte ou confira os pares existentes.')
    return
  elif op=='audio':audio=chosen[0]
  else:folder=chosen[0]
 elif op=='mute':audio=None
 elif op=='move':
  i,j=int(d['index']),int(d['to'])
  if 0<=i<len(files) and 0<=j<len(files):files.insert(j,files.pop(i))
  saveproject()
 elif op in ['up','down','remove']: 
  i=int(d['index']);j=i+(1 if op=='down' else -1)
  if op=='remove':
   if any(files[i] in (screen,Path(pair['path'])) for screen,pair in recovered533().items()):raise ValueError('Desvincule o par em Recuperar pares antes de remover.')
   if activeJob.get('path')==str(files[i]):raise ValueError('Pause o Drive antes de remover a gravação.')
   if p.get('jobs'):p['jobs']=[j for j in p['jobs'] if j['path']!=str(files[i]) or j['final']]
   archive_record(files[i]).pop('pending',None)
   f=files.pop(i);links.pop(f,None);images.pop(meta.pop(f,{}).get('key'),None);cuts.pop(f,None)
  elif 0<=j<len(files):files[i],files[j]=files[j],files[i]
 elif op=='run':
  if not files:raise ValueError('Selecione seus vídeos.')
  if any(not source(f) and not drive_ready(f) for f in files) and not (d['quality']=='preview' and preview_info() and not projects[current].get('manual')):raise ValueError('Recupere ou localize os vídeos ausentes.')
  if projects[current].get('manual') and (d.get('quality')!='full' or (projects[current].get('preview') or {}).get('timeline')!=timeline()) and not d.get('resetCuts'):raise ValueError('Restaure a montagem anterior ou gere nova prévia para substituir os cortes.')
  if d.get('quality')=='full' and ai_panel()['stale']:raise ValueError('A narração anterior não corresponde à edição atual. Gere outra ou retire o áudio.')
  if audio and not audio.is_file():raise ValueError('Selecione novamente a narração ou retire o áudio.')
  opts=preferences(d);up.save(prefs=opts);opts=dict(opts,quality=d['quality'],cuts={source(f):v for f,v in cuts.items()},durations=[meta[f].get('duration',0) for f in files])
  engine.stop.clear();state.update(taskKind='video',taskLabel='Prévia' if d['quality']=='preview' else 'Exportação',busy=True,progress=0,msg='Preparando os arquivos…');result=None
  threading.Thread(target=work,args=(opts,)).start();return
 result=None;state.update(msg='',progress=0)
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def reply(self,data,mime):
  self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def do_GET(self):
  if self.headers.get('Host')!=host:return self.send_error(404)
  if self.path.split('?')[0]=='/'+token+'/icon':return self.reply(appicon(self.path.endswith('=white'),16 if '?small=' in self.path else 256),'image/png')
  if self.path.startswith('/'+token+'/voice/'):
   track=audio
   if track and track.parent==up.STORE/'narracoes' and str(track)==projects[current].get('mixTrack') and re.fullmatch(r'Voz_[a-f0-9]+[.]wav',track.name) and self.path=='/'+token+'/voice/'+track.name and track.is_file():
    return media(self,track)
   return self.send_error(404)
  if self.path.startswith('/'+token+'/sample/'):
   for voice in voices:
    name='amostra-'+voice+'.wav'
    if self.path=='/'+token+'/sample/'+name:return media(self,up.STORE/name)
   return self.send_error(404)
  if self.path.startswith('/'+token+'/strip/'):
   pr=preview_info();key=self.path.split('/')[-1]
   if not pr or key!=hashlib.sha256(up.encode(pr)).hexdigest()[:20]:return self.send_error(404)
   try:return self.reply(filmstrip(pr,key),'image/jpeg')
   except Exception:return self.send_error(404)
  if self.path.startswith('/'+token+'/thumb/'):
   key=self.path.split('/')[-1]
   if re.fullmatch('[0-9a-f]{64}',key):
    try:return self.reply((up.STORE/'miniaturas'/(key+'.jpg')).read_bytes(),'image/jpeg')
    except OSError:pass
   return self.send_error(404)
  if self.path.startswith('/'+token+'/preview/'):
   pr=preview_info()
   if not pr or self.path.split('/')[-1]!=hashlib.sha256(up.encode(pr)).hexdigest()[:20]:return self.send_error(404)
   return media(self,video=Path(pr['path']))
  peek=re.fullmatch('/'+re.escape(token)+'/amostra526/([a-f0-9]{32})/([012])',self.path)
  if peek and peek[1]==state.get('peek526'):
   return media(self,video=Path(scratch.name)/'amostras526'/peek[1]/(peek[2]+'.mp4'))
  if self.path.startswith('/'+token+'/live526/'):
   key=self.path.split('/')[-1]
   if not re.fullmatch('[a-f0-9]{20}',key):return self.send_error(404)
   return media(self,video=Path(scratch.name)/('live-'+key+'.mp4'))
  if self.path.split('?')[0]=='/'+token+'/video':return media(self)
  if self.path.startswith('/'+token+'/img/') and self.path.split('/')[-1] in images:return self.reply(images[self.path.split('/')[-1]],'image/jpeg')
  if self.path!='/'+token or self.headers.get('Host')!=host:return self.send_error(404)
  self.reply(editor_page(),'text/html; charset=utf-8')
 def do_POST(self):
  global seen528
  if self.path!='/'+token or self.headers.get('Origin')!='http://'+host or self.headers.get('Host')!=host or self.headers.get('X-Editor')!='local':return self.send_error(403)
  with lock:
   keyAccepted=False
   try:
    d=json.loads(self.rfile.read(min(131072,int(self.headers['Content-Length']))))
    op=d['op']
    seen528=time.monotonic()
    if op!='state':
     if not state['busy'] and d.get('settings'):
      prefs=preferences(d['settings'])
      if prefs!=up.cfg.get('prefs'):up.save(prefs=prefs);saveproject()
     if not state['busy'] and d.get('studio'):save_studio(d['studio'])
     if not state['busy'] and d.get('draft'):save_draft(d['draft'])
     if op=='aiKey' and state['busy']:raise ValueError('Aguarde a tarefa atual antes de configurar a chave.')
     act(op,d)
     keyAccepted=op=='aiKey'
     if op in ('new','rename','deleteproject','finish','duplicate','locate','frame','prefs','add','remove','up','down','mute','audio','folder','run'):saveproject()
   except Exception as e:state.update(msg=str(e))
   pump()
   res=dict(state,area540=projects[current].get('area540'),art534=Path(projects[current].get('art534','')).name,recovery533=rows533(),last529=projects[current].get('capture529',''),digital528=projects[current].get('digital528',False),studio=studio_state(),perf=dict(renderGPU=up.cfg.get('render517',False),fastTemp=up.cfg.get('fastTemp514',False),idle=up.cfg.get('idle514',False),gpu=up.cfg.get('gpu514',False),preparing=idleLabel),archive=archive_panel(),sync=dict(active=dict(activeJob),eco=engine.economical()),aiSeconds=int(time.monotonic()-state['aiStarted']) if state.get('aiStarted') else None,keyAccepted=keyAccepted,ai=ai_panel(),current=current,rev=revision,outputID=hashlib.sha256(str(result).encode()).hexdigest()[:20] if result else '',projects=[dict(**summary(p),digital=bool(p.get("digital528")),id=i,cover=cover(p),name=p['name'],finished=p['finished'],count=len(p.get('clips',[]))) for i,p in projects.items()],savedIcon=icon.is_file(),icon=icon.stat().st_mtime_ns if custom_icon() else 0,dark=up.cfg.get("dark",False),window=up.cfg.get("window",False),meta=[dict(meta.get(f,{}),duo531=panel531(f),rect=cuts.get(f),bytes=(stamps.get(f) or [0])[0],driveStatus=drive_status(f),temporary=drive_ready(f) and not source(f),copies='Cópia no PC' if durable(f) else '',missing=not source(f)) for f in files],updates=up.status(),files=[f.name for f in files],audio=audio.name if audio else '',folder=str(target() if files else folder or 'Pasta do primeiro vídeo'),ready=bool(result))
   try:self.reply(json.dumps(res).encode(),'application/json')
   finally:
    if res.get('closing'):server.shutdown()
if __name__=='__main__':
 boot()
 ai_load()
 threading.Thread(target=idle_loop,daemon=True).start()
 server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
 host='127.0.0.1:'+str(server.server_port);url='http://'+host+'/'+token
 print('Mantenha esta janela aberta. Se o navegador nao abrir, copie este endereco:',url,flush=True)
 if up.cfg['auto'] and up.cfg['repo']:up.task(up.remote)
 launch()
 threading.Thread(target=install_shortcut,daemon=True).start()
 try:server.serve_forever()
 finally:server.server_close()
