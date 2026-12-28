const assert=require('node:assert/strict'),html=require('fs').readFileSync('index.html','utf8')
const elements={},el=id=>elements[id]??={}
const update=new Function('el',html.slice(html.indexOf('function warnings605('),html.indexOf('function projectPanel('))+';return warnings605')(el)
const d={files:[],projects:[{id:'p'}],current:'p',ai:{},studio:{}}
update(d);assert.ok(el('warnings605').hidden)
d.ai.review600={samples:118,warnings:['Margens grandes.','Margens grandes.']}
update(d);assert.equal(el('warnings605').textContent,'Margens grandes.')
d.record528=true;update(d);assert.ok(el('warnings605').hidden)
assert.ok(!html.includes('id="guide600"')&&!html.includes('id="next600"'))
assert.ok(html.slice(html.indexOf('<footer'),html.indexOf('</footer>')).includes('id="warnings605"'))
let active=true,blocked=false
const calls=[],peek={files:['desenho.mp4'],studio:{}}
el('desk').classList={contains:()=>active,toggle:(id,v)=>active=v}
el('digital541').setAttribute=()=>{}
const api=new Function('el','send','peekData','alert','jump',"const pending=false,activeId='p';"+html.slice(html.indexOf('function view540('),html.indexOf('function crop540('))+';return {view540,toggle541}')(el,(op,d)=>calls.push([op,d.enabled]),peek,()=>blocked=true,()=>{})
api.toggle541();assert.ok(active)
api.view540(false);assert.equal(el('modeLabel541').textContent,'Modo digital')
api.toggle541();api.view540(true);assert.equal(el('modeLabel541').textContent,'Modo tradicional')
peek.studio.digital=true;api.toggle541();assert.ok(blocked&&active)
assert.deepEqual(calls,[['digital528',false],['digital528',true]])
assert.ok(!html.slice(html.indexOf('function jump('),html.indexOf('function tile(')).includes('view540('))
