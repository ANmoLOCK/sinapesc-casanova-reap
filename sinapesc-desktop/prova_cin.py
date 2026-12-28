import time
import cin_ficticia as c, leitor_velho as lv
from controle import leitor_documento as ln, dados_documento as dd
A4=(595.3,841.9)
casos=[("tira 150",dict(dpi=150),0),("tira 200",dict(dpi=200),0),("tira 300",dict(dpi=300),0),("A4 200",dict(dpi=200),1),("A4 300",dict(dpi=300),1),("A4 300 torta 2",dict(dpi=300,torto=2),1)]
for nome,kw,a4 in casos:
    img=c.escaneada(**kw); arq=c.pdf(c.folha_a4(img,kw["dpi"]),A4) if a4 else c.pdf(img)
    for q,m in (("publicada",lv),("nova",ln)):
        t=time.time(); li,_=m.ler(arq,"a.pdf"); r=dd.extrair(li,nome=c.NOME); t=round(time.time()-t,1)
        ok=(round(dd.semelhanca(dd._nome_chave(r["nome"]),dd._nome_chave(c.NOME)),2), r["cpfs"]==["11144477735"], r["nascimento"]==c.NASC)
        print("==",nome,"|",q,"|",ok,r,t,"s",flush=True)
        if q=="nova" and ok!=(1.0,True,True): print("     |"," / ".join(" ".join(p.texto for p in l) for l in li)[:900])
# 2
