# DLL 资源与性能审计

范围：Windows x64、CPU、FP32 的 small/medium 封装；基线提交
`1d57c081265b61081973e7dc06d1141be8453fa0`（v1.0.1）。重点检查句柄、模型、
返回缓冲区的所有权与文本裁剪开销。未对 MNN、ONNX Runtime、OpenCV 二进制依赖做内部审计。

## 已确认并修复

| 缺陷 | 触发与影响 | 本批方案 |
| --- | --- | --- |
| 嵌入式表格模型副本泄漏 | `TableNet::initModel` 成功后遗失 `malloc` 指针；每个嵌入式句柄泄漏 7,782,138 字节，`OcrDestroy` 无法回收 | 删除封装层多余副本，使用 ORT 默认模型所有权。新 session 和名称在局部构造成功后才替换旧状态，失败自动回滚 |
| 旧表格初始化丢失对象 | `OcrInitTable` 返回布尔值，成功时既不返回对象也不释放，整份 session、字典和对象无法回收 | 在 `try` 内用局部 `OcrLite` 完成加载检查并自动销毁；保留布尔签名，拒绝空路径指针 |
| DLL 分配的结果无配套释放接口 | 两个 `*ResultMem` 用库内 CRT 分配；Python 示例每次遗失缓冲区。空输出参数会崩溃，分配失败仍返回正长度 | 增加 `OcrFreeResult(void*)`；空参数/分配失败返回 0；Python 用 `void*` 保存地址并在 `finally` 释放，包括空字符串 |
| 每个文本框复制整图 | `getRotateCropImage` 每框复制完整图像，然后只取其中一个 ROI；开销随原图面积和文本框数量共同增长 | 直接从原图复制相同 ROI，保留 ROI 独立副本及原有透视变换/旋转 |

相关实现：[TableNet.cpp](RapidOcrEmbed/src/TableNet.cpp)、
[OcrLiteCApi.cpp](RapidOcrEmbed/src/OcrLiteCApi.cpp)、[OcrUtils.cpp](RapidOcrEmbed/src/OcrUtils.cpp)。

## 联合复审与取舍

Claude Opus（服务端报告 `claude-opus-5-5-medium`）与 Antigravity 的独立初审均确认
上述四项。Claude Opus 再审认为核心补丁无阻断项；用户指定的 Gemini Neon xhigh
再审同样确认核心逻辑，指出空句柄输出清零测试需用非空哨兵，已采纳。

