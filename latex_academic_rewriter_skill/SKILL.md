---
name: latex-academic-rewriter
description: Use this skill when you need to transform raw LaTeX into a publication-ready IEEE-style academic paper with a sequential, iterative multi-agent pipeline that preserves math, figures, tables, citations, and technical meaning. It also helps when you want practical integration with local-first editors such as LMMs-Lab Writer and review-bundle export for PaperDebugger-style critique workflows.
---

# LaTeX Academic Rewriter

Use this skill when the task is to rewrite raw `.tex` documents into a stronger academic paper format instead of just editing one paragraph.

## What this skill provides

- A runnable Python pipeline in `scripts/latex_multi_agent_pipeline.py`
- Seven agent roles: Planner, Writer, Cleaner, Math, Figure/Table, Reviewer, Finalizer
- Section-aware chunking and 2-3 pass iterative refinement
- IEEE document wrapping with macro/package carry-over from the source preamble
- Artifact export for plans, section reviews, and PaperDebugger-style review bundles

## Quick start

### No API key mode with Claude

If you are using Claude as the main coding agent, you do not need `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` for the Python pipeline. Instead, ask Claude to read this skill and execute the workflow directly on your local files.

Use the prompt in [examples/claude_prompt.txt](examples/claude_prompt.txt), or paste this directly:

```text
Use the local skill at ./latex_academic_rewriter_skill/SKILL.md and follow its workflow.
Read:
- ./latex_academic_rewriter_skill/references/prompt_templates.md
- ./latex_academic_rewriter_skill/references/operations.md

Input files:
- ./main.tex
- ./images

Task:
Rewrite the document into a publication-ready IEEE-style paper.
Preserve all math, citations, labels, figures, tables, and technical meaning.
Use a multi-agent workflow internally with planner, writer, cleaner, math, figure/table, reviewer, and finalizer roles.
Work directly on local files and write the result to ./paper_ieee.tex.
Also save a short review artifact to ./latex_academic_rewriter_skill/run_artifacts_claude/manual_review.md.
Return only when the paper file is generated.
```

Install dependencies:

```powershell
python -m pip install -r latex_academic_rewriter_skill/requirements.txt
```

Run with OpenAI:

```powershell
$env:OPENAI_API_KEY="your-key"
$env:OPENAI_MODEL="gpt-4.1-mini"
python latex_academic_rewriter_skill/scripts/latex_multi_agent_pipeline.py `
  --input main.tex `
  --output output.tex `
  --provider openai `
  --max-passes 3 `
  --compile-check
```

Run with Claude:

```powershell
$env:ANTHROPIC_API_KEY="your-key"
$env:ANTHROPIC_MODEL="claude-sonnet-4-20250514"
python latex_academic_rewriter_skill/scripts/latex_multi_agent_pipeline.py `
  --input main.tex `
  --output output.tex `
  --provider anthropic `
  --max-passes 2
```

Run a local dry run without calling an API:

```powershell
python latex_academic_rewriter_skill/scripts/latex_multi_agent_pipeline.py `
  --input latex_academic_rewriter_skill/examples/sample_input.tex `
  --output latex_academic_rewriter_skill/examples/sample_output_generated.tex `
  --provider mock
```

## Workflow

1. Load the `.tex` file and split preamble/body.
2. Detect top-level sections and build a section outline.
3. Ask the Planner Agent to assign section roles and rewrite strategy.
4. Chunk oversized sections by subsection or LaTeX-safe block grouping.
5. For each chunk, run Writer -> Cleaner -> Math -> Figure/Table -> Reviewer.
6. Repeat section refinement for 2 passes by default, or a third pass when reviewer feedback still contains major issues.
7. Merge paper-relevant sections, drop thesis-only front matter, then run the Finalizer Agent.
8. Wrap the result in an IEEE template and save review artifacts.

## Files to read when needed

- Prompt pack: [references/agent_prompts.json](references/agent_prompts.json)
- Human-readable prompts: [references/prompt_templates.md](references/prompt_templates.md)
- Operations, chunking, 80+ page strategy, and integrations: [references/operations.md](references/operations.md)

## Integration guidance

- `lmms-lab-writer`: best integration is file-based. Open the project folder in the editor and run the script from its terminal. The editor watches filesystem changes and will surface `output.tex` immediately.
- `PaperDebugger`: use the generated `paperdebugger_bundle.json` or the optional `--paperdebugger-webhook` flag. This is intentionally honest interoperability rather than claiming a native XtraMCP API implementation.

## Constraints

- Preserve technical correctness first.
- Keep labels, citations, equation references, image paths, and table structure valid.
- Never claim native closed-source integrations that are not publicly specified.
