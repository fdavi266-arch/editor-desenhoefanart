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
  cmd+=('$p.Filter="Imagem|*.png;*.jpg;*.jpeg;*.webp"\n' if kind=='icon' else '$p.Filter="Video|*.mp4;*.mov;*.mkv;*.m4v;*.avi;*.webm"\n' if kind=='locate' else '$p.Filter="Videos|*.mp4;*.m4v;*.mov;*.mkv;*.webm;*.avi"\n$p.Multiselect=$true\n' if kind=='add' else '$p.Filter="Atualizacao|*.zip"\n' if kind=='update' else '$p.Filter="Audio|*.mp3;*.wav;*.m4a;*.aac;*.flac"\n')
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
window_tag=''
def task_icon():
 dark=up.cfg.get('dark',False)
 try:
  import winreg
  with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k:
   dark=not winreg.QueryValueEx(k,'SystemUsesLightTheme')[0]
 except (ImportError,OSError):pass
 png=appicon(dark)
 path=up.STORE/('icone.ico' if icon.exists() else ('rosto-branco.ico' if dark else 'rosto-preto.ico'))
 data=struct.pack('<HHHBBBBHHII',0,1,1,0,0,0,0,1,32,len(png),22)+png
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
  page=page.replace(b'<title>',f'<link rel="icon" href="/{token}/icon?v={key}"><title>'.encode(),1)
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
  result,count=engine.export([source(f) for f in files],target(),audio=audio,notify=notify,stats=stats,**options)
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
import hashlib,hmac,datetime,http.client,urllib.parse,xml.etree.ElementTree as ET,shutil,tempfile
cloud=None
library=[]
class CloudError(Exception):pass
def meter(label,total,start=0,low=10,high=75):
 began=time.monotonic()
 def update(done):
  elapsed=time.monotonic()-began
  rate=(done-start)/max(.001,elapsed)
  detail=''
  if rate>0 and elapsed>=.5:
   left=round((total-done)/rate)
   detail=f' · {rate/1e6:.2f} MB/s · ~{left//60} min {left%60} s nesta etapa'
  state.update(progress=min(high,low+int((high-low)*done/total)),msg=f'{label} · {done/1e6:.1f} de {total/1e6:.1f} MB'+detail)
 return update
