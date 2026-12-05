# FC27 Ball Detector
Estado: infraestructura de entrenamiento, sin pesos entrenados.
Instalar Python y pip install ultralytics opencv-python onnx onnxslim.
Extraer fotogramas: python training/extract_frames.py partido.mp4 --split train --id partido01
Separar partidos completos entre train, val y test. Etiquetar manualmente el balón visible con cajas YOLO clase 0; incluir imágenes negativas con etiquetas vacías. Guardar etiquetas en dataset/labels/{split}. No etiquetar indicadores ni líneas.
Crear data.yaml con path absoluto a training/dataset, train: images/train, val: images/val, test: images/test, names: {0: ball}.
Ejecutar python training/train_fc27.py --data training/data.yaml --device 0 desde raíz. Revisar recall, precision y errores en partidos reservados antes de publicar pesos. Revisar licencia Ultralytics antes de distribución. El archivo ONNX exportado todavía requiere integración de inferencia en navegador.
