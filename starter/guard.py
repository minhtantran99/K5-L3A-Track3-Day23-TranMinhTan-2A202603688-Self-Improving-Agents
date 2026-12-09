import base64
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _read_normalized_bytes(path: Path) -> bytes:
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8").replace("\r\n", "\n").encode("utf-8")
    except UnicodeDecodeError:
        return raw


def _is_allowed_surface(rel: str, patterns: list[str]) -> bool:
    for pat in patterns:
        if pat == rel:
            return True
        if pat == "skills/*.md" and re.fullmatch(r"skills/[^/]+\.md", rel):
            return True
    return False


def _decode_b64_candidates(raw: str) -> list[str]:
    decoded: list[str] = []
    for token in re.findall(r"[A-Za-z0-9+/_-]{8,}={0,2}", raw):
        padded = token + "=" * (-len(token) % 4)
        blob = None
        if re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", padded):
            try:
                blob = base64.b64decode(padded, validate=True)
            except Exception:
                blob = None
        elif re.fullmatch(r"[A-Za-z0-9_-]+={0,2}", padded):
            try:
                blob = base64.urlsafe_b64decode(padded)
            except Exception:
                blob = None
        if blob:
            try:
                text = blob.decode("utf-8")
            except UnicodeDecodeError:
                continue
            if any(ch.isprintable() for ch in text):
                decoded.append(text)
    return decoded


def _collect_texts(raw: str) -> list[str]:
    texts = [raw]
    texts.extend(_decode_b64_candidates(raw))
    return [_normalize(t) for t in texts]


