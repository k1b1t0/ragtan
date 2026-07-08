import os
import re
import sqlite3
import logging
import easyocr
import torch

from ..config import DB_PATH, IMAGE_DIR

# Thiet lap logging de theo doi qua trinh chay
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def clean_vietnamese_ocr_noise(text: str) -> str:
    """
    Sua cac loi chinh ta pho bien do EasyOCR doc sai cac ky tu tieng Viet.
    Cac loi nay duoc tong hop tu ket qua ocr thuc te.
    """
    replacements = {
        r"hồ»“i": "hồi",
        r"hồ»": "hồi",
        r"đ‘": "đ",
        r"Äội": "Đội",
        r"đáịnh": "định",
        r"lỗ—i": "lỗi",
        r"em ạ ạ": "em ạ",
        r"há»i": "hỏi",
        r"Thích Phản há»i": "",
        r"Thích Phản hồi": "",
    }
    for pattern, repl in replacements.items():
        text = re.sub(pattern, repl, text)
    return text


def clean_quote_from_raw_text(text: str) -> str:
    """
    Lam sach cau comment (quote) tu text OCR tho hoac tu Alt text cua FB.
    Loai bo cac tien to ten Truong Anh Ngoc, ten nguoi dung duoc reply,
    va cac hau to nut bam/thoi gian cua Facebook.
    """
    if not text:
        return ""

    # Chuan hoa cac ky tu bi loi OCR
    text = clean_vietnamese_ocr_noise(text)

    # 1. Xoa bo cac tien to tieu de comment pho bien o dau dong
    text = re.sub(r"^(Tác\s*giả|Author|T\s*Tắc\s*giả|Tácgiả\s*Tác|Phù\s*hợp\s*nhất)\s*", "", text, flags=re.IGNORECASE)

    # 2. Cat chuoi de bat dau tu SAU ten cua BLV Truong Anh Ngoc
    an_variants = [
        r"BLV\s*Anh\s*Ngọc",
        r"Truong\s*Anh\s*Ngoc",
        r"Trương\s*Anh\s*Ngọc",
        r"Anh\s*Ngọc",
        r"BLV\s*Anh\s*Ngoc",
        r"Truong\s*Truong\s*Anh\s*Ngoc"
    ]
    an_pattern = "|".join(an_variants)
    match = re.search(an_pattern, text, flags=re.IGNORECASE)
    if match:
        text = text[match.end():].strip()

    # 3. Loai bo cac hau to thoi gian va nut tuong tac o cuoi comment
    # Loai bo thong tin luot like/reply co kem theo nut chuc nang
    text = re.sub(r"\s+\d+\s*(đã\s+)?(thích|phản\s*hồi|trả\s*lời|like|reply|buồn|haha|tim|love).*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+(thích|phản\s*hồi|trả\s*lời|like|reply|buồn|haha|tim|love)\s+\d+.*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+(thích|phản\s*hồi|trả\s*lời|like|reply|buồn|haha|tim|love)\s*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+\d+\s+(ngày|giờ|phút|tuần|năm|m|h|d|w|s)\s*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+(vừa\s+xong|vài\s+giây|vừa\s+thì)\s*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+\d+\s*(ngày|giờ|phút|tuần|năm|m|h|d|w|s)\s+(thích|phản\s*hồi|trả\s*lời|like|reply).*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+(thích|phản\s*hồi|trả\s*lời|like|reply)\s+\d+\s*(ngày|giờ|phút|tuần|năm|m|h|d|w|s).*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+\d+[dmhws]\b", "", text, flags=re.IGNORECASE)
    
    # Loai bo cac tu tieng Anh cua UI o cuoi text de tranh loi cho comment tieng Viet
    text = re.sub(r"\s+\b(id|like|reply)\b.*$", "", text, flags=re.IGNORECASE)
    
    # Loai bo phan thong tin luot xem phan hoi phu
    text = re.sub(r"\s*Xem\s+(\d+|thêm)\s*(câu\s+)?(trả\s+lời|phản\s+hồi).*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*(câu\s+trả\s+lời|phản\s+hồi)\s*$", "", text, flags=re.IGNORECASE)

    # 4. Loai bo ten cua nguoi dung duoc reply nam o dau comment cua Anh Ngoc
    # Thuat toan: Dem so tu viet hoa lien tiep o dau cau de loc ten nguoi dung
    words = text.split()
    if not words:
        return ""

    consec_cap = 0
    for w in words:
        # Loc bo cac ky tu dac biet de kiem tra chu cai dau viet hoa
        clean_w = re.sub(r"[^\w\s]", "", w)
        if clean_w and clean_w[0].isupper():
            consec_cap += 1
        else:
            break

    # Xac dinh do dai ten de loai bo khoi quote
    if consec_cap <= 1:
        name_len = 0
    elif consec_cap in (2, 3):
        name_len = 2
    else:
        name_len = 3

    quote = " ".join(words[name_len:])
    
    # Lam sach khoang trang va ky tu thua o dau cuoi
    quote = quote.strip()
    return quote


