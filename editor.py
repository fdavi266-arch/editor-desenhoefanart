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
  path=up.STORE/('hornet542-branco.ico' if dark else 'hornet542-preto.ico')
  data=icon_file({n:pair[bool(dark)] for n,pair in HORNET.items()})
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
  u.ShowWindowAsync(h,3) # SW_MAXIMIZE only on the tagged editor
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
 if os.name=='nt' and up.cfg.get('window',True):
  for root in ['ProgramFiles(x86)','ProgramFiles','LOCALAPPDATA']:
   if not os.getenv(root):continue
   for exe in ['Microsoft/Edge/Application/msedge.exe','Google/Chrome/Application/chrome.exe']:
    path=Path(os.environ[root])/exe
    if path.is_file():
     window_tag='[DF-'+secrets.token_hex(6)+']'
     try:sp.Popen([str(path),'--start-maximized','--app='+url])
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
 for key in ('preview','basePreview'):
  prev=p.get(key) or {}
  if prev.get('path') and prev.get('stamp'):
   p.setdefault('previews542',{}).setdefault(prev['path'],prev['stamp'])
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
# Hornet, rendered offline from the artist's transparent linework.
HORNET = {
 16:tuple(map(base64.b64decode,['iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAABLklEQVQ4y43SzyqEYRQG8B8zQ/6mQSPJn52yYkOkWLMUZW9h4QIsXIGNhaxdgGLhAtjZ2SlJoSkK2UhiGhbO6Guajzl16rzveZ/ne85zvoz/owUjyKKMUrLZWAdBGz7RgK7qZj0EnQEuo6kak62DoCchuw2ZIKubIBcKPtER9W9kaoyUR3vkVxh4GPd5nP7lwSaesI0VLOEZ3VjHR7W8pJw8rhNO7+Aq3uziFQW8pY3Qjq2oixgM8BpaYwP3URfwiHLSxBccYzaAo5HJ6MctBjCP4aQHpZh58o+NFPEeYxRw1JDycApjIXsvcb+BBZzENs7SvtSB1VhjJS+j1xf+ZNOAizjAHfbj/IXlWoDKCL2YwLifP+4C53jAEG5izS+1SHKYxlwYU+1LM2bSJH8D0Gs1teAKOXEAAAAASUVORK5CYII=', 'iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAABUElEQVQ4y43TP0uWYRQG8N/jn/6QRmZiSGhj0KQkuTS4iTlGQpujQx+gz9DiIM6tRUNDH6AmdcpBlBDB1EGkkCgqfKXj8J7q7uV99T1wcz/3fbiu+zrnXE8VEc6Jy7iFr/iGn2Wy4zw0rqCGCtcak+0QXE3wb1xoxHS1QXADJ4WaziRrm6A7FdTQm98tFXSgL/cK33EJL/EKe1g+qwfP8BnPMYtH+IJ+zOO4UV5VjPE6totOL2ArlSymmkH8aFVCZwHex1SSTuddD+awru6FNdRKgiO8xYN89U6uMobwSd1Yk7hd9uAka75/xkT28SvLGMSbqoWVJ3BX3ThLxf1TPMQ7vMeKiGi2eiPiSfwfHzN3MyKGI6IrIjQDzkTE64jYjYgXeY6IeNzssT8lDGAMo+m4DXzAAUawkxM5auaDboxnvZs4RNmYi7iHVf/+ib9xCtSwqx3hsOAsAAAAAElFTkSuQmCC'])),
 20:tuple(map(base64.b64decode,['iVBORw0KGgoAAAANSUhEUgAAABQAAAAUCAYAAACNiR0NAAABlElEQVQ4y63UvY9MYRgF8N/O2F2zO6wRE+USiSBsFBtWLRIFamqVRkfnD1CIQifxUWi2V2gktkQhChQ2myAhQoSISLBWcc/EzXVndwYnubnvx/Oe9zzPee5tGhwj2INldPAFK9WgxhCELYziG6awoS5oGMJ2VMGnzP/AuiEIu5jEZ6xHM4J+/q3CcWzMezRpN/8l5Wbq+ENhULtfUB1amMh+G9+j7F7UHcFHPKoeHKkhO42zeIaFELzEHXwtxZ3E/FoKt+MutmIvniraZAvGFP23E1dwqS61Rg1hGWdC9gYnMJv1OYXrE7mkb8ozeJzx/cyXk2q3EnsxGTRTnicYr/bhEm5hV8xoZb2ND6nlfkWDP8friDqIc+jUmdJIKldxSn8c9bvJZ7EZN+raZiVGPFA4fBO3cawU8y77l2PWK4XjiwbAHN7mot5zIYoOROm2tUjGQnS9RHK+NO72O1it4aTC2eM4lLWFGLUYsiXs6EfYc7kTgn0x5CGu4YXi2+3hfeq2KhrYjcOYtvoPYxqbBin8f8Mvr55K223o7NMAAAAASUVORK5CYII=', 'iVBORw0KGgoAAAANSUhEUgAAABQAAAAUCAYAAACNiR0NAAABqklEQVQ4y63UvY+MURQG8N/MGGvtIrMxDQWiQGGj2LD+gy1QU6s0OhTiD1ApJCTio9FYrUJpoxKVCFuQFSvxEUt8RiJrj+I9E++Od2Z3wpO8uefenPu85znPvbcWEVaJGvbgLdbluNSdVF8tG4bRxE9swoaqpEEIR/E94885/wtrBiBsYwRfU3IjC1ome5AKh7Axx2bKbvyL5Eb2cVFh0ECSOwYsZkVf8BH3cQljuIeZ7o21imNzHCcxmxuamMdd/CjlHcWtlSrcgasZjyfRAnYpHL6DQ7iI6Spp9QrCMk5gM97gCCZyfVLh+nq0+kkex6OMH+T8V0ptd/3sPJ6mWbN4gqFuyXO4id3p4nCuj6Yp89iX8p/htcLxAziFVpUp9ZRyBcf0xpQ/h3xC4fyNqmOzhG84gw8pK3C5lPMeW3FW4f5j3MYLEbHSNxkR72I5zkXEWETsj4ipiNjeye9FsjaJrpdITpfidq8Cuns4ks4exsFcm0mjnqf0Oezs1dhOD1tJsDcNeYhreKm4fh0s4EIfo9Qioq64CVuyilcqXuLENsVb+Kkfof+J37mG4ESqOdvzAAAAAElFTkSuQmCC'])),
 24:tuple(map(base64.b64decode,['iVBORw0KGgoAAAANSUhEUgAAABgAAAAYCAYAAADgdz34AAAB/UlEQVRIx7XWO2tUURAH8N9mYx67GxNBFB9RiI8iiAEFnyhKMCCCFhrBykehlaUfw8LCxk7wA1gJdoIhhaaJoiA2IgYVUQkqUaO7Fmeil+vG3Q3rwOGcuXf4z8x/5sy9RUuTdViD7+jD3GKGHUsA78DKAC9iAzrb6aCEbxH119j72+lgeexdkcEcyu10MIDBAC3FXl4Mq7Np2D9SiyzmUQngUuzVdmSwLFYX3kf0fe2kaBa7MI4hbI6sfrZC0QB2RnQf4lkPnmIG58NmWzg6Fk7+kmKdZxXcxxWcwWusx8aIeDq4HpXuQwWXoiZNUXQU2zP6uNTvs5HFeAZsNfbiSys12JTTt+ICCniFEYxl3u9Bb7yv5DHr1eBt5jwp9fwQjkuFHM3Zn8MKPA/K3+CedNvrOniUOZcjsm4cytks0FjDD3wKvOEIahBr61E0HWkfxAupwFmZwPWMXsWdiPwJnmEHTuJdwb9lDHcz+ufgOU/p6aBpFT5GcLfwoAG+Ag7gMrbgbFCysKqYwimps6ZwMfSWxlAHDkuTs5Zb+6VZNIwTofc2C9wTwDcygDcz5/lmgfLSjd24ipcBNiO15EItauG8IcdZ6Q/gI8H5nNQ1k3gstSPcDjoaNcnvQlSkjhkJvh/iWkRdb4hNhG1TUpD+EPZJH/BmRnhRC4X8r/ILtPJnf09RZcMAAAAASUVORK5CYII=', 'iVBORw0KGgoAAAANSUhEUgAAABgAAAAYCAYAAADgdz34AAACHElEQVRIx63Vz0tVURAH8M9T05e+0iI0KqPsxyIioSALwpJIiKAWUWtr0yaif6JlixZtok3QskWrINpEmIuCoqIg2kQoJf0iMp5leVrcER+393wmb+ByzpyZ+52Z75m5t5BSsgRZjw68Rys+13JsWgJ4E9bgF5qxES2NDNCOnyhjOtbORgZYGWtrVFAOuhoWoAu9Adoea0ctrJZFw85LiipmUArg9lhnG1HBsnjmuqcDKxpJ0TfsxSn0YWtU9ed/KOrCnsjuS5wV8QoTOBM+OyPQsQjyjxSqDFoJD7Er9EuydmzGV1zHxTifRE+882OxFB2tABcZTgc1xdBnwtaD/bXAawXYktO34ywKGEc/hivs+7A87KU8ZrU7mKzYj8l6vg/HZRd5OOc/glV4EzR+wH3ZtFcN8Lxi3xGZteFQzmeOxoTf+B54OyKpXqyrRtGzKHsQb7EhZx/F1Qp9Fnci85d4jd04iY+FOp/rYdyt0KeC5zylp4OmblmnDeImHtUbtHvhfEF22edz9iS7+G7cwjmsxgM8ofocVJMmHAwqijnbATzFJmzDpwAvZymktNBTTCkNpZSupXm5UbGfqfN+zQBtKaWBlNLllNK7AJtIKY2EfSrOhuoFyFPUiQEciXLL0TVjeBHtCLdxQtbCC8rcHJSiY/qD78e4IvuwVbuk0fCtK4WUUgFrsTk6YlyVH0dOmmX/g/JiAiwmkSXLX9wrDGMFO8v/AAAAAElFTkSuQmCC'])),
 32:tuple(map(base64.b64decode,['iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAADC0lEQVRYw9XXzYuVdRQH8M/MnRf12lwdMzOT0mybqZUvKSEkJIKogatauYkWtfFfaFULXQgSKJJtihISLAiSyJdFBdLLSNIi8Q20GrWZkklnpsU5F2/jnefea3cGOvDwe57ffZ7f9/s753vO+d2S9tnT6MGfmJ9jQ+tsE/hsLMTfueYyzJlOAg/jN4zmNYzHp4tAJ2bhWj6P4de8nzkdBHrRjTtCA9CFG5oIQzsIPCDiX0YFHUITpRynnEB37vTBBK+SKIsQdEw1gTHcFjoYxCKRguWcm3ICnemBnvTGTyITynkVWlcbCPwl4j2Gh9wNQwW/5/yUemBYhOAz7BKCfArPJIFC62jw+yyswGKRZhcwA3MxguOi+m3Gp/nNa9if9/24XgRQFII+HMULCfYtTuT8gIj7Y3gXp2u+W5/jF43AKQ7B6wlOFJvnk8T7WJvkH8HKfOdqjvPwCXY0AifEU89m4kC6utZ2CqF9KFKuJ0mWRD94Mq+jONYMgck8UHGvekeE4pdju4jvIIbwqmjBVdshdHPfHujFNjyazydFcekSGvhRCHIu1uGlCYD9ucbi9OZ6rBFZcbMWaLIsKIm02pTPlxJwabq6GTsgMuRn0R1v4wkRnnMim8YmC8EojuT9rXx5NMd6dhIfT5i7KFr0AH4RTesPbMW+nPuhKAsOYwNWY48Q15w67x3EFvfG/LLImKp2Pk8vVnLdIbzTpDctELk+XnDdmvC8B6tEP9iEZ0Wl3CsKVR/Nl+KreFMcu6ru3Z6LVW1ieMZzt0fwnijPw0LMH2Q4WmpG32CJKDRDIgVX4Lx/n/9u5K5vigPJ6iTSL2rIAL5sAbeu9eJlUSvO1AnHG6IpyXEbXhFFq/u/APcJFX+kWA9tt9l4EYdwtgZoRBSajTVz37UTuCwq2Ns4VQMyiLfEObD6XvW3Ja0ATFYJK3gud7ZW1IABkcvH8b0oTLU23mDNhgRKyX5Ngq9L0GP4Wqi9yO6LQDUNO3OnW8XJ5ytRpS60sNZuXGkFvNYLM0SjWaB9/xf/H/YP0Q6zMGjZBKAAAAAASUVORK5CYII=', 'iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAADOElEQVRYw73Xy2tdVRQG8N9Nm8Y2tdE2VVvxUU0HTqoVsbEqVbCDIhTbTqsTEcSBTkT0D3BkBzoQRNCBOhG0oqBCQRGtDnwgVAItDnwXajW2SXy0MVkO1ro0SZN7b2qSBYdzzr777PXt9X1rrX0bEWGB7CYM4zjW4UQnH3UtkPPV2ICzteYALllKAFfgN0zUNYZrlwpAF1bh13qfxMl6XrkUAHrQjX+xosaW45QOaFgIABdL/nvRh4bUxLK6LzqA7tppfzlvguiVFDQWG8AkxqUOhnEl/iwAq5YCQFdFYEVF46jMhN66WtryBQDwl+R7Epc5R0Mffq/xRY3AmKTgfTwoBbkFtxSAltZoU4pXYSuukmn2Iy7CpTiDD2X124X36puH8UI9r8UfrRy0omAN3sGOcvYlPqnxIcn7NXgRn0357o66f9DOOa0peKSck8Xm9gLxGm4r8Btxc81pNp91eBt72zlvBWAlHppl/A08VQ6O4TQewD34qubsqt9G/g+APuer94xU/I3YI/kdxijux/opc/dK3bS1uTQwLrvbQL0fLlDrpQDPylzvLwp2zlhrAE/iiNTL1bImHMIPUx3NlQXLZFrtrPefZQZcJ1tvJ/ZSAf1WdsdxXC+FfUxm0+RcFEzgYD3/XZMn6j6bHcabM8Z+ki16CN/JpjWC3Xi+xr5plQWv4k5sw7PYbPb2+jLudT7nv8iMaWrnUEWxr9YdxYF2hahpl+MtmX5z2T8zIvRcbeIotsvzwZa6evAERjotxSfwmBRmM7x7yknTZtITtduDeKUcj8lO+XrRMa9m9AU2yUIzKlNwK743/fx3Sir+tDyQbCsga2WzGsJH52BGXMjVExH7ImIyIr6O8+3RiNhQczdExH0RsT8idkRE99S1OtVA09bgLln99rWY1+hotXlQsBqD2I9bcUONn5WZMSg7I1l8Orc2oe6NiMGIeCYiPp0S4uGIeDoi+qfMa9qm+dA5FwV9tdO7ZeptLvEcqp0ekYVp2l7mG36ml+JlUuWD5Xx7OX0Xn0u1twzmhQBoaqCrdrpbnnw+xgFZuTq1x+Uf03lZIyIasjJtlEXipDYHyYW0+abhgtt/BSyDYLdIzjoAAAAASUVORK5CYII='])),
 40:tuple(map(base64.b64decode,['iVBORw0KGgoAAAANSUhEUgAAACgAAAAoCAYAAACM/rhtAAAEaklEQVRYw83YW4iVVRQH8N/MqDOjjs6opU1qqVlmaXSBUkq6SVlKgRQRSRYkvUhFREav0QWiQKK3iKKHosLoRqVU0EWLTLAszMK8ZA3ZeEvTUWd6WGuY4zDHc45z0QWH833r22ft/7f2Wv/934f+sxpci6a8H4VBlQap7keAEzAWbXl/LiaeKgAHoRkt6EjfPkxC/akAcDQOYXeBbx8OYvypAHAUWnGgYI42bE7wVScb4HDsTyCD0zc4AR/N5ycNYLVYxroENTL99QnsvwLfSQE4WFDLFBxGY/rrUCsaqOFkAqwWzdCMIwl4hOBFGJJgy7KKibNMa0ugw/C74MCdCXSwyGTZb9vX1iFqsF107BF8LzhxmMhk2VzYHwDbEtThzNbZouaaxNKOF51clvXHErcnwM7lbBFbXF0mpB27yg1WU+7ACm0k7sIysYNsEZm7P0GvSn9JK5fRh+AizBTL1YK1olObM1tfYEOOb8bbuCLvb8Obeb1dCIk+y2ADXsbDGJNgmjAbl2Ej9uJxsZVty+y045aMsQY35PU9+PkEVqWoPS86s/CzGQtxJ37AU5iLl3Tpv5ty7EEsyuvnVFj3pbp4Ih7swb8lgaxJkJMS4B9YIkpiRI6txav4K7+PVAKwVA3em1kpleHXE9QMXJJA92KpoBmi9s4SS1+2larB+bhclyIhNN5O7MEOIQCm5su2iSWdhquEMDgzfzcC60TN9hnAmZgldoBtWJ/+owl6tOjeFdgqhMF0TM5sTu4WrzFfZrMg8gtF8wzPl+3oDqBUwf6G0/N6QgbdIgRpcwJfgjuE1qt3fClVL2ryfXyV8TfiepyBtyrNYBseKrhvwi8Y6ljZVJtZKFQp23U1SqcdELvIe/g4MzZB8OrVGJdJqMM1qC3VxVsFB7biM1F7DRlk3HF+14J5Pfj/xEdi6acIFlgrSmZVxl4manVFPitpY3ClqJ0b8Y2gio4in6czo1N7eNYiunpixpyH03CeIPXleCPH/oq55aiZnfgSm/LtP3X80nhUdPL8Ii87XZyX14sun5ZLeo44x4wTNT0DK09Ebr2AT7r5duEBXYd0Ytfobp3z1YiOrhF0VKeLvvbjgwR/wtaM1/A3XhHbXpWon56W/Yg4J3cIXr2v4NlusQstEqQ/u3CiE9WDO4ScksA6+WuWUDQXdBvfmhlbL+pvAz7H+aIRaxP4t/i6N5krZsOFpOrAs0Wy+CEu1XUeGYmbhUZcKpa6z/VpgyjolYp3dedncpEYNfrh6NGIu/EufhK82AlksdgGuwMcEGvEAryI74RqKQSxuGDsoQL/8oEANgfPiH10U8Hkh/CEOPsWyrcnC8YM7Q9QVYJYrxP08Q7+zQlX4xFc7FgpVmhzcuy63oAYVMQ3XkihBbhVnDFWi25bKWimlPDsjP1jXwGsFtvOQl100IrHBLO3VBh7f37/0xuAhTUzFrcLTtso/q7YWkamilmNIOVdjv2ntWKAVZm9Tu22pxegis0xYDQz4PY/630YhR0rW00AAAAASUVORK5CYII=', 'iVBORw0KGgoAAAANSUhEUgAAACgAAAAoCAYAAACM/rhtAAAEw0lEQVRYw83YW4hVZRQH8N/MOI6jee2ijVNZdje1km5E9tIFKykQI6QeLKheonrp8pwkRheiHqKQIgiCbhR2oaILXZTCDNOHMLN7DZl3S8fL6mF90xzH48w5RwdbsDn7fPv7vv3fa63/Wv+9myLCIFkLLsUKbMQ4bMHuejZpHix0OA7j0V3+n4rj691ksAAOQQe60BOirTgR7f8HgEdiJzZVjG3FDnT+HwCOwwb8XXGPbqwr4JsON8AjsL0AaS1jrQXwnnL9sAFslmEcVkCNLuPtBdg/FWOHBWArxmIydmFMGR+GNkmgkYcTYLMkQ4esea0YJesiDC1ga7IhgwCQJEQzRuAHWQPXF6Ct0pM1P+2htpA5uFcydje+kjVxhPRkzbVwMAB2F1C7ircmyZwbK0PbKZlckw1GiPcWgD3h7JItblhxyF7Zm2uywaqDa3AtFmOeZPIk3I0Z+KPWjZpqVDNDMR3TZLi6sFwytaN46xOsLvM78AouLP/n4qVy/osUEjVZLSEeiWdwUQHwJ/7CxRiOt4tHHsED+Ay/4ekKgJWA7qwrFhEx0PFY7G/rImJORMyLiG8iYmFEXB4RiyNibFl3VZm7IyJuKuePRsSQGu753zFQDh6Pu6qM/yhZuUzm2Im4HL/i1pISo8rcNjxfvPy8OgXrQDl4s0z0/uwxvFhATcW5BegW3CHJQebeCZLFNdtAOThRKpDhFWObsE0W5G04u3hzhRQCa3EWTpb52gOwE7Px+qEEuLGAGI6fZds6Rpandhwr2fuGFKSTZVpMxOn2Vy234xw8W8CfJivDdzJd9ivgAwFcWwCRTNwl82+cLCUjZM7dUDzdrn8p1S5zcolk+1p8i8vKw75cL8DVff6fJIvwXmwuAElCjOoz9xf7y/ujywM/JVOiUxLsR1yhl3ibZS6vG4jFP5VwbMCHUpGMLJ6c0M+6LsyqMv473ikPOrmAWS5D+37Z+74C/jUsr6XV3SPb1m24qXh9hgO3yUWSrTurXJuKL/G4fD+ZIkP8RZk/qew/ToZ/Vi0A1+NTGdp38IFe8VnN7pWC9Zoq147CmfJ9eaVk/elSSJws32MmyJyeivcaEQtP4t0+YxtlC+uuGHu0ytqe+7VIAdGCSwrATcUZ2/FmAd+Q3PoV8/EQrsRbssy8KsvRwipr9pRjqOzj07C0XNssw94tSbNAljaNAiTFwI3lvEnv14MeQTGlz/wNxWMrZZ1cjY9whiRiGy6Qufj5Pivradz9HEdExNwiCB6O6vZWRMyIiLayZnREXB0Rt0fEHRFxSUS09N27Vj14IBuJq3GLLLb92WR8X2W8pUSgao9uFOAYWXrmSPadojdd5uMF+xKmJxXqtnpzcIxk3SycL9tTR8X1+XiunHdLUsATjYBDzTk4JiJmRsSiiFgSEWsqcmtnRCyIiFMjoqlizYMVc4Y3mt/9hbhJvtdOx3lSvl8m++8yWVbexyrZ+vraTHyMr6WCaciGHGCsU2q62bhOSqmlUoC+J8vMQMKzZ+9VDYe3D8Bm2XbmyF7bJuvX/bKyd9W59/by+9fBAKwM8XhcLz+RfSs/V/xUg6cOZC2yKG+075fWugE2Fe/16LnNBwGq6j30dpqGAB5CLIfe/gXZooDaYYCi8wAAAABJRU5ErkJggg=='])),
 48:tuple(map(base64.b64decode,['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'])),
 64:tuple(map(base64.b64decode,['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'])),
 128:tuple(map(base64.b64decode,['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'])),
 256:tuple(map(base64.b64decode,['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'])),
}

