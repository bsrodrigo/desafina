import{avatares,coresAv}from'./avatares.js';
const $=i=>document.getElementById(i),espera=ms=>new Promise(r=>setTimeout(r,ms)),calmo=matchMedia('(prefers-reduced-motion:reduce)').matches;
const guarda={ler(k){try{return localStorage.getItem('desafina.'+k)}catch{return null}},por(k,v){try{localStorage.setItem('desafina.'+k,v)}catch{}}};
const mostrar=i=>{for(const m of document.querySelectorAll('main'))m.hidden=m.id!=i};
const desenho=i=>`<svg viewBox="0 0 100 100" aria-hidden="true">${avatares[i][1]}</svg>`;

// --- o QR: 1.enderecos.porta.apelido.chave.marca. Fica no celular, para voltar sem ler de novo
const ler=s=>{const p=String(s||'').replace(/^#/,'').split('.');if(p[0]!='1'||p.length!=6||!/^([0-9a-f]{8}_?)+$/.test(p[1])||!/^[\w-]{43}$/.test(p[5]))return null;
 return{ips:p[1].split('_').map(h=>[0,2,4,6].map(i=>parseInt(h.slice(i,i+2),16)).join('.')),porta:+p[2],apelido:p[3],chave:p[4],marca:[...atob(p[5].replace(/-/g,'+').replace(/_/g,'/'))].map(c=>c.charCodeAt().toString(16).padStart(2,'0').toUpperCase()).join(':')}};
let convite=location.hash;if(ler(convite)){guarda.por('convite',convite);history.replaceState(null,'',location.pathname)}else convite=guarda.ler('convite');
const pc=()=>ler(convite);
let id=guarda.ler('id');if(!id){id=[...crypto.getRandomValues(new Uint8Array(6))].map(x=>x.toString(16).padStart(2,'0')).join('');guarda.por('id',id)}
let nome=guarda.ler('nome')||'',av=Math.min(avatares.length-1,Math.max(0,+(guarda.ler('av')??Math.floor(Math.random()*avatares.length))));

// --- quem vai cantar
const vestir=()=>{document.documentElement.style.setProperty('--c',coresAv[av]);$('cara').innerHTML=$('cantor').innerHTML=desenho(av);for(const b of $('avs').children)b.setAttribute('aria-checked',+b.dataset.a==av)};
$('avs').innerHTML=avatares.map((a,i)=>`<button type="button" role="radio" data-a="${i}" aria-label="${a[0]}">${desenho(i)}</button>`).join('');
$('avs').onclick=e=>{const b=e.target.closest('[data-a]');if(b){av=+b.dataset.a;vestir()}};
$('nome').value=nome;vestir();
$('ficha').onsubmit=async e=>{e.preventDefault();const n=$('nome').value.trim().replace(/\s+/g,' ');if(!n){$('nome').focus();return}nome=n;guarda.por('nome',nome);guarda.por('av',av);$('quem').textContent=nome;$('nome').blur();
 $('virar').disabled=true;try{await ligarMic()}catch(x){semMic(x);return}finally{$('virar').disabled=false}mostrar('palco');acordado();if(ligado)ola();else conectar()};
$('trocar').onclick=()=>mostrar('entrar');

// --- o microfone, sem os tratamentos do celular: eles atrasam e estragam a voz cantada
let ctx=null,fluxo=null,mudo=false,nivel=0,vivo=0;
const trabalho=`registerProcessor('voz',class extends AudioWorkletProcessor{constructor(){super();this.b=new Int16Array(256);this.i=0;this.s=0}process(e,s){const c=e[0][0];if(!c)return true;for(let k=0;k<c.length;k++){const v=Math.max(-1,Math.min(1,c[k]));this.s+=v*v;this.b[this.i++]=v*32767;if(this.i==256){const b=this.b.slice();this.port.postMessage({b,n:Math.sqrt(this.s/256)},[b.buffer]);this.i=0;this.s=0}}return true}})`;
const ligarMic=async()=>{if(fluxo?.getAudioTracks()[0]?.readyState=='live'&&ctx?.state=='running')return;desligarMic();
 const AC=window.AudioContext||window.webkitAudioContext;const c=new AC({latencyHint:'interactive',sampleRate:48000});ctx=c;const acorda=c.resume();
 fluxo=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:false,autoGainControl:false,channelCount:1,latency:0}});await acorda;
 const u=URL.createObjectURL(new Blob([trabalho],{type:'text/javascript'}));await c.audioWorklet.addModule(u);URL.revokeObjectURL(u);
 let fonte;try{fonte=c.createMediaStreamSource(fluxo)}catch{await c.close();ctx=new AC({latencyHint:'interactive'});await ctx.resume();const u2=URL.createObjectURL(new Blob([trabalho],{type:'text/javascript'}));await ctx.audioWorklet.addModule(u2);fonte=ctx.createMediaStreamSource(fluxo)}
 const w=new AudioWorkletNode(ctx,'voz'),z=ctx.createGain();z.gain.value=0;fonte.connect(w).connect(z).connect(ctx.destination);w.port.onmessage=e=>mandarVoz(e.data);
 fluxo.getAudioTracks()[0].onended=()=>{if(!$('palco').hidden)estado('O microfone parou. Toque aqui pra voltar.',true)};
 ctx.onstatechange=()=>{if(ctx.state!='running'&&!$('palco').hidden&&document.visibilityState=='visible')estado('O microfone parou. Toque aqui pra voltar.',true)}};
