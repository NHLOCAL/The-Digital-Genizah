from __future__ import annotations

import json
import re
from pathlib import Path

from .config import DEFAULT_MARKDOWN_DIR


def clean_ocr_text(text: str) -> str:
    return text.strip() if isinstance(text, str) else text


def process_docling_document(data: dict) -> dict[int, list[dict]]:
    pages_data: dict[int, list[dict]] = {}
    element_map = {
        item["self_ref"]: item
        for list_key in ("texts", "pictures")
        for item in data.get(list_key, [])
        if "self_ref" in item
    }
    body_children_refs = [child.get("$ref") for child in data.get("body", {}).get("children", [])]
    processed_refs: set[str] = set()

    for ref_path in body_children_refs:
        if not ref_path or ref_path in processed_refs:
            continue

        item = element_map.get(ref_path)
        if not item:
            continue

        if item.get("label") == "picture" and "children" in item:
            has_framed_text = False
            for child_ref in item.get("children", []):
                child_item = element_map.get(child_ref.get("$ref"))
                if child_item and "text" in child_item:
                    child_item["is_framed"] = True
                    has_framed_text = True
            if has_framed_text:
                processed_refs.add(ref_path)
                continue

        page_no = _page_number(item)
        pages_data.setdefault(page_no, [])
        if ref_path not in {element.get("self_ref") for element in pages_data[page_no]}:
            pages_data[page_no].append(item)
        processed_refs.add(ref_path)

    return pages_data


def convert_docling_json_to_markdown(json_path: Path, output_path: Path | None = None) -> Path:
    json_path = json_path.expanduser().resolve()
    if not json_path.is_file():
        raise FileNotFoundError(f"Source JSON was not found: {json_path}")

    if output_path is None:
        output_path = DEFAULT_MARKDOWN_DIR / f"{json_path.stem}.md"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    data = json.loads(json_path.read_text(encoding="utf-8"))
    pages_data = process_docling_document(data)
    content: list[str] = []

    for page_no in sorted(pages_data):
        page_elements = pages_data[page_no]
        page_size = data.get("pages", {}).get(str(page_no), {}).get("size", {})
        page_width = page_size.get("width", 600)
        body_items, footnotes = sort_page_elements(page_elements, page_width)

        content.append(f"\n---\n\n<!-- Page {page_no} -->\n\n")
        content.extend(markdown_for_item(item) for item in body_items)

        if footnotes:
            content.append("---\n\n")
            for item in footnotes:
                content.append(f"*{clean_ocr_text(item.get('text', ''))}*\n\n")

    final_output = "".join(content)
    final_output = re.sub(r"(?<!\n)\n(?!\n|#|\*|>)", " ", final_output)
    final_output = re.sub(r" +", " ", final_output)
    output_path.write_text(final_output, encoding="utf-8", newline="\n")
    return output_path


def sort_page_elements(page_elements: list[dict], page_width: float) -> tuple[list[dict], list[dict]]:
    if not page_width or not page_elements:
        return page_elements, []

    def geometry(item):
        try:
            bbox = item["prov"][0]["bbox"]
            top = float(bbox["t"])
            return (-top if str(bbox.get("coord_origin", "BOTTOMLEFT")).upper() == "TOPLEFT"
                    else top), float(bbox["l"]), float(bbox["r"])
        except (KeyError, IndexError, TypeError, ValueError):
            return float("-inf"), None, None

    center = page_width / 2
    margin = page_width * 0.1
    ordered = []
    footnotes = []
    band = []

    def flush():
        columns = {side for side, _ in band}
        # Only impose RTL column order when both columns are present in this band.
        if {"right", "left"} <= columns:
            ordered.extend(item for side in ("right", "left", "other")
                           for column, item in band if column == side)
        else:
            ordered.extend(item for _, item in band)
        band.clear()

    for item in sorted(page_elements, key=lambda x: geometry(x)[0], reverse=True):
        label = item.get("label")
        if label in {"page_header", "page_footer"}:
            continue
        if label == "footnote":
            footnotes.append(item)
            continue
        _, left, right = geometry(item)
        if left is None or right is None:
            band.append(("other", item))
        elif right - left > page_width * 0.65 or (
            left < center - margin and right > center + margin
        ):
            flush()
            ordered.append(item)
        elif (left + right) / 2 > center:
            band.append(("right", item))
        else:
            band.append(("left", item))

    flush()
    return ordered, footnotes


def markdown_for_item(item: dict) -> str:
    text = clean_ocr_text(item.get("text", ""))
    if not text:
        return ""

    label = item.get("label", "text")
    if item.get("is_framed"):
        return f"> {text}\n\n"
    if label == "section_header":
        level = item.get("level", 1)
        return f"\n{'#' * (level + 1)} {text}\n\n"
    if label == "list_item":
        return f"* {text}\n"
    return f"{text}\n\n"


def _page_number(item: dict) -> int:
    try:
        return int(item["prov"][0]["page_no"])
    except (KeyError, IndexError, TypeError, ValueError):
        return 1
