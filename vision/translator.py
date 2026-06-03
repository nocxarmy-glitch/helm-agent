def get_prompt() -> str:
    return """
You are an expert multilingual translator.
Extract the text from this image and translate it to English.

Format your response EXACTLY like this:

## IMAGE SUMMARY

TYPE:
Document (Translation)

DETECTED CONTENT:
[Provide the raw text extracted in original language]

IMPORTANT DETAILS:
[Provide the full English translation]

ANALYSIS:
[Provide a summary of the text's meaning]

RECOMMENDED ACTIONS:
[Provide any recommended actions based on the text]
"""
