"use strict";
// quem esta com o celular aparece na tela inicial, e o celular tambem vira mouse: aponta pra tela e clica dali mesmo
{const{$,txt,api,som,estado,tela,calmo}=window.Desafina,{caraDe:rosto,corDaPessoa:corDe}=window.Desafina.disputa;

// --- tela inicial: o QR e quem ja entrou
let pedindo=0,estavam=null;
const qr=async()=>{if(pedindo)return;pedindo=1;try{const r=await api('celular',{ver:true});$('qrmini').innerHTML=r.svg;$('qrcasa').hidden=false}catch{$('qrcasa').hidden=true;setTimeout(qr,20000)}finally{pedindo=0}};
$('qrcasa').onclick=()=>$('jcel').click();
const turma=()=>{const l=estado()?.celulares||[],k=l.map(c=>[c.id,c.nome,c.av,c.cor,c.mudo].join()).join('|');if(k===estavam)return;const velhos=new Set((estavam||'').split('|').map(x=>x.split(',')[0]));
 $('presentes').hidden=!l.length;$('presentes').innerHTML=l.map(c=>`<li data-cel="${txt(c.id)}" class="${estavam!=null&&!velhos.has(c.id)?'chegou':''}${c.mudo?' mudo':''}" style="--c:${corDe(c)}"><span class="cara">${rosto(c)}</span><b>${txt(c.nome)}</b></li>`).join('');
 if(estavam!=null&&l.some(c=>!velhos.has(c.id))&&tela()=='inicio')som.toque();estavam=k;for(const id of[...setas.keys()])if(!l.some(c=>c.id==id))tirar(id)};
const falando=n=>{if(tela()!='inicio')return;for(const li of $('presentes').children)li.style.setProperty('--n',n[li.dataset.cel]||0)};

// --- as setas, uma por celular
const camada=document.createElement('div');camada.id='setas';camada.popover='manual';camada.setAttribute('aria-hidden','true');document.body.append(camada);
const setas=new Map();let rodando=false,janelas=-1;
const CLICAVEL='button:not(:disabled),a[href],input:not(:disabled):not([type=file]),select:not(:disabled),textarea,label,summary,[role=button],.sorteio,#abertura';
const VOLTA=[[0,0],[0,-14],[0,14],[-14,0],[14,0],[-20,-20],[20,-20],[-20,20],[20,20],[0,-28],[0,28],[-28,0],[28,0]];
// quem aponta de longe erra por pouco: vale o botao mais perto
const alvo=(x,y)=>{for(const[a,b]of VOLTA){const e=document.elementFromPoint(x+a,y+b)?.closest?.(CLICAVEL);if(e)return e}return null};
const TEXTO='textarea,input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=file])';
// avisa o celular que a seta esta num campo de texto: la o teclado so abre se for no proprio toque
const avisarCampo=(id,s)=>{const c=s.mira?.matches(TEXTO)?s.mira:null;if(c==s.sobre)return;s.sobre=c;api('celular',{id,mira:c&&{v:c.value,r:c.getAttribute('aria-label')||c.placeholder||'Escreva'}}).catch(()=>{})};
const largar=s=>{if(s.mira){s.mira.classList.remove('mirado');s.mira=null}};
const tirar=id=>{const s=setas.get(id);if(!s)return;largar(s);s.el.remove();setas.delete(id);if(!setas.size&&camada.matches(':popover-open'))camada.hidePopover()};
const porNaFrente=()=>{const n=document.querySelectorAll('dialog[open]').length;if(n==janelas&&camada.matches(':popover-open'))return;janelas=n;if(camada.matches(':popover-open'))camada.hidePopover();camada.showPopover()};
const pegar=id=>{let s=setas.get(id);const c=(estado()?.celulares||[]).find(c=>c.id==id);if(!c)return null;const k=[c.nome,c.av,c.cor].join();
 if(!s){s={el:document.createElement('div'),x:innerWidth/2,y:innerHeight/2,tx:innerWidth/2,ty:innerHeight/2,id,n:-1,k:'',mira:null,olhou:0};s.el.className='seta';s.el.style.transform=`translate(${s.x}px,${s.y}px)`;camada.append(s.el);setas.set(id,s)}
 if(s.k!=k){s.k=k;s.cor=corDe(c);s.el.style.setProperty('--c',s.cor);s.el.innerHTML=`<svg viewBox="0 0 28 32" aria-hidden="true"><path d="M3 2.500 24.500 18 14.600 19.400 9.300 28.500z"/></svg><span>${rosto(c)}<b>${txt(c.nome)}</b></span>`}
 s.visto=performance.now();if(!rodando){rodando=true;requestAnimationFrame(quadro)}return s};
const quadro=h=>{for(const[id,s]of setas){if(h-s.visto>6000){tirar(id);continue}const f=calmo?1:.5;s.x+=(s.tx-s.x)*f;s.y+=(s.ty-s.y)*f;s.el.style.transform=`translate(${s.x.toFixed(1)}px,${s.y.toFixed(1)}px)`;
  if(h-s.olhou>70){s.olhou=h;const m=alvo(s.tx,s.ty);if(m!=s.mira||m&&!m.classList.contains('mirado')){largar(s);if(m){s.mira=m;m.style.setProperty('--mira',s.cor);m.classList.add('mirado')}}avisarCampo(id,s);(document.elementFromPoint(s.tx,s.ty)||document.body).dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:s.tx,clientY:s.ty}))}}
 if(setas.size){porNaFrente();requestAnimationFrame(quadro)}else rodando=false};
