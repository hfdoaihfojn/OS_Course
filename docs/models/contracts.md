# M2 模型契约与使用边界

本文件对应 `source-lock.json`、`model-lock.json` 和实际导出的 `ModelSpec.json`。机器可读名称、shape、dtype、opset、IR、算子列表与 SHA-256 以 ModelSpec 为准。

| 模型 | 原权重及来源 | 预处理 | 输出/后处理 |
|---|---|---|---|
| SCRFD-500M-KPS | InsightFace 官方 v0.7 buffalo_sc.zip 的 det_500m.onnx；原图不重新训练/简化，仅冻结 batch=1、640 输入元数据 | RGB/NCHW/FP32，保持比例 resize，左上放置、右/下补黑，(pixel−127.5)/128 | 实际九头：3 scores、3 bbox distances、3 五点 offsets；步长8/16/32，每格2 anchors；距离/点偏移乘步长；参考置信0.5、NMS0.4（面积包含+1）；没有把分类分数再做 softmax |
| EdgeFace-XXS | Idiap HF 固定 revision 的 edgeface_xxs.pt，官方 get_model('edgeface_xxs') 严格加载 | 已对齐112×112 RGB，/255 后 (x−0.5)/0.5；不镜像，不用127.5/128替代 | 原始 [1,512] embedding；后续余弦比较前 L2 归一化；M2 数值验证不制定身份阈值 |
| MiniFASNetV2 | 官方2.7_80x80_MiniFASNetV2.pth | 原图框xywh按2.7扩框，官方边界平移/裁剪、闭区间右下点，resize80×80；BGR/CHW/FP32，数值0–255，不除255 | [1,3] logits；softmax一次；index1为真人倾向，0/2不擅自命名打印或屏幕 |
| MiniFASNetV1SE（辅助融合参考） | 官方4_0_0_80x80_MiniFASNetV1SE.pth | 独立4.0扩框，不能共用V2裁剪 | [1,3] logits；与V2分别softmax后平均，两模型平均除2，单V2不除2 |

## 可复现验证边界

- `tolerances.json` 在第一次模型执行前声明规则；逐头保存 max/mean absolute error、带1e-6分母下限的relative error、finite检查。接近零的输出relative error大并不自动失败，判据为逐元素 atol+rtol×abs(reference)。阈值未根据测量结果放宽。
- SCRFD 使用作者已发布 ONNX 与官方参考语义，不声称完成其训练框架PyTorch checkpoint重导出。固定shape前后通过相同张量比较；这不能替代训练导出链的独立验证。
- EdgeFace/MiniFAS 使用官方原网络、真实checkpoint、strict加载、eval/no_grad，实际导出并执行桌面 ORT；Android使用同一张量/黄金输出。
- 合成RGB图验证颜色、归一化、框扩展/边界与resize；便携half-pixel bilinear与官方OpenCV的8位舍入允许最多1灰度差，并单独记录。随后桌面和Android使用相同便携张量严格比较推理，不能把预处理容差混入模型输出容差。
- EdgeFace目前输入为已经对齐尺寸的合成RGB图，没有真实人脸、MTCNN/SCRFD点位替换或五点相似变换的端到端验证。SCRFD真实无人/多脸/远脸等语义与检测解码正例也未由随机图证明。
- 用户明确暂时没有授权图像，先完成可执行验证。因此正脸、远脸、弱光、边缘脸、多人、打印和屏幕的真实场景覆盖仍为未完成；合成边界框不称真实边缘脸。
- MiniFAS融合比较只报告同一合成源图、不同扩框输入的实际概率与类别，不报告准确率、安全性或默认方案优劣。

## 来源与许可

- InsightFace：https://github.com/deepinsight/insightface 。源码MIT，官方预训练权重非商业研究用途；保留 `licenses/insightface-README.md` 条款。使用 det_500m 的KPS能力由实际9头输出核实，不仅依赖文件名。
- EdgeFace代码：https://github.com/otroshi/edgeface ，BSD-3-Clause；所取权重来自 https://huggingface.co/Idiap/EdgeFace-XXS ，模型卡明确 CC-BY-NC-SA-4.0。发布方MD5另行比对，项目仍以SHA-256锁定。
- MiniFAS：https://github.com/minivision-ai/Silent-Face-Anti-Spoofing ，官方仓库Apache-2.0，checkpoint就在该仓库，未找到单独例外条款；保留其LICENSE，不将训练数据或其他模型许可一并推定。
- 权重与转换ONNX不进入Git，不公开推送；当前仅本机教学研究及本机手机测试。测试APK包含模型，不能把本次本机安装视为对外分发许可审计完成。
- ORT源码/运行时MIT，官方入口 https://onnxruntime.ai/docs/ 。桌面与Android固定1.20.0；首次桌面1.20.1已通过但Android无该版本，失败/调整记录保留，最终以1.20.0双端重测为准。
