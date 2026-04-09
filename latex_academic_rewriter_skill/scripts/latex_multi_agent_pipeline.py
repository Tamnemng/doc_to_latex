#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import textwrap
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable


LOGGER = logging.getLogger("latex_academic_rewriter")

HIGH_PRIORITY_SEVERITIES = {"blocker", "major"}
NON_PAPER_SECTION_TYPES = {
    "declaration",
    "toc",
    "list_of_figures",
    "list_of_tables",
    "abbreviations",
}

ROLE_KEYWORDS = {
    "abstract": ["abstract", "tom tat", "summary"],
    "keywords": ["keywords", "tu khoa"],
    "introduction": ["introduction", "mo dau", "motivation", "problem statement"],
    "related_work": ["related work", "background", "literature review", "tong quan"],
    "method": ["method", "approach", "framework", "proposed", "phuong phap", "kien truc"],
    "experiments": ["experiment", "evaluation", "results", "thuc nghiem", "danh gia"],
    "conclusion": ["conclusion", "future work", "ket luan", "huong phat trien"],
    "acknowledgment": ["acknowledgment", "acknowledgement", "loi cam on"],
    "declaration": ["loi cam doan", "declaration"],
    "toc": ["muc luc", "table of contents"],
    "list_of_figures": ["danh muc hinh", "list of figures"],
    "list_of_tables": ["danh muc bang", "list of tables"],
    "abbreviations": ["tu viet tat", "abbreviation"],
    "appendix": ["appendix", "phu luc"],
    "references": ["references", "tai lieu tham khao", "bibliography"],
}


@dataclass
class Section:
    index: int
    title: str
    command: str
    level: int
    start: int
    end: int
    text: str
    section_type: str
    label: str | None = None


@dataclass
class SectionPlan:
    section_index: int
    title: str
    normalized_role: str
    rewrite_priority: str
    strategy: str
    preserve: list[str] = field(default_factory=list)
    emphasis: list[str] = field(default_factory=list)
    drop_from_ieee_body: bool = False


@dataclass
class Chunk:
    section_index: int
    order: int
    total: int
    title: str
    text: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Rewrite raw LaTeX into an IEEE-style academic paper using a multi-agent pipeline."
    )
    parser.add_argument("--input", required=True, help="Input .tex file.")
    parser.add_argument("--output", required=True, help="Output .tex file.")
    parser.add_argument(
        "--provider",
        default="mock",
        choices=["openai", "anthropic", "mock"],
        help="LLM provider.",
    )
    parser.add_argument(
        "--model",
        default="",
        help="Model name. If omitted, use OPENAI_MODEL or ANTHROPIC_MODEL.",
    )
    parser.add_argument(
        "--max-passes",
        type=int,
        default=2,
        choices=[1, 2, 3],
        help="Number of iterative section refinement passes.",
    )
    parser.add_argument(
        "--chunk-token-budget",
        type=int,
        default=2400,
        help="Target chunk size in estimated tokens for section splitting.",
    )
    parser.add_argument(
        "--finalizer-token-budget",
        type=int,
        default=8000,
        help="Approximate size threshold for one-shot finalization.",
    )
    parser.add_argument(
        "--artifacts-dir",
        default="latex_academic_rewriter_skill/run_artifacts",
        help="Directory for plans, reviews, and intermediate artifacts.",
    )
    parser.add_argument(
        "--paperdebugger-webhook",
        default="",
        help="Optional webhook URL to receive a review bundle.",
    )
    parser.add_argument(
        "--compile-check",
        action="store_true",
        help="Run latexmk after generation if available.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level.",
    )
    return parser.parse_args()


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(levelname)s %(message)s",
    )


def script_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_prompt_bundle() -> dict[str, Any]:
    prompt_path = script_root() / "references" / "agent_prompts.json"
    with prompt_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def strip_code_fences(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    return stripped.strip()


def first_json_object(text: str) -> dict[str, Any] | None:
    start = text.find("{")
    while start != -1:
        depth = 0
        in_string = False
        escaped = False
        for index in range(start, len(text)):
            char = text[index]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
                continue
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    candidate = text[start : index + 1]
                    try:
                        return json.loads(candidate)
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)
    return None


def compact_text(text: str, limit: int = 240) -> str:
    flattened = re.sub(r"\s+", " ", text).strip()
    if len(flattened) <= limit:
        return flattened
    return flattened[: limit - 3].rstrip() + "..."


