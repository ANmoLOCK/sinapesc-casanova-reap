import torch,torch.nn as nn,torch.nn.functional as F
def b(i,o): return nn.Sequential(nn.Conv2d(i,o,3,padding=1,bias=False),nn.BatchNorm2d(o),nn.ReLU(True),nn.Conv2d(o,o,3,padding=1,bias=False),nn.BatchNorm2d(o),nn.ReLU(True))
class Rede(nn.Module):
    """U-Net que trabalha na metade do tamanho; entra e sai no tamanho cheio."""
    def __init__(s,c=(24,40,64,80)):
        super().__init__(); s.d=nn.ModuleList([b(12 if i==0 else c[i-1],c[i]) for i in range(4)]); s.u=nn.ModuleList([b(c[i+1]+c[i],c[i]) for i in range(3)]); s.f=nn.Conv2d(c[0],4,3,padding=1)
    def forward(s,x):
        p=[]; x=F.pixel_unshuffle(x,2)
        for i,m in enumerate(s.d):
            x=m(x if i==0 else F.max_pool2d(x,2)); p.append(x)
        for i in (2,1,0): x=s.u[i](torch.cat([F.interpolate(x,scale_factor=2.0,mode='nearest'),p[i]],1))
        return F.pixel_shuffle(s.f(x),2)
