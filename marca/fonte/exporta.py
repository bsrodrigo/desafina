from marcas import *
import os
OUT=R+'final/';os.makedirs(OUT,exist_ok=True)
X='<svg xmlns="http://www.w3.org/2000/svg" viewBox="%s">%s</svg>\n'
f=lambda p,c,dd=1:f'<path fill="{c}" d="{d(p,dd)}"/>'
def grupos(S): return ''.join(f'<g id="{n}">{f(p,c)}</g>' for n,p,c in S)
def nome(L,cor=None):
    o=''
    for i,l in enumerate(L):
        ps=[(p,cor or c) for p,c in l]
        o+=f'<g id="l{i+1}">'+''.join(f(p,c) for p,c in ps)+'</g>'
    return o
def vb(c,m=0): return ' '.join('%.0f'%v for v in(math.floor(c[0]-m),math.floor(c[1]-m),math.ceil(c[2]-c[0]+2*m)+1,math.ceil(c[3]-c[1]+2*m)+1))
def grava(n,v,c):
    open(OUT+n,'w').write(X%(v,c));t=os.path.getsize(OUT+n)
    if t>40000:print('GRANDE',n,t)
def centra(S,k):
    c=caixa([p for _,p,_ in S]);s=k/max(c[2]-c[0],c[3]-c[1]);dx=256-s*(c[0]+c[2])/2;dy=256-s*(c[1]+c[3])/2
    return [(n,p.transform(s,0,0,s,dx,dy),c_) for n,p,c_ in S]
fundo=lambda c:f'<g id="fundo">{f(rc(0,0,512,512,(116,)*4),c)}</g>'
FD=[O,'#18233f',Y,P]
for i in range(4):
    S=centra(SIM[i](),496);N1=NOM[i]();c=caixa([p for l in N1 for p,_ in l])
    grava(f'{i+1}-simbolo.svg','0 0 512 512',grupos(S))
    if i==0:I=[('a',cruz(s1b()[0][1],rc(0,0,512,512,(116,)*4)),N)]
    else:I=centra(SIM[i](),[0,368,388,368][i])
    if i==2:I=[(n,mov(p,6,0),c_) for n,p,c_ in I]
    if i==3:I=[(n,p,{'d':Y,'eco1':W,'eco2':W}[n]) for n,p,c_ in I]
    grava(f'{i+1}-icone.svg','0 0 512 512',fundo(FD[i])+grupos(I))
    grava(f'{i+1}-nome.svg',vb(c),nome(N1))
    grava(f'{i+1}-nome-escuro.svg',vb(c),nome(boca(True) if i==2 else N1,N))
    # lockup: nas opcoes 1 e 3 o simbolo e uma letra solta e leria 'aDesafina', entao vai o icone
    a=c[3]-c[1];L2=N1;tile=i in(0,2)
    if i==2:L2=boca(liso=True)
    c=caixa([p for l in L2 for p,_ in l])
    S2=[('fundo',rc(0,0,512,512,(116,)*4),FD[i])]+I if tile else S
    cs=caixa([p for _,p,_ in S2]);s=[1,1.04,1.04,1][i]*a/(cs[3]-cs[1]);g_=a*[.2,.3,.2,.26][i];y=(c[1]+c[3])/2-s*(cs[1]+cs[3])/2
    S2=[(n,p.transform(s,0,0,s,c[0]-g_-s*cs[2],y),k_) for n,p,k_ in S2]
    c2=caixa([p for _,p,_ in S2]+[p for l in L2 for p,_ in l])
    grava(f'{i+1}-completo.svg',vb(c2),f'<g id="simbolo">{grupos(S2)}</g><g id="nome">{nome(L2)}</g>')
T=['Esticada','Fora do tom','Boca','Onda'];h='''<style>body{margin:0;background:#070b14;color:#8b95ab;font:500 17px sans-serif;width:1600px}section{padding:34px 44px;border-bottom:1px solid #1b2436}h2{color:#f4f6fb;font-size:19px;margin:0 0 18px}
.l{display:grid;grid-template-columns:840px 1fr;gap:40px;align-items:center}.i{display:flex;gap:22px;align-items:center}.o{background:#ff7a1a;border-radius:22px;padding:24px 30px;display:inline-block}</style>'''
for i,t in enumerate(T):
    n=f'final/{i+1}-';im=lambda a,st:f'<img src="{n}{a}.svg" style="{st}">'
    h+=f'<section><h2>{i+1}. {t}</h2><div class=l>{im("nome","width:820px;max-height:270px")}<div><div class=i>'+''.join(im('icone',f'width:{k}px') for k in(128,48,24))+''.join(im('simbolo',f'width:{k}px') for k in(100,48,24))+f'</div><div style="margin:26px 0 22px">{im("completo","height:64px")}</div><div class=o>{im("nome-escuro","height:80px;display:block")}</div> {im("nome","height:20px;margin-left:16px")}</div></div></section>'
open('folha.html','w').write(h)