def strip_accents_basic(text: str) -> str:
    mapping = str.maketrans(
        {
            "á": "a",
            "à": "a",
            "ả": "a",
            "ã": "a",
            "ạ": "a",
            "ă": "a",
            "ắ": "a",
            "ằ": "a",
            "ẳ": "a",
            "ẵ": "a",
            "ặ": "a",
            "â": "a",
            "ấ": "a",
            "ầ": "a",
            "ẩ": "a",
            "ẫ": "a",
            "ậ": "a",
            "đ": "d",
            "é": "e",
            "è": "e",
            "ẻ": "e",
            "ẽ": "e",
            "ẹ": "e",
            "ê": "e",
            "ế": "e",
            "ề": "e",
            "ể": "e",
            "ễ": "e",
            "ệ": "e",
            "í": "i",
            "ì": "i",
            "ỉ": "i",
            "ĩ": "i",
            "ị": "i",
            "ó": "o",
            "ò": "o",
            "ỏ": "o",
            "õ": "o",
            "ọ": "o",
            "ô": "o",
            "ố": "o",
            "ồ": "o",
            "ổ": "o",
            "ỗ": "o",
            "ộ": "o",
            "ơ": "o",
            "ớ": "o",
            "ờ": "o",
            "ở": "o",
            "ỡ": "o",
            "ợ": "o",
            "ú": "u",
            "ù": "u",
            "ủ": "u",
            "ũ": "u",
            "ụ": "u",
            "ư": "u",
            "ứ": "u",
            "ừ": "u",
            "ử": "u",
            "ữ": "u",
            "ự": "u",
            "ý": "y",
            "ỳ": "y",
            "ỷ": "y",
            "ỹ": "y",
            "ỵ": "y"
        }
    )
    return text.lower().translate(mapping)


def normalize_for_matching(text: str) -> str:
    lowered = strip_accents_basic(text)
    lowered = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?(?:\{[^{}]*\})?", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def classify_section(title: str) -> str:
    normalized = normalize_for_matching(title)
    for role, keywords in ROLE_KEYWORDS.items():
        if any(keyword in normalized for keyword in keywords):
            return role
    return "body"


def read_text(path: Path) -> str:
    for encoding in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def split_document(tex: str) -> tuple[str, str, str]:
    begin_match = re.search(r"\\begin\{document\}", tex)
    end_match = re.search(r"\\end\{document\}", tex)
    if not begin_match or not end_match or end_match.start() <= begin_match.end():
        return "", tex, ""
    preamble = tex[: begin_match.end()]
    body = tex[begin_match.end() : end_match.start()]
    postamble = tex[end_match.start() :]
    return preamble, body, postamble


def position_is_commented(text: str, position: int) -> bool:
    line_start = text.rfind("\n", 0, position) + 1
    snippet = text[line_start:position]
    escaped = False
    for char in snippet:
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == "%":
            return True
    return False


def extract_brace_content(text: str, brace_start: int) -> tuple[str, int]:
    if brace_start >= len(text) or text[brace_start] != "{":
        raise ValueError("brace_start does not point to an opening brace")
    depth = 0
    escaped = False
    content_start = brace_start + 1
    for index in range(brace_start, len(text)):
        char = text[index]
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[content_start:index], index + 1
    raise ValueError("unbalanced braces")


def find_section_commands(body: str, commands: Iterable[str]) -> list[tuple[int, str, str]]:
    command_pattern = "|".join(sorted(commands, key=len, reverse=True))
    pattern = re.compile(rf"\\(?P<name>{command_pattern})\*?(?:\s*\[[^\]]*\])?\s*\{{", re.MULTILINE)
    matches: list[tuple[int, str, str]] = []
    for match in pattern.finditer(body):
        if position_is_commented(body, match.start()):
            continue
        name = match.group("name")
        brace_index = body.find("{", match.start())
        try:
            title, _ = extract_brace_content(body, brace_index)
        except ValueError:
            title = name.title()
        matches.append((match.start(), name, title))
    return matches


def detect_label(section_text: str) -> str | None:
    match = re.search(r"\\label\{([^}]+)\}", section_text)
    return match.group(1) if match else None


