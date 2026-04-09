# Operations Guide

## CLI examples

OpenAI:

```powershell
$env:OPENAI_API_KEY="your-key"
$env:OPENAI_MODEL="gpt-4.1-mini"
python latex_academic_rewriter_skill/scripts/latex_multi_agent_pipeline.py `
  --input main.tex `
  --output output.tex `
  --provider openai `
  --max-passes 3 `
  --artifacts-dir latex_academic_rewriter_skill/run_artifacts `
  --compile-check
```

Anthropic:

```powershell
$env:ANTHROPIC_API_KEY="your-key"
$env:ANTHROPIC_MODEL="claude-sonnet-4-20250514"
python latex_academic_rewriter_skill/scripts/latex_multi_agent_pipeline.py `
  --input main.tex `
  --output output.tex `
  --provider anthropic `
  --max-passes 2
```

Dry run:

```powershell
python latex_academic_rewriter_skill/scripts/latex_multi_agent_pipeline.py `
  --input latex_academic_rewriter_skill/examples/sample_input.tex `
  --output latex_academic_rewriter_skill/examples/sample_output_generated.tex `
  --provider mock
```

## Chunking strategy

- Split first by top-level `\section` or `\chapter`.
- For oversized sections, split by `\subsection` or `\subsubsection`.
- If a section is still too large, split by LaTeX-safe blocks separated by blank lines while keeping environments together.
- Pass the previous section summary and next section title into the Writer Agent so local chunk edits still keep global coherence.

## 80+ page strategy

- Run the Planner Agent only on the outline, not the full body.
- Increase `--chunk-token-budget` only moderately; prefer more chunks over larger prompts.
- Keep `--max-passes` at `2` for the first full run, then rerun targeted sections with `3` passes only if needed.
- Review `run_artifacts/plan.json` and `run_artifacts/section_reviews.json` before reprocessing.
- For very large theses, first trim non-paper sections and front matter before asking the model to global-finalize.

## Error handling

- If planner JSON parsing fails, the script falls back to heuristic section roles.
- If any rewrite-stage response is empty, the pipeline reuses the previous LaTeX chunk.
- If reviewer JSON parsing fails, the pipeline inserts a conservative mock review so the loop can continue.
- If `latexmk` is unavailable, compile checking is skipped cleanly.

## Quality tips

- Provide a strong source draft with usable labels and bibliography keys before rewriting.
- Use an IEEE-ready source preamble when possible; wrapper mode is best-effort, not magic.
- Keep custom macros in the original preamble so the wrapper can carry them forward.
- Run one model for structural rewriting and a second pass only when reviewer artifacts show major issues.
- Preserve raw experiment tables and equations verbatim unless there is a syntax problem.

## Integrations

### LMMs-Lab Writer

- Best integration is direct filesystem editing.
- Open the project folder in LMMs-Lab Writer and run the script from the built-in terminal.
- Because the editor watches project files, `output.tex` and artifacts appear immediately after generation.

### PaperDebugger

- The public repository describes a custom endpoint option and a closed-source XtraMCP orchestration layer.
- This skill therefore implements honest interoperability:
  - `paperdebugger_bundle.json` for structured review artifacts
  - `--paperdebugger-webhook` for POSTing the bundle to any compatible endpoint you control
- Treat this as integration support for PaperDebugger-style workflows, not a claim of native XtraMCP API parity.
