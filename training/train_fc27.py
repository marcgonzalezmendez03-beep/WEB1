from pathlib import Path
import argparse, shutil
from ultralytics import YOLO
p=argparse.ArgumentParser()
p.add_argument('--data',required=True)
p.add_argument('--device',default='0')
a=p.parse_args()
model=YOLO('yolo11n.pt')
model.train(data=str(Path(a.data).resolve()),epochs=100,imgsz=1280,batch=4,device=a.device,project='runs/fc27',name='ball',patience=25,fliplr=.5,mosaic=.5)
best=YOLO(str(Path(model.trainer.best)))
metrics=best.val(data=str(Path(a.data).resolve()),split='test',imgsz=1280,device=a.device)
print(metrics.results_dict)
out=best.export(format='onnx',imgsz=1280,opset=17,dynamic=False,nms=False,device='cpu')
dest=Path('public/models/fc27-ball.onnx')
dest.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile(out,dest)
