const fs=require('node:fs'),assert=require('node:assert/strict')
const s=fs.readFileSync('index.html','utf8')
const nodes={},activeId='p',el=id=>nodes[id]??={value:50,checked:true,style:{},close(){},showModal(){}}
const Image=class { constructor(){this.naturalWidth=500;this.naturalHeight=900} }
const screenPlayer=el('film'),tracks523=new WeakMap(),capValid=true,burned=false,lines524=[],impact545={},studioData=()=>({cues:[[0,1,'a'],[4,8,'b'],[9,10,'c']]}),intro601=()=>({seconds:6})
const location={pathname:'/app'},document={querySelectorAll:()=>[el('option')]}
let saved
function send(op,d){saved=d}
class VTTCue{constructor(a,b,t){Object.assign(this,{a,b,t})}}
for(const v of [el('film'),el('option')]){
 v.clientWidth=270;v.clientHeight=480;v.style.setProperty=()=>{}
 v.addTextTrack=()=>({cues:[],addCue(c){this.cues.push(c)},removeCue(c){this.cues.splice(this.cues.indexOf(c),1)}})
}
const c=el('detail609')
c.getContext=()=>new Proxy({},{get(){return ()=>{}}})
c.getBoundingClientRect=()=>({width:250,height:450,left:20,top:10})
for(let i=0;i<3;i++)el('crop700'+i).getContext=c.getContext
eval(s.slice(s.indexOf('let config609='),s.indexOf("for(const video of [screenPlayer,el('film')]){",s.indexOf('function showCaption()')))+`
open609();image609.onload()
c.setPointerCapture=()=>{}
for(let i=0;i<4;i++)c.onpointerdown({currentTarget:c,clientX:45+i*50,clientY:235})
c.onpointerdown({currentTarget:c,clientX:95,clientY:235})
c.onpointermove({currentTarget:c,clientX:120,clientY:100})
c.onlostpointercapture()
c.onwheel({preventDefault(){},deltaY:-1})
assert.deepEqual(bounds700({naturalWidth:3000,naturalHeight:4000},.5,.5,3),[1130,1344,738,1312])
save609();showCaption()`)
assert.deepEqual(saved.zooms,[3,3.2,3])
assert.deepEqual(saved.points,[[.1,.5],[.4,.2],[.5,.5]])
assert.deepEqual(tracks523.get(el('option')).track.cues.map(c=>[c.a,c.b]),[[0,1],[4,6]])
assert.equal(tracks523.get(el('film')).track.cues.length,3)
console.log('Photo UI and captions after three seconds OK')
