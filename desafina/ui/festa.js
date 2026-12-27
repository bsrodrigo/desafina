"use strict";
// Animacoes do jogo: cortina no comeco e no fim da musica, sorteio, chamada da vez, confete e entrada das telas.
// Nada aqui segura o jogo: com as animacoes desligadas no menu, tudo passa direto.
window.Festa=(()=>{
const calmo=!!window.CALMO,espera=ms=>new Promise(f=>setTimeout(f,ms)),LARANJA='#ff7a1a',CORES=['#ff7a1a','#ffd23f','#27dcc3','#ff4d78','#3ea6ff','#f4f6fb'];
const nota=(...a)=>window.Desafina?.nota?.(...a),feito=a=>a.finished.catch(()=>{});
const pos=(cls,html,pai=document.body)=>{const d=document.createElement('div');d.className=cls;d.innerHTML=html;pai.append(d);return d};
// --- pedacinhos: barrinhas de nota, como as da musica, nas cores da marca
let cv=null,g=null,p=[],anda=false,antes=0;
const laco=h=>{const dt=Math.min(.04,(h-antes)/1000);antes=h;const W=innerWidth,H=innerHeight,d=Math.min(1.5,devicePixelRatio||1);if(cv.width!=Math.round(W*d)||cv.height!=Math.round(H*d)){cv.width=Math.round(W*d);cv.height=Math.round(H*d)}g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,W,H);
 for(const q of p){q.t+=dt;q.vy+=q.g*dt;q.vx*=1-q.ar*dt;q.vy*=1-q.ar*dt;q.x+=q.vx*dt;q.y+=q.vy*dt;q.a+=q.va*dt;g.save();g.translate(q.x,q.y);g.rotate(q.a);g.globalAlpha=Math.max(0,Math.min(1,(q.v-q.t)*3));g.fillStyle=q.c;g.beginPath();g.roundRect(-q.l/2,-q.e/2,q.l,q.e,q.e/2);g.fill();g.restore()}
 p=p.filter(q=>q.t<q.v&&q.y<H+60);if(p.length)requestAnimationFrame(laco);else{anda=false;g.clearRect(0,0,W,H)}};
const solta=l=>{if(calmo)return;if(!cv){cv=document.createElement('canvas');cv.id='pedacinhos';cv.setAttribute('aria-hidden','true');document.body.append(cv);g=cv.getContext('2d')}p.push(...l);if(p.length>420)p.splice(0,p.length-420);if(!anda){anda=true;antes=performance.now();requestAnimationFrame(laco)}};
const R=(a,b)=>a+Math.random()*(b-a);
const confete=(cores=CORES)=>{const W=innerWidth,H=innerHeight;for(const lado of[0,1])solta(Array.from({length:75},()=>{const f=R(.55,1.25)*Math.min(1400,H*1.5),a=R(-1.45,-.85);return{x:lado?W+10:-10,y:H*.82,vx:Math.cos(a)*f*(lado?-1:1),vy:Math.sin(a)*f,g:1150,ar:.9,a:R(0,6),va:R(-9,9),l:R(14,34),e:R(7,12),c:cores[Math.floor(Math.random()*cores.length)],t:0,v:R(2.2,3.6)}}))};
const rajada=(x,y,cor,n=34,f0=1)=>solta(Array.from({length:n},(_,i)=>{const a=R(0,6.283),f=R(240,760)*f0;return{x,y,vx:Math.cos(a)*f,vy:Math.sin(a)*f-120,g:620,ar:1.9,a,va:R(-8,8),l:R(12,30),e:R(5,9),c:[cor,'#fff','#ffd23f',cor][i%4],t:0,v:R(.7,1.4)}}));
const estala=(x,y,cor)=>solta(Array.from({length:9},(_,i)=>{const a=i/9*6.283+R(-.3,.3),f=R(170,330);return{x,y,vx:Math.cos(a)*f,vy:Math.sin(a)*f-60,g:700,ar:2.4,a,va:R(-6,6),l:R(9,17),e:5.5,c:i%3?cor:'#fff',t:0,v:R(.32,.55)}}));
addEventListener('click',e=>{const b=e.target.closest?.('.cheio,.modo,.mus,#avs button,.chip,#chips button');if(!b||b.disabled||!e.clientX)return;const s=getComputedStyle(b);estala(e.clientX,e.clientY,b.matches('.modo')?s.getPropertyValue('--m').trim():b.style.getPropertyValue('--c')||s.getPropertyValue('--sun').trim()||LARANJA)},true);
// --- cortina de palco: um lado na cor de cada cantor
const lado=(cor,k)=>{let d='M0 0H100';for(let i=0;i<10;i++)d+=`Q${i%2?90:112} ${i*10+5} 100 ${i*10+10}`;return`<i class="pano ${k}" style="--c:${cor}"><svg viewBox="0 0 112 100" preserveAspectRatio="none"><path d="${d}H0z" fill="${cor}"/>${[14,34,54,74,90].map((x,i)=>`<path d="M${x} 0q${i%2?5:-4} 50 0 100h7q${i%2?5:-4}-50 0-100z" fill="#0a0e18" opacity=".13"/>`).join('')}</svg></i>`};
let cort=null,desde=0;
const fecha=async({cores=[LARANJA],rostos='',titulo='',sub=''}={})=>{if(calmo)return;cort?.remove();const c=cores.length>1?[cores[0],cores.at(-1)]:[cores[0]||LARANJA,cores[0]||LARANJA];cort=pos('cortina',lado(c[0],'pe')+lado(c[1],'pd')+`<div class="cartaz"><span class="rostos">${rostos}</span><b></b><small></small></div>`);cort.querySelector('b').textContent=titulo;cort.querySelector('small').textContent=sub;desde=performance.now();nota(150,0,.34,.1);nota(98,.3,.16,.16);
 await Promise.all([...cort.querySelectorAll('.pano')].map(x=>feito(x.animate([{transform:`translateX(${x.classList.contains('pe')?-104:104}%)`},{transform:'none'}],{duration:430,easing:'cubic-bezier(.5,0,.2,1)'}))))};
const abre=async(minimo=0)=>{const c=cort;if(!c)return;cort=null;await espera(Math.max(0,minimo-(performance.now()-desde)));c.style.pointerEvents='none';feito(c.querySelector('.cartaz').animate([{opacity:1,transform:'none'},{opacity:0,transform:'scale(1.25)'}],{duration:260,fill:'forwards'}));
 await Promise.all([...c.querySelectorAll('.pano')].map(x=>feito(x.animate([{transform:'none'},{transform:`translateX(${x.classList.contains('pe')?-104:104}%)`}],{duration:560,delay:90,easing:'cubic-bezier(.6,0,.3,1)',fill:'forwards'}))));c.remove()};
// --- sorteio: os rostos rodam em cada vaga e vao parando um a um. Clicar pula
const sorteio=async(titulo,duelos,rosto,cor)=>{if(calmo)return;const todos=duelos.flat();if(todos.length<2)return;const d=pos('sorteio',`<h1></h1><div class="vagas">${duelos.map(x=>`<div class="par">${x.map(()=>'<div class="vaga"><span></span><b>?</b></div>').join('<em>x</em>')}</div>`).join('')}</div>`);d.querySelector('h1').textContent=titulo;const vs=[...d.querySelectorAll('.vaga')],presa=new Set();let pula=false;d.onclick=()=>pula=true;
 const roda=()=>vs.forEach((v,i)=>{if(!presa.has(i))v.firstChild.innerHTML=rosto(todos[Math.floor(Math.random()*todos.length)])});roda();const gira=setInterval(()=>{roda();nota(700+Math.random()*250,0,.03,.022)},75);await espera(700);const passo=Math.min(430,3000/todos.length);
 for(let i=0;i<todos.length;i++){if(!pula)await espera(passo);presa.add(i);const v=vs[i],q=todos[i];v.style.setProperty('--c',cor(q));v.classList.add('presa');v.firstChild.innerHTML=rosto(q);v.lastChild.textContent=q.nome;if(!pula)nota(330*2**(i/7),0,.22,.12)}
 clearInterval(gira);await espera(pula?250:900);await feito(d.animate([{opacity:1},{opacity:0}],{duration:220,fill:'forwards'}));d.remove()};
// --- chamada: de quem e a vez, grande, sem travar a tela
const chama=(html,antesNome,nome,cor)=>{if(calmo)return;document.querySelector('.chamada')?.remove();const d=pos('chamada',`<span>${html}</span><small></small><b></b>`);d.style.setProperty('--c',cor);d.querySelector('small').textContent=antesNome;d.querySelector('b').textContent=nome;setTimeout(()=>d.remove(),1650)};
// --- cada tela entra em pecas, uma depois da outra
let ultima='';
const entrar=s=>{const id=s?.id;if(!s||id==ultima)return;const primeira=!ultima;ultima=id;if(calmo||primeira||id=='cantar'||id=='podio'||id=='passa')return;const l=[...s.children].flatMap(x=>x.matches('.duas,.modos')?[...x.children]:[x]).filter(x=>!x.hidden).slice(0,9);l.forEach((x,i)=>x.animate([{opacity:0,transform:'translateY(34px) scale(.97)'},{opacity:1,transform:'none'}],{duration:460,delay:i*60,easing:'cubic-bezier(.2,.9,.25,1.15)',fill:'backwards'}))};
const abertura=()=>window.abrirDesafina({festa:confete,tocar:p=>window.Desafina?.api('abertura',p).catch(()=>{})});
// --- alguem entrou pelo celular: o avatar pula na tela, em qualquer lugar do jogo. Cantando e so um aviso pequeno no alto.
// Vai na camada de cima de tudo porque quase sempre o codigo QR esta aberto nessa hora
const chegou=(html,nome,cor,cantando)=>{let d=document.querySelector('.chegadas');if(!d){d=document.createElement('div');d.className='chegadas';d.setAttribute('role','status');document.body.append(d);try{d.popover='manual'}catch{}}try{if(d.matches(':popover-open'))d.hidePopover();d.showPopover()}catch{}
 d.classList.toggle('mini',!!cantando);const e=document.createElement('div');e.className='chegada';e.style.setProperty('--c',cor);e.innerHTML=`<span class="cara2">${html}</span><b></b>`;e.querySelector('b').textContent=nome+' entrou!';while(d.children.length>3)d.firstChild.remove();d.append(e);
 if(!cantando&&!calmo)setTimeout(()=>{const r=e.firstChild.getBoundingClientRect();rajada(r.left+r.width/2,r.top+r.height/2,cor,40,.9)},260);
 setTimeout(()=>{const fim=()=>{e.remove();if(!d.children.length)try{d.hidePopover()}catch{}};if(calmo)fim();else{e.classList.add('vai');setTimeout(fim,320)}},cantando?2600:2500)};
return{chegou,abertura,fecha,abre,confete,estala,rajada,sorteio,chama,entrar,calmo}})();
