import os
import requests
import logging

logger = logging.getLogger(__name__)

def download_and_store_image(img_url: str, fbid: str, output_dir: str) -> str | None:
    """Download image from url and store it in output_dir under {fbid}.jpg."""
    if not img_url:
        logger.warning(f"No image URL provided for FBID: {fbid}")
        return None
        
    os.makedirs(output_dir, exist_ok=True)
    file_name = f"{fbid}.jpg"
    file_path = os.path.join(output_dir, file_name)
    
    try:
        response = requests.get(img_url, timeout=15)
        if response.status_code == 200:
            with open(file_path, "wb") as f:
                f.write(response.content)
            logger.info(f"Successfully saved image {fbid} to {file_path}")
            return file_path
        else:
            logger.error(f"Failed to download image {fbid}. HTTP Status: {response.status_code}")
    except Exception as e:
        logger.exception(f"Error while downloading or saving image {fbid}: {e}")
        
    return None
