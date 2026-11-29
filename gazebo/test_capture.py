"""Behavior checks for capture labels and actual recessed defect geometry."""
import csv
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
from capture import convert_boxes, make_world, patch_mesh

class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
    def tearDown(self):
        self.tmp.cleanup()
    def boxes(self, rows):
        path = self.root/"boxes.csv"
        with path.open("w", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(["label", "x_center", "y_center", "width", "height"])
            writer.writerows(rows)
        return path
    def test_pixels_convert_to_yolo_without_changing_class_order(self):
        self.assertEqual(convert_boxes(self.boxes([[2,320,160,64,32]]),2), [(1,.5,.25,.1,.05)])
    def test_missing_defect_is_rejected_instead_of_becoming_negative(self):
        with self.assertRaises(ValueError):
            convert_boxes(self.boxes([]),1)
    def test_out_of_frame_and_tiny_boxes_are_rejected(self):
        for row in ([1,0,20,10,10],[1,100,100,1,10]):
            with self.subTest(row=row), self.assertRaises(ValueError):
                convert_boxes(self.boxes([row]),1)
    def test_normal_label_file_is_empty_and_does_not_label_background(self):
        self.assertEqual(convert_boxes(self.boxes([[0,320,320,640,640]]),None),[])
        with self.assertRaises(ValueError):
            convert_boxes(self.boxes([[1,100,100,20,20]]),None)
    def test_dent_is_recessed_geometry_not_a_drawn_circle(self):
        path = self.root/"dent.stl"
        patch_mesh(path,.01,.01,.003)
        zs=[float(line.split()[-1]) for line in path.read_text().splitlines() if line.startswith("vertex ")]
        self.assertAlmostEqual(min(zs),.017)
        self.assertAlmostEqual(max(zs),.02)
        normals = [line for line in path.read_text().splitlines() if line.startswith('facet normal ')]
        self.assertGreater(len(set(normals)), 1)
    def test_all_scenes_use_native_gazebo_camera_and_matching_label(self):
        for kind, expected in (("normal",None),("scratch",1),("dent",2),("contamination",3)):
            folder=self.root/kind
            folder.mkdir()
            scene,label=make_world(folder,kind,42)
            self.assertEqual(label,expected)
            root=ET.parse(scene).getroot()
            self.assertEqual(root.find(".//sensor").get("type"),"boundingbox_camera")
            labels=[int(e.text) for e in root.findall(".//label")]
            self.assertEqual(labels,[] if expected is None else [expected])

    def test_chip_pair_shares_camera_and_surface_and_labels_only_scratch(self):
        roots = {}
        for kind in ("normal", "scratch"):
            folder = self.root / kind
            folder.mkdir()
            scene, label = make_world(folder, kind, 410101, "chip")
            roots[kind] = ET.parse(scene).getroot()
            self.assertEqual(label, 1 if kind == "scratch" else None)
        for query in (".//model[@name='camera']/pose",
                      ".//visual[@name='surface']/material/diffuse"):
            self.assertEqual(roots["normal"].findtext(query), roots["scratch"].findtext(query))
        self.assertIsNone(roots["normal"].find(".//label"))
        self.assertEqual(roots["scratch"].findtext(".//label"), "1")
        self.assertTrue((self.root / "scratch" / "scratch.obj").is_file())

    def test_printed_chip_uses_same_texture_for_normal_and_scratch(self):
        normal, scratch = (self.root / kind for kind in ("normal", "scratch"))
        normal.mkdir()
        scratch.mkdir()
        for folder, kind in ((normal, "normal"), (scratch, "scratch")):
            scene, label = make_world(folder, kind, 410504, "printed-chip")
            tree = ET.parse(scene)
            material = tree.findtext(".//visual[@name='surface']/material/pbr/metal/albedo_map")
            self.assertEqual(material, (folder / "chip-face.png").as_uri())
            diffuse = tree.findtext(".//light[@name='inspection_light']/diffuse")
            self.assertTrue(all(0 <= float(value) <= 1 for value in diffuse.split()))
            self.assertEqual(label, None if kind == "normal" else 1)
        self.assertEqual((normal / "chip-face.png").read_bytes(), (scratch / "chip-face.png").read_bytes())

    def test_bright_chip_pair_shares_lift_and_scratch_stays_on_face(self):
        for seed in range(450000, 450040):
            lifts = {}
            for kind in ("normal", "scratch"):
                folder = self.root / f"{kind}-{seed}"
                folder.mkdir()
                scene, _ = make_world(folder, kind, seed, "bright-chip")
                lifts[kind] = ET.parse(scene).findtext(".//visual[@name='surface']/material/emissive")
            self.assertEqual(lifts["normal"], lifts["scratch"])
            self.assertGreaterEqual(float(lifts["normal"].split()[0]), 0.5)
            points = [tuple(map(float, line.split()[1:3]))
                      for line in (folder / "scratch.obj").read_text().splitlines() if line.startswith("v ")]
            self.assertTrue(all(abs(x) < 0.055 and abs(y) < 0.04 for x, y in points), seed)

    def test_bright_chip_dent_and_contamination_share_surface_and_stay_on_face(self):
        for seed in range(452000, 452030):
            surfaces = set()
            for kind, meshes in (("normal", ()), ("dent", ("dent-rim.obj", "dent-area.obj")),
                                 ("contamination", ("contamination.obj", "contamination-halo.obj"))):
                folder = self.root / f"{kind}-{seed}"
                folder.mkdir()
                scene, label = make_world(folder, kind, seed, "bright-chip")
                root = ET.parse(scene).getroot()
                surfaces.add(root.findtext(".//visual[@name='surface']/material/emissive"))
                self.assertEqual(label, None if kind == "normal" else (2 if kind == "dent" else 3))
                for name in meshes:
                    points = [tuple(map(float, line.split()[1:3]))
                              for line in (folder / name).read_text().splitlines() if line.startswith("v ")]
                    self.assertTrue(all(abs(x) < 0.055 and abs(y) < 0.04 for x, y in points), (seed, name))
            self.assertEqual(len(surfaces), 1)

    def test_demo_chip_mirrors_the_dent_rim_and_keeps_pairs(self):
        def rim_center(folder):
            points = [tuple(map(float, line.split()[1:3]))
                      for line in (folder / "dent-rim.obj").read_text().splitlines() if line.startswith("v ")]
            return sum(x for x, _ in points) / len(points), sum(y for _, y in points) / len(points)
        for seed in (453000, 453001, 453002):
            folders = {}
            for profile in ("bright-chip", "demo-chip"):
                for kind in ("normal", "dent"):
                    folder = folders[profile, kind] = self.root / f"{profile}-{kind}-{seed}"
                    folder.mkdir()
                    make_world(folder, kind, seed, profile)
            self.assertEqual((folders["demo-chip", "normal"] / "chip-face.png").read_bytes(),
                             (folders["demo-chip", "dent"] / "chip-face.png").read_bytes())
            self.assertNotEqual((folders["demo-chip", "normal"] / "chip-face.png").read_bytes(),
                                (folders["bright-chip", "normal"] / "chip-face.png").read_bytes())
            # Same draws, so the dent centers match and the rims sit on opposite sides.
            bright, demo = rim_center(folders["bright-chip", "dent"]), rim_center(folders["demo-chip", "dent"])
            area = [tuple(map(float, line.split()[1:3])) for line in
                    (folders["demo-chip", "dent"] / "dent-area.obj").read_text().splitlines() if line.startswith("v ")][0]
            self.assertLess((bright[0]-area[0])*(demo[0]-area[0]) + (bright[1]-area[1])*(demo[1]-area[1]), 0)

    def varied(self, kind, seed):
        folder = self.root/f"{kind}-{seed}"
        folder.mkdir()
        scene, label = make_world(folder, kind, seed, "varied")
        return ET.parse(scene).getroot(), label
    def test_varied_group_shares_camera_and_light_across_classes(self):
        for seed in range(40000000, 40000020):
            roots = [self.varied(kind, seed)[0] for kind in ("normal", "scratch", "dent", "contamination")]
            for path in (".//model[@name='camera']/pose", ".//light[@name='inspection_light']/direction"):
                self.assertEqual(len({r.find(path).text for r in roots}), 1, (seed, path))
    def test_varied_defects_stay_on_face_and_vary_between_groups(self):
        shapes, cameras = set(), set()
        for seed in range(40000000, 40000060):
            for kind, expected in (("scratch", 1), ("dent", 2), ("contamination", 3)):
                root, label = self.varied(kind, seed)
                self.assertEqual(label, expected)
                self.assertEqual([int(e.text) for e in root.findall(".//label")], [expected])
                pose = root.find(".//model[@name='defect']//visual/pose").text.split()
                x, y = float(pose[0]), float(pose[1])
                self.assertLessEqual(abs(x), 0.041)
                self.assertLessEqual(abs(y), 0.034)
                if kind == "contamination":
                    shapes.add(root.find(".//model[@name='defect']//visual/geometry")[0].tag)
            cameras.add(root.find(".//model[@name='camera']/pose").text)
        self.assertEqual(shapes, {"sphere", "box", "cylinder", "ellipsoid"})
        self.assertEqual(len(cameras), 60)

if __name__ == "__main__":
    unittest.main()
