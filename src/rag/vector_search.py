import os
import pickle
import sqlite3
import logging
import numpy as np
from sentence_transformers import SentenceTransformer
from ..config import DB_PATH, VECTOR_INDEX_PATH

# Cau hinh logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class VectorSearchEngine:
    def __init__(self, index_path: str = VECTOR_INDEX_PATH, db_path: str = DB_PATH):
        self.index_path = index_path
        self.db_path = db_path
        # Su dung model da ngon ngu nhe, ho tro tieng Viet rat tot (~110MB)
        self.model_name = "paraphrase-multilingual-MiniLM-L12-v2"
        self.model = None
        self.index_data = []

    def _load_model(self):
        """Khoi tao va tai model embedding neu chua co."""
        if self.model is None:
            logger.info(f"Dang tai model embedding: {self.model_name}...")
            self.model = SentenceTransformer(self.model_name)
            logger.info("Tai model thanh cong!")

    def build_index(self, force: bool = False):
        """
        Doc tat ca cac quote da duoc lam sach tu SQLite,
        tao vector bieu dien (embedding) va luu vao file pickle index.
        """
        if not force and os.path.exists(self.index_path):
            logger.info(f"File index da ton tai tai {self.index_path}. Bo qua buoc build.")
            self.load_index()
            return

        if not os.path.exists(self.db_path):
            logger.error(f"Khong tim thay DB tai {self.db_path}. Vui long chay Crawler va OCR truoc.")
            return

        # Lay du lieu tu DB
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT id, fbid, clean_ocr FROM posts WHERE status = 'processed'")
        rows = cursor.fetchall()
        conn.close()

        if not rows:
            logger.warning("Khong tim thay comment nao da duoc lam sach (status='processed') trong DB.")
            return

        logger.info(f"Bat dau build index cho {len(rows)} comments...")
        self._load_model()

        ids = [row[0] for row in rows]
        fbids = [row[1] for row in rows]
        quotes = [row[2] for row in rows]

        # Gen vector cho tat ca comment cung luc
        embeddings = self.model.encode(quotes, show_progress_bar=True, convert_to_numpy=True)

        # Chuan hoa cac vector ve do dai bang 1 de tinh Cosine Similarity bang tich vo huong (dot product) nhanh hon
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        # Tranh chia cho 0
        norms = np.where(norms == 0, 1e-9, norms)
        normalized_embeddings = embeddings / norms

        self.index_data = []
        for i in range(len(rows)):
            self.index_data.append({
                "id": ids[i],
                "fbid": fbids[i],
                "quote": quotes[i],
                "embedding": normalized_embeddings[i]
            })

        # Luu index ra file o dia
        os.makedirs(os.path.dirname(self.index_path), exist_ok=True)
        with open(self.index_path, "wb") as f:
            pickle.dump(self.index_data, f)
        logger.info(f"Da build va luu index thanh cong tai {self.index_path}")

    def load_index(self):
        """Tai file index da build truoc do len bo nho."""
        if not os.path.exists(self.index_path):
            logger.warning(f"File index chua ton tai tai {self.index_path}. Vui long build index truoc.")
            self.index_data = []
            return

        with open(self.index_path, "rb") as f:
            self.index_data = pickle.load(f)
        logger.info(f"Da tai thanh cong {len(self.index_data)} vectors tu file index.")

    def search(self, query: str, top_k: int = 3) -> list:
        """
        Tim kiem cac comment co y nghia gan nhat voi cau hoi (query).
        Tra ve list cac ket qua gom score, fbid va quote.
        """
        if not self.index_data:
            self.load_index()
            if not self.index_data:
                logger.error("Index rong, khong the tim kiem.")
                return []

        self._load_model()
        
        # Gen embedding cho cau truy van cua user
        query_embedding = self.model.encode(query, convert_to_numpy=True)
        query_norm = np.linalg.norm(query_embedding)
        if query_norm > 0:
            query_embedding = query_embedding / query_norm

        results = []
        for item in self.index_data:
            # Tich vo huong giua 2 vector da duoc chuan hoa chinh la Cosine Similarity
            similarity = float(np.dot(query_embedding, item["embedding"]))
            results.append({
                "id": item["id"],
                "fbid": item["fbid"],
                "quote": item["quote"],
                "score": similarity
            })

        # Sap xep theo diem so giam dan
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]


if __name__ == "__main__":
    # Khoi chay test engine tu CLI
    engine = VectorSearchEngine()
    
    # Kiem tra neu chua co index thi build luon
    if not os.path.exists(VECTOR_INDEX_PATH):
        engine.build_index()
    else:
        engine.load_index()

    print("\n--- TEST VECTOR SEARCH CLIENT ---")
    while True:
        try:
            query = input("\nNhap cau hoi tim kiem (bam Ctrl+C de thoat): ").strip()
            if not query:
                continue
            
            matches = engine.search(query, top_k=3)
            print("\nKet qua phu hop nhat:")
            for idx, match in enumerate(matches, 1):
                print(f"{idx}. Score: {match['score']:.4f} | FBID: {match['fbid']}")
                print(f"   Quote: \"{match['quote']}\"")
                print(f"   Duong dan anh: data/raw_images/{match['fbid']}.jpg")
        except (KeyboardInterrupt, EOFError):
            print("\nDa thoat khoi chuong trinh test.")
            break