class Blomp:
 host='storage.blomp.com'
 def __init__(self,d):
  self.bucket=d['bucket'].strip()
  self.access=d['access'].strip()
  self.secret=d['secret'].strip()
  if not re.fullmatch('[a-zA-Z0-9_.-]{3,255}',self.bucket) or not re.fullmatch('[A-Za-z0-9+=/_-]{3,256}',self.access) or not self.secret:raise CloudError('Confira o bucket e as duas chaves S3.')
 def api(self,method,key='',q=None,body=b'',sink=None):
  quote=lambda s:urllib.parse.quote(str(s),safe='-_.~')
  path='/'+self.bucket+('/'+urllib.parse.quote(key,safe='/') if key else '')
  query='&'.join(sorted(quote(k)+'='+quote(v) for k,v in (q or {}).items()))
  stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
  sha=lambda b:hashlib.sha256(b).hexdigest()
  direct=method=='PUT' and not q and hasattr(body,'read')
  payload=key.split('/')[2] if direct else sha(body)
  headers={'host':self.host,'x-amz-content-sha256':payload,'x-amz-date':stamp}
  keys=';'.join(headers)
  canon='\n'.join([method,path,query,''.join(k+':'+v+'\n' for k,v in headers.items()),keys,payload])
  scope=stamp[:8]+'/us-east-1/s3/aws4_request'
  msg='AWS4-HMAC-SHA256\n'+stamp+'\n'+scope+'\n'+sha(canon.encode())
  seed=('AWS4'+self.secret).encode()
  for part in scope.split('/'):seed=hmac.digest(seed,part.encode(),'sha256')
  sig=hmac.digest(seed,msg.encode(),'sha256').hex()
  headers['Authorization']=f'AWS4-HMAC-SHA256 Credential={self.access}/{scope}, SignedHeaders={keys}, Signature={sig}'
  if direct:headers['Content-Length']=str(os.fstat(body.fileno()).st_size)
  if method=='PUT' or (q and 'uploads' in q):headers['Content-Type']='application/octet-stream'
  if method=='POST' and body:headers['Content-Type']='application/xml'
  if method=='PUT':
   source=body
   headers['Content-Length']=headers['Content-Length'] if direct else str(len(source))
   def chunks():
    pos=0
    while True:
     engine.check()
     chunk=source.read(262144) if direct else source[pos:pos+262144]
     if not chunk:break
     yield chunk
     pos+=len(chunk)
     self.tick(self.offset+pos)
   body=chunks()
  c=http.client.HTTPSConnection(self.host,timeout=120)
  try:
   c.request(method,path+('?'+query if query else ''),body if method not in ('GET','DELETE') else None,headers)
   r=c.getresponse()
   if r.status//100!=2:
    codes={'InvalidAccessKeyId','SignatureDoesNotMatch','AccessDenied','NoSuchBucket','InvalidArgument','InternalError','RequestTimeTooSkewed','ServiceUnavailable','NotImplemented','SlowDown','NoSuchUpload'}
    try:code=ET.fromstring(r.read(16384)).findtext('{*}Code')
    except Exception:code=None
    detail=' · '+code if code in codes else ''
    phase={'GET':'Leitura da cópia' if key else 'Listagem','DELETE':'Exclusão','POST':'Início do envio em partes' if q and 'uploads' in q else 'Finalização do envio','PUT':'Envio direto' if direct else 'Envio da parte '+str((q or {}).get('partNumber',''))}[method]
    raise CloudError(f'Blomp HTTP {r.status} · {phase}{detail}.')
   if sink:
    while True:
     engine.check();b=r.read(1024**2)
     if not b:break
     sink(b)
    return
   return r.read(8*1024**2),r.getheader('ETag')
  finally:c.close()
 def listing(self):
  for version in (2,1):
   try:return self.pages(version)
   except CloudError as exc:
    if version==1 or not str(exc).startswith(('Blomp HTTP 500 ', 'Blomp HTTP 501 ', 'Blomp HTTP 502 ', 'Blomp HTTP 503 ', 'Blomp HTTP 504 ')):raise
 def pages(self,version):
  items=[];q={'prefix':'DesenhoFanart/','max-keys':'500'}
  if version==2:q['list-type']='2'
  seen=set()
  while True:
   engine.check();root=ET.fromstring(self.api('GET',q=q)[0])
   if root.tag.split('}')[-1]!='ListBucketResult':raise CloudError('Resposta de listagem inesperada.')
   last=None
   for obj in root.findall('{*}Contents'):
    k=last=obj.findtext('{*}Key','')
    if re.fullmatch('DesenhoFanart/[^/]+/[0-9a-f]{64}/[^/]+',k):
     items.append(dict(key=k,size=int(obj.findtext('{*}Size'))))
   if root.findtext('{*}IsTruncated','false').lower()!='true':return items
   nxt=root.findtext('{*}NextContinuationToken') if version==2 else (root.findtext('{*}NextMarker') or last)
   if not nxt or nxt in seen:raise CloudError('Listagem incompleta.')
   seen.add(nxt);q['continuation-token' if version==2 else 'marker']=nxt
 def receive(self,k,size,out=None):
  h=hashlib.sha256();done=0
  tick=meter('Baixando e verificando' if out else 'Relendo a cópia na nuvem',size,0,0 if out else 75,99)
  def sink(b):
   nonlocal done
   done+=len(b)
   if done>size:raise CloudError('Tamanho divergente.')
   h.update(b)
   if out:out.write(b)
   tick(done)
  tick(0)
  self.api('GET',k,sink=sink)
  if not done or done!=size or h.hexdigest()!=k.split('/')[2]:raise CloudError('A cópia não passou na verificação.')
 def upload(self,f,project):
  size=f.stat().st_size;h=hashlib.sha256()
  if not size:raise CloudError('Arquivo vazio.')
  with f.open('rb') as fp:
   while b:=fp.read(2**20):
    engine.check();h.update(b);state.update(msg='Conferindo original · '+f.name,progress=int(fp.tell()*10/size))
   k='DesenhoFanart/'+project+'/'+h.hexdigest()+'/'+f.name
   if any(o['key']==k for o in library):self.receive(k,size);return k,size
   record=up.STORE/('envio-'+hashlib.sha256((self.bucket+k).encode()).hexdigest()+'.json')
   if size<=128*1024**2 and not record.exists():
    engine.check();fp.seek(0)
    state.update(msg='Enviando arquivo inteiro · '+f.name,progress=10)
    self.offset=0;self.tick=meter('Envio direto · '+f.name,size)
    self.api('PUT',k,body=fp)
    self.receive(k,size);return k,size
   state.update(msg='Abrindo envio em partes · '+f.name,progress=10)
   if record.exists():session=json.loads(record.read_bytes())
   else:
    uid=ET.fromstring(self.api('POST',k,{'uploads':''})[0]).findtext('{*}UploadId')
    if not uid:raise CloudError('Blomp não abriu o envio.')
    session=dict(uid=uid,parts=[]);up.atomic(record,up.encode(session))
   parts=session['parts'];block=16*1024**2
   fp.seek(min(size,len(parts)*block))
   self.tick=meter('Enviando · '+f.name,size,fp.tell())
   while b:=fp.read(block):
    engine.check()
    self.offset=fp.tell()-len(b)
    try:etag=self.api('PUT',k,{'partNumber':len(parts)+1,'uploadId':session['uid']},b)[1]
    except CloudError as e:
     if '404' in str(e):record.unlink(missing_ok=True)
     raise
    if not etag:raise CloudError('Parte sem confirmação.')
    parts.append(etag);up.atomic(record,up.encode(session))
    self.tick(fp.tell())
   state.update(progress=75,msg='Confirmando envio no Blomp…')
   engine.check();root=ET.Element('CompleteMultipartUpload')
   for n,etag in enumerate(parts,1):
    p=ET.SubElement(root,'Part');ET.SubElement(p,'PartNumber').text=str(n);ET.SubElement(p,'ETag').text=etag
   reply=self.api('POST',k,{'uploadId':session['uid']},ET.tostring(root))[0]
   if ET.fromstring(reply).tag.split('}')[-1]!='CompleteMultipartUploadResult':raise CloudError('Envio não confirmado.')
   record.unlink(missing_ok=True)
  self.receive(k,size);return k,size
