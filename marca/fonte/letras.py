from lib import *
def corda(p,pts,rs):
    "polilinha com cantos arredondados (raio por vertice)"
    p.moveTo(pts[0]);n=len(pts)
    for i in range(1,n-1):
        a,b,c=pts[i-1],pts[i],pts[i+1];r=rs[i-1] if isinstance(rs,(list,tuple)) else rs
        la,lc=math.dist(a,b),math.dist(b,c);lim=lambda j,l:l if j in(0,n-1) else l/2
        r=min(r,lim(i-1,la),lim(i+1,lc))
        A=(b[0]+(a[0]-b[0])*r/la,b[1]+(a[1]-b[1])*r/la);C=(b[0]+(c[0]-b[0])*r/lc,b[1]+(c[1]-b[1])*r/lc)
        k=K if not hasattr(corda,'k') else corda.k
        p.lineTo(A);p.curveTo((A[0]+(b[0]-A[0])*k,A[1]+(b[1]-A[1])*k),(C[0]+(b[0]-C[0])*k,C[1]+(b[1]-C[1])*k),C)
    p.lineTo(pts[-1]);p.endPath()
def letra(c,w,X,H,t,redondo=False,r=9e9):
    "letra desenhada por esqueleto; w,X,H sao medidas externas, t o traco"
    cap=LineCap.ROUND_CAP if redondo else LineCap.BUTT_CAP;m=t/2;W=w-t;x=X-t;h=H-t;e=0 if redondo else m
    f=lambda *P,rs=r:traco(lambda p:corda(p,[(m+a,-m-b) for a,b in P],rs),t,cap)
    if c=='D':return uni(f((0,0-e),(0,h+e)),f((0,h),(W,h),(W,0),(0,0),rs=min(h/2,r)))
    if c=='e':return uni(f((0,x*.5),(W,x*.5),(W,x),(0,x),(0,0),(W*.93+e*.6,0),rs=[1,min(r,x*.5),r,r]))
    if c=='s':return f((W*.95+e*.6,x),(0,x),(0,x*.5),(W,x*.5),(W,0),(W*.05-e*.6,0),rs=min(r,x*.25))
    if c=='a':return uni(f((W*.07-e*.6,x),(W,x),(W,-e),rs=min(r,x/2)),f((W,x*.56),(0,x*.56),(0,0),(W,0),rs=min(r,x*.28)))
    if c=='A':return uni(f((W,x+e),(W,-e)),f((W,x),(0,x),(0,0),(W,0),rs=min(r,x/2)))
    if c=='f':return uni(f((W*.3,-e),(W*.3,h),(W+e,h),rs=min(r,W*.7)),f((-e,x),(W*.92+e,x)))
    if c=='i':return f((0,-e),(0,x+e))
    if c=='n':return uni(f((0,-e),(0,x+e)),f((0,x),(W,x),(W,-e),rs=min(r,W/2 if redondo else r)))
def arredonda(p,k): return engorda(emagrece(p,k),k)
def folga(p,k): return emagrece(engorda(p,k),k)
