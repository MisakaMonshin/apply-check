# `apply-check` · 校招志愿核对助手

[在线交互演示](https://misakamonshin.github.io/apply-check/)

![apply-check 首屏预览](docs/preview.png)

> **数据声明**：本仓库中的全部岗位描述、候选人事实、三路预测快照与投递漏斗事件均为**合成数据（`synthetic_fixture`）**，仅用于 AI 产品经理、测试开发与数据分析校招面试演示，不代表真实招聘结论、真实用户访谈结果或真实模型表现。

**同时申请多家公司且志愿名额受限时，应届生容易把「优先」看成「必须」、漏看撤回是否恢复名额，或把个人偏好和企业硬条件混在一起误删可投岗位。**  
本人设计并实现了零外部运行时依赖的 `apply-check`：通过原文引用精确高亮、确定性资格与偏好隔离规则、保守批次名额区间、三路离线评测与 SQLite 漏斗专题，把每条投递判断都落到可核查的证据上。

- **离线交互原型**：保留同目录的 `tokens.css`，直接双击打开 `site/index.html`（零网络请求、零外部字体/CDN）。
- **验证入口**：`python -B -m unittest discover -s tests -p "test_*.py" -v` 与 `python -B -m apply_check.cli all --data-dir data --out site/index.html`。

## 30 秒演示脚本

1. 打开 `site/index.html`，默认停留在 **「30秒演示 & 核对工作台」**。
2. 顶部并排展示两条合成岗位原文：左侧「**有相关实习经历者优先**」，右侧「**必须有相关实习经历**」。
3. 默认「有相关实习经历」为 **无（`false`）**：左侧为 **✓ 符合**（加分项不剔除），右侧为 **✗ 不符合**。
4. 将该事实切换为 **未填写（`unknown`）**：左侧仍为 **✓ 符合**，右侧变为 **? 待补充**（绝不隐藏）。
5. 切换个人偏好降权标签（如「加班多」）：仅卡片排序与个人偏好说明变化，企业资格徽章与条目分类保持逐值不变。
6. 点击任意要求文本在 `#quote-viewer` 中高亮 `<mark>` 原文片段；点击「纠错」在硬条件 / 加分项间切换并写入 `#override-log`。
7. 在 `#quota-simulator` 中切换撤回规则：为 `unknown` 时输出保守区间 `[0, 1]` 并展示固定提示「撤回能否恢复名额原文未写清，请核实该批次规则」。

## 三路离线评测（`holdout` 冻结验收集，合成夹具）

`dev`（8 条）与 `holdout`（12 条）按 `company_group` 与 `template_family` **严格零重叠隔离**。所有比率同时汇报分子与分母：

| 指标 | 门槛 | `rule_only` | `llm_only` | `llm_plus_rule` |
|---|---|---|---|---|
| 样本数 | — | 12 | 12 | 12 |
| `false_exclusion_rate` | `== 0` | `0.0% (0/12)` | `25.0% (3/12)` | `0.0% (0/12)` |
| `missed_hard_req_count` | `== 0` | `6` | `2` | `0` |
| `needs_verification_rate` | `<= 25.0%` | `0.0% (0/12)` | `16.7% (2/12)` | `0.0% (0/12)` |
| `quote_grounding_rate` | `== 100.0%` | `100.0% (30/30)` | `94.4% (34/36)` | `100.0% (36/36)` |
| `quota_accuracy_rate` | `== 100.0%` | `100.0% (12/12)` | `66.7% (8/12)` | `100.0% (12/12)` |
| `median_review_seconds_proxy`（合成代理值） | 仅展示 | `75.0 s` | `35.0 s` | `28.0 s` |
| `gate_passed` | 五项全过 | `false` | `false` | `true` |

## SQLite 漏斗专题（合成原始事件 134 条）

- 观察截止时间：`as_of_ts = 2026-12-28T00:00:00Z`；原始事件 134 条 = 去重剔除重复事件 `5` 条 + 乱序异常粒度内的事件 `9` 条（3 个去重投递粒度）+ 有效去重事件 `120` 条（`36+31+16+26+11`）。
- 有效主路径：`view` 36 → `check` 31（流失 5，`86.1%`）→ `submit` 26（流失 5，`83.9%`）→ `advance` 11；可选分支 `save` 16（`51.6%`，**允许未收藏直接提交**）。
- 7 日推进率：`45.0% (9/20)`（仅纳入距截止时间 ≥ 604800 秒的成熟提交，**排除未满观察窗 6 条**）。
- 时间戳乱序异常：`3` 条去重投递粒度，已从全部转化统计中排除并在页面单独列出。

## 快速运行（Python 3.12 标准库，零三方依赖）

```powershell
$env:PYTHONPATH = "src"
python -B -m apply_check.cli validate --data-dir data
python -B -m apply_check.cli evaluate --data-dir data --split holdout
python -B -m apply_check.cli funnel --data-dir data
python -B -m apply_check.cli build --data-dir data --out site/index.html
python -B -m apply_check.cli all --data-dir data --out site/index.html
python -B -m unittest discover -s tests -p "test_*.py" -v
```

## 面试 4 问速答

1. **谁在什么时候遇到了什么问题？**  
   同时网申多家公司的应届生，在受限志愿名额下核对 JD 时，容易混淆「优先」与「必须」、误判撤回是否释放名额，或把个人偏好和企业硬门槛混为一谈。
2. **我亲自做了什么，为什么选这个方案？**  
   定义了闭合 Schema、引用优先校验、偏好隔离与确定性名额区间；放弃「单分总评」与「模型直接算名额」，确保每条判断都能点回原文且可解释。
3. **哪个例子暴露了问题，如何重现、修正和回归？**  
   在 `holdout` 合成夹具中，`llm_only` 将 `ho_01/ho_05/ho_09` 的「优先」误判为硬条件导致 3 例误剔除，在 `ho_03/ho_10` 出现缺失/失配引用，并在撤回规则未知的批次猜错名额区间；`llm_plus_rule` 全部拦截并通过 5 项门槛。
4. **结果适用于什么条件，还有什么没验证？**  
   当前全部为离线合成数据与模拟预测快照；尚未完成真实用户访谈与 A/B 可用性观察（空白记录模板见 `docs/USER_RESEARCH_TEMPLATE.md`），也不宣称真实模型性能或真实节时收益。

## 文档与许可

- 产品设计取舍：`docs/PRD_AND_TRADEOFFS.md`
- 用户研究空白模板：`docs/USER_RESEARCH_TEMPLATE.md`
- License：MIT — `MisakaMonshin & Startorch Academy (星炬学院)`
