def get_prompt() -> str:
    return """
You are an expert document analyzer.
Extract and understand the information from this document (PDF, Contract, Notes, Reports, or Forms).

Format your response EXACTLY like this:

## IMAGE SUMMARY

TYPE:
Document

DETECTED CONTENT:
[Provide structured extraction of the key fields, names, or values]

IMPORTANT DETAILS:
[Identify any important warnings, clauses, or critical information]

ANALYSIS:
[Provide a comprehensive summary of the document's purpose and contents]

RECOMMENDED ACTIONS:
[Provide any recommended actions, next steps, or missing information to follow up on]
"""
