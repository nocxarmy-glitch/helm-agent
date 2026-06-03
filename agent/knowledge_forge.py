"""
HELM Knowledge Forge — Feature 6
Builds a living knowledge graph from session transcripts.
Solves Hermes' shallow learning problem.

Graph: ~/.helm/knowledge/graph.json
Each node represents a concept with:
  - confidence score (strengthened on success, weakened on failure)
  - related concept links
  - failure analysis
  - application history
"""

import json
import re
import datetime
from pathlib import Path
from typing import Optional

KNOWLEDGE_DIR  = Path.home() / ".helm" / "knowledge"
GRAPH_FILE     = KNOWLEDGE_DIR / "graph.json"
GAPS_FILE      = KNOWLEDGE_DIR / "knowledge_gaps.json"

# Minimum confidence to report as "known"
CONFIDENCE_THRESHOLD = 0.40


def _now() -> str:
    return datetime.datetime.utcnow().isoformat() + "Z"


def _today() -> str:
    return datetime.date.today().isoformat()


class KnowledgeForge:

    def __init__(self):
        KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
        self._graph: dict = self._load_graph()

    # ── Persistence ──────────────────────────────────────────────────

    def _load_graph(self) -> dict:
        if GRAPH_FILE.exists():
            try:
                with open(GRAPH_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _save_graph(self):
        with open(GRAPH_FILE, "w", encoding="utf-8") as f:
            json.dump(self._graph, f, indent=2)

    # ── Node management ──────────────────────────────────────────────

    def _get_or_create(self, concept: str) -> dict:
        key = concept.lower().strip()
        if key not in self._graph:
            self._graph[key] = {
                "concept":             concept,
                "type":                "technical_knowledge",
                "confidence":          0.50,
                "learned_from":        [],
                "related_to":          [],
                "applied_successfully": 0,
                "applied_failed":       0,
                "failure_analysis":    "",
                "last_used":           _today(),
            }
        return self._graph[key]

    def strengthen(self, concept: str, session_id: str, related: list[str] = None):
        node = self._get_or_create(concept)
        node["applied_successfully"] += 1
        node["confidence"] = min(1.0, node["confidence"] + 0.05)
        node["last_used"]  = _today()
        if session_id and session_id not in node["learned_from"]:
            node["learned_from"].append(session_id)
        if related:
            for r in related:
                r_key = r.lower().strip()
                if r_key not in node["related_to"] and r_key != concept.lower().strip():
                    node["related_to"].append(r_key)
        self._save_graph()

    def weaken(self, concept: str, session_id: str, failure_reason: str = ""):
        node = self._get_or_create(concept)
        node["applied_failed"] += 1
        node["confidence"] = max(0.0, node["confidence"] - 0.08)
        node["last_used"]  = _today()
        if failure_reason:
            existing = node.get("failure_analysis", "")
            node["failure_analysis"] = (
                (existing + " | " + failure_reason if existing else failure_reason)[:500]
            )
        self._save_graph()

    # ── Forge (post-session extraction) ──────────────────────────────

    def forge(self, transcript: str, session_id: str,
              success_tasks: list = None, failed_tasks: list = None):
        """
        Extract concepts from transcript and update the knowledge graph.
        Called after extract_facts() in MemoryManager.
        """
        concepts = self._extract_concepts_with_llm(transcript, session_id)
        if not concepts:
            return

        for item in concepts:
            concept = item.get("concept", "")
            related = item.get("related_to", [])
            outcome = item.get("outcome", "success")  # success | failure
            reason  = item.get("failure_reason", "")

            if not concept:
                continue

            if outcome == "success":
                self.strengthen(concept, session_id, related)
            else:
                self.weaken(concept, session_id, reason)

        self._identify_gaps()
        print(f"[KnowledgeForge] Graph updated: {len(self._graph)} concepts total.")

    def _extract_concepts_with_llm(self, transcript: str, session_id: str) -> list:
        try:
            import helm
            prompt = (
                "Analyze this AI agent session transcript. "
                "Extract technical concepts the agent applied.\n"
                "For each, return outcome (success/failure) and related concepts.\n"
                "Return JSON array: [\n"
                "  {\"concept\": \"nginx reverse proxy\", "
                "\"related_to\": [\"SSL\", \"load balancing\"], "
                "\"outcome\": \"success\", \"failure_reason\": \"\"}\n"
                "]\n\n"
                f"TRANSCRIPT (last 3000 chars):\n{transcript[-3000:]}"
            )
            result = helm.call_openrouter(
                [{"role": "system", "content": "Extract concepts as JSON array. No other text."},
                 {"role": "user",   "content": prompt}],
                0.1, 512
            )
            if "error" in result:
                return []
            text = result.get("text", "[]").strip()
            text = re.sub(r"^```(?:json)?", "", text)
            text = re.sub(r"```$", "", text).strip()
            return json.loads(text)
        except Exception:
            return []

    def _identify_gaps(self):
        """Flag concepts with low confidence and high usage count."""
        gaps = []
        for key, node in self._graph.items():
            total_uses = node["applied_successfully"] + node["applied_failed"]
            if total_uses >= 3 and node["confidence"] < 0.50:
                gaps.append({
                    "concept":    node["concept"],
                    "confidence": node["confidence"],
                    "uses":       total_uses,
                    "suggestion": f"Load skill related to '{node['concept']}' next session",
                })
        gaps.sort(key=lambda g: g["confidence"])
        with open(GAPS_FILE, "w", encoding="utf-8") as f:
            json.dump(gaps[:20], f, indent=2)

    # ── Query API ─────────────────────────────────────────────────────

    def query(self, topic: str) -> str:
        """Return a natural-language summary for a topic from the knowledge graph."""
        topic_lower = topic.lower().strip()
        matches = [
            (key, node)
            for key, node in self._graph.items()
            if topic_lower in key or key in topic_lower
        ]
        if not matches:
            return f"I don't have documented knowledge about '{topic}' yet."

        lines = [f"Knowledge summary for '{topic}':\n"]
        for key, node in sorted(matches, key=lambda x: -x[1]["confidence"])[:5]:
            conf_pct = int(node["confidence"] * 100)
            success  = node["applied_successfully"]
            failed   = node["applied_failed"]
            lines.append(
                f"• {node['concept']}: confidence {conf_pct}% "
                f"(used {success}× successfully, {failed}× failed)"
            )
            if node.get("failure_analysis"):
                lines.append(f"  ⚠ Failure note: {node['failure_analysis'][:120]}")
            if node.get("related_to"):
                lines.append(f"  → Related: {', '.join(node['related_to'][:4])}")
        return "\n".join(lines)

    def get_gaps(self) -> list:
        if GAPS_FILE.exists():
            try:
                with open(GAPS_FILE) as f:
                    return json.load(f)
            except Exception:
                pass
        return []

    def top_concepts(self, n: int = 10) -> list:
        return sorted(
            self._graph.values(),
            key=lambda n: -n["confidence"]
        )[:n]

    def graph_size(self) -> int:
        return len(self._graph)


# Singleton
knowledge_forge = KnowledgeForge()
