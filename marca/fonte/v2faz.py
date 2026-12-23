from v2 import *
import json
AZ='#18233f';AM='#ffd23f'
# --- letras: Anybody 92/800 (a do site), cantos macios, espaco apertado, D e i refeitos
def dcheio(w,h,r,bojo):
    "silhueta de D: lado esquerdo reto de canto macio, bojo redondo"
    q=Path();n=q.getPen();k=.5523;b=bojo
    n.moveTo((r,0));n.lineTo((w-b,0));n.curveTo((w-b+k*b,0),(w,h/2-(1-k)*0-h/2*k),(w,h/2));n.curveTo((w,h/2+h/2*k),(w-b+k*b,h),(w-b,h));n.lineTo((r,h));n.curveTo((r-k*r,h),(0,h-r+k*r),(0,h-r));n.lineTo((0,r));n.curveTo((0,r-k*r),(r-k*r,0),(r,0));n.closePath();return q
def letra(ch,w=92):
    g,a=glifo(AN,ch,1000,wdth=w,wght=800);return macia(g,20,7),a
def ii(cor_ponto=True):
    "o i e uma nota da pista: pilula e bolinha"
    return rr(0,-585,172,585,86),rr(-4,-800,180,170,85)
def palavra(face,onda,ang=15):
    L=[];x=0
    H=690
    if face:
        c=dcheio(640,H,120,330);c=mov(c,0,-H+6)
        olho=lambda cx:rr(cx-37,-560,74,104,37)
        boca=Path();n=boca.getPen();n.moveTo((150,-370));n.lineTo((478,-370));n.curveTo((512,-370),(526,-344),(520,-312));n.curveTo((500,-180),(420,-96),(314,-96));n.curveTo((208,-96),(128,-180),(108,-312));n.curveTo((102,-344),(116,-370),(150,-370));n.closePath()
        ling=op(boca,rr(184,-192,260,190,94),PathOp.INTERSECTION)
        L.append([('corpo',c,LA),('olho1',olho(212),TI),('olho2',olho(404),TI),('boca',boca,TI),('lingua',ling,RO)]);x=640+34
    else:
        g=op(dcheio(610,H-15,42,300),mov(dcheio(610-2*158,H-15-2*150,30,150),158,150),PathOp.DIFFERENCE);L.append([('l',mov(g,0,-H+15),BR)]);x=610+34
    for ch in 'esafina'[0:]:
        if ch=='i':
            t,p=ii();cx=x+118;t=rot(t,ang,86,-300);p=rot(p,ang,86,-300)
            dx=x+70;L.append([('haste',mov(t,dx,92),RO),('ponto',mov(p,dx-8,60),RO)]);x+=338;continue
        g,a=letra(ch);b=g.bounds;L.append([('l',mov(g,x-b[0],0),BR)]);x+=b[2]-b[0]+30
        if ch=='f':x-=26
    W=x
    if onda:
        A,P=onda
        f=lambda X,Y:(X+6*math.sin(Y/210),Y*(1+.10*math.sin(2*math.pi*X/W*1.05+.4))+A*math.sin(2*math.pi*X/W*P+2.6))
        L=[[(n,warp(p,f),c) if n not in('olho1','olho2','boca','lingua') else (n,warp(p,f),c) for n,p,c in l] for l in L]
    return L
def caixa(L):
    bs=[p.bounds for l in L for _,p,_ in l];return min(b[0] for b in bs),min(b[1] for b in bs),max(b[2] for b in bs),max(b[3] for b in bs)
def svg(L,vb,ids,extra=''):
    g=''.join(f'<g id="{i}">'+''.join(f'<path fill="{c}" d="{d(p)}"/>' for _,p,c in l)+'</g>' for i,l in zip(ids,L));return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}">{extra}{g}</svg>'
def vb(b,m=0):return ' '.join('%.0f'%v for v in(b[0]-m,b[1]-m,b[2]-b[0]+2*m,b[3]-b[1]+2*m))
def ajusta(L,x,y,w,h):
    b=caixa(L);s=min(w/(b[2]-b[0]),h/(b[3]-b[1]));ox=x+(w-s*(b[2]-b[0]))/2-s*b[0];oy=y+(h-s*(b[3]-b[1]))/2-s*b[1]
    return [[(n,p.transform(s,0,0,s,ox,oy),c) for n,p,c in l] for l in L]