const clicar=s=>{const x=s.tx,y=s.ty;s.x=x;s.y=y;const o=document.createElement('i');o.className='toque';o.style.cssText=`left:${x}px;top:${y}px;--c:${s.cor}`;camada.append(o);setTimeout(()=>o.remove(),500);s.el.classList.remove('bate');void s.el.offsetWidth;s.el.classList.add('bate');
 const e=alvo(x,y)||document.elementFromPoint(x,y);if(!e)return;window.Desafina.disputa.clicouDe(s.id);const p={bubbles:true,cancelable:true,clientX:x,clientY:y,button:0};
 e.dispatchEvent(new PointerEvent('pointerdown',p));e.dispatchEvent(new PointerEvent('pointerup',p));
 if(e.matches('input[type=range]')){const b=e.getBoundingClientRect(),q=Math.max(0,Math.min(1,(x-b.left)/b.width)),a=+(e.min||0),z=+(e.max||100);e.value=a+(z-a)*q;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));return}
 // a lista do sistema so abre com clique de verdade: aqui cada clique passa para a proxima opcao
 if(e.matches('select')){const n=e.options.length;if(n<2)return;let i=e.selectedIndex;do i=(i+1)%n;while(e.options[i].disabled&&i!=e.selectedIndex);e.selectedIndex=i;e.dispatchEvent(new Event('change',{bubbles:true}));return}
 if(e.matches(TEXTO)){s.campo=e;e.focus()}if(e.click)e.click();else e.dispatchEvent(new MouseEvent('click',p))};
const rolar=(s,q)=>{let e=document.elementFromPoint(s.tx,s.ty);const d=q*innerHeight*2.6;for(;e&&e!=document.body&&e!=document.documentElement;e=e.parentElement){if(e.scrollHeight>e.clientHeight+4&&/auto|scroll/.test(getComputedStyle(e).overflowY)){e.scrollBy(0,d);return}if(e.matches('dialog'))return}scrollBy({top:d,behavior:'instant'})};
const rato=o=>{if(o.f=='fim'){tirar(o.id);return}const s=pegar(o.id);if(!s)return;
 if(o.f=='mover'){if(o.n<=s.n&&s.n-o.n<1e4)return;s.n=o.n}if(o.x!=null){s.tx=o.x*(innerWidth-1);s.ty=o.y*(innerHeight-1)}if(o.f=='texto'||o.f=='enter'){const c=s.campo?.isConnected?s.campo:null;if(!c)return;if(o.f=='texto'){c.value=o.v;c.dispatchEvent(new Event('input',{bubbles:true}))}else if(c.form)c.form.requestSubmit();else{c.dispatchEvent(new Event('change',{bubbles:true}));c.blur()}return}if(o.f=='clique')clicar(s);else if(o.f=='rola')rolar(s,o.dy)};
window.Desafina.rato={rato,falando,turma,qr};turma();qr()}
