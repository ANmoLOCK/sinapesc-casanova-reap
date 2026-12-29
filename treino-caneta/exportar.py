import sys,torch,torch.nn as nn
from rede import Rede
torch.set_num_threads(1)
r=Rede(); r.load_state_dict(torch.load('pesos.pt')); r.eval(); m=nn.Sequential(r,nn.Sigmoid()).eval()
d=sys.argv[1]  # ../sinapesc-desktop/assets/modelos/caneta.onnx
torch.onnx.export(m,torch.zeros(1,3,192,384),d,input_names=['foto'],output_names=['caneta'],dynamic_axes={'foto':{2:'a',3:'l'},'caneta':{2:'a',3:'l'}},opset_version=17,dynamo=False)
import os; print(os.path.getsize(d))
