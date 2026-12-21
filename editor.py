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
window_tag=''
def task_icon():
 dark=up.cfg.get('dark',False)
 try:
  import winreg
  with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k:
   dark=not winreg.QueryValueEx(k,'SystemUsesLightTheme')[0]
 except (ImportError,OSError):pass
 png=appicon(dark)
 path=up.STORE/('icone.ico' if icon.exists() else ('dragao-branco.ico' if dark else 'dragao-preto.ico'))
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
   command='"'+str(up.BASE.parent/'Abrir.bat')+'"'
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
DRAGON = tuple(map(base64.b64decode, ['iVBORw0KGgoAAAANSUhEUgAAAQAAAAEACAYAAABccqhmAABEQklEQVR42u2dd7yl0/X/3+f2MuVO7zMMwzAYnYgaRCdEjyCdIImSKCORIl1IEIKvIBGJKCFEIoKEKCFCokaIEn0YZYox5Z7fH5+9fnuf555+T7nn3v15vZ7XOecp+ynnWWuvviCiEdACdNb7IiIGH5rrfQERedEGHABcCXQDd9b7giIiImqDLuC3QNot76v3BUVERNQGU4FHEOE/DtwI9NT7oiIiIqqPFPAQIv5NgWeBjyB1ICIiYpBjf0T8hwEbAy8DMxBjiIiIGMQYAywFvu5+nwlcB7TW+8IiIiKqj2vQ7D8dGA68CuxX74uKiIioPvZExH+a+/0xxADG1vvCIiIiqouJiPh/jnT9FuBupAI01fviikAT0NEg1xoRMeBwBfAA3tI/G1gEbFHvCysCo4FTgHeBD9f7YiIiGg2boNl/c/e7Ffgk8DQwot4XlwMpYBZwLj5Q6b/A6vW+sIiIRsOdiHhSKDS7C7geOJuBJ1K3ALvj4xRs+RQxrDwiomRshghoO/e7G5gCzAe2Z2D5/rcA/kMm4S8B1qr3hUVENCruBe5y35uBYcjt9ywwioHBAEYAP8GHJT/lvl8HjKz3xUVENCo2RYQ01/0ehvT/q4CzGBgi9fbIuJcGjgXucd/nMTCYU0REw+Ia4PfuewuaaccBLwJbUl8GMBb4JSL236OQ5Kfd74/V8boiIgYFxgK9wI7udzdiAnsCj6EowHoZAD+ICH0lcCCSTB526/ap3yOLiBg82B94BWhHhG669OXAGW5drUXsFuBUROjXANNQXMJNbt1B9X5oERGDBVcDP3bfu1C5r2HA88DWiBhribHAbYjQv4CP6rvWrTu+3g8sImKwYBiy8m/pftvsvynS/0dT2+y/dZE77z1gK7zk8U1E/N+o7+OKiBhc2Ab4BxL/2xFDAM2yNyPjX60kANP370Miv+Ejbv3lRGt/RERFcQ5+Vh2Bn+2vB05EonctDID74ROQwpDj1dz6pxCDioiIqBC60Ww7FxG5Ed6qiOj2ojbuv8+58/2AvqXGzOK/ar0fVkTEYMMWwB+RiG/GP4Bf4Cv/VpsBnOjO9fks5zrUbTum3g8qImIw4ituARn/mpEKYLH1oUpQDZjYf0SWbVPxWX0DIQoxImJQoQn4DZrlU3jxfzoivNfwxUCqga3ceU7Msq0NX4Z8Vr0fVETEYMRk4E+ovn8HXvzfCRHe9e53NRjAmsBy4Ntkt+pf6K7h4Ho/pIjaotYBJ/VEKvGZXJdcyPI912e+/UBhtRsAi936ccjv3gTs4PYJYwB681xr8ns+9Lpz3QH8AdUYGB8cvxzYF+XzX+72GUtmyq8tvTnWZ1vI8j1iAKJRGICFxtrSFHw2JX43J/aHvkRKlt/pHN/Js0/yBQ+3d6MS38sRA5gD/Nvt0+w+rcAGiPha3L69OcZNUzwxpZEb75fAk8DhwLLEMxyJUn1fB45LjJ/rmedioOFnNkbQGywrg3Urg/XpxGe+/yKiAhioDKAJ6aXNZBJ08iVMEkgvIrhCs1Xy2GwEXAxDyAWbxVcA77jvk9BM/BZ66Re6/Wa7Y250v5eVcb5cOAslFm0LLAjWt7hn+X33ew9UhKQU5JKSkkwjG4NuSay3bSGSkocxipVkMo1wSf7HEQUwEBmAGcJWIgIKZwPDQP+DW/B59N1I9B+DKuqEIv5U9/kvt66SUXcHAp8A1iGT+EHPdku3/ReoMEmpqKR4HzKRpixLc/DZRuakEB6fi2lkYxS5JI3+3FfDMaCByADSeMJvmAeZQAuSRN5D1v4xiPBfcp8r3X5z3Oc/EvffX0xAQT4fBR7Nsn0EcLv7/oV6Pywy/+veEo7LpqKEzCJkIq14KSOXvceuJdc1Jq83lEhWoP97OQ303g5EBgClvQQDEU14PXcRIvSlSOxvRy8LyDAIKgleScxD1Xsuz7HdXIF7I/2/UREyjpUlHJfPYJu0c2Q7Z/L8jTxZRVQYKeTqs2CaHqSDn+V+D8cz3l+jF2dn97ujAudfA8UUrJtj+5runLcSE32GPAZa2enBhF5E/GehBJuFWfYxFeBF99nfWaTZne/XKKY/2/Yb3PcjKnC+iAbHQFUBGh1mkJqB/PCbooq6ncE2gLXd5yuUxoxb3DjLE+tPQEk8h+Q47lAU6fdF4IV6P6SIiMGKHve5G8q8ewjF4XegQJsWxAxMd+xEs3Ox6bfdWfZdB+nzG+c4psOd6w2UiDRQuw5F1BBRBagOLNhnFDLGTUH+/aV4H3h3sO+7FK+PN5HdSDoPufT+nuO4Q93nYagCUK3qDkQMYEQVoDroxc/o84H/4Y2CbyHRvcf9fsl9lsIAVgTjbe3G2gYl/GRDN3CBu47fuXXpEs4ZMUgRGUB1sAIRfzMi+CfwFv6l7tNE8MdLHNtcjAAbAX9BhH0Lqt2fDUe7T8v3x32GY0UMQUQRsDpYgQ/4WYZq/Xcl9jEd/okSxm3C2w2GI+IHGRp/kuOYicB3gPuBPwfrVxIngCGPyACqgxVkRqdZrn02LCphXNP/e4GT8HaEJ8mt+5/tPg9NrF9J/P+HPOILUB1YHLq56xahegCFUEgnN5F9NnLlGdFfTF+XIMgzsB9wHtkljWgDGOKIDKB6eA/PAF5HiT/ZUmmXJ37ngon/AF9DgT7L3O8ryf5fnh/sHxERUUM0AUehxJxuVPE3rPf3fkTQn3G/28gfB9CKmMRsd9yBKMvw/Bz7z3X7fTvH9i68ChEREVEFfJrcNfa2RAS6i/tdiAFY+e4rkbV/gjt+9xz73+q2j8uxfTi+LFnEEEW0AlcX71GYyKwQh7nlssGMf6NQY9GD8MziP1n2nwx8APn+5xcYM2III9oAqotFqPVXtudsKcHF/AfNbv+t3e+bgNXd92wEblLBT/KMGRlARJQAqoyFiAE005fYLADHGEAuYgzz0z8C/B6VGdsSJREtyHLMV93no0RE5EFkANXF68Ba+HiAMBYgmftvlWWSMObRCewKfNKtvwMFGCWxJ6o/eA7ZXYMhYjpwREQVMRlZ+bvo221nL0SAmxcYw4x/GyKCnlBgX4sULNTbbzRxAhjyiDaA6uJt5L6zDMAQxhDG5TneyoeDKvzcB7yaZ/8D3OetwDNFXF8MBBriiAyguliC9PVsngAzAuZjAE3BfrOBm/Ps2wH8zH0/qcB1hVV0K4Uu1PZ8g/4OFFE7RAZQXaSRlX4EfY1877jPbM1AO1El4VBtGIFai+WCBRQ9SO68gGzXVynMAU7FtziLaABEBlAddKGZvQ14GQXdJPPvrQ7AjGDdGsBlKG7/aWTFPxZF7PUCz+c53w/d948VcX1hDf3+IoU8Hbu639OQvSKiATCYGIDVga8nWpFxbXVgE2ALFK+f7brMfTfcfR6DdPxW1KtvB1Tb/wfAGaiOwNs5zrub+/w78M8irtOup78MoAkFJ30euR6/59YXMmxGRFQUzcj1VWxo67qocu4BRe5fCG1IZJ+MqvI8iPLv06j45uEoci+UAMzA9y/gt2i2386t78IT6Z5uv7vp60kwPOb22SnLtmEo7+CLqGLwZvhyZf1BE/I0XOfOfQYydqaBUyr0XCMiisIIxADGoBd7GD55JomJwH+BO9HLeliZ52xx552IxN4xwHTgp0gMH4lmZhO130df3/8NbtsVSBJodmMmCf04NPtnMxhOJLO4qGECqgWQbF5xSfDMykUPsjnYmPu69eaG/Fw/xo6IKAktiPisyGUbYgCj3dJBJiO4Dr2kE4Dj3ffTyT27hrBinhMQ0U/EN/oYjUTgPd2+ds5N3TleQv0BjPA6UEPQi5F00OS2ZfPNp4DPosy/ZAbfN9z4vw6ex6fxxHk6XhoxieMCZGs4D/iuW76B0oYPQjr8GPcsu9x9TkfRh2cFY/0aFTw1jHfr96rSfx0R0QfdeD06iTY0W41236eiF/T+YJ9d3bobyC8WN6GXfQqa3c163+yu4TNo5s8mdVgtvqsR8+hBIvnX8DECI/BBPyk3ficiwC7EMH6DbAKGsLT4hojxWRbg1xHDeSPY5xvAwSia8CzgXOBXSGWZj+wM6QLLf5G1f2aW+zzB7TObiIgaYRSecHKhHRHH0egFTZbHmomMZ8+hPPpsSCHiD2dgkzjWRP328rX2OtOd+wvAh4Gv4EX2YfjsvjbE0Ia7c1nefjcyKi4Btnf7fgjff7ALbwvYBDGUhe73v5GHoQfN7GsD66OZfZxbVkOuvBnAeqhl+CeRRLA1YjATyG9ofdGdr4uIiBoghRf/i8GX0Qu6G5q5w9m6A82IafTiZxtzBCKiTmRI/BQi5EuQqJ8P7ahnXxoF6gwL1lu04HRUxss8CLOC/XDX9G3kQVgFpQKnUeGRq9z3D7p9/+Z+P4IIdwrqGHQffjaf77bfjWwhwyg/OtAkqR+VeXxERMloRuJ9sS/tPPSSbo9m2NFkxumfhieO/6CqOzOQtXtjZNwKCSiN/PW34mdzE9+7EEF14/X6jVAwjyUIdbpxT0bSRy6x++9433oPihN4KNj+rPv8vNvn2/i6hFshMd/2vd3tt09i/bx+/A8j3RjvIdtIRERNYMa3YhnAV9CLuoP73Ypm9THucysK68BPIOPhekhq+Agi4lko//5uxBDORl1/J7trHElmTsDayPVX6Hzh8gl37AFZtn3fbftYsO5e9/kOMgxaIpGVCrf9jqawGpULrcBf3TjvJ1NiiYioKkphAE1In7UXPrmtA72844G9gR+jwptvIQPhh9y2yXhiGYmkgvEoZj8X4X4bMQjrC7hLYvtfEIGuiWwa5sLsRAa1q4J9d3X3bH3+zkYuwtFILUme+zNk2iZm4iWGE+hfXcAUcmGmEVMaR8wwjKghmtCLX8gGkEJi/vroZf1DmedLIU+CEdSaSHf+MJnE/AskKSSJcQMkFdjvB9x4hdCMQn3DpiBfDX4fgpjRN4J1R5DpHUmhQCNTDeYWcd5C+JYb70h3/pEVGDMioiQUk9duDMBi8svti2eeANP35wDXuPEeRrPzZKRSjET68G54UTxcriziukO0I799Gvg4stqngYuQaN+G9PinkSQQogPZGUwtWL24U+a9lgvceN904xfyEEREVAXDKU7vNIJ/AL24xcy82WAMoAX58c2/Pg0Z6Ia57R1uaXP7rkMmAxhb5r2+hAyGzUjntnNa1aEkYxuPDH9pJDV0unOXa+1fDfUiTKNYhlYUhVlsa/OIiIqiBb3QxUTygVx85o8vFaEEYPr2JeT3e5v00YOKeZjbrovy9GULthmHzy/INc4kvG1iPqoU3IPcjWPwLs1int0oFOloDGwrd+4J5A7EioioCbrx7bZzwewF0/Avca6KvblgNoCRyOqeRsRUzHFrkGkLMEmhVFho8fvR7NuNxPAJOfb9M3AtqhBk5z/F3cMY5BGYgm9gkuxeNJ1M28KF+NgLi2qMiKgrzPeeD13opR+GN6B9PTg+idH0VS2aEAOZjiLybiry+tqAHckU/0dQnsvMGJi5BK1ByG6J/VqQBNCGZu8eYJvgGj6b2L8D2S/WQ1mFp+NFfZN0LPy3GU/8saxYxICA6cC5MBLffWcy/sXeM8u+o/CBOWej6DpTM6bjxf8jiry2YchbYJF53e4c5WTkmfHvBPd7Tff7tMR+re4+x5MZ4fe+4N5vQglGFyJJYXGwbSnyZuxJpnW/BUkN0eIfMaBgunY2JmDifyrYdz38y56cPbuQy+ySYJ/5KIFmc2BbMgOKCmEUChgyBtCKlwJKnUF3cuOc6H6ba+/cLPf8OeBL9M1R+Cx9vRLmmTgAzfTZ7AodSKroTypxRETVYEwgyQg6yf7SboF/+S9HlvpkRJzN3FcAv0RluSyxZ6Mir2syPnFnoTvHWMpLmvkEmdLHhnjdPMTawb29gQyA9kxGuvu17aehZKgXUWHRXchUTyzgalKZ1xwRUVM0oZfWGEEXuS3V6+Cz2Cyu/g/Iv38n8Dt83P12qLrPK+RWH5JY3e17T3COkSgo6Qp88k6xuNqNsZn7vbv7/Rv324h8BD502VKE/4F3HYbRi6e4496HpJz/umdyCZJyJpC9UElExIBGWCRkLBK9TUKwbaCXfyfgTTyR/hQF3ByLrOhppCevhs98u6yIa7iUvqL2xngvQhpJIsWgIzjGJBqTRl7ES0AGS3+egjIM73K/X0OZjFsG440OjutBTUivQ3aBsBdhuTkDERF1xTC8FJAikwGEMfTnIAKdRqYevBcSm+cgHdn2z1f8oolMwrfkn++R6VpLk7+WgMHE//vwhG41AN5ETGybYP8uMtWDLqSK/ANfpegd9/1Ud71jkZHPRP0piIktRJ6BG5H9YTQREQ2EFJrZkjrsKPJn4D2OEoM2Rh6EtVHizvVu+zOIYHIZH8OxfhR8n5vYtmaB6x8X7HsnYmihN+MefHhuWJvAmMZ6bv8ORLybA7cFx7/kto+gb2xEChUF+bfbdxnwFL4wSUREQ6AJMYGw9t4peCJYjHT+S/C1A235udvfiC6sC3AN3tWWZASWnrsUlf62Y84iM4kon1ttPEoysn1/gERxS+l9A1nwT0a1A9LAfu7Ybvf7J/jafushyWUNZEz8M8oanIEPdMrG0Kz7j3lF3kVGw7WI8QARDQIzCvYgRrANIqQ5ZAYTrYcMgncjQ9jkYJvlAITL/Yigs8XZT8Dr4+GyLyK4iTmutQkZ5sJaffe5azY1xFKFv4us+dOD6zNJ4DfuXqYjXX4uKnJiqce4z+HuWldHzMCKmSTvZzsUCGVuzTeQ4XQXYk5ARAOhGV/5dgIKcQVZypehPP42JDaHL/ZI8qsNb6JZ+vOocm5y+zwyCfqbbt/DUcTgRijFNqwSdB2y/B+JmNdP3Prfu8/PoZRhm72vRRJNJ4oFWOjuoQMR9zSk309DTGgyUjNGuTFWwUcSZouvmIwvSXYFkmgWIZvCJaj2wlrEAiERAxDN6MW0l70bPxOuioqAnIAYwumoLfdnEmOYaP86suhfSnFVfQ5BRPejIvZ9CRncpiAmtS2aZc2YaF6L5ah82dXBfYxERP8zFPizFN+5aDaSBqwg6HgkhUxFhL+a22dV92xyuf+6gTvcNTyFJIvP492ktixCqtVX3fVPJRYOiagTLKglrAUY4kY0ox2KGMHjZI/6OxxvJLwCEfU4JHYfgwjjCXyMwYVuH3NDTkEqwInu+KsQ09kf+fbXRATWgYjyeDJLfP8Jnxh0L2IoVyau0dx81yIG0IOIewa+EUk23d3cie34mIEx9O2xAGIqZwXXtb5bP9U9o9vJzeBOI3sSU0RE1dCFZn6rzxe6A2fjo/VeR+G7uyP93vzfTfjKQmlEZN9HhGtuxnZENKcjBrBncJ5ktl0PIuTPI939CJQuPA8ZKLdDKkKSeC7A6/rL8YVCkvip27YCMZSJKBtxApISRrllOFIXWunrBWhCEtMEsmcNQmZ48caJbZaY9H6kjvyDzHv5FjG8OKJGMCPgSER8tgzH57vPw6e5no4SZiYgd+B8/It7vNtnDkqc2RaJzeeh3P9nKb30luX3tyMd+mEyieVe5Ib8JZmBS2mUo5/EFLftMbyXYjUkjSS7KY3CqwRmDwgNgVancAIi6GQZ8ZAJFHIRjqOvMXXLCv3HERFFwYqB9rhlbxQoE+L/kLj9Mr76bRq12AoNg0fQd5Y+GkkVYbPPYvGhYJy7ESH/1v2ejLwNP0ucb3yOsczAaURsun9PnudizVRGu+PH4zMqm9w9TXHXEsZWhD0Dty3iPifiYyrMRhJRIwxl3207enF7kT/bxOgkfoHaaR2JxPTZSJ+eSGa77hYUXjsXEcsMJA0MQ5LAK2jGvhkR7qIc19WMfO0nu99HIPtB2o33NFIpXkY+/9uRmnAbslOYCD8FJTLt7u7xQbzxcCSy1puh8HXgSSTdrES2j3fccYY2NPsb03vPLR1Ielrm7m8ZUmEsO3EvxLgK4VB8aPVHkF0kIqIqaEczYqEiIqAY+l2QlTuN2n0Xan7RjkTkUYgQ10fEeSRqo30IEu+T529Fon1S5D8cMasUMiyehJcGfuw+v4gY1Y/o27yk3OWvyHK/eXCtKcQMRpCpKliQkVUL+lQwTrEJT/sFx+ze/785ohCGqgTQgvdPp8mc6ZYiaQC8qPs7FAoLfvYshGFoNn87sd7amY1Fs/jbwfpfonz819HM+jlEeF9CM+sPEJHs5I45FqUDfxQvETyNGNYzKAbhUTfGuvjuxMPRbN3rfo9z41iF5VzvxYnIqPh6cM3WxNQ8ClancD6a1S9y+26GGJM915F4aWIJvo9hKAlsjlqcRURUHObqsipBpvNah2BrO27dhEIXl8GadqbynKNYHIbP6utAxsd7g/MciaLuwhm6Hakoj+LbjRWCVfHtwRv8puE7ELcjprAKYiTZPBBHuX3ag3OaMXE0Un/WcM8yDHo6DfU1zCZtvIyiGbdDUpKtj0lHETWBueRMz52GyoHls1DPQoR5Mnq5t6c8d5ZZ6tNolgaJ1IvIFJ9HolnfIv+moJl2gxLO1YaMejZbT0C2BetG1IbvSmzp012ooIhF/qVRzYA5iGmGKcLWLn0iimWYjo9WTC7vkr+jUhoFN0VEVB0pRLzm4jqHvn7tsYgIQxdYKyLafdGs/SNEpJtSXLnsVnzBkWS04cVohgfNsFb/L+3GPp++wT+F0EZm9qLdQ7YAn+H4nIlOd+z+ZBKoVQ9KVjhudsdNds/0Wbf/A6j1+JModwLEiOYir0m2wKFkXEFERFUwEhHHbviX7xS3zUqC74EI71dIQvg4mYlEw5G94GgkKm9AfmOjFQZ5BonkYXTiDkhkHodEYVMBjkL6cTH+9iSSDCAfTEoIw6atC9Afg2f0ZXyV43Dc5uC4CcH+30GM4y1k90g2aRlBpur117L+zYiIEmDBQVZk08TsJFoQQW6GmoxchNJpb0bJQ7ujF9pCfs0YmA3bkjnT/Re5636EVI524BZEMPOCfUYjF5zFBJRiayiFAYCYV7s7biQizm73GdoHrkQ2k2SvBcs/aCazBsLxyM5wEzKq/pi+Lcu2D/bfppw/NSIiFzrRC3YFCk29jkzj06tIJD8KifQfRyJ4knC6kATwWRRz/xCydl+FcgJypfqGfQrPQ/n+05Df/CKUCfggfbMJN8TXMPg4pcNclKUwjWZ8mzNrxWZZlGGr8tdQJmOS6VnMBWQyWKvGvBliBGlUdSl0s37crd+/jHuNiOiDJjJnFlsewrvRHkMVdv6J/P//wxur/og31CUxHBHA4SiA52SU4JPNkv11N94+SE14BxGmYSQKiLGCnmnEGObg4/9nlXH/5TAA8OpAp7tP8360IpUnfJaX0FcyacczhTBkeJVg/Pcjb4BJX1bYdSIxezCiAphBZnXef6MegdsjQ9OGiMDWcMtMpLuOQkSzHz7V9bN5zmN9CIYhQkkayDrdGPe43ymUcHR8lrFCw98cZDk3vbuc4hvlMgBDi7un0I+fcs/qd8G1vkSmSG8eBjuv7ftg4lq6UBRhGhkK1yjzOiMi/j9aUQJN6H7aDx/LPhNP9OuhGXk9t8xFdQBXRcxgKgrISaOaAOVgH3f8ZsG6wxFDStoLjFC+h59pH3LXXg76ywBwx3YgO0Bo4OzANy6xJRTnLVYAZC+wffbK84zSKBAqSgARZWFzMvPof4AkgclIlF8VGfVMtx2O3H22TEIMYGdkmLOOPlaAc3bxlwKIeP6NDIchJqGowPWCdVbzP40Yj6XRrk355bkrwQAMJg20J9ZtRKZdIJQELLYAfMHSNNkbpc7Ed1S+j/JaqkcMYYSdfx5HRqdVEQFMRrNQrpmlB81m95I5o63jjl8F6e0PlnhNawXjJHEdMgiCCN7OeSA+9n9T8lfpKYQ2KscAwKcId5PZZ2Gr4PofROqVhQsb8+rE1xY8Osf4nSgWIlc0ZkRETljdvG+gmXoXZFX+BgpI+SvZZ5VTyR6V9mcU2TYdXzxkOaWl+pr6cC5KClo1OH5HFA8wHkkDaeRNOM19PwcfaVcuWhDzq3SXH6spEDJUC29OI9fm5sE1mOqwd7BPrrZjTSgByvbbiYiIImCVeM8iszV2uCQ7/HYH265AxsET8LOUlf661K37VAnXE7r+TkYW/pcQI/oSCrd9ByXbmJEyVANGuzH6ow834Yt9VhoW92A1A5rJLBd2KmJ44JOG2vBdiQ8tMH5YRn3HKlx/xCDDKvgXJpxp7seL9n/Kcpy5/GxmvhmfD7AKfmZbTv6OPq3ohT8KzeRG2ObS+wwyTp6Jmn2E1YbSyFbxkPt+DP2f/Q3jqF61XsugbEeMqgu5UdMoHPg8fPMRY0KHu+2vFzF+aGScU6V7iBhEsOCei/BVe5YhA2CYVRfC6uiZX95cb6PIjCGw7sBNSKzeBOUEfB3p7GHyTKnLPkgVCGP/rZBnf9GDz3qsBswuYIVXQ6PgX1CNAfBuwZ5gezGxDR91+1qdw4iI/48ONLtZgkpIsDujmX8hCi6x9SMTY5gLahP3e3dU534cXly1ij2ro+i159FM9y+UJ/BFd+5N8SXEL0O2g78hJnMIskfcQX5m8DV8NF4lMIzc5cMqBau9aAFDf3D38lvEjC0K0GwBludQSA0w/AqfYhwxxNGFEmcuRRV7XsU3vUzjo8tM59+AzLj0yYnxZuCNTVaW+wN4d+LDeD38oygnYBLyKmyI3FsX4xt35lteIDOx5nZk7EuqA5eQGSnYH7RTeg5BOTAm0IpiHkJG/HskhdlzNEntzCLHDqWjKAUMUXQign4S+ZtfQdF195Pp/puFD73NtmxIZsnuFkTs33Jjh/suIJMQu5HL60oKE3spyyL3eWewbgVKChpD/1AtT0A2NOFTiZ9x9/EVFOr7Pbz6ZZLacopnTFe4Y/aowX1EDDCMQoUwX0UipYnmt6HZ0maUOYhI10WiuHW4teVe5Nazyrdj3djnoJfR9P+3kFhvBq7tUMPQcKx33fhLgnWHI5//xvhmH5ORz38qXvxfitKLn6UvM3gdqRbhuv5Ywc1mUUxNxEqgFTGdMLqvA6k2ls7cGWxbt8hxLTLy+hrdR8QAwTg0y/8F6dUWV79KsM/hKLFnlls/FUWWfQDp5esia/5dKCy4E18CexJSA+a6Y6xWHm6cJ+hLpAtRqu4DSBXZBBm7dnbHtSFmdAjK5rsJuCE4fjW8++xipMIcS98uxeFyUJnPL4UYQK0aeZpnoCe49vVQ8s93g+u4yG37VpHjdgXjdRZ5TESDowcR2XV44v8+Xpw13/IP3D6r4V1en3P770JmwYlrUbrpWvjGmRPxFYDG4Ztphr7oC1Bw0Elue5Kgvo9e8hCt9I1JWBtvvDwI7wXoRMQzHBnNbqUvEyi24m6IFGJytSQaq2psxsBzEWP+MT42wKIHiym6ajB37nolHBPRwDgbEZ0R8/8lttuLdg4KITUD385u/6eR5f1FFKKaRvaDNJrBv4yIb1vkvloTEYsRdw/qHxjq6k8iX38yQOer9CXQNnxYr838zUj9mIMv9HEQ2UX0mfRtRGq58qUY9SZQ2869He5+LP7/ZaR6fQ9JZZCZIFSsm/JESg/IimhQzASuQfqv6eXJWdcCUG5Gs8tYfNGKZ1EgykuIuK9HlnrrwPtlZOE3vT9cXkQW+puybP8YCjs+h0z32inArsHvkUhtMXuBNcaciF5gK4pxPoUt27PwjUfT9O1oVAhjyN0ZqBpodfe0TnDNzUiy2RvP7GxbsWnAZjy8uIb3ElEnHIsMcbeTX+xrQ6LhDxEx2Uv1b2R0m4OYxDOomcaVeGJMIZF7TnDcRXgLdhoxjReQKmG+eavjfwM+YSVkAKviLftv4RNy1kOSwp+QIfBiiq8s3InPSkzTt4NxPoymusFASaQQAwxn+UlIAjoKXzTFmNrcLGOMQNLOFShN+gB8o9YHangvEXXCL/Bx+TcW2DdpobeZ2sJPpyFf+2QkASRzAvZEgT1P4EVUE7HnIsLLJnLvigyU+6GiITugfHe7hpvw1YJ3QZLK40gdmUt5rrmwws6eRR5TbQmgGzHRMFFqOGKUdq3Wceh4fFiv9TtMGjhDySHXEjGIkUIW+9+gP3ubAvtb7bkzURLKle747mD7o4jgTLUYFZzrtygN1/rwrR2MvTuSRnJhLlIvrMSYvaDz8AS+IZq13kASxTqUjxSZrbi+TuGS5OOpbkvuk1G1pRDWc+Fxd50HuPUH4xmXFT89MjguTI2+HTHOnejr0q2VVyOiTjALcprCwTDWBbcDJdzshkJwzWf8aZSgYzgDvYggsfwuPBGdjpiFnTN8YbOhBc1qYQDP5sH28fi23/0l/hCzyQxcmueeQTZMonoRdHsg42xSxWhD/4eF8f4ZRQjujC+H9iX6GvW+6Nb9LDFesxvD7rdQz8aIBEptWV1vhGJeIVeRRe2ticTLaYgJbIBsA6uh4BrDNfiGlDsj1+BC9/tryIB4gfvdiTwH2bAhikg8w/0+CTESa/M1Bun566Aov11RHHwl8ARiAl92v09313kumcSYQv99b0mjF8YYRKSXumf8ZmL7Cnfep9zvUciYuQMq3tLm9iFxbZY3cElivJUoFNuQi9lFDBKY3z9N/pz4diT6L8PH21tSzcHu+xIyC0u0ozZUW6MXeHpizPHIJvBpZEtIZq3NcMfb9V1O3xyDtfAqwaVIB09R+Zj8ZuB9qKdAKCJvj2/+WelAoNWRNHMnucukpZDr0ZKjHnbrhyFmNRKpDWkyS54/69ZtmWPcP1FaIlFEg8LEwzT5w1jbyKzxH7rLkgQxGt8T8EhUnOM4N04TIpJuJLruhWaoy5Cban1kwX4gGPNe+uaptyCxuNft8018bbxqS2GTUcOS8L6/g6ScSgQCzQQuxLsv8zGVlHuWYU6/4QjERK0PwEnBNuvReFiOcWch6aDU+owRDYZ98S9OMQUiO/EBQGlUgGN3RBCPIzXibSSqvoHPJ7gdhexuhUKGt0SGp6PIzkjSSKzdDRF0E5n99sK+9/Pw9e5rqYJNQBJQ8rqvQtmMWyGmNh5vrDODpSX0TEbMbUdkBL0Wz9SOw0tlue7LsgM3oS8jPwSpT3Pp6+Wx5/cI1c9gjBjACPvLFfICGJrQi3Ue0unvR0xgJPLN74CIewdk9T8ZpaouQME6y8lO8A8jRrIjMqg1IyI5GEkq1u+uC1+b8HgknbRQvzLXrcggeSGyGRgB51qWuGURYpivIYPo9Sicekf61lPIhXYkSYXFWMw2sY/7XybhozINHfjgq2/X6bkNSjQiN70LGYx+isJKS4GJw4ci196jKMDnMRSccw9yLYFeunEoSu9txAha3PclKGR3GGJKU1C23weQGHs6ano5FhXDPMAtv8UbuVZQP3QjtedFvF4+IrjfHnxjz3b3bJ5zz2oBYqTlXL8V/ZyIbCEgw+ECxIQnI/VqudvWjDcGzkZSG+j/+3kdn9+gQSMygPfju8UORzNTqfc8Gb1ElnX2ApphXkO++4XI8HQHevlH4rMEt0YGwldQsEoHIoy/IqPbvSiibybSiXtQ9No/8bNtPYkffGefl4JnUotAGktuWhvV+QfPYLdAWZrfCa6lNfGstsH3U5iNZ9YRZaIRGQDIGj8Vidu/7Mc4rWjGXtuNtyrSRcOGnqbfz0Q66ETEDJbiw4D/iGbTLny5sZfQy3qT2zeNGEC9iR88A7BKSbWCMQDzUICeezsy5G2PVLDFeBtE0lV5EpLinnHHrKzLE4yoK/ZHL+78CozVlPj+LWTMG4cMXp8GPo9CkM9BL+7diLgfQET0NnoR7Zp+h2/7Ze21rSnGQGC6HYjwksa6al+bFQrd1T2rZcG2OfjkLXPbZguLbsF7dT5Z6wcXMTAwGm9E2rKfY6XQS9WELNAXI6Jtw1vyU3gCPhYFE4XHt+Or9nbiCclKXzcHy0BAKwqMqrUhshPvTk0jxmmYjQKzdsW3RM9lXNwA//9XM5x50KPRIgENC5AYCTK49Qemk/ciI94jyAjVi3d/daOZqwvNUGY0G4V0/HY3xlJ8Pr9hJd7lV+nIu3JhYnMtGYAx0pX4iL1Xg+0t6Jk+jjcWLs0x1oOo2Auo8lNEmWhUBgAytr2ODEPFuqEKYS4S63dHUsZKRNCLkZFwJTI6LkW6/kK37T2yE7dJF8ZkBkrGWq+7l3q4InuRPQXkhTG04tOsrabCe3nGsXDnMxkYalVDopEZACicFiqTTDMcuaReRKGqk8gk2mFIr1+Or0W3Aumx77nFJAfw8fbL8bEEAwkrqF1R0BBpfO2FF4P1yxFDTSFJYEGBcR5Bz96yOSPKQKMzgHvc54YVGKsNzYrWNvx5t97y1luQ6PoexSWdpMlkCAMNpprUCk3omTThJY9whp+P4is6UQLXP4oY08rBbVHD+xhUaHQG8D/3WYkYcNPRD0G+f8sETKGSVcMR0fRQ/a46tYDZOGoFizVI+vYNK5EEZvr/f4oY8/fuM3YLLhP1CketFN5yn6tUYKyVyMA3Bbn6OhET6EAEvxrKGZiJjH+t+Ii1RkUtdWczAjaRmwGsia+58G4RY1ogUH89QUMWjS4BLHGfE/s1irAY6f1voiATK5YxF6kD67rzPY88EJU4Zz1RD5tEM97jkryGUW4xy38xzPUV9zmDxp/M6oJGZwDmzqpE00wz5N2HvAuWbbgZEjVHIt/50yiDrpYltQcLmvE1GkDP0+ImpiEPi6leC4sYb2EwViwGUgYanWsaEb7ar1E87kdFOq1OfxuyWD/qzrU9Shv+ITEEtVSYjSWM8GtGSVRtSKpK4yWrQl4Awy2o98KqKCozogQ0ugRgVXke79coHqeiZKBXEQOYhHTRhajSTTMKWR3FwLXuD1SYSxR83MYD6Ln+BcUAvIaP7DsPSVuF+gRaVmEx9SEiEmh0BmCVe66r0HgvIjVgPrIBrIb0zDTSTa9FxSyKbV4ZkYkVSNy35/dcsH4hmvVDw+RMFB58LLkNlmZQHChh1g2FRmYAm+AbYdxR4bHfRkbB1ckUK+9FCUGjyxl0iMOyIdvxJdafDLbviojYCqnMxPdqOBMVWYmIAGTwsWSQg/s5Vi7sjDIDN02st8SgRkcPPiKvFjBDrVX8SeMNd83u9zXAae67lWSfG+y/W5Zxf0hpDVEiAjSiBNCKuuSCXpj+1APIhxdR4Y+kNTpNNACWA7OZhJWSrWy4BVb9FxkBLQcDVEjFJL0b8RKCwXT/t+p9g42IRmQAJyId8lVUE75a/uznkM+/lFbVEdmRwjOANd3no3j9vcd9PoyastxHZrDQrah/ou0TqmDWcOWFet9kRPWxFl4cnNXPsQrBSlg3IpMsBj3UVgWw52jNWs8Mtm2Cuj7NQNF9l9L3ubfg28I9gi+uau9DGxGDGi0oPjwNHFPvixkE6KG2DMCs+OZVCTsZH4bKpYO8LVY6PYlWZPBNo4rEViX6SSIGPb6H/uz/0PgBTAMBPdSWAYAMe9n6OnwBNWWx7XuTO7ozrAZ1mPv8fo3vI6LG+ASxAWSl0UPtsxqtlFcy0edcVI1pjNu+Cz4rMBuOJrN3wQ5ElIVG0G/H4PO+N8SnAEc0HrZ2n5cn1nej/IuwlmI+XJb4/Uy9b6xR0QgMwPzBJ6FacBGVQa16AYT4iPsM27Kn8OJ+OliX79oWovBhQ77SYRF50Ai69HMoPnxJfweKyEC2mvvVRDey9oPyLQwj0f/7Kl6kL6Z3wt349nClNoeJcGgECSCNOH4MvqksLDe/VrCOyU+QmenXiZKErET4W4jZF5JObNa/mxgEVDYagQFEVAct1JYB7Oo+H0DRfNaa3Hz5vcjeswIxiELSiamDx9bwHgYdGkEFiKg8rIV5LaUqS+z5E7Adsu3Mx7dZW4Zcg++i6MtCDOBGxESWElE2IgMYmjDJr1YMYBI+5uByNMsPQ3kBn0IRnhuheozvuOsqxAB6icTfb0QGMDRRawawr/s8A692LEIRfE8jA+AjwIGoEas1U42oMqINYGgijKGvNlLAWe77BVm2r4oYwXvA+ij7byB1URrUiAxgaKIF38242lgfeRzuQLN7EmNQEFAbYgaP0fjl1hsGkQEMTTRTO/H/cPd5SpZtnSj//3lUHKTbfY8MoEaIDGBoohYuQKuc9Engj6jichLj3T5vo1JhTcg2EBlAjRAZwNBEtYOArAPQViip51iyqxuTkc9/Maq03EIswFJTRAYwNFHtPIBm5Ob7GnARufP1Z6MCIL2o9t9bKDYgokaIDGBoopoMIIV0+01QV6UL8O3Uk1gTRQaCGoM8R3E9ASMqhBgHMDRRzdm/BVn0DwBuQvr9OsjNtxjv4mtFhr+X3fcdUN+FiBoiMoCISiKF3qnVkQTwceBZpOcvxxv6rLDLWKT7T0UdnmO6d40RGUBEJdGMQnq/CvwMRfeBiH4xmSXWJwE3oFLgFiYci73UGNEGMDSRJnerrXIxCtX1uxOVG7s4OFfYEdjQiSagSShE+D/AS/V+MEMNkQEMTaykct2NWlBXnluAs1H35D0Q0S9HFv6wjbdhFVQJaC6wBvBrVORzRDEnjagMIgOoHVJIB26h8rNvqViBDG/9xXRkuLsAdWh+HTXqeB0Rf1i4M4lZyOW3I8oQPB8ZBbev87MZUogMoHZIAV9EM91o6vvsV1bg/Huhzr1twBaomefpKN6/UFmvDlQPoB15CP6IvATPAjsRm3xEDDI0oWYmixFxnIJq4dVLEhiGYvDLxe7uPk5w97YP0uGHFXn8eFTL/0eIicxAs//ewF+pfbnyiIiq4iOIYLYHPoT04y2Q4aweTGAYMr6Vg3ZkuT/V/U4hoj26yONbkfh/Jirn/XVE8BNQ4NATVL/tW0REzbAu0oc/4X6ngN8Bf0P+8rHUngl0ozj8cs67MUrYmYrsGe9HGXyjizy+xz2T2/A9Hqci499YFDa8dZFjRUQMaLQgQr8osX4MEn1/hXLgx1A5q3wx6EREVw4D2BXN3GPc/f0aWf+LxVRk9U/jG4RMd2N1o3DgHWv4LCIiqoZ9kAssm749FaXIPozCYHuonWGwDUXilcN0jkFVe8aiVt5voqSeYtCMGN6miAFs7dZNQ8xoOCoPtl2NnsOQR/QCVBdHorZmryTWp/Av+h9QzPwP0cxoqbRNVE81sGIgpf7/zcBqqI7fSuAHSIp5osjjW1BcwK4o6OcRZFPoRQyhCUknsQdEjRAZQPUwDsXDX5lYvxVqbd2OdOkvIj16deAfyDI+E4nDI5DBroPKxg+YX74cBtDrjvsg6tX4tRKOt9DzDwH3oAYgLfgCIMb4atmvYEgjMoDqYUNE4A8H6z4B/Bm5A8N2VvcD2yIf+BoonPZLyFg2BTGTsYghVIIJWHBOKWM1u/1XR9F+X0Yt218pYYxWfPTfE3hGtCLY3k6sCFQzxGSg6mErJOIudr93Q+rA3cClSA9fFuy/AhH+zmhW/QoKtnkTud1ec+O9hpjKu+74xdQGzW5ZxV3DWOCSEsdowSf+vBCsN0bQiphMVAFqhMgAqofV8NlwI5En4JvAh4FzUJms+WR/2c9AHXQ7EMGs75bdkbEQJIr/HdXSr0V3XFNBOlHG33vIuLmA4kX2FD7W/ym8vaPZPaPR7r6WFTleRD8RGUD10IQnzGNR4E0HmtEPBG4HLsxx7EI88wAZCjsRcUxy31uBjyLLeS0YQArN+pPxZb5vctf6EJrRX0GSyXC3bxv+HTMD4lbut/UmsOpEbe64FLXtWjykERlAdbECubhOQ7Xv2pHP/GSUMFMsViIib0d18xa65Q0UPfe7Kt+H2YrGoPJeoGq/S5EBc2PEGNZCTG6Ru7bleNtBK8r3vwv4ALIBmNFvOb6S0Arqnyw1ZBAZQOXRgsJ890Cz+DFotv9AP8ddjhjBcEQ0LchDMBu4FYnN1Zw5TeIAZf49777/xi3FPJcxwDz3LBbhXZ3L3HfzeNQyKGpII3oBKocmZLT7O5rxX0M67b5I568ETD9OoZlyPmI2bYh4qvV/jkbuzC+437eUMUbKXadJECvdOpvtu/DJRHFiqhEiA6gc1kTBPNej2f8c4CD0Mt9a4NgUmvmy/R8bITHf0IzUgaVoFt4HONgdXyoTKLRvCs3a17j7swSgO8p4Pkbs1tE3ZACtSLK5B6kJ65cxfkQZiJy2cjgCWe5Pc78vQFJAO77ZRQswB9kFbifThdeOsgZfAG4O1n8VRd79DRG46dTgS2ifj1Jqf4gMaovJrw6kKVwVqA15IC5DBr0PufWnu/sqB01ILbLKwMaAut09/Q9JUJsDP+3/XxJRCJEBVAajkKh/WLBuEUp2sRd9HWQPGIakhNDQlUbls7uRxf8jwBXo/1kPr2OvdPusQN6AsWjWvB3VGFgA/NyNt4j8WEH2/9/CcachInwPxTBYBODLKC6hHKRQ9J8Z+qyK8HB3vb1IujgKqQRLqvJvRURUGHPRyzo9y7a10ax5LSLMAwuMdYzb73TkM38exQ6ACGYWsAESyS/CF988zx33C7fNZtVcGI0YSIgWxMx2AF5EEs0IJAlMRpGJ890+paINhTgfhi8LPsrdzzp4/X91xCA2r8QfE5Ef0QZQGcxFM1gYFtsKHAocD9yHZrm/olLY+XAOcq0dgMT+aXhVwfzroFn6AeBGROhHITXkYORiOwERbS4pLxTBcd/HIwK9HsUoHITcje1I3dgTuS8XUh5CH/+q7h6GufHsHp9CORGHEN/PiAbBD4A/Bb+nIRH+W4hgP47y3GeWMGYX8B1EqJ9ExLIKmoW3Qdb/S1H48BH4CMEZwHX4eP/9EeNIMoIefOmtJsR07kL2ht2C/VoQsU5EGYwfDda3UjyRmgTwXXdd2yFJZlP6lhI7GNkZplTo/4nIgchhK4Px+AaYKZTRtza+3NUBaPbMpTuPQgTxJeBclDQ0FTERkIW/E82+byJ7wXqIkM5HRHk1mvGfQwa7Dd01XenGnIbUAjP8GYMYhdSNm9HMuymZgUW2/+ru3v6AwnbNa1Fs0I6l/BpR74+YkLUMC3Ed8hbsSYwJqCoiA6gMmvEZbLOALZGu3wL8GCUB/TNxTAci0hPQTH4kmmXfRqrDvcExS5CBb1lwvi1RLv7dqB5fChkAp7l9HkQeh3luvKeQy3AC3he/Bgrn/SCqwnMMiuAzmO9+JWIMTyLCfBepPO9RfOLOSveMhiM1aCwynC5zzyLEEmTTOBov2UREDFj8AjjLfT8A6fogF95t9C1zvRmysJ+JxPe18ca2rZHq8BiazQ/Fp9G2I+v/YcBf3O92NKtuhGLy70VMwET+VlSX4B40Az8KHOeuc4E75iD6EqFV6Bnlxr/D7dtF+ZiMpItbgF2Q2+8wd98tWfZdgtSR6K2KGNC4FPn9QTnyZyAR/p9Iz03iWtQ7zzATGf/+iET2r6HaAFPRDNiDxHdrvHkV8O3geCPWdRFjORIRbWtinx1R7YGwYcdb7nqSpbiHufNORwZB2/9eNHNPpHTCnIJUiD+jAKOTUS+AGYgJJCXSXyGD5PAK/18RDpGzVgaPI/G6AxnqfoFmzk5y6/3PBd9PAj6FjH03I1dbE5rdLUEGRHRTkQj+2+D4NLKkP4ai9T6LCoxcg8RuI6xb3DIOEdwI5DFYkLi2Fnfts4Cf4MX8DyBp4nTkRnwDxQU8j2bz/7nvL6OAprfJTBVehET+99yxNyBpZ3cUMzHKXYvVBzjbXe901HcgpglHDEhsh6zWM5Bbbk00g76ERPwkvuv2M3yMzFn5KuBwRGyrIF19DzQjLkVSwlhyYxKKCgxFeyvoQfDbSnsnMRHF/T+DSpZ9EBHsGLe9HUktO7v7+x4yWP4FMaEX3fI48izciqSbC5EaYWXSZrn7fdWNOZFMnb8FEf4xRCkgYoAihfTVN1GxyyvxgTKfRrPd6oljNkKz49Rg3eaIWNJ5lheQTlyM8XYq8gx8FhGVMQA71qrxhmpCk7uHe5BHYHvEaLZHM3MxAUAtSLKYjRjE4e45HAl8xo37a7fvdKTnW4XgFFITOoPx5iFDp9UXiIgYULBw1geRaHwGnsg60Ux/J5rhQtzj9k+ONRzZDY5HFvrn0My/O5mEUQzWQMRzKpJOuvG++ySxTUW2jGdRWLGV7pqIIgMXIPdff3EZknBARP0YUjFsnbUtM/fidJRLsS1RCogYwPgxEoGPDdZZEc0FyBU4DC9y74lmv8lVvq5Z7rp+hhjLCHztvbGIqPZAbsLL3T7GrFJIndgNqQD9JcA25Ko0Yu9BhtKfIf1+Q7KrJlcjySqboTCiH4gPs3K4BYm9zwbr0oiwtkQi7h9R1ZxO5B68D+nq1fwfOlAy0TAkUZyKCG01ZNQ7D3kUvof0/UfJLDFmEk4lSnVb+S+b3VcgO8mbyGD5ffcsXk+c72xkh5hClAIiBiCsWOYm5H5BRyMRewlyGc5FSTCL8eG11cDmiKBy2RVec/uMpm/UXQrZCXZDlv3+El87koTMg9GF3J/XoFDkNNnbgrUhRnoEMTy4oogSQGWQRrPm/eROlFmArP3bopf4XhRc04Ws9dXCvSg+4B85tn8MWebfpG9UXxrN/kupHP6LpA/wtQ57kCp0HYqMTGIZYhoHkenWjOgnYhxA5VBMPb40Evv3QC/8Kmh2e76IY/uDl9Esvy1SQ0Cut+OQMTIXgVvOvpUh6y+aULLRGHffvUjU3xpFUp6EJKNkLQA7dzM+izFWDq4AIgOoD9J4X3mt0IEMj5chleBMCs/sYc2+Ssy6aRTElELEbIVMW5Ax8GXkHh1GJgPYE6U77+/GiMRfIUQGMHTQi4xs1shjKZqJ03mOsZl2KiLISqgCbyJmNBJFPE7Blzi3HojWLGQliku4DjgR1UewykERFUBkAEMHiym9jVgK6dyzkO7e3559ZnRchnIP3kGxCsOR77/XnXMBIn7reTAPSS6LqKw9YsgjMoCIfEgjou9FXoLVkdrybp5j2pBkMcEtbfg6g4tQNONyFJTUjuICNnW/X0HJScuR1HEvMv5d5s5Zqz6IQwaRAUTkg4naT6GZ+jhkwV+K7AjzEVEPw6cN96BAo2Vu+ztun/+haMkl7vdkN+4r7jy9bn+QRHAzsgecggj/HSIqjsgAIvLBLO4LEAF+GRHnKm4Zjyz2byHr/tUosOdVty4ZPNSGGMXzqMzYzUiieBNJGLjxL0Y1EnZAjKPcGoQRBRAZQEQxeBffj+BZMqMdy8FifA/B+WimXxP1BPg/YD9k9b+LqPNXFZEBROSDhe1ao8/JlNbUtNC4IFXhKRSnsC5y9R2HQpQjqozIACIKwToNWa3+f5UxhuUAhL9DPIKPADwVX14tosqIIZURxWAp0tP368cYIdEvQVWJQDaBPdz3ecA3632zQwmRAQxtJGfmbLBy3k9QfkmuMKIwjQyGa7jf5yL9H1TiPKKGiAxgaKOFwmW9jQEsRtmO5aAJH1VogT5jkGFxAYryW0FmhaSIGiAygKELi8cvlOdvDCCNxPZy+gKm0Ltmxr/FKBR4JSqEehnyBKxf74cy1BAZwNCFEWUxEgBkNj4pByEDeBFVIxqGb1X+X5StGFFDRAYwdGF6eaHEGttuVYJ2LeNcaTJTeV/EVwFe7q7jQVR8NKKGiAwgohBs1l7qln3IrCRc7Bjhu/Y6iixcBzGAZtTpeAblqRgRZSIygIhCWIkYwEOIcCeioh2lIGQAK1Fk4T+RyG8MwPoglmtojCgDkQFEFIIR78v4smf7ljGOuQHN5nAbUiesV8FTbv2B9b7hoYTIACIKoRe9J8+hxJ8/AHtTepOOkAE0o1Lls1B4cS/yArxGdQukRiQQGUBEIRgDeBsR8QMoY2+9EscxW8IK9/kEii58H97A+AcUmzC2xLEjykRkABGFYIRry2uoUMc+ZYyVQhJAGhkBb0fSxHJE+Le4/dap900PFUQGMHRhwT2Fqv2ms3y/GrUqK/b9Ccew4h+gakB7om5FTUi6ANii3g9nqCAygKELq65bKCM0bCLSi/L4b0Mtw0oNCjIJAPTu3YKiAj+I8gysZfpO9X44QwWRAQxdpJE+XoxPP4Uy+N5CiTuvoNbfu5V4PvAqgOUXnI9akafdOd4hszVZRBURGcDQRi9924ElYcS6DJXnmu7W/xoV7ygG6SzjGX6CpIm13e/NUCvxiBogMoChjUKpwCF6USBQj/t9A6oSXKwaYJmAvfjgIlCV4M/gZ/0nULpwRA0QGUBEMS2/jFHcj4gepK//C1nxi4ExAOibgHQt8J96P4ihiMgAIoqRAsxb8DxK4jFcDhxMcUwknPWTKchJtSCiRogMYGijWOK32ft5fHEPUNeeqRSXGxDO+iuKPHdElREZQEQxMAbwDMoJ6HDrXwX+BBxRxBhm/YfIAAYMIgOIKAY2ey8F7iSzR+APge0onMYbdvWNIn9ExADAGHxHnlxIofJdJvp3J7Y3ARuh6j6FUIytICIiokYolgF01ftCI6qDqAJEFINyy4FHDHBEBhBRCFa0M2IQIjKAiGIQDXaDFJEBREQMYcTmoEMbxbQGK2aMfOtSObZlOy6d+Ex+z7VPRJmIDKAySGX5TH7PRRTZ9st2fFNifS7prRRX22hk4Cs2JTjftedbZ7+LJdrw2HSWz+T33mBZmfhtS5rMLkcRDH4GkHL32IRecqtAm4voID+xJsfORpy5xkyOlxw3neczGUATvtS5CCR5fHI/y8zLl3+f7xrzfc91L7nWFfOMcj3rpuCzGf3PTVn2TT6PlcGywi32O3xegxqDiQE0AZ2oWm0zvvddOz7n3QipEMEXmkWTM1S2JRvRJffPtq0U2Eue7/qSCEuBtSGCSRJFciZNXnOjIMkojEk0oXffGEYH/p2xZxQyh+V4JhE+k4bHYIrMakYBK1bpJpw1S7nfUtJji5nh0nmOrwTy6eC5pBIjhjZ81d+QOJKzbFLyyDZz2vpGZBT2rMLn0OKWVjyzsP6G9hxWZFka6hkMJgYQUTlkYxjNZBJHc7CEUkjIJMLZs9HF6/A5hNJD+CyMWdq9L0Pq1TIK92Cs201FRPQH2ZhES2LJJl6HYnVy9mxEhM8gXKwXwrsMwICqyAAiaoFQvA5FazPMmo0mnD2X01f3blTmMGARGUDEQEA4c7YGi3lwrJy4SQ4hczC1IqIMRAYQMdARuveSkkNolDOGsIwoNRSNyAAiGhWmVoQqhbk1zShplvplZEoNkTE4RAYQMRhh6kTIGEJjpDGG5XjmMCQZQ2QAEUMJoRvPpAVTJ8zOYEzBGEMjeyYKIjKAiIhMO0Mbih41A2SoRiSlhYZHZAAREdlhoeQmJbTjpQXIlBTM8NhwTCEygIiI4mGGx9DgaEZH80RY5N9yGkB1iAwgIqL/SOZSpPH2g4iIiIiBif8H5u2VK10nS6UAAAAASUVORK5CYII=', 'iVBORw0KGgoAAAANSUhEUgAAAQAAAAEACAYAAABccqhmAABK1UlEQVR42u2dd5xcVfn/37N90xshJKGF0AOhCYiAICiIiPQiRQUVUESxAYKICuoXFBBsWBClKUVBAUGadAggoJTQpIYAgZCQnuzu8/vjc87v3LmZ2ZnZnbKzcz6v133dmTv3nlvmPs95+pMxMyIGPFqAVmBJrS8kYnChqdYXENEr2oBPAk8AX631xUQMPrTU+gIi8mII8Cfg4+777bW+oIjBh8gABiYmAzcBGwMzgReAp2t9URGDD1EFGHjIANcj4t8G6ASuABbX+sIiBh8iAxh4OACYDnwa6AHagXuAFbW+sIjBh8gABhbGAn8Evg/8ARkAHwReB6K7JqLsiAxgYOHXaMb/LTAcOBS4jDj7R1QIkQEMHOwF7AucDrwC7O+231HrC4sYvMjEQKABgQnAbOBS4AigGbgLeAD4OrIFDGQ0oZiF5XVwrREJRAlgYOAc4N/AUUjXnwpsClzNwCeoMcBJwLvAPrW+mIjSEOMAao/3AYcA70czaCuwPfAmigAciMggJvVl4Itu24vA47W+sIjSEFWA2uNuYBKwDpLI2pHf/2XgKwwsCaAF2B04A7kqPT4PXAR01/oCI0pDlABqi23QbP8hJPp3AKOA7YDzGViuv+2Qa3JqYtsSYEtilGLdItoAaoufAvchS38zEq23AxYhm8BAwAjgV8C9QBcKSwa4DliNSPx1jcgAaoetkQTwBfe9E1gGHAj8FXiP2ksAuyBbxNEoG3EeUlVORQa/+TW+voh+IjKA2uFElPDzOFLFmgji/zU1vrZxyA5xK/AvZKg8DtgWOBI4k9ozp4gyINoAaoNxaAbdzX1vR8k+O6FZ9XFqR2AfAW5GxsdDUGLS/cAUYD/gL7V6aBHlR5QAaoMPAW+hYJ8mxIi7kPh/I7IBVJsBtCDR/mZE5Gu59ZXANJSXEIl/kCFKALXBgUjMX4YKfywHhgE7AochptBVxesZhwh9Z+AEZPRbjgKRPoqiEa+o9UOLKD8iA6g+hgFbIUIHBf7MR0bBZhT8k6ni9WyCMg6bEQO6B0kfZyI15QzgJ7V+aBGVQVQBqo8tgbnAQ0j398EzOyDin0/1xP+PAP9x552KgpIMZSF+C2UinlbrBxZROUQGUH3sD9yAxP92twbNvrcjAqxG9N8BSN+/FNgVeNVtX8dte4GQmxAxSBEZQHUxFPn+ryY8+xXA2igdeCYS/yvNAI5HOv85iMjfS/x2rVt/mMCcIgYpog2gupiOgmmeRGG/vtDHGW79VhWu4UTgRyjP4Gdkx+8fgSz+x6PknohBjpgMVF14ffp7wEhgIZIElrvtI1F8faUqAB2AZv5jkaU/iclIDXgRWJeY2NMQiCpA9dAEbA7cgsR8Q0S2mvt9DrCAyuncOyDiP4mVib8NRSWCgpMi8TcIIgOoHiagOn9PI+Ofn+U3dOv7qRzxr48MjD8Czsrx+89QGfJDgedq/aAiqodGsgFkUuv0tvRCjs/51r3tB5pRN0cRfhlgFWRga0IWeIBZqLpOK8EImOta0597Q487111ohj8fGJ84fgXySnwOWf5vQkFBlmPpybM910KOzxEDEPXCAJrIJrSmxLop9b05tT+sTKTk+G55PtPLPukXPPn7UGApIrJuNMM+4/ZpdusWYE+3/03uezeBAeQav1hiMkJxkWdRn4HlqWc4EqkDb6Nsv+T4+Z55PgaaXOdiBD2JpTuxrTux3VLr3v6LiDJgoDIAX2SymWyCTr+EaQLpQQRXaLZKH5uLgIthCPngZ/Eu5GLrQbr+XcgL0I30/VZgA3fM9e778j6cLx/ORWrHTij4yMNnH57tvn8c2SBKQT4pKc00cjHoltR2/1sSacnDM4pusplGckn/xxEFMBAZQIYwE3aROzBmoP/BLciab0gSWISafjxHtog/2a3/47aVMwT4YOTjn0Y28YOe7fbu98tQ9eFSUU7xPslEmnIszYl1G9mTQvL4fEwjF6PIJ2n0577qjgENRAZgBMKvmweZQguSRJahijpjEeG/7tbeyr6xWyer/5TjnldF8fuHo5iDNEYQ+g18pdYPi+z/upQgqFwqSpJZJJlIK0HKyGfv8deS7xrT15uUSLrQ/72COnpvByIDgIFVCLMvaCLouQsRoS9FYn87IdNvc7d+pMznPwV5FS7N8/uJbr0P0v/rFUnGUYrrsjeDbdrOkeuc6fPX7WQ1UBlAPcO/QJ6JDUfW/XloduhI/LaJWz9fxvOvh8T/XfL8vj5wMnILXlfrh1UjRO+EQ4wDqBx6UImvc1GCzYIc+3gVYJZb9/eFbHbnuxL4b57f/+4+H1OG80XUOaIEUBl4g9SayA+/NQoA6kz8BrCRW79Bacy4xY2TDhn+OkosOizPcUegMN9vAK/V+iFF1B5RAig/kvrgZOCfKANwltvehoi3M3HMQkrzALSz8n83DRH2EahNVxodqHnHXOAXyCgW0eCIDKAy8ME+o5ExbhLy7y8l+MCHJvZdQvEMoIncRtJTkEvv4TzHHeHWn0IFSL11PKKBEVWAyqAHMYB2FGDzqvsOwRg4yn1/3a1LYQBdifF2dGN9ECX85MJQ4EJ3HTe4bVbCOSMGKSIDqAy6EPE3I4KfiURwkBQA8sVD6Z11vIsRVF7sTkTYtxC69qRxnFsfQbYFPDlWRAMiioCVQRch4Gc58BSq/ptEu1vPLGHcJoKNYTgifpCh8Vd5jpmAsgAfQk0+PLqJE0DDIzKAyqCL7Oi0J8jvcltYwrhe/+9Bef3ejvAs+XX/8936iNT2buL/3/CIL0Bl4OPQvbtuITCxiOMK6eReZN8AWfw90f+O3FWEpqEqQL8gt6QRbQANjsgAKodlBAbwNnIJ5kqlXZH6ng9e/Af4Lgr08aXE/kzu//KXif0jIlZCZACVwzIkqg9BWYA3kq1ze4KfldjWW2ReM1ItNkCdhX4AbIZ0/zdZ2TU4HWX8/YjcxUaTDCWiQREZQOXgaxOMQOnA15EtpnsG8EqR4/kIwu8C/0PZfEMIbr00zkmt02im/pOuIvqJaAWuLJaRHfGXC74Qh3fL5YI3/o1Gs/8hBC9Crhp+E1ED0gvJX+gjX0BRRAMhSgCVxULUCzDXc/YpwcX8B17839F9vxG18oLcBO7LjP2qlzEjA4iIEkCFsQAxgFzitg/A8QwgHzEm89MPBf6Byoxtj5KI5uY45nS3fpKIiF4QGUBl8TYq++3jAZJGt47Uvr6yTBqeeXQCewCfddvvQgFGaeyF6g9eQOEGI9EI2OCIDKCyeAN4H6E8VZLAxxQ5hu8ctCnS+30pr3/l2LeNUOTj3ALjxhiAiGgDqDDmo5BgnwGYhE/mWaWX4335cFD1oBnI5ZcPB7n1bRTX2y8ygQZHZACVxWKkr+fyBHgjYG8MoCmx3waonXc+dAB/dJ9PKnBdySq65cIQ4PuEOocRdYDIACoLQ1b6Eaxs5PMtuXMV5uhElYSbE9tGALf2cq6j3fpR8ucF5Lq+cmFj4FQat85gXSIygMpgCJrZ24DZKHMvnX/v6wCsmdi2HvAHFLf/ArLin4CSfnrIHzQ0BDjPff5MEdeXrKHfX2SQp2MP9311YIuKPNWIsmMwMQBvaKslWpFxbyoy/m2HDHi5rsu774a79ZeQjt+KevXtimr7/wT4MaojMD/PeT/m1g8Djxdxnf56+ssAmlBw0peR69E3Ht223A82ojIYLF6AZtT0ch4qr1UImwDfBq5BiTT9RRsi5HZUAfh8pLtvhWL9TyU7eQdC3b4PAn9zx+2D3HvtiOAfRsU7r0OlxRbnOb9P9jk1x2/DUF7AdihC8E9u3P5KAE1IejkX+ARiVKcA3yRUO4oY6DCzwbCMMLPVzGysmY02s2Fm1mpmmRz7TjCz/5nZ3SZ8qo/nbHHnnWBmq7tzr2FmF5nZZ8xspJl9zALeb2YdqTH+7n673MyGm1mzG7M5td9XzWy+ma2S5348OhPbVzWz821l/D7xzPr6vEeZ2dGJMfd329vc9+MHwDsRlyKWwSABtCCx+c3Edz8jg2bNZYTZ7leodPb7Ufnsi1Gp7O9QuDxWEzLQDXPnWIESfZYgI91xwLVoRs+gRJ1tgAeRtLEDMgq+h6z2GVSp9wturGHuetPXcS6SCL6HSn8vSvz2Rbe+yl1HC3AkygMAOBPYDUkjoDJiF7rzLyL0K1iO7AwzURfjl91vLe7e2oA1gP0I7cSuQjYKn9E4yq1frtB/HVFmZMzqPhhsKCLMXI032pCBrAnF5Y9H9fMeRjo6yHh1A+rOm6+kNm6M1dznhYhQVyD1owMxk+WIoaQf6hHIuHcNIthlSM8fhlxnPe7zUkIL7xZCPQHcPlegTMCvuW2dBLVgS1QZ6DqUCPR9d84ZhKCjM1ANwiHIat8KjEPdgiYT1Jje8CJiWpe7a0ni66jj8IaUVuosokYYDBJAG9kzYhLL3dLu9tvbbb8gsc+NSP/+K/AYCqXNZUjzRD0vcT7fhHIymv1+Sm69+o8od/8E4B7EhDpRrn4XIv5l7lrbCEToO9j6ppdnI1fgjSjYZze33yJEcA8j4tsazeKz3NjPohbgb7lxVnX7vkGQNkYgRrYQGIn0+1Xd2LPc9llIgsmXt3CCWxeb4hxRY9Q7A/B197oK7LfMLaPd93cIMfaGZrJtkLX9MTQ7X0T2i25IymhFxDsVWbtXQyrFLwkVf3PhZCQlnOs+n4NE9naCirIGIsROd545yI3o6wY+gJjMVcjVdrbbfiKa7TdETOEhpHYMQ67EXdB/vSdwPEH6eRupTu8hteAaRPCGWpaXgj2QkfF88hsrIwYaam2E6OfSbGZjLLexL9dyijNS7eKMbmPMbEjC6PadhGHrOTM72MzWNLO1zWwrZ9yakTKqvWBmt1kwwGVMBsghJmPkUJPBEDPb0sxuNbMNzazJHbOVmZ1sZi9bfjxsZltYMMDNNLPHEr+/5NZfdvv80H3vNrMdzOxPiX3vcPvtm9p+Sj/+h5FujGUmg2it34u4FLnU/AL6ubRYaQzgNPei7uq+t5qs4WPdegcrjJlm9jUz29Rk1T/URMTrmtmvzOw+E0M438x2N7OJ7hpHuuttcufeyMyeLOJ8SRzljj0ox29nu98+k9j2gFu/Z2afN3kGMHkOfpTY7ziTBb8v/0Grmd3jxvmAienV+r2IS2QAKy1NZnZI4oVP/9bhXt7xZraPmf3czP5rZvNM7rq93W8TE8Qy0iQVjDezLsuPH5oYxDh3zR9N/X6niUDXN7kxvQuz08w2MLOrEvvu4e7ZzOwdE6OZ77ZtkuPcR1u2+3GKBYnh6yYJpa/PP2NyYZqJKa1iQdqJSx0sNb+Afi5N7sVvKrBfxiTmb+Ze1pv68cJPThDU+qY4gv0SBHenmV1mkhTS2NwkFXg84sYrdN5mMzsvcdxwMzs98f0wEzP6fmLbMW6/5LXv7H7rNrPpZXj+P3DjHevOP3IAvBNxaSAGgIkBFJp1PAMYniCQYtWG9DiTLOj7G5vZNW68/5pm54kmlWKkSR/+mAVRPIk/F3HdyaXdzH7hjj3SzNZxn39jEu3bTHr8CyZJIHlsh8nOYO5apvbzmbeb2YVuvDPd+KtaYUYclwG2DIY4AJ9oU6jDjk+AeQRZ0FdHYbalYhKK41+BwolPQ/71XyMvQRdyrfkH6zv5bIDCgT1WQVb4Uu/1GXfuKcgL8aQ752Ky+/55jEfhzjuhkOH/Q7ET79C3UOB1UDGSySjs9zwUSzAXeTMi6gi1Tp4pB5Yg/3Vzgf38y+6bZezfh3Mls/k2RMR/MfBD5NufhxjREuQSXIqI1RCz8fX5j0MEW6obdgFyH66BgnseRglCSwkuzSRRr4ayDndCzMbnGQxxx49CLsdCzw7kQj0LeB4R/47IbTrG3XMk/jrEYGAAXYjghhfYrwm9rL6oxrnkr9jbGzIoWMf32vsOvfu9DRHneLcA3OfO20rpuMut1yM0HvkuCtpJY3UUePRXRKS3oUjHwwgtxkeiBqKrIskg3b1oDRRVOBe1I/sNmvHvdfezjNxRmBF1gMHAAEAEuKjAPh1INH+XkD33TUREuUpjjUEMIglfSWckCun9B8VFvbWSnff/KiGKsFTMdusNCPkD3yLE+nu0uPN8BDgKVerZyf12Jqow/A6KBpyFJImRKFNyN6TWvILi+k9Fks46wOeRpLMKIv58KcoRdYB6jwT08M04eytz1YokhQzS17+DdPiHUfJOEqNRZZ01UNjw9cC/EfPwDKAzx3H50EZoDvqku462Pt6rP85HNY5y663I7hLkmdUoAoO8E6UF3wf8HEUGvowY0XooQtC3MV9GSJe+k0DoLUgCWEIk/rrHYGEAEDrreF04CT/ben18NsqRfxwlz+xJNvEsAz6NxPwvueVt4FJEEL6k9/NFXlsr2eHKyxEDKcS0csE3BPHSg2cs6dqC3cjO0YHCc/057kfSy8+Bj6aOuRL4CwolfoWVQ6w7EONZRChpFlHHGCwqAARd2xN7UqxvRy9z0kr+H+AD7vv1iLinoRl2MSq//RnECABuQbrylShhCPJnDqbRSVBR1kxcW/KaisVkt56fWqclig1Q3sD/IRH/Q4nzXuYWj9Pd89geVRdan+y+BS1IJRrtzheJf5BgMDEACKqAISbgGUG+WfY+pPO+jnTi/6LMuZuQ+Hs36sX3OOrH92tk+f+kO35SEdc0FRHgie77MMQQJgO/RTp6KfCz9qNunZYAPJF7F+czKMHpNuQC/YDb56uETMAVKFtxf2QX+Lk77veoNNlYxKzeIib6DC7UOhChwkuTW9pMYbitpoCg5sRvPsBnNzN7NxGoc5ELuDnBzP7itv3LBeDs4b7/oYhruNhWxlam2H2P7Yq8n47EMb6izznu+ywLAU9+/+Pcb5PM7H1mdq/7/paZfc7Mtk+MNyZx3CgzO9DMrjWzRWZ2o4Xgob7mDMRlAC41v4AqLsMshMZmLJsBJGPoLzAR6OqWHan3CTO71BT9NyWx/wa9nLPJsuGTf86y7LBds5XLheVajnL7zrBA6E+5be+amNgHE/sPcb/9OvF9bzP7t9v+uilRyMzsVHe940zJQkPcMZNMTGyBmZ1hZteb2YmWzTDiUqdLzS+gikvGNLMNSW0fbb3jaVNi0FamENiNTIk717nfX3QEkyu0OM0Afpr4PD312/oFrn+VxL53mxjaxMS2+y2E526dOM4zjU3d/h0m4t3WzG5PHP+6+32ErRzSmzGzHc3sGbfvcjN73pRWXev/NS79WAabDaBXbQcZr9pQ0Q3vATk2sc9iVG3nYkKDiw1Qzb4vI+/APFQ8w5cHWwvpzD6IJml87EH1+XDHJr0GnyY7GvGNXq59PHB14vsM5Ek43n2fi6z2LyE9/0HgAPfbn9z6C4SApMnuPo5x938nio1odc9meOo+DAUgbY7iA1qRK/R6VO1oQ2KbsfpErTlQDZaMSQoY5Wa7D5py4zc22Qj8fpua0mbvM9UPmJj47bu2Mh4yZQWOs5WlgVUt6ONJ7G/KBpyQ51qbTNWElyaOmeGu2ashPlX4/0wFTdZIXJ+XBP7q7mUNky4/3VTkxKce49bD3bVONRVC8cVM0vezs5ktdud4wpSWfJMpzbl9APzHcSlyGQzJQP2B9xS0oFmvC1nBP4DcgD9BAUNNaBb08e4j0QyaD/NQSbFX3FgHpH4/Fc2kIJ/7LcjCPh95DOaiun4noWAkkETyQ5TIdAWqJ3g08ljsjiSUKe5630NejN1Q0M6XUNDTODRTr0pIUvL31oO8AV3u82h3v+8gb0E6vmIikhymuut5E5VS63Hn/ifyPrxK4UStiBqhURlAM6HuXg966ZcjAlgbudjOQG6wE5AL7zhCqW1QjMBFiEB+j9xwnyri3Icjwvk6QYTPh9nIl38pijnY2l33j4GNEKMZ5a7/cKRSHOLuYyRyBf4V1RI8BzG54UgNWExoouJrK/pKxM3u2SxDjGkpuUumD0Xh0DugVmb7oXDjk8nOTfBRiL5W4X+RylOolmNEhTGYIgFLuecR6KV+j5Vf7AuQHeAt9FLPdse8kNrPc845KB7gRJQsszYqMHoAIrThaLb8DUqq8T0Bz0JxBuugqMRWRByvIOJ8DhFwNwpAOhbF/PsS37e57w8ivf/9bt8V7vf5KGbgbkJOw1A0sy9BDGUxuSMnkwyh0x3XjQg52WNhESo4ehbqFfAYshP8FNkZdkVMcSdUNHSP1HlOR30aemt5HlFBNKIEMARFBi4gu+qvz9l/mpDe+mVESN9Borzv87cpIRBnB9Qa6yE0Gy5w449EM/xnEPFe7/ZPpuz6vIL1EAGPQQynGc3shkJ3d0XEnsSv0Sx6GppJW1DSz0Wp/S5y19DtzjWckCa8lBAM1pVYvMjv0eSe21D33fdFSL48X0DGUFBOQbJDcQuSkKa453gw2W3Ef4hUmhhhWG3U2ghRg8UbAUeaDIF+GW7yz5upss4ot/8ZZvZLZxz7uZnNCfY4+5rbZ2NTGbCdnHHtF2b2pjO8Te/D9bU4Y9qGpkpDSTxgckNeYdmBS2Yqapoeb5L77Sk3dsYUzLS6ZQdKDTMZBVcx1ThcxX1PGgJ9ncJVTa3Yhlm2gfALiWsp5CJcxVY2pm4/AN6PhlpqfgE1XnwxUM8E9jEFyiT3+a2plPdsC9Vvzcz+Y9kW72NsZRxnChQaYqWXy9o7Mc59JkL+m/s+0eRt+GPqfOPzjLWqqUyZJ+JV3DLK8j+XdhOBj3HHjzcxzTb3+xB3TRMtO7Yi2TNwpyLuc4KFmAoz1Tes9XvRMEsjqgAevjJOD9KJfaZgGpeh2P9jkUqwARKdJ5CdDtuCrODTke6/JrIHDEP++TeQ3n0z8p3ns4w3I1vBye77MUjcNzfeCygZaTYSs+8AdgZuR6pCKxLZJyH9e093j4+iVGRDqsB7br0AZTo+i+wZ3ci4+B7ZakAbsgf4rkW+2UoHUiuWu/tbjrINf+b2+wTFpU379mmgvIzLy/pvR+REozKAdkSY7xGMZvnwPuQ+uwAZ7GYhff3VAuOPQYxiCNJ/x6EmpOsgY9kjKDAoef5WxBwOTmx7EBnKrkSM6mkUqLQdavf1C6R/f9Nd2zbu+t5H/3EvakV2k7veFchu0YoIvwMxlC5C+7VFiBEchRgXyB35zyLOd4C7T9y9XV/EMRH9QKMygBaCZdz7wD18HT8Ixq8bUA08CLNnIQxDs3m6aEYGZdeNQ7P4/MT2K4CD0IzcgYyIrYi4l6O4hAMIPQFPQHEBhxMkgheQ9f9FRExPujE2QczHR/q96+57BGJQWyCmlWxImsaJyKjoi5l6ZuDrCmYQI8ggaeII5P0AMaYZiec6kiBNLEaSiJEtCWyLGGBEhdCoDACCqytZO6DVLe8iQvClv3wJsc3R7O3hreJpi3jyHMU+4E+hmf11RKinIpF+W3eeI9y1bJw4pgMR5GYoBuAZ8jfu9PAdgZe4z55o3yG4BL0EsyGqEZD2QBwHXIJUgBWEgCLPWH2X4TlIOvFBT6cjNWp0jut6A0k/N6GaBL4D8lgUGBVRATQyA0jDu+SWEWLmv4Gi6EDuvntSx6yLiHQUEn/vQe7AUt1Zkwj5+1PRLD4BqQj7EsTnkSi34BxESNcghvQRgluyENoQAb7lPo9CUs5rSJT3TNAIxN2OGNGFhIpELyIx/WVCF2YI7dKHu+td4o7bPce1LHXn6q024jX0rYJzRBGIDCAgg17aTjSbfQvNdBD82uMQUQxBIusiNOutgaSDzdwYLyH9+WkKV8xtRUxjOjL4JaMNf4eI6VB3TeuiNuAg0f0sNFMfVMJ9trlj3iS0Hm9h5epEXs/3XZRXIAPh3qgsmsceKNiomxBZiDtuKJIIupEovyaqrXg6UmdORgTejoyrOxCiCZNIxxVElAmRAWTDF/vckmCAOgX4ASKUSYjQ9yDMoo+hl/tZRCTD3T6bIoK6D3iC/MbGs1FY8Eso1HcuITpxV6THr++23YVUgOOQUc4HCd1Wwj2mGUBv8CXQvVTQgySkkUgF+LDb7zQU/ddDaC8OYgIj3PYOQsbj/6HQ4CtQ8NQ3yG7SMgJFFnrV616kikSUGZEBBAxBL/kWyKUGErPPT+3Xgoh/CjKsbYNm5mVodrsXMQVfvrsTzYy5Yul3Qm48jxeRUfAu4CokGVyPiH0B0qVfRBWAZyPinOQ+F/tHlsIAILgVzd2LL7vWjIyC3j5wJdL3lxFCjP3xw919TSPYUL6OZv9fIOK+BPVqSKZM74K8EP5Z3VnifxpRAI3MADqRK+0oJH6+gl4+b3x6C81sLYho5iPifpZswhmC/PMfRLPxFKQPv0wg5Fy5/sMJtoJfopn9MMSA9kR6/VyUE5DMJtwS6dNnkjv0txC8ge8NimcaPjnI2wPM3WMLsgP4mgNzkAfiGbKZXrsbYzEhZgFCNeZtULj1R1HcxckEN+uRSBU6iOAijCgTGpEBNKGX8NbU9seRHuzTYOcT4t/bUfx8M0rdPZaVk4NARL0ekgx8Ce0ViEjTluzvoRTd/dCsficS9b3kMBIRyJGooi+oiOh5SKXoQhmBz5V4/31hABDUAW/t7yG0N3s/2bPzxUh1SkomvjJzN9l5A2sj9SeDGPLVyAD6ZSQdGKGPYsweLDdqHYpY5WVNU+ksj2fM7CumuPWtzGwLU1z/em6Z4sJgR5ti3w8wszfcsV/o5Ty+bfkwUyx9Z+r3TjfG/e57xlRQ5Gs5xlo/cb0bm9kS9/nb1rfiG+3uXvrSHRlTXsBQU1hwe+L6p5jZDYlrfd2yuxBnTGHE/rx+30dT1zLEzH7mfnvW/Q+1fm8G7VLzC6jS0mpKoPFYYiJmH8s+xQLRb2pmm7v1pqZkno1MST6rmir4/MSN85k+Xs++7vhtEts+bWJIzal9PaGcZarLZ2b2mLv2vpy7vwzAE3OHqaJSsopSh6kwaRKrJ373iUeYchM8PtHLMzIz+6aV1ko9LkUujaACbIv0TJ9Hfw4y7K1AdoAeFJe/lOAWa08c34pE+TXcfjOR/ns26pO3IcE1Vwwybv/ZZLu7VnPbd0BNOkAqwN/d59VRTP3myF7wPMH3Xgr6qgLkQgtBtF+W2Dad4Labg0R7b9zztoRuZMP4rds+hGw3Isiecj+KyXgIeV9Kbake0RtqzYEqvGyXmEWeNrOPmWby1Uwz/9heZpZRbjZ7IDWjTXPHr2Uqqf1oide0YWKc9G/XmlKJMUkaHgdbyATc2iSCN5d4Xr+0Wf8lgLQ00OmuKdlnYYfE9T9qUq+aLagCuON8bcHj8ozfaUq19thsALxXg2YZ7FWBfQvvM4B90MyzMzJC/R3V2RuV47hTUTjwTchC7XEnstz7IJnhyLVVynP8rFsfg6z+ayeO9/36xqMYfpBRbH1kbf8ZcglCbrdiMfDdkMv13xshm3IIkgAMBQd92u2zGQp1fh8h98I3az3U7XMBoTFpEktQroPPjnyUkAsR0V/UmgNVePGVeM81VdLNhWNSxwxN/Ha5yTj49cQstbopl/5it+1zJVzP8MTYJ5vZbSZj2T0mPfdDJqnibbfPM2a2Z+KYMW6M/ujDTSYJoBIdfppNhk9fM6DZPXuPU00SGCZbhJcGFrnfjygw/n6JsT48AN6vul8Guw1gLeRiA8XU/8V9fhjNoNugKLpdU8d1ESoG96Ac/o8g/fw15PO/2O03HNkPcqEV1cbbA+n7O6PkFpDu+zCaETdAs+MGKNw4ef3XIZ36eOQW6yA0Gu0rVkEzayWq9Ta5a+x2SxuKC5iMYiNuRNWOFyJpYTmSFH6PEpLGFRh/NySZgaSvJ4noMwY7AwBV0P0aIrhHUNDNCmS884apDoIRC0IdvYnIWLfE7TMGBer4GIKt3JhNyHc9CcW7b4rE3g0JyTOlYj+UXOQLZo5w68X0Xfz3GIXUgGK7G5eKjHteGfdcNyMYBe9C0Y+nI+bgKxj7a1mPwrENh6PMQV/nsL8MsWExGG0AHSgBxXfh/Yfb/lkUcPIgeikXpY5JwucB+FbcB6CqQC2E6jbfQsQ/Fb2MDyAJ4zT0Et+N9PxtCN2BfBedGWjGOxzZJ+7OcR/XEIj/e4jwfUJOf+Gz/ioFI0hFHShE+mb3fT5ilB8jRBPOI8zk7y9i/EtQQlIzCimO6CtqrYOUaRli6t5zsZm9ZirI6Ztemqmen8cxJj//9MS2ianx1nTbdzP5ttcy6efvuO3/taCHH25mnzXp1WNN1u6jzOx3Fhp39obXzOyfie93mBqUzknt93t3jnI8r3Z3z+XyBORbfAHWVlPMg8fuZvYPU3FS/xx/7H47p8ixxyfGGzoA3sG6XGp+Af1cOk0E/ayp5fUbpui6hxIvx9Nmtq6Zfc/yYwuT0coTRIuJ2H/gxk5irmUT4lCTy+vPVl4sdOu7E9u6TBWLx/bzubWYGEBfXYmlLE3uf2ozNVI1MzvNzI43BTf5aMJd3G8rrHjGdLk75uNVuI9BudT8AvqxjDZ1t33TzH5jwZJ8u2m29DPKxiYi3cQUuec73Ho8YOqZ5yvfjnNjX+BeRh96O8/MvmGa0dpN/fEuSY21xI2/OLHt0yaf/1amsN6hJuK71uTrv8vtt9TMzjeVEk/jbVMV4iT6YwVvctfQ2o8xSllaTUwnGd3XYSoL7suHdyZ+26TIcX1k5HUD4H2sy6VejYCrIGvyYqTXH4F08EPcd5Bl+dsoc873vGtDlvWFyLC3BYrmOw/p/b5dWBOhWs4CQpXcLmQXuBX55pNYiKLe3kWtr36O9NwHkNW6DaUNb46iCrdH+vye7vipKAOuC9XROwBlyH0QVdbNhU+inPpSkUGRh++QbfysFLxnoI1g7JuOPCh7IbvJMnffn0WNQr5VxLhDCLacXJGEEQVQj0bAUYigZhGI/8eIoF4iZK1tggixB4WPvoaI7TbkituHUF33EBRosyp6UVvQCzkLEUkzIphJyKjnif/XKDjoZJSZtyFK1/00Cl0dSqgItBwZuv6M0oo/SiD+jd252lDa65FujF8h9+UIt69Po/W4HLkn+wKjev+/rw0wn2AM/Ly752HI2wIykkKoxFQIiwlFQ9et0r0MKtQjA/geIqrbEfH/DlWU8dbxTjTj+xLV3t+9O6pa8z9E9EcTilNsjwjzBjem98mvidx7Lag+wCzEQG5wx30euQKPRDNZ2kK/iFA41CNDqDkAmvmfQUS+JmJKEGLse9z93oAKZKxDqJoLIqgDE2MXAx+N11zk/uVAj3uOV7nv+xEqCK3ttj3l1sPJXTg0F/7q1tsUuX9EAvXGAKagWfhMRMzzUaXcJHy1mvWQ6L4czar/QIEoN6MklL1QEZCnUX26ycg1dyAqSnEH8l3PRJV6/+e2XY4I0WMoElk3QRVtxid+824uj5GonsDHCc1FXkAqzSdQglEbmvn/Ru4yYv9D0sF6hEajf0a1+krR53w/wWrBBwX5GXsCYqh3uufSiqQtj1WKHNfHF2xbxXsZNKg3BvAJpFN7/XBHVtZhlxHqzq9AXXb+lPhtGqpl9zgK2DkD2QK63L6bIiKelhjzt4iYdyLU3J+FIvw6EeP4Cgpg+R0KfEljbXfMjohxTUFSxaYoXuAgVPjjIlRqq1Bwy3NIevDNN/7KyhGNvcFnPlYLnuHMTmwbjxjsRDTrQ2BqnTnGGIEY9OVIIjqIwDQ2q+K9DB7U2gpZ4nKZhbj86wvsm7bQm8kL4GPgVzf52iea2Ym2ck7AXmb2qpnNNMUAYME9Nd3MLrTc7qo9TG7IA0xFQ3Y15bt73GiK58fMPmpmN5tclY+6cfvimks25dyryGPGWv7egOVYhpo8MMmeiMNN1n+PbU0egq+5fbHQ7/CQ1HjTrDBq/X7W3VJPEkAGWfA/4L6fXWB/XyvvXOQNuBJZmH0E3FQ0A7+J9NIPE/TOjNv3G6grz2XIyOdF7NXRzJVL5L7RHXsYsg1cCFzrfjsVif8LkNRxBrIhGIoKfJy+Rfr9EtkjQLkD3yPMqPng8xwqhePdM02ew5ce9/UT1kRS2mxk2wDZQyA7S3MyMugC/AtJXruj+oxJtBNREuqJARginL3d9ycK7P8vJGJ+CxH6H5EI6ptOrouMTt1Ir34RifcgfX4sEjP/hsT6qwiJPCPIXRPQ40kU874lEvW7UYjrme7zeGTI2wIxoAOLuJ9Cz+Y3yAvxHGJ476G6fPl06WbKE1acCx9nZWMl7nwZxOhAtRW3QfUSvRXf2z2S9f8OcetLUELVP5AtZyOyaxGOJ6Ik1BMDgOwZt1D3HUMv1vrIzbY68stvjvz+6xAq74Bi771bbncU1+9deN9FLkbftKMTMZVc2AJV2/mx+34Smo0fcN/HIoYyDeUA7EH/iD+Jmch78W33/Qx3nT8j26ru6wGUWwIYixjtxe4Zp5ONutx5fRLWaEJ3pe2QkdATfvLaPubWv0+N140kJ49iDYcRDvXGAJJE15vFux2V/lqCXH37ITH5S4ggv+w+z0gc82/0Au6IZparEr+tQNmB2yBRu4dsizVInL0aJQiNRWrDJNQEwweo+ESgPdHsuBfyTJTTGNeDvBLbEbIWv4iY4S4Ey3+6KWp/MRUxtLWRmpaLqfnYAy89NQGXoszApwkl2vy+Hmsl/oc0XiU0RplGREmoNwaQzP3ujWiSVWeS+56GCBP0snWhFN9R7lnchroA/Qe5CJsQMxmKJI7jUE7+Tm7MzRBxPYIkhP2Qm2sasgF4i7avn/8kUgl+AHwOSRilNBAtFt2olt6HERP6kdt+KyKiHyLvQzn+/ynIE/EcEsd3pfcaiZZ4Lp5gF6JArVEEyS4pzvsMzHXyjHkskjpmEFES6i0UeH/CzOxrxfeGThRK61OCj0GuuA8gW8IkArPw7auGIPvB79DsPA+5FIejl/1nec71ApIs/LmaCUavZN/7U5FUYJR/Fu4Nq6JSaKeltl+N9OlnkD1iHmJMPYQ6/p4RjnbLRES8O7jn6IObzieI+bnuK+P+k40JxOprAhxGsMk8huwvXiXzz+9JZJ+pq5d2IKPeGMCqhC47O1Fcq6gmNFN/FumLM5FOfzea/ddBksIKVI1mbaQGbINe1hZyB8w8gfIHbneffbfdfZDV+nI0qw1B6sjRKHf9AgJx1KLRRSsyTh7p7nM9epemvPrimeRSlPPwPKE/4QwU21AI7YQei94OMAbZCvZFsRaPIAnhRcRwQYz5Xbf+EaE+YEQ/UW8MABRHvx1y8x1V4rETkfh7BHI9PYletKfQzHc/wQ3VgaSMCejlXoEYwXwUg74MxbGvil7orVAgz5rI+HYFYig/RQErByFR1hN9LbvcDEXi9ixEkMOQZ8Pf7ygkwYxGRDsPSUMvIlvCgj5evy/66SMgQfaSucgDMxHZRryun3RVboDsBKD/75IaPr9Bg3pkAB9ApbJAYnmpde0y6EU7AunioJl6CZrFH0Yv+EvIlTcPqQCrooSgHVE23xvIPdWBCOMeFOb7AJolpyDD4yjk5nscvcxG7VtcDXX35HXxStghcsG3Xt+IoAJ4Brsd6o78o8S1tKae1QeRegZiCM8Q0S/UIwMAWX4n0/d0WI9WNGNv5MZbG+miExL7GBJXpyBRfwJiBksJpcT+iWbTIYh5TEDE9S8UGOSbjni9utbwDKCUrsLlgGcA70fMEvTc25E7cBck3i8iNBRN2xJOQlLci+6YSsUyNASqmQxSTnwNJcCcT/8YwAoUBOT10Sa37V40Q41HEoevE7Ammnn+h/TV4Uia2BaJ0U3IMDkDqSgPEuoLdBNq8tea63rDXvpaqnFthmwloGc9y33uRIxptHuGk8htm/gxcuGujVyzvyWiz6hXBuD92+NQKu89/RjLCN1uN0Gz+z/RyzePkKLqLdtfQTP7o267rz/gX+ouwozviawrMcZAmLF8RF7aWl8NxpR0zyYLeHQjr8LWwH3I8j+MlY2LXcg78G8U/XglhYPCIvKg3uIAPOYSqsee0c+xvE7eg4x4T6CZqcc9Hz8zDXHLOILRbDTS8X3u/lJkHEwSkk9PrkTkXV/hmVA1J4CMW7oJEXtvJn5vQc/0aYKxMF+/hUcJ+RWfruI9DDrUKwMAGdveRoahkWUaczpyQ+2J3FPdhBLiS9x330h0gVsWuX3y+b19qywfEzAQ4Jtz1kIC7CG495KBXa1I2nqNEATUW7kyH+58DtVNax5UqGcGAKF6TjlCQIcjl9QspFuuRjbRDkOxAb4Hnifq5ehFXUaQHCCI2CvcMlCI36PSvQHywZCaBUH/Bz0jHxk5Akl5veEJ9OybCQwlokTUOwO43623KMNYbWhWnIiCg15x2w0Z+VqQ6LqM4pJOjGyGMNDgVZNqoYlgF/GSR3KGn4PiKzpRAte/ixjTGwC3q+J9DCrUOwN41a03KMNYXkc/jBAOC5qR9kESQjfS+QdD2qm3cVQL3sOQ9u17dCMJzOv/hdqDQQi7jt2C+4h69QJ4zHPrtcowVjcy8E1CPupOxAQ6EMGvg8JRpyDjnw8frmdUU3f2RsAm8jOA9Qk1F4op8e0Dgbav4n0MKtS7BLDYrSf0axRhEdL730VBJr6a73SkDmzizvcK8kCU45y1RC1sEj5BKlfKr0808pb/YpirzwtZk/qfzGqCemcA3p3V0a9RBG/Im4G8C75N9TZI1ByJioq8gDISh9X65usQzchwlyyt1okkg9WRh8WrXguKGG9BYqxYDKQPqHeu6YnwzX6NEvAQSo1tRmJ/G7JYP+nOtQsqBHIeAyOgp57gbSxGMD42oySqNiRVGUGyKuQF8LgFNUdZm+yKwxFFoN4lAF9H7ul+jRJwKkoGehMxgNWQLroApQ83o1z20Qxc6/5AhXeJQojbeAQ91ztRDMBbyAUIKrzyAlK9eoPPKhxHRMmodwbwVbe+tkzjzUJqwBxkA1gH6Zm+3/1fUNegQi9lRG50IXHfP7+XE9sXoFk/aZicgqoznUB+g6U3KFbTpTloUM8M4H2ERhh3lXns+cgoOJVssfIBVNBjTK1vvg7hsyHbUfYlZJf13gMR8WT3fQqq4ASK9vtmrW9gMKJeGcAqhHzyQyl/h9tu5GJci2z7gqHKwH+p9QOoU/SQXZ3YSwDNKMlqEUGtexs9683c9x8RqgOnx4Rok+kT6pEBtBKqwF5D/9KBe8MsVPgjbY024svWF3hCnZjY5suG+8Cq/yEjoM/BABVS8ZLe9QQJwcPr/vNqfYP1iHpkACciHfJNVOOvUv7sl5HPP6aa9h8ZAgPwrdWfJOjvo9z6v6ha8Qyyg4VuQ6XD/T5JFcw3BX2t1jdZj6g3BrAhauAJyh0vJlqsr1iAOvlE11L/kax+vINb/zPx+zDkfr0TzejP5hjjTGTsHYVsPm3Ije1LhUcG0AfUEwNoIdSHP57iYsX7A0M6aXT3lQdeUtvHrW9M/LYRcge+jKL6nmPld7ML1Va8G7liTyKEDT+HAowiSkQ9BQL9AFnln0fFNiPqC4YSqnwq8GOJ30YjF+Bw5CV4Cr2b6ZyBFagPwTuotLs3Il5X65urV9SLBHAU6tQLqtozEAprDgZUOx9gqlsvJbupy1SU2NOW+D3fuzkX1QSEUA/i5irfx6BBPTCAsYS87y0IKcAR9Ycd3frS1PahiCH4YJ9C72W66/CLtb6xekU9MADf5/4kQiHOiP6jFtWJD3XrZOPVDCGZyxLberu2BWR3hSp3HEjDoB5sAC+j+PDF/R0oIgu5au5XEkNR9CYo38JjJPp/3yT0SyxGxbsP1YOE0pvDRDjUgwRgiOPH4JvywufmVwsbu/VMsjP9OpFxz5f/noeYfSHpxM/69xGDgPqMemAAEZVBLit7JbGHWz+Covk6E9fh4wTGumuaS2HpxKuDJ1TxHgYd6kEFiCg/mqh+kxKf2HMrsDOy7cwhtFlbjoKAlqDoy0IM4HrERJYS0WdEBtCY8JJftRjAagT//6Volh+G8gI+hyI8t0T1GN8jtFHrDb5VeUQ/EBlAY6LaDGB/t/4xQe1YiEJ+X0AGwCeAg1Ggl2+tFlFhRBtAY8Lr3dUgsgxwrvt8YY7f10aMYBlK/X2cgdVFaVAjMoDGRAua/atBZJshj8NdhC7MSYxFQUBtiBk8Rf2XW68bRAbQmGimeuL/p936Wzl+60T5/6+gIi9D3efIAKqEyAAaE9VwAWYQo/ksSv19KMc+490+81ESUBOyDUQGUCVEBtCYqHQQkO8AtANq9XUCudWNicjnvwhlBLYQC7BUFZEBNCYqnQfQjNx83wV+Q+4CH6Cejs8gl950FNE3p9YPp5EQGUBjopIMIIN0+/ehrkoXEtqpp7E+igwENQZ5mcpWeYpIIcYBNCYqOfu3IIv+Qajqz3xgGnLzLSK4+FqR4W+2+7wrsdpy1REZQEQ5kUHv1FQkARwJvIT0/BUEQ5+hXoDjkO4/GZVgj+neVUZkABHlRDMK6T0d+COK7gMR/SKyS6yvBvwdlQL3YcKx2EuVEW0AjQkjf6utvmI0cCwq2jkK+F3iXMmOwB6daAJaDYUIPwe8XusH02iIDKAx0U35eum1AHuhLr3no4KdH0dEvwJZ+JNtvD3WQpWApgPrAVcCnyI0B42oAiIDqB4ySAduofyzb6noQoa3/mINZLi7EHVofhs16ngbEb+RP+dgXeTy+zDKEPwlMgruUuNn01CIDKB6yKDKxleizja1fPbdZTj/J1Dn3jZgO9TM8wwU71+orFcHoQT4NBQpuAwZDHcjVAeOqDAiA6gOmoAvAiejxhhHIwKolSTQ089z74m69JyBKv1sjsJ6vd5fKMpwhHsm01Hq79PuemYihjCqRs+l4RC9ANXBIUg/3hUR/pXAv9CLP4/apL72lQG0u3v5NjLeZYCvAj+luOKcragQaDOyHVyCgn+akBFwnPv9rRo8k4ZDlAAqj01QA4vPoiaX1yGD2bkoFXYs1ZcEvBegL+fdBM32F6MJZDtkC7i8yOOHIhVgM2QIvASJ/EtQcZAm5BmIqAIiA6gsWlBTk4vJdosdgdxgZyCJYAzls8oXgx76/t+PR8Y7H7L7ZaQOzC3y+GFI398ZuIzQB3CxG7PdLRFVQGQAlcVeqPHlt1Pb30G68zqo4enmiBFU6//oJmTslYp1UMZext3bh4FfFHlsM1IBRrnvv3bbjGCY7CC2fqsaIgOoLI5FEsAbqe0ZVAdvZ+AmFDN/HvKHe8JsonKqgS8GUur/34wYwAtujJ8Af0LGu2LQgqSPPZC+/wSa7XsQE2hCklHsAVElRAZQOayC4uH/nNq+A3AaevEXItfgB1D8/L+RMW0K0pVHIJG5g/LGD3ijY18YgFcfPoJ6NX63hOO90Xlv4H4k9rcQCoB4xhclgCohMoDKYQtE4P9NbDsKWf8XkW0xfwjYCfnA10PhtN9EBrdJiJmMQwyhHEzAB+eUMlaz238qUmG+DZzFytJNb2glRP/NJDCirsTv7cSKQFVDdANWDjsgEXeR+/4xpA7ch4yCbShc1qMLEf7uaFY9DQXbvIsSZt5y472FmMoSd/wiqoNmt6zlrmEc8PsSx2ghJP68ltjuGUErYjJRBagSIgOoHNYhZMONRJVxzgT2Ay5AZbLmkPtl/zHqoNuBCGYzt+xJMKD1oCabB1Od7rheBelEGX/LUEHPuRQvsmcIsf7PE+wdze4ZjXH3tbzI8SL6icgAKocmAmGegHzbHWhGPxi4A1nBc2EBgXmADIWdiDhWc59bgcOR96AaDCCDZv2JhDLfN7prfQzN6G8gyWS427eN8I55A+IO7rvvTeCrE7URoiOr2bW4oREZQGXRhQpffAfVvvNRdCejhJli0Y2IvB1FDi5wyzuo7NYNFb4Pbysai8p7gQKbliID5laIMWyImNxCd20rCLaDVpTvfy/wIWQD8Ea/FYRKQl3UPlmqYRAZQPnho+M+jmbxL6HZ/kP9HHcFYgQ+XqAFeQg2QBGGy6nszOklDlAI8yvu81/dUsxzGQuc4p7FQoKrc7n77D0e1QyKamhEL0D50ISMdg+jGf8tpNPuj3T+csDrxxk0U85BzKYNEU+l/s8xyJ35Fff9lj6MkXHX6SUIH4zkZ/sh7h4gTkxVQ2QA5cP6KJjnOjT7X4CSgFrQDN0bMmjmy/V/bInEfI9mpA4sRbPwvsAn3fGlMoFC+2bQrH2Nu79T3fa7+vB8PLH7jr5JBtCKJJv7kZqwWR/Gj+gDIqctH45BlvvvuO8XIimgndDsogXYGNkF7iDbhdcOHIqMaTcntp+OIu8eRATudWoI8fi/BNZEDMjcuL2pAz70tjdRuw15IP6ADHp7u+1n0PdMvSakFvnKwJ4BDXX39CqSoLYFLur/XxJRCJEBlAejkaj/qcS2hajSjX/RpyF7wDAkJSQNXYbKZw9FFv9DUXZdC7ApQcfudvt0IW/AODRr3oF6781F2XVG4dTcLnL//z4cd3VEhMtQDIOPAJyN4hL6ggyK/vOGPl9FeLi73h4kXXwRqQSLK/JvRfx/RAZQHqyBmEC6A46hhJlPuvU+SC34U55xznfHXOb2PwsRyXz3+1L3fTQiju2RQe4Ut+0sJD5/D0kSi8lfayCXBOCJcUs089+Hohc73b5jkbjeV8L0RN+B/P4LEUNrRd4NgOtRHMSmwANl/ZciVkK0AZQH09HLnAyLbUVpv18DZiDCugeVwu4NFyDX2kFI7F+doCp4/zqIKB9BBJNBs+YxiNnMBL6OXHP5mHxSBMd9Ho+kmOtQjMIhyN3YjtSNvZD7cgF9Q9LHv7a7h2FuPH+Pz6OciMOI72fFER9weTAd1cfzEWyroxl0A+BERLTrIeIqJnT3Pjfmde77ZEQsYxCjGYFE5G1RNZ6j0Yx6IQrVvQ7ZDl5DRsLhrMwIkpJBE2rNdRVSUw5E4chdhBDgduB44AcE9aGV0t4hQ6oQbsxV3RjvpK7nPHcNsTBIhREZQHkwniD+Z1BG30ZIFB+PZvO9yK87j0apwd8EfobE7smEKjsdiAG8jSIJ5yMR2ZAB8HDgajTjv4wMdlu4a/qzG3N1JG57sd8nBI1Ghr2b0cy7NdmBRX7/qe7ebkLMxnstig3a8Sm/k9z3A1FYs28ZlsS1SN3ZixgTUFFEBlAeNBMy2NZFuvnBaJb8OUoCejx1TAci0q+j5KBjUWz9fKQ6PJA4ZjEy8C1PnG97ZEu4DzgOEeIliNBBbbY2RvaBI5BovS+adb0vfj0UzvsRVNjjS2g29vC++27EGJ5FhLkESSLLKD5xp9s9o+FIDRqHDKfL3bNIYjEqMnIcsUBoRREZQHlgBN12c0QoXg83gijvsQ16wQ9DhHQyCq39PzQT34vsCa8gteESRCQ+U24aIvR/Iav8W0h6GIvE+NUR8+kCzkbEOwO167oF2Qp2R4TYiQp7pPvyZZB+3uLOubf73k3fknX8M2px57wIzfBbI5UmraL8EdkJtiUaqyuGyADKgxWEWXVLNHtPRlb/r7EywZyIXuqvAr9Cs+qZiNC/6MY7ARkD/0YQ3b0bcE808y9zy+uI6RwOPOV+9/r1ClRvYDs00y8mVPIZjWwGB7ByRx5/zuEotmEHZJe4Hc3cEyidMDOEsmAzEBP8LmJuY8l+H1939/55xDAiKoDIWcuDp5F43YEI6jJEXJ3k1/tfTnw+CfgckgJuRiG+Tcjw5hNkQEQ3GYngf0scb8iS/hSK1vsCKjByDWIAnrBuccsqiEGMQJJKuqCnn6XXRQzKi/kfQlWOzkAGyXeQBPIKCuJ51X2ejQyQ88lOFV6ImOEyd+zfkVFxTxQzMdpdizcInu+udw1UPDSmCZcZkQGUBzPQTO/165nALCQyH4KIKInnkKrgcT9iAL91369GhrgnETNoQ6G4hyJR/Do3RhrdaOb8OZIyelAQ0VKCNb/bjTkXWdnfyzHOOGTD+DKapR8HrkCejjuQkXMSsiGshUqYrQPsiJjLSDfOe+48S915X0LE/Iz73acxn+bufbQ7dl7iub6OGM8rRAZQdkQG0H9k0Avdioxui5BOvhC54i4AbkVGOI8rkSg9Gc2Uv0dSxE+QqL6/W9KYhQqK/IPeQ31no2Ca8xBRXU7w3Tcljk33BmhCtoFvI+njs4j4p5Ptw1+GJJtc0k0LYoITEXOYgBiYrye4VeKcy5A0Mx7ZRe52x/ntXchAeghiQMuITKCsyJjVoinNoILXax9Cs3YHMsj1IDH6KjSr7Up24Y77UZLQqamxhiGX24dQo8yN3b6Xuv2XUDzWQwR0I7IvvI0IqBuJ2RPRDL0EMaMzkOrwa9TH4E1EwNMQ01qbEJXYV/wBMYgDkKRxF5Ju/uK2DXPLm+4a10D5A3uhwKe+BiFF5EA0AvYfvhHmfchQNoswUy5FKbQbI7HcW9UBfoiMgBNTYy1AFvmfoPLZayJx/HpKI36QYfBTyMX3fcQQfFgviCG1oOzFf7nP+7hzv0mQENrJ9nT0FW1kv3NdyEZxGUql3sLdY0viGl9BzUOPRYwjvrNlRHyY5cMtKPLvpcQ2Q6L/9kg//ieqmtOJVIAZSEyv5P/QgewAw5AkcCoitHWQlPELxIzOQiXKnyRbUvEJO+Uo1e3Lf3kVoAvp+O8ig+XZ7lm8nTrf+ciDMQl5JSLKhGgDKA8yyHq/J7mbZDyF/NnnoPj+SwiBLg8i494lFbq2oYjox7rv33CLxxwkXj+LxPt0YE8zIsZyVRtaTnZh0+eR+nEOypXYiZULjjyAvAZbI8mkv2pIhEOUAMoDQ7PmQ+TXUecCn0Ev+CT0Ut+FxNpDKnhtD6D+Av/O8/tnUFHPd1mZ+A1NEkspH/6HpA8ItQ5HIVXoWhQ8lcZy5PY8hGy3ZkQ/ESWA8qGYGdKQ2P9xgpW8jVBfr1KYjSSQnZAaAppJv4oMjPkI3NsAfBmy/qIJFTcZ6+67B0kXO6JuySchj0O6FoA/t+8jmPRkRPQDkQHUBoaMhbOqeM4OJOr/AenY51B4Zk+6Ccsx6xoy8nnPiS9k2oLcjbOReD+MbAawF4qQPJDyGCMjHCIDaBz0ICObb+SxFM3EvfmB/Uw7GRFkOVSBdwkFQeYgdciXOPc9EH2zkG7kCbkWBTY9SKgcFFEGRAbQOFhE6W3EMkjnXhfp7v3t2WcoSGo5Cv55D7kmh6N4gx53zrmI+H3Pg1OQ5LKQ8tojGh6RAUT0BkNE34Ni/6citaW3eIQ2JFms6hbv++9EBPyaG3Moii+4BFn3h6IMyHnu98nIgPk3RPxLqF4fxIZBZAARvcGL2s+jmfqryIK/FNkR5iCiHoZCjichi34rmuXnoFl+IUoUehSpEguREfR5RPQ9bpnjzjccuVXno2Kni8idsxDRT0QGENEbvMV9LiLAbyPiXMst45HFfh6y7l+NAnvedNvSwUNtiFG8gsKKb0YSxbtIwsCN/ztUUWlXxDhi+G+FEBlARDFYQuhH8BLZ0Y59wSJCD8E5aKZfH/UE+C3KCfgiKowSdf4KIjKAiN7gw3Z9o8+JlNbUtNC4IFXheRSnsAly9X0VRUpGVBiRAUQUgu801IWI9D99GMPnACS/J/EEIQLwVBQUFFEFxJDKiGKwFOnpB/RjjCTRL0aFQ0A2gY+7z6eg0mgRVUJkAI2N9MycC76c90z6XowjGVFoyGC4nvv+M6T/g0qcR1QRkQE0NnzF397gGcAiVA+wL2giRBX6QJ+xyLA4F0X5dSHff0QVERlA48LH4xfK8/cMwJDYPrqP52oiGP8WoVDgblR27A/IE7BZrR9KoyEygMaFJ8piJADIbnzSFyQZwCxUDmwYoVX5/1C2YkQVERlA48Lr5YUSa5KFQEHJOaXCyE7lnYXCgCcgxpJBUYK71PqhNBoiA4goBD9rL3XLvijUt9Qxku/a2yiycBpiAM2o4Oea9E3FiOgjIgOIKIRuxAAeQ4Q7ARXtKAVJBtCNIgsfRyK/ZwC+D2JfDY0RfUBkABGF4Il3NqHs2f59GMe7Ab3N4XakTjS78X3fhINrfcONhMgAIgqhB70nL6PEn5tQ6fC2EsdJMoBm4E5kUJzozjEf1Qo4vNY33EiIDCCiEDwDmI+I+BGUsbdpieN4W0KXW89E0YXvJxgYb0KxCeNqfdONgsgAIgrBE65f3kKFOvbtw1i+vbkhI+AdSJpYgQjflwOfVuubbhREBtC48ME9har9Wo7PV6MeCMW+P8kxfPEPUDWgvVCX4iYkXYD6I0ZUAZEBNC58dd1CGaGWWHpQHv/tqLNwqUFBXgIAvXu3oKjAj6A8A98yfbdaP5xGQWQAjQvf07AYn34GZfDNQ4k7b6Buxh8r8XwQVACfX/BL1D/R3DneI7s1WUQFERlAY6OH0IQzHzyxLkfludZw269ExTuKgeUYz+NXSJrYyH3fBjUCjagCIgNobJTSG74HBQKNct//jqoEF6sG+EzAHkJwEahK8NGEWX8mSheOqAIiA4gopuWXZxQPIaIH6ev/QVb8YuAZAKycgPQX4LlaP4hGRGQAEcVIAd5b8ApK4vG4FPgkxTGR5KyfTkFOqwURVUJkAI2NYonfz96vEIp7gLr2TKa43IDkrN9V5LkjKozIACKKgWcAL6KcgA63/U3gVuCYIsbw1n+IDGDAIDKAiGLgZ++lwN1k9wg8D9iZwmm8ya6+UeQfIMiYxf+hgeG7A8/tZZ8MitTz3Xk6ye7R1wRsDjyDGn1QYKz4wg0gRAbQ2CiWAXSiIJ2IQYaoAkQUg76WA48Y4IgMIKIQfNHOiEGIyAAiikHUEwcpIgOIiGhgxOagjY1yWOUzBbZl8vyW6zhLrdOf8+0T0UdEBlAeZHKs05/zEUWu/XId35Tank96KyYs12MMMvAVmxLc27X3ts1/L5Zok8dajnX6c09i6U5994uR3eUogsHPADLuHpvQS+4r0OYjOuidWNNj5yLOfGOmx0uPa72s0wE0yZc6H4Gkj0/v5zPzesu/7+0ae/uc717ybSvmGeV71k2JdTP6n5ty7Jt+Ht2Jpcst/nvyeQ1qDCYG0IT81W3oRfC979oJOe+ekAoRfKFZND1D5VpyEV16/1y/lQL/kvd2fWkkS4G1IYJJE0V6Jk1fc70gzSg8k2hC775nGB2Ed8Y/oyRzWEFgEslnUvcYTIFAzahsta90k5w1///9FvNMitinlBnOejm+HOhNB88nlXhiaCNU/U0SR3qWTUseuWZOv70eGYV/Vsnn0OKWVgKz8P0N/XPoyrHU1TMYTAwgonzIxTCaySaO5sSSlEKSTCI5e9a7eJ18DknpIfksPLP0974cqVfLKdyDsTY3FRlARD+Ri0m0pJZc4nVSrE7PnvWI5DNILr4XwhIGYEBVZAAR1UBSvE6K1t4w6200ydlzBSvr3vFlLTMiA4gYCEjOnK2JxXtwfDlxLzkkmYNXKyL6gMgAIgY6ku69tOSQNMp5hrCcKDUUjcgAIuoVXq1IqhTeremNkt5Sv5xsqSEyBofIACIGI7w6kWQMSWOkZwwrCMyhIRlDZAARjYSkG89LC16d8HYGzxQ8Y6hnz0RBRAYQEZFtZ2hD0aPeAJlUI9LSQt0jMoCIiNzwoeReSmgnSAuQLSl4w2PdMYXIACIiioc3PCYNjt7o6D0RPvJvBXWgOkQGEBHRf6RzKYxgPxjQiAwgIqKB8f8AddsDfud26TUAAAAASUVORK5CYII=']))
def appicon(dark):
 return icon.read_bytes() if icon.exists() else DRAGON[bool(dark)]
