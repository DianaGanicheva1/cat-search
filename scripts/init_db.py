#!/usr/bin/env python3
import os
import sys
from pathlib import Path
from tqdm import tqdm

# Добавляем родительскую директорию в путь, чтобы видеть пакет 'app'
# Скрипт лежит в scripts/, значит корень проекта на уровень выше
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from app.ml_utils import embed_image
from app.db_utils import VectorDB, S3Storage

# Получаем настройки из переменных окружения
DATABASE_URL = os.getenv("DATABASE_URL")
DATA_DIR = os.getenv("DATA_DIR", "./data/cat_images") # Дефолт для локального запуска

S3_ENDPOINT = os.getenv("S3_ENDPOINT")
S3_ACCESS = os.getenv("S3_ACCESS_KEY")
S3_SECRET = os.getenv("S3_SECRET_KEY")
S3_BUCKET = os.getenv("S3_BUCKET")


def init_dataset():
    # Проверяем папку с картинками
    data_dir = Path(DATA_DIR)
    if not data_dir.exists():
        print(f"Directory {data_dir} not found.")
        return False

    # Собираем все картинки (jpg, png)
    image_extensions = {'.jpg', '.jpeg', '.png'}
    image_files = sorted([
        f for f in data_dir.iterdir()
        if f.is_file() and f.suffix.lower() in image_extensions
    ])

    if not image_files:
        print("No images found.")
        return False

    # Подключаемся к базе и хранилищу
    db = VectorDB(DATABASE_URL)
    s3 = S3Storage(S3_ENDPOINT, S3_ACCESS, S3_SECRET, S3_BUCKET)
    
    # Создаем таблицу, если ее нет
    db.init_table()
    print(f"Found {len(image_files)} images. Processing...")

    # Проходим по всем файлам с прогресс-баром
    for image_path in tqdm(image_files):
        try:
            filename = image_path.name
            # Получаем вектор для картинки
            embedding = embed_image(str(image_path))
            # Загружаем файл в S3
            with open(image_path, "rb") as f:
                s3.upload_image(f, filename)
            # Сохраняем вектор в базу
            db.insert_image(embedding, filename)
        except Exception as e:
            print(f"Failed to process {image_path}: {e}")

    db.close()
    return True


if __name__ == "__main__":
    init_dataset()
