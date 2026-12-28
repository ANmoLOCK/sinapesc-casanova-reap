import time
import cin_ficticia as c
from controle import leitor_documento as ld, dados_documento as dd
casos={"igual":{}, "mais borrado":dict(borrao=.8,qualidade=45), "torto 1.5":dict(torto=1.5), "torto -3":dict(torto=-3), "reto":dict(torto=0), "300dpi":dict(dpi=300), "100dpi":dict(dpi=100,borrao=.4), "200dpi":dict(dpi=200), "borrado e torto":dict(borrao=.7,torto=2)}
for nome,kw in casos.items():
    img=c.escaneada(**kw); t=time.time(); li,o=ld.ler(c.pdf(img),"a.pdf"); r=dd.extrair(li,nome=c.NOME); t=round(time.time()-t,2)
    ok=(dd._nome_chave(r["nome"])==dd._nome_chave(c.NOME), r["cpfs"]==["11144477735"], r["nascimento"]==c.NASC)
    print("==",nome,sum(ok),ok,r,t,"s",flush=True)
    if sum(ok)<3:
        for l in li:
            x=" ".join(p.texto for p in l)
            if any(k in x.upper() for k in ("CPF","PERSON","777","444","NOME","NAME","JOSE","SILVA","NASC")): print("     |",x)
