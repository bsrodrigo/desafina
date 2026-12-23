import sys,copy
sys.path.insert(0,'.')
from lib import *
AN='/home/claude/app/site/fontes/anybody.woff2'
BR,TI,LA,RO,NA='#f4f6fb','#0a0e18','#ff7a1a','#ff4d78','#070b14'
def linha(p,w):
    q=Path(p);q.stroke(w,LineCap.ROUND_CAP,LineJoin.ROUND_JOIN,4);q.convertConicsToQuads(.05);q.simplify(fix_winding=True);return q
def cresce(p,r):return op(p,linha(p,2*r),PathOp.UNION)
def encolhe(p,r):return op(p,linha(p,2*r),PathOp.DIFFERENCE)
def macia(p,fora,dentro):
    if fora:p=cresce(encolhe(p,fora),fora)
    if dentro:p=encolhe(cresce(p,dentro),dentro)
    return p
def rr(x,y,w,h,r):
    q=Path();n=q.getPen();k=.5523*r
    n.moveTo((x+r,y));n.lineTo((x+w-r,y));n.curveTo((x+w-r+k,y),(x+w,y+r-k),(x+w,y+r));n.lineTo((x+w,y+h-r));n.curveTo((x+w,y+h-r+k),(x+w-r+k,y+h),(x+w-r,y+h));n.lineTo((x+r,y+h));n.curveTo((x+r-k,y+h),(x,y+h-r+k),(x,y+h-r));n.lineTo((x,y+r));n.curveTo((x,y+r-k),(x+r-k,y),(x+r,y));n.closePath();return q
def U(*l):
    a=l[0]
    for b in l[1:]:a=op(a,b,PathOp.UNION)
    return a
def d(p):
    f=lambda v:('%.1f'%v).rstrip('0').rstrip('.');q=Path(p);s=SVGPathPen(None,f);q.draw(s);return s.getCommands()
if __name__=='__main__':
    for ch in 'Desafina':
        g,a=glifo(AN,ch,1000,wdth=92,wght=800);print(ch,[round(v) for v in g.bounds],round(a))