import ctypes,struct
vault=up.STORE/'blomp.dpapi'
catalog=up.STORE/'projetos.json'
icon=up.STORE/'icone.png'
defaults=dict(seconds=59,ending=4,mode='pauses',fit='center')
projects={};current='';links={};stamps={};cache={};revision=0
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
def source(f):
 if f in cache and cache[f].is_file():return cache[f]
 s=stamp(f)
 if s and s==stamps.get(f):return f
def verified(f):
 ref=links.get(f)
 return ref and cloud and ref['bucket']==cloud.bucket and any(o['key']==ref['key'] and o['size']==ref['size'] for o in library)
def badge(f):
 local=bool(source(f))
 if verified(f):return 'Local + Blomp verificado' if local else 'Blomp verificado'
 if f in links and not cloud:return 'Local · nuvem offline' if local else 'Conecte o Blomp'
 return 'Somente local' if local else 'Indisponível'
def saveproject():
 if not current:return
 p=projects[current]
 p.update(prefs=up.cfg.get('prefs') or defaults,audio=str(audio or ''),folder=str(folder or ''),
  clips=[dict(path=str(f),rect=cuts.get(f),remote=links.get(f),stamp=stamps.get(f)) for f in files])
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
 current=id;revision+=1;result=None
 audio=Path(p['audio']) if p.get('audio') else None
 folder=Path(p['folder']) if p.get('folder') else None
 up.save(prefs=p.get('prefs') or defaults)
 files.clear();cuts.clear();stamps.clear();links.clear();meta.clear();images.clear();cache.clear()
 for clip in p.get('clips',[]):
  f=Path(clip['path']);files.append(f);stamps[f]=clip['stamp']
  if clip['remote']:links[f]=clip['remote']
  if clip['rect']:cuts[f]=clip['rect']
  meta[f]=dict(error=True)
  actual=source(f)
  if actual:inspect(actual)
 state.update(msg='',progress=0)
def newproject(name,prefs=None):
 ident=secrets.token_hex(8)
 projects[ident]=dict(name=name,finished=False,prefs=prefs or defaults,clips=[])
 activate(ident)
def boot():
 if catalog.exists():
  try:doc=json.loads(catalog.read_bytes())
  except (ValueError,OSError):
   doc=json.loads(catalog.with_suffix('.bak').read_bytes())
   state.update(msg='Biblioteca recuperada da última cópia.')
  projects.update(doc['items']);activate(doc['active'])
 else:newproject('Meu desenho',up.cfg.get('prefs'))
 saveproject()
