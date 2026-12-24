"""Input witnesses and independent inactive-lane checks for the packed backends."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PackedMask:
    lanes: int
    lane_size: int
    offset: int
    size: int
    merge_offset: int | None

    @classmethod
    def from_record(cls, record):
        mode = record.get("mask_mode", "none")
        if mode == "none":
            return None
        arguments = {argument["name"]: argument for argument in record["arguments"]}
        mask = arguments["k"]
        # Fused mask forms preserve operand a. Mask3 preserves c instead.
        merge = None
        if mode not in {"zero", "maskz"}:
            source = "c" if mode == "mask3" else "src" if "src" in arguments else "a"
            merge = arguments[source]["offset"]
        lanes = record["lane_count"]
        return cls(lanes, record["output_byte_length"] // lanes, mask["offset"], mask["byte_length"], merge)

    def witnesses(self, record):
        """Exercise merge sources, exceptional inactive operands and ignored high mask bits."""
        valid = (1 << self.lanes) - 1
        alternate = sum(1 << lane for lane in range(0, self.lanes, 2))
        masks = [0, valid, alternate, valid ^ alternate, 1, 1 << (self.lanes - 1)]
        if self.size * 8 > self.lanes:
            masks.append(((1 << (self.size * 8)) - 1) ^ valid)
        for mask in dict.fromkeys(masks):
            raw = bytearray(record["input_byte_length"])
            raw[self.offset:self.offset + self.size] = mask.to_bytes(self.size, "little")
            for index, argument in enumerate(record["arguments"]):
                if argument["kind"] == "mask":
                    continue
                floating = argument["element_type"].startswith("FP")
                for lane in range(self.lanes):
                    bits = 1 + index * 37 + lane
                    if floating:
                        one, infinity = {
                            2: (0x3c00, 0x7c00), 4: (0x3f800000, 0x7f800000),
                            8: (0x3ff0000000000000, 0x7ff0000000000000),
                        }[self.lane_size]
                        # Active operands are exactly representable. Signaling NaNs
                        # in disabled lanes must survive a merge without arithmetic.
                        bits = one if mask & (1 << lane) else infinity | bits
                        if record["operation"] == "div" and argument["name"] == "b" and not mask & (1 << lane):
                            bits = 0
                    start = argument["offset"] + lane * self.lane_size
                    raw[start:start + self.lane_size] = bits.to_bytes(self.lane_size, "little")
            yield bytes(raw)

    def check(self, row):
        """Return the number of inactive lanes and indices with unexpected bytes."""
        raw = bytes.fromhex(row["input"][2:])
        result = bytes.fromhex(row["output"][2:])
        mask = int.from_bytes(raw[self.offset:self.offset + self.size], "little")
        expected = (bytes(len(result)) if self.merge_offset is None
                    else raw[self.merge_offset:self.merge_offset + len(result)])
        checked, wrong = 0, []
        for lane in range(self.lanes):
            if not mask & (1 << lane):
                checked += 1
                start = lane * self.lane_size
                end = start + self.lane_size
                if result[start:end] != expected[start:end]:
                    wrong.append(lane)
        return checked, wrong
