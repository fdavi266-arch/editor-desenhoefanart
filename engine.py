from pathlib import Path
import numpy as np, subprocess as sp, os, threading, tempfile, shutil, re, time
ROOT=Path(__file__).resolve().parent
FF=str(next((Path(__import__('updates').__file__).resolve().parent/'imageio_ffmpeg/binaries').glob('*.exe'))) if os.name=='nt' else 'ffmpeg'
stop=threading.Event()
worker=threading.local()
class Cancelled(Exception): pass
def check():
 if getattr(worker,'idle',False):
  if not worker.allowed():raise Cancelled()
 elif stop.is_set():raise Cancelled()
def free_mb():
 if os.name!='nt':return None
 try:
  import ctypes
  # MEMORYSTATUSEX starts with two DWORDs followed by seven 64-bit fields.
  status=(ctypes.c_ulonglong*8)()
  status[0]=64
  if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):return status[2]//1024**2
 except Exception:pass
 return 768

def economical():
 mb=free_mb()
 return mb is not None and mb<1536

def decode_threads():
 if getattr(worker,'idle',False):return 1
 cores=os.cpu_count() or 4
 mb=free_mb()
 limit=6 if mb is None or mb>=1536 else 4 if mb>=1024 else 3 if mb>=512 else 2
 return min(limit,max(1,cores//2))

def launch(args,**kw):
 return sp.Popen([FF,'-hide_banner','-nostdin',*map(str,args)],creationflags=getattr(sp,'CREATE_NO_WINDOW',0)|(getattr(sp,'BELOW_NORMAL_PRIORITY_CLASS',0) if economical() or getattr(worker,"idle",False) else 0),**kw)
def framing(fit):
 if isinstance(fit,tuple) and fit[0]=='auto600':
  return framing('center')+f'crop=trunc(iw*{fit[2]}/2000)*2:ih:trunc(iw*{fit[1]}/2000)*2:0,'
 if isinstance(fit,list):
  x,y,w,h=fit
  return f'crop=trunc(iw*{w}/2000)*2:trunc(ih*{h}/2000)*2:trunc(iw*{x}/2000)*2:trunc(ih*{y}/2000)*2,'
 return 'crop=min(iw\\,ih):ih,' if fit=='center' else ''
def paper_score(frames):
 # Compare two stable observations on either side of the middle sample.
 a,b,c,d=frames[0],frames[2],frames[6],frames[8]
 delta=np.abs((a+b-c-d)*.5)
 noise=np.maximum(np.abs(a-b),np.abs(c-d))
 change=np.maximum(delta-2*noise-7,0)
 # A broad obstruction should not outweigh a few new pencil lines.
 return min(1.,float(np.minimum(change,32).sum())/950) if (delta>18).mean()<.14 else 0.

def gesture(ring,ink,strength):
 # Return-to-background after a hand or pencil passes over the page.
 # Compare 1.5 s on each side, using the existing nine-sample window.
 before,now,after=ring[1],ring[4],ring[7]
 fleeting=(np.minimum(before,after)-now>17)&(np.abs(before-after)<10)
 area=np.count_nonzero(fleeting)
 if area<22:return 1.,False
 # Long thin objects laid across the sheet, including diagonal pencils.
 rows,cols=np.nonzero(fleeting)
 width=int(cols.max()-cols.min()+1)
 height=int(rows.max()-rows.min()+1)
 thin=False
 if 28<=area<=500 and max(width,height)>=34:
  # A rotated line also has low variance perpendicular to its main axis.
  x=cols-cols.mean();y=rows-rows.mean()
  xx=x@x;yy=y@y;xy=x@y
  thin=(xx*yy-xy*xy)<6*area*(xx+yy) and max(xx,yy)>65*area
 limit={'balanced':600,'strong':410,'focus':270}[strength]
 reject=ink<.045 and (area>=limit or thin)
 # Prefer visible new strokes even when the hand briefly covers the sheet.
 penalty=min(.97,area/float(limit))
 return 1.-penalty*(1.-min(.9,ink*3)),reject

def obstruction(raw):
 # White drawing paper on a warm desk. Ignore normal hand-sized areas.
 u,v=np.frombuffer(raw,np.uint8,offset=10240).reshape(2,40,64)
 warm=(u<119)&(v>129)
 return warm[:14].mean()>.62 or warm.mean()>.54

def gaps600(levels):
 # Require stable ink on BOTH sides. Do not remove the initial sheet or an intentional ending.
 a=np.asarray(levels)
 mask=np.zeros(len(a),bool)
 for i in np.flatnonzero((a[1:]<.25*a[:-1])&(a[:-1]>.016))+1:
  if i<4:continue
  base=min(a[i-4:i])
  if base<.012:continue
  j=i
  while j<len(a) and j-i<6 and a[j]<base*.25:j+=1
  if j>i and j+3<=len(a) and min(a[j:j+3])>base*.70:mask[i:j]=True
 return mask

def analyze(file,progress,fit,strength='off',digital=False):
 excluded=[];levels=[]
 clean=strength in ('balanced','strong','focus')
 blocked=[]
 fmt='yuv420p' if clean else 'gray'
 size=15360 if clean else 10240
 with tempfile.TemporaryFile() as err:
  p=launch(['-v','error','-threads',decode_threads(),*getattr(worker,'hardware',[]),'-filter_threads',2,'-i',file,'-map','0:v:0','-an','-vf','setpts=PTS-STARTPTS,fps=2,'+getattr(worker,'download','')+framing(fit)+'scale=128:80:flags=fast_bilinear,format='+fmt,'-threads:v',1,'-f','rawvideo','-'],stdout=sp.PIPE,stderr=err)
  scores=[];prev=None;ring=[];paper=[];transients=[]
  try:
   while True:
    check();b=p.stdout.read(size)
    if len(b)!=size:break
    a=np.frombuffer(b,np.uint8,count=10240).reshape(80,128)[4:76,16:112].astype('float32')
    if clean:
     blocked.append(obstruction(b))
     levels.append(float((np.abs(np.diff(a,axis=1))>12).mean()))
     a=(a-16)*(255/219)
    d=0 if prev is None else np.abs(a-prev).mean()
    if digital:
     # Avoid workspace controls, rotations and large jumps, retaining sustained close-ups.
     excluded.append(interface534(a) or (prev is not None and (np.abs(a-prev)>36).mean()>.20))
    if strength!='off':
     normalized=a-a.mean()
     if not ring:ring=[normalized]*4
     ring.append(normalized)
     if len(ring)==9:
      paper.append(paper_score(ring))
      if clean:transients.append(gesture(ring,paper[-1],strength))
      ring.pop(0)
    prev=a
    # Keep some time for faint, slow pencil work. Limit large page movements.
    scores.append((.14+min(1.2,max(0,(d-1)/8)))*(.24 if d>36 or (a<75).mean()>.45 else 1))
    if len(scores)%8==0:progress(len(scores)//2)
   if p.wait() or not scores:raise ValueError('Não consegui ler '+file.name+'. Verifique se o arquivo abre no computador.')
  finally:
   if p.poll() is None:p.kill();p.wait()
  if ring:
   while len(paper)<len(scores):
    ring.append(ring[-1])
    if len(ring)==9:
      paper.append(paper_score(ring))
      if clean:transients.append(gesture(ring,paper[-1],strength))
      ring.pop(0)
   blend={'soft':.50,'balanced':.84,'strong':.97,'focus':.96}[strength]
   scores=(1-blend)*np.asarray(scores)+blend*(.055+np.asarray(paper))
  smooth=np.convolve(np.pad(scores,3,mode='edge'),[.04,.1,.2,.32,.2,.1,.04],'valid')
  if clean:
   weights,gestures=zip(*transients)
   smooth*=np.asarray(weights)
   combined=np.logical_or(blocked,gestures)|gaps600(levels)
   if combined.mean()<=.35:blocked=combined
  # Never discard most of a clip if lighting/paper colour breaks the assumption.
  if clean and sum(blocked)<=len(blocked)*.35:
   smooth[blocked]=0
  if excluded and 0<sum(excluded)<len(excluded)*.4:
   smooth[excluded]=0
  return smooth
def scan_pauses(file,progress,fit):
 crop=framing(fit)
 vf='setpts=PTS-STARTPTS,fps=6,'+getattr(worker,'download','')+crop+'scale=144:144,format=gray'
 with tempfile.TemporaryFile() as err:
  p=launch(['-v','error','-threads',decode_threads(),*getattr(worker,'hardware',[]),'-filter_threads',2,'-i',file,'-map','0:v:0','-an','-vf',vf,'-threads:v',1,'-f','rawvideo','-'],stdout=sp.PIPE,stderr=err)
  prev=None; quiet=[]
  try:
   while True:
    check();b=p.stdout.read(144*144)
    if len(b)!=144*144:break
    a=np.frombuffer(b,np.uint8).astype('int16')
    if prev is not None:
     d=np.abs(a-prev)
     quiet.append(d.mean()<2 and (d>35).sum()<70)
    prev=a
    if len(quiet)%24==0:progress(len(quiet)//6)
   if p.wait() or prev is None:raise ValueError('Não consegui analisar '+file.name)
  finally:
   if p.poll() is None:p.kill();p.wait()
 return np.array(quiet,dtype=bool)
def pause_plan(scans,seconds,ending):
 sizes=[(len(q)+1)*5 for q in scans]
 tail=min(ending*30,sizes[-1]//2,seconds*10)
 active=[];count=0;removed=0
 for i,q in enumerate(scans):
  n=sizes[i]-(tail if i==len(scans)-1 else 0)
  keep=np.ones(n,dtype=bool)
  for start,end in np.flatnonzero(np.diff(np.r_[False,q,False])).reshape(-1,2):
   # Keep a margin at both sides of each still interval.
   end=min(end,n//5)
   if end-start<7:continue
   margin=min(8,(end-start)*5//6)
   lo=start*5+margin;hi=end*5-margin
   keep[lo:hi]=False;removed+=int(hi-lo);count+=1
  active.append(np.flatnonzero(keep))
 total=sum(map(len,active));limit=min(total,seconds*30-tail)
 if limit<len(active):raise ValueError('Aumente a duração para incluir todos os arquivos.')
 # Sample the joined timeline evenly, retaining at least one frame per clip.
 seq=[];pos=done=0
 for i,frames in enumerate(active):
  pos+=len(frames)
  left=len(active)-i-1
  take=min(len(frames),limit-done-left,max(1,round(pos*limit/total)-done,limit-done-(total-pos)))
  seq.append(frames[((np.arange(take)+.5)*len(frames)/take).astype(int)])
  done+=take
 if tail:seq[-1]=np.r_[seq[-1],np.arange(sizes[-1]-tail,sizes[-1])]
 return seq,count,removed

def plan(scores,seconds,ending,mode):
 # Count frames at a normalized 30 fps. Leave 0.5 s safety for duration rounding.
 sizes=np.array([len(s)*15 for s in scores])
 cap=min(30*seconds,max(1,int(sizes.sum())-15))
 tail=min(ending*30,max(0,int(sizes[-1])//2),cap//3)
 lengths=sizes.copy();lengths[-1]-=tail
 if cap-tail<len(scores):raise ValueError('Pouco tempo para tantas gravações.')
 masses=np.array([max(1,np.sum(s[:max(1,n//15)])) for s,n in zip(scores,lengths)])
 if mode=='uniform':masses=lengths.astype(float)
 else:masses=masses**.72
 quotas=np.ones(len(scores),int)
 for _ in range(cap-tail-len(scores)):
  quotas[np.argmax(np.where(quotas<lengths,masses/(quotas+.5),-1))]+=1
 result=[]
 for k,(s,n,q) in enumerate(zip(scores,lengths,quotas)):
  weights=np.repeat(s,15)[:n] if mode!='uniform' else np.ones(n)
  good=None
  if np.any(weights==0):
   good=np.flatnonzero(weights)
   if len(good)>=q:
    weights=weights[good]
    available=len(good)
   else:
    good=None
    weights=np.maximum(weights,.00001)
    available=n
  else:available=n
  acc=np.cumsum(weights,out=weights);ids=np.searchsorted(acc,(np.arange(q)+.5)*acc[-1]/q)
  ids=np.minimum(ids,np.arange(q)+available-q)
  ids=np.maximum.accumulate(ids-np.arange(q))+np.arange(q)
  if good is not None:ids=good[ids]
  if k==len(scores)-1 and tail:ids=np.r_[ids,np.arange(n,n+tail)]
  result.append(ids)
 return result
def expr(ids):
 if len(ids)==1:return 'eq(n,%d)'%ids[0]
 if ids[-1]-ids[0]==len(ids)-1:return 'between(n,%d,%d)'%(ids[0],ids[-1])
 if len(ids)<=3:return '('+'+'.join('eq(n,%d)'%n for n in ids)+')'
 j=len(ids)//2
 return 'if(lt(n,%d),%s,%s)'%(ids[j],expr(ids[:j]),expr(ids[j:]))
def scan_cached(f,note,fit,mode,strength,identity,stats,resolve=None,gpu=False):
 import hashlib
 digital=str(f) in (stats or {}).get('pairs531',{})
 if digital:identity=('digital534',identity) if identity is not None else None
 # Cache only small numeric arrays, never decoded video frames.
 def compute():
  path=resolve.analysis611(f) if hasattr(resolve,'analysis611') else resolve(f) if resolve else f
  def scan():return scan_pauses(path,note,fit) if mode=='pauses' else analyze(path,note,fit,strength if mode=='motion' else 'off',digital)
  device=choose_device(path,stats) if gpu else ''
  if device:
   worker.hardware=hardware(device)
   worker.download=DOWNLOAD
   try:
    a=scan()
    record(stats,'Análise em '+device)
    return a
   except (OSError,ValueError):record(stats,'Falha na análise em '+device+' · usando CPU')
   finally:worker.hardware=[];worker.download=''
  if gpu and stats is not None:stats['fallback']=True
  return scan()
 if identity is None:return compute()
 key=hashlib.sha256(repr((('gesture600'+str(gpu)) if mode=='motion' and strength in ('balanced','strong','focus') else ('qsv514' if gpu else 'scan58'),identity,fit,mode=='pauses',strength if mode=='motion' else 'off')).encode()).hexdigest()
 folder=__import__('updates').STORE/'analises58'
 path=folder/(key+'.npy')
 if stats is not None and 'analysis549' in stats:stats['analysis549'].add(key)
 try:
  if path.stat().st_size<8*1024**2:
   arr=np.load(path,allow_pickle=False)
   if arr.ndim==1 and arr.dtype==(np.bool_ if mode=='pauses' else np.float64) and (mode=='pauses' or (arr.size and arr.max()>0 and np.all(np.isfinite(arr)&(arr>=0)))):
    if stats is not None:stats['hits']=stats.get('hits',0)+1
    return arr
 except (OSError,ValueError,EOFError):pass
 arr=compute()
 try:
  if arr.nbytes<8*1024**2:
   import io
   buf=io.BytesIO();np.save(buf,arr,allow_pickle=False)
   __import__('updates').atomic(path,buf.getvalue())
   total=0
   for item in sorted(folder.glob('*.npy'),key=lambda x:x.stat().st_mtime,reverse=True):
    st=item.stat();total+=st.st_size
    if total>32*1024**2 or time.time()-st.st_mtime>30*86400:item.unlink(missing_ok=True)
 except OSError:pass
 return arr

DOWNLOAD='hwdownload,format=nv12,format=yuv420p,'
def hardware(device):
 api={'Quick Sync':'qsv','D3D11VA':'d3d11va'}[device]
 return ['-xerror','-hwaccel',api,'-hwaccel_output_format','qsv' if api=='qsv' else 'd3d11','-extra_hw_frames','8']

def record(stats,line):
 if stats is None:return
 lines=stats.setdefault('diagnostics',[])
 if line not in lines:lines.append(line)
 if stats.get('report'):stats['report'](' · '.join(lines))

def sample(path,device):
 check()
 vf=(DOWNLOAD if device else '')+'format=yuv420p'
 args=[FF,'-v','error','-nostdin',*(hardware(device) if device else []),'-threads',str(decode_threads()),'-filter_threads','2','-i',str(path),'-map','0:v:0','-an','-frames:v','12','-vf',vf,'-fps_mode','passthrough','-threads:v','1','-f','framemd5','-']
 try:p=sp.run(args,capture_output=True,timeout=12,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 except sp.TimeoutExpired:return None,'tempo de teste excedido'
 except OSError:return None,'falha ao iniciar FFmpeg'
 if p.returncode or p.stderr:
  err=p.stderr.lower()
  if b'no device' in err or b'device creation' in err:return None,'dispositivo indisponível'
  if b'unsupported' in err or b'not supported' in err:return None,'formato ou recurso sem suporte'
  if b'not found' in err or b'unrecognized' in err:return None,'recurso ausente no FFmpeg'
  return None,'falha de decodificação ou conversão'
 rows=[line.split(b',')[-1].strip() for line in p.stdout.splitlines() if line.startswith(b'0,')]
 return (rows,'') if len(rows)==12 else (None,'amostra incompleta')

def choose_device(path,stats):
 # Reuse validation only within this job and for the same local file.
 st=path.stat()
 key=(str(path),st.st_size,st.st_mtime_ns)
 cache=stats.setdefault('probes',{}) if stats is not None else {}
 if key in cache:return cache[key]
 reference=None;cpu_time=None
 for device in ('Quick Sync','D3D11VA'):
  t=time.monotonic();rows,reason=sample(path,device);gpu_time=time.monotonic()-t
  if rows:
   if reference is None:
    t=time.monotonic();reference,error=sample(path,'');cpu_time=time.monotonic()-t
    if not reference:
     record(stats,'Teste de referência CPU · '+error)
     break
   if rows==reference:
    if cpu_time>.005 and gpu_time>=cpu_time:
     record(stats,device+' · CPU mais rápida na amostra');continue
    cache[key]=device
    return device
   reason='pixels diferentes da CPU'
  record(stats,device+' · '+reason)
 cache[key]=''
 return ''

# Short, independently decodable video-only parts. The final MP4 never reads these.
def samples526(path):
 # Read the video-only MP4 sample count. Segment timestamps can omit
 # the final sample duration, so subtracting reported times loses one frame.
 with path.open('rb') as stream:
  end=path.stat().st_size
  for kind in (b'moov',b'trak',b'mdia',b'minf',b'stbl',b'stsz'):
   while stream.tell()+8<=end:
    at=stream.tell();header=stream.read(8)
    size=int.from_bytes(header[:4],'big')
    if size==1:size=int.from_bytes(stream.read(8),'big')
    if size<8 or at+size>end:raise ValueError('Bloco incompleto.')
    if header[4:]==kind:
     end=at+size;break
    stream.seek(at+size)
   else:raise ValueError('Bloco de prévia inválido.')
  stream.read(8)
  return int.from_bytes(stream.read(4),'big')

def margins536(path):
 # Probe once. Coordinates are fractions of the original, never export the probe.
 import struct
 with open(path,'rb') as f:header=f.read(24)
 if header[:8]!=b'\x89PNG\r\n\x1a\n' or len(header)!=24:return ''
 w,h=struct.unpack('>II',header[16:])
 if min(w,h)<16:return ''
 r=min(1,960/max(w,h));a,b=max(1,round(w*r)),max(1,round(h*r))
 raw=sp.check_output([FF,'-v','error','-nostdin','-threads','1','-filter_threads','1','-i',str(path),'-vf',f'format=rgba,scale={a}:{b}:flags=area','-frames:v','1','-pix_fmt','rgba','-threads:v','1','-f','rawvideo','-'],timeout=20,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 px=np.frombuffer(raw,'u1').reshape(b,a,4)
 ink=(255-px[:,:,:3].min(axis=2)).astype('uint16')*px[:,:,3]>255*3
 y,x=np.nonzero(ink)
 if len(x)<8:return ''
 def axis(z,n,size):
  lo=int(z.min())*size/n;hi=(int(z.max())+1)*size/n
  pad=max(3*size/n,(hi-lo)*.065)
  return max(0,int(lo-pad)),min(size,int(hi+pad+1))
 l,right=axis(x,a,w);top,bot=axis(y,b,h)
 return f'format=rgba,crop={right-l}:{bot-top}:{l}:{top},'

def art534(path,w):
 # Decode a single still, flatten alpha on white before encoding.
 h=w*16//9
 vf=f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,setsar=1,format=rgba,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black"
 try:
  vf=margins536(path)+vf
  raw=sp.check_output([FF,'-v','error','-nostdin','-threads','2','-filter_threads','1','-i',str(path),'-vf',vf,'-frames:v','1','-threads:v','1','-f','rawvideo','-'],timeout=25,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
  rgba=np.frombuffer(raw,'u1').reshape(h,w,4)
  rgb=255-((255-rgba[:,:,:3]).astype('uint16')*rgba[:,:,3:4]+127)//255
  return sp.check_output([FF,'-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-i','pipe:0','-filter_threads','1','-threads:v','1','-pix_fmt','yuv420p','-f','rawvideo','-'],input=rgb.astype('uint8').tobytes(),timeout=15,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 except (OSError,ValueError,sp.SubprocessError) as exc:raise ValueError('Não consegui abrir o desenho final. Importe a imagem novamente.') from exc

def interface534(a):
 # Tiny canvas on gray workspace or a rectangular panel with repeated text rows.
 mid=(a>78)&(a<160)
 if mid.mean()>.68 and (a>202).mean()<.24 and a.std()>9:return True
 # A rotated canvas leaves sloping, straight boundaries against the gray workspace.
 if mid.mean()>.12:
  for m in (a,a.T):
   for side in (m,m[:,::-1]):
    starts=(side>193).argmax(axis=1)
    good=(starts>=2)&(starts<side.shape[1]*.65)&(side[:,0]>78)&(side[:,0]<160)
    if good.sum()<len(side)*.5:continue
    x=np.flatnonzero(good);y=starts[good]
    if np.ptp(y)>4 and abs(np.corrcoef(x,y)[0,1])>.97:return True
 edges=np.abs(np.diff(a,axis=1))>48
 lines=np.flatnonzero(edges.mean(axis=0)>.40)
 for x in lines[:6]:
  for y in lines:
   if y-x>=16 and (edges[:,x+1:y].mean(axis=1)>.17).sum()>=7:return True
 return False

def covered534(y,u,v):
 # Large warm, textured patches growing from the camera edge. Ignore ordinary hands.
 brown=(u<125)&(v>130)&(v<162)&(y<176)&(y>28)
 grain=np.abs(np.diff(y.astype('int16'),axis=1))>9
 return brown.mean()>.24 and (brown[:,:-1]&grain).mean()>.048 and max(brown[-4:].mean(),brown[:4].mean(),brown[:,-4:].mean(),brown[:,:4].mean())>.35

def hair537(y,u,v,prior=None):
 # Sample at a common resolution. Require both an edge incursion and texture.
 warm=(u<125)&(v>130)&(y>28)&(y<210)
 area=warm.mean()
 if area<.20:return 0.
 rim=max(warm[-8:].mean(),warm[:8].mean(),warm[:,:8].mean(),warm[:,-8:].mean())
 if rim<.48:return 0.
 grain=((np.abs(np.diff(y.astype('i2'),axis=1))>10)&warm[:,1:]).mean()
 if grain<.055:return 0.
 motion=0 if prior is None else np.mean(warm&(np.abs(y.astype('i2')-prior)>14))
 return float(area+grain+motion*.18) if area>.32 or (rim>.60 and grain>.075) else 0.

def workspace537(a):
 # Uniform gray bands adjacent to a bright canvas, excluding white padding.
 for b in (a,a.T):
  rows=((b>72)&(b<176)).mean(1)>.65
  if rows.any() and (b[rows].std(1)<9).any() and (b>200).mean()>.12:return True
 return False

def candidates537(ids,enabled):
 # One alternative within the same time bin. Leave continuous footage untouched.
 if not enabled:return ids,None
 delta=np.diff(ids,append=ids[-1])
 extra=np.where(delta>=15,np.minimum(45,delta//2),0)
 if not extra.any():return ids,None
 return np.sort(np.r_[ids,(ids+extra)[extra>0]]),extra

def padding538(a):
 # Only continuous, solid black edges are padding. Keep interior black strokes.
 rows=(a==16).all(1);cols=(a==16).all(0)
 def edges(z):
  return np.logical_and.accumulate(z)|np.logical_and.accumulate(z[::-1])[::-1]
 return edges(rows),edges(cols)

def canvas538(a):
 rows,cols=padding538(a)
 a[rows]=235;a[:,cols]=235
 return a

def evaluate537(data,c):
 w,h,t=c.w,c.h,c.top
 raw=np.frombuffer(data,'u1');n=w*(h+t);k=2 if w==270 else w//180
 y=raw[:n].reshape(h+t,w)
 u,v=raw[n:].reshape(2,(h+t)//2,w//2)
 a=canvas538(y[:t:2*k,::2*k].astype('i2'))
 cam=y[t:h:2*k,::2*k]
 hair=hair537(cam,u[t//2:h//2:k,::k],v[t//2:h//2:k,::k],c.camera)
 return a,cam,hair,workspace537(a) or interface534(a)

def choose537(data,other,c):
 a,y,risk,panel=evaluate537(data,c)
 keep=True
 if panel or risk or c.screen is not None and (abs(a-c.screen)>36).mean()>.12:
  b,z,otherRisk,otherPanel=evaluate537(other,c)
  def jump(x):return 0 if c.screen is None else (abs(x-c.screen)>36).mean()
  # Protect isolated marks and new lines even in a badly obscured camera view.
  ink=(a<175)&(b-a>30)
  if c.screen is not None:ink&=(c.screen-a>20)
  if not otherPanel and not (ink & (a<70)).any() and (panel or (not ink.any() and (abs(a-b)>32).mean()<.08 and otherRisk+jump(b)+.055<risk+jump(a))):
   a,y,keep=b,z,False
 c.screen=a;c.camera=y.astype('i2')
 return keep

def read537(stream,c,extra,i,selected):
 data=stream.read(c.inputSize)
 if len(data)!=c.inputSize:return None
 if extra is not None and extra[i]:
  other=stream.read(c.inputSize)
  if len(other)!=c.inputSize:return None
  if not choose537(data,other,c):
   selected[i]+=int(extra[i]);return other
 return data

class Compose534:
 def __init__(self,w,pair,art,end):
  self.w=w;self.h=w*16//9;self.top=self.h*13//20
  self.pair=pair;self.art=art;self.end=end
  self.inputSize=w*(self.h+(self.top if pair else 0))*3//2
  self.cooldown=0;self.camera=None;self.screen=None
  self.last=None;self.bad=0;self.offset=None;self.prior=None
 def layout535(self,buf):
  w,h,t=self.w,self.h,self.top
  size=w*(h+t)
  y=buf[:size].reshape(h+t,w)
  uv=buf[size:].reshape(2,(h+t)//2,w//2)
  # Check every column before selecting the native detail render.
  rows,edges=padding538(y[:t])
  ink=y[:t]<224
  ink[rows]=False;ink[:,edges]=False
  # Measure the actual detail scale, which is limited by native resolution.
  detailRows,_=padding538(y[h:h+t])
  ratio=min(17/9,(t-detailRows.sum()+2)/max(1,t-rows.sum()-2))
  margin=max(0,(1-1/max(1,ratio))/2)+.018
  cols=np.flatnonzero(ink.any(0)|np.repeat(((uv[:,:t//2]<118)|(uv[:,:t//2]>138)).any((0,1)),2))
  if len(cols) and (cols[0]<w*margin or cols[-1]>=w*(1-margin)):self.cooldown=24
  elif self.cooldown:self.cooldown-=1
  start=0 if self.cooldown else h
  out=np.empty(w*h*3//2,'u1')
  luma=out[:w*h].reshape(h,w);chroma=out[w*h:].reshape(2,h//2,w//2)
  luma[t:]=y[t:h];chroma[:,t//2:]=uv[:,t//2:h//2]
  panel=y[start:start+t];color=uv[:,start//2:(start+t)//2]
  mask=canvas538(panel.copy())<226
  # Include coloured and detached strokes. Only translate empty white borders.
  tint=((color<123)|(color>133)).any(0)
  def shift(axis,n,prev):
   indices=np.flatnonzero(mask.any(axis)|np.repeat(tint.any(axis),2))
   if not len(indices):return 0
   l=int(indices[0]);r=int(indices[-1])
   target=(n-1-l-r)/2
   if prev is not None:
    step=max(2,w//180)
    target=prev+np.clip(target-prev,-step,step) if abs(target-prev)>w*.04 else prev
   return 2*round(np.clip(target,-max(0,l-4),max(0,n-5-r))/2)
  prev=self.offset if self.offset and self.offset[2]==start else (None,None)
  dx,dy=shift(0,w,prev[0]),shift(1,t,prev[1])
  self.offset=dx,dy,start
  def place(dest,src,x,z,white):
   if x or z:dest.fill(white)
   dest[...,max(z,0):min(z,0) or None,max(x,0):min(x,0) or None]=src[...,max(-z,0):-max(z,0) or None,max(-x,0):-max(x,0) or None]
  place(luma[:t],panel,dx,dy,16)
  place(chroma[:,:t//2],color,dx//2,dy//2,128)
  return out
 def __call__(self,data,left):
  w,h,t=self.w,self.h,self.top
  buf=np.frombuffer(data,'u1')
  if self.pair:
   buf=self.layout535(buf)
   n=w*h
   y=buf[:n].reshape(h,w)
   u,v=buf[n:].reshape(2,h//2,w//2)
   k=2 if w==270 else w//180
   a=canvas538(y[:t:k*2,::k*2].astype('int16'))
   active=a[(a>30).mean(axis=1)>.15]
   panel=workspace537(a) or (len(active)>4 and interface534(active))
   # Suppress at most two redundant pairs. Never hide one track or shift its clock.
   redundant=self.prior is not None and np.max(np.abs(a-self.prior))<10
   covered=redundant and hair537(y[t::2*k,::2*k],u[t//2::k,::k],v[t//2::k,::k])
   if self.last is not None and ((panel and self.bad<5 and not ((a<70)&(self.prior-a>30)).any()) or (covered and self.bad<2)):
    self.bad+=1;buf=self.last
   else:
    self.bad=0;self.last=buf;self.prior=a
  if self.art is not None and left<=self.end:
   step=self.end-left+1
   still=self.art(step) if callable(self.art) else self.art
   if step>=8:return still
   return ((buf.astype('uint16')*(8-step)+np.frombuffer(still,'u1').astype('uint16')*step)//8).astype('uint8')
  return buf

def bridge534(dec,enc,compose,count,left,extra,selected,frames=None):
 try:
  for i in range(count):
   check()
   data=read537(dec.stdout,compose,extra,i,selected)
   if data is None:break
   buf=compose(data,left-i)
   enc.stdin.write(frames.get(left-i,buf) if frames else buf)
 except (OSError,Cancelled):pass
 finally:
  dec.stdout.close()
  try:enc.stdin.close()
  except OSError:pass

def phone915(w,h,flags):
 # Fit the hand view without discarding most of a portrait recording.
 # Keep at least 80% on both axes, then pad any remaining space.
 return (f"crop='trunc(min(iw,max(iw*.8,ih*{w}/{h}))/2)*2':'trunc(min(ih,max(ih*.8,iw*{h}/{w}))/2)*2',"
         f"scale={w}:{h}:flags={flags}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
         f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,format=yuv420p")

def paired531(pair,path,script,ids,crop,width,threads):
 # Normalize both inputs to the same screen clock BEFORE applying the cut list.
 height=width*16//9
 top=height*13//20;bottom=height-top
 speed=float(pair['speed']);shift=float(pair['shift'])-int(pair.get('delay',0))/1000
 if not .95<=speed<=1.05 or not -10<shift<200:raise ValueError('Confira a sincronia do celular.')
 sel="select='"+expr(ids)+"',settb=1/30,setpts=N,"
 # Only selected frames enter these filters. Scale from original pixels.
 flags='lanczos' if width==1080 else 'fast_bilinear' if width==270 else 'bilinear'
 def screen(bound):
  # Same framing at 360 and 1080. Never magnify detail beyond source width.
  limit=f"'max({width},min({bound},trunc(iw*{width}/2160)*2))'"
  return (f"scale={limit}:{top}:flags={flags}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
          f"pad={bound}:{top}:(ow-iw)/2:(oh-ih)/2:black,crop={width}:{top},setsar=1,format=yuv420p")
 graph=("[0:v:0]setpts=PTS-STARTPTS,fps=30,"+sel+crop+"split=2[wide][detail];"+
  "[wide]"+screen(width)+"[s];[detail]"+screen(width*17//9)+"[z];"+
  f"[1:v:0]settb=AVTB,setpts=(PTS-STARTPTS-({shift:.8f})/TB)/{speed:.10f},fps=fps=30:start_time=0,"+sel+framing(pair.get('phoneCrop'))+
  phone915(width,bottom,flags)+"[c];"+
  "[s][c][z]vstack=inputs=3:shortest=1[split531]")
 script.write_text(graph,encoding='ascii')
 return ['-threads',min(threads,2),'-i',path,'-threads',2,'-i',pair['path'],'-filter_complex_threads',2,'-filter_complex_script',script,'-map','[split531]','-an']

# Source stills are sampled once per project timeline, never in the recorder.
def source545(path,at,crop):
 check()
 vf=crop+"scale='min(iw,2160)':'min(ih,3000)':force_original_aspect_ratio=decrease:flags=lanczos,format=rgba"
 cmd=[FF,'-nostdin','-v','error','-threads','2','-filter_threads','1']
 if at is not None:cmd+=['-ss',f'{at/30:.6f}']
 raw=sp.check_output(cmd+['-i',str(path),'-an','-frames:v','1','-vf',vf,'-threads:v','1','-c:v','pam','-f','image2pipe','-'],timeout=15,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 head,data=raw.split(b'ENDHDR\n',1)
 w,h=map(int,re.search(rb'WIDTH (\d+)\s+HEIGHT (\d+)',head).groups())
 rgba=np.frombuffer(data,'u1').reshape(h,w,4)
 rgb=rgba[:,:,:3].copy()
 if rgba[:,:,3].min()!=255:
  for k in range(3):rgb[:,:,k]=255-((255-rgb[:,:,k]).astype('uint16')*rgba[:,:,3]+127)//255
 return rgb

def assess545(rgb,digital):
 h,w=rgb.shape[:2]
 small=rgb[::max(1,h//120),::max(1,w//120)].astype('float32')
 r,g,b=small.transpose(2,0,1)
 gray=.299*r+.587*g+.114*b
 if digital and interface534(gray):return None
 skin=(r>g+13)&(g>b+4)&(r>b+24)&(r>70)
 if digital:skin.fill(False)
 edges=np.maximum(abs(np.diff(gray,axis=0,prepend=gray[:1])),abs(np.diff(gray,axis=1,prepend=gray[:,:1])))
 energy=np.clip(edges-6,0,95)
 if energy.mean()<.08 or skin.mean()>.25 or gray.mean()<32:return None
 # Rank separate regions by line detail, exposure and unobstructed area.
 scores=[]
 for iy in range(1,6):
  for ix in range(1,6):
   a,b=gray.shape
   box=np.s_[a*(iy-1)//6:a*(iy+1)//6,b*(ix-1)//6:b*(ix+1)//6]
   scores.append((float(energy[box].mean()-skin[box].mean()*90),ix,iy))
 scores.sort(reverse=True)
 if scores[0][0]<=0:return None
 return float(energy.mean()+min(1,gray.mean()/170)-skin.mean()*42),scores

def still545(rgb,width):
 h,w=rgb.shape[:2];height=width*16//9
 vf=f'scale={width}:{height}:flags=lanczos:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,format=yuv420p'
 out=sp.check_output([FF,'-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-i','pipe:0','-filter_threads','1','-vf',vf,'-threads:v','1','-f','rawvideo','-'],input=rgb.tobytes(),timeout=12,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 if len(out)!=width*height*3//2:raise ValueError('Imagem incompleta.')
 return out

OPENINGS546=('auto','alt','third','more1','more2','more3','impact900')

def subject549(rgb):
 # Estimate the ink envelope on light paper. Ignore the desk and edge fingers.
 h,w=rgb.shape[:2]
 step=max(1,max(h,w)//400)
 small=rgb[::step,::step].astype('float32')
 gray=small.mean(2)
 H,W=gray.shape
 if min(H,W)<48 or np.median(gray)<102:return None
 y,x=np.ogrid[:H,:W]
 paper=(gray>60)&(small[:,:,0]-small[:,:,2]<22)
 inner=(y>H*.045)&(y<H*.95)&(x>W*.075)&(x<W*.925)
 edge=np.minimum(np.maximum(np.roll(gray,2,0),np.roll(gray,-2,0)),np.maximum(np.roll(gray,2,1),np.roll(gray,-2,1)))-gray
 ink=(edge>8)&inner&((small[:,:,0]-small[:,:,2])<22)
 for axis in (0,1):
  for delta in (-4,4):ink&=np.roll(paper,delta,axis)
 # Include clean straight strokes as well as corners, requiring paper on both sides.
 for axis in (0,1):
  lo=np.roll(gray,-6,axis);hi=np.roll(gray,6,axis)
  ink|=inner&(np.minimum(lo,hi)>165)&(np.minimum(lo,hi)-gray>28)&(small[:,:,0]-small[:,:,2]<22)
 ys,xs=np.where(ink)
 if len(xs)<max(40,H*W*.0006) or len(xs)>H*W*.15:return None
 l,r=np.percentile(xs,[.8,99.2])/W
 # Discard isolated specks only if separated from the body of the drawing.
 a,z=np.percentile(xs,[2.5,97.5])/W
 if a-l>.11:l=a-.04
 if r-z>.11:r=z+.04
 t,b=np.percentile(ys,[.5,99.5])/H
 if r-l<.07 or b-t<.12:return None
 return l,t,r,b

def rank600(rgb,box):
 # Rank six candidate centres once on a thumbnail, penalising redundant views.
 a=rgb[::max(1,len(rgb)//160),::max(1,rgb.shape[1]//160)].astype('float32')
 gray=a.mean(2)
 h,w=gray.shape
 l,t,r,b=box
 candidates=[]
 for ratio in (.15,.29,.44,.57,.71,.85):
  y=int((t+ratio*(b-t))*h)
  half=max(5,round((b-t)*h*.16))
  patch=a[max(0,y-half):y+half,int(l*w):max(int(l*w)+2,int(r*w))]
  if min(patch.shape[:2])<3:continue
  v=patch.mean(2)
  lines=np.clip(np.abs(np.diff(v,axis=1))-4,0,60)
  score=float(lines.mean()+min(1.5,v.std()/40)-8*(patch[:,:,0]>patch[:,:,2]+28).mean()-4*(v<18).mean())
  if ratio==.15:score*=1.16
  thumb=v[np.linspace(0,len(v)-1,12).astype(int)][:,np.linspace(0,v.shape[1]-1,12).astype(int)]
  candidates.append((score,ratio,thumb))
 ranked=[]
 while candidates:
  def quality(item):
   if not ranked:return item[0]
   return item[0]+min(2*abs(item[1]-q[1])+min(1,float(abs(item[2]-q[2]).mean())/25) for q in ranked)
  ranked.append(candidates.pop(max(range(len(candidates)),key=lambda i:quality(candidates[i]))))
 return [v[1] for v in ranked]

def stable600(boxes,pixels=None):
 if len(boxes)<2:return None
 a=np.asarray(boxes)
 if np.ptp((a[:,0]+a[:,2])/2)>.09 or np.ptp(a[:,1])>.22:return None
 l,r=a[:,0].min(),a[:,2].max()
 # Keep a real source width of at least 540 px for Full HD delivery.
 width=max(.76 if not pixels else max(.66,540/pixels),r-l+.22)
 if width>.94:return None
 left=float(np.clip((l+r-width)/2,0,1-width))
 if l-left<.09 or left+width-r<.09:return None
 return [round(left*1000),int(np.ceil(width*1000))]

def prepare600(files,seq,stats,cuts,fit,resolve,frame_plan):
 clock=stats.get('clock534',{})
 saved=clock.get('crop600')
 if saved is None and frame_plan is None and fit=='center' and not stats.get('pairs531'):
  saved={}
  memo=stats.get('compare546',{}).setdefault('boxes600',{})
  for j,(f,row) in enumerate(zip(files,seq)):
   if f in cuts or len(row)<60 or j>=8:continue
   path=resolve.local.get(f) if hasattr(resolve,'local') else (f if not resolve else None)
   if not path:continue
   if j not in memo:
    boxes=[]
    for frac in (.48,.78,.98):
     check()
     try:
      a=source545(path,int(row[int(frac*(len(row)-1))]),framing('center')+'scale=320:320:force_original_aspect_ratio=decrease,')
      if abs(a.shape[0]-a.shape[1])>3:break
      box=subject549(a)
      if box:boxes.append(box)
     except (ValueError,OSError,sp.SubprocessError):continue
    w,h=stats.get('dimensions915',{}).get(str(f),(None,None))
    memo[j]=stable600(boxes,min(w,h) if w and h else None)
   if memo[j]:saved[str(j)]=memo[j]
  if saved:
   n=sum(map(len,seq))
   stats.setdefault('clock534',dict(left=list(range(n,0,-1)),end=0))['crop600']=saved
 adjusted=dict(cuts)
 for j,f in enumerate(files):
  if f not in cuts and str(j) in (saved or {}) and fit=='center' and not stats.get('pairs531'):
   left,width=saved[str(j)]
   if 0<=left and 660<=width<=940 and left+width<=1000:adjusted[f]=('auto600',left,width)
 return adjusted

def audit600(path,digital=False):
 # Review the actual MP4, once at two frames per second. No user media leaves the PC.
 check()
 raw=sp.check_output([FF,'-nostdin','-v','error','-threads','2','-filter_threads','1','-i',str(path),'-an','-t','61','-vf','fps=2,scale=108:192,format=gray','-threads:v','1','-f','rawvideo','-'],timeout=35,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 check()
 a=np.frombuffer(raw,'u1').reshape(-1,192,108)
 if len(a)<6:raise ValueError('Prévia curta demais para revisar.')
 if digital:a=a[:,:124]
 coverage=(a.max(2)>28).mean(1)
 v=a.astype('float32')
 paper=(v>55)
 # Ignore black padding and the bright/dark edges bordering it.
 diff=abs(np.diff(v,axis=2))
 detail=((diff>9)&paper[:,:,1:]&paper[:,:,:-1]).sum((1,2))/np.maximum(1,paper.sum((1,2)))
 notices=[]
 if np.median(coverage)<.60:notices.append('Margens grandes. Confira o enquadramento.')
 if max(detail[:4])<.002 or np.max(coverage[:4])<.15:notices.append('Abertura com poucos traços. Compare outras opções.')
 if np.median(detail[-3:])<.002:notices.append('Confira a visibilidade da arte no final.')
 centre=v[:,len(v[0])//4:3*len(v[0])//4,26:82]
 fine=(abs(np.diff(centre,axis=2))>9).mean((1,2))
 for i in range(7,len(a)-3):
  before=np.median(detail[i-4:i])
  rebound=(before>.009 and max(detail[i:i+2])<before*.2 and np.median(detail[i+2:i+6])>before*.65)
  brief=(np.median(fine[i-4:i])>.045 and max(fine[i:i+2])<.38*np.median(fine[i-4:i]) and
         np.median(fine[i+3:i+7])>max(.02,1.9*max(fine[i:i+2])))
  if rebound or brief:
   notices.append(f'Possível retorno à folha vazia em {i/2:g} s. Confira o corte.')
   break
 if np.any(coverage<.05):notices.append(f'Imagem escura em {int(coverage.argmin())/2:g} s.')
 return dict(samples=len(a),coverage=round(float(np.median(coverage))*100),warnings=notices)

def focus549(rgb,box,variant,width):
 h,w=rgb.shape[:2]
 l,t,r,b=box
 def crop(x,y,cw,ch):
  cw=min(w,max(2,round(cw)));ch=min(h,max(2,round(ch)))
  i=min(w-cw,max(0,round(w*x-cw/2)))
  j=min(h-ch,max(0,round(h*y-ch/2)))
  return rgb[j:j+ch,i:i+cw]
 cx=(l+r)/2;cy=(t+b)/2
 full=crop(cx,cy,max((r-l+.12)*w,(b-t)*h*.66,w*.55),max((b-t+.13)*h,h*.62))
 # Fixed source crops only. Never stretch, track or animate a magnification.
 ratios=((.17,.49),(.65,.22),(.32,.14,.54),(.21,.73),(.48,.16),(.7,.42,.19))[variant]
 ranked=rank600(rgb,box)
 if len(ranked)>=5:
  # Automatic favours the strongest detail, alternatives favour spatial contrast.
  best=ranked[0];other=max(ranked[1:4],key=lambda x:abs(x-best))
  middle=max(ranked[1:],key=lambda x:min(abs(x-best),abs(x-other)))
  ratios=((best,middle),(other,middle),(middle,best,other),(ranked[3],best),(ranked[4],other),(other,best,middle))[variant]
 shots=[]
 for i,ratio in enumerate(ratios):
  size=(.47,.58,.39,.56,.50,.44)[variant]+.08*(i%2)
  cw=max(min(540,w*.44),size*max((b-t)*h,(r-l)*w))
  ch=max(min(520,h*.44,w*.46),cw*1.08)
  shots.append(still545(crop(cx,t+ratio*(b-t),cw,ch),width))
 return shots,full

def images545(rgb,regions,width,variant):
 h,w=rgb.shape[:2]
 # Limit additional enlargement for low resolution video. Use the same crop at both resolutions.
 cw=max(2,round(w*np.clip(820/w,.38,.78)))
 ch=max(2,round(h*np.clip(640/h,.42,.62)))
 if variant>=3:
  cw=min(w,round(cw*1.12));ch=min(h,round(ch*1.12))
 boxes=[]
 for score,x,y in regions:
  left=min(w-cw,max(0,round(w*x/6-cw/2)))
  top=min(h-ch,max(0,round(h*y/6-ch/2)))
  if score>0 and all(abs(top-t)/h+abs(left-l)/w>.12 for l,t in boxes):boxes.append((left,top))
 if not boxes:return []
 start=(variant//3)%len(boxes)
 first=boxes[start]
 second=max(boxes,key=lambda p:abs(p[0]-first[0])/w+abs(p[1]-first[1])/h-.08*boxes.index(p))
 shots=[still545(rgb[t:t+ch,l:l+cw],width) for l,t in dict.fromkeys([first,second])]
 if variant%3 or len(shots)==1:
  overview=still545(rgb,width)
  if variant%3==1:return [overview,shots[0]]
  if variant%3==2:return [shots[-1],shots[0] if len(shots)>1 else overview,overview if len(shots)>1 else shots[0]]
  shots.append(overview)
 return shots

class WeakHook612(ValueError):pass

def contact612(gray,skin):
 # A darkening near the beginning that survives the next observation.
 # Exclude broad changes (hand, lighting, camera pan) and saturated skin.
 gray=gray.astype(np.float32,copy=False)
 diff=gray[:-1]-gray[1:]
 # A pale mark must persist and be darker than its immediate surroundings.
 mid=gray[1:-1]
 thin=np.zeros_like(mid,dtype=bool)
 for axis in (1,2):
  thin|=np.minimum(np.roll(mid,3,axis),np.roll(mid,-3,axis))>mid+6
 ok=((diff[:-1]>12)&(mid<190)|(thin&(diff[:-1]>8)&(mid<235)))&(gray[2:]<gray[:-2]-6)
 ok&=~(skin[:-2]|skin[1:-1]|skin[2:])
 ok[(abs(diff[:-1])>15).mean((1,2))>.12]=False
 for axis in (1,2):
  ok&=~(np.roll(ok,3,axis)&np.roll(ok,-3,axis))
 return ok[0]

def stroke904(before,after,digital=False):
 # Contrast gain for detection only. Reward thin, persistent edges more
 # than soft shadows, uniform exposure changes or large displaced objects.
 def detail(im):
  return np.maximum.reduce([abs(im-np.roll(im,j,axis)) for axis in (0,1) for j in (-2,2)])
 diff=before-after
 diff-=np.median(diff)
 if digital:diff=np.abs(diff)
 noise=float(np.median(abs(diff)[::3,::3]))
 threshold=min(12,2.5+noise*2)
 fresh=np.minimum(diff,detail(after)-detail(before))
 fresh[:4]=fresh[-4:]=0;fresh[:,:4]=fresh[:,-4:]=0
 gain=np.clip((after+before)/300,.8,1.4)
 return np.maximum(0,fresh-threshold)*gain

def weight904(marks):
 hits=marks[marks>0]
 if len(hits)<3:return 1.
 return 1.+min(.95,float(np.percentile(hits,75))/75)*min(1.,len(hits)/16)*min(1.,.035*marks.size/len(hits))

def probe601(path,at,crop,digital):
 # Six low-res observations of a real stroke. Inspect the drawn lines separately
 # from saturated skin so a moving hand over clean paper cannot win on motion.
 vf='fps=2,showinfo=checksum=0,scale=160:160:flags=area,format=rgb24'
 probe=sp.run([FF,'-v','info','-threads','2','-filter_threads','1','-ss',str(at/30),'-i',str(path),'-an','-vf',crop+vf,'-frames:v','6','-threads:v','1','-f','rawvideo','-'],timeout=14,check=True,stdout=sp.PIPE,stderr=sp.PIPE,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 raw=probe.stdout
 dims=re.search(rb'Parsed_showinfo[^\n]*\bs:(\d+)x(\d+)',probe.stderr)
 if not dims:return
 sw,sh=map(int,dims.groups())
 if len(raw)<160*160*3*3:return
 a=np.frombuffer(raw,'u1').reshape(-1,160,160,3).astype('float32')
 gray=a.mean(3)
 if digital and any(interface534(frame) for frame in gray):return
 if np.ptp(gray.mean((1,2)))>38:return
 skin=(a[:,:,:,0]-a[:,:,:,2]>26)&(a[:,:,:,0]>75)
 if digital:skin.fill(False)
 line=(np.minimum(np.roll(gray,3,2),np.roll(gray,-3,2))-gray>9)|(np.minimum(np.roll(gray,3,1),np.roll(gray,-3,1))-gray>9)
 line&=~(skin|np.roll(skin,3,1)|np.roll(skin,-3,1)|np.roll(skin,3,2)|np.roll(skin,-3,2))
 line[:,:6]=False;line[:,-6:]=False;line[:,:,:6]=False;line[:,:,-6:]=False
 # Ignore letterbox edges and near-black margins.
 line&=gray>12
 valid=line.mean(0)>.32
 strong=valid&((np.maximum(np.minimum(np.roll(gray,3,2),np.roll(gray,-3,2)),np.minimum(np.roll(gray,3,1),np.roll(gray,-3,1)))-gray>17).mean(0)>.32)
 if valid.sum()<35:return
 move=np.abs(np.diff(gray,axis=0))
 if (move>38).mean()>.22:return
 motion=np.clip(move.mean(0)-2,0,26)/26
 tip=contact612(gray,skin)
 # Pick a real, unobstructed instant for the three still stages.
 yy,xx=np.where(valid)
 l,r=np.percentile(xx,[4,96]).astype(int);t,b=np.percentile(yy,[4,96]).astype(int)
 coverage=skin[:,t:b+1,l:r+1].mean((1,2))
 clean=int(np.argmin(coverage))
 fresh=stroke904(gray[:2].mean(0),gray[-2:].mean(0),digital)
 fresh[~strong|skin[-2:].any(0)|(abs(gray[-1]-gray[-2])>8)]=0
 return valid,motion.astype(np.float32),skin.mean(0,dtype=np.float32),sw,sh,strong,tip,round((clean+.5)*15),float(coverage[clean]),fresh

def align609(ref,cur,aspect):
 # Match persistent lines, testing small rigid transforms on the preview only.
 y,x=np.nonzero(ref)
 if len(x)<35 or cur.sum()<35 or not .4<=aspect<=3:return
 step=max(1,len(x)//850)
 x=(x[::step]-80)*aspect;y=y[::step]-80
 padded=np.pad(cur,26)
 best=None
 for deg in (0,-2,2,-4,4):
  a=np.deg2rad(deg);c=np.cos(a);s=np.sin(a)
  ix=np.rint((x*c-y*s)/aspect+106).astype(int)
  iy=np.rint(x*s+y*c+106).astype(int)
  def score(dx,dy):
   hit=padded[iy+dy,ix+dx].mean()
   return float(hit-.002*(abs(dx)+abs(dy)+abs(deg)))
  _,dx,dy=max((score(i,j),i,j) for i in range(-12,13,2) for j in range(-12,13,2))
  v,dx,dy=max((score(i,j),i,j) for i in range(dx-1,dx+2) for j in range(dy-1,dy+2))
  if best is None or v>best[0]:best=v,dx,dy,float(a)
 if best[0]<max(.19,float(cur.mean())+.10):return
 _,dx,dy,a=best
 return [(dx*np.cos(a)+dy*np.sin(a)/aspect)/160,(dy*np.cos(a)-dx*np.sin(a)*aspect)/160,-a]

def layout609(selected,memo,mode):
 layouts=[];reference=None
 for j,t,*_ in selected:
  sample=next((v for (i,k,_),v in memo.items() if i==j and k==t),None)
  if sample is None:return []
  ink,_,skin,sw,sh,strong,_=sample[:7]
  ratio=sw/sh
  y,x=np.where(ink&(skin<.28))
  # Only trim side space beyond the detected strokes. Preserve the original
  # scale on already tight footage or if no reliable envelope was found.
  span=(np.percentile(x,98)-np.percentile(x,2)+22)/160 if len(x)>30 else 1.
  fraction=min(.88,max(.88/ratio,min(float(span),.88/ratio+.025)))
  dx=dy=a=0.
  if mode==2:
   if reference is None:reference=(ink,ratio)
   transform=align609(reference[0],ink,ratio) if layouts and .92<ratio/reference[1]<1.08 else None
   if transform:dx,dy,a=transform
   elif layouts:layouts.append(None);continue
  layouts.append([float(fraction),float(dx),float(dy),a])
 if mode==2:
  common=max(q[0] for q in layouts if q)
  for q in layouts:
   if q:q[0]=common
 return layouts

def plan601(files,seq,cuts,fit,stats,resolve,variant,focus):
 shared=stats.get('compare546',{})
 memo=shared.setdefault('probe601',{})
 # Nested sample sets, so each extra seek contributes one new observation.
 fractions=[.08,.18,.30,.43,.55,.65,.74,.82,.90]
 for level in range(4):
  check()
  if level:
   if getattr(worker,'idle',False):break
   bounds=[0.]+sorted(fractions)+[1.]
   gaps=sorted(zip(bounds,bounds[1:]),key=lambda t:t[1]-t[0],reverse=True)
   fractions.extend((l+r)/2 for l,r in gaps[:-1])
   if stats.get('search613'):stats['search613'](len(fractions))
  result=search613(files,seq,cuts,fit,stats,resolve,variant,focus,memo,fractions,level)
  if result:return result
 return []

def search613(files,seq,cuts,fit,stats,resolve,variant,focus,memo,fractions,level):
 pairs=stats.get('pairs531',{})
 available=[i for i,f in enumerate(files) if len(seq[i]) and str(f) not in stats.get('tails533',{})]
 if not available:return []
 options=[]
 # Prefer local footage. Limit the cloud working set to one source at a time.
 def locate(f):
  if not resolve:return f
  if not hasattr(resolve,'local'):return resolve(f)
  return resolve.local.get(f) or resolve.paths.get(f)
 local=[j for j in available if locate(files[j])]
 if not local:
  j=available[-1];resolve(files[j]);local=[j]
 candidates=[(j,int(seq[j][0]),int(seq[j][-1])) for j in local]
 weights=np.cumsum([max(1,b-a) for j,a,b in candidates])
 seen={}
 for frac in fractions:
  check()
  pos=int(weights[-1]*frac);i=int(np.searchsorted(weights,pos,'right'))
  j,start,end=candidates[i];f=files[j]
  at=max(start,min(end-92,start+pos-(weights[i-1] if i else 0)))
  at=int(at)
  digital=str(f) in pairs
  crop=framing(cuts.get(f,'whole' if digital else fit))
  key=(j,at,crop)
  # Avoid near-duplicate seeks in short clips. Reuse earlier rounds first.
  if any(abs(t-at)<15 for t in seen.setdefault(j,[])):continue
  seen[j].append(at)
  if key not in memo:
   if len(memo)>=72:memo.pop(next(iter(memo)))
   try:memo[key]=probe601(locate(f),at,crop,digital)
   except (ValueError,OSError,sp.SubprocessError):memo[key]=None
  if memo[key] is None:continue
  ink,motion,skin,sw,sh,strong,tip=memo[key][:7]
  ys,xs=np.where(ink)
  t,b=np.percentile(ys,[3,97]);l,r=np.percentile(xs,[3,97])
  # Limit both the span and the fraction of all detected lines in a shot.
  # Coordinates are normalized independently, so restore native aspect first.
  hh=int(min(68,(b-t)*.42))
  ww=int(min(66,(r-l)*.58,hh*sh/sw*.68))
  if hh<14 or ww<8:continue
  ww=max(ww,min(int((r-l)*.58),int(hh*sh/sw*.96),int(np.ceil(160*78/sw))))
  if ww*sw<160*42 or hh*sh<160*54:continue
  zones=[]
  count=ink.sum()
  for fy in ([focus[1]/1000] if focus else [.16,.32,.48,.66,.81]):
   for fx in ([focus[0]/1000] if focus else [.5,.32,.68,.2,.8]):
    left=int(np.clip(l+(r-l)*fx-ww/2,0,160-ww))
    top=int(np.clip(t+(b-t)*fy-hh/2,0,160-hh))
    zone=np.s_[top:top+hh,left:left+ww]
    lines=ink[zone]
    density=lines.mean();blocked=skin[zone].mean()
    if density<.022-.003*level or lines.sum()>.46*count or blocked>.25:continue
    # Reward local motion beside persistent lines rather than broad hand motion.
    local_motion=motion[zone]
    activity=float((local_motion*lines).sum()/lines.sum())
    activity*=max(.1,1-float((local_motion>.4).mean())*1.6)
    marks=tip[zone]
    contact=int(marks.sum())
    activity=(activity+min(.45,contact*.05)) if (2 if level<2 else 1)<=contact<.12*marks.size and activity>.012-.003*level else 0
    contrast=float(strong[zone].mean())
    if contrast<.004-.0007*level or (blocked>.01 and density<.035):continue
    quality=min(.18,density)*13+min(.12,contrast)*17-blocked*6
    quality+=min(.22,activity)*6-fy*1.85-abs(fx-.5)*.8
    if activity and len(memo[key])>9:quality+=3*(weight904(memo[key][9][zone])-1)
    patch=lines[np.linspace(0,hh-1,12,dtype=int)[:,None],np.linspace(0,ww-1,10,dtype=int)]
    if variant%3==0:quality+=frac*3-min(2,activity*6)
    box=[j,at,left,top,ww,hh]
    if variant%3==1 and activity:
     my,mx=np.where(marks)
     box[2]=max(0,min(160-ww,left+int(np.median(mx)-ww/2)))
     box[3]=max(0,min(160-hh,top+int(np.median(my)-hh/2)))
    zones.append((float(quality),activity,box,frac,patch))
  options.extend(zones)
 if not options:return []
 # Rank the entire set together, even when exporting just one choice.
 used=[]
 def penalty(v,u):
  j,a,x,y,w,h=v[2];k,c,X,Y,W,H=u[2]
  overlap=max(0,min(x+w,X+W)-max(x,X))*max(0,min(y+h,Y+H)-max(y,Y))/min(w*h,W*H)
  same=j==k and abs(a-c)<45
  similar=np.mean(v[4]!=u[4])<.055
  return 14*same+3*overlap*(j==k)+3*similar
 def pick(group,action=False):
  def rank(v):
   return v[0]+(min(v[1],.55)*20 if action else 0)-max((penalty(v,u) for u in used),default=0)
  v=max(group,key=rank);used.append(v)
  return v[2]
 if variant>=3:options=list(reversed(options))
 def unused():
  for gap in (90,45):
   pool=[v for v in options if all(v[2][0]!=u[2][0] or abs(v[2][1]-u[2][1])>=gap for u in used)]
   if pool:return pool
  return []
 if variant>=3:
  # Alternate batch favors the earlier process and different spatial details.
  options=[(q+1.5*(1-frac)+abs(box[2]-70)/40,m,box,frac,patch) for q,m,box,frac,patch in options]
 mode=variant%3
 seconds=stats.get('seconds601',3)
 minimum=int(np.ceil(seconds/3))
 desired=max(1,int(np.ceil(seconds/2)))
 if mode==2:
  # Measure persistent strokes, independent of the current hand position.
  bytime={}
  for v in sorted(options,key=lambda v:v[0]):
   j,at,*_=v[2]
   bytime[j,at]=v
  stages=[]
  for (j,at),v in sorted(bytime.items()):
   probe=next(val for (i,t,_),val in memo.items() if i==j and t==at)
   ink,_,skin,_,_,strong,_=probe[:7]
   if len(probe)>8:
    if probe[8]>.045 or v[3]>.88:continue
    v=(v[0]-60*probe[8],*v[1:])
   ys,xs=np.where(ink&(skin<.28))
   if len(xs)<100 or np.ptp(xs)<17 or np.ptp(ys)<52:continue
   # Reject an isolated pencil edge or blank sheet as a sketch.
   if np.count_nonzero(np.histogram2d(ys,xs,bins=5)[0]>=3)<6:continue
   amount=float(((ink.astype(float)+strong)*(skin<.25)).sum())
   stages.append((amount,v))
  # Keep separate early, middle and late pools, bounded even for 72 probes.
  import itertools
  def phase(item):return min(2,int(item[1][3]*3))
  buckets=[[v for v in stages if phase(v)==k] for k in range(3)]
  if not all(buckets):return []
  stages=[]
  for pool in buckets:
   chosen=sorted(pool,key=lambda v:v[1][0],reverse=True)[:4]
   for item in (min(pool,key=lambda v:v[0]),max(pool,key=lambda v:v[0])):
    if all(item is not old for old in chosen):chosen.append(item)
   stages.extend(sorted(chosen,key=lambda v:v[1][2][:2]))
  def valid(combo):
   if len(set(map(phase,combo)))!=3:return False
   for (a,u),(b,v) in zip(combo,combo[1:]):
    if b-a<max(15-level*2,a*(.14-.02*level)) or v[3]-u[3]<.1:return False
    if u[2][0]==v[2][0] and v[2][1]-u[2][1]<30:return False
   return True
  groups=(g for g in itertools.combinations(stages,3) if valid(g))
  best=max(groups,key=lambda g:sum(v[0] for _,v in g)+12*(g[-1][1][3]-g[0][1][3])+6*(1-g[0][0]/g[-1][0]),default=None)
  if not best:return []
  selected=[v[2][:] for _,v in best]
  # Full input height and a single horizontal aperture. Leave room for
  # a gentle pan without crossing the ink envelope. No stage zoom.
  centers=[];span=.0;reference=None;angles=[]
  for box in selected:
   j,t=box[:2]
   probe=next(val for (i,k,_),val in memo.items() if i==j and k==t)
   ys,xs=np.where(probe[0]&(probe[2]<.28))
   left,right=np.percentile(xs,[.5,99.5])/160
   ratio=9/16/(.65 if str(files[j]) in pairs else 1)
   span=max(span,ratio*probe[4]/probe[3],right-left+.12)
   cx=float((left+right)/2)
   clean=probe[0]&(probe[2]<.28)
   angle=0.
   if reference is None:reference=clean
   else:
    match=align609(reference,clean,probe[3]/probe[4])
    if match:
     dx,dy,angle=match
     cx=float(np.clip(centers[0]+dx,cx-.04,cx+.04))
     if span>.83:angle=0.
   angles.append(angle)
   centers.append(cx)
   if len(probe)>7:box[1]+=probe[7]
  span=float(min(1,span))
  layouts=[]
  for i,cx in enumerate(centers):
   center=float(np.clip(cx,span/2,1-span/2))
   travel=min(.018,center-span/2,1-span/2-center)
   layouts.append([span,center-.5,0.,angles[i] if span<.83 else 0.,1.,float(max(0,travel))*(-1 if i==1 else 1)])
  stats['layout609']=layouts
  return selected
 elif mode==1:
  # One uninterrupted recording, with enough material through the cue.
  take=round(seconds*30)
  ranked=sorted((v for v in options if v[1]>0 and v[2][1]+take<=seq[v[2][0]][-1]+1),
                key=lambda v:v[0]+min(.55,v[1])*20,reverse=True)
  tried=set();approved=[]
  evidence=stats.setdefault('activity700',{})
  for v in ranked:
   box=v[2];j,t=box[:2]
   if (j,t) in tried:continue
   tried.add((j,t))
   if stats.get('verify700'):
    if (j,t) not in evidence:
     if len(evidence)>=10:continue
     f=files[j];crop=framing(cuts.get(f,'whole' if str(f) in pairs else fit))
     evidence[j,t]=activity700(locate(f),t,crop,take,str(f) in pairs)
    score=evidence[j,t]
    if score<.44:continue
   else:score=1
   approved.append((score,v))
   if len(approved)>=3:break
  if not approved:return []
  for _,candidate in sorted(approved,key=lambda row:-row[0]):
   box=candidate[2]
   j,t,x,y,w,h=box
   probe=next(val for (i,k,_),val in memo.items() if i==j and k==t)
   f=files[j];digital=str(f) in pairs
   ratio=9/16/(.65 if digital else 1)
   vertical=.74
   span=min(.88,max(.53,vertical*ratio)/(probe[3]/probe[4]))
   layout=[span,0,0,0,vertical]
   if stats.get('verify700'):
    crop=framing(cuts.get(f,'whole' if digital else fit))
    track,q=read800(locate(f),t,crop,take,digital,((x+w/2)/160,(y+h/2)/160),30)
    if q<(.24 if digital else .44):continue
    # Save normalized centers with the chosen shot for identical playback.
    layout.append(track[::3].round(5).tolist())
   stats['layout609']=[layout]
   break
  else:return []
  return [box]
 else:
  selected=[]
  while len(selected)<desired and options:
   pool=unused()
   if not pool:break
   selected.append(pick(pool,mode==1))
  if len(selected)<minimum:return []
 layout=layout609(selected,memo,mode)
 # Keep the contact/detail central and reduce side margins. For evolution
 # lock the lens across shots. Derive limits from the real aspect ratio.
 for q,(j,t,*_) in zip(layout,selected):
  sample=next(v for (i,k,_),v in memo.items() if i==j and t==k)
  aspect=sample[3]/sample[4]
  q[0]=min(q[0],max(.44,(.58 if mode==1 else .62)/aspect))
  # Bound the actual rendered viewport too, not just the scoring patch.
  ys,xs=np.where(sample[0] & (sample[2]<.28))
  if len(ys)<25:return []
  height=float(np.ptp(np.percentile(ys,[2,98])))/160
  width=float(np.ptp(np.percentile(xs,[2,98])))/160
  fraction=.74 if mode else .68
  if width<=q[0]*1.1:
   if height<.48-.035*level:return []
   fraction=min(fraction,height*.88)
  q.append(fraction)
 stats['layout609']=layout
 return selected

class Head601(dict):
 # Store full-resolution inserts on disk, never a 280 MB queue in RAM.
 def __init__(self,frames,stream,size):
  super().__init__(frames);self.stream=stream;self.size=size
 def __getitem__(self,key):
  if key not in self:raise KeyError(key)
  return self.get(key)
 def get(self,key,default=None):
  v=super().get(key,default)
  if type(v)!=int:return v
  self.stream.seek(v)
  return self.stream.read(self.size)

def sheet609(rgb,partial=False):
 # Work on a small luminance mask, reject ambiguous corners and full-frame whites.
 lum=rgb.astype('float32').mean(2)
 side=len(lum)
 mask=(lum>max(110,np.percentile(lum,85)*.76))&(np.ptp(rgb,axis=2)<65)
 if not .24<mask.mean()<.96:return None
 y,x=np.where(mask)
 corners=[]
 for dx,dy in ((1,1),(-1,1),(1,-1),(-1,-1)):
  score=dx*x+dy*y
  near=score<=np.percentile(score,.15)
  corners.append([float(np.median(x[near])/side),float(np.median(y[near])/side)])
 a,b,c,d=np.array(corners)
 if min(b[0]-a[0],d[0]-c[0],c[1]-a[1],d[1]-b[1])<.36:return None
 if max(abs(a[0]-c[0]),abs(b[0]-d[0]),abs(a[1]-b[1]),abs(c[1]-d[1]))>.21:return None
 # A corner must be backed by paper along both edges, not an isolated reflection.
 weak=0
 for start,end in ((a,b),(c,d),(a,c),(b,d)):
  edge=start+(end-start)*np.linspace(.05,.95,32)[:,None]
  pts=np.clip((edge*.94+np.mean(corners,axis=0)*.06)*side,0,side-1).astype(int)
  ratio=mask[pts[:,1],pts[:,0]].mean()
  if ratio<.77:
   if not partial or weak or ratio<.4:return None
   weak+=1
 return corners

def photo_filter609(path,lighting=True,partial=False):
 cmd=[FF,'-hide_banner','-threads','2','-filter_threads','1','-i',str(path),'-vf','showinfo=checksum=0,scale=320:320:flags=area,format=rgb24','-frames:v','1','-threads:v','1','-f','rawvideo','-']
 obs=sp.run(cmd,capture_output=True,check=True,timeout=30,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 raw=np.frombuffer(obs.stdout,'u1').reshape(320,320,3)
 m=re.search(rb'Parsed_showinfo[^\n]*\bs:(\d+)x(\d+)',obs.stderr)
 corners=sheet609(raw,partial)
 vf=''
 if m and corners:
  sw,sh=map(int,m.groups())
  pts=np.array(corners)*[sw,sh]
  a,b,c,d=pts
  w=int((np.linalg.norm(a-b)+np.linalg.norm(c-d))/4)*2
  h=int((np.linalg.norm(a-c)+np.linalg.norm(b-d))/4)*2
  vf='perspective='+':'.join(f'{v:.3f}' for v in pts.flat)+f':interpolation=cubic,scale={w}:{h}:flags=lanczos,'
 # Subtle, capped lift of highlights. Avoid independent channel normalization.
 white=float(np.percentile(raw.mean(2),90))
 lift=min(.055,max(0,(242-white)/510))
 if not lighting or not lift:return vf
 return vf+f"curves=all='0/0 0.5/{.5+lift*.6:.4f} 0.85/{.85+lift:.4f} 1/1',"

def prepare609(path,correct,output=None,full=False):
 vf=photo_filter609(path) if correct else ''
 if not output and not full:vf+='scale=900:900:force_original_aspect_ratio=decrease:flags=area,'
 cmd=[FF,'-v','error','-threads','2','-filter_threads','1','-i',str(path),'-vf',vf+'format=rgba','-frames:v','1','-threads:v','1','-c:v','png','-compression_level','2']
 cmd+=['-y',str(output)] if output else ['-f','image2pipe','-']
 return sp.check_output(cmd,stderr=sp.DEVNULL,timeout=60,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))

def box700(sw,sh,px,py,zoom):
 units=max(1,int(min(sw/18,sh/32)/zoom))
 w,h=18*units,32*units
 x=max(0,min(sw-w,int(px*sw-w/2)))//2*2
 y=max(0,min(sh-h,int(py*sh-h/2)))//2*2
 return [-1,0,x,y,w,h]

def photo608(path,variant,focus,points=None,zooms=None):
 # Detect contrast on a thumbnail, but crop the original after EXIF rotation.
 p=sp.run([FF,'-hide_banner','-threads','2','-filter_threads','1','-i',str(path),
  '-vf','showinfo=checksum=0,scale=240:240:flags=area,format=rgba','-frames:v','1','-threads:v','1','-f','rawvideo','-'],
  capture_output=True,timeout=25,check=True,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 m=re.search(rb'Parsed_showinfo[^\n]*\bs:(\d+)x(\d+)',p.stderr)
 if not m:return []
 sw,sh=map(int,m.groups())
 a=np.frombuffer(p.stdout,'u1').reshape(240,240,4).astype('float32')
 g=255-(255-a[:,:,:3].mean(2))*a[:,:,3]/255
 edge=np.maximum(abs(np.diff(g,axis=0,prepend=g[:1])),abs(np.diff(g,axis=1,prepend=g[:,:1])))
 edge[:10]=edge[-10:]=0;edge[:,:10]=edge[:,-10:]=0
 edge=np.clip(edge-12,0,90)
 if points and min(sw,sh)>=32:
  return [box700(sw,sh,px,py,zooms[i] if zooms and i<len(zooms) else 3) for i,(px,py) in enumerate(points)]
 if min(sw,sh)<360:return []
 ys,xs=np.where(edge>5)
 if len(xs)<40:return []
 left,right=np.percentile(xs,[3,97]);top,bottom=np.percentile(ys,[3,97])
 # Favor isolated details, cap automatic magnification on lower-res sources.
 target=min((right-left+1)*sw*.32/240,(bottom-top+1)*sh*.31*9/(240*16))
 units=int(min(sw/18,sh/32,60,max(min(40,sh/64,sw/36),target/18)))
 w,h=units*18,units*32
 # Prefer crisp distributed lines over noise, broad shadows or a single page edge.
 edge*=np.minimum(1,edge/32)
 edge[:18]*=.35;edge[-18:]*=.35;edge[:,:18]*=.35;edge[:,-18:]*=.35
 ww=max(2,round(240*w/sw));hh=max(2,round(240*h/sh))
 total=edge.sum()
 boxes=[]
 for y in range(0,241-hh,5):
  for x in range(0,241-ww,5):
   area=edge[y:y+hh,x:x+ww]
   if not .018*total<=area.sum()<=.50*total:continue
   center=area[hh//4:3*hh//4,ww//4:3*ww//4]
   if not center.size or center.sum()<.14*area.sum() or (area>4).mean()<.028:continue
   cx=(x+ww/2)/240;cy=(y+hh/2)/240
   fx,fy=(focus[0]/1000,focus[1]/1000) if focus else (.5,.6 if variant else .36)
   score=area.mean()*(1+area[hh//4:3*hh//4,ww//4:3*ww//4].mean()/50)/(1+(8 if focus else 2)*((cx-fx)**2+(cy-fy)**2))
   spread=np.count_nonzero([tile.mean()>.55 for row in np.array_split(area,3) for tile in np.array_split(row,3,axis=1)])
   if spread<4:continue
   # Prefer intersections and sharp strokes in both directions over borders.
   gx=np.abs(np.diff(g[y:y+hh,x:x+ww],axis=1))
   gy=np.abs(np.diff(g[y:y+hh,x:x+ww],axis=0))
   balance=min(gx.mean(),gy.mean())/max(1,gx.mean(),gy.mean())
   if balance<.12:continue
   score*=(.4+.6*spread/9)*(.45+balance)
   boxes.append((score,2*int(min(sw-w,x*sw/240)/2),2*int(min(sh-h,y*sh/240)/2)))
 result=[]
 while boxes and len(result)<3:
  def merit(row):
   q,x,y=row
   distance=min((max(abs(x-X)/w,abs(y-Y)/h) for _,_,X,Y,_,_ in result),default=2)
   return q*min(1,distance*.82) if distance>=.72 else -1
  item=max(boxes,key=merit)
  if merit(item)<0:break
  _,x,y=item
  boxes.remove(item)
  result.append([-1,0,x,y,w,h])
  if len(result)==3:break
 return result

def framing701(path,digital=False,correct=True):
 # Detect paper on a thumbnail. Keep all geometry in the corrected coordinate
 # system so manual bounds match the same original in preview and export.
 vf=photo_filter609(path,partial=True) if correct and not digital else ''
 args=[FF,'-hide_banner','-threads','2','-filter_threads','1','-i',str(path),'-vf',vf+'showinfo=checksum=0,format=rgba,scale=480:480:flags=area,format=rgba','-frames:v','1','-threads:v','1','-f','rawvideo','-']
 info=sp.run(args,capture_output=True,check=True,timeout=45,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 m=re.search(rb'Parsed_showinfo[^\n]*\bs:(\d+)x(\d+)',info.stderr)
 if not m:raise ValueError('Não consegui medir a imagem final.')
 sw,sh=map(int,m.groups())
 if min(sw,sh)<4:raise ValueError('Imagem final muito pequena.')
 a=np.frombuffer(info.stdout,'u1').reshape(480,480,4).astype('float32')
 rgb=255-(255-a[:,:,:3])*a[:,:,3:4]/255
 gray=rgb.mean(2)
 if digital or a[:,:,3].mean()<240:
  mark=rgb.min(2)<246
 else:
  # Strokes are darker than neighbouring paper. Reject coloured fingers,
  # broad shadows and edge clutter, but retain slender pencil extremities.
  neutral=np.ptp(rgb,axis=2)<33
  mark=np.zeros_like(gray,bool)
  for axis in (0,1):
   mark|=np.minimum(np.roll(gray,5,axis),np.roll(gray,-5,axis))>gray+10
  mark&=neutral
  mark[:7]=False;mark[-7:]=False;mark[:,:7]=False;mark[:,-7:]=False
  mark&=sum(np.roll(mark,(i,j),(0,1)).astype('uint8') for i in (-1,0,1) for j in (-1,0,1))>=3
  # Count faint connected strokes and keep their extremities. Ignore
  # detached paper borders unless supported by internal detail.
  faint=np.zeros_like(mark)
  for axis in (0,1):
   faint|=np.minimum(np.roll(gray,4,axis),np.roll(gray,-4,axis))>gray+5
  faint&=neutral
  faint[:7]=False;faint[-7:]=False;faint[:,:7]=False;faint[:,-7:]=False
  for _ in range(6):
   neighbors=sum(np.roll(mark,(i,j),(0,1)).astype('uint8') for i in (-2,0,2) for j in (-2,0,2))
   mark|=faint&(neighbors>=2)
  if mark.sum()>50:
   for axis in (0,1):
    counts=mark.sum(axis=axis)
    borders=(counts>240)&((np.arange(480)<32)|(np.arange(480)>447))
    if axis:mark[borders,:]=False
    else:mark[:,borders]=False
 ys,xs=np.where(mark)
 rect=[0.,0.,1.,1.]
 if len(xs)>25 and len(xs)<.85*480**2:
  def axis701(z):
   lo,hi=np.percentile(z,[0,100] if digital else [.1,99.9])
   pad=max(9,(hi-lo)*.085)
   return float(max(0,lo-pad)/480),float(min(480,hi+1+pad)/480)
  l,r=axis701(xs);t,b=axis701(ys)
  if r-l>.04 and b-t>.04:rect=[l,t,r,b]
 return vf,sw,sh,rect

def crop701(sw,sh,rect):
 l,t,r,b=rect
 x=int(sw*l)//2*2;y=int(sh*t)//2*2
 return x,y,max(2,min(sw,int(np.ceil(r*sw)))-x),max(2,min(sh,int(np.ceil(b*sh)))-y)

def preview701(path,digital,correct):
 vf,sw,sh,rect=framing701(path,digital,correct)
 args=[FF,'-v','error','-threads','2','-filter_threads','1','-i',str(path),'-vf',vf+'scale=960:960:force_original_aspect_ratio=decrease:flags=area,format=rgba','-frames:v','1','-threads:v','1','-c:v','png','-f','image2pipe','-']
 return rect,sp.check_output(args,timeout=45,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))

def ending701(stats,width,end):
 if not stats.get('original701'):return art534(stats['art534'],width)
 path=stats['original701'];opts=stats.get('finish701',{})
 def frames():
  vf,sw,sh,rect=framing701(path,stats.get('digital600'),opts.get('correct',True))
  box=crop701(sw,sh,opts.get('rect') or rect)
  safe=opts.get('motion',True) and (opts.get('rect') or min(rect[0],rect[1],1-rect[2],1-rect[3])>.005)
  yield from photo700(path,box,width,end,vf,True,bool(safe))
 # Decode once per render. A cached preview block or a manual cut may skip
 # frames. Do not force decoding the photo if the whole ending was cached.
 cursor=0;iterator=None;last=None
 def get(step):
  nonlocal cursor,iterator,last
  if iterator is None or step<cursor:
   if iterator:iterator.close()
   iterator=frames();cursor=0
  while cursor<step:
   last=next(iterator);cursor+=1
  return last
 return get

def photo700(path,box,width,take,prefix="",finish=False,motion=True):
 x,y,w,h=box
 # Decode once, composite transparency onto white, then ease into the
 # chosen region. A 2x working raster reduces rounding jitter.
 vf=prefix+f'format=rgba,crop={w}:{h}:{x}:{y},scale={width*2}:{width*32//9}:flags=lanczos'
 if finish:
  vf+=':force_original_aspect_ratio=decrease:force_divisible_by=2,format=rgba,pad='+f'{width*2}:{width*32//9}:(ow-iw)/2:(oh-ih)/2:color=black'
 vf+=',format=rgba'
 raw=sp.check_output([FF,'-v','error','-threads','2','-filter_threads','1','-i',str(path),'-vf',vf,'-frames:v','1','-threads:v','1','-f','rawvideo','-'],timeout=30,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 a=np.frombuffer(raw,'u1').reshape(-1,4)
 rgb=np.empty((len(a),3),'u1')
 for start in range(0,len(a),65536):
  row=a[start:start+65536].astype('uint16')
  rgb[start:start+len(row)]=255-((255-row[:,:3])*row[:,3:4]+127)//255
 amount=(.02 if motion else 0) if finish else .025
 zoom=f"1+{amount}*(1-cos(PI*on/{max(1,take-1)}))"
 vf=f"zoompan=z='{zoom}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={take}:s={width}x{width*16//9}:fps=30,format=yuv420p"
 proc=launch(['-v','error','-filter_threads',1,'-f','rawvideo','-pix_fmt','rgb24','-s',f'{width*2}x{width*32//9}','-i','pipe:0','-vf',vf,'-frames:v',take,'-threads:v',1,'-f','rawvideo','-'],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL)
 try:
  proc.stdin.write(memoryview(rgb));proc.stdin.close()
  for i in range(take):
   check();data=proc.stdout.read(width*(width*16//9)*3//2)
   if len(data)!=width*(width*16//9)*3//2:raise ValueError('Falha ao animar o detalhe.')
   yield data
 finally:
  if proc.poll() is None:proc.kill()
  proc.wait()

def still608(path,box,width):
 x,y,w,h=box
 # Never enlarge a photo detail, even when its height cannot fill 9:16.
 dw=max(2,w*width//2160*2);dh=max(2,h*width//2160*2)
 vf=f'format=rgba,crop={w}:{h}:{x}:{y},scale={dw}:{dh}:flags=lanczos,format=rgba'
 raw=sp.check_output([FF,'-v','error','-threads','2','-filter_threads','1','-i',str(path),'-vf',vf,'-frames:v','1','-threads:v','1','-f','rawvideo','-'],timeout=30,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 a=np.frombuffer(raw,'u1').reshape(dh,dw,4)
 height=width*16//9
 canvas=np.zeros((height,width,3),'u1')
 j=(height-dh)//2;i=(width-dw)//2
 canvas[j:j+dh,i:i+dw]=255-((255-a[:,:,:3]).astype('uint16')*a[:,:,3:4]+127)//255
 return still545(canvas,width)

def track608(gray,anchor,digital,span=.88,vertical=None):
 # Estimate the contact point from newly dark pixels near persistent strokes.
 # Reject global changes, track locally, ease back on lost contact.
 a=gray.astype('int16')
 lower=np.array([span/2,vertical/2 if vertical else (.37 if span<=.70 else .44)]);home=np.clip(np.asarray(anchor,float),lower,1-lower)
 pos=home.copy();last=np.asarray(anchor,float)
 trail=[];lost=0
 for k,frame in enumerate(a):
  prev=a[max(0,k-1)]
  after=a[min(len(a)-1,k+1)]
  delta=prev-frame
  mask=(delta>16)&(frame<190)
  if not digital:mask&=(frame<150)|(after<180)
  # Thin contact marks survive the next samples. A translating opaque block
  # or hand has broad dark neighbours and no thin, persistent trail.
  ink=frame<190
  thin=np.zeros_like(mask)
  for axis in (0,1):
   thin|=(~np.roll(ink,3,axis))&(~np.roll(ink,-3,axis))
  mask&=thin&(after<190)
  pale=(delta>9)&(frame>=150)&(frame<232)&(after<prev-7)
  for axis in (0,1):
   mask|=pale&(np.minimum(np.roll(frame,3,axis),np.roll(frame,-3,axis))>frame+7)
  mask[:4]=False;mask[-4:]=False;mask[:,:4]=False;mask[:,-4:]=False
  y,x=np.where(mask)
  target=home
  if 1<=len(x)<.065*frame.size:
   pts=np.stack((x,y),axis=1)/160
   distance=np.linalg.norm(pts-last,axis=1)
   scores=(1+(after[y,x]<165)*2)*np.minimum(delta[y,x],100)/(1+120*distance**2)
   if vertical:
    scores[distance>min(.22,.115+.02*lost)]=0
   if scores.max()>0 and distance.min()<min(.38,.19+.04*lost):
    best=pts[scores.argmax()]
    near=(np.linalg.norm(pts-best,axis=1)<.04)&(scores>0)
    last=np.average(pts[near],axis=0,weights=scores[near])
    target=np.clip(last,lower,1-lower);lost=0
   else:lost+=1
  else:lost+=1
  if lost in (1,2) or (lost and (span<=.70 or vertical)):target=pos
  if lost>4 and not vertical:last=np.asarray(anchor,float)
  pos+=np.clip((target-pos)*.42,-.012,.012)
  trail.append(pos.copy())
 return np.asarray(trail)

def activity700(path,at,crop,take,digital):
 check()
 vf=crop+'fps=6,scale=160:160:flags=area,format=rgb24'
 try:
  raw=sp.check_output([FF,'-v','error','-threads','2','-filter_threads','1','-ss',str(at/30),'-i',str(path),'-an','-vf',vf,'-frames:v',str(max(3,(take+4)//5)),'-threads:v','1','-f','rawvideo','-'],timeout=20,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 except (sp.SubprocessError,OSError):return 0
 a=np.frombuffer(raw,'u1').reshape(-1,160,160,3).astype('float32')
 if len(a)<max(3,take//5):return 0
 gray=a.mean(3);skin=(a[:,:,:,0]-a[:,:,:,2]>26)&(a[:,:,:,0]>75)
 if digital:skin.fill(False)
 marks=[1<=contact612(gray[i:i+3],skin[i:i+3]).sum()<500 for i in range(len(a)-2)]
 if not any(marks[:3]):return 0
 groups=np.array_split(marks,min(6,len(marks)))
 # Favor sustained marks through the end over a burst followed by a lifted pencil.
 if len(groups)>=4 and not any(any(g) for g in groups[-2:]):return 0
 shake=float((np.mean(np.abs(np.diff(gray,axis=0))>25,axis=(1,2))>.15).mean())
 return .65*float(np.mean([any(g) for g in groups]))+.35*float(np.mean(marks))-.6*shake

def tip800(images,anchor,digital=False,guide=None):
 # Work on small RGB frames. Locate the end of a narrow dark shaft on
 # lighter paper. Require both a trailing shaft and a clear leading edge.
 last=np.array(anchor,float)*160
 path=[];hits=[];lost=0
 prev=None;template=None
 for k,a in enumerate(images):
  check()
  r,g,b=a.astype('int16').transpose(2,0,1)
  gray=(r+g+b)//3
  skin=(r-b>24)&(r>80)&(r-g>23)
  sy,sx=np.where(skin)
  found=False
  if guide is not None:
   prior=guide[min(k//5,len(guide)-1)]*160
   if np.linalg.norm(last-prior)>6:last=prior.copy()
  if not digital and len(sx)>100:
   y,x=np.where((gray<153)&~skin&((np.roll(gray,2,0)>gray+17)|(np.roll(gray,-2,0)>gray+17)|
          (np.roll(gray,2,1)>gray+17)|(np.roll(gray,-2,1)>gray+17)))
   ok=(x>7)&(x<152)&(y>7)&(y<152)&(gray[y,x]>15)
   x=x[ok];y=y[ok]
   if len(x):
    dx=sx.mean()-x;dy=sy.mean()-y
    dist=np.hypot(dx,dy)+.001
    direction=np.arctan2(dy,dx)
    d=np.hypot(x-last[0],y-last[1])
    best=0
    for angle in (0,-.3,.3,-.6,.6,-.9,.9,1.2,-1.2):
     u=np.cos(direction+angle);v=np.sin(direction+angle)
     def sample(i,j=0):
      return gray[np.clip(np.rint(y+i*v+j*u).astype(int),0,159),np.clip(np.rint(x+i*u-j*v).astype(int),0,159)]
     front=np.minimum(sample(-2),sample(-4))
     shaft=(sample(2)+sample(4)+sample(7))//3
     side=np.maximum(sample(3,3),sample(3,-3))
     contrast=front-gray[y,x]
     score=(contrast+.75*(side-shaft)+.6*(front-shaft)-np.maximum(0,dist-55)*1.5)
     score-=d*(.45 if k==0 or lost>4 else 7)
     score[(front<118)|(contrast<32)|(shaft>front-13)|(dist<6)]=0
     if guide is not None:score[np.hypot(x-prior[0],y-prior[1])>9]=0
     i=score.argmax()
     if score[i]>max(58,best):
      best=score[i];point=np.array([x[i],y[i]],float);found=True
  elif prev is not None:
   # Digital strokes leave a new mark without a physical pencil.
   delta=prev-gray
   y,x=np.where((delta>18)&(gray<220))
   if 0<len(x)<680:
    d=np.hypot(x-last[0],y-last[1])
    nearest=d<max(14,min(42,14+lost*5))
    if nearest.any() or k==1 or lost>4:
     i=np.argmin(d-.06*np.minimum(delta[y,x],100))
     same=np.hypot(x-x[i],y-y[i])<7
     point=np.array([x[same].mean(),y[same].mean()]);found=True
  if template is not None:
   x,y=np.rint(last).astype(int)
   l=max(0,x-16);top=max(0,y-14)
   patch=gray[top:y+15,l:x+17]
   if min(patch.shape)>=13:
    windows=np.lib.stride_tricks.sliding_window_view(patch,(11,13))
    err=np.abs(windows-template).mean((2,3))+.24*np.abs(windows[:,:,5,6]-template[5,6])+.18*np.abs(windows[:,:,5,3]-template[5,3])
    iy,ix=np.unravel_index(err.argmin(),err.shape)
    if guide is not None and np.linalg.norm(np.array([l+ix+6,top+iy+5])-prior)>8:err[iy,ix]=1000
    if err[iy,ix]<35:
     point=np.array([l+ix+6,top+iy+5],float);found=True
    elif found and np.linalg.norm(point-last)>14 and lost<3:found=False
  if found and len(sx)>100 and not digital and template is None:
   x,y=point.astype(int)
   if 7<x<153 and 7<y<153:template=gray[y-5:y+6,x-6:x+7].copy()
  if found:
   last=point;lost=0
  else:lost+=1
  hits.append(found);path.append(last.copy());prev=gray
 if not any(hits):return None,0.
 ids=np.flatnonzero(hits)
 track=np.stack([np.interp(np.arange(len(path)),ids,c) for c in np.array(path)[ids].T],axis=1)/160
 smooth=np.pad(track,((2,2),(0,0)),mode='edge')
 track=sum(smooth[i:i+len(track)]*v for i,v in enumerate((1,2,3,2,1)))/9
 coverage=float(np.mean(hits))
 if np.diff(np.r_[-1,ids,len(hits)]).max()>max(5,len(hits)*.24):coverage*=.35
 if np.ptp(track,axis=0).max()<.009:coverage*=.3
 return track,coverage

def read800(path,at,crop,take,digital,anchor,rate):
 vf=crop+f'fps={rate},scale=160:160:flags=area,format=rgb24'
 try:
  raw=sp.check_output([FF,'-v','error','-threads','2','-filter_threads','1','-ss',str(at/30),'-i',str(path),'-an','-vf',vf,'-frames:v',str((take*rate+29)//30),'-threads:v','1','-f','rawvideo','-'],timeout=24,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
  if len(raw)//76800<take*rate//30:return None,0.
  images=np.frombuffer(raw,"u1").reshape(-1,160,160,3)
  guide=None
  if rate==30 and not digital:
   prior,q=tip800(images[2::5],anchor)
   if q>.65:guide=prior
  return tip800(images,anchor,digital,guide)
 except (sp.SubprocessError,OSError,ValueError):return None,0.

def camera608(path,at,crop,take,anchor,digital,span,vertical=None):
 vf=crop+'fps=10,scale=160:160:flags=area,format=gray'
 try:
  raw=sp.check_output([FF,'-v','error','-threads','2','-filter_threads','1','-ss',str(at/30),'-i',str(path),'-an','-vf',vf,'-frames:v',str((take+2)//3),'-threads:v','1','-f','rawvideo','-'],timeout=15,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
  track=track608(np.frombuffer(raw,'u1').reshape(-1,160,160),anchor,digital,span,vertical)
  if len(track)<5:return track
  smooth=np.pad(track,((2,2),(0,0)),mode='edge')
  return sum(smooth[i:i+len(track)]*v for i,v in enumerate((1,2,3,2,1)))/9
 except (sp.SubprocessError,OSError,ValueError):return []

def pan608(values,axis):
 # Interpolate between the 10 Hz samples at render time.
 s=f'{values[0]:.6f}'
 for k,d in enumerate(np.diff(values)):
  if abs(d)>.00005:s+=f'{d:+.6f}*clip(n/3-{k},0,1)'
 return f"'clip(({s})*i{axis}-o{axis}/2,0,i{axis}-o{axis})'"

def video608(path,at,crop,take,width,pair,anchor,mode,layout=None):
 height=width*16//9
 top=height*13//20 if pair else height
 span,dx,dy,angle=layout[:4] if layout else [.88,0,0,0]
 if angle:
  fill='white' if mode==2 and len(layout)>5 else 'black'
  crop+=f'rotate={angle:.7f}:fillcolor={fill},'
 anchor=(anchor[0]+dx,anchor[1]+dy)
 track=[]
 if mode==1:
  if layout and len(layout)>5:track=np.array(layout[5])
  else:
   points,q=read800(path,at,crop,take,bool(pair),anchor,30)
   if q>.32:track=points[::3]
   else:track=camera608(path,at,crop,take,anchor,bool(pair),span,layout[4] if layout and len(layout)>4 else .88)
 if not len(track):track=np.array([anchor])
 x=pan608(track[:,0],'w');y=pan608(track[:,1],'h')
 fraction=layout[4] if layout and len(layout)>4 else (.68 if mode==0 else .88)
 scale='fast_bilinear' if width==270 else 'lanczos'
 stage=mode==2 and layout and len(layout)>5
 loop=''
 if stage:
  loop='trim=end_frame=1,loop=loop='+str(take-1)+':size=1:start=0,settb=1/30,setpts=N,'
  x=f"'clip(({anchor[0]}-{layout[5]}*cos(PI*n/{max(1,take-1)}))*iw-ow/2,0,iw-ow)'"
 vf=crop+loop+f'fps=30,crop=ceil(iw*{span/2:.6f})*2:ceil(ih*{fraction/2})*2:{x}:{y},'
 vf+=f'scale={width}:{top}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags={scale},pad={width}:{top}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,format=yuv420p'
 args=['-v','error','-threads',2,'-filter_threads',1,'-ss',f'{at/30:.6f}','-i',path]
 if pair:
  speed=float(pair['speed']);shift=float(pair['shift'])-int(pair.get('delay',0))/1000
  if not .95<=speed<=1.05 or not -10<shift<200:raise ValueError('Confira a sincronia do celular.')
  start=at/30*speed+shift
  bottom=height-top
  phone=f'setpts=(PTS-STARTPTS+{max(0,-start):.6f}/TB)/{speed:.10f},fps=30:start_time=0,'+framing(pair.get('phoneCrop'))
  phone+=phone915(width,bottom,scale)+',tpad=stop_mode=clone:stop_duration=1'
  if stage:phone+=',trim=end_frame=1,loop=loop='+str(take-1)+':size=1:start=0,settb=1/30,setpts=N'
  args+=['-threads',2,'-ss',max(0,start),'-i',pair['path'],'-filter_complex_threads',1,'-filter_complex',f'[0:v]setpts=PTS-STARTPTS,{vf}[a];[1:v]{phone}[b];[a][b]vstack=shortest=1[out]','-map','[out]']
 else:args+=['-vf',vf]
 if stage:args+=['-r',30]
 return launch(args+['-an','-frames:v',take,'-threads:v',1,'-f','rawvideo','-'],stdout=sp.PIPE,stderr=sp.DEVNULL)

def manual702(rows,mode,n,stats):
 plan=[];layouts=[]
 for j,t,x,y,span,height,rotation,last in rows:
  if t+(n if mode==1 else 1)>last:
   raise WeakHook612('O trecho acaba antes da abertura. Escolha um início mais cedo.')
  plan.append([j,t,0,0,160,160])
  layouts.append([span,x-.5,y-.5,float(np.deg2rad(rotation)),height])
 stats['layout609']=layouts
 return plan

def candidates900(path,digital=False):
 # Original dimensions after EXIF. Only the detection pass uses a thumbnail.
 cmd=[FF,'-hide_banner','-threads','2','-filter_threads','1','-i',str(path),'-vf','showinfo=checksum=0,format=rgba,scale=640:640:force_original_aspect_ratio=decrease:flags=area,format=rgba,showinfo=checksum=0','-frames:v','1','-threads:v','1','-f','rawvideo','-']
 p=sp.run(cmd,capture_output=True,timeout=35,check=True,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 dims=re.findall(rb'Parsed_showinfo[^\n]*\bs:(\d+)x(\d+)',p.stderr)
 W,H=map(int,dims[0]);w,h=map(int,dims[-1])
 a=np.frombuffer(p.stdout,'u1').reshape(h,w,4).astype('float32')
 rgb=255-(255-a[:,:,:3])*a[:,:,3:]/255
 g=rgb.mean(2)
 skin=(rgb[:,:,0]-rgb[:,:,2]>26)&(rgb[:,:,0]-rgb[:,:,1]>17)
 if digital:skin.fill(False)
 ink=np.zeros_like(g)
 for d in [(0,2),(2,0),(0,4),(4,0),(2,2),(2,-2)]:
  lo=np.roll(g,d,(0,1));hi=np.roll(g,(-d[0],-d[1]),(0,1))
  ink=np.maximum(ink,np.minimum(lo,hi)-g)
  if digital:ink=np.maximum(ink,g-np.maximum(lo,hi))
 ink[skin|(ink<=11)]=0
 ink[:5]=ink[-5:]=0;ink[:,:5]=ink[:,-5:]=0
 ink=np.minimum(1,ink/38)
 yy,xx=np.where(ink)
 if len(xx)<60:raise ValueError('Poucos detalhes visíveis. Experimente uma foto mais nítida.')
 span=max(np.ptp(np.percentile(z,[.2,99.8])) for z in [xx,yy])
 def integral(values):
  f=np.pad(values.astype('float64').cumsum(0).cumsum(1),((1,0),(1,0)))
  return lambda l,t,r,b:f[b,r]-f[t,r]-f[b,l]+f[t,l]
 mass=integral(ink);hand=integral(skin)
 gx=np.roll(g,-1,1)-np.roll(g,1,1);gy=np.roll(g,-1,0)-np.roll(g,1,0)
 cross=integral((ink>0)&(abs(np.roll(g,2,1)-np.roll(g,-2,1))>12)&(abs(np.roll(g,2,0)-np.roll(g,-2,0))>12))
 pools=[]
 for size,fraction in enumerate((.09,.11,.13,.155)):
  unit=min(W//10,H//18,max(8,round(span*fraction*W/w/9)))
  if unit<4:continue
  dx=max(3,round(unit*4.5*w/W));dy=max(5,round(unit*8*h/H))
  y,x=np.mgrid[dy+1:h-dy:4,dx+1:w-dx:4]
  l=x-dx;t=y-dy;r=x+dx;b=y+dy;area=4*dx*dy
  total=mass(l,t,r,b)/area
  region=(x-dx//2,y-dy//2,x+dx//2,y+dy//2)
  center=mass(*region)/area;detail=cross(*region)/area
  valid=(total>.011)&(center>.005)&(hand(l,t,r,b)==0)
  fill=sum((mass(l+i*2*dx//3,t+j*2*dy//3,l+(i+1)*2*dx//3,t+(j+1)*2*dy//3)>.002*area).astype(int) for i in range(3) for j in range(3))
  ratio=center/np.maximum(.0001,total)
  q=np.minimum(.17,total)**.52*(.7+np.minimum(.5,ratio))*(.65+fill*.04)*(1+np.minimum(1,detail*48))*(.5+np.minimum(.6,ratio))
  pools.append(np.stack([v[valid] for v in (x,y,x*0+dx,y*0+dy,x*0+size,x*0+unit,q,total,ratio,detail,fill)],1))
 if not pools or not any(len(v) for v in pools):raise ValueError('Imagem sem área suficiente para a abertura.')
 x,y,dx,dy,size,units,q,density,ratio,detail,fill=np.concatenate(pools).T
 novelty=np.ones_like(x);distance=np.full_like(x,span*.25)
 chosen=[]
 for k in range(120):
  check()
  scores=q*novelty**1.25
  if k%7==4:scores*=distance**2
  scores=np.where(size==k%4,scores,0)
  i=int(scores.argmax())
  if scores[i]<=0:continue
  chosen.append(i)
  novelty=np.minimum(novelty,np.sqrt(((x-x[i])/(dx+dx[i]))**2+((y-y[i])/(dy+dy[i]))**2+(.53*(size-size[i]))**2))
  distance=np.minimum(distance,np.hypot(x-x[i],y-y[i]))
 # Score real crops, penalizing duplicate locations and parallel edges.
 pool={}
 for i in chosen:
  X,Y,D,E,U=map(int,(x[i],y[i],dx[i],dy[i],units[i]))
  rect=(max(0,min(W-9*U,round(X*W/w-4.5*U))),max(0,min(H-16*U,round(Y*H/h-8*U))),9*U,16*U)
  sl=np.s_[Y-E:Y+E,X-D:X+D]
  u,v=gx[sl],gy[sl];mask=np.hypot(u,v)>20
  u=u[mask];v=v[mask]
  A=float(u@u);B=float(v@v);C=float(u@v)
  angle=float(.5*np.arctan2(2*C,A-B)+np.pi/2)
  coherence=float(np.hypot(A-B,2*C)/(A+B+1))
  tiles=np.array([piece.sum() for row in np.array_split(ink[sl],6) for piece in np.array_split(row,6,axis=1)]).reshape(6,6)/(4*D*E)
  rank=min(1,density[i]/.11)**.64*(.4+(tiles>.0005).mean())*(.65+(tiles[1:5,1:5]>.001).sum()/32)*(.42+min(.54,ratio[i]))*(.7+min(.7,mask.mean()*3))
  pool[rect]=(i,rank,angle,coherence)
 if len(pool)<24:raise ValueError('Poucos recortes diferentes. Use uma imagem maior ou a opção Mistério.')
 selected=[];used=[]
 for k in range(24):
  check()
  def value(rect):
   i,rank,angle,c=pool[rect]
   score=rank*(.6+min(1,detail[i]*70))
   if k in (3,13):score=.001*score+np.sin(2*angle)**2*c**3*min(1,density[i]/.03)*min(.6,ratio[i])*min(1,fill[i]/6)
   near=.85
   for o,theta,C in used:
    near=min(near,(((x[i]-x[o])/(dx[i]+dx[o]))**2+((y[i]-y[o])/(dy[i]+dy[o]))**2+(.51*(size[i]-size[o]))**2)**.5)
    if c>.62 and C>.62 and abs(np.sin(angle-theta))<.19:score*=.2
   if density[i]<.038 or fill[i]<5:score*=.1
   if c>.74 and abs(np.sin(2*angle))<.44:score*=.14
   return score*near**1.1*(.75+min(1.1,ratio[i]*2.3))
  group=[r for r,v in pool.items() if size[v[0]]==k%3+1 and fill[v[0]]>=5] if k%4==0 else []
  rect=max(group or pool,key=value)
  i,_,angle,c=pool.pop(rect)
  used.append((i,angle,c));selected.append(list(rect)+[angle,c])
 return [W,H],selected,len(chosen)


def windows902(seconds,ids):
 # Alternate distributed windows and existing smart-cut timestamps.
 limit=max(0.,seconds-3.05)
 times=[]
 for i in range(12):
  lo,hi=seconds*i/12,seconds*(i+1)/12
  points=[f/30 for f in ids if lo<=f/30<hi]
  t=points[len(points)//2] if points else (lo+hi)/2
  at=round(min(limit,max(0.,t-1.5)),3)
  if not times or at-times[-1]>=1.5:times.append(at)
 return times

def pencil903(a,prior=None,changed=None,calibration=None):
 # Work at 320x192. Test both ends of any orientation, including left-handed
 # grips. A pointed end widens into wood, then a shaft beside the fingers.
 r,g,b=a.astype('i2').transpose(2,0,1)
 gray=(r+g+b)//3
 hand=(r-b>24)&(r-g>12)&(r>75)
 light=np.maximum.reduce([np.roll(gray,i,j) for i in (-4,4) for j in (0,1)])
 contrast=light-gray
 y,x=np.where((contrast>25)&(gray<175)&~hand&(gray>10))
 valid=(x>6)&(x<314)&(y>12)&(y<178)
 y,x=y[valid],x[valid]
 if not len(x):return
 rating=contrast[y,x].astype(float)-np.minimum(120,np.abs(r[y,x]-b[y,x])*2.)
 rating+=np.minimum.reduce([np.roll(gray,i,j) for i in (-3,3) for j in (0,1)])[y,x]*.28
 if prior is not None:rating-=np.minimum(110,3*np.hypot(x-prior[0],y-prior[1]))
 if changed is not None:rating+=changed[y,x]*65
 bins=(y//16)*20+x//16
 order=np.lexsort((-rating,bins))
 sel=order[np.arange(len(order))-np.maximum.accumulate(np.where(np.r_[True,np.diff(bins[order])!=0],np.arange(len(order)),0))<9]
 x=x[sel,None];y=y[sel,None]
 theta=np.arange(24)*np.pi/12
 u=np.cos(theta);v=np.sin(theta)
 def sample(i,j=0,img=gray):
  return img[np.rint(y+i*v+j*u).astype(int).clip(0,191),np.rint(x+i*u-j*v).astype(int).clip(0,319)]
 tip=gray[y,x]
 front=np.minimum(sample(-3),sample(-6))
 shoulder=np.minimum(sample(1,3),sample(1,-3))
 # The grip can be far from a long exposed cone. Only inspect rays
 # starting on a narrow graphite point surrounded by clear paper.
 ii,kk=np.where((front>99)&(front-tip>25)&(shoulder-tip>29)&(tip<148))
 if not len(ii):return
 X=x[ii,0];Y=y[ii,0];U=u[kk];V=v[kk]
 def ray(i,j=0,img=gray):
  return img[np.rint(Y+i*V+j*U).astype(int).clip(0,191),np.rint(X+i*U-j*V).astype(int).clip(0,319)]
 best=np.full(len(ii),-1e3);scale=np.zeros(len(ii));surface=scale.copy()
 T=tip[ii,0];F=front[ii,kk];S=shoulder[ii,kk]
 for length in (10,17,23):
  shaft=np.maximum(ray(length),ray(length+3))
  wood=ray(round(length*.59))
  rim=np.minimum(ray(3,5),ray(3,-5))
  gap=np.minimum(ray(-7,3),ray(-7,-3))
  grip=sum(ray(length+offset,j,hand).astype(int) for offset in (6,16,28,40) for j in (-7,7))
  # Look for the transition from graphite to wood and a thicker shaft.
  tone=ray(length+1,0,r)-ray(length+1,0,b)
  width=np.maximum(ray(length+1,1),ray(length+1,-1))
  lightwood=wood-T
  taper=np.minimum(rim,S)-np.minimum(ray(length/2,-2),ray(length/2,2))
  valid=(grip>=1)&(gap>T+9)&(F>shaft+20)&(rim>T+14)&(width<F-8)&(lightwood>5)&(taper>6)
  valid&=(ray(2)<F-9)&(ray(4)<F-5)&(wood<F-5)&~ray(-4,0,hand)
  score=(F-T)*.65+(S-T)*.6+(rim-T)*.4+.55*(F-shaft)+.45*np.minimum(lightwood,90)+.45*taper
  score+=np.minimum(grip,3)*18+np.clip(wood-shaft,-35,45)*.65
  score-=np.minimum(95,abs(r[Y,X]-b[Y,X])*1.6)
  if calibration and len(calibration)>=3:
   span,color=np.median(calibration,axis=0)
   score+=np.clip(36-abs(length-span)*4-abs(tone-color)*.5,-18,36)
  if prior is not None:score-=np.minimum(95,5*np.hypot(X-prior[0],Y-prior[1]))
  if changed is not None:score+=changed[Y,X]*34
  update=valid&(score>best)
  best[update]=score[update];scale[update]=length;surface[update]=tone[update]
 j=int(best.argmax())
 if best[j]<175:return
 rivals=best[np.hypot(X-X[j],Y-Y[j])>10]
 unique=not len(rivals) or best[j]-rivals.max()>34
 if calibration is not None and unique and best[j]>300:
  calibration.append((scale[j],surface[j]))
  del calibration[:-24]
 return int(X[j]),int(Y[j]),float(best[j] if unique else min(241,best[j])),float(U[j]),float(V[j])

def track903(frames,digital,calibration=None):
 # Ten observations per second. Require a lasting mark near the contact
 # before reporting high confidence. No coordinates for a lost track.
 gray=frames.mean(3,dtype='f')
 if calibration is None:calibration=[]
 path=[];last=None;lost=0;axes=[]
 for i,a in enumerate(frames):
  check()
  prev=max(0,i-1);end=min(len(frames)-1,i+1)
  change=abs(gray[end]-gray[prev])>5
  if digital:
   delta=abs(a.astype('i2')-frames[prev]).max(2)
   if i+3>=len(frames) or i<3 or (delta>12).mean()>.08:
    point=None
   else:
    # Suppress a moving cursor that leaves the original surface intact.
    noise=float(np.median(delta[::4,::4]))
    if noise<12:
     calibration.append(noise)
     del calibration[:-30]
    floor=min(12,4+noise+(float(np.median(calibration)) if calibration else noise))
    stable=delta>floor
    for j in (i+1,min(len(frames)-1,i+4),min(len(frames)-1,i+7)):
     stable&=abs(frames[j].astype('i2')-frames[prev]).max(2)>floor
    # The disappearing back edge of a cursor restores older pixels.
    for j in (max(0,i-3),max(0,i-7)):
     stable&=abs(frames[min(len(frames)-1,i+3)].astype('i2')-frames[j]).max(2)>floor
    y,x=np.nonzero(stable)
    point=None
    if len(x):
     # A nearby transient cursor helps select the leading edge.
     cy,cx=np.nonzero((delta>25)&~stable)
     near=np.hypot(cx-np.median(x),cy-np.median(y))<20
     if near.any():dist=np.hypot(x-np.median(cx[near]),y-np.median(cy[near]))
     elif last is not None:dist=-np.minimum(14,np.hypot(x-last[0],y-last[1]))
     else:dist=np.hypot(x-np.median(x),y-np.median(y))
     k=np.argmin(dist)
     point=(int(x[k]),int(y[k]),2 if 2<=len(x)<360 and np.median(delta[y,x])>max(10,2*floor) else 1)
  else:
   movement=np.maximum.reduce([np.roll(change,s,ax) for s in (-2,0,2) for ax in (0,1)])
   guess=pencil903(a,last,movement,calibration) if change.any() and change.mean()<.3 else None
   point=None
   if guess:
    x,y,score,ux,uy=guess
    area=np.s_[y-6:y+7,x-6:x+7]
    if score>=158 and change[area].any():
     earlier=gray[max(0,i-5)][area]
     after=gray[min(len(frames)-1,i+5)][area]
     later=gray[min(len(frames)-1,i+8)][area]
     diff=earlier-after
     diff-=np.median(diff)
     noise=float(np.median(abs(after-later)))
     mark=(diff>max(5,3*noise))&(abs(after-later)<7)&(after>42)
     # A shaft or finger lingering in place is not proof of ink.
     mark&=(abs(a[area].astype('i2')-frames[min(len(frames)-1,i+5)][area]).max(2)>6)
     sure=score>290 and 2<=mark.sum()<43 and (mark[3:10,3:10]).any() and i>=3 and i+8<len(frames)
     point=(x,y,2 if sure else 1)
  if not digital:axes.append(guess)
  if point and last is not None and np.hypot(point[0]-last[0],point[1]-last[1])>30:point=None
  if point:last=point[:2];lost=0
  else:
   lost+=1
   if lost>=3:last=None
  path.append(point)
 # Do not certify a change while the pencil or hand still covers it.
 if not digital:
  for i,p in enumerate(path):
   if not p or p[2]!=2:continue
   x,y=p[:2]
   for j in (i+5,i+8):
    axis=axes[j]
    if not axis:
     path[i]=(x,y,1);break
    dx,dy=x-axis[0],y-axis[1]
    u,v=axis[3:]
    patch=frames[j,y-4:y+5,x-4:x+5].astype('i2')
    if (dx*u+dy*v>=-5 and abs(dx*v-dy*u)<7) or ((patch[:,:,0]-patch[:,:,2])>26).mean()>.18:
     path[i]=(x,y,1);break
 for i in range(1,len(path)-1):
  a,b,c=path[i-1:i+2]
  if a and c and np.hypot(a[0]-c[0],a[1]-c[1])<14:
   if not b:path[i]=((a[0]+c[0])/2,(a[1]+c[1])/2,1)
   elif np.hypot(b[0]-a[0],b[1]-a[1])>19:path[i]=None
 result=[]
 for i,p in enumerate(path):
  if not p:result.append(None);continue
  neighbors=[v for v in path[max(0,i-1):i+2] if v and np.hypot(v[0]-p[0],v[1]-p[1])<10]+[p]
  result.append([round(sum(v[j] for v in neighbors)/len(neighbors),1) for j in range(2)]+[p[2] if len(neighbors)>2 else 1])
 return result

def probe902(path,at,cut,rate=5):
 check()
 vf=framing(cut)+f'fps={rate},scale=320:192:force_original_aspect_ratio=decrease:flags=area,pad=320:192:(ow-iw)/2:(oh-ih)/2,setsar=1,format=rgb24'
 raw=sp.check_output([FF,'-nostdin','-v','error','-threads','1','-filter_threads','1','-ss',str(at),'-i',str(path),'-an','-vf',vf,'-frames:v',str(rate*3),'-threads','1','-f','rawvideo','-'],timeout=20,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 return np.frombuffer(raw,'u1').reshape(-1,192,320,3)

def change902(a,digital):
 # Align small translations before comparing persistent new edges.
 if len(a)<8:return
 g=a.mean(3,dtype='f')
 before=np.median(g[:3],axis=0)
 after=np.median(g[-3:],axis=0)
 ref=before[8:-8:3,8:-8:3]
 def loss(x,y):
  diff=ref-after[8+y:184+y:3,8+x:312+x:3]
  return float(np.minimum(30,abs(diff)).mean()+.04*(abs(x)+abs(y)))
 _,x,y=min((loss(x,y),x,y) for x in range(-4,5,2) for y in range(-4,5,2))
 _,x,y=min((loss(i,j),i,j) for i in range(x-1,x+2) for j in range(y-1,y+2))
 tail=np.roll(g[-3:],(-y,-x),axis=(1,2))
 def edges(im):
  return np.maximum(abs(im-np.roll(im,1,axis=-1)),abs(im-np.roll(im,1,axis=-2)))
 novel=np.maximum(0,edges(tail).min(0)-edges(g[:3]).max(0)-3)
 diff=before-tail.mean(0)
 diff-=np.median(diff)
 motion=abs(np.diff(g,axis=0))
 marks=stroke904(before,after,digital)
 marks[np.ptp(tail,axis=0)>9]=0
 active=motion.max(0)>np.where(marks>0,3,6)
 if active.sum()<6 or (abs(diff)>22).mean()>.38:return
 score=active*np.minimum(35,novel+np.minimum(marks,16)+.15*np.minimum(30,abs(diff)))
 if not digital:
  r,b=a[-2,:,:,0].astype('i2'),a[-2,:,:,2]
  score[np.roll((r-b>24)&(r>75),(-y,-x),axis=(0,1))]*=.08
 score[:8]=score[-8:]=0;score[:,:8]=score[:,-8:]=0
 # Pick a 64x64 neighbourhood with concentrated, lasting change.
 blocks=score.reshape(12,16,20,16).sum((1,3))
 sums=sum(blocks[i:i+9,j:j+17] for i in range(4) for j in range(4))
 v,u=np.unravel_index(sums.argmax(),sums.shape)
 peak=float(sums[v,u])
 if peak<8:return
 left,top=int(u*16),int(v*16)
 roi=motion[:,top:top+64,left:left+64]
 mid=int(np.argmax(np.minimum(roi[2:-2],35).mean((1,2))))+3
 rating=peak*weight904(marks[top:top+64,left:left+64])/(1+8*active.mean())
 return rating,mid,left+32,top+32

def jpeg902(rgb):
 h,w=rgb.shape[:2]
 return sp.check_output([FF,'-nostdin','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-i','pipe:0','-frames:v','1','-threads','1','-q:v','2','-c:v','mjpeg','-f','image2pipe','-'],input=rgb.tobytes(),timeout=15,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))

def strip902(a,mid,x,y):
 # Keep context above, same enlarged area below, all columns chronological.
 l=max(0,min(208,x-56));t=max(0,min(80,y-56))
 strip=np.zeros((520,960,3),'u1')
 for i,frame in enumerate((a[0],a[mid],a[-1])):
  c=i*320
  strip[:192,c:c+320]=frame
  strip[196:420,c+48:c+272]=frame[t:t+112,l:l+112].repeat(2,0).repeat(2,1)
 for n in range(6):
  strip[424:,n*160:(n+1)*160]=a[min(len(a)-1,2+5*n),::2,::2]
 return jpeg902(strip)

def clip902(path,at,cut,out):
 check()
 vf=framing(cut)+"scale='min(640,iw)':'min(640,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2:flags=area,setsar=1,format=yuv420p"
 sp.run([FF,'-nostdin','-v','error','-threads','1','-filter_threads','1','-ss',str(at),'-i',str(path),'-t','3','-an','-vf',vf,'-c:v','libx264','-threads','1','-preset','veryfast','-crf','19','-movflags','+faststart',str(out)],timeout=25,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0),check=True)

def scan901(path,idx,sec,digital,cut):
 # Bound decoding independently of the recording length.
 samples=[]
 for at in np.linspace(.03,.94,8):
  check()
  start=round(max(0,sec-3.1)*at*30)
  vf=framing(cut)+'fps=6,scale=160:160:flags=area,format=rgb24'
  try:
   raw=sp.check_output([FF,'-v','error','-threads','1','-filter_threads','1','-ss',str(start/30),'-i',str(path),'-an','-vf',vf,'-frames:v','18','-threads','1','-f','rawvideo','-'],timeout=18,stderr=sp.DEVNULL,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
  except (sp.SubprocessError,OSError):continue
  a=np.frombuffer(raw,'u1').reshape(-1,160,160,3)
  if len(a)<6:continue
  gray=a.mean(3).astype('f')
  delta=np.abs(np.diff(gray,axis=0))
  ink=stroke904(np.median(gray[:3],axis=0),np.median(gray[-3:],axis=0),digital)
  ink[np.ptp(gray[-3:],axis=0)>10]=0
  if not digital:
   r,g,b=a[-2].astype('i2').transpose(2,0,1)
   ink[(r-b>24)&(r-g>15)]=0
  motion=(delta>np.where(ink>0,3,9)).mean(0)
  score=motion*(np.minimum(ink,40)+3)
  score[:12]=score[-12:]=0;score[:,:16]=score[:,-16:]=0
  if score.sum()<.1:continue
  track,q=tip800(a,(.5,.5),digital)
  y,x=np.indices(score.shape)
  cx,cy=[float((v*score).sum()/score.sum()/160) for v in (x,y)]
  if q>.35:cx,cy=map(float,np.median(track,axis=0))
  lx,ly=int(cx*160),int(cy*160)
  local=ink[max(0,ly-30):ly+31,max(0,lx-30):lx+31]
  rating=float((q+.25)*np.log1p(score.sum())*weight904(local)/(1+12*motion.mean()))
  # Prefer a clear frame for progress comparisons.
  r,g,b=a.astype('i2').transpose(3,0,1,2)
  cover=((r-b>24)&(r-g>23)).mean((1,2)) if not digital else np.zeros(len(a))
  best=int(np.argmin(cover+np.r_[delta.mean((1,2)),20]/255))
  samples.append((rating,[idx,start,cx,cy,cut,False],a[len(a)//2].copy(),a[best].copy(),best*5,float(cover[best])))
 return samples

def refine904(action,paths,digital):
 # Recheck only shortlisted clips. Convert padded coordinates back to the
 # original crop. Never change cut times, playback rate or the source image.
 profiles={}
 for sample in action:
  idx,at,_,_,cut,_=sample[1]
  try:frames=probe902(paths[idx],at/30,cut,5)
  except (OSError,sp.SubprocessError):continue
  if len(frames)<9:continue
  track=track903(frames,digital,profiles.setdefault(idx,[]))
  points=[p for p in track if p]
  if len(points)<5:continue
  valid=frames.max((0,3))>0
  ys,xs=np.where(valid)
  if not len(xs):continue
  # Padding is symmetric. Only infer it from black borders on both sides.
  l=min(xs.min(),319-xs.max());t=min(ys.min(),191-ys.max())
  if l>0 and t>0:continue
  x,y=np.median(np.array(points)[:,:2],axis=0)
  sample[1][2:4]=[float(np.clip((x-l)/(320-2*l),0,1)),float(np.clip((y-t)/(192-2*t),0,1))]

def stages901(samples):
 # Match the same patch across the three chronological groups.
 groups=np.array_split(np.arange(len(samples)),3)
 def edges(s):
  g=s[3].mean(2).astype('f')
  return np.minimum(50,np.abs(g-np.roll(g,1,0))+np.abs(g-np.roll(g,1,1)))
 maps=[edges(s) for s in samples]
 ranked=[]
 for x,y in [(65,48),(80,48),(95,48),(65,78),(80,78),(95,78),(75,105),(90,105)]:
  ref=maps[-1][y-31:y+31,x-20:x+20]
  row=[];prior=None;total=0
  for group in groups:
   best=None
   for j in group:
    check()
    for dx in (-6,0,6):
     for dy in (-6,0,6):
      u,v=x+dx,y+dy
      patch=maps[j][v-31:v+31,u-20:u+20]
      diff=0 if prior is None else float(np.abs(patch-prior).mean())
      quality=float(np.minimum(patch,ref).mean()-.24*np.abs(patch-ref).mean()-12*samples[j][5]+min(diff,5)*.26-.025*(abs(dx)+abs(dy)))
      if best is None or quality>best[0]:best=(quality,j,u,v,patch)
   val,j,u,v,prior=best
   s=samples[j];shot=s[1].copy();shot[1]+=s[4];shot[2:4]=[u/160,v/160];shot[-1]=True
   row.append((shot,s[3]));total+=val
  ranked.append((total,row))
 return [r for _,r in sorted(ranked,key=lambda t:-t[0])]

def labframe901(art,info,k,width,take,lookup):
 shot=info['shots'][k]
 if shot is None:
  yield from impact900(art,info,k,width,take)
  return
 idx,at,x,y,cut,still=shot
 path=lookup(idx)
 h=width*16//9
 ratio=.64 if still else (.94 if info.get('story905') else .82)
 if info.get('crop906'):
  # Moderate detail crop, limited on low-resolution sources. Keep original aspect.
  ratio='max(0.78,min(1,560/min(ih,iw*16/9)))'
 vf=framing(cut)+f"crop='trunc(min(iw,ih*9/16)*{ratio}/2)*2':'trunc(min(ih,iw*16/9)*{ratio}/2)*2':iw*{x}-ow/2:ih*{y}-oh/2,"
 if info.get('cameras908'):
  camera=info['cameras908'][k]
  ratio=float(camera.get('ratio',1))
  # Smooth quadratic path with eased endpoints on the output clock.
  u=f'((1-cos(PI*n/{max(1,take-1)}))/2)'
  def axis(d):
   a,b,c=(float(v[d]) for v in camera['anchors'])
   return f'({a}+({2*(b-a)})*{u}+({a-2*b+c})*{u}*{u})'
  vf=framing(cut)+f"fps=30,crop='trunc(min(iw,ih*9/16)*{ratio}/2)*2':'trunc(min(ih,iw*16/9)*{ratio}/2)*2':'iw*{axis(0)}-ow/2':'ih*{axis(1)}-oh/2':exact=1,"
  if camera.get('field915'):
   fx,fy=camera['field915']
   vf=framing(cut)+f"fps=30,crop='min(trunc(iw/2)*2,ceil(iw*{fx}/2)*2)':'min(trunc(ih/2)*2,ceil(ih*{fy}/2)*2)':'iw*{axis(0)}-ow/2':'ih*{axis(1)}-oh/2':exact=1,"
   vf+=f'scale={width}:{h}:flags=lanczos:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={width}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,format=yuv420p'
  else:
   vf+=f'scale={width}:{h}:flags=lanczos,setsar=1,format=yuv420p'
 elif info.get('story905'):
  vf+=f'fps=30,scale={width}:{h}:flags=lanczos,setsar=1,format=yuv420p'
 elif still:
  # Constant field of view, gentle lateral travel between matched stages.
  vf+=f"scale={width*2}:{h*2}:flags=lanczos,format=yuv444p,zoompan=z=1.045:x='(iw-iw/zoom)*(0.5-0.48*cos(PI*on/{max(1,take-1)}))':y='(ih-ih/zoom)/2':d={take}:s={width}x{h}:fps=30,setsar=1,format=yuv420p"
 else:vf+=f'fps=30,scale={width}:{h}:flags=lanczos,setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration=12'
 args=['-v','error','-threads',2,'-filter_threads',1,'-ss',at/30,'-i',path,'-an','-vf',vf,'-frames:v',take,'-threads',1,'-f','rawvideo','-']
 proc=launch(args,stdout=sp.PIPE,stderr=sp.DEVNULL)
 try:
  size=width*h*3//2
  for i in range(take):
   check()
   data=proc.stdout.read(size)
   if len(data)!=size:raise ValueError('Trecho indisponível. Gere o laboratório novamente.')
   yield data
 finally:
  proc.stdout.close()
  if proc.poll() is None:proc.kill()
  proc.wait()

def sheet900(path,dims,boxes,tiles=None):
 # A numbered contact sheet only. The full-resolution source stays local.
 source=source545(path,None,'')
 H,W=source.shape[:2]
 sheet=np.full((4*356,6*192,3),24,'u1')
 digits=['75557','26227','71747','71717','55711','74717','74757','71111','75757','75717']
 for i,(x,y,w,h,*_) in enumerate(boxes):
  check()
  t=i//6*356;l=i%6*192
  rows=np.minimum(H-1,((y+(np.arange(320)+.5)*h/320)*H/dims[1]).astype(int))
  cols=np.minimum(W-1,((x+(np.arange(180)+.5)*w/180)*W/dims[0]).astype(int))
  sheet[t:t+320,l+6:l+186]=source[rows[:,None],cols]
  if tiles and i<len(tiles):sheet[t:t+320,l+6:l+186]=tiles[i]
  for j,digit in enumerate('%02d'%(i+1)):
   for a,bits in enumerate(digits[int(digit)]):
    for b in range(3):
     if int(bits)&(4>>b):
      X=l+82+j*16+b*4;Y=t+327+a*4
      sheet[Y:Y+4,X:X+4]=250
 return sp.check_output([FF,'-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','1152x1424','-i','pipe:0','-frames:v','1','-threads','1','-q:v','2','-c:v','mjpeg','-f','image2pipe','-'],input=sheet.tobytes(),timeout=25,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))

def impact900(path,info,k,width,take):
 # Test 05, style 3. Fixed lens, fast start and curved deceleration.
 x,y,w,h,theta,c=info['boxes'][k]
 W,H=info['dims']
 angle=theta if c>.35 else (1.09,-.07,1.12,2.106)[k]
 if np.cos(angle-.0)*(.46,1,.43,-.51)[k]+np.sin(angle)*(.89,-.07,.90,.86)[k]<0:angle+=np.pi
 pad=int(np.ceil(w*.26))
 L=max(0,x-pad);T=max(0,y-pad)
 R=min(W,x+w+pad);B=min(H,y+h+pad)
 factor=max(2*width,1080)/w
 # Pre-scale just the travel area. Alpha is composited on white.
 sw,sh=round((R-L)*factor),round((B-T)*factor)
 vf=f'format=rgba,crop={R-L}:{B-T}:{L}:{T},scale={sw}:{sh}:flags=lanczos,format=rgba'
 raw=sp.check_output([FF,'-v','error','-threads','2','-filter_threads','1','-i',str(path),'-vf',vf,'-frames:v','1','-threads:v','1','-f','rawvideo','-'],timeout=35,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
 a=np.frombuffer(raw,'u1').reshape(-1,4)
 rgb=np.empty((len(a),3),'u1')
 for start in range(0,len(a),65536):
  row=a[start:start+65536].astype('uint16')
  rgb[start:start+len(row)]=255-((255-row[:,:3])*row[:,3:4]+127)//255
 u=f'(on/{max(1,take-1)})'
 p=f'(.84*(1-pow(1-{u},3))+.16*{u})'
 travel=(.23,.285,.20,.39)[k]*w*1.17
 curve=.018*w*(.27 if k==3 else 1)
 def axis(origin,step,side):
  return f'{origin*factor:.6f}+({p}-.5)*{step*travel*factor:.6f}+sin(2*PI*{p})*{side*curve*factor:.6f}'
 dx=axis(x-L,np.cos(angle),-np.sin(angle))
 dy=axis(y-T,np.sin(angle),np.cos(angle))
 vf=f"format=yuv444p,zoompan=z='{sw/(w*factor):.9f}':x='{dx}':y='{dy}':d={take}:s={width}x{width*16//9}:fps=30,format=yuv420p"
 proc=launch(['-v','error','-filter_threads',1,'-f','rawvideo','-pix_fmt','rgb24','-s',f'{sw}x{sh}','-i','pipe:0','-vf',vf,'-frames:v',take,'-threads:v',1,'-f','rawvideo','-'],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL)
 try:
  proc.stdin.write(memoryview(rgb));proc.stdin.close()
  size=width*(width*16//9)*3//2
  for _ in range(take):
   check();data=proc.stdout.read(size)
   if len(data)!=size:raise ValueError('Não foi possível animar o recorte.')
   yield data
 finally:
  if proc.poll() is None:proc.kill()
  proc.wait()

def motion601(files,seq,cuts,fit,stats,resolve,width,variant):
 clock=stats["clock534"]
 length=sum(map(len,seq))
 frames=stats.setdefault('frames545',{})
 # Never retain a whole-art fallback in the opening.
 for k in range(length-53,length+1):frames.pop(k,None)
 n=round(stats.get('seconds601',3)*30)
 if n>length-max(clock.get('tail545',0),stats.get('end534',0))-30:
  raise ValueError('Reduza a abertura para deixar espaço para o processo e o encerramento.')
 stats['head601']=n
 focus=stats.get('focus601')
 art=stats.get('art534') if variant%3==0 else None
 label=[variant,n,focus,800,stats.get("zoom700"),stats.get("points609"),str(art),Path(art).stat().st_mtime_ns if art else 0]
 manual=stats.get('manual702',{}).get(OPENINGS546[variant])
 impact=stats.get('impact900') if variant==6 else None
 if variant==6:
  if not impact or not art:raise ValueError('Gere a abertura Impactante com a imagem final.')
  label.append(impact)
 if variant%3:label.extend([702,manual])
 picked=stats.get('hook611',{})
 if picked.get('style601')==label:
  clock.update(style601=label,plan601=picked['plan601'],layout609=picked.get('layout609') or [])
 plan=clock.get('plan601') if clock.get('style601')==label else None
 if width!=1080 and 'heads604' in stats:
  import hashlib
  bank,folder,signature=stats['heads604']
  key=hashlib.sha256(repr((signature,width,label,[(len(row),int(row[0]),int(row[-1])) if len(row) else () for row in seq])).encode()).hexdigest()
  entry=bank.get(variant)
  if entry and entry[0]==key and (plan is None or entry[1]==plan):
   try:
    path=entry[2]
    if path.stat().st_size==entry[3] and samples526(path)==n:
     clock.update(style601=label,plan601=entry[1],layout609=entry[4])
     stats['ready604']=path
     return
   except (OSError,ValueError):pass
  def store604(path,selected):
   dest=folder/('abertura-%s.mp4'%variant)
   try:
    with tempfile.TemporaryDirectory(dir=folder) as d:
     tmp=Path(d)/'silent.mp4'
     shutil.copyfile(path,tmp);tmp.replace(dest)
    bank[variant]=(key,selected,dest,dest.stat().st_size,clock.get('layout609',[]))
   except OSError:pass
  stats['store604']=store604
 if plan is None:
  stats["verify700"]=True
  plan=[[-1,0,*b[:4]] for b in impact["boxes"]] if impact else photo608(art,variant,focus,stats.get("points609"),stats.get("zoom700")) if art else []
  if manual:plan=manual702(manual,variant%3,n,stats)
  if plan and not manual and not impact:plan=plan[:min(len(plan),max(1,n//12))]
  if not plan and not (art and stats.get("points609")):plan=plan601(files,seq,cuts,fit,stats,resolve,variant,focus)
  layout=stats.get('layout609',[]) if plan and plan[0][0]!=-1 else []

  clock.update(style601=label,plan601=plan,layout609=layout)
 if not plan:
  if 'compare546' in stats:
   raise WeakHook612(('Sem detalhe nítido. Marque uma região da foto.','Não detectei um traço em movimento no início. Tente outra região ou duração.','Faltam três etapas com progresso visível. Confira as gravações em ordem.')[variant%3])
  record(stats,'Sem detalhe seguro. Mantido o processo original.')
  stats['noDetail601']=True
  return
 h=width*16//9;size=width*h*3//2
 stream=stats.get('_headFile601')
 if stream:
  frames=Head601(frames,stream,size);stats['frames545']=frames
 offset=0
 for k,(j,at,x,y,w,h0) in enumerate(plan):
  check()
  take=n*(k+1)//len(plan)-offset
  if j==-1:
   if impact:
    take=impact['ends'][k]-offset
    if take<1 or impact['ends'][-1]!=n:raise ValueError('Atualize a abertura Impactante.')
   if impact and impact.get('shots'):
    sequence=labframe901(art,impact,k,width,take,lambda idx:resolve(files[idx]) if resolve else files[idx])
   else:sequence=impact900(art,impact,k,width,take) if impact else photo700(art,(x,y,w,h0),width,take)
   for data in sequence:
    if stream:
     frames[length-offset]=stream.tell();stream.write(data)
    else:frames[length-offset]=data
    offset+=1
   continue
  f=files[j];pair=stats.get('pairs531',{}).get(str(f))
  path=resolve(f) if resolve else f
  if pair and hasattr(resolve,'paired533'):pair=resolve.paired533(f,pair)
  crop=framing(cuts.get(f,'whole' if pair else fit))
  anchor=((x+w/2)/160,(y+h0/2)/160)
  layout=clock.get('layout609',[])
  stage=variant%3==2 and k<len(layout) and len(layout[k])>5
  freeze=variant%3==2 and not stage
  if variant%3==2:anchor=(.5,.5)
  if stage and k:previous=data
  proc=video608(path,at,crop,1 if freeze else take,width,pair,anchor,variant%3,layout[k] if k<len(layout) else None)
  try:
   for i in range(take):
    check()
    if not freeze or i==0:data=proc.stdout.read(size)
    if len(data)!=size:raise ValueError('Trecho curto demais para a abertura. Reduza a duração ou escolha outra região.')
    if stage and k and i<min(5,take//3):
     a=(i+1)/(min(5,take//3)+1)
     data=(np.frombuffer(previous,'u1').astype('f')*(1-a)+np.frombuffer(data,'u1').astype('f')*a).astype('u1').tobytes()
    if stream:
     if not freeze or i==0:pointer=stream.tell();stream.write(data)
     frames[length-offset]=pointer
    else:frames[length-offset]=data
    offset+=1
   if proc.wait(timeout=15):raise ValueError('Falha na leitura do detalhe.')
  finally:
   if proc.poll() is None:proc.kill();proc.wait()

def moments545(files,seq,cuts,fit,stats,resolve,width,ending,variant):
 total=sum(map(len,seq))
 if total<180 and not stats.get('clock534',{}).get('points545'):return
 clock=stats.setdefault('clock534',dict(end=0,left=list(range(total,0,-1))))
 length=clock.setdefault('length545',total)
 tail=clock.setdefault('tail545',stats.get('tail545',min(ending*30,len(seq[-1]),length//3)))
 # A comparison never shows the ending. Paired/PNG endings use Compose534.
 if width==270 and stats.get('auto600') and ('compare546' in stats or stats.get('pairs531') or stats.get('art534')):
  return
 pairs=stats.get('pairs531',{})
 valid=[i for i,f in enumerate(files) if len(seq[i]) and str(f) not in stats.get('tails533',{})]
 if not valid:return
 frames={}
 # Retain the exact source positions through manual cuts and export.
 points=clock.setdefault('points545',{})
 role='detail'
 if role in points and points[role] is None:return
 art=stats.get('art534')
 bank=None
 if width==270 and 'heads604' in stats:
  bank,_,signature=stats['heads604']
  prior=bank.get('tail')
  if prior and prior[:2]==(signature,points.get(role)):
   if prior[2] is not None:stats['frames545']={i:prior[2] for i in range(1,tail+1)}
   return
 if role in points:
  j,positions=points[role]
  candidates=[positions]
 else:
  j=valid[-1]
  row=seq[j]
  if art:candidates=[None]
  else:
   last=int(row[-1])
   candidates=[max(int(row[0]),last-n) for n in (3,24,58,98)]
 f=files[j];digital=str(f) in pairs
 crop='' if art or (stats.get('auto600') and not digital and f not in cuts) else framing(cuts.get(f,'whole' if digital else fit))
 remote=not art and hasattr(resolve,'local') and not resolve.local.get(f)
 cached=stats.get('native545') if remote else None
 if cached and cached.is_file():
  try:
   with cached.open('rb') as stream:
    when=int(stream.readline(32))
    rgb=np.load(stream,allow_pickle=False)
   if role not in points or when in candidates:
    candidates=[when]
    stats['remote545']=(when,rgb)
  except (ValueError,EOFError,OSError):pass
 if cached and 'compare546' not in stats and 'remote545' not in stats and f!=files[0] and f not in resolve.paths and role not in points:
  # Avoid pulling a second full Drive video solely for an optional detail.
  candidates=[]
 best=None
 for at in dict.fromkeys(candidates):
  try:
   if art:rgb=source545(art,None,'')
   elif cached and 'remote545' in stats:rgb=stats.pop('remote545')[1]
   else:
    path=resolve(f) if resolve else f
    rgb=source545(path,at,crop)
   info=assess545(rgb, digital or bool(art))
   if info:
    priority=info[0]
    # Prefer a clear, identifiable finished subject over a hand or bare paper.
    if not art and len(candidates)>1 and subject549(rgb) is not None:priority+=2
    if not art:priority+=max(0,1-(candidates[0]-at)/60)
    if not art and not digital and stats.get('auto600'):
     sample=rgb[::5,::5].astype('int16')
     fingers=(sample[:,:,0]-sample[:,:,1]>22)&(sample[:,:,0]-sample[:,:,2]>30)
     priority-=20*fingers.mean()
    if best is None or priority>best[0]:best=(priority,rgb,info[1],at)
  except (sp.SubprocessError,ValueError,OSError):continue
 if best is None:
  points[role]=None
  return
 _,rgb,regions,at=best
 points[role]=[j,at]
 if cached and not cached.exists():cache545(cached,at,rgb)
 try:
  box=subject549(rgb)
  if stats.get('auto600'):
   shots=[]
   if box:
    l,t,r,b=box;h,w=rgb.shape[:2]
    ch=min(h,round(max((b-t)*1.18,.28)*h))
    cw=min(w,round(max((r-l)*w*1.18,ch*9/16)))
    i=max(0,min(w-cw,round((l+r)*w/2-cw/2)));j=max(0,min(h-ch,round((t+b)*h/2-ch/2)))
    full=rgb[j:j+ch,i:i+cw]
    if not art and not digital:
     white=float(np.percentile(full[::6,::6].mean(2),90))
     if 130<white<232:
      lut=np.clip(np.arange(256)*min(1.085,232/white),0,255).astype('u1')
      full=lut[full]
  elif box:shots,full=focus549(rgb,box,variant,width)
  else:shots=images545(rgb,regions,width,variant)
  if box and not digital and not art and tail and 'compare546' not in stats and not stats.get('pairs531'):
   finished=still545(full,width)
   for i in range(1,tail+1):frames[i]=finished
  if shots:
   for i in range(54):
    index=i//18 if len(shots)==3 else int(i>=(24 if variant%3==0 else 30))
    frames[length-i]=shots[index]
 except (ValueError,OSError,sp.SubprocessError):points[role]=None
 if bank is not None and points.get(role) and tail:
  bank['tail']=(signature,points[role],frames.get(1))
 if frames:
  stats['frames545']=frames
  record(stats,'Abertura · detalhes da arte sem retorno ao esboço')
 else:record(stats,'Sem detalhes seguros · mantido o processo original')


def cache545(path,at,rgb):
 try:
  with path.with_suffix('.tmp').open('wb') as stream:
   stream.write((str(at)+chr(10)).encode())
   np.save(stream,rgb,allow_pickle=False)
  path.with_suffix('.tmp').replace(path)
  for old in path.parent.glob('native545-*.npy'):
   if old!=path:old.unlink(missing_ok=True)
 except OSError:pass

def reserve905(seq,head,tail):
 # Reserve the hidden frames at the start, then sample the entire smart-cut
 # plan in chronological order, including short early recordings.
 slots=sum(map(len,seq))-head-tail
 if slots<1:return
 prefix=[];visible=[];suffix=[];remaining=head
 for i,row in enumerate(seq):
  stop=max(0,len(row)-(tail if i==len(seq)-1 else 0))
  body=row[:stop]
  take=min(remaining,int(body[-1])+1) if len(body) else 0
  remaining-=take
  prefix.append(np.arange(take,dtype=int))
  visible.append(body[body>=take]);suffix.append(row[stop:])
 count=sum(map(len,visible))
 if remaining or count<slots or sum(map(len,suffix))!=tail:return
 keep=np.linspace(0,count-1,slots).round().astype(int)
 offset=0
 for i,row in enumerate(visible):
  ids=keep[(keep>=offset)&(keep<offset+len(row))]-offset
  seq[i]=np.concatenate((prefix[i],row[ids],suffix[i]))
  offset+=len(row)

def retain545(seq,stats):
 # Reserve only covered slots. Redistribute selected process frames over
 # visible slots without moving the original real-time ending or reversing IDs.
 clock=stats['clock534'];tail=clock['tail545'];total=sum(map(len,seq))
 frames=stats['frames545']
 head=stats.get('head601',54) if total in frames else 0
 row=seq[0]
 stop=len(row)-(tail if len(seq)==1 else 0)
 if head and (stats.get('impact900') or {}).get('story905') and not stats.get('manual905'):
  reserve905(seq,head,tail)
 elif head and stop>head+2:
  lo=np.searchsorted(row,row[0]+head)
  if stop-lo>=stop-head:
   ids=row[np.linspace(lo,stop-1,stop-head).round().astype(int)]
   seq[0]=np.r_[np.arange(ids[0]-head,ids[0]),ids,row[stop:]]
 stats['ids']=[a.tolist() for a in seq]

def rhythm545(scans,mode):
 # Keep the selected rhythm. Trim a demonstrably idle lead-in only.
 q=scans[0]
 if len(q)<10:return
 if mode=='pauses':
  moving=np.flatnonzero(~q)
  if len(moving) and 7<=moving[0]<len(q)-12:
   scans[0]=q[moving[0]-1:]
   return int(moving[0]-1)*5
 elif mode=='motion':
  for i,a in enumerate(scans):
   if len(a)<10:continue
   noise=np.percentile(a,15)
   active=a>max(noise*1.35,noise+.018)
   if not active.any():continue
   b=a.copy()
   quiet=np.convolve((~active).astype(int),np.ones(5),'same')==5
   b[quiet]*=.45
   first=int(np.argmax(active))
   if i==0 and 2<=first<len(a)//2:b[:first-1]=0
   scans[i]=b
 return 0

def draft604(stats):
 return 270 if stats.get('auto600') and not stats.get('standard604') else 360

def encode604(folder,frames,total,n,stats):
 w=draft604(stats);h=w*16//9
 # Silent, independently decodable opening. The current audio is added at mux time.
 if stats.get('ready604'):
  if 'compare546' in stats:
   staged=folder/stats['ready604'].name
   shutil.copyfile(stats['ready604'],staged);return staged,n
  return stats['ready604'],n
 out=folder/(__import__('secrets').token_hex(10)+'.mp4')
 proc=launch(['-v','error','-f','rawvideo','-pix_fmt','yuv420p','-s',f'{w}x{h}','-r',30,'-i','pipe:0','-threads',2,'-c:v','libx264','-preset','ultrafast','-crf',28 if w==270 else 22,'-bf',0,'-movflags','+faststart',out],stdin=sp.PIPE,stderr=sp.DEVNULL)
 try:
  for i in range(n):
   check();proc.stdin.write(frames[total-i])
  proc.stdin.close()
  if proc.wait(timeout=20) or samples526(out)!=n:raise ValueError('Não consegui montar a abertura.')
 finally:
  if proc.poll() is None:proc.kill();proc.wait()
 if 'store604' in stats:
  stats['store604'](out,stats['clock534']['plan601'])
 return out,n

def preview526(files,seq,folder,fit,cuts,audio,stats,resolve,identities,render_gpu,timed,notify,base,started):
 import hashlib,queue,secrets
 stats={} if stats is None else stats
 w=draft604(stats);h=w*16//9
 parts=[];done=0;offset=0;hits=0
 spans=[int(row[-1])+1 if len(row) else 0 for row in seq]
 span=sum(spans)
 total=sum(map(len,seq))
 frames=stats.get('frames545',{})
 end=stats.get('end534',0)
 art=ending701(stats,w,end) if end and stats.get('art534') else None
 cache=stats.get('previewCache')
 callback=stats.get('partial')
 last=0;lastTime=0
 out=folder/('Desenho_Previa_'+time.strftime('%Y%m%d_%H%M%S')+'_'+secrets.token_hex(3)+'.mp4')
 def mux(dest):
  # ffconcat paths are controlled relative names. Explicit times prevent
  # millisecond rounding errors from accumulating between short clips.
  listing=root/'parts.txt'
  listing.write_text(''.join(f"file {p.name}\nduration {n/30:.9f}\n" for p,n in parts),encoding='ascii')
  args=['-v','error','-f','concat','-safe',1,'-i',listing]
  if audio:args+=['-i',audio,'-map','0:v:0','-map','1:a:0','-af','apad','-c:a','aac','-b:a','192k']
  else:args+=['-an']
  args+=['-c:v','copy','-t',f'{done/30:.9f}','-movflags','+faststart',dest]
  proc=launch(args,stderr=sp.DEVNULL)
  try:
   while proc.poll() is None:
    check()
    try:proc.wait(.12)
    except sp.TimeoutExpired:pass
   if proc.returncode or not dest.stat().st_size:raise ValueError('Não consegui juntar a prévia. Confira o áudio e o espaço livre.')
  finally:
   if proc.poll() is None:proc.kill();proc.wait()
 def publish():
  nonlocal last,lastTime
  if not callback or done>=total or done-last<120 or (last and time.monotonic()-lastTime<5):return
  last=done;lastTime=time.monotonic()
  partial=root/'partial.mp4'
  try:
   partial.unlink(missing_ok=True)
   mux(partial);callback(partial,done)
  except (ValueError,OSError):record(stats,'Monitor parcial indisponível · continuando a prévia')
 def prune():
  if not cache:return
  try:
   used=0
   for path in sorted(cache.glob('*.mp4'),key=lambda x:x.stat().st_mtime_ns,reverse=True):
    used+=path.stat().st_size
    if used>96*1024**2:path.unlink()
  except OSError:pass
 def store(key,rows,expected):
  if not key:return
  try:
   cache.mkdir(parents=True,exist_ok=True)
   for p,n in rows:
    dest=cache/(key+'_'+str(expected)+'.mp4')
    stage=cache/(key+'.tmp')
    try:
     shutil.copyfile(p,stage);stage.replace(dest)
    finally:stage.unlink(missing_ok=True)
   prune()
  except OSError:pass
 def cached(key,expected,path):
  if not key:return False
  src=cache/(key+'_'+str(expected)+'.mp4')
  try:
   if samples526(src)!=expected:return False
   try:os.link(src,path)
   except OSError:shutil.copyfile(src,path)
   src.touch()
   return True
  except (OSError,ValueError):
   path.unlink(missing_ok=True);return False
 with tempfile.TemporaryDirectory(dir=folder) as directory:
  root=Path(directory).resolve()
  skip=0
  if stats.get('head601') and not stats.get('noDetail601') and total in frames:
   skip=stats['head601']
   part,n=encode604(root,frames,total,skip,stats)
   if stats.get('ready604'):
    staged=root/'intro.mp4'
    shutil.copyfile(part,staged);part=staged;hits+=n
   parts.append((part,n));done=n
  for j,(original,ids) in enumerate(zip(files,seq)):
   check()
   covered=min(skip,len(ids));skip-=covered
   ids=ids[covered:]
   if not len(ids):stats['segments'].append(covered);offset+=spans[j];continue
   pair=stats.get('pairs531',{}).get(str(original))
   crop=framing(cuts.get(original,'whole' if pair else fit))
   prefix='clip%d_'%j
   count=0
   # Link every valid block first. Only consecutive misses share a decoder.
   blocks=[ids[i:i+120] for i in range(0,len(ids),120)]
   keys=[]
   def cachekey(block,remaining=total-done):
    if frames:
     overlay=[(i,frames[remaining-i]) for i in range(len(block)) if remaining-i in frames]
     if overlay:
      if not cache or not identities:return None
      key=hashlib.sha256(repr((w,identities[j],crop,block.tolist(),pair,545,stats.get('artKey534'),end,remaining)).encode())
      seen=set()
      for i,buf in overlay:
       key.update(bytes([i]))
       if id(buf) not in seen:key.update(buf);seen.add(id(buf))
      return key.hexdigest()
    identity=identities[j] if identities else None
    key=hashlib.sha256(repr((w,identity,crop,block.tolist(),pair,611,stats.get('artKey534') if remaining-len(block)<end else None,end if remaining-len(block)<end else 0,remaining if remaining-len(block)<end else 0)).encode()).hexdigest() if cache and identity else None
    return key
   for k,block in enumerate(blocks):keys.append(cachekey(block,total-done-120*k))
   def report(label,pending=0):
    cursor=min(len(ids),count+pending)
    pos=offset+(int(ids[cursor-1])+1 if cursor else 0)
    timed(base+int((98-base)*pos/span),f'Prévia rápida {j+1}/{len(files)} · {(done+pending)/30:.1f}s prontos · '+label,'montagem',pos,span)
   available={}
   startDone=done
   for k,block in enumerate(blocks):
    check()
    p=root/(prefix+'cached%d.mp4'%k)
    if cached(keys[k],len(block),p):available[k]=p
   basePrefix=prefix
   originalPair=pair
   while count<len(ids):
    check()
    first=count//120
    if first in available:
     n=len(blocks[first])
     parts.append((available[first],n));count+=n;done+=n;hits+=n
     report('cache')
     continue
    limit=min((k for k in available if k>first),default=len(blocks))
    stop=min(len(ids),limit*120)
    prefix=basePrefix+'run%d_'%first
    pair=originalPair
    f=resolve(original) if resolve else original
    if pair and hasattr(resolve,'paired533'):pair=resolve.paired533(original,pair)
    hw=choose_device(f,stats) if render_gpu and not pair else ''
    if render_gpu and not hw:stats['renderFallback']=True
    threads=decode_threads();label=hw or f'CPU ({threads})'
    record(stats,f'Prévia {j+1} · {label}')
    report(label)
    rest=ids[count:stop];runStart=count
    script=root/'filter.txt'
    vf="setpts=PTS-STARTPTS,fps=30,select='"+expr(rest)+"',"+(DOWNLOAD if hw else '')+crop
    vf+=f'scale={w}:{h}:flags=fast_bilinear:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,format=yuv420p,settb=1/30,setpts=N'
    script.write_text(vf,encoding='ascii')
    progress=root/(prefix+'progress.txt')
    args=['-v','error','-nostats','-stats_period',1,'-progress',progress,*(hardware(hw) if hw else []),'-threads',threads,'-filter_threads',1,'-i',f,'-map','0:v:0','-an','-filter_script:v',script,'-frames:v',len(rest),'-fps_mode','passthrough','-c:v','libx264','-preset','ultrafast','-crf',28 if w==270 else 22,'-threads:v',2,'-g',120,'-bf',0,'-f','segment','-segment_time',4,'-reset_timestamps',1,'-segment_list_type','csv','-segment_list','pipe:1',root/(prefix+'%04d.mp4')]
    selected=stats["ids"][j][covered+count:covered+stop] if pair else None
    expanded,extra=candidates537(rest,pair and stats['fresh537'])
    if pair:
     args=args[:args.index('-threads')]+paired531(pair,f,script,expanded,crop,w,threads)+args[args.index('-frames:v'):]
    decoder=None
    if pair or (art and total-done-len(rest)<end) or any(total-done-len(rest)<left<=total-done for left in frames):
     cut=args.index('-c:v')
     decode=args[:cut];decode[decode.index('-frames:v')+1]=len(expanded)
     decoder=launch(decode+['-threads:v',1,'-f','rawvideo','-'],stdout=sp.PIPE,stderr=sp.DEVNULL)
     try:
      proc=launch(['-v','error','-f','rawvideo','-pix_fmt','yuv420p','-s',f'{w}x{h}','-r',30,'-i','pipe:0',*args[cut:]],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL)
     except Exception:
      decoder.kill();decoder.wait();raise
     bridge=threading.Thread(target=bridge534,args=(decoder,proc,Compose534(w,pair,art,end),len(rest),total-done,extra,selected,frames),daemon=True)
     bridge.start()
    else:proc=launch(args,stdout=sp.PIPE,stderr=sp.DEVNULL)
    events=queue.Queue()
    def pump(stream,events):
     try:
      for line in stream:events.put(line)
     finally:events.put(None)
    reader=threading.Thread(target=pump,args=(proc.stdout,events),daemon=True);reader.start()
    new=[];lastRead=0;reported=0
    try:
     while True:
      check()
      try:line=events.get(timeout=.15)
      except queue.Empty:
       if time.monotonic()-lastRead>1:
        lastRead=time.monotonic()
        try:
         with progress.open('rb') as log:
          log.seek(max(0,progress.stat().st_size-1536))
          values=re.findall(rb'frame=(\d+)',log.read())
         if values and int(values[-1])>reported:
          reported=int(values[-1])
          report(label,max(0,runStart+reported-count))
        except OSError:pass
       continue
      if line is None:break
      if not line.strip():continue
      path=root/(prefix+'%04d.mp4'%len(new))
      n=samples526(path)
      if not path.is_file() or not 0<n<=120 or count+n>stop:raise ValueError('Trecho de prévia inválido.')
      parts.append((path,n));new.append((path,n))
      count+=n;done+=n;report(label)
      if count<len(ids) and n==120:publish()
     rc=proc.wait()
     if decoder and (decoder.wait() or count!=stop):raise ValueError("Falha na composição digital. Confira os arquivos.")
     if hw and (rc or count!=stop):raise RetryCPU([row.tolist() for row in seq])
     if pair and count!=stop:raise ValueError('Confira a duração do vídeo do celular e a sincronia.')
     if rc or count!=stop:raise ValueError('Falha na prévia de '+original.name)
     if extra is not None:
      stats['ids'][j][covered+runStart:covered+stop]=selected
      for k in range(first,limit):keys[k]=cachekey(np.asarray(selected[(k-first)*120:(k-first+1)*120]),total-startDone-120*k)
     for k,(path,n) in enumerate(new,first):
      store(keys[k],[(path,n)],len(blocks[k]))
      if n!=len(blocks[k]):break
    finally:
     if proc.poll() is None:proc.kill();proc.wait()
     if decoder:
      if decoder.poll() is None:decoder.kill();decoder.wait()
      bridge.join()
     reader.join();proc.stdout.close()
   stats['segments'].append(count+covered);offset+=spans[j]
   if j<len(files)-1:publish()
  check();notify(99,'Finalizando a prévia rápida…')
  tmp=root/'preview.mp4';mux(tmp);check();tmp.rename(out)
 stats['cachedFrames']=hits
 record(stats,f'Prévia {w}p · {hits/30:.1f} s reutilizados · montagem {time.monotonic()-started:.1f} s')
 return out,done

class RetryCPU(Exception):pass

def export(files,folder,*args,render_gpu=False,**kw):
 stats=kw.get('stats')
 if stats and stats.get('auto600') and (kw.get('quality','full')=='full' or stats.get('seconds601',3)>3) and kw.get('opening545') in OPENINGS546:
  with tempfile.TemporaryFile() as stream:
   stats['_headFile601']=stream
   try:return render601(files,folder,*args,render_gpu=render_gpu,**kw)
   finally:
    stats.pop('_headFile601',None)
    if isinstance(stats.get('frames545'),Head601):stats.pop('frames545')
 return render601(files,folder,*args,render_gpu=render_gpu,**kw)

def render601(files,folder,*args,render_gpu=False,**kw):
 if render_gpu:
  try:return _export(files,folder,*args,render_gpu=True,**kw)
  except RetryCPU as exc:
   check()
   # Discard the entire partial render, including any frames emitted before failure.
   record(kw.get('stats'),'Falha durante a montagem · repetindo na CPU')
   if kw.get('stats') is not None:kw['stats'].update(renderFallback=True,renderQSV=False)
   kw['frame_plan']=exc.args[0]
 return _export(files,folder,*args,**kw)

def _export(files,folder,seconds=59,ending=4,mode='motion',fit='center',audio=None,quality='full',notify=lambda a,b:None,stats=None,cuts=None,durations=None,strength="off",frame_plan=None,identities=None,resolve=None,gpu=False,captions=None,render_gpu=False,opening545="off"):
 if not files:raise ValueError('Adicione pelo menos um vídeo.')
 if not folder.is_dir():raise ValueError('Escolha uma pasta para o resultado.')
 cuts=cuts or {};durations=durations or [0]*len(files)
 if stats is None:stats={}
 for name in ('frames545','ready604','store604','head601','noDetail601'):stats.pop(name,None)
 smart=opening545 in OPENINGS546
 pairs=stats['pairs531']=dict(stats.get('pairs531',{}))
 for name,pair in list(pairs.items()):pairs[name]=dict(pair,phoneCrop=cuts.get(Path(pair['path'])),version538=1)
 origins=[0]*len(files)
 scores=[None]*len(files)
 # Work backwards in cloud mode so the first clip is still available for rendering.
 order=list(range(len(files))) if frame_plan is None else []
 if resolve and getattr(resolve,'remote',False):order.reverse()
 started=time.monotonic()
 elapsed=0
 def timed(a,b,phase,pos,limit):
  if hasattr(notify,'estimate'):b+=notify.estimate(phase,pos,limit)
  notify(a,b)
 for k,j in enumerate(order):
  f=files[j]
  def note(t):timed(int(40*(elapsed+min(t,durations[j]))/sum(durations)) if min(durations)>0 else int(40*k/len(files)),f'Analisando {k+1}/{len(files)} · {f.name} · {t}s lidos','análise',elapsed+min(t,durations[j]),sum(durations) if min(durations)>0 else 0)
  pair=pairs.get(str(f))
  note(0)
  shared=stats.get('compare546')
  if shared is not None and j in shared['scans']:scores[j]=shared['scans'][j]
  else:scores[j]=scan_cached(f,note,cuts.get(f,'whole' if pair else fit),mode,strength,identities[j] if identities else None,stats,resolve,gpu)
  if shared is not None:shared['scans'][j]=scores[j]
  if mode=='motion' and stats.get('auto600'):
   stats['filtered600']=stats.get('filtered600',0)+int(np.count_nonzero(scores[j]==0))
  tail=(stats or {}).get('tails533',{}).get(str(f))
  if tail is not None:
   stride=5 if mode=='pauses' else 15
   lo=int(np.ceil(tail*30/stride))
   scores[j]=scores[j][lo:]
   if len(scores[j])<2:raise ValueError('Trecho exclusivo da mesa muito curto. Desmarque a opção.')
   origins[j]=lo*stride
  if pair:
   stride=5 if mode=='pauses' else 15
   lo=int(np.ceil(pair['begin']*30/stride));hi=int(pair['end']*30/stride)
   scores[j]=scores[j][lo:hi]
   if len(scores[j])<2:raise ValueError('Gravação muito curta entre os sinais.')
   origins[j]=lo*stride
  native=stats.get('native545')
  if (smart and native and not native.exists() and not stats.get('art534') and j==len(files)-1
      and f in getattr(resolve,'paths',{}) and f!=files[0] and tail is None):
   # Use the temporary download before the resolver releases it.
   crop=framing(cuts.get(f,'whole' if pair else fit))
   last=origins[j]+((len(scores[j])+1)*5 if mode=='pauses' else len(scores[j])*15)-1
   best=None
   for at in (last-3,last-24,last-58,last-98):
    if at<origins[j]:continue
    try:
     rgb=source545(resolve.paths[f],at,crop)
     rank=assess545(rgb,bool(pair))
     if rank:
      value=rank[0]+(2 if subject549(rgb) is not None else 0)+max(0,1-(last-3-at)/60)
      if not best or value>best[0]:best=(value,at,rgb)
    except (OSError,sp.SubprocessError,ValueError):continue
   if best:cache545(native,best[1],best[2])
   best=rgb=None
  elapsed+=durations[j]
 if smart and order:origins[0]+=rhythm545(scores,mode) or 0
 if order:record(stats,f'Análise com acesso aos arquivos {time.monotonic()-started:.1f} s')
 started=time.monotonic()
 if frame_plan is not None:
  seq=[np.asarray(row,dtype=int) for row in frame_plan]
  if len(seq)!=len(files) or not any(map(len,seq)):raise ValueError('Gere outra prévia.')
 elif mode=="pauses":
  seq,ncuts,removed=pause_plan(scores,seconds,ending)
  if stats is not None:stats.update(cuts=ncuts,removed=removed/30)
 else:seq=plan(scores,seconds,ending,mode)
 if any(origins):seq=[a+start for a,start in zip(seq,origins)]
 if stats is not None:stats.update(fresh537=frame_plan is None,segments=[],ids=[a.tolist() for a in seq])
 if smart and order:
  capacity=(len(scores[-1])+1)*5 if mode=='pauses' else len(scores[-1])*15
  stats['tail545']=min(ending*30,capacity//2,(seconds*10 if mode=='pauses' else sum(map(len,seq))//3))
 del scores
 total=sum(map(len,seq));done=0
 art=(stats or {}).get('art534')
 end=min(ending*30,total//3) if art or pairs else 0
 if stats is not None:
  if 'clock534' in stats and len(stats['clock534']['left'])==total:end=stats['clock534']['end']
  elif end:stats['clock534']=dict(end=end,left=list(range(total,0,-1)))
  stats['end534']=end
 if smart:
  moments545(files,seq,cuts,fit,stats,resolve,draft604(stats) if quality=='preview' else 1080,ending,OPENINGS546.index(opening545))
 if smart and stats.get('auto600') and total>=180:
  motion601(files,seq,cuts,fit,stats,resolve,draft604(stats) if quality=='preview' else 1080,OPENINGS546.index(opening545))
  if quality=='full' and stats.get('head601') and not stats.get('noDetail601'):
   overlay=stats['frames545']
   lefts=stats['clock534']['left']
   values=[overlay.pop(total-i) for i in range(stats['head601'])]
   overlay.update(zip(lefts,values))
 frames=stats.get('frames545',{})
 if stats.get('ready604'):frames[total]=b''
 if frames and frame_plan is None:retain545(seq,stats)
 elif frames and (stats.get('head601',0)>90 or (stats.get('impact900') or {}).get('story905')) and not stats.get('noDetail601') and 'compare546' not in stats:
  # Rebuild from the same selected frames, keeping the ending and the voice clock.
  clock=stats['clock534']
  if clock.get('reserved603')!=stats['head601']:
   retain545(seq,stats)
 if frames and stats.get('head601') and not stats.get('noDetail601'):
  stats['clock534']['reserved603']=stats['head601']
 if 'compare546' not in stats and (stats.get('auto600') or stats.get('clock534',{}).get('crop600')):
  cuts=prepare600(files,seq,stats,cuts,fit,resolve,frame_plan)
 clock=(stats or {}).get('clock534',{}).get('left')
 # Decode time depends on the distance to the last selected source frame.
 spans=[int(row[-1])+1 if len(row) else 0 for row in seq]
 span=sum(spans);offset=0
 base=0 if frame_plan is not None else 40
 if 'compare546' in stats:
  if total<180 or total not in frames:
   raise ValueError('Sem detalhes seguros para comparar. Confira o enquadramento e use ao menos 6 s de montagem.')
  if stats.get('head601'):
   n=stats['head601']
   return encode604(folder,frames,total,n,stats)
  # Keep the full cut plan until now. Only the first 90 frames enter the decoder.
  prefix=[];left=90
  for row in seq:
   prefix.append(row[:left]);left-=len(prefix[-1])
  shared=stats['compare546']
  prefixKey=tuple(tuple(row) for row in prefix)
  if prefixKey in shared['process']:
   return replace546(shared['process'][prefixKey],folder,frames,total)
  stats.update(frames545={90-i:frames[total-i] for i in range(54)},end534=0)
  out,count=preview526(files,prefix,folder,fit,cuts,None,stats,resolve,identities,False,timed,notify,base,started)
  if count!=90:raise ValueError('Não foi possível completar os três segundos da amostra.')
  shared['process'][prefixKey]=out
  return out,count
 if quality=='preview':
  return preview526(files,seq,folder,fit,cuts,audio,stats,resolve,identities,render_gpu,timed,notify,base,started)
 W,H=1080,1920
 still=ending701(stats,W,end) if end and art else None
 out=folder/('Desenho_'+('Previa_' if W==720 else '')+time.strftime('%Y%m%d_%H%M%S')+'.mp4')
 with tempfile.TemporaryDirectory(dir=folder) as d:
  tmp=Path(d)/'video.mp4';log=Path(d)/'processo.log'
  with log.open('wb') as err:
   args=['-v','error','-f','rawvideo','-pix_fmt','yuv420p','-s',f'{W}x{H}','-r',30,'-i','pipe:0']
   if audio:args+=['-i',audio,'-map','0:v','-map','1:a:0','-af','apad','-shortest','-c:a','aac','-b:a','192k']
   else:args+=['-an']
   args+=['-c:v','libx264','-threads',4,'-preset','veryfast','-crf',14 if W==1080 else 21,'-pix_fmt','yuv420p','-movflags','+faststart',tmp]
   if captions:
    (Path(d)/'texto.ass').write_text(captions,encoding='utf-8-sig')
    args[-1]=tmp.resolve()
    if audio:args[args.index(audio)]=Path(audio).resolve()
    args[-1:-1]=['-vf','ass=texto.ass']
   enc=launch(args,stdin=sp.PIPE,stderr=err,cwd=d if captions else None)
   data=bytearray(W*H*3//2)
   try:
    for j,(f,ids) in enumerate(zip(files,seq)):
     check()
     if not len(ids):
      if stats is not None:stats["segments"].append(0)
      continue
     pair=pairs.get(str(f))
     crop=framing(cuts.get(f,'whole' if pair else fit))
     if resolve:
      original=f;f=resolve(f)
      if pair and hasattr(resolve,'paired533'):pair=resolve.paired533(original,pair)
     hw=choose_device(f,stats) if render_gpu and not pair else ''
     if render_gpu and not hw and stats is not None:stats['renderFallback']=True
     # Select on the original timeline before transferring frames or scaling.
     vf="setpts=PTS-STARTPTS,fps=30,select='"+expr(ids)+"',"+(DOWNLOAD if hw else '')+crop+f'scale={W}:{H}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,format=yuv420p'
     script=Path(d)/'select.txt';script.write_text(vf,encoding='ascii')
     threads=decode_threads()
     label=hw or f'CPU ({threads})'
     mb=free_mb()
     record(stats,f'Gravação {j+1} · {label}'+(f' · {mb} MB livres' if mb is not None else ''))
     def report(pos):
      timed(base+int((98-base)*pos/span),f'Montando vídeo {j+1}/{len(files)} · {done/30:.1f}s prontos · '+label,'montagem',pos,span)
     report(offset)
     expanded,extra=candidates537(ids,pair and frame_plan is None)
     inputs=paired531(pair,f,script,expanded,crop,W,threads) if pair else [*(hardware(hw) if hw else []),'-threads',threads,'-filter_threads',2,'-i',f,'-map','0:v:0','-an','-filter_script:v',script]
     dec=launch(['-v','error',*inputs,'-frames:v',len(expanded),'-fps_mode','passthrough','-threads:v',1,'-f','rawvideo','-'],stdout=sp.PIPE,stderr=err)
     try:
      compose=Compose534(W,pair,still,end)
      size=compose.inputSize;count=0
      if len(data)!=size:data=bytearray(size)
      while count<len(ids):
       check()
       if extra is not None:
        chosen=read537(dec.stdout,compose,extra,count,stats['ids'][j])
        if chosen is None:break
       elif dec.stdout.readinto(data)!=size:break
       else:chosen=data
       left=clock[done] if clock else total-done
       buf=compose(chosen,left) if pair or still else data
       enc.stdin.write(frames.get(left,buf));count+=1;done+=1
       if count%6==1:report(offset+int(ids[count-1])+1)
      if stats is not None:stats["segments"].append(count)
      rc=dec.wait()
      if hw and (rc or count!=len(ids)):raise RetryCPU([row.tolist() for row in seq])
      if pair and count!=len(ids):raise ValueError('Celular incompleto ou ilegível. Confira a sincronia.')
      if rc or count<1:raise ValueError('Falha no processamento de '+f.name)
      offset+=spans[j];report(offset)
     finally:
      if dec.poll() is None:dec.kill();dec.wait()
    notify(99,'Finalizando o arquivo MP4…')
    enc.stdin.close()
    if enc.wait() or not tmp.stat().st_size:raise ValueError('Erro na exportação. Verifique o espaço e a faixa de áudio.')
    check()
   finally:
    if enc.poll() is None:enc.kill();enc.wait()
  if out.exists():raise ValueError('Já existe um vídeo com esse nome. Tente novamente.')
  tmp.rename(out)
 record(stats,f'Montagem com acesso aos arquivos {time.monotonic()-started:.1f} s')
 return out,done


def replace546(base,folder,frames,total):
 # The process already has the same frame IDs and synchronized camera.
 import secrets
 dest=folder/(secrets.token_hex(10)+'.mp4')
 args=['-v','error','-f','rawvideo','-pix_fmt','yuv420p','-s','360x640','-r',30,'-i','pipe:0','-threads',1,'-i',base,
       '-filter_complex_threads',1,'-filter_complex','[0:v]setsar=1[a];[1:v]trim=start_frame=54,setpts=PTS-STARTPTS,setsar=1[b];[a][b]concat=n=2:v=1:a=0',
       '-an','-frames:v',90,'-r',30,'-c:v','libx264','-threads:v',2,'-preset','ultrafast','-crf',20,'-movflags','+faststart',dest]
 proc=launch(args,stdin=sp.PIPE,stderr=sp.DEVNULL)
 try:
  for i in range(54):
   check();proc.stdin.write(frames[total-i])
  proc.stdin.close()
  if proc.wait(timeout=20) or samples526(dest)!=90:raise ValueError('Amostra incompleta. Tente novamente.')
 finally:
  if proc.poll() is None:proc.kill();proc.wait()
 return dest,90
