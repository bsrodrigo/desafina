import{avatares,coresAv}from'./avatares.js';
const $=i=>document.getElementById(i),espera=ms=>new Promise(r=>setTimeout(r,ms)),calmo=matchMedia('(prefers-reduced-motion:reduce)').matches;
const guarda={ler(k){try{return localStorage.getItem('desafina.'+k)}catch{return null}},por(k,v){try{localStorage.setItem('desafina.'+k,v)}catch{}}};
const mostrar=i=>{for(const m of document.querySelectorAll('main'))m.hidden=m.id!=i};
const desenho=(i,c)=>`<svg viewBox="0 0 100 100" aria-hidden="true">${c?avatares[i][1].replaceAll(coresAv[i],c):avatares[i][1]}</svg>`;
const seguro=s=>String(s).replace(/[&<>"]/g,c=>'&#'+c.charCodeAt()+';');

// --- o QR: 1.enderecos.porta.apelido.chave.marca. Fica no celular, para voltar sem ler de novo
const ler=s=>{const p=String(s||'').replace(/^#/,'').split('.');if(p[0]!='1'||p.length<6||!/^([0-9a-f]{8}_?)+$/.test(p[1])||!/^[\w-]{43}$/.test(p[5]))return null;
 let wifi='';try{if(p[6])wifi=new TextDecoder().decode(Uint8Array.from(atob(p[6].replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt()))}catch{}
 return{wifi,ips:p[1].split('_').map(h=>[0,2,4,6].map(i=>parseInt(h.slice(i,i+2),16)).join('.')),porta:+p[2],apelido:p[3],chave:p[4],marca:[...atob(p[5].replace(/-/g,'+').replace(/_/g,'/'))].map(c=>c.charCodeAt().toString(16).padStart(2,'0').toUpperCase()).join(':')}};
let convite=location.hash;if(ler(convite)){guarda.por('convite',convite);history.replaceState(null,'',location.pathname)}else convite=guarda.ler('convite');
const pc=()=>ler(convite);
let id=guarda.ler('id');if(!id){id=[...crypto.getRandomValues(new Uint8Array(6))].map(x=>x.toString(16).padStart(2,'0')).join('');guarda.por('id',id)}
const valida=n=>Math.min(avatares.length-1,Math.max(0,n||0)),sorteio=()=>Math.floor(Math.random()*avatares.length);
let nome=guarda.ler('nome')||'',escolheu=guarda.ler('av')!=null,av=valida(+(guarda.ler('av')??sorteio())),cor=guarda.ler('cor')||coresAv[av];if(!coresAv.includes(cor))cor=coresAv[av];
const matiz=h=>{const[r,g,b]=[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)/255),x=Math.max(r,g,b),n=Math.min(r,g,b),d=x-n;return d<.08?9:((x==r?(g-b)/d+6:x==g?(b-r)/d+2:(r-g)/d+4)%6)};
const paleta=[...coresAv].sort((a,b)=>matiz(a)-matiz(b)),nomesCor={'#ff7a1a':'Laranja','#ffd23f':'Amarelo','#3ea6ff':'Azul','#ff5c8a':'Rosa','#a3e635':'Limão','#2dd4bf':'Turquesa','#e8ecf6':'Branco','#ff4d4d':'Vermelho','#c98a4b':'Marrom','#c58bff':'Roxo','#34d27b':'Verde','#5b7cff':'Azul forte','#ffb3d1':'Rosa claro','#dcc4ff':'Lilás','#ff8f7a':'Coral','#8fdcff':'Azul claro','#e0356f':'Pink','#a8f0c6':'Verde claro'};

// --- quem vai cantar, sem repetir o nome, o avatar ou a cor de quem ja esta na roda
let gente=[],soube=false,antes=null,avisou=false;const liso=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').trim().toLowerCase(),corDe=p=>p.cor||coresAv[p.av];
const outros=()=>gente.filter(p=>p.id!=id),deQuem={av:a=>outros().find(p=>p.av==a),cor:c=>outros().find(p=>corDe(p)==c),nome:n=>outros().find(p=>liso(p.nome)==liso(n))};
const vestir=()=>{document.documentElement.style.setProperty('--c',cor);$('cara').innerHTML=$('cantor').innerHTML=desenho(av,cor);
 for(const b of $('avs').children){const u=deQuem.av(+b.dataset.a);b.setAttribute('aria-checked',+b.dataset.a==av);b.classList.toggle('usado',!!u);b.setAttribute('aria-label',avatares[b.dataset.a][0]+(u?', já é de '+u.nome:''))}
 for(const b of $('cores').children){const u=deQuem.cor(b.dataset.c);b.setAttribute('aria-checked',b.dataset.c==cor);b.classList.toggle('usado',!!u);b.setAttribute('aria-label',nomesCor[b.dataset.c]+(u?', já é de '+u.nome:''))}
 if(avisou||antes)repetido()};
const repetido=()=>{const n=$('nome').value,v=[n.trim()&&deQuem.nome(n),deQuem.av(av),deQuem.cor(cor)],o=['nome','avatar','cor'],por=new Map();v.forEach((p,i)=>p&&por.set(p,[...(por.get(p)||[]),o[i]]));
 const falta=v.some(Boolean),lista=a=>a.length<2?a[0]:a.slice(0,-1).join(', ')+' e '+a.at(-1);$('repetido').hidden=!falta;$('repetido').textContent=[...por].map(([p,q])=>`${p.nome} já está usando ${q.length>1?'esse '+lista(q):q[0]=='cor'?'essa cor':'esse '+q[0]}.`).join(' ')+(falta?' Escolha outro pra ninguém se confundir.':'');return falta};
$('avs').innerHTML=avatares.map((a,i)=>`<button type="button" role="radio" data-a="${i}">${desenho(i)}</button>`).join('');$('cores').innerHTML=paleta.map(c=>`<button type="button" role="radio" data-c="${c}" style="--k:${c}"></button>`).join('');
$('avs').onclick=e=>{const b=e.target.closest('[data-a]');if(!b)return;av=+b.dataset.a;escolheu=avisou=true;if(!deQuem.cor(coresAv[av]))cor=coresAv[av];vestir()};
$('cores').onclick=e=>{const b=e.target.closest('[data-c]');if(b){cor=b.dataset.c;escolheu=avisou=true;vestir()}};
$('nome').oninput=()=>{if(avisou||antes)repetido()};$('nome').onblur=()=>{if($('nome').value.trim()){avisou=true;repetido()}};
const chegouGente=l=>{gente=l;soube=true;if(!escolheu&&!$('entrar').hidden){const livres=avatares.map((_,i)=>i).filter(i=>!deQuem.av(i)&&!deQuem.cor(coresAv[i]));if(!livres.includes(av)&&livres.length){av=livres[Math.floor(Math.random()*livres.length)];cor=coresAv[av]}}vestir()};
$('nome').value=nome;
$('ficha').onsubmit=async e=>{e.preventDefault();const n=$('nome').value.trim().replace(/\s+/g,' ');if(!n){$('nome').focus();return}avisou=true;$('virar').disabled=true;for(let i=0;i<15&&!soube;i++)await espera(100);$('virar').disabled=false;if(repetido()){$('repetido').classList.remove('treme');void $('repetido').offsetWidth;$('repetido').classList.add('treme');return}
 nome=n;guarda.por('nome',nome);guarda.por('av',av);guarda.por('cor',cor);$('quem').textContent=nome;$('nome').blur();if(antes){antes=null;mostrar('palco');ola();return}
 $('virar').disabled=true;try{await ligarMic()}catch(x){semMic(x);return}finally{$('virar').disabled=false}dentro=true;mostrar('palco');acordado();if(ligado){ola();estado('Conectado');dica()}else conectar()};
$('eu').onclick=()=>{antes={nome,av,cor};$('etit').textContent='Seu jeito';$('nome').value=nome;$('virar').textContent='Salvar';$('desistir').hidden=false;$('porque').hidden=true;vestir();mostrar('entrar');scrollTo(0,0)};
$('desistir').onclick=()=>{({nome,av,cor}=antes);antes=null;vestir();$('repetido').hidden=true;mostrar('palco')};
const telaEntrar=()=>{antes=null;$('etit').textContent='Quem vai cantar?';$('virar').textContent='Virar microfone';$('desistir').hidden=true;$('porque').hidden=false;$('nome').value=nome;$('repetido').hidden=true;vestir();mostrar('entrar')};
$('sair').onclick=()=>{fecharMouse();vez++;dentro=false;if(recados?.readyState=='open')recados.send(JSON.stringify({k:'sair'}));const c=con;setTimeout(()=>c?.close(),300);ligado=false;desligarMic();trava?.release?.().catch(()=>{});aviso('Você saiu',`<p>Valeu, ${seguro(nome)}! O microfone deste celular está desligado.</p>`,'Voltar a cantar',()=>{tentou=0;telaEntrar();conectar()})};
// o volume da propria voz na caixa do PC. Quem mexe la, muda aqui tambem
let mexi=0;const verAuto=a=>{$('volauto').hidden=!a;$('volta').hidden=a};const verVol=v=>{$('vol').value=Math.round(v*100);$('voln').textContent=$('vol').value+'%'};
$('volta').onclick=()=>{mexi=0;verAuto(true);if(recados?.readyState=='open')recados.send(JSON.stringify({k:'vol',v:0,auto:true}))};$('vol').oninput=()=>{mexi=performance.now();verAuto(false);$('voln').textContent=$('vol').value+'%';if(recados?.readyState=='open')recados.send(JSON.stringify({k:'vol',v:$('vol').value/100}))};

// --- o microfone, sem os tratamentos do celular: eles atrasam e estragam a voz cantada
const PEDIDO={audio:{echoCancellation:false,noiseSuppression:false,autoGainControl:false,channelCount:1,latency:0}},parou=()=>{if(!$('palco').hidden)estado('O microfone parou. Toque aqui pra voltar.',true)};
let ctx=null,fluxo=null,mudo=false,nivel=0,vivo=0,foram=0,saiu=0;
const trabalho=`registerProcessor('voz',class extends AudioWorkletProcessor{constructor(){super();this.b=new Int16Array(256);this.i=0;this.s=0}process(e,s){const c=e[0][0];if(!c)return true;for(let k=0;k<c.length;k++){const v=Math.max(-1,Math.min(1,c[k]));this.s+=v*v;this.b[this.i++]=v*32767;if(this.i==256){const b=this.b.slice();this.port.postMessage({b,n:Math.sqrt(this.s/256)},[b.buffer]);this.i=0;this.s=0}}return true}})`;
// a voz sai por um trabalhador separado: assim o desenho da tela nao segura nenhum pacote, e o PC precisa de menos reserva
// cada pacote leva o pedaco de agora e uma copia do anterior: se o Wi-Fi perder um, o seguinte traz ele de volta. So com PC que entende (dobra)
const embala="(b,ant,n,calado)=>{const m=b.length,d=ant&&ant.length==m,x=new ArrayBuffer(4+m*(d?4:2));new DataView(x).setUint32(0,n+(d?2147483648:0),true);if(!calado)new Int16Array(x,4,m).set(b);if(d)new Int16Array(x,4+m*2,m).set(ant);return x}",embalar=(0,eval)(embala);let dobra=false,anterior=null;
const carteiro=`const embalar=${embala};let dobra=false,ant=null;let c=null,calado=true,s=0,pico=0,q=0,foi=0;const manda=(b,n)=>{pico=Math.max(pico,n);if(++q>=6){postMessage([pico,foi]);pico=0;q=0}if(!c||c.readyState!='open'||c.bufferedAmount>16e3)return;foi++;const t=dobra&&b.length>256?240:b.length;for(let i=0;i<b.length;i+=t){const p=b.subarray(i,i+t);try{c.send(embalar(p,dobra?ant:null,s++,calado))}catch{}ant=dobra?calado?new Int16Array(p.length):p:null}};
onmessage=async({data:d})=>{if(d.canal){c=d.canal;c.binaryType='arraybuffer';s=d.s||s}if(d.calado!=null)calado=d.calado;if(d.dobra!=null)dobra=d.dobra;if(d.v)manda(d.v,d.n);if(d.porta)d.porta.onmessage=e=>manda(e.data.b,e.data.n);
if(d.som){const l=d.som.getReader(),x=new Float32Array(4096);try{for(;;){const{value:a,done}=await l.read();if(done)return;const n=a.numberOfFrames,v=x.subarray(0,n);a.copyTo(v,{planeIndex:0,format:'f32-planar'});a.close();for(let i=0;i<n;i+=480){const p=v.subarray(i,i+480),b=new Int16Array(p.length);let z=0;for(let k=0;k<p.length;k++){const w=Math.max(-1,Math.min(1,p[k]));z+=w*w;b[k]=w*32767}manda(b,Math.sqrt(z/p.length))}}}catch{}}}`;
let posto=null,porFora=false;try{posto=new Worker(URL.createObjectURL(new Blob([carteiro],{type:'text/javascript'})));posto.onmessage=e=>{vivo=performance.now();if(e.data[1]!=foram){foram=e.data[1];saiu=vivo}nivel=Math.max(nivel*.8,mudo||mouse?0:Math.min(1,Math.sqrt(e.data[0]/.16)))};posto.onerror=()=>{posto=null}}catch{}
// passa o canal da voz para o trabalhador. So da logo que ele nasce; se o navegador nao souber, segue tudo por aqui
const entregar=canal=>{porFora=false;if(!posto)return;try{posto.postMessage({canal,s:seq},[canal]);porFora=true}catch{}};const calar=()=>posto?.postMessage({calado:!dentro||mudo||mouse});
let direto=false,taxa=48000;const micVivo=()=>fluxo?.getAudioTracks()[0]?.readyState=='live'&&(direto||ctx?.state=='running');
// no Chrome da para ler o microfone direto, sem passar pelo motor de audio da pagina, que no Android segura o som bem mais
const lerDireto=async faixa=>{const som=new MediaStreamTrackProcessor({track:faixa,maxBufferSize:8}).readable,l=som.getReader();const um=await Promise.race([l.read(),espera(2500).then(()=>null)]);if(!um?.value){l.cancel().catch(()=>{});throw 0}
 taxa=um.value.sampleRate;const usar=a=>{const n=a.numberOfFrames,x=new Float32Array(n);a.copyTo(x,{planeIndex:0,format:'f32-planar'});a.close();for(let i=0;i<n;i+=480){const p=x.subarray(i,i+480),b=new Int16Array(p.length);let s=0;for(let k=0;k<p.length;k++){const v=Math.max(-1,Math.min(1,p[k]));s+=v*v;b[k]=v*32767}mandarVoz({b,n:Math.sqrt(s/p.length)})}};if(porFora)try{l.releaseLock();um.value.close();posto.postMessage({som},[som]);calar();return}catch(x){console.error(x);throw 0}usar(um.value);
 (async()=>{try{for(;;){const{value,done}=await l.read();if(done)return;usar(value)}}catch(x){console.error(x)}})()};
const ligarMic=async()=>{if(micVivo())return;desligarMic();
 if(self.MediaStreamTrackProcessor)try{fluxo=await navigator.mediaDevices.getUserMedia(PEDIDO);const faixa=fluxo.getAudioTracks()[0];await lerDireto(faixa);direto=true;faixa.onended=parou;return}catch(x){if(x?.name)throw x;desligarMic()}
 const AC=window.AudioContext||window.webkitAudioContext;const c=new AC({latencyHint:'interactive',sampleRate:48000});ctx=c;const acorda=c.resume();
 fluxo=await navigator.mediaDevices.getUserMedia(PEDIDO);await acorda;
 const u=URL.createObjectURL(new Blob([trabalho],{type:'text/javascript'}));await c.audioWorklet.addModule(u);URL.revokeObjectURL(u);
 let fonte;try{fonte=c.createMediaStreamSource(fluxo)}catch{await c.close();ctx=new AC({latencyHint:'interactive'});await ctx.resume();const u2=URL.createObjectURL(new Blob([trabalho],{type:'text/javascript'}));await ctx.audioWorklet.addModule(u2);fonte=ctx.createMediaStreamSource(fluxo)}
 const w=new AudioWorkletNode(ctx,'voz'),z=ctx.createGain();z.gain.value=0;fonte.connect(w).connect(z).connect(ctx.destination);if(porFora)posto.postMessage({porta:w.port},[w.port]);else w.port.onmessage=e=>mandarVoz(e.data);calar();
 taxa=ctx.sampleRate;fluxo.getAudioTracks()[0].onended=parou;
 const c2=ctx;ctx.onstatechange=()=>{if(c2.state!='running'&&ctx==c2&&!$('palco').hidden&&document.visibilityState=='visible')estado('O microfone parou. Toque aqui pra voltar.',true)}};
const desligarMic=()=>{direto=false;fluxo?.getTracks().forEach(t=>t.stop());try{ctx?.close()}catch{}ctx=fluxo=null};
const semMic=x=>{desligarMic();aviso('Preciso do microfone',x?.name=='NotAllowedError'?'<ol><li>Toque no ícone ao lado do endereço da página, lá em cima.</li><li>Em <b>Microfone</b>, escolha <b>Permitir</b>.</li><li>Volte aqui e tente de novo.</li></ol>':'<p>Não consegui abrir o microfone. Feche outros aplicativos que estejam usando ele, como uma ligação, e tente de novo.</p>','Tentar de novo',telaEntrar)};

// --- a ligacao com o PC, sem ninguem no meio: a resposta dele e montada aqui, com o que veio no QR
let dentro=false,con=null,voz=null,recados=null,ligado=false,seq=0,vez=0,tentou=0,eco=0,ouvi=0;
const resposta=p=>['v=0','o=- 1 1 IN IP4 127.0.0.1','s=-','t=0 0','a=ice-lite','a=group:BUNDLE 0','m=application 9 UDP/DTLS/SCTP webrtc-datachannel','c=IN IP4 0.0.0.0','a=mid:0','a=ice-ufrag:'+p.apelido,'a=ice-pwd:'+p.chave,'a=fingerprint:sha-256 '+p.marca,'a=setup:passive','a=sctp-port:5000','a=max-message-size:262144',...p.ips.map((ip,i)=>`a=candidate:${i+1} 1 udp ${2130706431-i*256} ${ip} ${p.porta} typ host`),'a=end-of-candidates',''].join('\r\n');
// liga ja na primeira tela: assim sabe se esta no Wi-Fi certo e quem ja esta na roda, antes de pedir o microfone
const conectar=async()=>{const p=pc();if(!p){semQR();return}const minha=++vez;con?.close();ligado=false;estado(tentou?'Desconectado':'Procurando o computador');
 const c=con=new RTCPeerConnection();voz=c.createDataChannel('voz',{ordered:false,maxRetransmits:0});voz.binaryType='arraybuffer';dobra=false;anterior=null;posto?.postMessage({dobra});entregar(voz);recados=c.createDataChannel('recados');
 recados.onopen=()=>{if(minha!=vez)return;ligado=true;tentou=0;medidas=[];forca=4;ouvi=performance.now();verRede();recados.send('{"k":"oi"}');if(!dentro)return;ola();estado('Conectado');dica()};
 recados.onmessage=e=>{let o;try{o=JSON.parse(e.data)}catch{return}ouvi=performance.now();if(o.k=='eco'){eco=performance.now()-o.t;medirSinal(eco,o.b);dica();if(dobra!=!!o.dobra){dobra=!!o.dobra;posto?.postMessage({dobra})}}else if(o.k=='gente'){chegouGente(o.lista);$('abremouse').hidden=!o.rato}else if(o.k=='vol'){if(performance.now()-mexi>900){verVol(o.v);if(o.auto!=null)verAuto(o.auto)}}else if(o.k=='mira'){campo=o.campo||null;$('mfaz').textContent=campo?'Escrever':'Clicar'}else if(o.k=='vez')mostrarVez(o);else if(o.k=='perto'){longe=performance.now();dica();navigator.vibrate?.(60);setTimeout(dica,6100)}else if(o.k=='canta'){longe=0;comeco=performance.now();dica();setTimeout(dica,8100);if(painel){$('mtexto').blur();fecharMouse();navigator.vibrate?.([40,60,40])}}else if(o.k=='tchau'){fecharMouse();dentro=false;desligarMic();vez++;c.close();ligado=false;aviso('Você saiu da roda','<p>Quem está no computador tirou este celular. Pra voltar, toque aqui embaixo.</p>','Voltar a cantar',()=>{telaEntrar();conectar()})}};
 recados.onclose=()=>{if(minha==vez)cair()};c.onconnectionstatechange=()=>{if(minha==vez&&/failed|closed/.test(c.connectionState))cair()};
 try{await c.setLocalDescription(await c.createOffer());await c.setRemoteDescription({type:'answer',sdp:resposta(p)})}catch(x){console.error(x);cair();return}
 await espera(dentro?9000:5000);if(minha==vez&&!ligado)cair()};
const cair=async()=>{fecharMouse();const minha=++vez;ligado=false;con?.close();tentou++;verRede();if(tentou==2&&!$('palco').hidden){naoAchei();return}estado('Desconectado');await espera(1500);if(minha==vez&&(dentro?$('aviso').hidden:!$('entrar').hidden))conectar()};
const verRede=()=>{const p=pc(),movel=navigator.connection?.type=='cellular',ruim=!ligado&&(tentou>0||movel);$('rede').hidden=!ruim;if(ruim)$('rede').innerHTML=`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 9.500a13 13 0 0 1 18 0M6.200 13a8.300 8.300 0 0 1 11.600 0M9.400 16.300a3.800 3.800 0 0 1 5.200 0M12 19.500h.01"/></svg><span><b>Conecte no mesmo Wi-Fi do computador${p?.wifi?': '+seguro(p.wifi):''}</b>${movel?'Você está usando os dados móveis.':'Ainda não achei o computador. Vou continuar procurando.'}</span>`};navigator.connection?.addEventListener?.('change',verRede);
// na batalha, o proprio celular diz de quem e a vez
const mostrarVez=o=>{const v=$('vez'),x={sua:'Sua vez, canta!',ja:'Prepara, já é você',junto:'Todo mundo junto!',espera:'Vez de '+(o.nome||'')+', segura aí'}[o.v]||'';v.textContent=x;v.className=o.v||'';v.hidden=!x;$('dica').hidden=!!x;if(o.v=='sua'||o.v=='junto')navigator.vibrate?.(90)};
const ola=()=>{calar();return dentro&&recados?.readyState=='open'&&recados.send(JSON.stringify({k:'ola',id,nome,av,cor:cor==coresAv[av]?'':cor,taxa,mudo:mudo||mouse}))};
const mandarVoz=({b,n})=>{if(porFora){posto.postMessage({v:b,n},[b.buffer]);return}vivo=performance.now();nivel=Math.max(nivel*.8,mudo||mouse?0:Math.min(1,Math.sqrt(n/.16)));if(!dentro||voz?.readyState!='open'||voz.bufferedAmount>16e3)return;const cala=mudo||mouse,t=dobra&&b.length>256?240:b.length;for(let i=0;i<b.length;i+=t){const p=b.subarray(i,i+t);try{voz.send(embalar(p,dobra?anterior:null,seq++,cala))}catch{}anterior=dobra?cala?new Int16Array(p.length):p:null}};
setInterval(()=>{if(!ligado)return;if(performance.now()-ouvi>5000){cair();return}if(recados?.readyState=='open')recados.send(JSON.stringify({k:'eco',t:performance.now()}))},1000);
// de tempos em tempos conta ao PC quanto o proprio aparelho atrasa, para dar para comparar
setInterval(()=>{if(!dentro||recados?.readyState!='open')return;const f=fluxo?.getAudioTracks()[0],s=f?.stats,o=f?.getSettings?.()||{};recados.send(JSON.stringify({k:'aparelho',a:{direto,mic:s&&Math.round(s.averageLatency??s.latency),perdidos:s&&s.totalFrames-s.deliveredFrames,pedido:o.latency,base:ctx&&Math.round((ctx.baseLatency||0)*1e3),ida:Math.round(eco),nav:(navigator.userAgent.match(/iPhone|iPad|Android [\d.]+;[^)]*/)||['outro'])[0].slice(0,40)}}))},10000);

// --- o celular como mouse: aponta pra tela, e a seta segue o movimento da mao. Enquanto isso o microfone fica calado
let campo=null,mouse=false,canalRato=null,pos=[.5,.5],nRato=0,base=null,angulo=null,sentiu=0,mandei=0,rastro=[],preso=false,pressao=null,tAng=0,suave=[0,0];
const G=Math.PI/180,giro=(a,b,g)=>{const[A,B,C]=[a*G,b*G,g*G],ca=Math.cos(A),sa=Math.sin(A),cb=Math.cos(B),sb=Math.sin(B),cg=Math.cos(C),sg=Math.sin(C);return[[ca*cg-sa*sb*sg,-cb*sa,ca*sg+cg*sa*sb],[cg*sa+ca*sb*sg,ca*cb,sa*sg-ca*cg*sb],[-cb*sg,sb,cb*cg]]};
const pro=(f,o={})=>{const r=JSON.stringify({k:'rato',f,...o});if(f=='mover'){if(canalRato?.readyState=='open'&&canalRato.bufferedAmount<4e3)canalRato.send(r)}else if(recados?.readyState=='open')recados.send(r)};
const xy=p=>({x:+p[0].toFixed(5),y:+p[1].toFixed(5)});
// na primeira medida vale o jeito que a pessoa esta segurando: dali em diante so conta quanto virou, para os lados e para cima
const andar=(dx,dy)=>{if(preso)return;pos=[Math.max(0,Math.min(1,pos[0]+dx)),Math.max(0,Math.min(1,pos[1]+dy))];const t=performance.now();rastro.push([t,...pos]);while(rastro.length>2&&t-rastro[0][0]>400)rastro.shift();if(t-mandei>13){mandei=t;pro('mover',{n:++nRato,...xy(pos)})}};
const virou=e=>{if(!mouse||e.alpha==null||e.beta==null)return;const R=giro(e.alpha,e.beta,e.gamma||0),t=performance.now();if(!sentiu){$('mdica').textContent='Aponte pra tela e mexa o celular.';$('mouse').classList.remove('dedo')}sentiu=t;
 if(!base){let x=R[0][1]-R[0][2],y=R[1][1]-R[1][2];const m=Math.hypot(x,y)||1;x/=m;y/=m;base=[0,1,2].map(i=>R[0][i]*x+R[1][i]*y);angulo=null}
 const w=R.map(l=>l[0]*base[0]+l[1]*base[1]+l[2]*base[2]),lado=Math.atan2(-w[0],w[1])/G,cima=Math.asin(Math.max(-1,Math.min(1,w[2])))/G;
 if(angulo){let dl=angulo[0]-lado;dl-=360*Math.round(dl/360);let dc=angulo[1]-cima;const dt=Math.max(4,Math.min(80,t-tAng))/1000;if(Math.abs(dl)>25||Math.abs(dc)>25)dl=dc=0;
  // devagar fica preciso, rapido atravessa a tela
  suave=[suave[0]*.4+dl*.6,suave[1]*.4+dc*.6];const v=Math.hypot(...suave)/dt,k=Math.max(.5,Math.min(1.5,.5+v/75))/50;andar(suave[0]*k,suave[1]*k*16/9)}angulo=[lado,cima];tAng=t};
// primeiro o botao cresce e pergunta, para ninguem abrir sem querer no meio da musica. So depois toma quase a tela toda
let painel='';const caixa=()=>{const m=$('mouse'),b=$('abremouse').getBoundingClientRect(),W=innerWidth,H=innerHeight,q=painel=='aberto'?[12,12,W-24,H-24,38]:painel=='pergunta'?(()=>{const w=Math.min(350,W-32),h=212;return[(W-w)/2,Math.max(16,Math.min(H-h-16,b.top+b.height/2-h/2)),w,h,34]})():[b.left,b.top,b.width,b.height,31];['left','top','width','height','borderRadius'].forEach((k,i)=>m.style[k]=q[i]+'px')};
addEventListener('resize',()=>painel&&caixa());
const porPainel=x=>{const m=$('mouse'),abrindo=!painel&&x;if(abrindo){m.hidden=$('veu').hidden=false;caixa();void m.offsetWidth}painel=x;m.dataset.fase=x;caixa();$('mpergunta').hidden=x!='pergunta';$('maberto').hidden=x!='aberto';$('mescreve').hidden=true;$('veu').classList.toggle('sim',!!x);if(!x)setTimeout(()=>{if(!painel)m.hidden=$('veu').hidden=true},calmo?0:300)};
$('abremouse').onclick=()=>{if(!painel&&ligado){porPainel('pergunta');$('mnao').focus({focusVisible:false})}};$('mnao').onclick=$('veu').onclick=()=>{if(painel=='pergunta'){porPainel('');$('abremouse').focus({focusVisible:false})}};
$('msim').onclick=async()=>{if(painel!='pergunta')return;const O=window.DeviceOrientationEvent;let pode=!!O;
 if(O?.requestPermission)try{pode=await O.requestPermission()=='granted'}catch{pode=false}
 if(!ligado||painel!='pergunta')return;mouse=true;ola();base=angulo=null;suave=[0,0];sentiu=0;rastro=[];pos=[.5,.5];preso=false;porPainel('aberto');$('mdica').textContent='Aponte pra tela e mexa o celular.';navigator.vibrate?.(25);
 if(!canalRato||canalRato.readyState!='open')canalRato=con.createDataChannel('rato',{ordered:false,maxRetransmits:0});pro('aqui',xy(pos));
 addEventListener('deviceorientation',virou);setTimeout(()=>{if(mouse&&!sentiu){$('mdica').textContent='Este celular não liberou o sensor de movimento. Arraste o dedo no botão pra mexer a seta.';$('mouse').classList.add('dedo')}},pode?1500:300)};
// a seta clicou num campo de texto: o teclado e o daqui. O iPhone so abre o teclado se o foco vier no proprio toque
const escrever=()=>{const m=$('mtexto');preso=true;$('maberto').hidden=true;$('mescreve').hidden=false;$('mcampo').textContent=campo.r;m.value=campo.v||'';m.focus();m.setSelectionRange(m.value.length,m.value.length)};
const parouEscrever=()=>{$('mtexto').blur();$('mescreve').hidden=true;$('maberto').hidden=painel!='aberto';pressao=null;base=angulo=null;preso=false};
$('mtexto').oninput=()=>pro('texto',{v:$('mtexto').value});$('mfecha').onclick=parouEscrever;$('mescreve').onsubmit=e=>{e.preventDefault();pro('texto',{v:$('mtexto').value});pro('enter');navigator.vibrate?.(18);parouEscrever()};$('clica').onclick=()=>{if(!$('mescreve').hidden)$('mtexto').focus()};
const fecharMouse=()=>{if(painel)porPainel('');if(!mouse)return;mouse=false;pressao=null;removeEventListener('deviceorientation',virou);pro('fim');$('mouse').classList.remove('dedo');ola();dica()};
$('fechamouse').onclick=fecharMouse;$('mmeio').onclick=()=>{pos=[.5,.5];rastro=[];pro('aqui',xy(pos))};addEventListener('keydown',e=>{if(e.key=='Escape')fecharMouse()});setInterval(()=>mouse&&pro('aqui'),2000);
// apertar balanca o celular: a seta para onde estava um instante antes do dedo encostar
$('clica').onpointerdown=e=>{if(pressao)return;$('clica').setPointerCapture(e.pointerId);const t=performance.now(),a=rastro.findLast(r=>t-r[0]>=70);if(a&&sentiu)pos=[a[1],a[2]];preso=!!sentiu;pressao={id:e.pointerId,x:e.clientX,y:e.clientY,x0:e.clientX,y0:e.clientY,andou:false};$('clica').classList.add('dentro');pro('aqui',xy(pos))};
$('clica').onpointermove=e=>{const p=pressao;if(!p||e.pointerId!=p.id)return;if(!p.andou&&Math.hypot(e.clientX-p.x0,e.clientY-p.y0)<12)return;p.andou=true;const dx=e.clientX-p.x,dy=e.clientY-p.y;p.x=e.clientX;p.y=e.clientY;if(sentiu)pro('rola',{dy:-dy/innerHeight});else andar(dx/innerWidth*1.4,dy/innerWidth*1.4*16/9)};
const soltou=e=>{const p=pressao;if(!p||e.pointerId!=p.id)return;pressao=null;$('clica').classList.remove('dentro');if(!p.andou&&e.type=='pointerup'){pro('clique',xy(pos));navigator.vibrate?.(18);if(campo)escrever()}setTimeout(()=>{if(!pressao&&$('mescreve').hidden)preso=false},60)};$('clica').onpointerup=$('clica').onpointercancel=soltou;$('clica').oncontextmenu=e=>e.preventDefault();
$('clica').onkeydown=e=>{if((e.key=='Enter'||e.key==' ')&&!e.repeat)pro('clique',xy(pos))};

// --- a tela
// sinal: ida e volta ate o PC, e o maior buraco na voz que ele percebeu. Vale o pior dos dois, pela media dos ultimos segundos
let forca=4,medidas=[];const medirSinal=(ida,buraco=0)=>{medidas=[...medidas,Math.max(ida,buraco-12)].slice(-6);const o=[...medidas].sort((a,b)=>a-b),x=(o[o.length>>1]+o.at(-1))/2,n=x<25?4:x<50?3:x<90?2:1;
 if(n==forca)return;forca=n;if(ligado&&!$('estado').classList.contains('ruim')&&!$('palco').hidden)estado(n==1?'Sinal fraco':'Conectado')};
const barras=n=>`<svg viewBox="0 0 24 20" role="img" aria-label="Sinal ${['','fraco','razoável','bom','ótimo'][n]}">${[1,2,3,4].map(i=>`<rect x="${(i-1)*6+1}" y="${20-i*4.500}" width="4" height="${i*4.500-1}" rx="1.500" opacity="${i<=n?1:.28}"/>`).join('')}</svg>`;
const estado=(s,ruim=false)=>{$('estado').innerHTML=(ligado&&!ruim?barras(forca):'<i></i>')+`<span>${seguro(s)}</span>`;$('estado').className=ruim?'ruim':!ligado?'fora':forca==1?'vivo fraco':'vivo'};
let longe=0,comeco=0;const dica=()=>{const h=performance.now(),l=longe&&h-longe<6000,c=comeco&&h-comeco<8000;$('dica').className=ligado&&!mudo&&(l||c)?'grita':'';$('dica').textContent=!ligado?'':!mudo&&l?'Sua voz está chegando fraca. Cante bem pertinho, na parte de baixo do celular.':!mudo&&c?'Valendo! Cante com a boca bem perto da parte de baixo do celular.':mudo?'Microfone desligado. Toque nele pra voltar.':forca<3?'O Wi-Fi está oscilando e sua voz pode cortar. Chegue mais perto do roteador.':'Segure como um microfone: a parte de baixo a uns 3 dedos da boca.'};
const aviso=(t,h,b,f)=>{$('atit').textContent=t;$('atexto').innerHTML=h;$('abotao').hidden=!b;$('abotao').textContent=b||'';$('abotao').onclick=f;mostrar('aviso')};
const semQR=()=>aviso('Leia o QR do Desafina','<p>No computador, abra o Desafina, e aponte a câmera pro código da tela inicial.</p>');
const naoAchei=()=>aviso('Não achei o computador',`<ol><li>Confira se o Desafina está aberto no computador.</li><li>O celular precisa estar no <b>mesmo Wi-Fi</b> do computador${pc()?.wifi?': <b>'+seguro(pc().wifi)+'</b>':''}, com os dados móveis desligados. Rede de visitantes não funciona.</li><li>Se o Windows perguntou sobre o firewall, clique em <b>Permitir</b>.</li></ol><p>Se mudou de casa ou de rede, leia o QR de novo.</p>`,'Tentar de novo',()=>{tentou=0;mostrar('palco');conectar()});
$('mudo').onclick=()=>{mudo=!mudo;$('mudo').classList.toggle('sim',mudo);$('mudo').setAttribute('aria-label',mudo?'Ligar o microfone':'Desligar o microfone');navigator.vibrate?.(25);ola();dica()};
$('estado').onclick=async()=>{if(!$('estado').classList.contains('ruim'))return;try{await ligarMic();estado(ligado?'Conectado':'Procurando o computador');ola();if(!ligado)conectar()}catch(x){semMic(x)}};
// a tela apagada cala o microfone: pede para ficar acesa
let trava=null;const acordado=async()=>{try{trava=await navigator.wakeLock?.request('screen')}catch{}};
document.addEventListener('visibilitychange',async()=>{if(document.visibilityState!='visible'){fecharMouse();return}if(!dentro){if(!ligado&&!$('entrar').hidden)conectar();return}ouvi=performance.now();acordado();try{await ctx?.resume()}catch{}if(!micVivo())estado('O microfone parou. Toque aqui pra voltar.',true);else if(!ligado)conectar()});
// o iPhone as vezes para de entregar o som sem avisar (Siri, ligacao, outro aplicativo): a pagina parece bem e nada chega no PC.
// Sem som novo por 3 s, abre o microfone de novo; com som mas sem sair daqui, refaz a ligacao com o PC
let cuidou=0,faltas=0;setInterval(async()=>{const h=performance.now(),semSom=h-vivo>2500,preso=porFora&&h-saiu>3500;
 if(!dentro||!ligado||$('palco').hidden||document.visibilityState!='visible'||!(semSom||preso)){faltas=0;return}if(++faltas<3||h-cuidou<9000)return;faltas=0;cuidou=h;if(!semSom){conectar();return}
 desligarMic();try{await Promise.race([ligarMic(),espera(5000).then(()=>{throw 0})]);ola();estado('Conectado')}catch{estado('O microfone parou. Toque aqui pra voltar.',true)}},1000);
// a voz levanta uma onda na cor do avatar
const g=$('luz').getContext('2d');let alto=0;let ultimaOnda=0;const onda=t=>{requestAnimationFrame(onda);if(t-ultimaOnda<30)return;ultimaOnda=t;const w=innerWidth,h=innerHeight,d=1,c=$('luz');if(c.width!=Math.round(w*d)||c.height!=Math.round(h*d)){c.width=Math.round(w*d);c.height=Math.round(h*d)}
 if(performance.now()-vivo>300)nivel*=.9;const palco=!$('palco').hidden;alto+=((palco?.2+nivel*.62:.12)-alto)*(calmo?.05:.18);g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,w,h);const tinta=cor,y=h*(1-alto),s=t/1000,A=calmo?0:6+nivel*26;
 for(const[k,o]of[[1.6,.28],[1,1]]){g.globalAlpha=palco?o:o*.55;g.fillStyle=tinta;g.beginPath();g.moveTo(0,h);for(let x=0;x<=w+8;x+=8)g.lineTo(x,y-(k>1?26:0)+Math.sin(x/w*5*k+s*1.7*k)*A+Math.sin(x/w*9+s*2.300)*A*.4);g.lineTo(w,h);g.fill()}
 g.globalAlpha=1;const v=g.createLinearGradient(0,y-40,0,h);v.addColorStop(0,'#070b1400');v.addColorStop(1,'#070b14e6');g.fillStyle=v;g.fillRect(0,y-60,w,h);if(palco&&!calmo)$('cantor').style.transform=`scale(${(1+nivel*.14).toFixed(3)}) rotate(${(Math.sin(s*3)*nivel*4).toFixed(2)}deg)`};
requestAnimationFrame(onda);
if(!window.RTCPeerConnection||!navigator.mediaDevices?.getUserMedia||!window.AudioWorkletNode)aviso('Este navegador não serve','<p>Abra o QR no Chrome, no Android, ou no Safari, no iPhone. Navegador de dentro de aplicativo, como o do Instagram, não deixa usar o microfone.</p>');else if(!pc())semQR();else{telaEntrar();verRede();conectar()}