def tinta(L):   # uma cor: o que e furo (olhos, boca) vira vazado
    o=[]
    for l in L:
        if l[0][0]=='corpo':
            c=l[0][1]
            for n,p,_ in l[1:4]:c=op(c,p,PathOp.DIFFERENCE)
            o.append([('l',U(c,l[4][1]),TI)])
        else:o.append([(n,p,TI) for n,p,_ in l])
    return o
# --- simbolo A: um D inteiro fatiado em notas, e uma fatia sai do lugar
def cantos(x,y,w,h,tl,tr_,br,bl):
    q=Path();n=q.getPen();k=1-.5523
    n.moveTo((x+tl,y));n.lineTo((x+w-tr_,y));n.curveTo((x+w-tr_*k,y),(x+w,y+tr_*k),(x+w,y+tr_));n.lineTo((x+w,y+h-br));n.curveTo((x+w,y+h-br*k),(x+w-br*k,y+h),(x+w-br,y+h));n.lineTo((x+bl,y+h));n.curveTo((x+bl*k,y+h),(x,y+h-bl*k),(x,y+h-bl));n.lineTo((x,y+tl));n.curveTo((x,y+tl*k),(x+tl*k,y),(x+tl,y));n.closePath();return q
def fatias():
    "as notas da pista montam o D: esquerda reta, bojo redondo, e uma nota rosa que escapa"
    h,g,e=106,18,150;c=lambda k:k*(h+g);q=22
    return [[('nota1',cantos(0,0,372,h,46,92,q,q),LA)],[('nota2a',cantos(0,c(1),e,h,q,q,q,q),LA)],[('notab',cantos(262,c(1),196,h,q,84,q,q),LA)],
            [('nota3a',cantos(0,c(2),e,h,q,q,q,q),LA)],[('fora',mov(rot(rr(0,0,196,88,44),-13,98,44),296,c(2)+13),RO)],[('nota4',cantos(0,c(3),372,h,q,q,92,46),LA)]]
ID=[f'l{i}' for i in range(1,9)]
def carinha():return palavra(True,None)[:1]
def ecos(x,cor):
    r=[]
    for k,(dx,a) in enumerate(((6,140),(118,235))):
        q=Path();n=q.getPen();n.moveTo((x+dx,-232-a));n.curveTo((x+dx+a*.55,-232-a*.4),(x+dx+a*.55,-232+a*.4),(x+dx,-232+a));q.stroke(72,LineCap.ROUND_CAP,LineJoin.ROUND_JOIN,4);q.convertConicsToQuads(.05);q.simplify(fix_winding=True);r.append([(f'eco{k+1}',q,cor)])
    return r
def sai(nome,s):open('v2/'+nome+'.svg','w').write(s)
F='<path fill="%s" d="M116 0H396C460.1 0 512 51.900 512 116V396C512 460.100 460.100 512 396 512H116C51.900 512 0 460.100 0 396V116C0 51.900 51.900 0 116 0Z"/>'
for k,(face,onda) in {'5':(False,None),'6':(True,(74,1.12))}.items():
    L=palavra(face,onda);b=caixa(L);sai(k+'-nome',svg(L,vb(b),ID));sai(k+'-nome-escuro',svg(tinta(L),vb(b),ID))
    if k=='5':S=fatias();ids=['nota1','nota2a','notab','nota3a','fora','nota4'];fundo=AZ;cx=(88,88,336,336)
    else:S=carinha()+ecos(720,RO);ids=['cara','eco1','eco2'];fundo=AM;cx=(40,86,436,340)
    sai(k+'-simbolo',svg(ajusta(S,0,0,512,512),'0 0 512 512',ids));sai(k+'-icone',svg(ajusta(S,*cx),'0 0 512 512',ids,F%fundo))
    if k=='5':
        h=b[3]-b[1];S2=ajusta(S,b[0]-900,-690,760,700);T=S2+L;sai(k+'-completo',svg(T,vb(caixa(T)),ids+ID))
    else:sai(k+'-completo',svg(L+ [],vb(b),ID))