def replaceclip(i,f):
 old=files[i]
 if old!=f and f in files:raise ValueError('Arquivo já adicionado.')
 if old in links:
  h=hashlib.sha256()
  with f.open('rb') as fp:
   while b:=fp.read(1024**2):h.update(b)
  if h.hexdigest()!=links[old]['key'].split('/')[2]:raise ValueError('O vídeo escolhido difere da cópia verificada.')
  links[f]=links.pop(old)
 if old in cuts:cuts[f]=cuts.pop(old)
 files[i]=f;cache.pop(old,None);stamps[f]=stamp(f);inspect(f)
def remember(f,k,size):
 links[f]=dict(bucket=cloud.bucket,key=k,size=size)
 saveproject()
def recover():
 missing=[f for f in files if not source(f)]
 needed=sum(links[f]['size'] for f in missing if verified(f))
 if needed>shutil.disk_usage(scratch.name).free:raise CloudError('Espaço temporário insuficiente.')
 for f in missing:
  if not verified(f):continue
  ref=links[f];k=ref['key']
  tmp=Path(scratch.name)/(k.split('/')[2]+'.mp4')
  if not tmp.exists():
   part=tmp.with_suffix('.part')
   try:
    with part.open('wb') as out:cloud.receive(k,ref['size'],out)
    part.rename(tmp)
   finally:part.unlink(missing_ok=True)
  cache[f]=tmp;inspect(tmp);meta[f]=meta.pop(tmp)
 return 'Vídeos recuperados e verificados.' if all(source(f) for f in files) else 'Faltam vídeos. Use Localizar ou conecte a conta correta.'
def target():
 if folder and folder.is_dir():return folder
 if files and source(files[0])==files[0]:return files[0].parent
 out=up.STORE/'Exportados';out.mkdir(parents=True,exist_ok=True);return out
# Transparent dragon packaged with the signed editor.
DRAGON = tuple(map(base64.b64decode, ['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']))
def appicon(dark):
 return icon.read_bytes() if icon.exists() else DRAGON[bool(dark)]
