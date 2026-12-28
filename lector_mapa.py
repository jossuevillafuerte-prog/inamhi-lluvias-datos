"""Lectura del mapa de advertencias del INAMHI por color (formato de imagen, advertencia 86 en adelante)."""
import json,re,unicodedata,datetime as dt,numpy as np
from pathlib import Path
from PIL import Image,ImageDraw
from scipy import ndimage as nd
nz=lambda s:' '.join(re.sub(r'[^A-Z ]',' ',unicodedata.normalize('NFKD',str(s)).encode('ascii','ignore').decode().upper()).split())
MES={m:i for i,m in enumerate('enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split(),1)}
def polys(p):
    out=[];x=y=0
    for c,a in re.findall(r'([MmLlZz])([^MmLlZz]*)',p):
        n=[float(v) for v in re.findall(r'-?(?:\d+\.\d+|\.\d+|\d+)',a)]
        for i in range(0,len(n)-1,2):
            if c in 'ML':x,y=n[i],n[i+1]
            else:x+=n[i];y+=n[i+1]
            if c in 'Mm' and i==0:out.append([])
            out[-1].append((x,y))
    return out
C=[(c[0],c[1],polys(c[6])) for c in json.load(open(Path(__file__).with_name('cantones_mapa.json'),encoding='utf-8'))['c']]
P=np.array([q for c in C for p in c[2] for q in p]);BA,BB=P.min(0),P.max(0)
def clases(A,nuevo):
    H=np.array(Image.fromarray(A).convert('HSV')).astype(int);h=H[...,0]*360/255;s=H[...,1]/255;v=H[...,2]/255
    k=np.zeros(h.shape,int);c=(s>.55)&(v>.75)
    k[c&((h>340)|(h<22))]=3;k[c&(h>=22)&(h<45)]=2;k[c&(h>=45)&(h<72)]=1
    if nuevo:
        k[(s<.15)&(v>.18)&(v<.45)]=4;R,G,B=[A[...,i].astype(int) for i in range(3)];k[(B-R>8)&(R>212)&(R<240)&(B>232)]=5
        cel=(h>172)&(h<200)&(s>.45)&(v>.5)
    else:
        k[(s<.06)&(v>.74)&(v<.94)]=5;cel=(h>200)&(h<232)&(s>.4)&(v>.35)
    return k,cel
def ajusta(k):
    m=nd.binary_closing(k>0,iterations=2);l,n=nd.label(m);t=nd.sum(m,l,range(1,n+1));g=l==(np.argmax(t)+1)
    ys=np.where(g.sum(1)>2)[0];xs=np.where(g.sum(0)>2)[0];H,W=k.shape
    def sc(v):
        I=Image.new('I',(W,H),0);d=ImageDraw.Draw(I)
        for i,c in enumerate(C,1):
            for p in c[2]:
                if len(p)>2:d.polygon([(a*v[0]+v[2],b*v[1]+v[3]) for a,b in p],fill=i)
        L=np.array(I);ok=(L>0)&(k>0);h=np.zeros((len(C)+1,6));np.add.at(h,(L[ok],k[ok]),1)
        out=(g&(L==0)).sum()
        return ((ok.sum()*.5+h[1:].max(1).sum()*.5-out*.5)/max((L>0).sum(),1)),h[1:],L
    sx,sy=(xs[-1]-xs[0])/(BB[0]-BA[0]),(ys[-1]-ys[0])/(BB[1]-BA[1]);v=[sx,sy,xs[0]-BA[0]*sx,ys[0]-BA[1]*sy]
    s,h,L=sc(v);st=[.012,.012,4,4]
    for _ in range(9):
        imp=False
        for i in range(4):
            for z in(-1,1):
                w=v[:];w[i]+=z*st[i]
                if i<2:w[i+2]-=z*st[i]*(BA[i]+BB[i])/2
                r=sc(w)
                if r[0]>s:v,(s,h,L),imp=w,r,True
        if not imp:st=[q/2 for q in st]
    return v,s,h,L,g
def galapagos(k,g,W,H):
    m=(k>0)&(k<5);m[:int(H*.44)]=0;m[int(H*.69):]=0;m[:,:int(W*.72)]=0;m&=~nd.binary_dilation(g,iterations=6)
    l,n=nd.label(nd.binary_dilation(m));r=[]
    for i in range(1,n+1):
        q=(l==i)&m;a=q.sum()
        if a>=12:r.append((a,nd.center_of_mass(q)[1],np.bincount(k[q]).argmax()))
    if len(r)<3:return {}
    isa=max(r);r2=[q for q in r if q[1]>isa[1]+.02*W];sc=max(r2,key=lambda q:q[0] if q[1]<isa[1]+.09*W else 0);sn=[q for q in r2 if q[1]>isa[1]+.09*W]
    if not sn:return {}
    return {'Isabela':isa[2],'Santa Cruz':sc[2],'San Cristóbal':max(sn)[2]}
def fecha(t):
    t=re.sub(r'(?<=\d)[Oo]+|(?<=[hH])[Oo]+',lambda q:'0'*len(q.group()),re.sub(r'\bI(?=[0-9Oo]h)','1',t))
    q=re.search(r'(\d{1,2})[hH]\s*(\d\d)?\s*(?:del\s+)?(\d{1,2})\s+de\s+(\w+)\s+(?:de\s+)?(20\d\d)',t);return dt.datetime(int(q[5]),MES[q[4].lower()],int(q[3]),int(q[1]),int(q[2] or 0))
def rayado(im,nuevo):
    H=np.array(im.convert('HSV')).astype(int);h=H[...,0]*360/255;s=H[...,1]/255;v=H[...,2]/255
    c=(h>165)&(h<205)&(s>.35)&(v>.4) if nuevo else (h>195)&(h<250)&(s>.25)&(v>.25)
    return nd.binary_dilation(c,iterations=7)[::2,::2]
