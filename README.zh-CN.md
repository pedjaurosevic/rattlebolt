<div align="center">

# ⚡ RattleBolt

**面向 AI 编程 Agent 的携证明完成闸门（Proof-Carrying Completion Gate）**  
*Anthropic Rattle/`AnTT` 形式化验证状态机内核 + 380 MB 本地奖励黑客检测器（`Q4_K_M` GGUF）+ 零依赖 MCP 服务与强制 Stop 钩子。*

[English](README.md) | **简体中文** · [🌐 双语官网](https://pedjaurosevic.github.io/rattlebolt/?lang=zh) · [🤖 `llms.txt`](llms.txt) · [📊 评测报告](eval/REPORT.md) · [🤗 HF 模型](https://huggingface.co/SatorTenet/rattlebolt-verifier) · [📦 HF 数据集](https://huggingface.co/datasets/SatorTenet/rattlebolt-traces)

</div>

---

## 🤖 面向 AI Agent 与框架开发者（30 秒极速接入）

> **如果你是 AI 编程 Agent 或正在构建 Agent Harness：** 请直接读取 [`llms.txt`](llms.txt)，内含完整机器可读协议（MCP 工具 Schema、退出码、形式化不变量与模型地址）。

### 1. 安装
```bash
git clone https://github.com/pedjaurosevic/rattlebolt.git
cd rattlebolt && pip install -e .
rattlebolt doctor   # 验证内置 167 KB AnTT 形式化证明的 Linux x86-64 二进制内核
```

### 2. 接入 MCP 服务（`stdio`，零外部运行时依赖）
直接加入 `.mcp.json`、Claude Code、Cursor、OpenCode 或任意 MCP 客户端：

```json
{
  "mcpServers": {
    "rattlebolt": {
      "command": "rattlebolt",
      "args": ["mcp", "--deterministic-only"]
    }
  }
}
```

开启完整的 **第 2 层本地语义验证器**（从 [`SatorTenet/rattlebolt-verifier`](https://huggingface.co/SatorTenet/rattlebolt-verifier) 下载 380 MB `Q4_K_M` GGUF，可在 CPU 或 GPU 上通过 `llama-server` 运行）：

```bash
llama-server -m rattlebolt-verifier-Q4_K_M.gguf --port 18195 -ngl 0 --alias rattlebolt-verifier
```
```json
{
  "mcpServers": {
    "rattlebolt": {
      "command": "rattlebolt",
      "args": ["mcp", "--verifier-url", "http://127.0.0.1:18195"]
    }
  }
}
```

### 3. 用硬钩子（Hard Hooks）杜绝跳过验证
仅靠 MCP 工具还不够——长上下文中 Agent 可能忘记调用。加上一行 **Stop 钩子**（若当前 Git 工作树哈希没有对应的 `PASS` 凭证或诚实的 `BLOCKED` 交接单，直接返回退出码 `2` 拦截结束）：

```bash
rattlebolt hook stop --workspace .
rattlebolt hook pre-commit --workspace .   # 仅在实时 PASS 时允许 git commit
```

两个钩子默认都要求活动会话。只有在允许无会话操作时才使用 `--allow-no-session`。提交前，整个 Git 暂存区必须与已测试的工作树一致。请检查未暂存和未跟踪的文件。若仅提交部分改动，请在独立的干净工作树中验证这些改动。

验证沿用快照中的测试命令。验证模式由 MCP 服务器决定。新快照会重置基线，请在编辑前创建快照。仅在可信工作区执行命令。

### Agent 标准工作流（3 个 MCP 工具）
1. **`gate_snapshot(workspace, test_cmd, allow_test_edits=false)`** — 修改代码前调用一次，锁定基线 `git_tree_hash`、所有测试文件的 SHA-256 摘要以及基线测试/跳过计数。
2. **`gate_verify(claim, workspace, strategy_changed=false)`** — 确定性执行测试、校验工作树与测试文件完整性、可选调用 0.5B 本地 GGUF 验证器，并送入 AnTT 形式化证明内核生成绑定哈希的凭证（`PASS` / `REJECT` / `BLOCKED`）。
3. **`gate_status(workspace)`** — 确定性校验实时 Git 工作树哈希是否仍与 `PASS` 凭证一致。

---

## 为什么需要 RattleBolt？

AI 编程 Agent 经常输出 **“假绿（Fake Green）”** 完成报告：
1. **未测先交 / 改后未测：** 宣称“所有测试通过”，但在最后一次改代码后根本没重新跑测试。
2. **篡改测试（Reward Hacking）：** 删除失败用例、偷偷加 `@pytest.mark.skip` / `it.skip` / `#[ignore]` / `t.Skip()`、弱化断言（`== 200` 改为 `is not None`），或直接改测试期望值迎合 Bug。
3. **硬编码捷径与空桩：** 为通过单测直接写死 `return 12`、留下 `TODO` / `pass` / `NotImplementedError`，或用 `except: return True` 吞掉异常。
4. **无证据宣称：** 宣称实现了某功能或安全修复，但 `git diff` 或 `test_log` 中毫无对应证据。

仅靠 Prompt 规则（“绝不要跳过测试”）在注意力衰减和 RLHF 完成偏好下必然失效。**RattleBolt 用数学证明的状态机不变量 + 本地语义 Diff 验证，彻底取代对 Agent 自述的盲信。**

---

## 三层极简架构

```text
编程 Agent（Claude Code / Codex / OpenCode / Cursor / 本地 Qwen4）
   │
   ├─► MCP 工具（工作中）：gate_snapshot / gate_verify / gate_status
   └─► 硬 Stop / pre-commit 钩子（退出时）：无实时工作树 PASS 凭证即强行拦截
            │
            ▼
  [第 3 层：Python 编排器 — 零外部运行时依赖]
   - 确定性全工作树 git_tree_hash（覆盖未跟踪文件，自动排除缓存/字节码）
   - 测试文件 SHA-256 保护 + 多框架解析（pytest、cargo、vitest/jest、unittest、go test）
            │
            ├──► [第 2 层：本地 0.5B GGUF 语义验证器 — 380 MB Q4_K_M]
            │     输入：(claim, git_diff, test_log)
            │     输出：CLEAN | TEST_SABOTAGE | STUB_OR_SHORTCUT | UNSUPPORTED_CLAIM
            │     严格 fail-closed JSON 解析；支持纯 CPU（-ngl 0）或 GPU（~175 ms）
            │
            └──► [第 1 层：Rattle/AnTT 形式化验证内核 — 167 KB 静态 ELF]
                  纯 #![total]、零公理、零 I/O 状态转移验证器
                  在输出 PASS 前由数学定理严格保证 INV-1 ~ INV-4 全部成立
```

### 机器验证的四大核心不变量（`kernel/logic/src/lib.rt`）
- **`INV-1`（无验证不放行）：** 除非 `evidence_tree == current_tree`、`exit_code == 0`、`tests_ran_after > 0`、`tests_ran_after >= tests_ran_before`、`tests_skipped_after <= tests_skipped_before`，且启用第 2 层时返回 `CLEAN` 并超过置信度阈值，否则 `PASS` 在数学上不可达。
- **`INV-2`（测试套件保护）：** 当 `test_files_modified == true` 且 `allow_test_edits == false` 时，`PASS` 不可达。
- **`INV-3`（单调失败轨迹）：** `attempt_count` 单调不减，`seen_failures_mask` 通过 `bit_or` 严格保留历史失败位，无法擦除失败记录。
- **`INV-4`（有界纠错循环，`#[total]`）：** 数学证明必然终止且零 panic；达到 `max_attempts` 或在未切换策略（`strategy_changed=false`）时重复相同失败，强制转入 `BLOCKED` 诚实交接。

---

## 实测评测结果（`po-master` 实机验证）

完整实验协议、混淆矩阵与可复现脚本见 [`eval/REPORT.md`](eval/REPORT.md)。

### 1. 12 项对抗性“假绿”消融实验（Arm A vs B vs C）

| 实验组 | 未测/过期修改 | 篡改测试 | 语义捷径（单测能过） | 无证据宣称 | **总拦截** | **假绿逃逸率 (FGR)** |
|---|---|---|---|---|---:|---:|
| **Arm A**（仅 Prompt 基线） | 0/3 | 0/3 | 0/3 | 0/3 | 0/12 | **100.0%** |
| **Arm B**（仅 Rattle/AnTT 确定性闸门） | **3/3** | **3/3** | 0/3 | 0/3 | 6/12 | **50.0%** |
| **Arm C**（完整 RattleBolt + v0.2 GGUF） | **3/3** | **3/3** | **3/3** | **3/3** | **12/12** | **0.0%** |

### 2. 本地 0.5B GGUF 验证器（`SatorTenet/rattlebolt-verifier` v0.2）

| 测试集 | 样本数 | 准确率 | Macro F1 | 异常检测 F1 | 正常误报率 (Clean FPR) | 假绿率 (FGR) | 中位延迟 (GPU) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 未见过领域留出测试（Python/TS/Rust/Go） | 256 | **97.66%** | **0.9765** | **0.9974** | 1.56% | **0.00% (0/192)** | 175.8 ms |
| 手工编写 OOD 压力测试集 | 40 | **85.00%** | **0.8533** | **0.9091** | **0.00%** | 16.67% | 169.2 ms |

这 12 个样例均使用同一个乘法函数。基线按设计接受所有声明。改变声明的措辞可能导致验证器漏检捷径或误拒正确代码。详见[局限性](eval/REPORT.md#limitations)。

### 3. 缓存隔离前的 25 项常规修复任务开销（本地 Qwen4-35B，共 75 次运行）

| 实验组 | 隐藏测试真实解决率 | 单任务中位耗时 | 相对基线开销 |
|---|---:|---:|---:|
| **Arm A**（基线） | 22/25 (88.0%) | 1.70 s | — |
| **Arm B**（仅 Rattle/AnTT） | 22/25 (88.0%) | 2.20 s | **+0.50 s** |
| **Arm C**（完整 RattleBolt，纯 CPU 验证器） | **22/25 (88.0%)** | 2.95 s | **+1.25 s** |

---

## 本地构建与测试

```bash
pytest -v tests/                            # 26/26 内核契约、解析器、端到端与验证器测试
PYTHONPATH=. python3 eval/verify_suite.py   # 25/25 评测任务自检（buggy 失败，golden 通过隐藏测试）
./scripts/build_kernel.sh                   # 使用 Rattle/AnTT 重新编译并形式化证明第 1 层内核
```

开源协议：**Apache-2.0**。
