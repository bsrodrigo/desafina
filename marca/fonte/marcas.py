from letras import *
W='#f4f6fb';O='#ff7a1a';Y='#ffd23f';P='#ff4d78';T='#27dcc3';N='#0a0e18';NV='#0d1424'
AN='/home/claude/app/site/fontes/anybody.woff2'
def anel(x,y,w,h,t,re,rd):
    "D/bojo: contorno de fora menos o de dentro, raio esquerdo e direito"
    def f(x,y,w,h,re,rd):
        q=Path();p=q.getPen();re=max(re,0);rd=min(rd,h/2,w-re);k=K;X,Yy=x+w,y+h
        p.moveTo((x+re,y));p.lineTo((X-rd,y));p.curveTo((X-rd+k*rd,y),(X,y+rd-k*rd),(X,y+rd));p.lineTo((X,Yy-rd));p.curveTo((X,Yy-rd+k*rd),(X-rd+k*rd,Yy),(X-rd,Yy));p.lineTo((x+re,Yy))
        if re:p.curveTo((x+re-k*re,Yy),(x,Yy-re+k*re),(x,Yy-re));p.lineTo((x,y+re));p.curveTo((x,y+re-k*re),(x+re-k*re,y),(x+re,y))
        else:p.lineTo((x,y))
        p.closePath();return q
    a=f(x,y,w,h,re,rd);b=f(x+t,y+t,w-2*t,h-2*t,max(0,re-t),max(rd-t,min(rd*.45,(w-2*t)*.6)));return sub(a,b)
def rc(x,y,w,h,r):
    "retangulo com um raio por canto: se, sd, id, ie"
    q=Path();p=q.getPen();X,Y_=x+w,y+h;a,b,c,e=r;k=1-K
    p.moveTo((x+a,y));p.lineTo((X-b,y));p.curveTo((X-b*k,y),(X,y+b*k),(X,y+b));p.lineTo((X,Y_-c));p.curveTo((X,Y_-c*k),(X-c*k,Y_),(X-c,Y_))
    p.lineTo((x+e,Y_));p.curveTo((x+e*k,Y_),(x,Y_-e*k),(x,Y_-e));p.lineTo((x,y+a));p.curveTo((x,y+a*k),(x+a*k,y),(x+a,y));p.closePath();return q
def esp(p,cx): return p.transform(-1,0,0,1,2*cx,0)
def poe(ls,g):
    "ls: [(path,cor,dy,ajuste)] -> encosta pelas caixas com o vao g + ajuste"
    x=0;o=[]
    for p,c,dy,aj in ls:
        b=p.bounds;x+=aj;o.append([(mov(p,x-b[0],dy),c)]);x+=b[2]-b[0]+g
    return o
def pontos(p):
    return [P[-1] for v,P in warp(p,lambda x,y:(x,y),14) if P]
def distancia(ps,g):
    "aproxima as letras ate a menor distancia real entre elas ser g (numero ou lista)"
    from shapely.geometry import MultiPoint
    from shapely import distance
    o=[ps[0]]
    for i,l in enumerate(ps[1:]):
        G=g[i] if isinstance(g,list) else g
        A=MultiPoint([q for p,_ in o[-1] for q in pontos(p)]);pts=[q for p,_ in l for q in pontos(p)]
        x0=A.bounds[2]-min(q[0] for q in pts)+G;a,b=x0-160,x0
        for _ in range(16):
            m=(a+b)/2
            # valida so se a letra toda esta alem: procura de fora pra dentro
            if distance(A,MultiPoint([(x+m,y) for x,y in pts]))>=G:b=m
            else:a=m
        o.append([(mov(p,b),c) for p,c in l])
    return o
# 1 ESTICADA -----------------------------------------------------------
def esticada():
    X,H,t=430,590,88;g=30
    def D(w):return anel(0,-H,w,H,t,0,min(w-20,150))
    def L(c,w,r=130):return letra(c,w,X,H,t,r=r)
    def a(w):
        R=min(w*.5,X*.31);h=X*.62
        bojo=cruz(esp(anel(0,-h,w,h,t,0,R),w/2),ret(-9,-h-9,w-t/2+9,h+18))
        return uni(traco(lambda p:corda(p,[(w*.05 if w<400 else 70,-X+t/2),(w-t/2,-X+t/2),(w-t/2,0)],min(w/2,150)),t,LineCap.BUTT_CAP),bojo)
    i=uni(ret(0,-X,t,X),ret(0,-H,t,t))
    f=uni(traco(lambda p:corda(p,[(62+t/2,0),(62+t/2,-H+t/2),(222,-H+t/2)],120),t,LineCap.BUTT_CAP),ret(0,-X,222,t))
    return poe([(D(246),W,0,0),(L('e',240),W,0,0),(L('s',244),W,0,0),(a(262),W,0,-2),(f,W,0,-6),(i,W,0,0),(L('n',430),W,0,0),(a(1040),O,0,0)],g)