const desligarMic=()=>{fluxo?.getTracks().forEach(t=>t.stop());try{ctx?.close()}catch{}ctx=fluxo=null};
const semMic=x=>{desligarMic();aviso('Preciso do microfone',x?.name=='NotAllowedError'?'<ol><li>Toque no ícone ao lado do endereço da página, lá em cima.</li><li>Em <b>Microfone</b>, escolha <b>Permitir</b>.</li><li>Volte aqui e tente de novo.</li></ol>':'<p>Não consegui abrir o microfone. Feche outros aplicativos que estejam usando ele, como uma ligação, e tente de novo.</p>','Tentar de novo',()=>mostrar('entrar'))};

// --- a ligacao com o PC, sem ninguem no meio: a resposta dele e montada aqui, com o que veio no QR
let con=null,voz=null,recados=null,ligado=false,seq=0,vez=0,tentou=0,eco=0,ouvi=0;
const resposta=p=>['v=0','o=- 1 1 IN IP4 127.0.0.1','s=-','t=0 0','a=ice-lite','a=group:BUNDLE 0','m=application 9 UDP/DTLS/SCTP webrtc-datachannel','c=IN IP4 0.0.0.0','a=mid:0','a=ice-ufrag:'+p.apelido,'a=ice-pwd:'+p.chave,'a=fingerprint:sha-256 '+p.marca,'a=setup:passive','a=sctp-port:5000','a=max-message-size:262144',...p.ips.map((ip,i)=>`a=candidate:${i+1} 1 udp ${2130706431-i*256} ${ip} ${p.porta} typ host`),'a=end-of-candidates',''].join('\r\n');
const conectar=async()=>{const p=pc();if(!p){semQR();return}const minha=++vez;con?.close();ligado=false;estado(tentou?'Procurando o computador de novo':'Procurando o computador');
 const c=con=new RTCPeerConnection();voz=c.createDataChannel('voz',{ordered:false,maxRetransmits:0});recados=c.createDataChannel('recados');voz.binaryType='arraybuffer';
 recados.onopen=()=>{if(minha!=vez)return;ligado=true;tentou=0;ouvi=performance.now();ola();estado('Conectado. Pode cantar!');dica()};
 recados.onmessage=e=>{let o;try{o=JSON.parse(e.data)}catch{return}ouvi=performance.now();if(o.k=='eco'){eco=performance.now()-o.t;dica()}else if(o.k=='tchau'){vez++;c.close();ligado=false;aviso('Você saiu da roda','<p>Quem está no computador tirou este celular. Pra voltar, toque aqui embaixo.</p>','Voltar a cantar',()=>{mostrar('palco');conectar()})}};
 recados.onclose=()=>{if(minha==vez)cair()};c.onconnectionstatechange=()=>{if(minha==vez&&/failed|closed/.test(c.connectionState))cair()};
 try{await c.setLocalDescription(await c.createOffer());await c.setRemoteDescription({type:'answer',sdp:resposta(p)})}catch(x){console.error(x);cair();return}
 await espera(9000);if(minha==vez&&!ligado)cair()};
const cair=async()=>{const minha=++vez;ligado=false;con?.close();tentou++;if(tentou==2&&!$('palco').hidden){naoAchei();return}estado('Procurando o computador de novo');await espera(1500);if(minha==vez&&!$('palco').hidden)conectar()};
const ola=()=>recados?.readyState=='open'&&recados.send(JSON.stringify({k:'ola',id,nome,av,taxa:ctx?.sampleRate||48000,mudo}));
const mandarVoz=({b,n})=>{vivo=performance.now();nivel=Math.max(nivel*.8,mudo?0:Math.min(1,Math.sqrt(n/.16)));if(voz?.readyState!='open'||voz.bufferedAmount>16e3)return;const x=new ArrayBuffer(4+b.length*2);new DataView(x).setUint32(0,seq++,true);if(!mudo)new Int16Array(x,4).set(b);try{voz.send(x)}catch{}};
setInterval(()=>{if(!ligado)return;if(performance.now()-ouvi>5000){cair();return}if(recados?.readyState=='open')recados.send(JSON.stringify({k:'eco',t:performance.now()}))},1000);

