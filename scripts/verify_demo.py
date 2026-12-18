"""Compare the rendered nine-panel demo to its independent text reference."""
import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

def labels(path):
    return ["".join(i.itertext()) for i in ET.parse(path).iter("{http://www.w3.org/2000/svg}text")]

if __name__ == "__main__":
    out = Path(sys.argv[1])
    original = labels(Path(__file__).resolve().parents[1] / "examples/panels.svg")
    actual = labels(out / "art.svg")
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    ai = report["readback"]
    checks = {
        "18 条中英文文本及顺序": len(original) == 18 and original == actual,
        "尺寸 300 × 210 mm": report["size_mm"] == [300, 210],
        "19 层图文分离": len(ai.get("layers", [])) == 19 and ai.get("isolated"),
        "AI 回读与单条改字": ai.get("texts") == 18 and ai.get("labels_match") and ai.get("edit_test"),
        "无外链、SVG 无嵌图": ai.get("links") == 0 and not report["svg"]["counts"].get("image"),
    }
    for name, ok in checks.items():
        print("PASS" if ok else "REVIEW", name)
    if not all(checks.values()):
        print("对照 examples/panels.svg 和 labels.json 手工检查，输出文件已保留。", file=sys.stderr)
        sys.exit(1)
