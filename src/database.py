import os
import sqlite3
import logging

logger = logging.getLogger(__name__)

def get_connection(db_path: str) -> sqlite3.Connection:
    """Get a connection to the SQLite database."""
    return sqlite3.connect(db_path)

def init_db(db_path: str) -> sqlite3.Connection:
    """Initialize the database and ensure the posts table exists."""
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fbid TEXT UNIQUE,
            image_path TEXT,
            raw_alt TEXT,
            clean_alt TEXT,
            raw_ocr TEXT,
            clean_ocr TEXT,
            status TEXT
        )
    """)
    conn.commit()
    return conn

def insert_post(conn: sqlite3.Connection, fbid: str, image_path: str | None, raw_alt: str | None, clean_alt: str | None) -> bool:
    """Insert a new post into the database. Returns True if inserted, False otherwise."""
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT OR IGNORE INTO posts (fbid, image_path, raw_alt, clean_alt)
            VALUES (?, ?, ?, ?)
            """,
            (fbid, image_path, raw_alt, clean_alt)
        )
        conn.commit()
        return cursor.rowcount > 0
    except sqlite3.Error as e:
        logger.error(f"Failed to insert post {fbid}: {e}")
        return False

def update_post_ocr(conn: sqlite3.Connection, fbid: str, raw_ocr: str, clean_ocr: str, status: str = "processed") -> bool:
    """Update the OCR fields of an existing post."""
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            UPDATE posts
            SET raw_ocr = ?, clean_ocr = ?, status = ?
            WHERE fbid = ?
            """,
            (raw_ocr, clean_ocr, status, fbid)
        )
        conn.commit()
        return cursor.rowcount > 0
    except sqlite3.Error as e:
        logger.error(f"Failed to update OCR for post {fbid}: {e}")
        return False

def update_missing_image_paths(db_path: str, image_dir: str):
    """Utility function to update NULL image_path entries if the image file exists in image_dir."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT fbid FROM posts WHERE image_path IS NULL")
    rows = cursor.fetchall()
    if not rows:
        logger.info("No posts with missing image paths found.")
        conn.close()
        return

    updated_count = 0
    for (fbid,) in rows:
        expected_filename = f"{fbid}.jpg"
        expected_path = os.path.join(image_dir, expected_filename)
        if os.path.exists(expected_path):
            cursor.execute(
                "UPDATE posts SET image_path = ? WHERE fbid = ?",
                (expected_path, fbid)
            )
            updated_count += 1

    conn.commit()
    conn.close()
    logger.info(f"Updated {updated_count} missing image paths in the database.")
