import argparse, cv2
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('video')
p.add_argument('--split',choices=['train','val','test'],required=True)
p.add_argument('--id',required=True)
a=p.parse_args()
out=Path('training/dataset/images')/a.split
out.mkdir(parents=True,exist_ok=True)
cap=cv2.VideoCapture(a.video)
fps=cap.get(cv2.CAP_PROP_FPS)
if fps<=0: raise ValueError('Video no válido')
step=max(1,round(fps/3))
i=0
while True:
 ok,frame=cap.read()
 if not ok: break
 if i%step==0: cv2.imwrite(str(out/f'{a.id}_{i:08}.jpg'),frame)
 i+=1
cap.release()
