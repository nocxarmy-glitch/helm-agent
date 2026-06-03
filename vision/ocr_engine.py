def get_prompt() -> str:
    return """
You are an expert multilingual OCR engine. 
Extract all text from this image exactly as it appears. 
Support English, Hindi, Bengali, Chinese, Japanese, Korean, Arabic, and mixed-language content.

Then, format your response EXACTLY like this:

## IMAGE SUMMARY

TYPE:
Document (OCR text)

DETECTED CONTENT:
[Provide the raw text extracted]

IMPORTANT DETAILS:
[Provide cleaned text, fixing line breaks but keeping the meaning]

ANALYSIS:
[Provide a summary of the extracted text]

RECOMMENDED ACTIONS:
[Provide any recommended actions based on the text]
"""
