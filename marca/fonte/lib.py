import math
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.svgPathPen import SVGPathPen
import pathops
from pathops import Path, PathPen, op, PathOp, LineCap, LineJoin
R='/tmp/claude-0/s/920933809867/scratchpad/marca/'
FF=R+'node_modules/@fontsource/'
_c={}
def fonte(p,**loc):
    k=(p,tuple(sorted(loc.items())))
    if k not in _c:
        f=TTFont(p)
        if loc: f=instantiateVariableFont(f,loc)
        _c[k]=f
    return _c[k]
def glifo(p,ch,h=1000,**loc):
    "glifo com y pra baixo, linha de base 0; devolve (Path, avanco)"
    f=fonte(p,**loc);gs=f.getGlyphSet();n=f.getBestCmap()[ord(ch)];s=h/f['head'].unitsPerEm
    q=Path();gs[n].draw(TransformPen(q.getPen(glyphSet=gs),(s,0,0,-s,0,0)));q.simplify(fix_winding=True);q.convertConicsToQuads()
    return q,gs[n].width*s
def tr(p,a=1,b=0,c=0,d=1,e=0,f=0): return p.transform(a,b,c,d,e,f)
def mov(p,x,y=0): return p.transform(1,0,0,1,x,y)
def rot(p,g,cx,cy):
    r=math.radians(g);c,s=math.cos(r),math.sin(r)
    return p.transform(c,s,-s,c,cx-c*cx+s*cy,cy-s*cx-c*cy)
def esc(p,sx,sy=None,cx=0,cy=0):
    sy=sx if sy is None else sy;return p.transform(sx,0,0,sy,cx-sx*cx,cy-sy*cy)
def warp(p,fn,passo=30):
    "subdivide e passa cada ponto por fn; sai em cubicas pequenas"
    q=Path(p);q.convertConicsToQuads();o=Path();pen=o.getPen();cur=None;ini=None
    def L(a,b,t):return(a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t)
    def pedaco(B,dB,comp):
        n=max(1,math.ceil(comp/passo));e=1e-3
        for i in range(n):
            t0,t1=i/n,(i+1)/n;P0,P3=fn(*B(t0)),fn(*B(t1))
            a=fn(*B(t0+e));b=fn(*B(t1-e));k=(t1-t0)/3/e
            pen.curveTo((P0[0]+(a[0]-P0[0])*k,P0[1]+(a[1]-P0[1])*k),(P3[0]+(b[0]-P3[0])*k,P3[1]+(b[1]-P3[1])*k),P3)
    NM={0:'moveTo',1:'lineTo',2:'qCurveTo',3:'qCurveTo',4:'curveTo',5:'closePath'}
    for v,pts in q:
        v=NM.get(int(v))
        if v=='moveTo':cur=ini=pts[0];pen.moveTo(fn(*cur))
        elif v in('lineTo','qCurveTo','curveTo'):
            P=[cur]+list(pts)
            if v=='qCurveTo' and len(P)>3:
                c=P[1:-1];seq=[]
                for i in range(len(c)):
                    fim=P[-1] if i==len(c)-1 else L(c[i],c[i+1],.5);seq.append([cur,c[i],fim]);cur=fim
            else: seq=[P]
            for S in seq:
                def B(t,S=S):
                    S=list(S)
                    while len(S)>1:S=[L(S[i],S[i+1],t) for i in range(len(S)-1)]
                    return S[0]
                pedaco(B,None,sum(math.dist(S[i],S[i+1]) for i in range(len(S)-1)));cur=S[-1]
        elif v=='closePath':
            if cur and math.dist(cur,ini)>.5:
                a,b=cur,ini;pedaco(lambda t:L(a,b,t),None,math.dist(a,b))
            pen.closePath();cur=ini
    return o
def d(p,nd=1):
    pen=SVGPathPen(None,ntos=lambda v:('%.*f'%(nd,v)).rstrip('0').rstrip('.') if '.' in '%.*f'%(nd,v) else '%.*f'%(nd,v))
    q=Path(p);q.convertConicsToQuads(.1);q.draw(pen);return pen.getCommands().replace('-0 ','0 ')
def traco(fn,w,cap=LineCap.ROUND_CAP,join=LineJoin.ROUND_JOIN):
    q=Path();fn(q.getPen());q.stroke(w,cap,join,4);q.convertConicsToQuads(.05);q.simplify(fix_winding=True);return q
def uni(*ps):
    r=ps[0]
    for p in ps[1:]:r=op(r,p,PathOp.UNION)
    r.convertConicsToQuads(.05);return r
def sub(a,*ps):
    for p in ps:a=op(a,p,PathOp.DIFFERENCE)
    a.convertConicsToQuads(.05);return a
def cruz(a,b):
    a=op(a,b,PathOp.INTERSECTION);a.convertConicsToQuads(.05);return a
K=.5522847
def elipse(cx,cy,rx,ry=None):
    ry=rx if ry is None else ry;q=Path();p=q.getPen();p.moveTo((cx-rx,cy))
    p.curveTo((cx-rx,cy-K*ry),(cx-K*rx,cy-ry),(cx,cy-ry));p.curveTo((cx+K*rx,cy-ry),(cx+rx,cy-K*ry),(cx+rx,cy))
    p.curveTo((cx+rx,cy+K*ry),(cx+K*rx,cy+ry),(cx,cy+ry));p.curveTo((cx-K*rx,cy+ry),(cx-rx,cy+K*ry),(cx-rx,cy));p.closePath();return q
def ret(x,y,w,h,r=0,k=K):
    r=min(r,w/2,h/2);q=Path();p=q.getPen();c=r*(1-k);X,Y=x+w,y+h
    p.moveTo((x+r,y));p.lineTo((X-r,y));p.curveTo((X-c,y),(X,y+c),(X,y+r));p.lineTo((X,Y-r));p.curveTo((X,Y-c),(X-c,Y),(X-r,Y))
    p.lineTo((x+r,Y));p.curveTo((x+c,Y),(x,Y-c),(x,Y-r));p.lineTo((x,y+r));p.curveTo((x,y+c),(x+c,y),(x+r,y));p.closePath();return q
def svgp(s):
    from fontTools.svgLib.path import parse_path
    q=Path();parse_path(s,q.getPen());return q
def engorda(p,w):
    "offset pra fora com canto redondo"
    s=Path(p);s.stroke(2*w,LineCap.ROUND_CAP,LineJoin.ROUND_JOIN,4);s.convertConicsToQuads(.05);return uni(p,s)
def emagrece(p,w):
    s=Path(p);s.stroke(2*w,LineCap.ROUND_CAP,LineJoin.ROUND_JOIN,4);s.convertConicsToQuads(.05);return sub(p,s)
