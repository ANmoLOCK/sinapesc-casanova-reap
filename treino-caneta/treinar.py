import sys,time,os,torch,numpy as np,torch.nn.functional as F
from torch.utils.data import IterableDataset,DataLoader
import gerar; from rede import Rede
A=os.path.dirname(os.path.abspath(__file__))
class D(IterableDataset):
    def __iter__(s):
        w=torch.utils.data.get_worker_info(); gerar.semear(int(time.time())%100000*10+w.id)
        while True:
            try: x,y,m=gerar.exemplo()
            except Exception: continue
            yield torch.from_numpy(x.copy()).permute(2,0,1).float()/255,torch.from_numpy(y.copy())[None].float()/255,torch.from_numpy(m.copy())[None].float()/255
if __name__=='__main__':
    minutos=float(sys.argv[1]); torch.set_num_threads(3); r=Rede().to(memory_format=torch.channels_last); print(sum(p.numel() for p in r.parameters()),flush=True)
    if len(sys.argv)>2: r.load_state_dict(torch.load(sys.argv[2]))
    o=torch.optim.AdamW(r.parameters(),lr=2.5e-3,weight_decay=1e-4); t0=time.time(); n=0; md=0; it=iter(DataLoader(D(),batch_size=8,num_workers=3,prefetch_factor=4))
    while (p:=(time.time()-t0)/60/minutos)<1:
        for g in o.param_groups: g['lr']=max(2.5e-3*min(1,n/200)*(1-p)**1.2,3e-5)
        x,y,m=next(it); z=r(x.to(memory_format=torch.channels_last)); q=torch.sigmoid(z); l=F.binary_cross_entropy_with_logits(z,y,weight=1+2*y+3*m)+.5*(1-(2*(q*y).sum()+1)/(q.sum()+y.sum()+1))
        o.zero_grad(); l.backward(); torch.nn.utils.clip_grad_norm_(r.parameters(),2); o.step(); n+=1; md=.98*md+.02*l.item() if n>1 else l.item()
        if n%100==0: print(n,round(md,4),round((time.time()-t0)/n,3),flush=True)
        if n%500==0: torch.save(r.state_dict(),A+'/pesos.pt')
    torch.save(r.state_dict(),A+'/pesos.pt'); print('fim',n,flush=True)
