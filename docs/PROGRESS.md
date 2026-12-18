# 开发进度（多设备交接）

> 每次会话结束前由 `/handoff` 更新。新会话开始先读这里。

## 当前状态

- 版本：0.1.0（M1：命令行练习器）
- 最后更新：2026-12-18 · 设备：cloud（Claude 工作区，未安装 Lean）
- 测试：`pytest` 10 项全部通过（使用 fake_lake 模拟）

## 已完成

- [x] 配置：查找顺序、`init` 生成、自动查找 lake（PATH / ~/.elan/bin）
- [x] 导入器：格式 1（Lean 注释标记，文件本身可编译）、格式 3（Markdown 讲义）
- [x] 导入校验：安全扫描、陈述类型检查、参考证明验证
- [x] 判题三规则：陈述未改、无 error/sorry、`#print axioms` 只含标准公理
- [x] 报错词典 18 条（data/errors.toml，可在数据目录追加 errors.toml 覆盖）
- [x] 分级提示、参考证明（查看会记录）、进度与常见错误统计
- [x] 自带题库 20 题（problems/core），示例讲义 examples/sample_handout.md
- [x] CI：GitHub Actions 在 Windows + Ubuntu 上跑 pytest
- [x] Windows 一键脚本 setup.cmd / scripts/setup.ps1：建 GitHub 公开仓库 → 安装 → 配置 → 两项 Lean 诊断（日志在 logs/）

## 待验证（需要装有 Lean + Mathlib 的机器）

- [ ] 在 Windows 上实跑 setup.cmd（脚本未在真实 PowerShell 中执行过）
- [ ] `lean-trainer doctor` 在 Windows 原生环境跑通
- [ ] `lean-trainer import problems/core` 实测：记录哪些参考证明未通过，修正后改为 solution_ok
  - 不确定度较高：1.5（`Real.sqrt_le_iff` 名称）、4.1（`simpa` 形式）、4.2（`convert` 后的整理）、4.3（`div_pos_iff_of_pos_right`）、3.5（最后的 `field_simp`）
- [ ] 确认真实 Lean 的 `#print axioms` 输出格式与 runner 的正则一致（含换行折行情况）
- [ ] 确认带错误码的报错格式 `error(lean.xxx):` 能被正确解析

## 下一步（路线图）

- [ ] M1.1 根据真机验证结果修题库与解析器
- [ ] M2 变式题：题目模板 `{{a}}` + `@param a 2..9`，生成后先用参考证明在本机 Lean 跑通再出题
- [ ] M3 本地网页界面（可选）：题目列表 / 进度面板，编辑仍在 VS Code
- [ ] M4 YAML/JSON 导入格式；导出为 lean4game 关卡（可选）
- [ ] M5 打包：`pipx install` / 单文件可执行；Windows 安装说明配截图

## 设备备注

| 设备 | 系统 | Lean 项目路径 | 备注 |
|---|---|---|---|
| cloud | Linux | — | 无法下载 Lean 工具链，只能跑 fake_lake 测试 |

## 决策记录

- 2026-12-18：运行时完全离线，不接入大模型；Claude 只用于开发与编题。
- 2026-12-18：格式 1 改为“题目块内直接写完整证明，sorry 表示无参考证明”，让题目文件本身可编译；`@solution` 块保留兼容。
- 2026-12-18：判题防篡改用“陈述文本比对 + #print axioms”，不依赖 REPL，Windows 上最稳。