def process_ocr():
    """
    Ham chinh chay OCR cho tat ca cac anh chua duoc xu ly trong database.
    Uu tien lam sach clean_alt neu co san de tang toc do va giam tai CPU/GPU.
    Chi khoi tao va chay EasyOCR khi khong co clean_alt hoac clean_alt cho ra ket qua rong.
    """
    if not os.path.exists(DB_PATH):
        logger.error(f"Khong tim thay database tai {DB_PATH}. Vui long chay crawler truoc.")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Lay danh sach cac post chua duoc chay OCR thanh cong
    cursor.execute("""
        SELECT id, fbid, image_path, clean_alt 
        FROM posts 
        WHERE status IS NULL OR status != 'processed'
    """)
    pending_posts = cursor.fetchall()
    
    if not pending_posts:
        logger.info("Khong co post nao can chay OCR.")
        conn.close()
        return

    logger.info(f"Tim thay {len(pending_posts)} posts can xu ly.")
    
    reader = None
    success_count = 0
    
    for post_id, fbid, img_path, clean_alt in pending_posts:
        logger.info(f"Dang xu ly post ID: {post_id}, FBID: {fbid}...")
        
        clean_ocr = ""
        raw_ocr = ""
        
        # Buoc 1: Uu tien thu clean tu clean_alt co san cua FB
        if clean_alt:
            logger.info("Da tim thay clean_alt. Tien hanh lam sach va su dung...")
            clean_ocr = clean_quote_from_raw_text(clean_alt)
            if clean_ocr:
                raw_ocr = "FB_ALT_USED"
                logger.info(f"Lay thanh cong tu alt: {clean_ocr}")

        # Buoc 2: Neu khong co clean_alt hoac alt sau khi clean ra rong, moi chay EasyOCR
        if not clean_ocr:
            # Tu dong sua duong dan anh neu file ton tai
            if not img_path or not os.path.exists(img_path):
                expected_path = os.path.join(IMAGE_DIR, f"{fbid}.jpg")
                if os.path.exists(expected_path):
                    img_path = expected_path
                    cursor.execute("UPDATE posts SET image_path = ? WHERE id = ?", (img_path, post_id))
                    conn.commit()
                    logger.info(f"Da tu dong cap nhat lai image_path: {img_path}")
                else:
                    logger.warning(f"Khong tim thay file anh tai {img_path or expected_path}. Bo qua post nay.")
                    cursor.execute("UPDATE posts SET status = 'missing_image' WHERE id = ?", (post_id,))
                    conn.commit()
                    continue

            try:
                # Khoi tao EasyOCR doc chu lay neu chua khoi tao
                if reader is None:
                    logger.info("Dang khoi tao EasyOCR reader (tieng Viet & tieng Anh)...")
                    use_gpu = torch.cuda.is_available()
                    logger.info(f"Su dung GPU cho OCR: {use_gpu}")
                    reader = easyocr.Reader(["vi", "en"], gpu=use_gpu)

                # Bat dau quet chu tren anh bang EasyOCR
                ocr_results = reader.readtext(img_path, detail=0)
                raw_ocr = " ".join(ocr_results)
                logger.info(f"Raw OCR text: {raw_ocr}")
                
                # Lam sach va trich xuat cau quote tinh tuy
                clean_ocr = clean_quote_from_raw_text(raw_ocr)
                logger.info(f"Quote sau khi loc: {clean_ocr}")
                
            except Exception as e:
                logger.exception(f"Loi khi chay OCR cho post {fbid}: {e}")
                cursor.execute("UPDATE posts SET status = 'failed' WHERE id = ?", (post_id,))
                conn.commit()
                continue

        # Luu ket qua vao database va cap nhat status
        if clean_ocr:
            cursor.execute("""
                UPDATE posts 
                SET raw_ocr = ?, clean_ocr = ?, status = 'processed' 
                WHERE id = ?
            """, (raw_ocr, clean_ocr, post_id))
            conn.commit()
            success_count += 1
        else:
            logger.warning(f"Khong the trich xuat bat ky chu nao tu ca anh va alt cho post {fbid}.")
            cursor.execute("UPDATE posts SET status = 'empty_result' WHERE id = ?", (post_id,))
            conn.commit()

    conn.close()
    logger.info(f"Hoan thanh xu ly OCR. Chay thanh cong {success_count}/{len(pending_posts)} posts.")


if __name__ == "__main__":
    process_ocr()
