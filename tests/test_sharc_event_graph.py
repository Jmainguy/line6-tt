import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from sharc_event_graph import analyze


class SharcEventGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.artifact = analyze(
            (ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes()
        )

    def test_source_path_and_assert_like_references(self):
        source = self.artifact["source_path"]
        self.assertEqual(source["text"], r"..\lib\PODPlay\shared\src\event\EventManager.c")
        self.assertEqual(
            [item["instruction"]["address"] for item in source["direct_references"]],
            [0x8E05F, 0x8E092],
        )
        calls = source["assert_like_call_sites"]
        self.assertEqual(
            [
                (
                    item["r8_immediate_before_path"]["immediate"],
                    item["next_call"]["target"],
                )
                for item in calls
            ],
            [(578, 0x8CA64), (552, 0x8CA64)],
        )

    def test_bounded_twelve_way_dispatch(self):
        table = self.artifact["bounded_dispatch_table"]
        self.assertEqual(
            table["entries"],
            [
                0x8D9F2,
                0x8DA04,
                0x8DA0E,
                0x8DA0F,
                0x8DA4F,
                0x8DA50,
                0x8DA51,
                0x8D9F2,
                0x8DA52,
                0x8DA53,
                0x8DA04,
                0x8DA0F,
            ],
        )
        d = table["dispatcher"]
        self.assertEqual(
            (d["0x08d8fc"]["immediate"], d["0x08d8fd"]["operation"]),
            (12, "AND"),
        )
        self.assertEqual(
            (d["0x08d900"]["operation"], d["0x08d900"]["ry"]),
            ("COMPU", 1),
        )
        self.assertEqual(
            (d["0x08d901"]["condition"], d["0x08d901"]["target"]),
            ("GE", 0x8DA04),
        )
        self.assertEqual(d["0x08d903"]["immediate"], 0xB34D8)
        self.assertEqual(
            (d["0x08d905"]["branch"], d["0x08d905"]["index"]),
            ("jump", 12),
        )

    def test_object_construction_and_distinct_event_kind_dispatch(self):
        construction = self.artifact["event_manager_object_construction"]
        ins = {item["address"]: item for item in construction["instructions"]}
        self.assertEqual((ins[0x8DAE4]["ureg_name"], ins[0x8DAE4]["immediate"]),
                         ("I15", 0xB34D4))
        self.assertEqual((ins[0x8DAE6]["ureg_name"], ins[0x8DAE6]["immediate"]),
                         ("R12", 0x8D8A5))
        self.assertEqual(ins[0x8DAE8]["target"], 0x8D5F3)
        kind = construction["event_kind_table"]
        self.assertEqual(kind["entries"],
                         [0x8D8C6, 0x8D945, 0x8D967, 0x8D967, 0x8D972])
        dispatch = kind["dispatcher"]
        self.assertEqual(dispatch["0x08d8be"]["immediate"], 5)
        self.assertEqual((dispatch["0x08d8bf"]["operation"],
                          dispatch["0x08d8bf"]["rx"],
                          dispatch["0x08d8bf"]["ry"]),
                         ("COMPU", 14, 2))
        self.assertEqual((dispatch["0x08d8c1"]["condition"],
                          dispatch["0x08d8c1"]["target"]),
                         ("GE", 0x8D945))
        self.assertEqual(dispatch["0x08d8c3"]["immediate"], 0xB34E4)

    def test_event_record_initializer_and_all_direct_calls(self):
        event = self.artifact["event_record_initializer"]
        ins = {item["address"]: item for item in event["instructions"]}
        self.assertEqual(
            (
                ins[0x8C262]["direction"],
                ins[0x8C262]["ureg_name"],
                ins[0x8C262]["signed_modifier"],
            ),
            ("write", "R12", 0),
        )
        self.assertEqual(
            (
                ins[0x8C263]["direction"],
                ins[0x8C263]["ureg_name"],
                ins[0x8C263]["signed_modifier"],
            ),
            ("write", "R8", 8),
        )
        calls = event["direct_calls"]
        self.assertEqual(
            [item["call"]["address"] for item in calls],
            [0x8CB0F, 0x8D283, 0x8E6BD, 0x8F236],
        )
        fixed = [
            (
                item["r12_word0_source"]["instruction"].get("immediate"),
                item["r8_callback_source"]["instruction"].get("immediate"),
                item["r4_object_source"]["instruction"].get("immediate"),
            )
            for item in calls
        ]
        self.assertEqual(
            fixed,
            [
                (None, 0x8CAFA, 0xB2C73),
                (97, 0x8D26A, 0xB33C7),
                (99, 0x8E525, 0xB3C52),
                (94, 0x8F25E, 0xB7304),
            ],
        )
        self.assertEqual(
            calls[0]["r12_word0_source"]["instruction"]["source_ureg_name"], "M6"
        )


if __name__ == "__main__":
    unittest.main()