def parse_sections(body: str) -> list[Section]:
    matches = find_section_commands(body, {"chapter", "section"})
    if not matches:
        return [
            Section(
                index=0,
                title="Body",
                command="body",
                level=1,
                start=0,
                end=len(body),
                text=body,
                section_type="body",
            )
        ]

    sections: list[Section] = []
    if matches[0][0] > 0 and body[: matches[0][0]].strip():
        front_text = body[: matches[0][0]]
        sections.append(
            Section(
                index=0,
                title="Front Matter",
                command="frontmatter",
                level=1,
                start=0,
                end=matches[0][0],
                text=front_text,
                section_type="front_matter",
            )
        )

    base_index = len(sections)
    for idx, (start, command, title) in enumerate(matches):
        end = matches[idx + 1][0] if idx + 1 < len(matches) else len(body)
        section_text = body[start:end]
        sections.append(
            Section(
                index=base_index + idx,
                title=compact_text(title, 160),
                command=command,
                level=1,
                start=start,
                end=end,
                text=section_text,
                section_type=classify_section(title),
                label=detect_label(section_text),
            )
        )
    return sections


def remove_latex_commands(text: str) -> str:
    without_comments = re.sub(r"(?<!\\)%.*", "", text)
    without_commands = re.sub(r"\\[a-zA-Z@]+(\*?)", " ", without_comments)
    without_braces = without_commands.replace("{", " ").replace("}", " ")
    return re.sub(r"\s+", " ", without_braces).strip()


def make_outline(sections: list[Section]) -> list[dict[str, Any]]:
    outline: list[dict[str, Any]] = []
    for section in sections:
        outline.append(
            {
                "section_index": section.index,
                "title": section.title,
                "command": section.command,
                "heuristic_role": section.section_type,
                "token_estimate": estimate_tokens(section.text),
                "label": section.label,
                "preview": compact_text(remove_latex_commands(section.text), 220),
            }
        )
    return outline


def latex_blocks(text: str) -> list[str]:
    lines = text.splitlines(keepends=True)
    blocks: list[str] = []
    current: list[str] = []
    env_depth = 0

    for line in lines:
        begin_count = len(re.findall(r"\\begin\{[^}]+\}", line))
        end_count = len(re.findall(r"\\end\{[^}]+\}", line))
        current.append(line)
        env_depth += begin_count - end_count
        if env_depth <= 0 and not line.strip():
            blocks.append("".join(current))
            current = []
            env_depth = 0

    if current:
        blocks.append("".join(current))
    return [block for block in blocks if block]


def chunk_by_blocks(text: str, target_tokens: int) -> list[str]:
    blocks = latex_blocks(text)
    if not blocks:
        return [text]
    chunks: list[str] = []
    current = ""
    for block in blocks:
        candidate = current + block
        if current and estimate_tokens(candidate) > target_tokens:
            chunks.append(current)
            current = block
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


def chunk_section(section: Section, target_tokens: int) -> list[Chunk]:
    if estimate_tokens(section.text) <= target_tokens:
        return [Chunk(section_index=section.index, order=1, total=1, title=section.title, text=section.text)]

    subsection_matches = find_section_commands(section.text, {"subsection", "subsubsection"})
    if not subsection_matches:
        raw_chunks = chunk_by_blocks(section.text, target_tokens)
        return [
            Chunk(section_index=section.index, order=index + 1, total=len(raw_chunks), title=section.title, text=chunk)
            for index, chunk in enumerate(raw_chunks)
        ]

    segments: list[str] = []
    lead_end = subsection_matches[0][0]
    lead = section.text[:lead_end]
    if lead.strip():
        segments.append(lead)
    for idx, (start, _, _) in enumerate(subsection_matches):
        end = subsection_matches[idx + 1][0] if idx + 1 < len(subsection_matches) else len(section.text)
        segments.append(section.text[start:end])

    grouped: list[str] = []
    current = ""
    for segment in segments:
        candidate = current + segment
        if current and estimate_tokens(candidate) > target_tokens:
            grouped.append(current)
            current = segment
        else:
            current = candidate
    if current:
        grouped.append(current)

    return [
        Chunk(section_index=section.index, order=index + 1, total=len(grouped), title=section.title, text=chunk_text)
        for index, chunk_text in enumerate(grouped)
    ]


