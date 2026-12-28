const assert=require('node:assert/strict'),html=require('fs').readFileSync('index.html','utf8')
const elements={},el=id=>elements[id]??={}
const guide=new Function('el','const pending540=false;'+html.slice(html.indexOf('function guide600('),html.indexOf('function projectPanel('))+';return guide600')(el)
const d={files:[],projects:[{id:'p'}],current:'p',ai:{},studio:{}}
function check(label){guide(d);assert.equal(el('next600').textContent,label)}
check('Adicionar vídeos')
d.digital528=true;check('Gravar desenho')
d.files=['Tela_1.mp4'];check('Gerar prévia')
d.digital528=false;check('Abrir modo digital')
d.digital528=true;d.ai.previewID='id';check('Revisar prévia')
d.ai.review600={samples:118,coverage:65,warnings:[]};check('Adicionar narração')
d.audio='voice.wav';check('Conferir áudio')
d.ai.review600.voiceEnd=56;d.ai.script='Teste';check('Sincronizar legendas')
d.studio.valid=true;check('Exportar 1080p')
d.projects[0].final600=true;d.ready=true;check('Revisar limpeza')
d.record528=true;guide(d);assert.ok(el('guide600').hidden)
console.log('Guide, modes, review, audio, captions and export OK')
