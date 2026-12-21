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
   if any(o['key']==k for o in library):return self.receive(k,size)
   record=up.STORE/('envio-'+hashlib.sha256((self.bucket+k).encode()).hexdigest()+'.json')
   if size<=128*1024**2 and not record.exists():
    engine.check();fp.seek(0)
    state.update(msg='Enviando arquivo inteiro · '+f.name,progress=10)
    self.offset=0;self.tick=meter('Envio direto · '+f.name,size)
    self.api('PUT',k,body=fp)
    return self.receive(k,size)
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
  self.receive(k,size)
def cloudwork(op,d,dest):
 global cloud,library
 try:
  if op=='connect':
   candidate=Blomp(d);items=candidate.listing();cloud=candidate;library=items
   msg='Blomp conectado nesta sessão.'
  elif op=='sendcloud':
   project=d['project'].strip()
   if not re.fullmatch(r'[\w -]{1,60}',project):raise CloudError('Use letras, números, espaços ou hífens no projeto.')
   library=cloud.listing()
   for f in files:cloud.upload(f,project)
   msg='Envio e leitura integral verificados por SHA-256. Originais preservados.'
  elif op in ('retrieve','erase'):
   obj=next(x for x in library if x['key']==d['key'])
   k=obj['key'];name=k.split('/')[-1]
   if op=='erase':
    if d.get('confirm')!='EXCLUIR':raise CloudError('Exclusão cancelada.')
    cloud.api('DELETE',k);msg='Gravação removida do Blomp.'
   else:
    if not re.fullmatch(r'[\w .()-]+\.(mp4|mov|mkv|m4v|avi|webm)',name,re.I):name='video.mp4'
    if shutil.disk_usage(dest).free<obj['size']:raise CloudError('Espaço insuficiente.')
    f=Path(tempfile.mkdtemp(prefix='Blomp_',dir=dest))/('video_'+name)
    try:
     with f.open('xb') as out:cloud.receive(k,obj['size'],out)
    except Exception:f.unlink(missing_ok=True);raise
    inspect(f);files.append(f);msg='Cópia verificada e adicionada à edição. Arquivo salvo em '+str(f)
  else:msg='Biblioteca atualizada.'
  if op!='connect':library=cloud.listing()
  state.update(msg=msg,progress=100)
 except engine.Cancelled:state.update(progress=0,msg='Operação cancelada. Mantenha os originais.')
 except CloudError as exc:state.update(progress=0,msg=str(exc)+' Mantenha os originais.')
 except Exception:state.update(msg='Não foi possível concluir. Confira a conexão e os arquivos. Mantenha os originais.')
 finally:state.update(busy=False)

def act(op,d):
 global audio,folder,result,cloud,library
 if op=='cancel':engine.stop.set();return
 if state['busy']:return
 if op in ('undo','channel','check','zip','prepare'):manage(op,d);return
 if op=='disconnect':cloud=None;library=[];state.update(msg='Blomp desconectado.');return
 if op in ('connect','refresh','sendcloud','retrieve','erase'):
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
    d=json.loads(self.rfile.read(min(8192,int(self.headers['Content-Length']))))
    if d['op']!='state':act(d['op'],d)
   except Exception as e:state.update(msg=str(e))
   res=dict(state,connected=cloud is not None,library=library,dark=up.cfg.get("dark",False),window=up.cfg.get("window",False),meta=[dict(meta[f],rect=cuts.get(f)) for f in files],updates=up.status(),files=[f.name for f in files],audio=audio.name if audio else '',folder=str(folder or (files[0].parent if files else 'Pasta do primeiro vídeo')),ready=bool(result))
   self.reply(json.dumps(res).encode(),'application/json')
if __name__=='__main__':
 server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
 host='127.0.0.1:'+str(server.server_port);url='http://'+host+'/'+token
 print('Mantenha esta janela aberta. Se o navegador nao abrir, copie este endereco:',url,flush=True)
 if up.cfg['auto'] and up.cfg['repo']:up.task(up.remote)
 launch();server.serve_forever()