def heuristic_strategy(section: Section) -> SectionPlan:
    section_type = section.section_type
    priority = "high"
    if section_type in {"acknowledgment", "appendix", "body"}:
        priority = "medium"
    if section_type in NON_PAPER_SECTION_TYPES or section_type == "front_matter":
        priority = "low"

    preserve = [
        "Keep every citation key, math symbol, figure label, table label, and cross-reference valid.",
        "Do not invent datasets, metrics, equations, or results."
    ]
    emphasis_map = {
        "introduction": ["Motivation", "Gap statement", "Contributions", "Paper roadmap"],
        "related_work": ["Representative prior work", "Comparison framing", "Non-redundant synthesis"],
        "method": ["Algorithm clarity", "Notation consistency", "Design rationale", "Training details"],
        "experiments": ["Dataset setup", "Baselines", "Metrics", "Ablations", "Error analysis"],
        "conclusion": ["Concise summary", "Limitations", "Future work"],
        "abstract": ["Problem", "Method", "Results", "Significance"],
        "acknowledgment": ["Concise thanks only"]
    }
    strategy = "Rewrite into concise IEEE paper style and keep the technical content intact."
    if section_type in NON_PAPER_SECTION_TYPES:
        strategy = "Retain only if useful; otherwise prepare to exclude from the IEEE paper body."
    if section_type == "front_matter":
        strategy = "Extract metadata clues only and exclude thesis front matter from the IEEE paper body."

    return SectionPlan(
        section_index=section.index,
        title=section.title,
        normalized_role=section_type,
        rewrite_priority=priority,
        strategy=strategy,
        preserve=preserve,
        emphasis=emphasis_map.get(section_type, ["Clarity", "Coherence", "Technical precision"]),
        drop_from_ieee_body=section_type in NON_PAPER_SECTION_TYPES or section_type == "front_matter",
    )


def constraints_block(agent_entry: dict[str, Any]) -> str:
    items = agent_entry.get("constraints", [])
    return "\n".join(f"- {item}" for item in items)


class LLMClient:
    def __init__(self, provider: str, model: str) -> None:
        self.provider = provider
        self.model = model
        self._client = None

        if provider == "openai":
            resolved_model = model or os.getenv("OPENAI_MODEL", "")
            if not resolved_model:
                raise ValueError("OpenAI requires --model or OPENAI_MODEL.")
            self.model = resolved_model
            from openai import OpenAI  # type: ignore

            self._client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        elif provider == "anthropic":
            resolved_model = model or os.getenv("ANTHROPIC_MODEL", "")
            if not resolved_model:
                raise ValueError("Anthropic requires --model or ANTHROPIC_MODEL.")
            self.model = resolved_model
            from anthropic import Anthropic  # type: ignore

            self._client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        elif provider == "mock":
            self.model = "mock"
        else:
            raise ValueError(f"Unsupported provider: {provider}")

    def invoke(self, system_prompt: str, task_prompt: str, max_output_tokens: int = 2200) -> str:
        if self.provider == "mock":
            raise RuntimeError("Mock provider should not call remote generation.")
        if self.provider == "openai":
            response = self._client.responses.create(
                model=self.model,
                instructions=system_prompt,
                input=task_prompt,
                max_output_tokens=max_output_tokens,
            )
            output_text = getattr(response, "output_text", "")
            if output_text:
                return output_text
            parts: list[str] = []
            for item in getattr(response, "output", []):
                for content in getattr(item, "content", []):
                    text_value = getattr(content, "text", None)
                    if text_value:
                        parts.append(text_value)
            return "\n".join(parts).strip()

        response = self._client.messages.create(
            model=self.model,
            system=system_prompt,
            max_tokens=max_output_tokens,
            messages=[{"role": "user", "content": task_prompt}],
        )
        parts = [item.text for item in response.content if getattr(item, "type", "") == "text"]
        return "\n".join(parts).strip()


def invoke_agent(
    llm: LLMClient,
    prompts: dict[str, Any],
    agent_name: str,
    values: dict[str, Any],
    *,
    fallback_text: str = "",
    max_output_tokens: int = 2200,
) -> str:
    if llm.provider == "mock":
        return fallback_text
    agent_entry = prompts[agent_name]
    rendered = agent_entry["task_prompt"].format(
        **values,
        constraints_block=constraints_block(agent_entry),
    )
    response_text = llm.invoke(agent_entry["system_prompt"], rendered, max_output_tokens=max_output_tokens)
    response_text = strip_code_fences(response_text)
    return response_text or fallback_text