def a_seg(w,X,t,arm,r):
    h=X*.62;R=h/2
    bojo=cruz(esp(anel(0,-h,w,h,t,0,R),w/2),ret(-9,-h-9,w-t/2+9,h+18))
    return uni(traco(lambda p:corda(p,[(arm,-X+t/2),(w-t/2,-X+t/2),(w-t/2,0)],r),t,LineCap.BUTT_CAP),bojo)
def s1(): return [('a',mov(a_seg(488,356,82,40,130),12,434),O)]
def s1b(): return [('a',mov(a_seg(376,300,74,-190,118),62,408),N)]
# 2 FORA DO TOM --------------------------------------------------------
def fora():
    X,H,t=400,560,104;R=t/2
    P_=lambda *pts,r=9e9:traco(lambda p:corda(p,pts,r),t)
    D=anel(0,-H,430,H,t,44,270)
    m=t/2;x=X-t
    e=P_((m,-X/2),(380-m,-X/2),(380-m,-m-x),(m,-m-x),(m,-m),(380-m-26,-m),r=[1,x/2,x/2+20,x/2+20])
    s=letra('s',330,X,H,t,True)
    a=lambda:uni(esp(anel(0,-X,376,X,t,46,X/2),188),ret(376-t,-X,t,X,R))
    f=uni(P_((70+m,-m),(70+m,-H+m),(70+m+126,-H+m),r=100),P_((m,-X+m),(246-m,-X+m)))
    n=letra('n',350,X,H,t,True)
    i=rot(uni(ret(0,-X,t,X,R)),16,m,-X/2);dot=elipse(0,0,60)
    ls=poe([(D,W,0,0),(e,W,0,0),(s,W,-46,0),(a(),W,-92,0),(f,W,-46,-2),(i,P,86,-4),(n,W,0,-10),(a(),W,-46,0)],26)
    b=ls[5][0][0].bounds;ls[5].append((mov(dot,b[2]-30,-H+50),P));return distancia(ls,[32,34,36,34,34,36,36])
def s2(v=1):
    h=94;g=22;y0=35;L=lambda k:y0+k*(h+g)
    B=lambda x,k,w:ret(x,L(k),w,h,h/2)
    p=[rot(B(326,1,176),-16,414,L(1)+h/2),rot(B(300,2,176),-14,400,L(2)+h/2),mov(rot(B(270,1,176),-14,358,L(1)+h/2),46,-14)][v]
    o=B(272,2 if v!=1 else 1,176)
    return [('nota1',B(24,0,300 if v!=2 else 262),O),('nota2a',B(24,1,136),O),('nota3a',B(24,2,136),O),('notab',o,O),('fora',p,P),('nota4',B(24,3,300),O)]
# 3 BOCA ---------------------------------------------------------------
def dface(k=1):
    "D criatura em caixa 0..460 x 0..560"
    c=rc(0,0,470,560,(86,250,250,86))
    olhos=[elipse(174,174,34,39),elipse(320,174,34,39)]
    boca=svgp('M132 268H350C376 268 390 284 386 310C374 400 322 456 246 456C168 456 112 398 104 312C102 284 112 268 132 268Z')
    lingua=cruz(elipse(240,450,96,62),engorda(boca,1.5))
    return c,olhos,boca,lingua
