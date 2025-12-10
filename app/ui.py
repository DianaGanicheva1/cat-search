import gradio as gr
from PIL import Image
import io
import os
import requests

# Gradio работает внутри контейнера, ему нужно знать где API
# Если переменной нет, стучимся по дефолтному адресу
API_URL = os.getenv("API_URL", "http://api:5000")

def find_similar(image):
    # Если картинку не загрузили, ничего не делаем
    if image is None:
        return ""

    # Конвертируем PIL Image в байты для отправки
    buf = io.BytesIO()
    image.save(buf, format="JPEG")
    buf.seek(0)
    
    files = {"file": ("query.jpg", buf, "image/jpeg")}
    
    try:
        # Делаем запрос к нашему бэкенду
        response = requests.post(f"{API_URL}/similar", files=files)
        if response.status_code == 200:
            data = response.json()
            # Приходит список словарей: [{"filename": "...", "distance": 0.1, "url": "..."}]
            
            # Собираем HTML вручную, чтобы красиво отобразить сетку
            html_content = "<div style='display: flex; flex-wrap: wrap; gap: 15px;'>"
            
            for item in data:
                url = item["url"]
                # Хак: если API вернул внутренний адрес докера, меняем на localhost
                # Иначе браузер на хосте не увидит картинку
                if "api:5000" in url:
                    url = url.replace("api:5000", "localhost:5000")
                
                dist = item.get("distance", 0.0)
                
                # Верстаем карточку для каждой найденной картинки
                html_content += f"""
                <div style='text-align: center; border: 1px solid #ddd; padding: 10px; border-radius: 8px;'>
                    <img src='{url}' style='height: 200px; width: 200px; object-fit: cover; border-radius: 4px; display: block;'>
                    <p style='margin-top: 5px; font-weight: bold;'>Dist: {dist:.4f}</p>
                </div>
                """
            html_content += "</div>"
            
            return html_content
        else:
            return f"<div>Ошибка API: {response.status_code}</div>"
    except Exception as e:
        print(f"Error: {e}")
        return f"<div>Ошибка соединения: {e}</div>"


def upload_image(image):
    # Функция загрузки новой картинки в базу
    if image is None:
        return "Нет изображения"
    
    buf = io.BytesIO()
    image.save(buf, format="JPEG")
    buf.seek(0)
    # Генерируем случайное имя файла, чтобы не было повторов
    filename = f"upload_{os.urandom(4).hex()}.jpg"
    
    files = {"file": (filename, buf, "image/jpeg")}
    try:
        requests.post(f"{API_URL}/upload", files=files)
        return "Успешно загружено!"
    except Exception as e:
        return f"Ошибка: {e}"


# Описываем интерфейс с вкладками
with gr.Blocks() as demo:
    gr.Markdown("# 🐱 Поиск похожих котиков")
    
    with gr.Tab("Поиск"):
        with gr.Row():
            with gr.Column():
                img_input = gr.Image(type="pil", label="Загрузите фото")
                search_btn = gr.Button("Найти", variant="primary")
            with gr.Column():
                # Используем HTML компонент для гибкого вывода результатов
                gallery = gr.HTML(label="Результаты")
        
        # По клику запускаем поиск
        search_btn.click(find_similar, inputs=img_input, outputs=gallery)

    with gr.Tab("Загрузка в базу"):
        upload_input = gr.Image(type="pil", label="Новый котик")
        upload_btn = gr.Button("Загрузить")
        upload_res = gr.Textbox(label="Статус")
        
        upload_btn.click(upload_image, inputs=upload_input, outputs=upload_res)


if __name__ == "__main__":
    # Читаем порт из окружения или ставим 8080 по дефолту
    port = int(os.getenv("UI_PORT", 8080))
    # 0.0.0.0 нужно чтобы контейнер был доступен снаружи
    demo.launch(server_name="0.0.0.0", server_port=port)