def planner_from_llm(
    llm: LLMClient,
    prompts: dict[str, Any],
    title: str,
    outline: list[dict[str, Any]],
    sections: list[Section],
) -> list[SectionPlan]:
    heuristic = [heuristic_strategy(section) for section in sections]
    if llm.provider == "mock":
        return heuristic

    planner_text = invoke_agent(
        llm,
        prompts,
        "planner",
        {
            "document_title": title or "Untitled draft",
            "document_outline_json": json.dumps(outline, indent=2, ensure_ascii=False),
            "ieee_objective": "Produce a clean IEEE-style paper body with paper sections only."
        },
        fallback_text=json.dumps(
            {
                "sections": [asdict(item) for item in heuristic],
                "global_strategy": "Fallback heuristic plan."
            },
            ensure_ascii=False,
            indent=2
        ),
        max_output_tokens=2400,
    )

    parsed = first_json_object(planner_text)
    if not parsed or "sections" not in parsed:
        return heuristic

    heuristic_by_index = {item.section_index: item for item in heuristic}
    plans: list[SectionPlan] = []
    for item in parsed["sections"]:
        section_index = int(item.get("section_index", -1))
        base = heuristic_by_index.get(section_index)
        if not base:
            continue
        plans.append(
            SectionPlan(
                section_index=section_index,
                title=str(item.get("title", base.title)),
                normalized_role=str(item.get("normalized_role", base.normalized_role)),
                rewrite_priority=str(item.get("rewrite_priority", base.rewrite_priority)),
                strategy=str(item.get("strategy", base.strategy)),
                preserve=list(item.get("preserve", base.preserve)),
                emphasis=list(item.get("emphasis", base.emphasis)),
                drop_from_ieee_body=bool(item.get("drop_from_ieee_body", base.drop_from_ieee_body)),
            )
        )

    if not plans:
        return heuristic

    existing_indexes = {plan.section_index for plan in plans}
    for item in heuristic:
        if item.section_index not in existing_indexes:
            plans.append(item)
    return sorted(plans, key=lambda value: value.section_index)


def review_pass_has_high_priority_issue(review_json: dict[str, Any]) -> bool:
    issues = review_json.get("issues", [])
    return any(str(issue.get("severity", "")).lower() in HIGH_PRIORITY_SEVERITIES for issue in issues)


def mock_review(section_type: str) -> dict[str, Any]:
    return {
        "summary": f"Mock review for {section_type}.",
        "ready_for_next_stage": True,
        "issues": [],
        "strengths": ["Structure preserved for local validation."]
    }


def section_context_summary(text: str) -> str:
    return compact_text(remove_latex_commands(text), 280)


def rewrite_chunk(
    llm: LLMClient,
    prompts: dict[str, Any],
    plan: SectionPlan,
    chunk: Chunk,
    previous_summary: str,
    next_title: str,
    max_passes: int,
) -> tuple[str, list[dict[str, Any]]]:
    current_tex = chunk.text
    reviews: list[dict[str, Any]] = []
    latest_review: dict[str, Any] = {
        "summary": "Initial pass.",
        "ready_for_next_stage": False,
        "issues": [],
        "strengths": [],
    }

    for pass_index in range(1, max_passes + 1):
        if llm.provider == "mock":
            cleaned = current_tex
            latest_review = mock_review(plan.normalized_role)
        else:
            writer_output = invoke_agent(
                llm,
                prompts,
                "writer",
                {
                    "section_title": plan.title,
                    "section_type": plan.normalized_role,
                    "section_plan_json": json.dumps(asdict(plan), indent=2, ensure_ascii=False),
                    "previous_section_summary": previous_summary or "None",
                    "next_section_title": next_title or "None",
                    "section_tex": current_tex,
                    "pass_index": pass_index,
                    "total_passes": max_passes,
                    "review_feedback_json": json.dumps(latest_review, indent=2, ensure_ascii=False),
                    "chunk_index": chunk.order,
                    "chunk_total": chunk.total,
                },
                fallback_text=current_tex,
                max_output_tokens=2600,
            )
            cleaned = invoke_agent(
                llm,
                prompts,
                "cleaner",
                {
                    "section_title": plan.title,
                    "pass_index": pass_index,
                    "section_plan_json": json.dumps(asdict(plan), indent=2, ensure_ascii=False),
                    "current_tex": writer_output,
                },
                fallback_text=writer_output,
                max_output_tokens=2200,
            )
            math_fixed = invoke_agent(
                llm,
                prompts,
                "math",
                {
                    "section_title": plan.title,
                    "current_tex": cleaned,
                },
                fallback_text=cleaned,
                max_output_tokens=2200,
            )
            figure_fixed = invoke_agent(
                llm,
                prompts,
                "figure_table",
                {
                    "section_title": plan.title,
                    "current_tex": math_fixed,
                },
                fallback_text=math_fixed,
                max_output_tokens=2200,
            )
            review_text = invoke_agent(
                llm,
                prompts,
                "reviewer",
                {
                    "section_title": plan.title,
                    "section_type": plan.normalized_role,
                    "section_plan_json": json.dumps(asdict(plan), indent=2, ensure_ascii=False),
                    "pass_index": pass_index,
                    "current_tex": figure_fixed,
                },
                fallback_text=json.dumps(mock_review(plan.normalized_role), indent=2),
                max_output_tokens=1800,
            )
            parsed_review = first_json_object(review_text) or mock_review(plan.normalized_role)
            latest_review = parsed_review
            cleaned = figure_fixed

        reviews.append(latest_review)
        current_tex = cleaned

        must_continue = pass_index < min(max_passes, 2)
        if must_continue:
            continue
        if pass_index < max_passes and review_pass_has_high_priority_issue(latest_review):
            continue
        break

    return current_tex, reviews


