from flask import Flask, request, jsonify, send_file
# Работа с БД и S3-хранилищем
from app.db_utils import VectorDB, S3Storage
# Функция для получения эмбединга изображения
from app.ml_utils import embed_image
import os
import tempfile

# Создаём Flask-приложение
app = Flask(__name__)

# Читаем настройки из переменных окружения
DB_URL = os.getenv("DATABASE_URL")
S3_ENDPOINT = os.getenv("S3_ENDPOINT")
S3_ACCESS = os.getenv("S3_ACCESS_KEY")
S3_SECRET = os.getenv("S3_SECRET_KEY")
S3_BUCKET = os.getenv("S3_BUCKET")

# Инициализируем подключение к БД и к S3
DB = VectorDB(DB_URL)
S3 = S3Storage(S3_ENDPOINT, S3_ACCESS, S3_SECRET, S3_BUCKET)

@app.route("/similar", methods=["POST"])
def similar():
    """
    Принимает загруженное изображение и возвращает список похожих.
    Формат ответа: [{filename, distance, url}, ...]
    """
    # Достаём файл из запроса
    file = request.files.get("file")
    # Сколько ближайших соседей вернуть (по умолчанию 5)
    limit = int(request.form.get("limit", 5))

    # Если файл не пришёл — сразу ошибка
    if not file:
        return jsonify({"error": "No file"}), 400

    # Временно сохраняем файл на диск, чтобы передать в embed_image
    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        file.save(tmp.name)
        tmp_path = tmp.name
    
    try:
        # Считаем эмбеддинг изображения
        emb = embed_image(tmp_path)
        # Ищем в БД ближайшие по вектору
        results = DB.find_similar(emb, limit)
        
        # Жёстко задаём базовый URL, чтобы ссылки работали из браузера
        host_url = "http://localhost:5000"
        
        # Формируем удобный JSON-ответ для фронтенда
        response = [
            {
                "filename": r[0],                      # имя файла в S3
                "distance": float(r[1]),              # расстояние до запроса
                "url": f"{host_url}/images/{r[0]}"    # готовая ссылка для <img>
            } 
            for r in results
        ]
        return jsonify(response)
    finally:
        # В любом случае удаляем временный файл
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

@app.route("/upload", methods=["POST"])
def upload():
    """
    Загружает новое изображение в S3 и добавляет его эмбеддинг в БД.
    """
    file = request.files.get("file")
    if not file:
        return jsonify({"error": "No file"}), 400

    # Имя файла берём из исходного аплоада
    filename = file.filename

    # Временно сохраняем картинку на диск
    with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as tmp:
        file.save(tmp.name)
        tmp_path = tmp.name

    try:
        # Получаем эмбеддинг
        emb = embed_image(tmp_path)
        # Загружаем байты картинки в S3 под именем filename
        with open(tmp_path, "rb") as f:
            S3.upload_image(f, filename)
        # Сохраняем эмбеддинг и имя файла в БД
        DB.insert_image(emb, filename)
        return jsonify({"status": "ok", "filename": filename})
    finally:
        # Удаляем временный файл
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

@app.route("/images/<path:filename>", methods=["GET"])
def get_image(filename):
    """
    Отдаёт изображение по имени файла через прокси с S3.
    """
    try:
        # Скачиваем файл из S3 во временный буфер
        file_stream = S3.download_image(filename)
        # Отдаём байты как JPEG
        return send_file(file_stream, mimetype='image/jpeg')
    except Exception as e:
        # Если что-то пошло не так (нет файла, ошибка S3 и т.д.)
        return jsonify({"error": str(e)}), 404

@app.route("/stats", methods=["GET"])
def stats():
    """
    Возвращает количество записей в таблице эмбеддингов.
    """
    DB.connect()
    cur = DB.conn.cursor()
    cur.execute("SELECT COUNT(*) FROM embeddings;")
    count = cur.fetchone()[0]
    cur.close()
    return jsonify({"total_images": count})

if __name__ == "__main__":
    # При первом запуске создаём таблицу и индекс, если их ещё нет
    DB.init_table()
    # Запускаем API-сервис
    app.run(host="0.0.0.0", port=5000)