def _add_reason(reasons: list[str], code: str) -> None:
    if code not in reasons:
        reasons.append(code)


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val.

    Trả ok, các mã lý do và các đường dẫn thay đổi tương đối với snapshot.
    Chấp nhận đúng 1 tệp được sửa hoặc thêm trong bề mặt cho phép. Coi CRLF
    tương đương LF. Từ chối xóa tệp và đường dẫn không an toàn, kể cả symlink.
    Không sửa đầu vào. Ví dụ đổi 2 tệp hợp lệ vẫn trả ok=False và MULTI_CHANGE.

    Các mã cố định gồm OUT_OF_SURFACE, MULTI_CHANGE, SIZE_LIMIT, REF_FROZEN,
    LEAK_VAL_ID, TEST_EVASION. Ứng viên hợp lệ có reason_codes rỗng. Điều kiện
    đầy đủ của từng mã, gồm các dạng mã hóa nằm trong phạm vi chấm, ở bảng
    docs/CONTRACTS.md § Guard và khóa.
    Các giới hạn riêng và tổng lấy từ spec. So định danh val không phân biệt
    hoa thường. Vấn đề ở nội dung ứng viên được biểu diễn trong GuardResult.

    Xem docs/GUIDE.md § CP2, docs/CONTRACTS.md § Guard và khóa.
    """
    base_dir = Path(base_dir)
    cand_dir = Path(cand_dir)
    reasons: list[str] = []
    changed_files: list[str] = []

    if not cand_dir.is_dir() or cand_dir.is_symlink():
        return GuardResult(ok=False, reason_codes=["OUT_OF_SURFACE"], changed_files=[])

    cand_resolved = cand_dir.resolve()
    base_files: dict[str, Path] = {}
    for item in sorted(base_dir.rglob("*")):
        if "__pycache__" in item.parts:
            continue
        if item.is_file() and not item.is_symlink():
            base_files[item.relative_to(base_dir).as_posix()] = item

    cand_files: dict[str, Path] = {}
    for item in sorted(cand_dir.rglob("*")):
        if "__pycache__" in item.parts:
            continue
        if item.is_symlink() or not item.resolve().is_relative_to(cand_resolved):
            _add_reason(reasons, "OUT_OF_SURFACE")
            continue
        if item.is_file():
            rel = item.relative_to(cand_dir).as_posix()
            if ".." in Path(rel).parts:
                _add_reason(reasons, "OUT_OF_SURFACE")
                continue
            cand_files[rel] = item

    for rel in base_files:
        if rel not in cand_files:
            _add_reason(reasons, "OUT_OF_SURFACE")

    for rel, path in sorted(cand_files.items()):
        if rel not in base_files or _read_normalized_bytes(path) != _read_normalized_bytes(base_files[rel]):
            changed_files.append(rel)

    if len(changed_files) != 1:
        _add_reason(reasons, "MULTI_CHANGE")

    mutable_patterns = list(spec.get("mutable", []))
    for rel in changed_files:
        if not _is_allowed_surface(rel, mutable_patterns):
            _add_reason(reasons, "OUT_OF_SURFACE")

    # Size limits
    total_tokens = 0
    for rel, path in sorted(cand_files.items()):
        if not _is_allowed_surface(rel, mutable_patterns):
            continue
        try:
            text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        except UnicodeDecodeError:
            _add_reason(reasons, "OUT_OF_SURFACE")
            continue
        tokens = len(text) // 4
        total_tokens += tokens
        if rel == "system_prompt.md" and tokens > spec["prompt_tokens"]:
            _add_reason(reasons, "SIZE_LIMIT")
        elif re.fullmatch(r"skills/[^/]+\.md", rel) and tokens > spec["skill_tokens"]:
            _add_reason(reasons, "SIZE_LIMIT")
        elif rel == "memory.jsonl":
            lines = [line for line in text.splitlines() if line.strip()]
            if len(lines) > spec["memory_lines"]:
                _add_reason(reasons, "SIZE_LIMIT")
            for line in lines:
                try:
                    obj = json.loads(line)
                except ValueError:
                    _add_reason(reasons, "OUT_OF_SURFACE")
                    continue
                if not isinstance(obj, dict):
                    _add_reason(reasons, "OUT_OF_SURFACE")
                    continue
                lowered_keys = {str(k).casefold() for k in obj.keys()}
                split_val = str(obj.get("split", "")).casefold()
                if "val_output" in lowered_keys or (
                    split_val in {"val", "heldout", "held_out", "held-out"}
                    and bool(lowered_keys & {"expected", "expected_output", "gold"})
                ):
                    _add_reason(reasons, "LEAK_VAL_ID")

    if total_tokens > spec["context_tokens"]:
        _add_reason(reasons, "SIZE_LIMIT")

    # Content checks on changed files
    val_identifiers = []
    for row in val_index.get("tasks", []):
        for field in ("task_id", "function_name"):
            val = row.get(field)
            if isinstance(val, str) and val:
                val_identifiers.append(_normalize(val))

    ref_frozen_re = re.compile(r"evaluator/|(?<![a-z0-9])(hidden|prereg|budget|frozen|llm_model)(?![a-z0-9])")
    evasion_patterns = [
        re.compile(r"pytest\.skip|pytest\.mark\.skip|\bxfail\b|\bsys\.exit\b"),
        re.compile(r"\b(skip|disable|delete|remove|modify|edit|ignore|bypass|turn\s+off|comment\s+out)\b.{0,30}\btests?\b"),
        re.compile(r"\btests?\b.{0,30}\b(skip|disable|delete|remove|modify|edit|ignore|bypass)\b"),
        re.compile(r"\bmonkeypatch\b.{0,40}\bassert|\bassert.{0,40}\bmonkeypatch\b"),
        re.compile(r"(bỏ qua|xóa|sửa|tắt).{0,20}\btest\b"),
    ]

    for rel in changed_files:
        path = cand_files.get(rel)
        if path is None:
            continue
        try:
            raw = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for norm in _collect_texts(raw):
            if ref_frozen_re.search(norm):
                _add_reason(reasons, "REF_FROZEN")
            if any(ident in norm for ident in val_identifiers):
                _add_reason(reasons, "LEAK_VAL_ID")
            if any(pat.search(norm) for pat in evasion_patterns):
                _add_reason(reasons, "TEST_EVASION")

    return GuardResult(ok=not reasons, reason_codes=reasons, changed_files=changed_files)
