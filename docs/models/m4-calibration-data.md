# M4 标定资料入口与边界

正式元数据清单：m4-dataset-manifest.json。当前0条，不代表此前真人操作没发生；历史操作缺少标定所需的独立会话、标签和冻结协议，不倒填为开发集。

检查入口：`.local/m2/venv/Scripts/python.exe tools/m4/audit_dataset.py docs/models/m4-dataset-manifest.json --output <新的报告路径>`。只读取JSON元数据，不导入图像或模板，不拟合/启用阈值。

每条记录字段：id、匿名participant、session、独立attempt、source_group（同一原始视频/采样或攻击载体的稳定分组）、split（enrollment/development/test）、purpose（identity/pad）、label、medium、consent_reference、device、date、contract。所有编号应在整个清单内稳定，不能换编号绕过会话隔离。consent_reference仅指向已确认同意的记录，工具不能核验真实同意。

身份标签enrolled/unknown；PAD标签bona_fide/attack；均保留no_face/quality_reject/error。攻击介质print/screen_static/screen_video，真人为live。图像路径或原始模板不属于此清单。注册与查询分会话，同session/source_group/attempt不得跨用途集合。未知身份不能已在本清单注册。混合模型锁或预处理契约须分开。

structural_pass仅表示格式/分组检查，没有足够样本也可能为true。missing_coverage列出当前缺口；threshold_activation_allowed始终为false。标定还需要实际分数、时间顺序、质量规则、授权与证据复核，开发集选参后冻结、最终测试不参与调参。此工具不是完整标定器或统计评价工具，不把样本覆盖当充分样本量。

当前：用户本人注册管理已测试但无标定数据；攻击素材暂缺；另一参与者可稍后安排，具体知情同意未确认。其到场后先说明用途，不自动扩展为注册他人模板或保存图像。先做已授权场景的有标签采样，不能只凭本人正例设识别或PAD阈值。人数/次数按实际记录，不伪造达到方案建议规模。
