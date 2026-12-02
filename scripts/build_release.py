#!/usr/bin/env python3
"""构建 YAGP 逐文件 Release 附件；仅选取 mods/ 与 config/，不改写源文件。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from urllib.parse import quote

MANAGED_SUFFIX = "__yagp__.jar"
WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {
    f"{prefix}{number}" for prefix in ("COM", "LPT") for number in (*range(1, 10), "¹", "²", "³")
}


def validate_path(path: str) -> None:
    """约束可安装到 Windows/Linux 游戏实例的规范相对路径。"""
    parts = path.split("/")
    if parts[0] not in {"mods", "config"} or len(parts) < 2:
        raise ValueError(f"非法补丁路径: {path}")
    for part in parts:
        if (not part or part in {".", ".."} or part.endswith((".", " "))
                or any(ord(char) < 32 or ord(char) == 127 or char in '\\:<>"|?*' for char in part)
                or part.split(".", 1)[0].upper() in WINDOWS_RESERVED):
            raise ValueError(f"路径不兼容 Windows 或不是规范相对路径: {path}")
    if parts[0] == "mods" and (len(parts) != 2 or not parts[1].endswith(MANAGED_SUFFIX)
                             or len(parts[1]) <= len(MANAGED_SUFFIX)):
        raise ValueError(f"Mod 必须是直属 mods/*{MANAGED_SUFFIX}: {path}")


def collect_payload(source: Path) -> list[tuple[str, Path]]:
    """读取完整发布快照；拒绝链接和不明确的文件名，防止产生不完整的受管清单。"""
    collected = []

    def visit(directory: Path, relative: str) -> None:
        for entry in sorted(directory.iterdir(), key=lambda item: item.name):
            path = f"{relative}/{entry.name}"
            validate_path(path)
            info = entry.lstat()
            if stat.S_ISLNK(info.st_mode):
                raise ValueError(f"不允许符号链接: {path}")
            if stat.S_ISDIR(info.st_mode):
                if relative == "mods":
                    raise ValueError(f"不允许 mods 子目录: {path}")
                visit(entry, path)
            elif stat.S_ISREG(info.st_mode):
                collected.append((path, entry))
            else:
                raise ValueError(f"不允许非普通文件: {path}")

    for top in ("mods", "config"):
        directory = source / top
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or directory.is_symlink():
            raise ValueError(f"发布目录必须是普通目录: {top}")
        visit(directory, top)
    if not any(path.startswith("mods/") for path, _ in collected):
        raise ValueError("发布快照至少需要一个后缀受管 Mod，拒绝发布空模组集合")
    seen = {}
    for path, _ in collected:
        folded = path.casefold()
        if folded in seen:
            raise ValueError(f"路径重复或大小写冲突: {seen[folded]} / {path}")
        seen[folded] = path
    for path, _ in collected:
        parents = path.split("/")[:-1]
        while parents:
            if "/".join(parents).casefold() in seen:
                raise ValueError(f"文件与父目录路径冲突: {path}")
            parents.pop()
    return sorted(collected)


def build_release(source: Path, output: Path, repo: str, tag: str) -> dict:
    """生成完整 manifest 和独立附件；输出目录必须为空，已公开快照不可覆盖。"""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*", repo):
        raise ValueError("仓库必须是合法的 owner/repo")
    if (not tag or tag.startswith(("/", ".", "-")) or tag.endswith(("/", ".", ".lock"))
            or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in tag)
            or any(fragment in tag for fragment in ("..", "//", "@{", "\\", "?", "*", "[", ":", "^", "~"))):
        raise ValueError("Release tag 不是可用的 Git 标签")
    if source.is_symlink() or output.is_symlink():
        raise ValueError("源目录和输出目录不能是符号链接")
    source, output = source.resolve(), output.resolve()
    if output == source or source.is_relative_to(output) or any(
            output.is_relative_to(source / top) for top in ("mods", "config")):
        raise ValueError("输出目录不能覆盖源目录或位于补丁资源目录中")
    payload = collect_payload(source)
    if output.exists() and any(output.iterdir()):
        raise ValueError("输出目录非空，请选择新目录，避免混入旧附件")
    output.mkdir(parents=True, exist_ok=True)
    files = []
    asset_names = set()
    base_url = f"https://github.com/{repo}/releases/download/{quote(tag, safe='')}/"
    for path, original in payload:
        name = "file-" + hashlib.sha256(path.encode("utf-8")).hexdigest() + ".bin"
        if name in asset_names:
            raise ValueError(f"附件名称冲突: {path}")
        asset_names.add(name)
        before = original.lstat()
        if not stat.S_ISREG(before.st_mode):
            raise ValueError(f"源文件已变化: {path}")
        digest = hashlib.sha256()
        size = 0
        with original.open("rb") as incoming, (output / name).open("xb") as outgoing:
            opened = os.fstat(incoming.fileno())
            if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
                raise ValueError(f"读取前源文件已变化: {path}")
            while chunk := incoming.read(1024 * 1024):
                outgoing.write(chunk)
                digest.update(chunk)
                size += len(chunk)
            after = os.fstat(incoming.fileno())
        if (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns) or size != before.st_size:
            raise ValueError(f"读取过程中源文件发生变化: {path}")
        files.append({"path": path, "sha256": digest.hexdigest(), "size": size, "url": base_url + name})
    manifest = {"version": tag, "files": files}
    # 生成数据保持紧凑，每条文件记录独占一行，便于检查与排查发布问题。
    with (output / "manifest.json").open("x", encoding="utf-8", newline="\n") as handle:
        handle.write('{"version":' + json.dumps(tag, ensure_ascii=False) + ',"files":[\n')
        handle.write(",\n".join(json.dumps(item, ensure_ascii=False, separators=(",", ":")) for item in files))
        handle.write("\n]}\n")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="发布的 GitHub owner/repo")
    parser.add_argument("--tag", required=True, help="不可变的 Release 标签")
    parser.add_argument("--output", required=True, type=Path, help="新的或空的附件输出目录")
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1], help="补丁仓库根目录")
    args = parser.parse_args()
    try:
        manifest = build_release(args.source, args.output, args.repo, args.tag)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"构建补丁 Release 失败: {exc}\n")
    print(f"已生成 {len(manifest['files'])} 个文件附件及 manifest.json: {args.output}")


if __name__ == "__main__":
    main()
