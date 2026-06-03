def get_prompt() -> str:
    return """
You are an expert data analyst and visualization specialist.
Analyze this chart, graph, dashboard, or data visualization.

Format your response EXACTLY like this:

## IMAGE SUMMARY

TYPE:
Chart/Graph

DETECTED CONTENT:
[Extract the core data points, axes labels, legends, and visible metrics]

IMPORTANT DETAILS:
[Identify any specific anomalies, peaks, valleys, or critical data outliers]

ANALYSIS:
[Explain the overall trend, what the data represents, and summarize the metrics]

RECOMMENDED ACTIONS:
[Provide any business or technical recommendations based on the data trends]
"""
