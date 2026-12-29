"""Exemplos inventados: a caneta em papel de RG, CNH e folha branca, como chega do scanner. Escala de trabalho: 16 pontos por mm."""
import io,glob,os,random,math
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
from skimage.morphology import skeletonize
from scipy.ndimage import map_coordinates,gaussian_filter,distance_transform_edt
AQUI=os.path.dirname(os.path.abspath(__file__))
MAO=sorted(glob.glob(AQUI+'/fontes/*.ttf')); IMP=[f for f in glob.glob('/usr/share/fonts/truetype/**/*.ttf',recursive=True) if any(k in f for k in('DejaVuSans','Liberation','Carlito','Carlito','Caladea'))]
N="Maria José Ana João Antônio Francisca Carlos Paulo Pedro Lucas Luiz Marcos Rita Raimundo Sebastião Terezinha Edna Gildásio Josefa Adriana Valdir Edvaldo Quitéria Jailton Wellington Ubiratan Zenaide Hélio Fabiana Ingrid Kátia Neuza Orlando".split()
SB="Silva Santos Oliveira Souza Pereira Lima Costa Ferreira Rodrigues Almeida Nascimento Araújo Ribeiro Carvalho Gomes Martins Rocha Barbosa Dias Nunes Moreira Xavier Queiroz Fagundes Brito Teixeira Albuquerque Vieira".split()
TX="ASSINATURA DO TITULAR|Assinatura do Pescador Profissional|CARTEIRA DE IDENTIDADE|ASSINATURA DO PORTADOR|Local|data|de|Por ser verdade, assino esta declaração:|ASSINATURA A ROGO EM CASO DO INTERESSADO ANALFABETO|POLEGAR DIREITO|NOME:|CPF|Casa Nova - BA|REPÚBLICA FEDERATIVA DO BRASIL|Proibido Plastificar|24/02/2026|particular.|111.444.777-35|Ass. Associado|CASA NOVA/BA|Obs|Situação:|CATEGORIA: PESCADOR PROFISSIONAL|Nome:|DEPENDENTES|FICHA DE INSCRIÇÃO DO ASSOCIADO|RG:|09.876.543-21|12-03-2004|DATA DE EXPEDIÇÃO|Estado Civil:|OBSERVAÇÃO|SSP-SP|45474655".split('|')
R=random.Random(); G=np.random.default_rng()
def semear(s): 
    global G; R.seed(s); G=np.random.default_rng(s)
def ondula(alt,larg,forca,s):
    return gaussian_filter(G.normal(0,1,(alt,larg)),s)*s*forca*3.5
def caneta(alt,larg):
    """(cobertura 0..1) do traço, com grossura de caneta de verdade."""
    m=Image.new('L',(larg,alt),0); d=ImageDraw.Draw(m)
    modo=R.random()
    if modo<.86:
        for _ in range(8):
            f=ImageFont.truetype(R.choice(MAO),R.randint(32,160)); n=R.choice(N)+' '+' '.join(R.choice(['','da ','dos ','de '])+R.choice(SB) for _ in range(R.choice([1,2,2,3])))
            if R.random()<.12: n=R.choice(['x ','X '])+n
            b=d.textbbox((0,0),n,font=f)
            if b[3]-b[1]<alt*.95: break
        x=R.randint(-int(max(0,b[2]-larg))-10,30) if b[2]>larg else R.randint(0,larg-b[2]); y=R.randint(-b[1]-5,max(-b[1]-4,alt-b[3]+5)); d.text((x,y),n,font=f,fill=255)
        s=skeletonize(np.asarray(m)>110)
    if modo>.72:
        d=ImageDraw.Draw(m if modo>=.86 else (m:=Image.new('L',(larg,alt),0)))
        for _ in range(R.randint(1,3)):
            t=np.linspace(0,1,400); k=R.randint(3,14); x=R.uniform(0,.5)*larg+t*R.uniform(.1,.8)*larg+R.uniform(5,40)*np.sin(t*k*6.28+R.random()*6); y=alt*R.uniform(.25,.75)+R.uniform(8,45)*np.cos(t*k*6.28)+R.uniform(-20,20)*t
            d.line(list(zip(x.tolist(),y.tolist())),fill=255,width=1)
        s2=np.asarray(m)>110; s=(s|s2) if modo<.86 else s2
    if not s.any(): return np.zeros((alt,larg),np.float32)
    # treme e entorta como mão de verdade
    a,sg=R.uniform(0,3.5),R.uniform(8,22); yy,xx=np.mgrid[0:alt,0:larg].astype(np.float32)
    dist=distance_transform_edt(~s)
    raio=R.uniform(1.2,4.8)+ondula(alt,larg,R.uniform(0,.5),14)
    c=np.clip(np.maximum(raio,1.4)+.5-dist,0,1).astype(np.float32)
    c=map_coordinates(c,[yy+ondula(alt,larg,a/3.5,sg)*1.2,xx+ondula(alt,larg,a/3.5,sg)*1.2],order=1)
    if R.random()<.35: c=c*np.clip(1-np.maximum(0,ondula(alt,larg,.5,6))*R.uniform(.1,.5),.35,1)
    return c.astype(np.float32)
