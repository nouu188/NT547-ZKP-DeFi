"""Write the Vietnamese speaker notes (single source: notes_vi.py) into the built deck."""
import sys
from pptx import Presentation
from notes_vi import SLIDES


def note_text(d):
    parts = [d["say"]]
    if d["numbers"]:
        parts.append("Số cần nhấn mạnh: " + "; ".join(d["numbers"]) + ".")
    if d["transition"]:
        parts.append("Chuyển ý: " + d["transition"])
    parts.append(f"(khoảng {d['time']} giây)")
    return "\n\n".join(parts)


def main(path):
    p = Presentation(path)
    assert len(p.slides) == len(SLIDES), (len(p.slides), len(SLIDES))
    for slide, d in zip(p.slides, SLIDES):
        slide.notes_slide.notes_text_frame.text = note_text(d)
    p.save(path)
    print("notes added to", len(SLIDES), "slides; total", sum(d["time"] for d in SLIDES), "s")


if __name__ == "__main__":
    main(sys.argv[1])
