"use strict";
// A sala de preparacao: toda musica passa por aqui. Conduz um microfone por vez e so pede o que ainda falta.
{const{$,txt,api,ir,tela,tenta,falha,cantar,som,tempo,estado,volDe,mudarMic}=window.Desafina,dis=()=>window.Desafina.disputa;
const ic=n=>`<svg class="i" aria-hidden="true"><use href="#i-${n}"/></svg>`,limpo=n=>String(n||'').replace(/\s+/g,' ').trim(),curto=n=>dis().curto(n);
const PARTES=[['quem','Quem é'],['volume','Volume'],['atraso','Atraso'],['teste','Teste']];
let id=null,veio='inicio',r={ps:[],todos:[],so:[]},pulei=new Set(),refaz=new Set(),ouvidos=new Set(),feitas=new Set(),passo=null,conta={},erroP='',avisoT='',abrindo=false,vez=0;
const sala={ocupada:false};
const memoria=()=>{try{return JSON.parse(localStorage.sala||'{}')}catch{return{}}},lembrar=()=>{try{const m=memoria();m[chave()]=marca();localStorage.sala=JSON.stringify(Object.fromEntries(Object.entries(m).slice(-40)))}catch{}};
const soPC=()=>r.ps.map((p,i)=>({...p,i})).filter(p=>r.solo||!p.cel);
// um por vez no mesmo microfone: ele passa de mao em mao, entao nao pergunta a cada pessoa
const chave=()=>r.solo||r.unico?'um':soPC().map(p=>p.nome).join('|'),marca=()=>r.solo||r.unico?r.ps[0].mic:soPC().map(p=>p.mic).join('|');
const mics=()=>[...new Set(r.ps.map(p=>p.mic).filter(Boolean))],ajuste=m=>estado().mics?.[m]||{};
const candidatos=()=>r.solo?r.todos:r.so;
const falta=()=>{const l=[],ms=mics(),pc=ms.filter(m=>!dis().doCel(m)),pos=(t,x)=>{if(!pulei.has(t+x)||refaz.has(t+x))l.push({t,x})};
 if(candidatos().length>1&&memoria()[chave()]!=marca()||refaz.has('quem'))for(const p of r.unico?r.ps.slice(0,1).map(p=>({...p,i:0})):soPC())pos('quem',p.i);
 for(const m of ms)if(dis().doCel(m)&&!ouvidos.has(m))pos('fala',m);
 for(const m of pc)if(!ajuste(m).calibrado||refaz.has('volume'+m))pos('volume',m);
 for(const m of pc)if(!ajuste(m).ms||refaz.has('atraso'+m))pos('atraso',m);
 const k=[...ms].sort().join('|')+'@'+limpo(estado().saida);if(ms.length&&(!(estado().ensaios||[]).includes(k)||refaz.has('teste')))pos('teste','');return l};
const donosDe=m=>r.ps.filter(p=>p.mic==m),nomes=m=>{const l=r.unico?[]:donosDe(m).map(p=>p.nome).filter(Boolean);return l.length>1?l.slice(0,-1).join(', ')+' e '+l.at(-1):l[0]||''};
const lampada=m=>dis().lamp(m),cara=m=>(r.unico?'':donosDe(m).map(p=>p.rosto).join(''))+lampada(m);
const palco=(rosto,titulo,sub,botoes=[],bom)=>{$('lcara').innerHTML=rosto;$('ltexto').textContent=titulo;$('lsubt').textContent=sub;$('lsubt').className=erroP?'alerta':'';$('lpalco').classList.toggle('bom',!!bom);
 $('lacoes').innerHTML=botoes.map(([a,nome,icone,forte])=>`<button type="button" data-a="${a}" class="${forte?'cheio':'fraco'}">${ic(icone)}<span>${txt(nome)}</span></button>`).join('');$('lnivel').hidden=true;$('lnivel').firstChild.style.cssText='width:0'};
const pintaPassos=l=>{const f=new Set(l.map(x=>x.t=='fala'?'quem':x.t)),a=passo&&(passo.t=='fala'?'quem':passo.t);$('lpassos').innerHTML=PARTES.map(([t,n])=>`<li class="${t==a?'agora':f.has(t)?'':'ja'}" ${t==a?'aria-current="step"':''}>${n}</li>`).join('')};
// de cada microfone: quem canta, o volume e o que ja foi feito
let chaveLista='';const pintaMics=()=>{const ms=mics(),k=JSON.stringify([ms,r.ps.map(p=>[p.nome,p.mic,p.rosto]),candidatos(),ms.map(m=>ajuste(m)),estado().manuais,sala.ocupada]);if(k==chaveLista)return;chaveLista=k;const trava=sala.ocupada?'disabled':'';
 $('lmics').innerHTML=ms.map(m=>{const a=ajuste(m),cel=dis().doCel(m),man=estado().manuais?.includes(m),d=donosDe(m);
  return`<div class="umic"><div class="alto">${lampada(m)}<div><b>${txt(curto(m))}</b><small>${cel?'Pelo celular':a.calibrado&&a.ms?`Pronto, com ${Math.round(a.ms)} milissegundos de atraso`:'Falta '+[a.calibrado?'':'o volume',a.ms?'':'o atraso'].filter(Boolean).join(' e ')}</small></div></div>
  ${d.some(p=>p.nome)?`<div class="donos">${d.map(p=>`<span>${p.rosto}${txt(p.nome)}</span>`).join('')}</div>`:''}
  ${candidatos().length>1&&(!cel||r.solo)?(r.unico?[{i:0}]:r.ps.map((p,i)=>({...p,i})).filter(p=>p.mic==m)).map(p=>`<select data-i="${p.i}" aria-label="Trocar o microfone${p.nome?' de '+txt(p.nome):''}" ${trava}>${candidatos().map(x=>`<option value="${txt(x)}" ${x==m?'selected':''}>${txt((p.nome&&d.length>1?p.nome+': ':'')+curto(x))}</option>`).join('')}</select>`).join(''):''}
  <label class="vol"><span>Volume</span><input type="range" min="0" max="100" data-v="${txt(m)}" aria-label="Volume do microfone ${txt(curto(m))}"><output></output></label>
  <div class="pe"><small>${man?'Volume escolhido por você':'Volume automático'}</small>${man?`<button type="button" class="fraco" data-auto="${txt(m)}">Voltar pro automático</button>`:''}${cel?'':`<button type="button" class="fraco" data-re="${txt(m)}" ${trava}>Refazer o ajuste</button>`}</div></div>`}).join('');sala.volumes(true)};
let mexeu=0;sala.volumes=ja=>{if(tela()!='sala'||!ja&&Date.now()-mexeu<700)return;for(const e of $('lmics').querySelectorAll('[data-v]')){const v=Math.round(volDe(e.dataset.v)*100);e.value=v;e.parentElement.querySelector('output').textContent=v+'%'}};
const nota=()=>{const altos=mics().filter(m=>(estado().teto?.[m]??1)<volDe(m)-.02);$('lnota').hidden=!altos.length;$('lnota').textContent=altos.length?`O volume de ${altos.map(curto).join(' e ')} está alto pra esta sala e pode dar microfonia. Abaixe um pouco ou volte pro automático.`:''};
const pintar=()=>{if(tela()!='sala'||sala.ocupada)return;const l=falta(),x=l[0]||null;if(!passo||!x||passo.t!=x.t||passo.x!=x.x){conta={};if(passo)erroP=''}passo=x;pintaPassos(l);pintaMics();nota();
 const sem=!mics().length||r.ps.some(p=>!p.mic);$('lvolta').disabled=false;$('lcanta').disabled=sem;$('lcanta').className='grande'+(x||sem?'':' cheio');$('lcanta').lastElementChild.textContent=x?'Cantar sem terminar':'Bora cantar';
 if(sem){palco('','Nenhum microfone pra cantar','Conecte um microfone no computador ou entre com o celular. O microfone que vem dentro do notebook não serve, porque pega o som da caixa.',[['cel','Entrar com o celular','cel',1],['busca','Procurar de novo','repetir']]);return}
 if(!x){palco(mics().map(m=>lampada(m)).join(''),'Tudo pronto!',avisoT||'Fale no microfone pra conferir: a luz dele acende.',[],true);return}
 const m=x.x,q=x.t=='quem'?r.ps[x.i??x.x]:null,n=q?r.unico?'':q.nome:nomes(m),chama=n?n+', ':'',G=s=>chama?chama+s:s[0].toUpperCase()+s.slice(1);
 if(x.t=='quem')palco(q.rosto&&!r.unico?q.rosto:`<span class="lamp">${ic('mic')}</span>`,G('pegue um microfone e fale'),erroP||'Fale alto, com a boca perto. Eu descubro qual é o seu.',[['pula',`Já é o ${curto(q.mic)}`,'certo']]);
 else if(x.t=='fala')palco(cara(m),G('fale no seu celular'),'Só pra eu ter certeza de que a sua voz está chegando.',[['pula','Pular','passa']]);
 else if(x.t=='volume')palco(cara(m),G('cante bem forte por 10 segundos'),erroP||`No microfone ${curto(m)}, perto da boca. Assim a sua voz não fica baixa nem estoura.`,[['volume',erroP?'Tentar de novo':'Estou pronto','mic',1],['pula','Pular','passa']]);
 else if(x.t=='atraso')palco(cara(m),'Agora, silêncio',erroP||`Deixe ${l.filter(y=>y.t=='atraso').length>1?'os microfones':'o microfone '+curto(m)} perto da caixa ou da TV e ninguém fala. Vou tocar uns cliques pra medir o atraso, por menos de um minuto.`,[['silencio',erroP?'Tentar de novo':'Pode começar','tempo',1],['pula','Pular','passa']]);
 else palco(mics().map(lampada).join(''),'Falta só o teste',erroP||'Cada um segura o seu microfone, sem falar. Toco um pedaço da música com tudo ligado, pra ver se trava e se vai dar microfonia.',[['teste',erroP?'Tentar de novo':'Testar agora','caixa',1],['pula','Pular','passa']])};
// o microfone guardado pode nem estar mais ligado: o que vale e o que aparece na tela
const ler=async denovo=>{r=await dis().pessoas(denovo);const p=r.ps[0];if((r.solo||r.unico)&&p.mic&&!dis().doCel(p.mic)&&limpo(estado().principal)!=p.mic)await dis().trocar(0,p.mic)};
const ocupar=async(rosto,titulo,sub,f)=>{sala.ocupada=true;erroP='';dis().reouvir();$('lvolta').disabled=$('lcanta').disabled=true;palco(rosto,titulo,sub);$('lnivel').hidden=false;chaveLista='';pintaMics();try{return await f()}finally{sala.ocupada=false;chaveLista='';dis().reouvir()}};
const feito=(t,x)=>{refaz.delete(t+x);pulei.delete(t+x)};
const faz={
 async volume(){const m=passo.x;const o=await ocupar(cara(m),'Cante agora, bem forte!','Do jeito que você canta pra valer.',()=>api('calibrar',{mic:m})).catch(e=>({ok:false,motivo:e.message}));if(o.ok===false){erroP=o.motivo;som.erro()}else{feito('volume',m);som.salvo()}},
 // os atrasos que faltam, um atras do outro, e o teste logo em seguida: um silencio so
 async silencio(){for(const y of falta().filter(y=>y.t=='atraso')){passo=y;pintaPassos(falta());const m=y.x;try{await ocupar(cara(m),'Medindo, sem falar',`Microfone ${curto(m)}`,()=>api('ajustar',{mic:m}));feito('atraso',m);som.salvo()}catch(e){erroP=`${curto(m)}: ${e.message}`;som.erro();return}}
  if(falta()[0]?.t=='teste')await this.teste()},
 async teste(){passo={t:'teste',x:''};pintaPassos(falta());avisoT='';try{const o=await ocupar(mics().map(lampada).join(''),'Testando, sem falar','Estou tocando um pedaço da música com tudo ligado.',()=>api('ensaiar',{id,mics:mics()}));feito('teste','');
   if(!o.ok){pulei.add('teste');avisoT=mics().length>1?`Este computador ficou no limite com ${mics().length} microfones e pode dar umas travadinhas. Feche outros programas ou cante com menos microfones.`:'Este computador ficou no limite e pode dar umas travadinhas. Feche outros programas antes de cantar.';som.erro()}
   else{avisoT=o.subiu?'Vi que o computador apertava e deixei o som com mais folga pra não travar.':'O computador deu conta de tudo, sem travar.';som.salvo()}}catch(e){erroP=e.message;som.erro()}}};
const seguir=async()=>{if(tela()=='sala')pintar()};
// ouviu a mesma voz mais forte por uns instantes seguidos: e o microfone desta pessoa
sala.ouviu=q=>{if(tela()!='sala'||sala.ocupada||!passo)return;for(const m of mics())if(dis().doCel(m)&&(q.get(m)||0)>.3){conta['f'+m]=(conta['f'+m]||0)+1;if(conta['f'+m]>7&&!ouvidos.has(m)){ouvidos.add(m);if(passo.t=='fala'&&passo.x==m){som.salvo();setTimeout(pintar,350)}}}
 if(passo.t!='quem'||abrindo)return;const ja=r.solo||r.unico?[]:soPC().filter(p=>feitas.has(p.i)).map(p=>p.mic),livres=candidatos().filter(m=>!ja.includes(m)),alvo=livres.length?livres:candidatos();let melhor=null,seg=0;for(const m of alvo){const v=q.get(m)||0;if(!melhor||v>melhor[1]){seg=melhor?.[1]||0;melhor=[m,v]}else seg=Math.max(seg,v)}
 for(const m of alvo)if(m!=melhor?.[0])conta[m]=Math.max(0,(conta[m]||0)-1);if(!melhor||melhor[1]<.3||melhor[1]-seg<.08)return;const m=melhor[0];conta[m]=(conta[m]||0)+1;if(conta[m]>=9)achou(m).catch(falha)};
const achou=async m=>{const i=passo.x;abrindo=true;try{const antes=vez;await dis().trocar(i,m);await ler();if(antes!=vez||tela()!='sala')return;som.salvo();palco((r.unico?'':r.ps[i]?.rosto||'')+lampada(m),'Achei!',`É o ${curto(m)}.`,[],true);await new Promise(f=>setTimeout(f,900));fimDoQuem(i)}finally{abrindo=false}pintar()};
const fimDoQuem=i=>{feitas.add(i);pulei.add('quem'+i);refaz.delete('quem');const l=r.unico||r.solo?[0]:soPC().map(p=>p.i),resta=l.filter(k=>!feitas.has(k)),livres=r.so.filter(m=>!soPC().some(p=>feitas.has(p.i)&&p.mic==m));
 // sobrou uma pessoa e um microfone: e o dela
 if(resta.length==1&&livres.length==1&&r.ps[resta[0]]?.mic==livres[0]){feitas.add(resta[0]);pulei.add('quem'+resta[0]);resta.length=0}if(!resta.length)lembrar()};
$('lacoes').onclick=tenta(async e=>{const a=e.target.closest('[data-a]')?.dataset.a;if(!a||sala.ocupada||abrindo)return;som.toque();if(a=='cel'){$('jcel').click();return}if(a=='busca'){await ler(true);pintar();return}
 if(a=='pula'){erroP='';if(passo.t=='quem')fimDoQuem(passo.x);else{for(const y of passo.t=='atraso'?falta().filter(y=>y.t=='atraso'):[passo]){refaz.delete(y.t+y.x);pulei.add(y.t+y.x)}}pintar();return}
 await faz[a]();seguir()});
$('lcanta').onclick=tenta(async()=>{if(sala.ocupada||abrindo)return;vez++;await cantar(id)});
$('lmics').onclick=tenta(async e=>{const b=e.target.closest('button');if(!b)return;som.toque();if(b.dataset.auto){const m=b.dataset.auto,E=estado();E.manuais=(E.manuais||[]).filter(x=>x!=m);await api('volume',{auto:m});pintar();return}const m=b.dataset.re;if(!m||sala.ocupada)return;for(const t of['volume'+m,'atraso'+m,'teste'])refaz.add(t);avisoT='';pintar();$('guiado').scrollIntoView({block:'start',behavior:'auto'})});
$('lmics').oninput=e=>{const m=e.target.dataset.v;if(!m)return;const antes=estado().manuais?.includes(m);mudarMic(m,e.target.value/100);mexeu=Date.now();e.target.parentElement.querySelector('output').textContent=e.target.value+'%';nota();if(!antes)e.target.onchange=()=>{chaveLista='';pintaMics()}};
$('lmics').onchange=tenta(async e=>{const i=e.target.dataset.i;if(i==null||sala.ocupada)return;await dis().trocar(+i,e.target.value);await ler();fimDoQuem(+i);pintar()});
sala.evento=o=>{if(!sala.ocupada)return;const b=$('lnivel').firstChild;if(o.k=='calibra'){b.style.width=Math.min(100,o.nivel*100)+'%';b.style.background=o.estoura?'#ff3b4e':o.nivel>.25?'#34d27b':'#ffd23f';$('lsubt').textContent=(o.estoura?'Estourando! Abaixe o botão de volume do microfone. ':'')+'Faltam '+Math.ceil(10-o.p*10)+' segundos'}else b.style.width=o.p*100+'%'};
let lendo=false;sala.mudou=async()=>{if(tela()!='sala'||sala.ocupada||abrindo||lendo)return;lendo=true;try{await ler()}catch{}finally{lendo=false}pintar()};
sala.abrir=async musica=>{if(tela()!='sala')veio=tela();id=musica;vez++;pulei=new Set();refaz=new Set();feitas=new Set();ouvidos=new Set();erroP=avisoT='';passo=null;conta={};abrindo=false;chaveLista='';const m=estado().musicas.find(x=>x.id==id);$('lmus').textContent=m?[m.nome,m.artista].filter(Boolean).join(', '):'';
 window.Desafina.esperar('Ligando os microfones');try{await ler(true)}finally{window.Desafina.esperar()}ir('sala');dis().reouvir();pintar();(passo?$('lacoes').querySelector('button'):$('lcanta'))?.focus({preventScroll:true})};
sala.sair=()=>{if(sala.ocupada)return;vez++;passo=null;ir(veio)};
window.Desafina.sala=sala}
