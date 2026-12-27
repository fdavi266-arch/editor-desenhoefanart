const assert=require('node:assert/strict')
const html=require('node:fs').readFileSync('index.html','utf8')
class Element {
 constructor(){this.children=[];this.open=true;this.value='auto';this.selectedOptions=[{textContent:'Automática'}]}
 append(...args){this.children.push(...args)}
 querySelectorAll(){return this.children.map(c=>c.children[1])}
 replaceChildren(){this.children=[]}
 setAttribute(){}
 pause(){this.paused=true}
 load(){}
 checkValidity(){return true}
 removeAttribute(){}
 close(){this.open=false;this.onclose()}
}
const ids={},el=id=>ids[id]??=new Element(),calls=[]
const action=new Function('el','document','location','send',`
let aiState={},pending=false,capValid=false,dirty=false,activeId='a',peekData={files:['f'],meta:[{}]},screenPlayer=el('player')
`+html.slice(html.indexOf('const names546='),html.indexOf('function openPeek()'))+';return {compare546,update546}')(el,{createElement:()=>new Element()},{pathname:'/app'},(...args)=>calls.push(args))
action.compare546(0)
action.update546({busy:true,progress:40})
assert.equal(el('progress546').value,40)
const d={busy:false,compare546:'abc',taskLabel:'Aberturas'}
action.update546(d)
const cards=el('options546').children
assert.equal(cards.length,3)
assert.equal(cards[2].children[1].src,'/app/open546/abc/2')
cards[1].children[1].onplay()
assert.ok(cards[0].children[1].paused)
el('more546').onclick()
assert.equal(calls.at(-1)[1].batch,1)
action.update546(d)
el('options546').children[2].children[2].onclick()
assert.equal(el('opening545').value,'more3')
assert.equal(calls.at(-1)[0],'save')
assert.equal(el('options546').children.length,0)
console.log('Comparison, playback, second set and selection OK')