def texto(d,cor,alt,larg,perto=None):
    f=ImageFont.truetype(R.choice(IMP),R.randint(20,58) if R.random()<.5 else R.randint(22,36)); t=R.choice(TX); x=R.randint(-80,larg-60); y=perto if perto is not None else R.choice([R.randint(-20,20),R.randint(int(alt*.6),alt)]); d.text((x,y),t,font=f,fill=cor)
def moldura(img,d,alt,larg):
    """A faixa rendada em volta do RG, com o título dentro."""
    h=R.randint(26,60); y=R.choice([R.randint(int(alt*.6),alt-10),R.randint(-20,10)]); e=tuple(int(v) for v in np.array(R.choice([(45,95,70),(60,120,60),(40,60,55),(70,95,105),(35,50,35)]))*R.uniform(.8,1.3)); f=np.asarray(img).copy(); a,b=max(0,y),min(alt,y+h)
    if b-a<8: return img
    yy,xx=np.mgrid[a:b,0:larg]; q=np.sin(xx*R.uniform(.2,.6)+4*np.sin(yy*R.uniform(.2,.5)))+np.sin(yy*R.uniform(.3,.8)+3*np.sin(xx*R.uniform(.1,.3))); m=(q>R.uniform(-.6,.4))[...,None]
    f[a:b]=np.where(m,np.array(e),np.clip(f[a:b]*R.uniform(.7,1),0,255)).astype('uint8'); img=Image.fromarray(f); d=ImageDraw.Draw(img)
    for x in range(R.randint(0,60),larg,R.randint(70,110)): d.ellipse([x,y+h*.25,x+h*.7,y+h*.75],outline=(225,230,215),width=3)
    if R.random()<.6:
        t=R.choice(['CARTEIRA DE IDENTIDADE','VÁLIDA EM TODO TERRITÓRIO NACIONAL']); fo=ImageFont.truetype(R.choice(IMP),max(12,int(h*.62))); x=R.randint(-100,larg-120); bb=d.textbbox((x,y+h*.12),t,font=fo)
        if R.random()<.75: d.rounded_rectangle([bb[0]-18,y+2,bb[2]+18,y+h-2],h//2,fill=(222,226,200)); d.text((x,y+h*.12),t,font=fo,fill=e)
        else: d.text((x,y+h*.12),t,font=fo,fill=(235,240,225))
    return img
def digital(alt,larg):
    yy,xx=np.mgrid[0:alt,0:larg].astype(np.float32); cx,cy=R.uniform(0,larg),R.uniform(-.35*alt,.25*alt); w,h=R.uniform(70,170),R.uniform(70,150); w1,w2=ondula(alt,larg,.5,22),ondula(alt,larg,.5,22)
    ang=np.sqrt(((xx-cx+w1*3)/1.0)**2+((yy-cy+w2*3)/1.25)**2); on=np.sin(ang*6.28/R.uniform(5,10)); dentro=((np.abs(xx-cx)/w)**3+(np.abs(yy-cy)/h)**3)<1+ondula(alt,larg,.05,6); return dentro&(on>R.uniform(-.9,.3))&(gaussian_filter(G.normal(0,1,(alt,larg)),2)*7>R.uniform(-3,-.8))
def foto(alt,larg):
    c=np.stack([gaussian_filter(G.normal(0,1,(alt,larg)),R.uniform(8,30)) for _ in range(3)],2); c=(c-c.min())/(np.ptp(c)+1e-6); c=c*np.array([R.uniform(.4,1),R.uniform(.3,.9),R.uniform(.3,.9)])*R.uniform(.5,1.1); g=gaussian_filter(G.normal(0,1,(alt,larg)),R.uniform(5,14)); return np.where((g>np.percentile(g,R.uniform(55,85)))[...,None],c*.2,c)
def papel(alt,larg):
    q=R.random(); im=np.ones((alt,larg,3),np.float32)
    if q<.45: base=np.array([R.uniform(.9,1)]*3)*[1,R.uniform(.97,1),R.uniform(.9,1)]
    else: base=np.array(R.choice([(.86,.91,.66),(.80,.88,.72),(.92,.93,.74),(.78,.86,.80),(.88,.90,.78),(.90,.84,.80)]))*R.uniform(.88,1.05)
    im*=base; verde=q>=.45; img=Image.fromarray((np.clip(im,0,1)*255).astype('uint8')); d=ImageDraw.Draw(img)
    tinta=tuple(int(v*255) for v in np.clip(base*R.choice([(.55,.8,.5),(.6,.85,.55),(.5,.7,.6)])*1.0,0,1))
    clara=tuple(int(v*255) for v in np.clip(base*R.uniform(.9,.98),0,1))
    if verde:
        p=R.randint(5,14); am=R.uniform(0,9); fq=R.uniform(.01,.06)
        for y0 in range(-20,alt+20,p):
            d.line([(x,y0+am*math.sin(x*fq+y0*.1)) for x in range(0,larg+8,8)],fill=clara,width=R.choice([1,2,3]))
        for _ in range(R.randint(0,3)): texto(d,tinta,alt,larg)
    antes=np.asarray(img,np.int16).copy(); pr=R.randint(15,95); preto=(pr,pr,pr+R.randint(0,8)); linha=None
    if R.random()<.85:  # linha de assinar, muitas vezes atravessando a letra
        linha=R.randint(int(alt*.35),int(alt*.9)); inc=R.uniform(-.012,.012)*larg; w=R.choice([2,3,4,5,6,7,8]); d.line([(R.choice([0,0,R.randint(0,larg//3)]),linha-inc),(R.choice([larg,larg,R.randint(larg*2//3,larg)]),linha+inc)],fill=tinta if verde and R.random()<.85 else preto,width=w)
        if R.random()<.7: texto(d,tinta if verde else preto,alt,larg,linha+R.randint(6,40))
    if not verde or R.random()<.25:
        for _ in range(R.randint(1,5)): texto(d,preto if R.random()<.85 else (200,60,70),alt,larg,R.randint(-10,alt) if R.random()<.5 else None)
    if not verde and R.random()<.4: y2=R.randint(0,int(alt*.4)); d.line([(R.randint(0,larg//2),y2),(larg,y2+R.randint(-3,3))],fill=preto,width=R.randint(2,7))
    if R.random()<.30: img=moldura(img,d,alt,larg); d=ImageDraw.Draw(img)
    if R.random()<.22:
        f=np.asarray(img).copy(); f[digital(alt,larg)]=preto; img=Image.fromarray(f); d=ImageDraw.Draw(img)
    if R.random()<.18:
        f=np.asarray(img).copy(); y0=R.randint(8,alt//3) if R.random()<.7 else R.randint(alt//2,alt); x0,x1=sorted((R.randint(-50,larg),R.randint(0,larg+50))); q=(foto(alt,larg)*255).clip(0,255).astype('uint8'); x0=max(x0,0)
        if R.random()<.7: f[:y0,x0:x1]=q[:y0,x0:x1]
        else: f[y0:,x0:x1]=q[y0:,x0:x1]
        img=Image.fromarray(f); d=ImageDraw.Draw(img)
    if R.random()<.10:  # dedo, dobra ou papel por cima
        c=tuple(R.randint(10,170) for _ in range(3)); k=R.choice([0,larg]); d.polygon([(k,0),(k+R.choice([-1,1])*R.randint(60,300),0),(k,R.randint(30,alt))],fill=c)
    if R.random()<.06:  # digital
        x,y=R.randint(-60,larg-80),R.randint(-alt,-10); 
        for r in range(4,220,R.randint(7,10)): d.ellipse([x+100-r,y+120-r*1.2,x+100+r,y+120+r*1.2],outline=preto,width=3)
    if R.random()<.07: d.rectangle([R.randint(0,larg),-5,larg+9,R.randint(10,alt//3)],fill=tuple(R.randint(20,150) for _ in range(3)))  # foto
    if R.random()<.25: # pelo ou risco
        x,y=R.randint(0,larg),R.randint(0,alt); d.arc([x-70,y-60,x+70,y+60],R.randint(0,180),R.randint(190,300),fill=tuple(int(v*.72) for v in clara),width=2)
    dep=np.asarray(img,np.int16); imp=(np.abs(dep-antes).max(2)>25).astype(np.float32); a=dep.astype(np.float32)/255
    if R.random()<.5:  # impressão áspera, com falhas
        g=gaussian_filter(G.normal(0,1,(alt,larg)),R.uniform(.7,1.8)); g=np.clip(g/g.std()*R.uniform(.1,.35),0,.6)[...,None]*imp[...,None]; a=a*(1-g)+(antes/255)*g
    return imp,a*(1+gaussian_filter(G.normal(0,1,(alt,larg)),R.uniform(.6,2.5))[...,None]*R.uniform(0,.05))
def exemplo(alt=192,larg=384):
    imp,p=papel(alt,larg); c=caneta(alt,larg) if R.random()<.93 else np.zeros((alt,larg),np.float32)
    cor=np.array(R.choice([(.10,.13,.42),(.12,.18,.55),(.25,.3,.62),(.08,.08,.10),(.16,.16,.18),(.28,.28,.30),(.2,.2,.32),(.05,.1,.35),(.38,.42,.68),(.42,.45,.62),(.45,.45,.46),(.32,.32,.33)]))*R.uniform(.8,1.15)
    dens=R.uniform(.72,1); a=(c*dens)[...,None]; x=p*(1-a)+np.minimum(p,cor)*a
    if R.random()<.22:  # mancha no papel
        m=gaussian_filter(G.normal(0,1,(alt,larg)),R.uniform(10,40)); m=np.clip((m-m.mean())/m.std(),0,2)[...,None]*R.uniform(.05,.3); x=x*(1-m*(1-np.array(R.choice([(.6,.45,.3),(.6,.4,.6),(.7,.7,.6)]))))
    if R.random()<.10:  # plástico com reflexo: o que o reflexo cobre não dá para ver
        m=gaussian_filter(G.normal(0,1,(alt,larg)),(R.uniform(3,12),R.uniform(3,20))); m=np.clip((m/m.std()-1.1)*2,0,1)*R.uniform(.5,1); x=x*(1-m[...,None])+.95*m[...,None]; c=c*(m<.55)
    if R.random()<.25:  # grão da câmera
        x=x*(1+gaussian_filter(G.normal(0,1,(alt,larg)),R.uniform(1.2,2.6))[...,None]*R.uniform(.1,.45))
    if R.random()<.35:  # sombra
        g=np.linspace(R.uniform(.55,1),R.uniform(.55,1),larg)[None,:]*np.linspace(R.uniform(.7,1),1,alt)[:,None]; x=x*g[...,None]*np.array([1,R.uniform(.95,1),R.uniform(.85,1)])
    x=np.clip(x,0,1); dpi=R.choice([85,110,130,150,150,170,200,200,240,300,300,400]); f=dpi/406
    bl=R.uniform(.35,.95); x=np.stack([gaussian_filter(x[...,i],bl*.5/f) for i in range(3)],2)
    im=Image.fromarray((x*255).astype('uint8')); t=(max(24,round(larg*f)),max(12,round(alt*f))); im=im.resize(t,R.choice([Image.BOX,Image.BILINEAR,Image.BICUBIC]))
    if R.random()<.5:  # cores desencontradas do scanner
        cs=list(im.split())
        for i in (0,2):
            q=np.pad(np.asarray(cs[i]),3,'edge'); q=Image.fromarray(q).transform((q.shape[1],q.shape[0]),Image.AFFINE,(1,0,R.uniform(-.8,.8),0,1,R.uniform(-1,1)),Image.BILINEAR); cs[i]=q.crop((3,3,3+t[0],3+t[1]))
        im=Image.merge('RGB',cs)
    if R.random()<.3: im=im.filter(ImageFilter.UnsharpMask(R.uniform(.6,1.5),R.randint(40,160),0))
    y=np.asarray(im,np.float32)+G.normal(0,R.uniform(0,6),(t[1],t[0],3)); im=Image.fromarray(np.clip(y,0,255).astype('uint8'))
    if R.random()<.12: im=im.convert('L').convert('RGB')
    if R.random()<.85: b=io.BytesIO(); im.save(b,'JPEG',quality=R.randint(35,92)); im=Image.open(b).convert('RGB')
    im=im.resize((larg,alt),R.choice([Image.LANCZOS,Image.BICUBIC]))
    return np.asarray(im,np.uint8),(c*255).astype(np.uint8),((imp*(c<.2))*255).astype(np.uint8)
if __name__=='__main__':
    import time; semear(3); t=time.time(); W=Image.new('RGB',(384*4,192*8))
    for i in range(16): x,c,m=exemplo(); W.paste(Image.fromarray(x),(i%2*768,i//2*192)); W.paste(Image.fromarray(255-c),(i%2*768+384,i//2*192))
    print((time.time()-t)/16); W.save(AQUI+'/ex.png')
