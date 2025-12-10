import torch
import torchvision.transforms as transforms
from torchvision.models import mobilenet_v2
from PIL import Image
import numpy as np

# Глобальная переменная, чтобы хранить загруженную модель
_model_cache = None

def load_model():
    # Загружаем MobileNetV2, если она еще не в памяти
    global _model_cache
    if _model_cache is not None:
        return _model_cache

    # Берем предобученную модель (pretrained=True)
    model = mobilenet_v2(pretrained=True)
    
    # Делаем обертку, потому что нам нужны только векторы признаков
    # Последние слои классификации отрезаем
    class _EmbedModel(torch.nn.Module):
        def __init__(self, base):
            super().__init__()
            self.features = base.features
            # Пулинг усредняет данные, чтобы получить вектор нужного размера
            self.pool = torch.nn.AdaptiveAvgPool2d(1)

        def forward(self, x):
            x = self.features(x)
            x = self.pool(x)
            # Выпрямляем результат в плоский вектор
            x = x.view(x.size(0), -1)
            return x

    embed_model = _EmbedModel(model)
    # Переводим в режим eval, чтобы не обновлять веса
    embed_model.eval()
    # Работаем на процессоре
    embed_model.to("cpu")

    _model_cache = embed_model
    return _model_cache


def embed_image(image_path) -> np.ndarray:
    # Главная функция: берет картинку и возвращает вектор чисел
    if isinstance(image_path, str):
        img = Image.open(image_path).convert("RGB")
    else:
        img = image_path.convert("RGB")

    # Стандартная подготовка картинки для нейросети
    # Ресайз, обрезка по центру и нормализация цветов
    transform = transforms.Compose([
        transforms.Resize(256),
        transforms.CenterCrop(224),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], 
                             std=[0.229, 0.224, 0.225])
    ])

    # Добавляем размерность батча (1, 3, 224, 224)
    img_tensor = transform(img).unsqueeze(0).to("cpu")

    model = load_model()
    
    # Считаем эмбеддинг, отключаем градиенты для экономии памяти
    with torch.no_grad():
        emb = model(img_tensor)

    # Убираем лишние размерности и возвращаем как массив numpy
    emb = emb.squeeze(0).cpu().numpy()
    return emb.astype(np.float32)