def chooseicon():
 sel=pick('icon')
 if not sel:return
 png=sp.check_output([engine.FF,'-nostdin','-v','error','-i',str(sel[0]),'-frames:v','1','-vf','scale=256:256:force_original_aspect_ratio=decrease,format=rgba,pad=256:256:(ow-iw)/2:(oh-ih)/2:color=black@0','-c:v','png','-f','image2pipe','-'],timeout=20)
 if not png.startswith(b'\x89PNG'):raise ValueError('Escolha outra imagem.')
 up.atomic(icon,png)
 up.atomic(icon.with_suffix('.ico'),struct.pack('<HHHBBBBHHII',0,1,1,0,0,0,0,1,32,len(png),22)+png)
 state.update(msg='Ícone salvo. Reabra a janela para aplicar.')
def shortcut():
 shortcut_icon=task_icon()
 cmd="""$ErrorActionPreference='Stop'
 $shell=New-Object -ComObject WScript.Shell
 $file=Join-Path ([Environment]::GetFolderPath('Desktop')) 'DesenhoFanart.lnk'
 if(Test-Path -LiteralPath $file){throw 'Atalho existente'}
 $s=$shell.CreateShortcut($file)
 $s.TargetPath=$env:FANSTART
 $s.WorkingDirectory=Split-Path -LiteralPath $env:FANSTART
 $s.IconLocation=$env:FANICO+',0'
 $s.Save()"""
 ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
 sp.run([str(ps),'-NoProfile','-NonInteractive','-Command',cmd],check=True,creationflags=sp.CREATE_NO_WINDOW,env=dict(os.environ,FANSTART=str(up.BASE.parent/'Abrir.bat'),FANICO=str(shortcut_icon)))
 state.update(msg='Atalho DesenhoFanart criado na Área de Trabalho.')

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
 if op=='exit':threading.Thread(target=server.shutdown).start();return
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
     if op in ('new','rename','deleteproject','finish','duplicate','locate','frame','prefs','add','remove','up','down','mute','audio','folder','run','exit'):saveproject()
   except Exception as e:state.update(msg=str(e))
   res=dict(state,current=current,rev=revision,projects=[dict(id=i,name=p['name'],finished=p['finished'],count=len(p.get('clips',[]))) for i,p in projects.items()],remembered=vault.exists(),icon=icon.stat().st_mtime_ns if icon.exists() else 0,connected=cloud is not None,library=library,dark=up.cfg.get("dark",False),window=up.cfg.get("window",False),meta=[dict(meta.get(f,{}),rect=cuts.get(f),badge=badge(f),missing=not source(f)) for f in files],updates=up.status(),files=[f.name for f in files],audio=audio.name if audio else '',folder=str(target() if files else folder or 'Pasta do primeiro vídeo'),ready=bool(result))
   self.reply(json.dumps(res).encode(),'application/json')
if __name__=='__main__':
 boot()
 if vault.exists():
  try:act('connect',dict(json.loads(protect(vault.read_bytes(),True)),automatic=True))
  except Exception:state.update(msg='Não foi possível recuperar a chave. Reconecte o Blomp.')
 server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
 host='127.0.0.1:'+str(server.server_port);url='http://'+host+'/'+token
 print('Mantenha esta janela aberta. Se o navegador nao abrir, copie este endereco:',url,flush=True)
 if up.cfg['auto'] and up.cfg['repo']:up.task(up.remote)
 launch();server.serve_forever()
