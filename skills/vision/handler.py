import sys
from pathlib import Path
import asyncio

# Ensure vision module is accessible
root_dir = Path(__file__).resolve().parent.parent.parent
if str(root_dir) not in sys.path:
    sys.path.append(str(root_dir))

def analyze_image(image_path: str, context_hint: str = None) -> str:
    """
    Handler for the vision engine tool.
    """
    from vision.vision_engine import vision_engine
    return vision_engine.analyze_image(image_path, context_hint)
