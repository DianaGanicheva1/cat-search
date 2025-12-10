from typing import List, Tuple, Optional, Union

import psycopg2
import numpy as np
from PIL import Image
import boto3
from botocore.exceptions import ClientError
import io


class VectorDB:
    # Класс для работы с базой данных и векторами
    def __init__(self, db_url: str):
        self.db_url = db_url
        self.conn = None

    def connect(self):
        # Подключаемся к базе, если соединения еще нет
        if self.conn is None:
            self.conn = psycopg2.connect(self.db_url)

    def init_table(self):
        # Создаем таблицу и нужные расширения при старте
        if self.conn is None:
            self.connect()
        cur = self.conn.cursor()
        
        # Включаем поддержку векторов в постгресе
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        
        # Таблица для хранения путей к файлам и их векторов
        # Вектор размером 1280 берем из MobileNetV2
        cur.execute("""
            CREATE TABLE IF NOT EXISTS embeddings (
                id SERIAL PRIMARY KEY,
                filename TEXT,
                embedding vector(1280) NOT NULL,
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        
        # Делаем индекс ivfflat для быстрого поиска похожих картинок
        # Это работает быстрее чем обычный перебор
        cur.execute("""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE indexname = 'idx_embedding') THEN
                    CREATE INDEX idx_embedding ON embeddings USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
                END IF;
            END
            $$;
        """)
        self.conn.commit()
        cur.close()

    def insert_image(self, embedding: np.ndarray, filename: str):
        # Добавляем запись в базу
        if self.conn is None:
            self.connect()
        cur = self.conn.cursor()
        
        # Превращаем массив numpy в строку, чтобы постгрес понял
        emb_str = "[" + ",".join(map(str, embedding.tolist())) + "]"
        
        cur.execute(
            "INSERT INTO embeddings (filename, embedding) VALUES (%s, %s);",
            (filename, emb_str)
        )
        self.conn.commit()
        cur.close()

    def find_similar(self, query_embedding: np.ndarray, limit: int = 5) -> List[Tuple]:
        # Ищем ближайшие вектора в базе
        if self.conn is None:
            self.connect()
        cur = self.conn.cursor()
        
        emb_str = "[" + ",".join(map(str, query_embedding.tolist())) + "]"
        
        # Сортируем по расстоянию: чем меньше дистанция, тем больше похоже
        # Оператор <-> это косинусное расстояние
        cur.execute(
            "SELECT filename, embedding <-> %s as distance FROM embeddings ORDER BY distance LIMIT %s;",
            (emb_str, limit)
        )
        rows = cur.fetchall()
        cur.close()
        return rows

    def close(self):
        # Закрываем соединение
        if self.conn:
            self.conn.close()
            self.conn = None


class S3Storage:
    # Класс для работы с хранилищем файлов MinIO (S3)
    def __init__(self, endpoint: str, access_key: str, secret_key: str, bucket: str):
        self.bucket = bucket
        # Настраиваем клиент boto3
        self.s3 = boto3.client(
            's3',
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key
        )
        # Сразу проверяем, есть ли бакет
        self.ensure_bucket_exists()

    def ensure_bucket_exists(self):
        # Если бакета нет, создаем его
        try:
            self.s3.head_bucket(Bucket=self.bucket)
        except ClientError:
            self.s3.create_bucket(Bucket=self.bucket)

    def upload_image(self, image_file, object_name: str) -> str:
        # Загружаем файл в хранилище
        if isinstance(image_file, str):
            with open(image_file, "rb") as f:
                 self.s3.upload_fileobj(f, self.bucket, object_name)
        else:
            self.s3.upload_fileobj(image_file, self.bucket, object_name)
            
        return f"{self.s3.meta.endpoint_url}/{self.bucket}/{object_name}"

    def download_image(self, object_name: str) -> io.BytesIO:
        # Скачиваем файл в оперативную память
        file_stream = io.BytesIO()
        self.s3.download_fileobj(self.bucket, object_name, file_stream)
        # Перематываем в начало, чтобы можно было читать
        file_stream.seek(0)
        return file_stream

    def list_images(self, prefix: str = "") -> List[str]:
        # Получаем список файлов в бакете
        resp = self.s3.list_objects_v2(Bucket=self.bucket, Prefix=prefix)
        if 'Contents' in resp:
            return [obj['Key'] for obj in resp['Contents']]
        return []