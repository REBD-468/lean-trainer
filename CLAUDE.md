# CLAUDE.md — 给 Claude Code 的项目说明

本项目在**多台电脑**上用 Claude Code 开发。仓库是唯一的同步渠道：每次会话开始先拉取、读进度；结束前更新进度并推送。

## 会话开始（必做）

1. `git pull --ff-only`（SessionStart hook 会自动执行；失败时手动处理冲突后再继续）
2. 读 `docs/PROGRESS.md`：看“当前状态”“下一步”“设备备注”
3. 跑一次 `pytest -q`，确认在这台机器上是绿的

## 会话结束（必做）

运行 `/handoff`（见 `.claude/commands/handoff.md`），它会：更新 `docs/PROGRESS.md` → 跑测试 → 提交 → 推送。
不要把未提交的改动留在某一台电脑上；做到一半也要提交（可以用 `wip:` 前缀）。

## 硬性约束

- **运行时不得依赖任何大模型或网络服务。** 判题只靠本机 Lean；提示、报错解释、变式题都来自题库数据和规则。Claude 只参与开发和编写题库，不进入最终 app 的执行路径。不要引入 LLM SDK 或 API 调用。
- 零第三方运行时依赖（仅 Python 3.11+ 标准库）；测试依赖 pytest。
- Windows 原生是一等公民：路径用 `pathlib`，子进程用列表参数、不用 `shell=True`，文件读写显式 `encoding="utf-8"`。
- 个人数据（配置、bank.json、progress.json）不进仓库。

## 结构

```
src/lean_trainer/
  cli.py            命令行（init/doctor/import/list/next/start/reset/check/hint/solution/variant/serve/progress/remove-set），只负责打印
  actions.py        命令行与网页共用的操作层（开始/判题/提示/参考证明/变式），返回结构化结果
  web.py            `serve`：本地 HTTP + JSON API（127.0.0.1、一次性令牌、Host 校验、仅 JSON POST）
  data/index.html   网页前端（单文件，无外部依赖，支持深色模式与窄屏）
  config.py         配置查找与生成
  model.py          Problem 数据模型、陈述拆分、共享定义选择
  importers/        lean_annotated.py（格式1）、structured.py（格式2：JSON/YAML）、markdown.py（格式3）
  exporters.py      导出：JSON/YAML（可回导，保留模板）与 lean4game 关卡（参照 GameSkeleton 写法）
  runner.py         调用 `lake env lean`，解析输出与 #print axioms
  judge.py          判题三规则 + 导入校验
  safety.py         导入前的危险写法扫描（不是沙箱）
  errors.py         报错 → 中文解释；规则在 data/errors.toml
  templates.py      模板与变式题：@param/@where、/-{表达式}-/默认值 与 {{表达式}} 渲染（AST 白名单求值）
  project.py        检查 lean_project 是否为依赖 Mathlib 的 Lake 项目
  sysinfo.py        内存、lean 进程等诊断信息（doctor 与超时提示用）
  stmtdiff.py       陈述被改动时定位第一处不同的行和字符，识别 R/ℝ、->/→、全角标点等形近字符并给出输入方法
  bundled.py        定位随程序附带的 problems/、examples/（exe 中在 sys._MEIPASS）
packaging/          PyInstaller 打包（build.py、entry.py）与 CI 冒烟测试配置（smoke_config.py）
.github/workflows/  test.yml（Windows+Ubuntu 单元测试，每次推送）、release.yml（Windows 打包 exe，打 v* 标签自动发布）、
                    lean-integration.yml（真实 Lean + Mathlib 集成测试：手动 / v* 标签 / 每周一）
packaging/real_lean_check.py  集成测试脚本：校验全部参考证明、判题对/错/改题、每道模板题生成变式
  store.py          bank.json / progress.json
problems/core/      自带 58 题（格式1，九层：01–04 原始讲义，05–09 扩充）
examples/           格式3 示例讲义
tests/              pytest；fake_lake.py 模拟 Lean 输出，CI 不需要装 Lean
docs/FORMAT.md      题目格式说明
docs/INSTALL-Windows.md  面向用户的 Windows 图文安装指南（截图在 docs/images/）
docs/PROGRESS.md    开发进度（多设备交接用）
```

## 开发约定

- **本项目的用户是学习者，维护者不是。** 需要验证真实 Lean 行为时，优先让 lean-integration 工作流去跑，不要让维护者手动做练习题。
- 学习者实际踩过的坑（受限模式、R 代替 ℝ、中文标点、忘记保存）要在产品里给出解释：stmtdiff.py、网页“新手须知”、errors.toml。

- 改导入器或判题逻辑时，同步更新 `docs/FORMAT.md` 和测试。
- `problems/core` 里的参考证明**没有在真实 Lean 上验证过**的，要在 PROGRESS.md 的“待验证”里记录；在装有 Lean 的机器上跑 `lean-trainer import problems/core --replace` 验证后更新状态。
- 提交信息用中文或英文均可，前缀：`feat:` `fix:` `docs:` `test:` `problems:` `wip:`。