def parse_title_and_author(preamble: str, body: str) -> tuple[str, str]:
    title_match = re.search(r"\\title\{([^}]*)\}", preamble, flags=re.DOTALL)
    author_match = re.search(r"\\author\{([^}]*)\}", preamble, flags=re.DOTALL)
    title = compact_text(title_match.group(1), 240) if title_match else ""
    author = author_match.group(1).strip() if author_match else ""

    if not title:
        for line in body.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("\\") and len(stripped) > 8:
                title = compact_text(stripped, 240)
                break
    return title or "Untitled Paper", author


def split_bibliography_from_body(body: str) -> tuple[str, str]:
    markers = [
        r"\\bibliography\{",
        r"\\begin\{thebibliography\}",
        r"\\section\*?\{References\}",
        r"\\section\*?\{Bibliography\}"
    ]
    positions = [match.start() for marker in markers for match in re.finditer(marker, body, flags=re.IGNORECASE)]
    if not positions:
        return body, ""
    start = min(positions)
    return body[:start].rstrip() + "\n", body[start:].lstrip()


def extract_extra_preamble(preamble: str) -> str:
    lines: list[str] = []
    for line in preamble.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("\\documentclass"):
            continue
        if stripped.startswith("\\begin{document}"):
            continue
        if stripped.startswith("\\title"):
            continue
        if stripped.startswith("\\author"):
            continue
        if stripped.startswith("\\date"):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def build_ieee_document(
    title: str,
    author_block: str,
    extra_preamble: str,
    body_content: str,
) -> str:
    template_path = script_root() / "assets" / "ieee_template.tex"
    template = read_text(template_path)
    raw_author = author_block.strip()
    if raw_author:
        if "\\IEEEauthorblock" in raw_author or "\\" in raw_author:
            author_value = raw_author
        else:
            author_value = textwrap.dedent(
                f"""
                \\IEEEauthorblockN{{{raw_author}}}
                \\IEEEauthorblockA{{Affiliation \\\\ email@example.com}}
                """
            ).strip()
    else:
        author_value = textwrap.dedent(
            r"""
            \IEEEauthorblockN{Author Name}
            \IEEEauthorblockA{Affiliation \\ email@example.com}
            """
        ).strip()
    replacements = {
        "__TITLE__": title.strip() or "Untitled Paper",
        "__AUTHOR_BLOCK__": author_value,
        "__EXTRA_PREAMBLE__": extra_preamble.strip(),
        "__BODY_CONTENT__": body_content.strip(),
    }
    for key, value in replacements.items():
        template = template.replace(key, value)
    return template


def sanitize_latex_output(text: str) -> str:
    cleaned = strip_code_fences(text)
    cleaned = cleaned.replace("\r\n", "\n")
    return cleaned.strip() + "\n"


