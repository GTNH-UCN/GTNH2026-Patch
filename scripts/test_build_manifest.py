"""main 完整清单、资源边界与空目录还原的标准库测试。"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
import tempfile
import unittest

from build_manifest import build_manifest, generate


class ManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="patch-manifest-tests-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        (self.source / "mods").mkdir(parents=True)
        (self.source / "config").mkdir()
        self.write("mods/Example-2.0.jar", b"mod")
        self.write("config/中文 配置.cfg", "设置=启用\n".encode("utf-8"))

    def write(self, path: str, data: bytes) -> None:
        target = self.source / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def test_recursive_files_keep_content_paths_hashes_and_sizes(self) -> None:
        self.write("mods/旧版__yagp__.jar", b"legacy filename remains valid")
        self.write("mods/ic2/EJML-core-0.26.jar", b"library")
        self.write("mods/OpenSecurity/sounds/alarms/alarm.ogg", b"sound")
        self.write("mods/carpentersblocks/cache.zip", b"archive")
        self.write("mods/jmsync-build-5-main.1+32e22c89d4.jar", b"plus name")
        self.write("config/empty.cfg", b"")
        self.write("README.md", b"not a payload")
        self.write(".github/workflows/verify.yml", b"not a payload")
        manifest = generate(self.source)
        self.assertEqual(manifest["schema_version"], 2)
        self.assertEqual(len(manifest["files"]), 8)
        for item in manifest["files"]:
            original = (self.source / item["path"]).read_bytes()
            self.assertEqual(set(item), {"path", "sha256", "size"})
            self.assertEqual(item["sha256"], hashlib.sha256(original).hexdigest())
            self.assertEqual(item["size"], len(original))
        self.assertEqual(generate(self.source, check=True), manifest)
        text = (self.source / "manifest.json").read_text(encoding="utf-8")
        self.assertEqual(json.loads(text), manifest)
        self.assertIn("中文 配置.cfg", text)
        self.assertEqual(len(text.splitlines()), len(manifest["files"]) + 2)
        self.assertFalse(any(self.source.glob("*.bin")))

    def test_empty_directories_survive_fresh_git_checkout_and_regeneration(self) -> None:
        empty = self.source / "mods/1.7.10"
        empty.mkdir()
        first = generate(self.source)
        self.assertEqual(first["directories"], ["mods/1.7.10"])
        empty.rmdir()
        self.assertEqual(generate(self.source, check=True), first)
        self.assertEqual(generate(self.source), first)
        self.assertFalse(empty.exists())
        self.write("mods/1.7.10/library.jar", b"new dependency")
        updated = generate(self.source)
        self.assertEqual(updated["directories"], [])

    def test_nested_empty_directories_only_declare_leaf(self) -> None:
        (self.source / "mods/empty/child").mkdir(parents=True)
        manifest = build_manifest(self.source, ["mods/empty"])
        self.assertEqual(manifest["directories"], ["mods/empty/child"])

    def test_check_detects_added_removed_changed_files_and_never_writes(self) -> None:
        generate(self.source)
        original = (self.source / "manifest.json").read_bytes()
        target = self.source / "mods/Example-2.0.jar"
        target.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "不一致"):
            generate(self.source, check=True)
        target.write_bytes(b"mod")
        target.unlink()
        with self.assertRaises(ValueError):
            generate(self.source, check=True)
        target.write_bytes(b"mod")
        self.write("mods/new.jar", b"new")
        with self.assertRaisesRegex(ValueError, "不一致"):
            generate(self.source, check=True)
        self.assertEqual((self.source / "manifest.json").read_bytes(), original)

    def test_deterministic_output_and_missing_manifest_check(self) -> None:
        with self.assertRaisesRegex(ValueError, "缺少"):
            generate(self.source, check=True)
        self.assertFalse((self.source / "manifest.json").exists())
        first = generate(self.source)
        serialized = (self.source / "manifest.json").read_bytes()
        self.assertEqual(generate(self.source), first)
        self.assertEqual((self.source / "manifest.json").read_bytes(), serialized)
        self.assertEqual([item["path"] for item in first["files"]],
                         sorted(item["path"] for item in first["files"]))
        self.assertEqual(list(self.source.glob(".manifest-*.tmp")), [])

    def test_invalid_existing_manifest_is_not_overwritten(self) -> None:
        path = self.source / "manifest.json"
        for value in ("{", "[]", '{"schema_version":1,"files":[],"directories":[]}',
                      '{"schema_version":2,"files":[],"directories":["../escape"]}'):
            path.write_text(value, encoding="utf-8")
            with self.assertRaises(ValueError):
                generate(self.source)
            self.assertEqual(path.read_text(encoding="utf-8"), value)

    def test_case_conflicts_include_directory_aliases_and_declared_directories(self) -> None:
        self.write("config/Group/a.cfg", b"a")
        self.write("config/group/b.cfg", b"b")
        with self.assertRaisesRegex(ValueError, "冲突"):
            generate(self.source)
        (self.source / "config/group/b.cfg").unlink()
        (self.source / "config/group").rmdir()
        for paths in (["config/group/empty"], ["mods/Example-2.0.jar/child"],
                      ["mods/Case", "mods/case"]):
            with self.subTest(paths=paths), self.assertRaisesRegex(ValueError, "冲突"):
                build_manifest(self.source, paths)

    def test_windows_unsafe_and_local_ignore_paths_are_rejected(self) -> None:
        for name in ("bad:name.cfg", "bad\\name.cfg", "CON.txt", "COM¹", "LPT³.cfg", "trailing.",
                     "trailing ", "bad?.cfg", ".yagcignore", ".YAGCIGNORE"):
            path = self.source / "mods" / name
            path.write_bytes(b"invalid")
            with self.subTest(name=name), self.assertRaises(ValueError):
                generate(self.source)
            path.unlink()
        for path in ("mods/../bad", "mods//bad", "mods/sub/.yagcignore", "saves/world", "mods/empty/"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                build_manifest(self.source, [path])

    def test_symlink_files_directories_and_manifest_are_rejected(self) -> None:
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "data").write_bytes(b"outside")
        link = self.source / "mods/link"
        for target in (outside, outside / "data"):
            link.symlink_to(target, target_is_directory=target.is_dir())
            with self.assertRaisesRegex(ValueError, "符号链接"):
                generate(self.source)
            link.unlink()
        (self.source / "manifest.json").symlink_to(outside / "data")
        with self.assertRaisesRegex(ValueError, "符号链接"):
            generate(self.source)
        self.assertEqual((outside / "data").read_bytes(), b"outside")

    @unittest.skipUnless(hasattr(os, "mkfifo"), "当前平台不支持 FIFO")
    def test_special_file_and_empty_mod_collection_are_rejected(self) -> None:
        fifo = self.source / "mods/pipe"
        os.mkfifo(fifo)
        with self.assertRaisesRegex(ValueError, "非普通文件"):
            generate(self.source)
        fifo.unlink()
        (self.source / "mods/Example-2.0.jar").unlink()
        with self.assertRaisesRegex(ValueError, "至少需要"):
            generate(self.source)

    def test_invalid_metadata_is_rejected_by_check(self) -> None:
        manifest = generate(self.source)
        manifest["files"][0]["size"] += 1
        (self.source / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "不一致"):
            generate(self.source, check=True)


    def test_size_requires_nonnegative_int64_and_check_never_rewrites(self) -> None:
        original = generate(self.source)
        for value in (1.0, True, False, None, -1, 1 << 63, "1", "missing"):
            with self.subTest(value=value):
                manifest = json.loads(json.dumps(original))
                if value == "missing":
                    del manifest["files"][0]["size"]
                else:
                    manifest["files"][0]["size"] = value
                body = json.dumps(manifest).encode("utf-8")
                path = self.source / "manifest.json"
                path.write_bytes(body)
                for check in (True, False):
                    with self.assertRaisesRegex(ValueError, "size"):
                        generate(self.source, check=check)
                    self.assertEqual(path.read_bytes(), body)
        (self.source / "manifest.json").write_text(json.dumps(original), encoding="utf-8")
        self.write("config/empty.cfg", b"")
        generated = generate(self.source)
        self.assertEqual(generate(self.source, check=True), generated)
        self.assertEqual(next(item["size"] for item in generated["files"]
                              if item["path"] == "config/empty.cfg"), 0)
        # 生成允许资源内容已经改变，不能要求旧摘要仍等于新资源。
        self.write("mods/Example-2.0.jar", b"new content")
        self.assertEqual(generate(self.source)["files"][-1]["size"], len(b"new content"))

    @unittest.skipUnless(shutil.which("git"), "字节保真验证需要 Git")
    def test_payload_attributes_preserve_lf_crlf_and_binary_with_autocrlf(self) -> None:
        attributes = Path(__file__).resolve().parents[1] / ".gitattributes"
        (self.source / ".gitattributes").write_bytes(attributes.read_bytes())
        samples = {"config/lf.xml": b"<a>\nline\n</a>\n",
                   "config/crlf.xml": b"<a>\r\nline\r\n</a>\r\n",
                   "mods/nested/content.jar": b"PK\x00\xff\r\n\n"}
        for path, body in samples.items():
            self.write(path, body)
        def git(*args):
            return subprocess.check_output(["git", "-C", str(self.source), *args],
                                           stderr=subprocess.PIPE)
        git("init", "--quiet")
        git("config", "core.autocrlf", "true")
        git("add", ".gitattributes", "mods", "config")
        for path, expected in samples.items():
            with self.subTest(path=path):
                self.assertEqual((self.source / path).read_bytes(), expected)
                self.assertEqual(git("show", ":" + path), expected)
                self.assertEqual(git("cat-file", "--filters", ":" + path), expected)
        manifest = generate(self.source)
        self.assertEqual(generate(self.source, check=True), manifest)


if __name__ == "__main__":
    unittest.main(verbosity=2)
