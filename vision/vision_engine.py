import os
from vision.image_reader import get_base64_image
from vision.vision_models import call_vision_model

from vision.ocr_engine import get_prompt as ocr_prompt
from vision.translator import get_prompt as translator_prompt
from vision.screenshot_analyzer import get_prompt as screenshot_prompt
from vision.document_analyzer import get_prompt as document_prompt
from vision.code_image_analyzer import get_prompt as code_prompt
from vision.chart_analyzer import get_prompt as chart_prompt

class VisionEngine:
    def __init__(self):
        pass
        
    def analyze_image(self, image_path: str, context_hint: str = None) -> str:
        """
        Reads an image from disk, encodes it, and sends it to the vision model
        with a comprehensive prompt to extract structured intelligence.
        """
        try:
            b64_image = get_base64_image(image_path)
        except Exception as e:
            return f"ERROR: Could not read image: {e}"
            
        master_prompt = f"""
You are the HELM Vision Intelligence Engine.

CRITICAL SAFETY RULES:
- DO NOT identify unknown people.
- DO NOT perform facial recognition.
- DO NOT attempt to find social accounts from photos.
- DO NOT reveal private identities.
- DO NOT track individuals.
If the image contains people, analyze the scene generally without identifying individuals.

You must analyze the image and figure out what it is. It will be one of the following types:
1. OCR / Multi-lingual Text
2. Translation needed
3. System / UI Screenshot (Website, Mobile, Terminal, Error)
4. Document / Form / Note
5. Code Screenshot
6. Chart / Graph

INSTRUCTIONS FOR EACH TYPE:
{ocr_prompt()}
{translator_prompt()}
{screenshot_prompt()}
{document_prompt()}
{code_prompt()}
{chart_prompt()}

Decide which type best fits the image and provide EXACTLY ONE response matching the required ## IMAGE SUMMARY format for that type. 
Do not provide multiple summaries.
"""

        # Append optional context hint from user/agent if available
        if context_hint:
            master_prompt += f"\n\nADDITIONAL CONTEXT FROM USER: {context_hint}\n"

        return call_vision_model(master_prompt, b64_image)

vision_engine = VisionEngine()
