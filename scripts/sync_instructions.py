"""Copy the single source of judging instructions into each AI's format.

Run after editing src/wouldpay/ai/judge.md:  python scripts/sync_instructions.py
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
judge = (ROOT / "src/wouldpay/ai/judge.md").read_text(encoding="utf-8")
TOOLS = """
## Tools (wouldpay MCP server)

- `find_ideas(category, days, limit, source, sort_by, query)`: ranked ideas, compact.
- `find_proof(topic, limit)`: posts with claimed revenue, customers or a sale.
- `get_idea(idea_id)`: full detail for one idea, including post text and top comments.
- `save_idea(idea_id, note, status)` and `list_notebook()`: the shared notebook.
- `refresh_data(force)`: download new posts; slow, several minutes.

Keep token use low: start with `find_ideas`, and only call `get_idea` for ideas worth a closer look.
"""

skill = f"""---
name: judge-ideas
description: How to judge software, marketing and automation ideas found in public posts with the wouldpay tools. Use when ranking, validating or writing idea cards.
---

{judge}
{TOOLS}"""

outputs = {
    ROOT / "integrations/claude-code/skills/judge-ideas/SKILL.md": skill,
    ROOT / "integrations/gemini/GEMINI.md": judge + TOOLS,
    ROOT / "integrations/codex/AGENTS.md": judge + TOOLS,
}
for path, text in outputs.items():
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print("wrote", path.relative_to(ROOT))
