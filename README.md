# GTNH2026 Patch

本仓库为 [YAGP](https://github.com/GTNH-UCN/Yet-Another-GTNH-Patcher) 提供受管 Mod 与配置补丁。

## 补丁资源

- `mods/`：仅允许直属的 `名称版本__yagp__.jar` 文件，标记位于 `.jar` 扩展名前。
- `config/`：完整保留需要分发的配置目录结构。
- 脚本、文档、`.git`、`.github` 等不进入补丁资源。

资源中不允许符号链接、特殊文件、大小写冲突或 Windows 不支持的路径。发布快照至少包含一个受管 Mod，防止空清单导致误清理。原包 Mod 及玩家自装 Mod 不应加入此仓库。

## 自动发布

推送 `main` 或在 `main` 手动运行 `Build and Release` 后：

1. 运行标准库单元测试。
2. 生成完整 `manifest.json` 和每个资源的独立附件，不再生成整包 ZIP。
3. 为实际构建的提交创建草稿 Release，标签为 `build-<运行号>-<尝试号>`。
4. 上传所有文件附件，最后上传清单；全部成功后才公开并设为 latest。

工作流串行发布，不覆盖已有 Release 或附件。失败会保留草稿，先前 latest 不受影响；重试使用新的尝试号。草稿不会被 YAGP 的 latest 查询选中。

### 清单协议

```json
{"version":"build-3-1","files":[
{"path":"mods/Example-1.0__yagp__.jar","sha256":"<64 位小写 SHA-256>","size":1234,"url":"https://github.com/GTNH-UCN/GTNH2026-Patch/releases/download/build-3-1/file-<路径 SHA-256>.bin"}
]}
```

`path` 是相对具体 `.minecraft` 的规范路径，`size` 为字节数，`sha256` 是对应附件内容哈希。清单包含当前全部 Mod 与配置，客户端根据哈希只下载缺少或变化的文件，再在同步成功后清理过期受管 Mod。24 个指定手动 Mod 的接管确认由 YAGP 执行。

附件名采用 `file-<相对路径 UTF-8 的 SHA-256>.bin`，只含 ASCII。它与清单中的安装路径独立，避免中文、空格、`+` 或同名配置导致附件名称/URL 冲突。客户端仍安装为清单里的原始文件名。

## 本地验证

需要 Python 3.12+，仅使用标准库：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/test_build_release.py
python3 scripts/build_release.py --repo GTNH-UCN/GTNH2026-Patch --tag build-local-1 --output /tmp/gtnh-patch-assets
```

输出目录必须不存在或为空，且不得覆盖源目录或位于 `mods/`、`config/` 内。可以通过 `--source <目录>` 检查测试资源；脚本只读取原始补丁文件。构建不会提交、推送或发布；网络发布只由 GitHub Actions 执行。
