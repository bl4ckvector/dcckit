from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class ShotFrameRange:
    project: str
    sequence: str
    shot: str
    start_frame: int
    end_frame: int
    handle_in: int
    handle_out: int
    fps: float
    timecode: str = "00:00:00:00"
    notes: str = ""
    updated_by: str = ""
    updated_at: str = ""  # ISO 8601
    cut_frame_range: str = ""   # e.g. "1009-1040" — editorial cut from ShotGrid
    full_frame_range: str = ""  # e.g. "993-1056" — full range with handles from ShotGrid

    @property
    def cut_in(self) -> int:
        return self.start_frame + self.handle_in

    @property
    def cut_out(self) -> int:
        return self.end_frame - self.handle_out

    @property
    def cut_duration(self) -> int:
        return self.cut_out - self.cut_in + 1

    @property
    def total_duration(self) -> int:
        return self.end_frame - self.start_frame + 1

    def replace(self, **kwargs) -> "ShotFrameRange":
        """Return a new ShotFrameRange with the given fields overridden."""
        from dataclasses import asdict
        data = asdict(self)
        data.update(kwargs)
        return ShotFrameRange(**data)