def boca(escuro=False,liso=False):
    X=400
    c,ol,bo,li=dface();D=sub(c,mov(esc(bo,1.02,1.12,245,362),-14,-76)) if liso else sub(c,*ol,bo) if escuro else c
    e=sub(ret(0,-X,400,X,196),svgp('M128 -236C134 -286 160 -304 200 -304S266 -286 272 -236Q272 -226 262 -226H138Q128 -226 128 -236Z'),F((236,-124),(520,-150),w=44))
    s=sub(rc(0,-X,376,X,(150,140,150,140)),F((196,-276),(520,-262),w=44),F((-140,-138),(180,-124),w=44))
    def a():return sub(rc(0,-X,396,X,(170,176,54,140)),F((-120,-292),(150,-270),w=44),elipse(202,-126,38,50))
    f=uni(rc(58,-612,250,146,(130,73,73,0)),rc(58,-500,172,500,(0,0,60,60)),ret(0,-X+4,296,122,54))
    i=ret(0,-X,172,X,60)
    n=sub(rc(0,-X,392,X,(60,176,58,58)),F((196,60),(196,-216),w=48))
    q=lambda p:arredonda(p,15)
    ls=poe([(D,W if liso else O,-560,0),(q(e),W,0,0),(q(s),W,0,0),(q(a()),W,0,0),(q(f),W,0,0),(i,W,0,0),(q(n),W,0,0),(q(a()),W,0,0)],16)
    ls[0]+=[] if escuro or liso else [(mov(q_,0,-560),N) for q_ in ol+[bo]]
    if liso or escuro:pass
    else:ls[0].append((mov(li,0,-560),P))
    b=ls[5][0][0].bounds;ls[5].append((elipse((b[0]+b[2])/2,-X-104,92,82),W));o=[]
    for l,(g,y) in zip(ls,[(-5,0),(3,0),(-3,-10),(3,6),(-2,0),(4,-6),(-3,4),(4,0)]):
        b=l[0][0].bounds;o.append([(mov(rot(p,g,(b[0]+b[2])/2,-200),0,y),c) for p,c in l])
    return distancia(o,[26,26,26,24,26,28,26])
def F(*P,w=34,rs=0): return traco(lambda p:corda(p,P,rs),w)
def s3():
    c,ol,bo,li=dface();f=lambda p:mov(esc(p,.86),54,15.2)
    return [('corpo',f(c),O),('olho1',f(ol[0]),N),('olho2',f(ol[1]),N),('boca',f(bo),N),('lingua',f(li),P)]
# 4 ONDA ---------------------------------------------------------------
def onda():
    ls=[]
    for c in 'DESAFINA':
        g,_=glifo(AN,c,wdth={'A':92,'S':86}.get(c,76),wght=870);b=g.bounds;g=mov(tr(g,1,0,0,1000/(b[3]-b[1])),0,0);g=mov(g,0,-g.bounds[3]);ls.append((g,Y,0,0))
    ls=poe(ls,20);L=ls[-1][0][0].bounds[2]
    def fn(x,y):
        u=x/L;v=-y/1000;w=2*math.pi*1.5
        top=-760-150*math.cos(w*u-.5);bot=130*math.cos(w*u+.9)
        return x+34*math.sin(v*math.pi*2+.4),bot+(top-bot)*v
    return distancia([[(warp(p,fn,90),c) for p,c in l] for l in ls],26)
def s4(v=2):
    if v==0:
        D=anel(0,0,330,420,120,0,190);ec=[sub(anel(k,-0,330,420,1,0,190),D) for k in()]
        o=[D]
    fn=lambda x,y:(x+24*math.sin(y/420*2*math.pi*1.15+.5)+50,y+46-26*math.sin(x/400*math.pi*1.5+.2))
    D=anel(0,0,400,420,140,0,205)
    if v==0:return [('d',warp(D,fn,60),Y)]
    if v==1:
        o=[]
        for k,(a,b,c) in enumerate([(-60,118,Y),(142,278,'#ffa62c'),(302,500,O)]):
            o.append(('onda%d'%(k+1),warp(cruz(D,ret(-50,a,600,b-a)),lambda x,y:(x+56,y+46-30*math.sin(x/400*2*math.pi)),40),c))
        return o
    D=anel(0,0,284,420,118,0,190)
    E=[cruz(sub(rc(dx,0,284,420,(0,190,190,0)),rc(dx-t,0,284,420,(0,190,190,0))),ret(170+dx-50,y,300,420-2*y)) for dx,t,y in((90,46,50),(176,44,84))]
    return [(n,warp(p,lambda x,y:(x+20+18*math.sin(y/420*2*math.pi*1.2+.5),y+46),60),c) for n,p,c in zip(('d','eco1','eco2'),[D]+E,(Y,'#ffa62c',O))]
SIM=[s1,s2,s3,s4];NOM=[esticada,fora,boca,onda]
def caixa(ps):
    b=[p.bounds for p in ps];return min(q[0] for q in b),min(q[1] for q in b),max(q[2] for q in b),max(q[3] for q in b)
