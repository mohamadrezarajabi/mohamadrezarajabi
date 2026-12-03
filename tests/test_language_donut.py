import importlib.util
import pathlib
import unittest
import xml.dom.minidom as minidom

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("donut", ROOT / "scripts" / "update-3d-language-donut.py")
donut = importlib.util.module_from_spec(spec)
spec.loader.exec_module(donut)


def fake_fetch(repos):
    """repos: {name: (fork, private, {lang: bytes})} -> fetch(url) stub."""
    def fetch(url):
        if "/users/" in url:
            return [{"full_name": f"{donut.OWNER}/{n}", "owner": {"login": donut.OWNER},
                     "private": priv, "fork": fork,
                     "languages_url": f"https://api.github.com/repos/{donut.OWNER}/{n}/languages"}
                    for n, (fork, priv, _) in repos.items()]
        name = url.split("/")[-2]
        return repos[name][2]
    return fetch


class DonutTests(unittest.TestCase):
    def test_all_languages_and_forks_counted(self):
        repos = {"a": (False, False, {"HTML": 100, "CSS": 50, "JavaScript": 50}),
                 "b": (True, False, {"Python": 200}),       # fork
                 "c": (False, True, {"Rust": 999999})}      # private: must be ignored
        totals, counted, _ = donut.aggregate_languages(fake_fetch(repos))
        self.assertEqual(totals, {"HTML": 100, "CSS": 50, "JavaScript": 50, "Python": 200})
        self.assertEqual(sorted(counted), [f"{donut.OWNER}/a", f"{donut.OWNER}/b"])

    def test_percentages_use_total_bytes(self):
        s = donut.build_slices({"HTML": 750, "Python": 250})
        self.assertAlmostEqual(s[0]["pct"], 75.0)
        self.assertAlmostEqual(sum(x["pct"] for x in s), 100.0)

    def test_many_languages_grouped(self):
        s = donut.build_slices({f"L{i}": 100 - i for i in range(12)})
        self.assertEqual(len(s), donut.MAX_SLICES)
        self.assertTrue(s[-1]["name"].startswith("Other ("))
        self.assertAlmostEqual(sum(x["pct"] for x in s), 100.0)

    def test_single_language_renders_valid_svg(self):
        self._assert_valid(donut.render_donut(donut.build_slices({"Python": 5})))

    def test_special_characters_escaped(self):
        self._assert_valid(donut.render_donut(donut.build_slices({"A&B<C>": 5, "C++": 3})))

    def test_patch_real_svg_and_idempotent(self):
        svg = (ROOT / "profile-3d-contrib" / "profile-night-rainbow.svg").read_text(encoding="utf-8")
        d = donut.render_donut(donut.build_slices({"HTML": 70, "CSS": 20, "Python": 10}))
        once = donut.patch_svg(svg, d)
        self.assertEqual(donut.patch_svg(once, d), once)
        minidom.parseString(once.encode("utf-8"))
        self.assertIn("HTML: 70 bytes (70.0%)", once)

    def test_patch_refuses_unknown_layout(self):
        with self.assertRaises(RuntimeError):
            donut.patch_svg("<svg></svg>", "<g></g>")

    def _assert_valid(self, fragment):
        minidom.parseString(f'<svg xmlns="http://www.w3.org/2000/svg">{fragment}</svg>'.encode())


if __name__ == "__main__":
    unittest.main()