对表格模型，初审曾对“直接传模型数据”与“持有副本”存在分歧。Gemini Neon xhigh
进一步建议删除副本，与 Claude Opus 初审一致。本批独立核对 ORT v1.26.0
[InferenceSession::Load](https://github.com/microsoft/onnxruntime/blob/v1.26.0/onnxruntime/core/session/inference_session.cc#L1192)：
标准 ONNX 通过 `ModelProto::ParseFromArray` 解析到自身数据；ORT 格式默认也复制数据，
仅显式开启 `session.use_ort_model_bytes_directly` 才改变生命周期。本项目未开启该项。
因此最终删除副本，并保留强异常安全替换；无需改变 `TableNet` 类布局，也无需每个存活
句柄额外持有 7.42 MiB。原调用者临时缓冲区、非对齐地址及原数据覆写/销毁后的推理
由 C++ 回归测试验证。以后改变 ORT 所有权配置时必须重新评估这条契约。

`OcrInitTable` 不改成返回句柄。改返回类型会破坏现有 ABI；该旧接口本来就无法让
调用者使用创建的表格对象，现明确文档为“加载检查”。缺失字典仍沿用原有静默行为。

新增释放接口保留两个分配接口的所有权，不能改为返回内部字符串地址：现有静态库
调用者会释放返回值。Qt 使用静态库，因此本批不更改其调用方式。

原 33 个按名称导出的函数和参数保持兼容；新增接口后总数为 34。
新程序使用 `OcrFreeResult` 时需要新 DLL。硬编码导出序号不属于稳定接口，本批未固定
序号。本批未改变 `TableNet` 类布局；一般 C++ 二进制兼容性仍受编译器/依赖版本约束。

## 验证记录

本地环境：Windows x64、VS 2022/v143、small FP32。同一工具链构建未修改基线和修复版，
不是拿不同模型或不同编译器的结果互相比较。

- 未修改基线通过构建；新增生命周期测试在旧 DLL 上失败：预热 3 次后，8 次
  `OcrInitEmbedded`/`OcrDestroy` 使私有提交内存增长 65.82 MiB。
- 修复版构建及 DLL 烟雾测试通过，检查全部 34 个导出与匹配导入库。
- 已检查 v1.0.1 发布的 small 导入库：全部 33 个符号均按名称导入，不依赖固定序号。
- 最终方案的生命周期测试通过：8 次循环后 `OcrInitEmbedded` 增长 3.36 MiB、
  `OcrInitTableEmbedded` 变化 -0.86 MiB、旧 `OcrInitTable` 增长 17.47 MiB。
  指标为 Windows `PROCESS_MEMORY_COUNTERS_EX.PrivateUsage`，不是工作集。
  测试允许 32 MiB 的分配器缓存余量，能够检出原始持续泄漏，不能证明不存在任意小泄漏。
- 针对旧接口较大的单轮波动，另在独立进程连续检查 30 次：第 10/20/30 次后的私有
  内存为 28.02/27.36/28.25 MiB，最后 10 次增长 0.90 MiB，未复现原来的逐次持续增长。
- 对 5 张仓库图片分别开启/关闭方向分类，加上 2 张表格分别使用 SLANet/img2table，
  共 14 组输出与基线完全一致：文本、框坐标、角度、字符/框置信度、表格结构置信度、
  单元格和 HTML。计时字段不参与比较。
- 结果分配/释放覆盖空结果、正常结果、空输出参数、空句柄、`free(NULL)`、
  句柄销毁后继续读取并释放结果，共 1,024 次重复分配/释放。
- C++ 测试通过：同一 `TableNet` 在文件/内存模型之间重复切换，调用者临时模型缓冲区
  从非对齐地址传入、被覆写为 0xA5 并销毁后仍可推理；损坏模型、空指针、零长度和
  缺失模型文件被拒绝，旧 session 输出保持一致；初次加载失败后也能成功初始化。
- 原有 5 项构建脚本测试通过。
- CI 已加入 small/medium 的结果释放、生命周期及 C++ 失败回滚检查；远程结果见
  [修复分支的 Actions 运行](https://github.com/cary-rowen/RapidOcrEmbed/actions?query=branch%3Afix%2Fdll-resource-lifetime)。

复现入口：[smoke_dll.py](RapidOcrEmbed/tests/smoke_dll.py)、
[dll_lifetime.py](RapidOcrEmbed/tests/dll_lifetime.py)、
[snapshot_dll.py](RapidOcrEmbed/tests/snapshot_dll.py)、
[table_lifetime.cpp](RapidOcrEmbed/tests/table_lifetime.cpp)。运行方式见 [CI_BUILD.md](CI_BUILD.md)。

## 本批未改变的发现与后续方案

- **表模型不可用时的崩溃路径**：磁盘 `OcrInit` 不加载表模型，嵌入初始化也容许表模型
  失败；此时直接调用 SLANet 表格推理会使用空 session。后续应在 C API/表格入口返回
  明确失败，并测试 OCR 仍可用和两种表格模式；单纯返回空表而报告成功会掩盖错误。
- **C++ 调试文件析构**：`OcrLite::enableResultTxt` 使析构函数关闭未初始化成员
  `resultTxt`；真正写文件用的是已自行关闭的局部变量。DLL C API 未暴露该开关。
  后续可移除无用成员及析构中的 `fclose`，单独测试 C++ 文本输出。
- **额外图像保留和日志**：Ex 接口保留 C API 不可读取的标注图，表格路径有大量无条件
  调试输出。后续可在封装边界释放标注图并给日志加开关，先测峰值内存和吞吐。
- **线程与识别解码**：`OcrLite::setNumThread` 未传给 TableNet；CRNN 最后一行最大值
  搜索排除了末尾类别，并重复扫描。线程调整可能改变运行行为，解码修复可能改变文本，
  应分别配基准/专用输入验证，不混入本批结果等价修复。
- **输入和异常边界**：部分 C API 未检查空参数；损坏文件导致的 OpenCV 异常可能越过
  C ABI；文件读取分配异常也需要 RAII 句柄保护。应单独定义统一失败返回契约并测试。

未覆盖 OOM/名称分配失败注入、长时间压力测试、同一句柄并发调用、非 Windows/GPU/
量化模型和 Qt 程序。没有测量端到端速度提升百分比；性能结论仅为已消除逐文本框的
整图分配与拷贝。上述回归证据降低风险，不构成所有输入都“绝对无回归”的保证。
