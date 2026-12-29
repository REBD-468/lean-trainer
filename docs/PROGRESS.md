# 开发进度（多设备交接）

> 每次会话结束前由 `/handoff` 更新。新会话开始先读这里。

## 当前状态

- 版本：0.7.0（题库扩充到 58 题；网页判题显示进度并可停止）
- 最后更新：2026-12-29 · 设备：cloud（Claude 工作区，未安装 Lean）
- 测试：`pytest` 50 项全部通过（fake_lake 模拟）；真实 Lean 由 lean-integration 工作流覆盖；打包后的二进制在 Linux 上冒烟测试通过（内置题库、变式、YAML、网页、首次使用向导）

## 已完成

- [x] 配置：查找顺序、`init` 生成、自动查找 lake（PATH / ~/.elan/bin）
- [x] 导入器：格式 1（Lean 注释标记，文件本身可编译）、格式 3（Markdown 讲义）
- [x] 导入校验：安全扫描、陈述类型检查、参考证明验证
- [x] 判题三规则：陈述未改、无 error/sorry、`#print axioms` 只含标准公理
- [x] 报错词典 18 条（data/errors.toml，可在数据目录追加 errors.toml 覆盖）
- [x] 分级提示、参考证明（查看会记录）、进度与常见错误统计
- [x] 自带题库 20 题（problems/core 01–04），示例讲义 examples/sample_handout.md
- [x] 题库扩充到 58 题：05 逻辑与量词（9）、06 自然数求和与归纳（7）、07 集合与函数（9）、08 绝对值与不等式（7）、09 数列极限进阶（6）；新增模板题 5.8、6.4、6.5、7.8、8.2、8.4、9.3（共 11 道）。第 9 层沿用与第 3 层文字相同的 seq_limit，导出游戏时只保留一份
- [x] 新增 38 题的参考证明在 lean-integration #2 中全部通过
- [x] 网页判题进度（0.7.0）：activity.py 记录当前操作；runner 后台线程读取输出、等待时检查超时与取消；
      GET /api/activity（阶段、本次 Lean 已运行秒数/上限、Lean 输出行数、变式第几组参数），POST /api/cancel
      （不进串行锁，立即响应），停止时结束整棵进程树，被停止的判题不计入尝试次数；页面显示进度条，超过上限一半变色并提示内存原因
- [x] CI：GitHub Actions 在 Windows + Ubuntu 上跑 pytest
- [x] M1 真机验证（Windows，Lean 4.36.0）：doctor 通过；题库 17 个参考证明全部编译通过（2.3 修正后）
- [x] M2 变式题：templates.py（@param/@where、`/-{表达式}-/默认值` 保持文件可编译、`{{表达式}}`、AST 白名单求值、精确分数）；
      `variant` 命令（随机未用参数 → 本机 Lean 验证参考证明 → 出题）；list 标 ↻ 与变式完成数；progress 统计变式；
      模板题：1.2（系数）、2.3（归纳起点 4..10）、3.3（l/m，m=2..6）、4.5（√(r(r−1)+aₙ) < r）
- [x] M3 网页界面 `lean-trainer serve`：题目列表与进度、题目详情、判题结果与报错解释、分级提示、变式、参考证明、下一题；
      抽出 actions.py 共用操作层（CLI 与网页同一套逻辑）；安全：仅 127.0.0.1、一次性令牌、Host 校验、仅 JSON POST
- [x] Windows 一键脚本 setup.cmd / scripts/setup.ps1：建 GitHub 公开仓库 → 安装 → 配置 → 两项 Lean 诊断（日志在 logs/）

## 待验证

真实 Lean 相关的验证由 lean-integration 工作流自动完成（手动触发）：导入并校验全部参考证明、判题四种情况、
每道模板题生成变式、`#print axioms` 与报错格式解析、未被报错词典解释的报错清单。以前列在这里的
“参考证明实测”“axioms 输出格式”“带错误码的报错格式”等条目都已被它覆盖。

- [x] lean-integration #1（2026-12-29）：原 20 题全部通过，用时约 4.5 分钟
- [x] lean-integration #2（2026-12-29）：扩充后的 58 题全部通过（新增 38 题的参考证明一次通过）
- [ ] 每次改动题库或 runner/judge 后：手动运行一次 lean-integration
- [ ] 网页判题进度与“停止”（0.7.0）：已有 fake_lake 测试和截图检查；Windows 上停止时 taskkill /T 结束 lean.exe，
      下次在 Windows 上用网页判题时顺便确认任务管理器里没有残留的 lean.exe
- [ ] （发布后）在 DELL 机下载新版 exe 双击走一遍首次使用向导
- [ ] （可选，用到时再验证）M4：`export --format game` 的结果放进 GameSkeleton 后 `lake build` 通过
- [ ] （可选）在 Windows 上实跑 setup.cmd

## 下一步（路线图）

