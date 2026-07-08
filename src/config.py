import os

# Cau hinh chung cho ca Crawler va OCR
DB_PATH = os.getenv("DB_PATH", "data/tan_quotes.db")
IMAGE_DIR = os.getenv("IMAGE_DIR", "data/raw_images")
CDP_URL = os.getenv("CDP_URL", "http://localhost:9222")
VECTOR_INDEX_PATH = os.getenv("VECTOR_INDEX_PATH", "data/vector_index.pkl")