def chooseicon():
 sel=pick('icon')
 if not sel:return
 png=sp.check_output([engine.FF,'-nostdin','-v','error','-i',str(sel[0]),'-frames:v','1','-vf','scale=256:256:force_original_aspect_ratio=decrease,format=rgba,pad=256:256:(ow-iw)/2:(oh-ih)/2:color=black@0','-c:v','png','-f','image2pipe','-'],timeout=20,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 if not png.startswith(b'\x89PNG'):raise ValueError('Escolha outra imagem.')
 up.atomic(icon,png)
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
 up.atomic(up.STORE/'atalho-046.txt',str(exe).encode())
 state.update(msg='Atalho DesenhoFanart disponível na Área de Trabalho.')

def install_shortcut():
 if os.name!='nt':return
 marker=up.STORE/'atalho-046.txt'
 try:
  if marker.exists() and marker.read_bytes()==str(window_launcher()[0]).encode():return
  shortcut()
 except Exception:
  state.update(msg='Não foi possível criar o atalho. Tente em Meus projetos → Personalizar ícone.')

def cloudwork(op,d,dest):
 global cloud,library
 try:
  if op=='connect':
   candidate=Blomp(d);items=candidate.listing();cloud=candidate;library=items
   if not d.get('automatic'):
    if d.get('keep'):up.atomic(vault,protect(up.encode({x:d[x].strip() for x in ('bucket','access','secret')})))
    else:vault.unlink(missing_ok=True)
   msg='Blomp conectado. Use Recuperar ausentes para baixar os vídeos vinculados.' if any(not source(f) for f in files) else 'Blomp conectado.'
  elif op=='restore':
   library=cloud.listing();msg=recover()
  elif op=='sendcloud':
   project=d['project'].strip()
   if not re.fullmatch(r'[\w -]{1,60}',project):raise CloudError('Use letras, números, espaços ou hífens no projeto.')
   library=cloud.listing()
   for f in files:
    if verified(f) and (not source(f) or f in cache):
     cloud.receive(links[f]['key'],links[f]['size'])
     continue
    if source(f)!=f:raise CloudError('Localize o original antes de enviar.')
    k,size=cloud.upload(f,project)
    if source(f)!=f:raise CloudError('O arquivo mudou durante o envio.')
    remember(f,k,size)
   msg='Envio e leitura integral verificados por SHA-256. Originais preservados.'
  elif op in ('retrieve','erase'):
   obj=next(x for x in library if x['key']==d['key'])
   k=obj['key'];name=k.split('/')[-1]
   if op=='erase':
    if d.get('confirm')!='EXCLUIR':raise CloudError('Exclusão cancelada.')
    if any(x.get('remote') and x['remote']['key']==k and x['remote']['bucket']==cloud.bucket for pr in projects.values() for x in pr['clips']):raise CloudError('Vídeo vinculado a um projeto. Remova o vínculo antes de excluir.')
    cloud.api('DELETE',k);msg='Gravação removida do Blomp.'
   else:
    if not re.fullmatch(r'[\w .()-]+\.(mp4|mov|mkv|m4v|avi|webm)',name,re.I):name='video.mp4'
    if shutil.disk_usage(dest).free<obj['size']:raise CloudError('Espaço insuficiente.')
    f=Path(tempfile.mkdtemp(prefix='Blomp_',dir=dest))/('video_'+name)
    try:
     with f.open('xb') as out:cloud.receive(k,obj['size'],out)
    except Exception:f.unlink(missing_ok=True);raise
    inspect(f);files.append(f);stamps[f]=stamp(f);remember(f,k,obj['size']);msg='Cópia verificada e adicionada à edição. Arquivo salvo em '+str(f)
  else:msg='Biblioteca atualizada.'
  if op!='connect':library=cloud.listing()
  state.update(msg=msg,progress=100)
 except engine.Cancelled:state.update(progress=0,msg='Operação cancelada. Mantenha os originais.')
 except CloudError as exc:state.update(progress=0,msg=str(exc)+' Mantenha os originais.')
 except Exception:state.update(msg='Não foi possível concluir. Confira a conexão e os arquivos. Mantenha os originais.')
 finally:state.update(busy=False)

def act(op,d):
 global audio,folder,result,cloud,library,current,revision
 if op=='cancel':engine.stop.set();return
 if state['busy']:return
 if op in ('undo','channel','check','zip','prepare'):manage(op,d);return
 if op=='icon':chooseicon();return
 if op=='shortcut':
  try:shortcut()
  except sp.CalledProcessError:state.update(msg='Confira se já existe um atalho DesenhoFanart na Área de Trabalho.')
  return
 if op=='disconnect':vault.unlink(missing_ok=True);cloud=None;library=[];state.update(msg='Blomp desconectado. Credenciais removidas.');return
 if op=='save':saveproject();state.update(msg='Projeto salvo neste PC.');return
 if op in ('new','rename','duplicate'):
  name=d['name'].strip()
  if not name or len(name)>60:raise ValueError('Use de 1 a 60 caracteres.')
  if op=='new':newproject(name)
  elif op=='rename':projects[current]['name']=name;revision+=1
  else:
   ident=secrets.token_hex(8);projects[ident]=dict(projects[current],name=name,finished=False);activate(ident)
  return
 if op=='finish':projects[current]['finished']=not projects[current]['finished'];return
 if op=='deleteproject':
  if d.get('confirm')!=current:return
  del projects[current]
  if projects:activate(next(iter(projects)))
  else:newproject('Meu desenho')
  return
 if op=='locate':
  chosen=pick('locate')
  if chosen:replaceclip(int(d['index']),chosen[0]);result=None
  return
 if op=='open':
  activate(d['id']);saveproject()
  if not any(not source(f) for f in files):return
  if not cloud:state.update(msg='Conecte o Blomp e use Recuperar ausentes ou localize os vídeos.');return
  op='restore'
 if op in ('connect','refresh','sendcloud','retrieve','erase','restore'):
  if op!='connect' and cloud is None:raise ValueError('Conecte o Blomp.')
  if op=='sendcloud' and not files:raise ValueError('Adicione as gravações antes de enviar.')
  dest=pick('folder') if op=='retrieve' else [None]
  if not dest:return
  engine.stop.clear();state.update(busy=True,progress=0,msg='Acessando Blomp…');result=None
  threading.Thread(target=cloudwork,args=(op,d,dest[0])).start();return
 if op=='style':up.save(dark=bool(d['dark']),window=bool(d['window']));return
 if op=='frame':
  f=files[int(d['index'])]
  if d.get('reset'):cuts.pop(f,None)
  else:
   rect=[int(x) for x in d['rect']]
   if len(rect)!=4 or any(x<0 or x>1000 for x in rect) or min(rect[2:])<100 or rect[0]+rect[2]>1000 or rect[1]+rect[3]>1000:raise ValueError('Recorte inválido.')
   cuts[f]=rect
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
 if op in ['add','audio','folder']:
  chosen=pick(op)
  if not chosen:return
  if op=='add':
   for f in chosen:
    if f not in files:inspect(f);files.append(f);stamps[f]=stamp(f);links.pop(f,None);cache.pop(f,None)
  elif op=='audio':audio=chosen[0]
  else:folder=chosen[0]
 elif op=='mute':audio=None
 elif op in ['up','down','remove']:
  i=int(d['index']);j=i+(1 if op=='down' else -1)
  if op=='remove':
   f=files.pop(i);links.pop(f,None);cache.pop(f,None);images.pop(meta.pop(f,{}).get('key'),None);cuts.pop(f,None)
  elif 0<=j<len(files):files[i],files[j]=files[j],files[i]
 elif op=='run':
  if not files:raise ValueError('Selecione seus vídeos.')
  if any(not source(f) for f in files):raise ValueError('Recupere ou localize os vídeos ausentes.')
  if audio and not audio.is_file():raise ValueError('Selecione novamente a narração ou retire o áudio.')
  opts=preferences(d);up.save(prefs=opts);opts=dict(opts,quality=d['quality'],cuts={source(f):v for f,v in cuts.items()},durations=[meta[f].get('duration',0) for f in files])
  engine.stop.clear();state.update(busy=True,progress=0,msg='Preparando os arquivos…');result=None
  threading.Thread(target=work,args=(opts,)).start();return
 result=None;state.update(msg='',progress=0)
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def reply(self,data,mime):
  self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def do_GET(self):
  if self.headers.get('Host')!=host:return self.send_error(404)
  if self.path.split('?')[0]=='/'+token+'/icon':return self.reply(appicon(self.path.endswith('?v=white')),'image/png')
  if self.path=='/'+token+'/video':return media(self)
  if self.path.startswith('/'+token+'/img/') and self.path.split('/')[-1] in images:return self.reply(images[self.path.split('/')[-1]],'image/jpeg')
  if self.path!='/'+token or self.headers.get('Host')!=host:return self.send_error(404)
  self.reply(editor_page(),'text/html; charset=utf-8')
 def do_POST(self):
  if self.path!='/'+token or self.headers.get('Origin')!='http://'+host or self.headers.get('Host')!=host or self.headers.get('X-Editor')!='local':return self.send_error(403)
  with lock:
   try:
    d=json.loads(self.rfile.read(min(8192,int(self.headers['Content-Length']))))
    op=d['op']
    if op!='state':
     if not state['busy'] and d.get('settings'):
      prefs=preferences(d['settings'])
      if prefs!=up.cfg.get('prefs'):up.save(prefs=prefs);saveproject()
     act(op,d)
     if op in ('new','rename','deleteproject','finish','duplicate','locate','frame','prefs','add','remove','up','down','mute','audio','folder','run'):saveproject()
   except Exception as e:state.update(msg=str(e))
   res=dict(state,current=current,rev=revision,projects=[dict(id=i,name=p['name'],finished=p['finished'],count=len(p.get('clips',[]))) for i,p in projects.items()],remembered=vault.exists(),icon=icon.stat().st_mtime_ns if icon.exists() else 0,connected=cloud is not None,library=library,dark=up.cfg.get("dark",False),window=up.cfg.get("window",False),meta=[dict(meta.get(f,{}),rect=cuts.get(f),badge=badge(f),missing=not source(f)) for f in files],updates=up.status(),files=[f.name for f in files],audio=audio.name if audio else '',folder=str(target() if files else folder or 'Pasta do primeiro vídeo'),ready=bool(result))
   try:self.reply(json.dumps(res).encode(),'application/json')
   finally:
    if res.get('closing'):server.shutdown()
if __name__=='__main__':
 boot()
 if vault.exists():
  try:act('connect',dict(json.loads(protect(vault.read_bytes(),True)),automatic=True))
  except Exception:state.update(msg='Não foi possível recuperar a chave. Reconecte o Blomp.')
 server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
 host='127.0.0.1:'+str(server.server_port);url='http://'+host+'/'+token
 print('Mantenha esta janela aberta. Se o navegador nao abrir, copie este endereco:',url,flush=True)
 if up.cfg['auto'] and up.cfg['repo']:up.task(up.remote)
 launch()
 threading.Thread(target=install_shortcut,daemon=True).start()
 try:server.serve_forever()
 finally:server.server_close()
