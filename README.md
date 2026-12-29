# lean-trainer

离线的 Lean 4 数学形式化练习器。出题、用**你电脑上的 Lean** 判题、分级提示、记录进度。

- **运行时不需要任何大模型**：判题由 Lean 编译器完成，提示和报错解释来自预先写好的题库与规则。
- **自己指定 Lean 位置**：在配置里写明 Lake 项目和 `lake` 可执行文件路径。
- **可导入题目**：Lean 脚本（格式 1）或 Markdown 讲义（格式 3），导入时自动用 Lean 校验。
- **Windows 原生可用**：纯 Python 标准库，零第三方依赖。

自带 58 道题，分九层：基础陈述 → 不等式与归纳 → 数列极限 → 导数压轴 → 逻辑与量词 → 自然数、求和与归纳 → 集合与函数 → 绝对值与不等式 → 数列极限进阶。其中 11 道是可生成变式的模板题。完全没接触过 Lean 的话，建议从第五层（逻辑与量词）开始。

## 下载即用（Windows）

到 [Releases](https://github.com/REBD-468/lean-trainer/releases) 下载 `lean-trainer.exe`，双击运行：第一次会问你的 Lean 项目在哪，然后自动导入内置题库、打开练习网页。不需要安装 Python。

**从零开始的图文指南：[docs/INSTALL-Windows.md](docs/INSTALL-Windows.md)**（安装 Git、elan、VS Code、创建 Mathlib 项目、开始练习、常见问题）。

![练习页面](docs/images/web-check-failed.png)

## 准备（从源码安装）

1. **Python 3.11+**
2. **Lean 4 + Mathlib 项目**（Windows 上在 PowerShell 中操作）：
   - 安装 elan：参见 https://lean-lang.org/install/
   - 新建一个带 Mathlib 的项目并下载编译缓存：
     ```
     lake new practice math
     cd practice
     lake exe cache get
     lake build
     ```
3. **VS Code + lean4 插件**（写证明时看实时目标，强烈推荐）

## 一键初始化（Windows）

在项目根目录运行（`C:/lean/practice` 换成你的 Lean 项目路径）：

```
setup.cmd C:/lean/practice
```

脚本依次执行：

1. **创建 GitHub 公开仓库并推送**（需要 [GitHub CLI](https://cli.github.com/)；未登录会引导 `gh auth login`）
2. 检查 Python 3.11+，`pip install -e .`
3. 生成配置（可加 `-Lake C:/Users/你/.elan/bin/lake.exe` 指定 lake）
4. **Lean 诊断一**：`lean-trainer doctor` → `logs/doctor.log`
5. **Lean 诊断二**：导入并用真机 Lean 校验自带题库 → `logs/import.log`

可选参数：`-RepoName 名字`（默认 lean-trainer）、`-SkipGitHub`（只重跑诊断）、`-SkipDiagnostics`。
也可以直接用 PowerShell：`powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -LeanProject C:/lean/practice`

## 手动安装

```
git clone https://github.com/<你的用户名>/lean-trainer.git
cd lean-trainer
pip install -e .
```

## 快速开始

```
lean-trainer init --lean-project C:/lean/practice     # 生成配置（可加 --lake 指定 lake.exe）
lean-trainer doctor                                   # 检查 lake / Lean / Mathlib
lean-trainer import --builtin                         # 导入自带题库（会逐题用 Lean 校验）
lean-trainer next                                     # 生成下一题的练习文件并用 VS Code 打开
lean-trainer check                                    # 写完证明后判题
lean-trainer hint                                     # 卡住了：逐级显示提示 L1 → L2 → L3
lean-trainer progress                                 # 查看进度与常犯错误
```

### 网页界面

```
lean-trainer serve              # 浏览器自动打开 http://127.0.0.1:8765/
```

左边是题目列表和进度，右边是题目、练习文件内容（判题后高亮出错行，点报错位置可跳转）、判题结果（含中文报错解释与用时）、分级提示、变式和参考证明。证明仍然在 VS Code 里写，点“在 VS Code 中打开”即可。
判题或生成变式时，页面会显示 Lean 已运行的时间和离超时上限还有多远，可以随时点“停止”（会结束本次启动的 Lean 进程，这次不计入尝试次数）。

网页只监听本机 127.0.0.1，每次启动生成一次性令牌，其他网页无法借你的浏览器调用本机 Lean。命令行和网页可以同时用，数据是同一份。

其他命令：`serve`（网页界面）、`list`、`start <编号>`、`reset`（重新生成练习文件）、`solution`（看参考证明，会记录）、`remove-set <题集>`。

### 变式题

`list` 里标 ↻ 的是模板题，可以换一组参数反复练：

```
lean-trainer variant 1.2        # 例如生成“存在实数 x，使得 9x + 4 = 18”
```

变式题的参考证明会先在你的 Lean 上编译通过才出题，保证题目成立。题目格式见 [docs/FORMAT.md](docs/FORMAT.md#模板与变式题两种格式通用)。

## 判题规则

三条全部满足才算通过：

1. 陈述未被修改（练习文件里 `:= by` 之前的内容与题库一致）；
2. 编译没有 error，也没有 `declaration uses 'sorry'`；
3. `#print axioms` 只含标准公理（`propext`、`Classical.choice`、`Quot.sound`），不含 `sorryAx`。

## 配置

见 [config.example.toml](config.example.toml)。查找顺序：`--config` 参数 → 环境变量 `LEAN_TRAINER_CONFIG` → 当前目录 `lean-trainer.toml` → 用户数据目录（Windows：`%APPDATA%/lean-trainer/config.toml`）。

想在多台电脑之间同步**练习进度**，把 `data_dir` 指向 OneDrive / 坚果云等同步盘即可（题库 `bank.json` 和进度 `progress.json` 都在里面）。

## 编写与导入题目

三种格式，详见 [docs/FORMAT.md](docs/FORMAT.md)：

- **格式 1：Lean 脚本 + 注释标记**。文件本身就是能编译的 Lean，写题时可以在 VS Code 里实时检查。参考 `problems/core/`。
- **格式 2：JSON / YAML**。适合用脚本批量生成或修改（YAML 需要 `pip install pyyaml`）。
- **格式 3：Markdown 讲义**。`### 2.3 标题 ★★` 加 ```lean 代码块即可。参考 `examples/sample_handout.md`。

```
lean-trainer import 我的题目.lean --set 第二章
lean-trainer import 讲义.md
lean-trainer import 某个目录/          # 递归导入 .lean 和 .md
```

### 导出

```
lean-trainer export --format json --set core -o core.json   # 导出题库，改完可再导入
lean-trainer export --format game -o my_game                # 导出成 lean4game 关卡
```

导出成 lean4game 后，按 `my_game/LEAN_TRAINER_EXPORT.md` 的步骤放进官方模板 GameSkeleton，就是一个可以在浏览器里闯关的游戏。

### ⚠ 安全提醒

Lean 文件在**编译时就能执行代码**（例如 `#eval` 读写文件、启动程序）。导入别人的题目脚本等于在你电脑上运行别人的代码。导入器会拦截 `#eval`、`run_cmd`、`IO.`、`axiom` 等明显写法（需要 `--allow-unsafe` 才放行），但这**不是沙箱**。来源不明的脚本请先打开看一遍。

## 发布 exe（维护者）

exe 由 GitHub Actions 在 Windows 上打包（`.github/workflows/release.yml`）：

```
git tag v0.5.0
git push origin v0.5.0
```

推送版本标签后会自动跑测试、打包、冒烟测试，并创建 Release 附上 `lean-trainer.exe`。也可以在 Actions 页面手动运行 release 工作流，从该次运行的 Artifacts 下载。
本地打包：`pip install pyinstaller`，然后 `python packaging/build.py`（只能打出当前系统的可执行文件）。

## 开发

```
pip install -e ".[dev]"
pytest
```

测试用 `tests/fake_lake.py` 模拟 Lean 的输出格式，不需要安装 Lean。开发进度与路线图见 [docs/PROGRESS.md](docs/PROGRESS.md)。

## 许可

MIT