def validate_latex_sanity(tex: str) -> dict[str, Any]:
    issues: list[str] = []
    if "\\documentclass" not in tex:
        issues.append("Missing \\documentclass.")
    if "\\begin{document}" not in tex or "\\end{document}" not in tex:
        issues.append("Document environment is incomplete.")
    if tex.count("\\begin{figure") != tex.count("\\end{figure}"):
        issues.append("Figure environments are imbalanced.")
    if tex.count("\\begin{table") != tex.count("\\end{table}"):
        issues.append("Table environments are imbalanced.")
    if tex.count("\\begin{equation") != tex.count("\\end{equation}"):
        issues.append("Equation environments are imbalanced.")
    return {"ok": not issues, "issues": issues}


def run_compile_check(output_path: Path) -> dict[str, Any]:
    latexmk = shutil.which("latexmk")
    if not latexmk:
        return {"ran": False, "ok": False, "reason": "latexmk not found"}

    command = [
        latexmk,
        "-pdf",
        "-interaction=nonstopmode",
        "-halt-on-error",
        output_path.name,
    ]
    result = subprocess.run(
        command,
        cwd=output_path.parent,
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    return {
        "ran": True,
        "ok": result.returncode == 0,
        "returncode": result.returncode,
        "stdout": result.stdout[-4000:],
        "stderr": result.stderr[-4000:],
    }


def post_webhook(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8", errors="ignore")
            return {"ok": True, "status": response.status, "body": body[:2000]}
    except urllib.error.URLError as exc:
        return {"ok": False, "error": str(exc)}


def merge_processed_sections(
    sections: list[Section],
    plans: list[SectionPlan],
    processed: dict[int, str],
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    plan_by_index = {plan.section_index: plan for plan in plans}
    body_parts: list[str] = []
    manifest: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []

    for section in sections:
        plan = plan_by_index.get(section.index, heuristic_strategy(section))
        text = processed.get(section.index, section.text)
        entry = {
            "section_index": section.index,
            "title": section.title,
            "normalized_role": plan.normalized_role,
            "drop_from_ieee_body": plan.drop_from_ieee_body,
            "token_estimate": estimate_tokens(text),
        }
        if plan.drop_from_ieee_body:
            dropped.append(entry)
            continue
        manifest.append(entry)
        body_parts.append(text.rstrip())

    return "\n\n".join(part for part in body_parts if part).strip() + "\n", manifest, dropped


def finalizer_fallback(body_tex: str, bibliography_tex: str) -> str:
    pieces = [r"\maketitle", "", r"\begin{abstract}", "Abstract to be completed.", r"\end{abstract}", ""]
    pieces.extend([body_tex.strip(), "", bibliography_tex.strip()])
    return "\n".join(piece for piece in pieces if piece is not None).strip() + "\n"


def finalize_document_body(
    llm: LLMClient,
    prompts: dict[str, Any],
    title: str,
    author_block: str,
    body_tex: str,
    bibliography_tex: str,
    manifest: list[dict[str, Any]],
    finalizer_token_budget: int,
) -> str:
    if llm.provider == "mock":
        return finalizer_fallback(body_tex, bibliography_tex)
    if estimate_tokens(body_tex) > finalizer_token_budget:
        LOGGER.warning(
            "Merged body exceeds finalizer token budget (%s > %s). Using deterministic fallback assembly.",
            estimate_tokens(body_tex),
            finalizer_token_budget,
        )
        return finalizer_fallback(body_tex, bibliography_tex)

    return invoke_agent(
        llm,
        prompts,
        "finalizer",
        {
            "document_title": title,
            "author_block": author_block or "Unknown author",
            "body_tex": body_tex,
            "bibliography_tex": bibliography_tex or "% No bibliography block detected.",
            "section_manifest_json": json.dumps(manifest, indent=2, ensure_ascii=False),
            "ieee_objective": "Return only valid IEEE paper body content inside the document environment.",
            "paper_mode": "IEEE",
        },
        fallback_text=finalizer_fallback(body_tex, bibliography_tex),
        max_output_tokens=3600,
    )


def save_json(path: Path, payload: Any) -> None:
    write_text(path, json.dumps(payload, indent=2, ensure_ascii=False))


def main() -> int:
    args = parse_args()
    configure_logging(args.log_level)

    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()
    artifacts_dir = Path(args.artifacts_dir).resolve()
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    prompts = load_prompt_bundle()
    llm = LLMClient(args.provider, args.model)

    LOGGER.info("Loading input from %s", input_path)
    original_tex = read_text(input_path)
    preamble, body, _ = split_document(original_tex)
    title, author_block = parse_title_and_author(preamble, body)

    sections = parse_sections(body)
    outline = make_outline(sections)
    plans = planner_from_llm(llm, prompts, title, outline, sections)

    save_json(artifacts_dir / "outline.json", outline)
    save_json(artifacts_dir / "plan.json", [asdict(plan) for plan in plans])

    plan_by_index = {plan.section_index: plan for plan in plans}
    processed_sections: dict[int, str] = {}
    section_reviews: dict[int, Any] = {}

    for idx, section in enumerate(sections):
        plan = plan_by_index.get(section.index, heuristic_strategy(section))
        chunks = chunk_section(section, args.chunk_token_budget)
        previous_summary = section_context_summary(processed_sections.get(sections[idx - 1].index, "")) if idx > 0 else ""
        next_title = sections[idx + 1].title if idx + 1 < len(sections) else ""
        LOGGER.info(
            "Processing section %s (%s) in %s chunk(s)",
            section.title,
            plan.normalized_role,
            len(chunks),
        )
        chunk_outputs: list[str] = []
        chunk_reviews: list[Any] = []
        for chunk in chunks:
            rewritten, reviews = rewrite_chunk(
                llm,
                prompts,
                plan,
                chunk,
                previous_summary=previous_summary,
                next_title=next_title,
                max_passes=args.max_passes,
            )
            chunk_outputs.append(rewritten.rstrip())
            chunk_reviews.append(reviews)
        processed_sections[section.index] = "\n\n".join(part for part in chunk_outputs if part).strip() + "\n"
        section_reviews[section.index] = {
            "title": section.title,
            "role": plan.normalized_role,
            "reviews": chunk_reviews,
        }

    save_json(artifacts_dir / "section_reviews.json", section_reviews)

    merged_body, manifest, dropped = merge_processed_sections(sections, plans, processed_sections)
    merged_body_without_bibliography, bibliography_tex = split_bibliography_from_body(merged_body)
    final_body = finalize_document_body(
        llm,
        prompts,
        title=title,
        author_block=author_block,
        body_tex=merged_body_without_bibliography,
        bibliography_tex=bibliography_tex,
        manifest=manifest,
        finalizer_token_budget=args.finalizer_token_budget,
    )

    extra_preamble = extract_extra_preamble(preamble)
    full_document = build_ieee_document(
        title=title,
        author_block=author_block,
        extra_preamble=extra_preamble,
        body_content=final_body,
    )
    full_document = sanitize_latex_output(full_document)

    sanity = validate_latex_sanity(full_document)
    save_json(
        artifacts_dir / "assembly.json",
        {
            "title": title,
            "author_block": author_block,
            "manifest": manifest,
            "dropped_sections": dropped,
            "sanity": sanity,
        },
    )

    write_text(output_path, full_document)
    LOGGER.info("Wrote output to %s", output_path)

    compile_result = {"ran": False, "ok": False, "reason": "compile check not requested"}
    if args.compile_check:
        compile_result = run_compile_check(output_path)
        save_json(artifacts_dir / "compile_check.json", compile_result)

    bundle = {
        "source_file": str(input_path),
        "output_file": str(output_path),
        "provider": args.provider,
        "model": llm.model,
        "title": title,
        "dropped_sections": dropped,
        "manifest": manifest,
        "sanity": sanity,
        "compile_check": compile_result,
        "section_reviews": section_reviews,
        "paperdebugger_note": (
            "This bundle is suitable for PaperDebugger-style critique ingestion or a custom webhook, "
            "but it is not a native XtraMCP API implementation."
        ),
    }
    save_json(artifacts_dir / "paperdebugger_bundle.json", bundle)

    if args.paperdebugger_webhook:
        webhook_result = post_webhook(args.paperdebugger_webhook, bundle)
        save_json(artifacts_dir / "paperdebugger_webhook_result.json", webhook_result)

    if not sanity["ok"]:
        LOGGER.warning("Sanity checks found issues: %s", "; ".join(sanity["issues"]))
    if args.compile_check and compile_result.get("ran") and not compile_result.get("ok"):
        LOGGER.warning("Compile check failed; inspect %s", artifacts_dir / "compile_check.json")

    return 0


if __name__ == "__main__":
    sys.exit(main())
