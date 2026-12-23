"use strict";
// Animacoes do jogo: cortina no comeco e no fim da musica, sorteio, chamada da vez, confete e entrada das telas.
// Nada aqui segura o jogo: com "menos movimento" ligado no Windows, tudo passa direto.
window.Festa=(()=>{
const calmo=matchMedia('(prefers-reduced-motion:reduce)').matches,espera=ms=>new Promise(f=>setTimeout(f,ms)),LARANJA='#ff7a1a',CORES=['#ff7a1a','#ffd23f','#27dcc3','#ff4d78','#3ea6ff','#f4f6fb'];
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
const sorteio=async(titulo,duelos,rosto,cor)=>{if(calmo)return;const todos=duelos.flat();if(todos.length<3)return;const d=pos('sorteio',`<h1></h1><div class="vagas">${duelos.map(x=>`<div class="par">${x.map(()=>'<div class="vaga"><span></span><b>?</b></div>').join('<em>x</em>')}</div>`).join('')}</div>`);d.querySelector('h1').textContent=titulo;const vs=[...d.querySelectorAll('.vaga')],presa=new Set();let pula=false;d.onclick=()=>pula=true;
 const roda=()=>vs.forEach((v,i)=>{if(!presa.has(i))v.firstChild.innerHTML=rosto(todos[Math.floor(Math.random()*todos.length)])});roda();const gira=setInterval(()=>{roda();nota(700+Math.random()*250,0,.03,.022)},75);await espera(700);const passo=Math.min(430,3000/todos.length);
 for(let i=0;i<todos.length;i++){if(!pula)await espera(passo);presa.add(i);const v=vs[i],q=todos[i];v.style.setProperty('--c',cor(q));v.classList.add('presa');v.firstChild.innerHTML=rosto(q);v.lastChild.textContent=q.nome;if(!pula)nota(330*2**(i/7),0,.22,.12)}
 clearInterval(gira);await espera(pula?250:900);await feito(d.animate([{opacity:1},{opacity:0}],{duration:220,fill:'forwards'}));d.remove()};
// --- chamada: de quem e a vez, grande, sem travar a tela
const chama=(html,antesNome,nome,cor)=>{if(calmo)return;document.querySelector('.chamada')?.remove();const d=pos('chamada',`<span>${html}</span><small></small><b></b>`);d.style.setProperty('--c',cor);d.querySelector('small').textContent=antesNome;d.querySelector('b').textContent=nome;setTimeout(()=>d.remove(),1650)};
// --- cada tela entra em pecas, uma depois da outra
let ultima='';
const entrar=s=>{const id=s?.id;if(!s||id==ultima)return;const primeira=!ultima;ultima=id;if(calmo||primeira||id=='cantar'||id=='podio'||id=='passa')return;const l=[...s.children].flatMap(x=>x.matches('.duas,.modos')?[...x.children]:[x]).filter(x=>!x.hidden).slice(0,9);l.forEach((x,i)=>x.animate([{opacity:0,transform:'translateY(34px) scale(.97)'},{opacity:1,transform:'none'}],{duration:460,delay:i*60,easing:'cubic-bezier(.2,.9,.25,1.15)',fill:'backwards'}))};
// --- abertura do jogo, no compasso de sons/abertura.wav
const abertura=async(pronto)=>{if(calmo)return;const d=pos('','<i class="luzona"></i>');d.id='abertura';let svg='';try{svg=await(await fetch('/ui/nome.svg')).text()}catch{d.remove();return}d.insertAdjacentHTML('beforeend',svg);const l=[1,2,3,4,5,6,7,8].map(i=>d.querySelector('#l'+i)),D=l[0],[,o1,o2,boca,ling]=D.children;for(const x of[o1,o2])x.style.transformOrigin='50% 50%';boca.style.transformOrigin='50% 0%';for(const x of D.children)x.style.transformBox='fill-box';
 let pula=false;const fim=new Promise(f=>{const x=()=>{pula=true;f()};d.addEventListener('pointerdown',x);addEventListener('keydown',x,{once:true});setTimeout(f,3900)});
 for(const x of l)x.style.opacity=0;const a=new Audio('/ui/sons/abertura.wav');a.volume=.75;let mudo=false;await new Promise(f=>{a.oncanplaythrough=f;a.onerror=f;setTimeout(f,900)});try{await a.play()}catch{mudo=true;window.Desafina?.api('abertura',{}).catch(()=>{})}
 const em=(x,t,q,dur,e='cubic-bezier(.2,.9,.3,1.4)')=>x?.animate(q,{delay:t*1000,duration:dur*1000,easing:e,fill:'both'}),aparece=(x,t)=>setTimeout(()=>x.style.opacity=1,t*1000);
 // o D cai, amassa e levanta
 aparece(D,.22);em(D,.22,[{transform:'translateY(-130vh) rotate(-14deg)'},{transform:'none'}],.28,'cubic-bezier(.6,0,1,.8)');D.animate([{transform:'none'},{transform:'scale(1.32,.62)',offset:.22},{transform:'scale(.88,1.16)',offset:.5},{transform:'scale(1.05,.95)',offset:.75},{transform:'none'}],{delay:500,duration:300});
 const abreBoca=(t,dur,q=1.14)=>boca.animate([{transform:'scale(1)'},{transform:`scale(1.04,${q})`,offset:.3},{transform:`scale(1.04,${q})`,offset:.75},{transform:'scale(1)'}],{delay:t*1000,duration:dur*1000});
 // canta uma letra por vez, para fora da boca
 [[1,.80],[2,.94],[3,1.08],[4,1.22],[6,2.20],[7,2.34]].forEach(([i,t])=>{aparece(l[i],t);em(l[i],t,[{transform:`translate(-${90+i*30}%,14%) scale(.1) rotate(-30deg)`},{transform:'translateY(-16%) scale(1.12) rotate(5deg)',offset:.55},{transform:'none'}],.32);abreBoca(t,.15)});
 // o i entra, desafina e cai para o lado
 aparece(l[5],1.36);em(l[5],1.36,[{transform:'translate(-200%,10%) scale(.1)'},{transform:'translateY(-18%) scale(1.1)',offset:.22},{transform:'none',offset:.36},{transform:'rotate(9deg)',offset:.5},{transform:'rotate(4deg)',offset:.6},{transform:'rotate(34deg) translateY(10%)'}],.62,'ease-in-out');abreBoca(1.36,.5,1.2);for(const p of l[5].children)p.animate([{fill:'#f4f6fb'},{fill:'#ff4d78',offset:.45},{fill:'#ff4d78',offset:.9},{fill:'#f4f6fb'}],{delay:1360,duration:900});
 for(const o of[o1,o2])o.animate([{transform:'none'},{transform:'translate(24%,6%) scale(1.25)',offset:.25},{transform:'translate(24%,6%) scale(1.25)',offset:.8},{transform:'none'}],{delay:1560,duration:560});
 l[5].animate([{transform:'rotate(34deg) translateY(10%)'},{transform:'translateY(-46%) rotate(-10deg) scale(1.08)',offset:.55},{transform:'none'}],{delay:2030,duration:300,fill:'forwards',easing:'cubic-bezier(.3,.8,.4,1)'});
 // coro: todo mundo pula em onda
 abreBoca(2.34,1.15,1.2);l.forEach((x,i)=>x.animate([{transform:'none'},{transform:'translateY(-22%) scale(1.04,1.1)'},{transform:'scale(1.06,.9)',offset:.72},{transform:'none'}],{delay:2430+i*55,duration:430,easing:'cubic-bezier(.3,.7,.4,1)'}));d.querySelector('.luzona').animate([{opacity:0,transform:'scale(.2)'},{opacity:1,transform:'scale(1)',offset:.3},{opacity:.8,transform:'scale(1.06)'}],{delay:2340,duration:1300,fill:'forwards'});setTimeout(()=>{if(!pula)confete()},2380);
 await fim;if(pula){a.pause();if(mudo)window.Desafina?.api('abertura',{parar:true}).catch(()=>{})}
 // o nome voa para o canto, onde ele mora
 const casa=document.getElementById('nomemarca'),n=d.querySelector('svg'),A=n.getBoundingClientRect(),B=casa.getBoundingClientRect(),b=d.animate([{background:'#070b14'},{background:'#070b1400'}],{duration:480,delay:90,fill:'forwards'});d.querySelector('.luzona').animate([{opacity:0}],{duration:240,fill:'forwards'});for(const x of l)x.style.opacity=1;casa.style.visibility='hidden';n.style.transformOrigin='0 0';
 await feito(n.animate([{transform:'none'},{transform:`translate(${B.left-A.left}px,${B.top-A.top}px) scale(${B.width/A.width})`}],{duration:pula?320:620,easing:'cubic-bezier(.6,0,.2,1)',fill:'forwards'}));casa.style.visibility='';await feito(b);d.remove()};
return{abertura,fecha,abre,confete,estala,sorteio,chama,entrar,calmo}})();
