# M4标定候选、冻结与策略加载

工具入口为tools/m4/calibration.py；示例输入、冻结候选及独立测试输出见docs/evidence/m4/core-closeout-20261114/synthetic-temporal-*.json。所有这些示例明确为合成分数，不是真实识别/PAD结果。

每任务/独立尝试一条记录，区分development、calibration、test，记录参与者、授权引用、会话、源分组与尝试。身份记录含标签、top_correct、最大余弦及候选间距；无结果保留null。注册会话不能等于查询会话。PAD冻结需要连续帧序列，校验frame/time及目标、模板和配置代次；代次变化、时间间隔、类别变化触发证据重置。

只在calibration上选择候选，按错误放行、真人失败、无决策计数依序比较。开发集用于事前制定候选；独立test通过--evaluate-config评价冻结配置，核对选择集源/会话/尝试摘要，不能回流选参。PAD尝试中任何一次放行均计入放行（攻击若曾放行算错误），否则取最终状态。输出计数、分母与比例，不宣称统计充分性或标准化攻击泛化效果；min_attempts不是置信保证。

输出以新文件独占创建，包含数据版本、来源SHA、有效期、完整bindings和PAD样本数/间隔/窗口，production_approved始终false；不会自动写入App。Android仅读取m4/policy.json及m4/approved-policy.sha256，校验批准摘要、批准标记、非合成、来源/数据版本、有效期和完整契约。绑定SCRFD/EdgeFace/MiniFAS权重及ONNX、检测后处理、对齐、预处理、匹配聚合与PAD规则。无有效配置则拒绝认证放行，目前没有正式配置。

现有audit_dataset.py是较早的资料预检格式（enrollment/development/test），与本分数工具的calibration划分不是同一输入格式；目前没有自动适配/真实采集导出闭环。真实数据进入前须明确映射与独立会话划分，不能直接混用。正式manifest仍为0条。真实采集分数保存范围、正式阈值与安全注册启用仍待用户批准。

对齐B已获用户批准：exact_alignment_reference.py用独立最小二乘与精确双线性逆warp验证4组历史Android合成捕获，像素最大误差0。算法及已有模板契约不变。旧官方OpenCV非整数完整链路失败保留，不以余弦较小或本参考通过覆盖。


2026-11-14更新：schema2资料清单已补calibration划分；calibration.py --manifest执行score_binding严格逐条校验，真实输入必须提供。schema1历史资料保持兼容但不能作为新分数绑定入口。上文“没有自动适配”的历史限制已由显式绑定接口部分解决，手机实际采集/导出仍未实现。独立评价同时核对合成标志与模型binding，冻结记录manifest摘要。
