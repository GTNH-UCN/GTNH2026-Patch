#!/usr/bin/env python3
"""生成或检查 YAGP 2.0 main 分支完整清单，不复制资源或发布 Release。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile

WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {
    f"{prefix}{number}" for prefix in ("COM", "LPT") for number in (*range(1, 10), "¹", "²", "³")
}


def validate_path(path: str) -> None:
    """仅接受 mods/config 内可在 Windows 与 Linux 上一致还原的相对路径。"""
    if not isinstance(path, str):
        raise ValueError("清单路径必须是字符串")
    parts = path.split("/")
    if len(parts) < 2 or parts[0] not in {"mods", "config"}:
        raise ValueError(f"非法补丁路径: {path}")
    for part in parts:
        if (not part or part in {".", ".."} or part.endswith((".", " "))
                or any(ord(char) < 32 or ord(char) == 127 or char in '\\:<>"|?*' for char in part)
                or part.split(".", 1)[0].upper() in WINDOWS_RESERVED):
            raise ValueError(f"路径不兼容 Windows 或不是规范相对路径: {path}")
        if part.casefold() == ".yagcignore":
            raise ValueError(f"本地忽略文件不得进入发布清单: {path}")


def register_path(entries: dict[str, tuple[str, bool]], path: str, is_directory: bool) -> None:
    """同时登记父目录，拒绝目录别名及文件占用父目录的冲突。"""
    parts = path.split("/")
    for end in range(1, len(parts) + 1):
        current = "/".join(parts[:end])
        directory = end < len(parts) or is_directory
        previous = entries.get(current.casefold())
        if previous is not None and previous != (current, directory):
            raise ValueError(f"路径大小写或文件/目录冲突: {previous[0]} / {current}")
        entries[current.casefold()] = (current, directory)


def read_manifest(source: Path) -> dict | None:
    """保留 Git 无法跟踪的空目录声明；无效旧清单不能静默丢弃。"""
    path = source / "manifest.json"
    if path.is_symlink():
        raise ValueError("manifest.json 不能是符号链接")
    if not path.exists():
        return None
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(manifest, dict) or type(manifest.get("schema_version")) is not int
            or manifest["schema_version"] != 2 or not isinstance(manifest.get("files"), list)
            or not isinstance(manifest.get("directories"), list)):
        raise ValueError("manifest.json 必须使用 schema_version 2、files 和 directories 数组")
    for entry in manifest["files"]:
        if not isinstance(entry, dict) or type(entry.get("size")) is not int:
            raise ValueError("清单文件必须声明整数 size，不能是布尔值、浮点数或 null")
        if not 0 <= entry["size"] <= (1 << 63) - 1:
            raise ValueError("清单文件 size 必须在非负 int64 范围内")
    directories = manifest["directories"]
    for path in directories:
        validate_path(path)
    if len(directories) != len(set(directories)):
        raise ValueError("空目录声明重复")
    return manifest


def hash_file(path: Path) -> tuple[str, int]:
    """计算摘要并确认读取期间文件身份及内容属性未发生变化。"""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError(f"源文件已变化: {path}")
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as incoming:
        opened = os.fstat(incoming.fileno())
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise ValueError(f"读取前源文件已变化: {path}")
        while chunk := incoming.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
        after = os.fstat(incoming.fileno())
    current = path.lstat()
    identity = lambda info: (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    if identity(after) != identity(before) or identity(current) != identity(before) or size != before.st_size:
        raise ValueError(f"读取过程中源文件发生变化: {path}")
    return digest.hexdigest(), size


def build_manifest(source: Path, declared_directories: list[str]) -> dict:
    """递归读取完整资源，保留没有磁盘目录的显式空目录声明。"""
    if source.is_symlink() or not source.is_dir():
        raise ValueError("源目录必须是普通目录")
    source = source.resolve()
    entries: dict[str, tuple[str, bool]] = {}
    payload: list[tuple[str, Path]] = []
    empty_directories: set[str] = set()

    def visit(directory: Path, relative: str) -> None:
        children = sorted(directory.iterdir(), key=lambda item: item.name)
        if not children and "/" in relative:
            empty_directories.add(relative)
        for entry in children:
            path = f"{relative}/{entry.name}"
            validate_path(path)
            info = entry.lstat()
            if stat.S_ISLNK(info.st_mode):
                raise ValueError(f"不允许符号链接: {path}")
            if stat.S_ISDIR(info.st_mode):
                register_path(entries, path, True)
                visit(entry, path)
            elif stat.S_ISREG(info.st_mode):
                register_path(entries, path, False)
                payload.append((path, entry))
            else:
                raise ValueError(f"不允许非普通文件: {path}")

    for top in ("mods", "config"):
        directory = source / top
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or directory.is_symlink():
            raise ValueError(f"发布目录必须是普通目录: {top}")
        visit(directory, top)
    if not any(path.startswith("mods/") for path, _ in payload):
        raise ValueError("发布快照至少需要一个 Mod 目录文件，拒绝发布空模组集合")
    if len(declared_directories) != len(set(declared_directories)):
        raise ValueError("空目录声明重复")
    for path in declared_directories:
        validate_path(path)
        register_path(entries, path, True)
        empty_directories.add(path)
    # 有子项的父目录会在安装子项时自然创建，只保留最末级空目录。
    all_paths = [path for path, _ in payload] + list(empty_directories)
    directories = sorted(path for path in empty_directories
                         if not any(other.startswith(path + "/") for other in all_paths))
    files = []
    for path, original in sorted(payload):
        digest, size = hash_file(original)
        files.append({"path": path, "sha256": digest, "size": size})
    return {"schema_version": 2, "files": files, "directories": directories}


def serialize_manifest(manifest: dict) -> str:
    """纯机器数据采用紧凑 UTF-8 格式，每个文件记录独占一行。"""
    compact = lambda value: json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return ('{"schema_version":2,"files":[\n'
            + ",\n".join(compact(item) for item in manifest["files"])
            + '\n],"directories":' + compact(manifest["directories"]) + '}\n')


def generate(source: Path, check: bool = False) -> dict:
    """生成原子替换清单，或只读核对现有清单与完整资源是否一致。"""
    if source.is_symlink() or not source.is_dir():
        raise ValueError("源目录必须是普通目录")
    previous = read_manifest(source)
    if check and previous is None:
        raise ValueError("缺少 manifest.json，请先生成清单")
    manifest = build_manifest(source, previous["directories"] if previous else [])
    if check:
        if previous != manifest:
            raise ValueError("manifest.json 与资源不一致，请重新生成并提交清单")
        return manifest
    # 先完成所有校验与摘要计算，再替换清单，失败不会留下半份 JSON。
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=source,
                                         prefix=".manifest-", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(serialize_manifest(manifest))
        os.replace(temporary, source / "manifest.json")
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1], help="补丁仓库根目录")
    parser.add_argument("--check", action="store_true", help="只读验证已提交清单，不生成或修改文件")
    args = parser.parse_args()
    try:
        manifest = generate(args.source, args.check)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"处理补丁清单失败: {exc}\n")
    print(f"{'已验证' if args.check else '已生成'} {len(manifest['files'])} 个文件、"
          f"{len(manifest['directories'])} 个空目录: {args.source / 'manifest.json'}")


if __name__ == "__main__":
    main()