- [ ] M1.1 根据真机验证结果修题库与解析器
- [x] M2 变式题（见“已完成”）
- [ ] M2.1 给更多题加模板；考虑“批量预生成并缓存变式”以减少等待
- [x] M3 本地网页界面（见“已完成”）
- [x] M3.1 网页显示练习文件内容（带行号），判题后高亮出错行，点报错位置跳转；从 VS Code 切回页面自动刷新
- [x] 诊断：doctor 显示内存总量/可用量、正在运行的 lean 进程数与占用、import Mathlib 实际耗时；判题结果显示用时；超时提示附带当前资源状况
- [x] 判题进度显示与停止按钮（0.7.0）
- [x] 真实 Lean 集成测试：packaging/real_lean_check.py + lean-integration.yml（doctor、导入并校验全部参考证明、判题 sorry/写错/改题/正确、每道模板题生成变式、未解释报错清单）（0.6.0）
- [x] 陈述被改动时指出第一处不同的行与字符，形近字符给出输入方法（stmtdiff.py），网页高亮该行（0.6.0）
- [x] 网页“新手须知”：做题流程、VS Code 信任文件夹、完成标准、符号输入表、常见错误；首次打开自动显示（0.6.0）
- [x] 练习文件开头的说明改用模块文档注释 `/-!`，避免 math 模板项目的 linter.style.header 警告（0.5.2）
- [x] 网页“上一题”按钮：按左侧列表顺序（含变式）切换查看，不改动进度；第一题时禁用（0.5.1）
- [x] M5 打包：PyInstaller 单文件（packaging/build.py），内置 problems/ 与 examples/；`import --builtin`；
      双击 exe 进入 quickstart 向导（配置 Lean 项目 → 导入内置题库 → 打开网页，出错时保留窗口）；
      release.yml 在 windows-latest 测试、打包、冒烟测试，打 v* 标签自动发布 Release；docs/INSTALL-Windows.md 图文指南
- [x] M4 格式 2（JSON/YAML 导入，YAML 依赖可选的 pyyaml）；`export --format json|yaml`（回导逐字段一致，有测试）；
      `export --format game` 生成 lean4game 的 Game.lean / Game/（世界按大编号分组并用 Dependency 串联，Hint 分级，Defs、TacticDoc、导出说明）
- [x] M4（见“已完成”）
- [x] M5（见“已完成”）
- [ ] 后续想法：exe 数字签名（避免 SmartScreen 提示）；网页里内置首次配置页面；更多题集

## 设备备注

| 设备 | 系统 | Lean 项目路径 | 备注 |
|---|---|---|---|
| cloud | Linux | — | 无法下载 Lean 工具链，只能跑 fake_lake 测试 |
| Windows 台式机 | Windows | 待确认（D:\\lean 下的 Mathlib 项目） | Lean 4.36.0，elan 在 ~/.elan/bin |

## 决策记录

- 2026-12-29：维护者不是学习者；真实 Lean 验证改由 lean-integration 工作流自动完成，不再请维护者手动做题。

- 2026-12-20：lean4game 导出参照 hhu-adam/GameSkeleton（2026-12 克隆）与 lean4game 文档；只导出有校验通过参考证明的题（lean4game 需要示范证明）；Hint 中 `{` 转义为 `\{`。
- 2026-12-20：判题超时排查：DELL 机 doctor 显示 16 GB 内存、Mathlib 加载 11 秒，单独运行正常；超时归因于与 VS Code 同时加载 + 旧版本残留 lean 进程。

- 2026-12-18：网页界面不内嵌编辑器，证明仍在 VS Code 写（Infoview 无可替代）；网页负责出题/判题/提示/变式。服务只绑 127.0.0.1，POST 需一次性令牌且仅收 JSON，并校验 Host 防 DNS rebinding。

- 2026-12-18：变式题的正确性由“该参数下参考证明在本机 Lean 编译通过”保证，不做符号推理；没有通过校验的参考证明的模板题不生成变式。
- 2026-12-18：代码里的参数用 `/-{表达式}-/默认值`（Lean 行内注释）而非 `{{}}`，使模板题文件仍可直接编译；导入时核对默认值一致。

- 2026-12-18：真机首跑发现 lean_project 指向了 Lake 项目的上级目录，导致 20 题全部报 `unknown module prefix 'Mathlib'`。
  对策：新增 project.py 检查 lakefile / Mathlib 依赖 / .lake/packages/mathlib；init 拒绝非 Lake 目录并列出子目录中的候选项目；
  doctor 先做静态检查；import 遇到环境类错误立即中止；setup.ps1 在 doctor 失败时跳过导入。

- 2026-12-18：运行时完全离线，不接入大模型；Claude 只用于开发与编题。
- 2026-12-18：格式 1 改为“题目块内直接写完整证明，sorry 表示无参考证明”，让题目文件本身可编译；`@solution` 块保留兼容。
- 2026-12-18：判题防篡改用“陈述文本比对 + #print axioms”，不依赖 REPL，Windows 上最稳。
