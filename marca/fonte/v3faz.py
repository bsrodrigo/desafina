import v2, v2faz
from v2faz import *
FG='/home/claude/app/desafina/ui/fontes/figtree.woff2'
def letraF(ch,peso=900):
    g,a=glifo(FG,ch,1000,wght=peso);return macia(g,16,6)
xh=-glifo(FG,'x',1000,wght=900)[0].bounds[1];cap=-glifo(FG,'D',1000,wght=900)[0].bounds[1];print('x',xh,'cap',cap)
def nome3(iRosa):
    L=[];C=palavra(True,None)[0];b=caixa([C]);s=(cap+34)/(b[3]-b[1])
    C=[(n,p.transform(s,0,0,s,-s*b[0],14-s*b[3]),c) for n,p,c in C];L.append(C);x=caixa([C])[2]+20
    for ch in 'esafina':
        if ch=='i':
            w=162;t=rr(0,-xh,w,xh,40);p=rr(-8,-xh-212,w+16,166,83)
            if iRosa:
                # o i e um microfone: cabeca redonda com a grade, e o cabo que afina embaixo
                R=112;cy=-xh-108;cx=w/2
                cab=mov(rr(-R,-R,2*R,2*R,R),cx,cy)
                if iRosa>=2:cab=op(cab,rr(cx-R-9,cy+32,2*R+18,28,.01),PathOp.DIFFERENCE)      # aro
                if iRosa>=3:
                    for dx in(-38,38):cab=op(cab,rr(cx+dx-9,cy-62,18,74,9),PathOp.DIFFERENCE)   # grade
                q=Path();n=q.getPen();tw,bw=84,56;y0=-xh+48;y1=34
                n.moveTo((cx-tw,y0));n.lineTo((cx+tw,y0));n.lineTo((cx+bw,y1));n.lineTo((cx-bw,y1));n.closePath()
                hs=macia(q,30,0)
                hs=rot(hs,14,cx,-xh/2);cab=rot(cab,14,cx,-xh/2)
                L.append([('haste',mov(hs,x+42,30),RO),('ponto',mov(cab,x+42,30),RO)]);x+=w+152
            else:L.append([('haste',mov(t,x,0),BR),('ponto',mov(p,x,0),BR)]);x+=w+24
            continue
        g=letraF(ch);q=g.bounds;L.append([('l',mov(g,x-q[0],0),BR)]);x+=q[2]-q[0]+20
        if ch=='f':x-=22
    return L
for k,i in(('7',2),):
    L=nome3(i);b=caixa(L);sai(k+'-nome',svg(L,vb(b),ID));sai(k+'-nome-escuro',svg(tinta(L),vb(b),ID))
