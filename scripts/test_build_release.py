"""发布协议、资源边界及重复运行保护的标准库测试。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from urllib.parse import unquote, urlsplit

from build_release import build_release


class ReleaseBuildTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="patch-release-tests-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        (self.source / "mods").mkdir(parents=True)
        (self.source / "config").mkdir()
        self.mod_name = "mods/jmsync-build-5-main.1+32e22c89d4__yagp__.jar"
        self.write(self.mod_name, b"sample jmsync binary")
        self.write("config/OmniOcular/中文 配置.xml", "内容=世界\n".encode("utf-8"))
        self.write("config/empty.cfg", b"")
        self.output = self.root / "output"

    def write(self, relative: str, data: bytes) -> None:
        path = self.source / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def build(self, output: Path | None = None, tag: str = "build-3-1") -> dict:
        return build_release(self.source, output or self.output, "GTNH-UCN/GTNH2026-Patch", tag)

    def test_payload_hash_size_url_and_source_allowlist(self) -> None:
        self.write(".github/workflows/release.yml", b"not distributable")
        self.write(".git/config", b"not distributable")
        self.write("README.md", b"not distributable")
        manifest = self.build(tag="build/3")
        self.assertEqual(manifest["version"], "build/3")
        self.assertEqual({item["path"] for item in manifest["files"]}, {
            self.mod_name, "config/OmniOcular/中文 配置.xml", "config/empty.cfg",
        })
        for item in manifest["files"]:
            original = (self.source / item["path"]).read_bytes()
            parsed = urlsplit(item["url"])
            asset_name = Path(parsed.path).name
            expected_name = "file-" + hashlib.sha256(item["path"].encode("utf-8")).hexdigest() + ".bin"
            self.assertEqual(asset_name, expected_name)
            self.assertTrue(asset_name.isascii())
            self.assertEqual(item["sha256"], hashlib.sha256(original).hexdigest())
            self.assertEqual(item["size"], len(original))
            self.assertEqual((self.output / asset_name).read_bytes(), original)
            self.assertEqual(parsed.scheme, "https")
            self.assertEqual(parsed.netloc, "github.com")
            self.assertIn("/releases/download/build%2F3/", parsed.path)
            self.assertEqual(unquote(parsed.path.split("/download/", 1)[1].split("/", 1)[0]), "build/3")
        serialized = (self.output / "manifest.json").read_text(encoding="utf-8")
        self.assertEqual(json.loads(serialized), manifest)
        # 每条文件记录单行，Unicode 路径按 UTF-8 保真写入。
        self.assertEqual(len(serialized.splitlines()), len(manifest["files"]) + 2)
        self.assertIn("中文 配置.xml", serialized)
        self.assertEqual(len(list(self.output.iterdir())), len(manifest["files"]) + 1)

    def test_deterministic_build_and_path_collision_free_asset_names(self) -> None:
        self.write("config/a__b.cfg", b"first")
        self.write("config/a/b.cfg", b"second")
        first = self.build()
        second_output = self.root / "output2"
        second = self.build(output=second_output)
        self.assertEqual(first, second)
        self.assertEqual((self.output / "manifest.json").read_bytes(), (second_output / "manifest.json").read_bytes())
        names = [Path(urlsplit(item["url"]).path).name for item in first["files"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual([item["path"] for item in first["files"]], sorted(item["path"] for item in first["files"]))

    def test_output_reuse_and_resource_output_are_rejected_without_source_changes(self) -> None:
        original = (self.source / self.mod_name).read_bytes()
        self.build()
        with self.assertRaisesRegex(ValueError, "输出目录非空"):
            self.build()
        for unsafe in (self.source, self.source / "mods" / "output", self.source / "config" / "output", self.root):
            with self.subTest(unsafe=unsafe), self.assertRaises(ValueError):
                self.build(output=unsafe)
        self.assertEqual((self.source / self.mod_name).read_bytes(), original)

    def test_unmanaged_or_misplaced_mod_is_rejected_before_output(self) -> None:
        for name in ("mods/__yagp__old.jar", "mods/custom.jar", "mods/mod.jar__yagp__", "mods/__yagp__.jar", "mods/subdir/mod__yagp__.jar"):
            with self.subTest(name=name), tempfile.TemporaryDirectory(dir=self.root) as temp:
                source = Path(temp)
                (source / "config").mkdir()
                (source / name).parent.mkdir(parents=True, exist_ok=True)
                (source / name).write_bytes(b"mod")
                out = source / "dist"
                with self.assertRaises(ValueError):
                    build_release(source, out, "owner/repo", "build-1")
                self.assertFalse(out.exists())

    def test_empty_mod_set_is_rejected(self) -> None:
        (self.source / self.mod_name).unlink()
        with self.assertRaisesRegex(ValueError, "至少需要一个"):
            self.build()
        self.assertFalse(self.output.exists())

    def test_case_collision_and_file_parent_collision_are_rejected(self) -> None:
        for entries in (("config/case.cfg", "config/CASE.cfg"), ("config/parent", "config/PARENT/child")):
            with self.subTest(entries=entries), tempfile.TemporaryDirectory(dir=self.root) as temp:
                source = Path(temp)
                (source / "mods").mkdir()
                (source / "mods" / "test-1__yagp__.jar").write_bytes(b"mod")
                for name in entries:
                    p = source / name
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(b"config")
                out = source / "dist"
                with self.assertRaisesRegex(ValueError, "冲突"):
                    build_release(source, out, "owner/repo", "build-1")
                self.assertFalse(out.exists())

    def test_windows_unsafe_paths_are_rejected(self) -> None:
        for filename in ("bad:name.cfg", "bad\\name.cfg", "CON.txt", "COM¹", "COM².cfg", "COM³.cfg", "LPT¹.cfg", "LPT²", "LPT³.cfg", "trailing.", "trailing ", "bad?.cfg"):
            with self.subTest(filename=filename), tempfile.TemporaryDirectory(dir=self.root) as temp:
                source = Path(temp)
                (source / "mods").mkdir()
                (source / "mods" / "test-1__yagp__.jar").write_bytes(b"mod")
                (source / "config").mkdir()
                (source / "config" / filename).write_bytes(b"config")
                with self.assertRaises(ValueError):
                    build_release(source, source / "dist", "owner/repo", "build-1")

    def test_symlink_files_and_directories_are_rejected(self) -> None:
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "secret.cfg").write_bytes(b"external data")
        link = self.source / "config" / "link"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"symlink unavailable: {exc}")
        with self.assertRaisesRegex(ValueError, "符号链接"):
            self.build()
        self.assertFalse(self.output.exists())
        link.unlink()
        link.symlink_to(outside / "secret.cfg")
        with self.assertRaisesRegex(ValueError, "符号链接"):
            self.build()
        link.unlink()
        (self.source / "mods").rename(self.source / "original-mods")
        (self.source / "mods").symlink_to(self.source / "original-mods", target_is_directory=True)
        with self.assertRaises(ValueError):
            self.build()
        self.assertEqual((outside / "secret.cfg").read_bytes(), b"external data")

    def test_invalid_repository_and_tag_cannot_create_outputs(self) -> None:
        for repo, tag in (("../repo", "build-1"), ("owner/repo", "../tag"), ("owner/repo", "has space"), ("owner/repo", "-option"), ("owner/repo", "refs//bad")):
            with self.subTest(repo=repo, tag=tag), self.assertRaises(ValueError):
                build_release(self.source, self.output, repo, tag)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
