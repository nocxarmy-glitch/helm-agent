import base64
import io
import os
from PIL import Image

# Max size to prevent massive payload issues
MAX_DIMENSION = 2000

def get_base64_image(image_path: str) -> str:
    """
    Reads an image from disk, converts to RGB, resizes if too large, 
    and returns a base64 encoded JPEG string.
    """
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image not found: {image_path}")
        
    try:
        with Image.open(image_path) as img:
            # Convert to RGB (in case of RGBA or palette)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
            
            width, height = img.size
            if width > MAX_DIMENSION or height > MAX_DIMENSION:
                # Resize while maintaining aspect ratio
                ratio = min(MAX_DIMENSION / width, MAX_DIMENSION / height)
                new_size = (int(width * ratio), int(height * ratio))
                img = img.resize(new_size, Image.Resampling.LANCZOS)
                
            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=85)
            img_bytes = buffer.getvalue()
            
        return base64.b64encode(img_bytes).decode('utf-8')
    except Exception as e:
        raise RuntimeError(f"Failed to process image: {e}")
