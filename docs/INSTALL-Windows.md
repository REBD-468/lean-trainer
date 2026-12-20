# Windows 安装与使用指南

从零开始，在 Windows 上装好 Lean 4 + Mathlib，并用 lean-trainer 开始练习。全程大约 30–60 分钟，其中大部分时间在下载 Mathlib。

> 本文的命令都在 **PowerShell** 里运行（开始菜单搜索 “PowerShell”）。每装完一个工具，**关掉 PowerShell 再重新打开**，新装的命令才会生效。

---

## 第 1 步：安装 Git

```
winget install --id Git.Git -e
```

装完重新打开 PowerShell，运行 `git --version`，能看到版本号就好。

## 第 2 步：安装 elan（Lean 的安装器）

```
curl.exe -O --location https://elan.lean-lang.org/elan-init.ps1
powershell -ExecutionPolicy Bypass -f elan-init.ps1
del elan-init.ps1
```

安装过程中问选项时输入 `1`（默认安装）。装完重新打开 PowerShell，运行 `elan --version` 确认。

> ⚠ 第一行必须写 `curl.exe`。在 PowerShell 里单写 `curl` 调用的是 PowerShell 自己的 `Invoke-WebRequest`，不认识这些参数，文件下载不下来，第二行就会报 “elan-init.ps1 不存在”。

## 第 3 步：安装 VS Code 和 Lean 4 插件

```
winget install --id Microsoft.VisualStudioCode -e
```

打开 VS Code，按 `Ctrl+Shift+X`，搜索 `lean4`，安装发布者为 **leanprover** 的插件。

> lean-trainer 的“在 VS Code 中打开”按钮依赖 `code` 命令。用 winget 安装会自动加入 PATH；手动安装时请勾选 “添加到 PATH”。

## 第 4 步：创建带 Mathlib 的 Lean 项目

练习文件都会放在这个项目里。路径请用**英文、不带空格**，例如 `C:\lean\practice`：

```
mkdir C:\lean
cd C:\lean
lake +leanprover-community/mathlib4:lean-toolchain new practice math
cd practice
lake exe cache get
lake build
```

- `lake ... new practice math`：用 Mathlib 当前对应的 Lean 版本，按 math 模板新建 `practice` 项目。
- `lake exe cache get`：下载 Mathlib 的预编译缓存（几个 GB）。**这一步很重要**，否则 `lake build` 会从头编译 Mathlib，要好几个小时。
- `lake build`：编译项目。有缓存时只需几十秒到几分钟。如果看到 `[123/5000]` 这样不断增长的进度，说明缓存没下好：按 `Ctrl+C`，重新运行 `lake exe cache get`。

---

## 第 5 步：安装 lean-trainer

两种方式，任选其一。

### 方式 A：下载 exe（推荐，不需要 Python）

1. 打开 https://github.com/REBD-468/lean-trainer/releases ，下载最新版本的 `lean-trainer.exe`，放到任意文件夹，例如 `C:\lean\lean-trainer.exe`。
2. 双击运行。第一次会问 Lean 项目的位置，把第 4 步的 `practice` 文件夹拖进窗口再按回车：

```
lean-trainer 0.5.0 · 离线 Lean 4 练习器

第一次使用，需要告诉我你的 Lean 项目在哪里。
它是用 `lake new 名字 math` 创建的文件夹，里面有 lakefile.toml 和 .lake 文件夹。
可以把文件夹从资源管理器拖进这个窗口，再按回车。

Lean 项目路径：C:\lean\practice
✓ 已保存配置：C:\Users\you\AppData\Roaming\lean-trainer\config.toml

正在导入内置题库（先跳过 Lean 校验，几秒就好）…
导入完成：新增/更新 20，跳过 0，失败 0。题库共 20 题。

lean-trainer 网页界面已启动：http://127.0.0.1:8765/
```

浏览器会自动打开练习页面。以后每次双击都直接打开页面；**练习期间不要关掉这个黑色窗口**，关掉就停止了。

> 如果填成了上一级目录（比如 `C:\lean`），程序会列出它下面找到的 Lean 项目，照着填即可。

> Windows 可能提示“Windows 已保护你的电脑”：这是因为 exe 没有数字签名。点“更多信息 → 仍要运行”。个别杀毒软件也可能误报，可以把它加入信任列表，或改用方式 B。

### 方式 B：从源码安装（需要 Python 3.11+）

```
winget install --id Python.Python.3.13 -e
git clone https://github.com/REBD-468/lean-trainer.git
cd lean-trainer
setup.cmd C:/lean/practice -SkipGitHub
```

`setup.cmd` 会安装练习器、写好配置、运行诊断并导入题库（每题用本机 Lean 校验，需要几分钟）。完成后运行 `lean-trainer serve` 打开网页。

---

## 第 6 步：开始练习

![题目页面](images/web-problem.png)

1. 左边选一道题（或点右上角“下一题”）。
2. 点 **在 VS Code 中打开**，在 VS Code 里把 `sorry` 换成你的证明。右侧 Infoview 会实时显示当前目标（`⊢` 后面是要证的）。**等 Infoview 显示出目标、Lean 加载完成后再判题**。
3. 保存文件，回到网页点 **判题**。

判题失败时，会列出 Lean 的报错和中文解释，并在练习文件里标出出错的行；点报错里的“第 X 行”可以跳过去：

![判题失败时的页面](images/web-check-failed.png)

卡住时点 **提示**，提示分三级，一次多给一级。实在不会可以看 **参考证明**（会记录在进度里）。

标有 ↻ 的题可以 **换一组参数** 再练一遍。新题的参考证明会先在你的 Lean 上编译通过才出题，保证题目成立：

![变式题](images/web-variant.png)

---

## 常见问题

**判题很慢或超时**

运行诊断：

```
lean-trainer doctor
```

它会显示内存大小、正在运行的 Lean 进程，以及加载 Mathlib 实际花了几秒。正常情况下几秒到几十秒。如果慢：

- 先等 VS Code 里 Lean 加载完再判题。两边同时加载 Mathlib 会占用大量内存。
- 在任务管理器里结束残留的 `lean.exe`。
- 杀毒软件实时扫描 `.lake` 文件夹也会拖慢加载，可以把 Lean 项目文件夹加入排除列表。
- 仍然不够时，在配置文件里调大 `timeout_sec`。

**`lean-trainer doctor` 说“不是 Lake 项目”**

配置里的路径要指向含有 `lakefile.toml` 的那个文件夹本身，不是它的上一级。doctor 会列出找到的候选路径，然后运行：

```
lean-trainer init --lean-project C:/lean/practice --force
```

**用本机 Lean 校验全部参考证明**

exe 第一次导入题库时跳过了 Lean 校验，以便快速开始。有空时运行一次（需要几分钟）：

```
lean-trainer import --builtin --replace
```

**数据存在哪里？怎么在几台电脑间同步练习进度？**

配置、题库和进度都在 `%APPDATA%\lean-trainer`。在配置文件里把 `data_dir` 指向 OneDrive / 坚果云等同步盘中的文件夹，几台电脑就会共用同一份题库和进度。

**命令行用法**

网页能做的事命令行都能做：`lean-trainer next`、`check`、`hint`、`variant`、`progress`、`list` 等。运行 `lean-trainer --help` 查看全部命令。用 exe 时，在 exe 所在文件夹打开 PowerShell，写成 `.\lean-trainer.exe next`。
