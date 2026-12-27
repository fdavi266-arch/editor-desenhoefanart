const assert=require('node:assert/strict')
const html=require('node:fs').readFileSync('index.html','utf8')
const nodes={},el=id=>nodes[id]??={style:{}}
let tick,delay
const setTimeout=(cb,ms)=>{tick=cb;delay=ms;return 1},clearTimeout=()=>{tick=null}
const status544=new Function('el','setTimeout','clearTimeout',html.slice(html.indexOf('const brief544='),html.indexOf('async function send('))+';return status544')(el,setTimeout,clearTimeout)
const d={msg:'Projeto salvo neste PC.'}
status544(d,'save');const first=tick
assert.equal(delay,4000)
status544(d,'state');assert.equal(tick,first)
tick();status544(d,'state');assert.equal(el('status').hidden,true)
status544(d,'save');assert.equal(el('status').hidden,false)
status544({...d,ready:true},'save');tick();assert.equal(el('msg').hidden,true);assert.equal(el('status').hidden,false)
for(const state of [{msg:'Falha ao salvar o projeto. Mantenha os originais.'},{...d,busy:true},{msg:'Confira o MP4 final.'}]){
 status544(state,'state');assert.equal(tick,null);assert.equal(el('msg').hidden,false);assert.equal(el('status').hidden,false)
}
const events={},button={querySelector:()=>null,removeAttribute(){},getAttribute:()=> 'Edição',addEventListener:(k,f)=>events[k]=f,getBoundingClientRect:()=>({left:10,top:70,right:70,height:60,width:60}),matches:()=>true}
Object.assign(el('rail'),{querySelectorAll:()=>[button],addEventListener(){}})
Object.assign(el('hint544'),{offsetHeight:30,offsetWidth:70})
new Function('el','window','innerWidth','innerHeight',html.slice(html.indexOf('function railHints544'),html.indexOf('function toggleRail')))(el,{addEventListener(){}},1350,910)
events.pointerenter({pointerType:'mouse'});assert.equal(el('hint544').textContent,'Edição');assert.equal(el('hint544').style.left,'80px')
events.pointerleave();assert.equal(el('hint544').hidden,true)
events.focus();assert.equal(el('hint544').hidden,false)
events.blur();assert.equal(el('hint544').hidden,true)
console.log('Notices, playback actions, mouse and keyboard hints OK')

button.querySelector=()=>({getClientRects:()=>[{}]})
events.pointerenter({pointerType:'mouse'})
assert.equal(el('hint544').hidden,true)
const track={cues:[],addCue(x){this.cues.push(x)}}
const v={clientWidth:360,clientHeight:640,addTextTrack:()=>track,style:{setProperty(){}}}
el('capOn').checked=true
const captions=new Function('el','VTTCue','const tracks523=new Map(),capValid=true,burned=false,impact545={0:[72,"Um detalhe",1]};'+html.slice(html.indexOf('function captions523('),html.indexOf('function showCaption('))+';return captions523')(el,class{constructor(a,b,text){Object.assign(this,{a,b,text})}})
captions(v,[[0,4,'Um detalhe',1100,0]],false,.05,'white')
assert.equal(track.cues.length,2)
assert.equal(track.cues[0].b,3)
assert.ok(track.cues[0].text.includes('<c.key545>detalhe</c>'))
assert.equal(track.cues[1].text,'Um detalhe')
console.log('Expanded sidebar and synchronized caption highlights OK')
