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
def chooseicon():
 sel=pick('icon')
 if not sel:return
 png=sp.check_output([engine.FF,'-nostdin','-v','error','-i',str(sel[0]),'-frames:v','1','-vf','scale=256:256:force_original_aspect_ratio=decrease,format=rgba,pad=256:256:(ow-iw)/2:(oh-ih)/2:color=black@0','-c:v','png','-f','image2pipe','-'],timeout=20)
 if not png.startswith(b'\x89PNG'):raise ValueError('Escolha outra imagem.')
 up.atomic(icon,png)
 up.atomic(icon.with_suffix('.ico'),struct.pack('<HHHBBBBHHII',0,1,1,0,0,0,0,1,32,len(png),22)+png)
 state.update(msg='Ícone salvo. Reabra a janela para aplicar.')
def shortcut():
 if not icon.exists():raise ValueError('Escolha uma imagem primeiro.')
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
 sp.run([str(ps),'-NoProfile','-NonInteractive','-Command',cmd],check=True,creationflags=sp.CREATE_NO_WINDOW,env=dict(os.environ,FANSTART=str(up.BASE.parent/'Abrir.bat'),FANICO=str(icon.with_suffix('.ico'))))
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
  if self.path.split('?')[0]=='/'+token+'/icon' and icon.exists():return self.reply(icon.read_bytes(),'image/png')
  if self.path=='/'+token+'/video':return media(self)
  if self.path.startswith('/'+token+'/img/') and self.path.split('/')[-1] in images:return self.reply(images[self.path.split('/')[-1]],'image/jpeg')
  if self.path!='/'+token or self.headers.get('Host')!=host:return self.send_error(404)
  self.reply((engine.ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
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