def custom_icon():
 return up.cfg.get('custom_icon_047',False) and icon.is_file()

def appicon(dark,size=256):
 return icon.read_bytes() if custom_icon() else HORNET[size][bool(dark)]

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
 up.atomic(up.STORE/'atalho-542.txt',str(exe).encode())
 state.update(msg='Atalho DesenhoFanart disponível na Área de Trabalho.')

def install_shortcut():
 if os.name!='nt':return
 marker=up.STORE/'atalho-542.txt'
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

def local542(path,final,sig,kind):
 if not re.fullmatch('[0-9a-f]{16}',current) or not sig:return False
 if not path.is_absolute() or path.resolve()!=path or path.is_symlink():return False
 if not path.is_file() or stamp(path)!=sig or path.stat().st_nlink!=1 or path.samefile(final):return False
 if os.name=='nt' and ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor))!=3:return False
 if kind=='Captura original':
  if (path.parent!=capture_dir528() or path not in files or stamps.get(path)!=sig
      or not re.fullmatch(r'Tela_\d{8}_\d{6}_[a-f0-9]{6}\.mp4',path.name)):return False
 elif kind=='Prévia':
  if (projects[current].get('previews542',{}).get(str(path))!=sig
      or not re.fullmatch(r'Desenho_(Previa_\d{8}_\d{6}(_[a-f0-9]{6})?|Corte_[a-f0-9]{12})\.mp4',path.name)):return False
 else:return False
 for pid,p in projects.items():
  refs=[p.get(k) for k in ('final525','burnedPath','art534','audio','mix','mixTrack','originalSpeech')]
  refs.extend(r.get('pc') for r in p.get('copies',{}).values())
  refs.extend((r.get('pair') or {}).get('path') for r in p.get('signals531',{}).values())
  if pid!=current or kind!='Captura original':
   refs.extend(r['path'] for r in p.get('clips',[]))
   refs.extend(p.get('copies',{}))
   refs.extend(p.get('signals531',{}))
  if pid!=current:
   refs.extend((p.get(k) or {}).get('path') for k in ('preview','basePreview'))
   refs.extend(p.get('previews542',{}))
  if any(x and Path(x).resolve()==path for x in refs):return False
 return True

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
 local=[('Captura original',f,stamps.get(f)) for f in files if f.parent==capture_dir528() and f.name.startswith('Tela_')]
 local.extend(('Prévia',Path(x),sig) for x,sig in projects[current].get('previews542',{}).items())
 for kind,path,sig in local:
  if not path.exists():continue
  if not local542(path,final,sig,kind):
   kept.append(path.name+' · protegido ou alterado');continue
  rows.append(dict(kind=kind,name=path.name,where=str(path.parent),size=sig[0],src=str(path),path=str(path),sig=sig))
 return rows,kept