// --- a tela
const estado=(s,ruim=false)=>{$('estado').textContent=s;$('estado').classList.toggle('ruim',ruim)};
const dica=()=>{$('dica').textContent=!ligado?'':mudo?'Ninguém está te ouvindo agora.':eco>60?'O Wi-Fi está lento. Chegue mais perto do roteador.':'Segure o celular como um microfone, com a parte de baixo perto da boca.'};
const aviso=(t,h,b,f)=>{$('atit').textContent=t;$('atexto').innerHTML=h;$('abotao').hidden=!b;$('abotao').textContent=b||'';$('abotao').onclick=f;mostrar('aviso')};
const semQR=()=>aviso('Leia o QR do Desafina','<p>No computador, abra o Desafina, toque em <b>Cantar junto</b> e em <b>Entrar com o celular</b>. Aponte a câmera pro código que aparecer.</p>');
const naoAchei=()=>aviso('Não achei o computador','<ol><li>Confira se o Desafina está aberto no computador.</li><li>O celular precisa estar no <b>mesmo Wi-Fi</b> do computador, com os dados móveis desligados. Rede de visitantes não funciona.</li><li>Se o Windows perguntou sobre o firewall, clique em <b>Permitir</b>.</li></ol><p>Se mudou de casa ou de rede, leia o QR de novo.</p>','Tentar de novo',()=>{tentou=0;mostrar('palco');conectar()});
$('mudo').onclick=()=>{mudo=!mudo;$('mudo').classList.toggle('sim',mudo);$('mudo').textContent=mudo?'Voltar a cantar':'Silenciar';ola();dica()};
$('estado').onclick=async()=>{if(!$('estado').classList.contains('ruim'))return;try{await ligarMic();estado(ligado?'Conectado. Pode cantar!':'Procurando o computador');ola();if(!ligado)conectar()}catch(x){semMic(x)}};
// a tela apagada cala o microfone: pede para ficar acesa
let trava=null;const acordado=async()=>{try{trava=await navigator.wakeLock?.request('screen')}catch{}};
document.addEventListener('visibilitychange',async()=>{if(document.visibilityState!='visible'||$('palco').hidden)return;ouvi=performance.now();acordado();try{await ctx?.resume()}catch{}if(!ctx||ctx.state!='running'||fluxo?.getAudioTracks()[0]?.readyState!='live')estado('O microfone parou. Toque aqui pra voltar.',true);else if(!ligado)conectar()});
// a voz levanta uma onda na cor do avatar
const g=$('luz').getContext('2d');let alto=0;const onda=t=>{requestAnimationFrame(onda);const w=innerWidth,h=innerHeight,d=Math.min(2,devicePixelRatio||1),c=$('luz');if(c.width!=Math.round(w*d)||c.height!=Math.round(h*d)){c.width=Math.round(w*d);c.height=Math.round(h*d)}
 if(performance.now()-vivo>300)nivel*=.9;const palco=!$('palco').hidden;alto+=((palco?.2+nivel*.62:.12)-alto)*(calmo?.05:.18);g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,w,h);const cor=coresAv[av],y=h*(1-alto),s=t/1000,A=calmo?0:6+nivel*26;
 for(const[k,o]of[[1.6,.28],[1,1]]){g.globalAlpha=palco?o:o*.55;g.fillStyle=cor;g.beginPath();g.moveTo(0,h);for(let x=0;x<=w+8;x+=8)g.lineTo(x,y-(k>1?26:0)+Math.sin(x/w*5*k+s*1.7*k)*A+Math.sin(x/w*9+s*2.300)*A*.4);g.lineTo(w,h);g.fill()}
 g.globalAlpha=1;const v=g.createLinearGradient(0,y-40,0,h);v.addColorStop(0,'#070b1400');v.addColorStop(1,'#070b14e6');g.fillStyle=v;g.fillRect(0,y-60,w,h);if(palco&&!calmo)$('cantor').style.transform=`scale(${(1+nivel*.14).toFixed(3)}) rotate(${(Math.sin(s*3)*nivel*4).toFixed(2)}deg)`};
requestAnimationFrame(onda);
if(!window.RTCPeerConnection||!navigator.mediaDevices?.getUserMedia||!window.AudioWorkletNode)aviso('Este navegador não serve','<p>Abra o QR no Chrome, no Android, ou no Safari, no iPhone. Navegador de dentro de aplicativo, como o do Instagram, não deixa usar o microfone.</p>');else if(!pc())semQR();else mostrar('entrar');
