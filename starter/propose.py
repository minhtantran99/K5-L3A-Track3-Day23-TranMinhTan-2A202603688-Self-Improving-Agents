import json
import re
import shutil
from pathlib import Path

from harness.contracts import atomic_text
# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.proposals import Proposal, parse_proposal, write_candidate_record


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    """Nhận các cụm dev và snapshot v0, trả messages chứa role và content.

    Message cuối có content là chuỗi JSON với 3 khóa split ("dev"), cards và
    config. Card lấy từ các cụm đầu danh sách theo đúng thứ tự nhận vào, tối
    đa min(3, max_cards) và không âm. Mỗi card có key, count (len task_ids) và
    events tóm tắt từ dev (chỉ giữ suite, passed, attempt, failed_tags).
    config ánh xạ đường dẫn tương đối (system_prompt.md, skills/*.md,
    memory.jsonl) sang nội dung của snapshot. Không gửi nội dung test hoặc
    metadata riêng của evaluator. Từ chối cụm ngoài dev
    bằng ValueError. Ví dụ 5 cụm dev với max_cards=9 cho tối đa 3 card.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    if type(max_cards) is not int or max_cards < 0:
        raise ValueError("max_cards phải là số nguyên không âm")
    for cluster in clusters:
        if not isinstance(cluster, dict) or cluster.get("split") != "dev":
            raise ValueError("Proposer chỉ được nhận cụm thuộc split dev")

    limit = min(3, max_cards)
    cards = []
    for cluster in clusters[:limit]:
        events = []
        for item in cluster.get("evidence") or []:
            if isinstance(item, dict) and item.get("split", "dev") != "dev":
                raise ValueError("Evidence phải thuộc split dev")
            raw_event = item.get("event", item) if isinstance(item, dict) else {}
            summary = {
                key: raw_event[key]
                for key in ("suite", "passed", "attempt", "failed_tags")
                if key in raw_event
            }
            events.append(summary)
        cards.append({
            "key": cluster["key"],
            "count": len(cluster.get("task_ids") or []),
            "events": events,
        })

    config_dir = Path(config_dir)
    config: dict[str, str] = {}
    for item in sorted(config_dir.rglob("*")):
        if not item.is_file() or "__pycache__" in item.parts:
            continue
        rel = item.relative_to(config_dir).as_posix()
        if rel in {"system_prompt.md", "memory.jsonl"} or re.fullmatch(r"skills/[^/]+\.md", rel):
            config[rel] = item.read_text(encoding="utf-8")

    payload = {"split": "dev", "cards": cards, "config": config}
    return [
        {
            "role": "system",
            "content": (
                "Propose one minimal, targeted configuration improvement based solely on dev failure cards. "
                "Return a single JSON object matching the Proposal schema."
            ),
        },
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Áp Proposal lên bản sao snapshot base_dir và trả đường dẫn out_dir.

    Tạo đúng 1 thay đổi cấu hình, rồi gọi write_candidate_record(out_dir,
    proposal, before, after) với nội dung trước và sau của target_file để ghi
    diff cạnh out_dir và results/candidate.json. edit_prompt và add_skill thay
    hoặc tạo cả tệp, add_memory nối vào cuối memory.jsonl. Không sửa
    state.json: checksum memory do bước release tính lại, sửa ở đây sẽ thành
    tệp đổi thứ hai và bị guard từ chối. Giữ nguyên các tệp khác. Từ chối ghi đè thư mục
    ứng viên, skill trùng và thay đổi rỗng bằng ValueError. Lỗi đọc hoặc ghi
    có thể gây OSError. Ví dụ nối 3 dòng memory chỉ đổi 1 tệp và sinh 1 diff.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    base_dir = Path(base_dir)
    out_dir = Path(out_dir)
    if out_dir.exists():
        raise ValueError(f"Thư mục ứng viên đã tồn tại: {out_dir}")
    if not proposal.content.strip():
        raise ValueError("Nội dung đề xuất rỗng")

    target_rel = proposal.target_file
    if proposal.change_type == "edit_prompt":
        if target_rel != "system_prompt.md":
            raise ValueError("edit_prompt chỉ được sửa system_prompt.md")
        before = (base_dir / target_rel).read_text(encoding="utf-8")
        after = proposal.content
    elif proposal.change_type == "add_skill":
        if not re.fullmatch(r"skills/[\w-]+\.md", target_rel):
            raise ValueError("add_skill cần đường dẫn skills/<tên>.md")
        if (base_dir / target_rel).exists():
            raise ValueError(f"Skill đã tồn tại: {target_rel}")
        before = ""
        after = proposal.content
    elif proposal.change_type == "add_memory":
        if target_rel != "memory.jsonl":
            raise ValueError("add_memory chỉ được nối vào memory.jsonl")
        before = (base_dir / target_rel).read_text(encoding="utf-8")
        prefix = before if (not before or before.endswith("\n")) else before + "\n"
        after = prefix + proposal.content.strip() + "\n"
    else:
        raise ValueError(f"change_type không hợp lệ: {proposal.change_type}")

    if before == after:
        raise ValueError("Thay đổi rỗng")

    shutil.copytree(base_dir, out_dir, ignore=shutil.ignore_patterns("__pycache__"))
    atomic_text(out_dir / target_rel, after)
    write_candidate_record(out_dir, proposal, before, after)
    return out_dir