def cleanjob525(op,plan,selection):
 global cleanup525,result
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
      rows=[{k:r[k] for k in ('kind','name','where','size')} for r in rows]),msg='Revise o MP4 e selecione os arquivos.' if rows else 'Nenhum arquivo elegível para limpeza.',progress=100)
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
   f=Path(item['src']);r=archive_record(f) if item['kind']!='Prévia' else None
   if stamp(final)!=sig:raise ValueError('O MP4 final foi movido ou alterado.')
   if item['kind'] in ('Captura original','Prévia'):
    if not local542(f,final,item['sig'],item['kind']):raise ValueError('Arquivo local alterado ou compartilhado.')
    f.unlink()
    with lock:
     if result==f:result=None
     if item['kind']=='Prévia':
      p['previews542'].pop(str(f),None)
      for k in ('preview','basePreview'):
       if (p.get(k) or {}).get('path')==str(f):p.pop(k,None)
     elif not source(f):meta[f]=dict(error=True,thumb=meta.get(f,{}).get('thumb',''))
   elif item['kind']=='Drive':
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
  state.update(progress=100,msg=f"Projeto finalizado · {len(done)} arquivo(s) removido(s) · {sum(x['size'] for x in done)/1e9:.2f} GB no total. A cota do Drive pode demorar a atualizar.")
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
   res=dict(state,area540=projects[current].get('area540'),art534=Path(projects[current].get('art534','')).name,recovery533=rows533(),last529=projects[current].get('capture529',''),digital528=projects[current].get('digital528',False),studio=studio_state(),perf=dict(renderGPU=up.cfg.get('render517',False),fastTemp=up.cfg.get('fastTemp514',False),idle=up.cfg.get('idle514',False),gpu=up.cfg.get('gpu514',False),preparing=idleLabel),archive=archive_panel(),sync=dict(active=dict(activeJob),eco=engine.economical()),aiSeconds=int(time.monotonic()-state['aiStarted']) if state.get('aiStarted') else None,keyAccepted=keyAccepted,ai=ai_panel(),current=current,rev=revision,outputID=hashlib.sha256(str(result).encode()).hexdigest()[:20] if result else '',projects=[dict(**summary(p),digital=bool(p.get("digital528")),id=i,cover=cover(p),name=p['name'],finished=p['finished'],count=len(p.get('clips',[]))) for i,p in projects.items()],savedIcon=icon.is_file(),icon=icon.stat().st_mtime_ns if custom_icon() else 0,dark=up.cfg.get("dark",False),window=up.cfg.get("window",True),meta=[dict(meta.get(f,{}),duo531=panel531(f),rect=cuts.get(f),bytes=(stamps.get(f) or [0])[0],driveStatus=drive_status(f),temporary=drive_ready(f) and not source(f),copies='Cópia no PC' if durable(f) else '',missing=not source(f)) for f in files],updates=up.status(),files=[f.name for f in files],audio=audio.name if audio else '',folder=str(target() if files else folder or 'Pasta do primeiro vídeo'),ready=bool(result))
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
