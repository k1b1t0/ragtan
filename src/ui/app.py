import os
import logging
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from ..config import IMAGE_DIR
from ..rag.chatbot import ChatbotService

# Cau hinh logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="RAGTAN Chatbot API")

# Khoi tao Chatbot service
chatbot_service = ChatbotService()

# Định nghĩa request schema cho API
class ChatRequest(BaseModel):
    message: str

# API endpoint phuc vu chat
@app.post("/api/chat")
async def chat_endpoint(request: ChatRequest):
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Tin nhan khong duoc de trong")
    try:
        response = chatbot_service.get_response(request.message)
        return response
    except Exception as e:
        logger.exception("Loi trong qua trinh xu ly chat: %s", e)
        raise HTTPException(status_code=500, detail=str(e))

# Mount thu muc chua anh comment cua Facebook de frontend load bang the <img>
if os.path.exists(IMAGE_DIR):
    app.mount("/images", StaticFiles(directory=IMAGE_DIR), name="images")
    logger.info("Da mount thu muc anh tai: %s", IMAGE_DIR)
else:
    logger.error("Thu muc anh khong ton tai tai: %s. Khong the hien thi comment!", IMAGE_DIR)

# Mount frontend static (index.html, styles, js)
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

@app.get("/", response_class=HTMLResponse)
async def get_index():
    index_path = os.path.join(static_dir, "index.html")
    if not os.path.exists(index_path):
        return HTMLResponse(
            content="<h3>Khong tim thay tap tin index.html. Vui long kiem tra src/ui/static/</h3>", 
            status_code=404
        )
    with open(index_path, "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())
