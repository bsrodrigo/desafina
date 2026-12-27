"use strict";
// Cabe tudo na tela, sem rolar a pagina: em tela pequena encolhe o conjunto, e as listas crescem ate onde houver espaco.
// O zoom da pessoa vai por cima disso. Cantando, a letra e as notas ficam do tamanho certo e so o resto encolhe.
{const $=i=>document.getElementById(i),main=document.querySelector('main'),MENOR=.68;
// a menor altura em que cada lista ainda serve
const LISTAS={lduplas:240,lista2:300,lista3:300,lista5:300,lista6:230,pessoas:262,rlista:96,rank:230,turma:210,fases:230,lmics:250,srank:180,mrank:220};
let meu=1;try{meu=Math.min(1.6,Math.max(.5,+localStorage.zoom||1))}catch{}
const secao=()=>document.querySelector('main>section:not([hidden])');
// do que e preciso ver. No inicio, ate os modos: as musicas prontas ficam logo abaixo
const blocos=s=>s.id=='inicio'?[...s.children].slice(0,[...s.children].findIndex(e=>e.classList.contains('modos'))+1):[...s.children].flatMap(e=>e.classList.contains('duas')?[...e.children]:[e]);
const altura=l=>{let a=1e9,b=0;for(const e of l)if(e.offsetHeight){a=Math.min(a,e.offsetTop);b=Math.max(b,e.offsetTop+e.offsetHeight)}return Math.max(0,b-a)};
const cantando=()=>{const l=[$('doca'),$('cantar').querySelector('.topo')],p=$('pista');for(const e of l)e.style.zoom='';p.style.height='';if(innerWidth<=760)return;const cabe=()=>document.documentElement.scrollHeight<=innerHeight+1;for(let z=1;z>.62&&!cabe();z-=.06){l[0].style.zoom=z;l[1].style.zoom=Math.max(.82,z)}for(let h=26;h>17&&!cabe();h-=2)p.style.height=h+'vh'};
const caber=()=>{const s=secao();if(!s)return;const canta=s.id=='cantar';$('zoom').hidden=canta;if(canta)abreZoom(false);for(const c of document.querySelectorAll('.compet'))c.hidden=c.dataset.de!=s.id;$('zcem').textContent=Math.round(meu*100)+'%';
 if(canta||innerWidth<=760){main.style.zoom='';for(const id in LISTAS)$(id).style.removeProperty('--ate');if(canta)cantando();return}
 const ls=Object.keys(LISTAS).map($).filter(e=>s.contains(e)&&e.offsetParent),onde=ls.map(e=>e.scrollTop),l=blocos(s),livre=innerHeight-document.querySelector('header').offsetHeight-20*2-34;
 const medida=k=>{for(const e of ls)e.style.setProperty('--ate',LISTAS[e.id]*k+'px')};const cabe=z=>{main.style.zoom=z;return altura(l)*z<=livre+1};
 // listas folgadas se couber sem encolher demais; senao, no minimo delas
 medida(1.22);if(!cabe(MENOR+.06))medida(1);let z=1;if(s.id=='hist'||s.id=='busca')z=Math.max(.8,Math.min(1,innerHeight/800));else if(!cabe(1)){let a=MENOR,b=1;if(cabe(a))for(let k=0;k<5;k++){const m=(a+b)/2;cabe(m)?a=m:b=m}z=a}
 main.style.zoom=z*meu;
 // o espaco que sobrou vai para as listas que ainda tem o que mostrar, em cada coluna
 for(let k=0;k<4;k++)for(const p of l){const r=ls.filter(e=>p.contains(e)&&e.scrollHeight>e.clientHeight+1);if(!r.length)continue;const sobra=(livre/(z*meu)-p.offsetHeight)/r.length;if(sobra>4)for(const e of r)e.style.setProperty('--ate',Math.min(e.scrollHeight+2,parseFloat(e.style.getPropertyValue('--ate'))+sobra)+'px')}
 ls.forEach((e,i)=>{if(onde[i])e.scrollTop=onde[i]})};
let marcado=0;const depois=()=>{if(marcado)return;marcado=setTimeout(()=>{marcado=0;caber()},50)};
new MutationObserver(l=>{if((secao()?.id!='cantar'||l.some(m=>m.target.id=='multi'||m.target.id=='vozesdoca'||m.target.id=='turno'&&m.type=='attributes'))&&l.some(m=>m.type=='childList'?[...m.addedNodes,...m.removedNodes].length:true))depois()}).observe(main,{childList:true,subtree:true,attributes:true,attributeFilter:['hidden']});addEventListener('resize',depois);
const muda=v=>{meu=Math.round(Math.min(1.6,Math.max(.5,v))*10)/10;try{localStorage.zoom=meu}catch{}window.Desafina?.som.toque();caber()};
const abreZoom=v=>{$('zpop').hidden=!v;$('zlupa').setAttribute('aria-expanded',v)};
$('zlupa').onclick=()=>{window.Desafina?.som.toque();abreZoom($('zpop').hidden)};addEventListener('pointerdown',e=>{if(!e.target.closest?.('#zoom'))abreZoom(false)});addEventListener('keydown',e=>{if(e.key=='Escape'&&!$('zpop').hidden){e.stopImmediatePropagation();abreZoom(false);$('zlupa').focus()}},true);
$('zmenos').onclick=()=>muda(meu-.1);$('zmais').onclick=()=>muda(meu+.1);$('zcem').onclick=()=>muda(1);
window.Caber=caber;document.fonts?.ready.then(caber);caber()}
