import random
import logging
from .vector_search import VectorSearchEngine

logger = logging.getLogger(__name__)

class ChatbotService:
    def __init__(self):
        # Khoi tao engine tim kiem vector
        self.search_engine = VectorSearchEngine()
        self.search_engine.load_index()

    def get_response(self, message: str) -> dict:
        """
        Tiep nhan tin nhan tu user, tim kiem cac quote phu hop nhat,
        sau do lua chon ngau nhien co trong so trong top 3 ket qua.
        """
        # Tim top 3 vector khop nhat
        matches = self.search_engine.search(message, top_k=3)
        
        if not matches:
            return self._fallback_response("Khong tim thay ket qua nao.")

        # Nguong diem so toi thieu (neu match phu hop nhat co score qua thap, bot se tu choi)
        best_score = matches[0]["score"]
        if best_score < 0.25:
            logger.info(f"Diem so cao nhat thap ({best_score:.4f} < 0.25). Tra ve phan hoi mac dinh.")
            return self._fallback_response("Cau hoi nam ngoai hieu biet cua anh Ngoc.")

        # Lua chon ngau nhien co trong so theo rank cua user de tao su tu nhien
        # 3 lua chon: Rank 1 (50%), Rank 2 (30%), Rank 3 (20%)
        selected_match = None
        
        if len(matches) >= 3:
            choice = random.choices(matches, weights=[0.50, 0.30, 0.20], k=1)[0]
            selected_match = choice
        elif len(matches) == 2:
            choice = random.choices(matches, weights=[0.65, 0.35], k=1)[0]
            selected_match = choice
        else:
            selected_match = matches[0]

        logger.info(f"User query: '{message}' | Selected FBID: {selected_match['fbid']} (Score: {selected_match['score']:.4f})")
        
        return {
            "success": True,
            "fbid": selected_match["fbid"],
            "quote": selected_match["quote"],
            "score": selected_match["score"],
            "image_url": f"/images/{selected_match['fbid']}.jpg"
        }

    def _fallback_response(self, reason: str) -> dict:
        """Phan hoi du phong neu khong tim thay comment nao phu hop."""
        # Chon ngau nhien 1 quote kinh dien lam fallback mac dinh
        fallbacks = [
            {"fbid": "105801721844551", "quote": "Khó em a", "reason": "Mac dinh: Kho em a"},
            {"fbid": "105801525177904", "quote": "Chém tí cho vui mà em", "reason": "Mac dinh: Chem ti cho vui"},
        ]
        selected = random.choice(fallbacks)
        return {
            "success": False,
            "reason": reason,
            "fbid": selected["fbid"],
            "quote": selected["quote"],
            "score": 0.0,
            "image_url": f"/images/{selected['fbid']}.jpg"
        }
