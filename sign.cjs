const fs=require('node:fs'), c=require('node:crypto');
const version=fs.readFileSync('VERSION','utf8').trim();
if(!/^\d{1,5}\.\d{1,5}\.\d{1,5}$/.test(version)) throw Error('Versão inválida');
const seed=process.env.EDITOR_SEED||'';
if(!/^[a-f0-9]{64}$/.test(seed)) throw Error('Configure EDITOR_SEED');
const key=c.createPrivateKey({key:Buffer.from('302e020100300506032b657004220420'+seed,'hex'),format:'der',type:'pkcs8'});
const files={};
fs.mkdirSync('out');
for(const name of ['editor.py','engine.py','index.html']){
 const data=fs.readFileSync(name);
 if(!data.length||data.length>1048576) throw Error('Tamanho inválido');
 files[name]=c.createHash('sha256').update(data).digest('hex');
 fs.writeFileSync('out/'+name+'.txt',data);
}
const manifest={files,product:'desenhoefanart-win-x64-1',version};
const payload=Buffer.from(JSON.stringify(manifest));
const signature=c.sign(null,payload,key);
if(!c.verify(null,payload,c.createPublicKey(key),signature)) throw Error('Assinatura inválida');
fs.writeFileSync('out/editor.json',JSON.stringify({manifest,signature:signature.toString('hex')}));
console.log('Chave pública do canal',c.createPublicKey(key).export({format:'jwk'}).x && Buffer.from(c.createPublicKey(key).export({format:'jwk'}).x,'base64url').toString('hex'));
