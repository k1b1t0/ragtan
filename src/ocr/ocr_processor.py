import os
import re
import sqlite3
import logging
import easyocr
import torch

# Configuration
DB_PATH = "data/tan_quotes.db"
IMAGE_DIR = "data/raw_images"

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def clean_vietnamese_ocr_noise(text: str) -> str:
    """Normalize common OCR spelling mistakes or raw character bugs."""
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
    Clean the comment/quote from raw OCR or Alt text.
    Strips Anh Ngoc's prefixes, target usernames, and Facebook theater action/time suffixes.
    """
    if not text:
        return ""

    # Normalize spelling noise
    text = clean_vietnamese_ocr_noise(text)

    # 1. Strip common Facebook alt/header prefixes at the start
    text = re.sub(r"^(Tác\s*giả|Author|T\s*Tắc\s*giả|Tácgiả\s*Tác|Phù\s*hợp\s*nhất)\s*", "", text, flags=re.IGNORECASE)

    # 2. Slice string to start AFTER Truong Anh Ngoc's name variants (if present)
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

    # 3. Strip Facebook comments action and timestamp suffixes from right to left
    # Strip reaction count and actions (Like, Reply, Thích, Phản hồi, Trả lời, etc.)
    text = re.sub(r"\s+\d+\s*(đã\s+)?(thích|phản\s*hồi|trả\s*lời|like|reply|buồn|haha|tim|love).*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+(thích|phản\s*hồi|trả\s*lời|like|reply|buồn|haha|tim|love)\s+\d+.*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+(thích|phản\s*hồi|trả\s*lời|like|reply|buồn|haha|tim|love)\s*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+\d+\s+(ngày|giờ|phút|tuần|năm|m|h|d|w|s)\s*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+(vừa\s+xong|vài\s+giây|vừa\s+thì)\s*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+\d+\s*(ngày|giờ|phút|tuần|năm|m|h|d|w|s)\s+(thích|phản\s*hồi|trả\s*lời|like|reply).*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+(thích|phản\s*hồi|trả\s*lời|like|reply)\s+\d+\s*(ngày|giờ|phút|tuần|năm|m|h|d|w|s).*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+\d+[dmhws]\b", "", text, flags=re.IGNORECASE)
    
    # Strip standalone trailing action words (only English UI keywords to avoid false positives in Vietnamese)
    text = re.sub(r"\s+\b(id|like|reply)\b.*$", "", text, flags=re.IGNORECASE)
    
    # Strip reply/nested counts suffixes
    text = re.sub(r"\s*Xem\s+(\d+|thêm)\s*(câu\s+)?(trả\s+lời|phản\s+hồi).*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*(câu\s+trả\s+lời|phản\s+hồi)\s*$", "", text, flags=re.IGNORECASE)

    # 4. Strip the target username (replied to) at the start of the quote
    # Heuristic: Count consecutive capitalized words at the start.
    words = text.split()
    if not words:
        return ""

    consec_cap = 0
    for w in words:
        # Strip non-alphanumeric chars for capitalization check
        clean_w = re.sub(r"[^\w\s]", "", w)
        if clean_w and clean_w[0].isupper():
            consec_cap += 1
        else:
            break

    # Determine name length to strip
    if consec_cap <= 1:
        name_len = 0
    elif consec_cap in (2, 3):
        name_len = 2
    else:
        name_len = 3

    quote = " ".join(words[name_len:])
    
    # Clean any leftover punctuation or spaces
    quote = quote.strip()
    return quote


def process_ocr():
    """Main function to run OCR on pending posts in the database."""
    logger.info("Initializing EasyOCR reader (Vietnamese & English)...")
    use_gpu = torch.cuda.is_available()
    logger.info(f"Using GPU for OCR: {use_gpu}")
    reader = easyocr.Reader(["vi", "en"], gpu=use_gpu)

    if not os.path.exists(DB_PATH):
        logger.error(f"Database not found at {DB_PATH}. Run the crawler first.")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Find posts that haven't been processed yet (where status is null or not 'processed')
    cursor.execute("""
        SELECT id, fbid, image_path, clean_alt 
        FROM posts 
        WHERE status IS NULL OR status != 'processed'
    """)
    pending_posts = cursor.fetchall()
    
    if not pending_posts:
        logger.info("No pending posts to run OCR on.")
        conn.close()
        return

    logger.info(f"Found {len(pending_posts)} posts to process.")
    
    success_count = 0
    for post_id, fbid, img_path, clean_alt in pending_posts:
        logger.info(f"Processing post ID: {post_id}, FBID: {fbid}...")
        
        # Self-healing: if image_path is NULL or empty but file exists in default raw folder
        if not img_path or not os.path.exists(img_path):
            expected_path = os.path.join(IMAGE_DIR, f"{fbid}.jpg")
            if os.path.exists(expected_path):
                img_path = expected_path
                cursor.execute("UPDATE posts SET image_path = ? WHERE id = ?", (img_path, post_id))
                conn.commit()
                logger.info(f"Updated missing image_path to {img_path}")
            else:
                logger.warning(f"Image not found for post {fbid} at {img_path or expected_path}. Skipping.")
                cursor.execute("UPDATE posts SET status = 'missing_image' WHERE id = ?", (post_id,))
                conn.commit()
                continue

        try:
            # Perform OCR on the image
            ocr_results = reader.readtext(img_path, detail=0)
            raw_ocr = " ".join(ocr_results)
            logger.info(f"Raw OCR text: {raw_ocr}")
            
            # Clean and extract quote from OCR text
            clean_ocr = clean_quote_from_raw_text(raw_ocr)
            
            # Fallback to cleaning the Facebook alt text if OCR returned nothing or was very short
            if not clean_ocr and clean_alt:
                logger.info("Local OCR returned empty text. Falling back to Facebook alt text.")
                clean_ocr = clean_quote_from_raw_text(clean_alt)
                
            logger.info(f"Extracted quote: {clean_ocr}")
            
            # Update database
            cursor.execute("""
                UPDATE posts 
                SET raw_ocr = ?, clean_ocr = ?, status = 'processed' 
                WHERE id = ?
            """, (raw_ocr, clean_ocr, post_id))
            conn.commit()
            success_count += 1
            
        except Exception as e:
            logger.exception(f"Error processing OCR for post {fbid}: {e}")
            cursor.execute("UPDATE posts SET status = 'failed' WHERE id = ?", (post_id,))
            conn.commit()

    conn.close()
    logger.info(f"OCR processing completed. Successfully processed {success_count}/{len(pending_posts)} posts.")


if __name__ == "__main__":
    process_ocr()
