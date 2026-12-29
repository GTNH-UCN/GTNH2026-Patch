# GTNH2026 Patch

本仓库为 [YAGP 2.0](https://github.com/GTNH-UCN/Yet-Another-GTNH-Patcher) 提供专用客户端的完整 Mod 清单与配置补丁。原包 Mod、附属 Mod 和 Mod 资源统一从本仓库下载。

## 分发快照与最近调整

当前工作区清单共 **301 个文件**，其中 `mods/` 276 项、`config/` 25 项，共 675,902,469 字节，另声明空目录 `mods/1.7.10`。线上分发内容以 main 对应提交的 `manifest.json` 为准。

2026-12-29 更新

- 遥测方块升级为 `gtnhtelemetry-1.0.1__yagp__.jar`，管理员可在已绑定的终端搜索、查看和编辑读者。客户端和服务端需要同时更新，上线时间以服务器公告为准。
- 升级前关闭游戏并备份实例。检查 `mods/.yagcignore`，若其中有 `gtnhtelemetry-1.0.0__yagp__.jar`，只移除该行，再运行 YAGP 并确认旧版列在移除清单。保留其余忽略项。
- 同步完成后确认 `mods/` 内只有一份 1.0.1 的遥测包。即使 YAGP 提示已是最新，被忽略的旧包也可能仍在。客户端无需安装 Monitor。

2026-12-28 更新：

- 更新 InGameInfoXML 中文配置，修复血魔法 LP 超限时的数值显示。
- 加入 `gtnhtelemetry-1.0.0__yagp__.jar`，提供 ME 遥测终端、登记界面及两套方块材质。
- 客户端与服务端须同时安装同版本的 `gtnhtelemetry`。平台采集由服务端 Monitor 负责，客户端无需安装 Monitor。

2026-12-22 更新：

- 移除 TrashSlot `trashslot-mc1.7.10-1.0.31__yagp__.jar`。

2026-12-14 更新：

- 将 TwistSpaceTechnology 0.8.5 替换为 `TwistSpaceTechnology-0.8.6__yagp__.jar`。
- Forge 要求客户端和服务端使用同一版本，切换时需一起更新。

2026-12-10 更新：

- 将 JourneyMapSync 更新为 `jmsync-build-6-main.1+48fe57e757__yagp__.jar`，修复路径点删除后重新出现，并新增客户端接收新路径点的默认显示选项。
- Forge 要求客户端和服务端使用同一构建，切换时需一起更新。

2026-12-05 更新：

- 将 vendingmachine 0.4.104 替换为 `vendingmachine-0.4.105__yagp__.jar`。
- 将 bogosorter 1.3.55-GTNH 替换为 `bogosorter-1.4.2-GTNH__yagp__.jar`。
- 新增 `MineMenu-1.7.10-1.2.0.B44-universal__yagp__.jar`。

三个 JAR 均保留用户提供的原始文件名和内容；仓库及清单只保留每个 Mod 的上述版本。`__yagp__` 后缀用于识别分发文件，不是 YAGP 2.0 的管理权限依据。

## 资源与目录

- `mods/`：递归分发全部普通文件，保留原始文件名和目录结构，不再要求 `__yagp__` 后缀；包括子目录中的 JAR、ZIP 和 OGG。
- `config/`：递归分发需要覆盖的配置，未列入清单的本地配置不会因此被删除。
- 空目录由清单的 `directories` 显式声明，例如 `mods/1.7.10`；Git 不跟踪空目录，但客户端会建立它们。
- 脚本、文档、`.git`、`.github` 以及本地 `mods/.yagcignore` 不属于分发资源。生成器发现资源目录内的 `.yagcignore` 会报错，避免上传玩家偏好。

资源不得包含符号链接、特殊文件、大小写冲突或 Windows 不支持的路径。完整快照至少包含一个 Mod 目录文件；清单必须与全部资源一起提交。

`.gitattributes` 对 `mods/**`、`config/**` 使用 `-text`，禁止 Git 根据 `core.autocrlf` 转换换行，确保本地资源、Git blob 和 Raw 下载字节一致。不要把资源改成文本自动转换后仅更新本地 hash。

## 从 main 分发

YAGP 2.0 先解析 `main` 为固定提交 SHA，再从同一提交读取根目录 `manifest.json` 和变化文件。单次同步不会因为 main 更新而混装版本。所有下载校验 SHA-256 和大小，本地一致的文件跳过下载。清单不包含外部下载地址，也不需要打包或创建 Release。

旧 GitHub Releases 保持原样供旧客户端使用；本仓库工作流只测试、校验清单，不再自动创建或修改 Release。旧版 YAGP 不支持新的 main 清单，用户需升级到 2.0。

### 清单协议

```json
{"schema_version":2,"files":[
{"path":"mods/Example-2.0.jar","sha256":"<64 位小写 SHA-256>","size":1234},
{"path":"mods/ic2/EJML-core-0.26.jar","sha256":"<64 位小写 SHA-256>","size":341614}
],"directories":["mods/1.7.10"]}
```

`path` 是相对游戏实例的规范 `/` 路径；`size` 为非负 int64 整数字节数，不能省略、为 null、布尔值或小数。客户端根据已固定的仓库提交构造下载地址，不在清单里嵌入自身提交 SHA。每个文件记录单独一行，按路径排序，UTF-8 写入。

客户端会递归列出 `mods/` 下所有待移除的清单外文件，包括 Mod、资源和缓存。每项默认删除，焦点默认继续，允许逐项选择删除或忽略；忽略列表保存在本地 `mods/.yagcignore`，不会上传到本仓库。忽略不能阻止目标清单中的文件校验或安装，也不保证额外 Mod 与当前整合包兼容。替换版本时应删除旧版；如果玩家曾把旧版 `vendingmachine-0.4.104__yagp__.jar` 或 `bogosorter-1.3.55-GTNH.jar` 写入忽略列表，需要撤销相应忽略，否则本地仍可能保留两个版本。

YAGP 在全部变化文件下载校验成功后，备份将被覆盖或删除的旧文件，再应用修改。备份留在实例 `.yagp-backups/` 供手动恢复，不自动回滚；详细操作见[客户端使用指南](https://github.com/GTNH-UCN/Yet-Another-GTNH-Patcher/blob/main/docs/USAGE.md)。

## 维护与验证

需要 Python 3.12+，仅使用标准库。在仓库根目录运行：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/test_build_manifest.py
python3 scripts/build_manifest.py
python3 scripts/build_manifest.py --check
```

生成命令只读取 `mods/`、`config/`，计算 SHA-256，并原子替换根目录清单；不复制资源、不提交、不推送。`--check` 只读比较已提交清单与当前完整资源，任何文件遗漏、额外条目、大小或摘要不符都会失败。可以使用 `--source <目录>` 验证其他源目录。

已有空目录声明在重新生成时保留，因此从 Git 全新检出后不会丢失 `mods/1.7.10`。添加空目录可以先在本地创建再生成；移除空目录须同时移除本地空目录及清单中的对应声明，再重新生成。含有文件或更深空目录的父目录由安装过程自然建立，不另列冗余声明。

生成器现有 13 项回归测试，包括严格 size 校验及 autocrlf 下的 LF/CRLF/二进制资源字节保真。

维护者应先完成本地测试和 `--check`，再把资源、工具及清单作为一个完整提交推送到 `main`。main 是直接发布入口，推送后的 GitHub Actions 校验不构成发布前门禁。工作流会再次运行相同验证，但不会修复或自动提交不一致的清单。

## 新增、替换与移除 Mod

1. 核对源 JAR 的内部版本、文件名和内容，备份将被替换或移除的原文件；更换版本时从分发目录移除旧版，不能只把新版追加进去。备份不要放进 `mods/` 或 `config/`，否则会被当作资源分发。
2. 将目标文件放入正确的相对目录。子目录中的库、资源及必要空目录应保留，不能把全部文件平铺到 `mods/` 根目录。
3. 重新生成清单并运行 `--check`。审阅 `git diff`，确认删除、新增和 hash 变化符合本次范围，同一 Mod 没有意外保留多个版本。
4. 将资源和清单一起提交、推送 main。上传使用当前机器配置的代理；SSH 远端需要 SSH 的代理设置，Git `http.proxy` 不会自动作用于 SSH。大文件推送期间检查传输大小、速率和停滞情况。
5. 推送后核对远端提交、清单 CI，并从固定提交下载变化文件核对 SHA-256。生成器和 CI 只验证文件一致性，不能替代 Minecraft 中的 Mod 兼容性验证。

本仓库的资源发布不会改变 YAGP 客户端的升级策略。客户端 Release、下载产物验收和 `version.json` 更新由客户端仓库单独管理。
