const fs=require('node:fs'),assert=require('node:assert/strict')
const source=fs.readFileSync('index.html','utf8')
const nodes={},activeId='kenshin',el=id=>nodes[id]??={value:100,checked:true,style:{},close(){},getContext(){return new Proxy({},{get(){return ()=>{}}})}}
let saved
function send(op,d){assert.equal(op,'finish701');saved=d}
eval(source.slice(source.indexOf('let config701='),source.indexOf('let config609='))+`
photo701={naturalWidth:800,naturalHeight:600}
job701={pid:activeId,art:'test.jpg'}
auto701=[.15,.1,.85,.9]
reset701()
const c=el('source701')
c.getBoundingClientRect=()=>({width:800,height:600,left:0,top:0})
c.setPointerCapture=()=>{}
c.onpointerdown({currentTarget:c,clientX:120,clientY:60})
c.onpointermove({currentTarget:c,clientX:240,clientY:120})
c.onlostpointercapture()
save701()
assert.deepEqual(saved.rect,[.3,.2,.85,.9])
reset701()
save701()
assert.equal(saved.rect,null)
`)
console.log('Manual bounds and automatic reset OK')
