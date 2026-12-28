import io, time
from PIL import Image, ImageFilter
import cin_ficticia as c
from controle import leitor_documento as ld, dados_documento as dd
from controle import winrt
winrt.preparar(); t=winrt.tipo("Windows.Media.Ocr.OcrEngine","Windows.Foundation"); print("maximo", t.GetProperty("MaxImageDimension").GetValue(None))
def nota(li):
    r=dd.extrair(li,nome=c.NOME); return (dd._nome_chave(r["nome"])==dd._nome_chave(c.NOME), r["cpfs"]==["11144477735"], r["nascimento"]==c.NASC, r["nome"], r["cpfs"], r["nascimento"], r["rg"])
def ler(img):
    b=io.BytesIO(); img.save(b,"PNG"); return ld._agrupar(ld._ocr_windows(b.getvalue()))
def corta(g):
    m=g.point(lambda v:255 if v<246 else 0).filter(ImageFilter.MedianFilter(5)); return g.crop(m.getbbox())
casos={"igual":{}, "mais borrado":dict(borrao=.8,qualidade=45), "torto 1.5":dict(torto=1.5), "300dpi":dict(dpi=300), "100dpi":dict(dpi=100,borrao=.4), "200dpi":dict(dpi=200)}
for nome,kw in casos.items():
    img=c.escaneada(**kw)
    try: li,o=ld.ler(c.pdf(img),"a.pdf"); print("==",nome,"HOJE",nota(li))
    except Exception as e: print("==",nome,"HOJE erro",e)
    g0=img.convert("L")
    for corte in (0,1):
        g=corta(g0) if corte else g0
        for esc in (2,2.5,3,4):
            e=esc*150/kw.get("dpi",150)
            for filt in ("nada","nitido","suave"):
                x=g.resize((round(g.width*e),round(g.height*e)),Image.LANCZOS)
                if filt=="nitido": x=x.filter(ImageFilter.UnsharpMask(radius=2.2*e/2,percent=130,threshold=2))
                if filt=="suave": x=x.filter(ImageFilter.GaussianBlur(e*.35))
                x=ld._clarear(x); t0=time.time()
                try: n=nota(ler(x))
                except Exception as ex: n=(str(ex)[:60],)
                print(nome,"corte",corte,"x",esc,filt,x.size,sum(v is True for v in n[:3]),n,round(time.time()-t0,2),flush=True)
