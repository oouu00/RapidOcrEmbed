# small / medium DLL 自动构建与发布

[GitHub Actions](https://github.com/cary-rowen/RapidOcrEmbed/actions/workflows/dll.yml)
在推送到 `main`、提交 PR 或手动运行时，分别构建 small 和 medium。
每个任务都执行导出函数检查、内嵌模型加载、图片 OCR 和 SLANet Plus 表格推理，
并检查结果缓冲区释放以及重复初始化/销毁后的进程私有内存增长，
全部通过后才上传 ZIP。运行记录的 **Artifacts** 中可以下载构建结果。

## 发布

将版本标签推送到 fork，即可由 CI 构建并创建 GitHub Release：

```powershell
git tag v1.0.1
git push origin v1.0.1
```

也可以在 Actions 中选择一个已有的 `v*` 标签手动构建并发布。
两个版本必须同时通过，发布任务才会执行；已有 Release 不会被覆盖。

每个 ZIP 包含：

- `RapidOcrOnnx_small.dll` 或 `RapidOcrOnnx_medium.dll`
- 对应的 DLL 导入库 `.lib`（不是 Qt 使用的静态 OCR 库）
- `OcrLiteCApi.h`、许可证、NOTICE 和 DLL 的 SHA-256

目标为 **Windows x64、CPU、FP32**，OCR 模型使用 MNN，表格模型使用 ONNX Runtime。
模型均已内嵌，无需另行下载模型文件。C++ 调用者包含头文件时需定义
`__EMBEDDED_MODELS__`，不要定义库内部使用的 `__CLIB__`。
静态依赖复用仓库压缩包；上游 ONNX Runtime 包混用了 CRT 链接方式，
运行环境仍可能需要 Microsoft Visual C++ 2015–2022 x64 Redistributable。

## 本地复现

需要 Visual Studio 2022 C++ 工具及 v142 工具集、Python 3.11 x64、7-Zip。

```powershell
python -m pip install MNN==3.6.2 PyYAML==6.0.3 cmake==3.31.10
$env:PYTHONUTF8 = '1'
$env:CMAKE_GENERATOR = 'Visual Studio 17 2022'
$env:CMAKE_GENERATOR_TOOLSET = 'v142'
$env:MNN_CONVERTER = 'python_mnn'
Get-ChildItem 'RapidOcrEmbed/压缩包解压后到当前目录/*.rar' | ForEach-Object {
    7z x $_.FullName '-oRapidOcrEmbed' -y
}
python RapidOcrEmbed/download_models.py small
python RapidOcrEmbed/build.py small --quant none --dll-only
python RapidOcrEmbed/tests/smoke_dll.py RapidOcrEmbed/output/RapidOcrOnnx_small_none.dll
python RapidOcrEmbed/tests/dll_lifetime.py RapidOcrEmbed/output/RapidOcrOnnx_small_none.dll
```

把 `small` 替换为 `medium` 可构建另一档。`--dll-only` 只构建 DLL 和导入库，
导入库输出为 `output/RapidOcrOnnx_small_none_import.lib`，不会覆盖原静态库。
省略该参数仍会构建原有的 DLL 和 Qt 静态库。模型下载地址固定到
PaddlePaddle 官方 Hugging Face 仓库的提交；旧图片方向模型来自 SWHL/RapidOCR。
具体版本见 `RapidOcrEmbed/download_models.py`。此流程不构建 Qt 应用。

对比同一工具链构建的修复前后版本时，可分别运行
`python RapidOcrEmbed/tests/snapshot_dll.py <DLL路径> <输出JSON路径>`，
在同一台机器上比较两个 JSON 文件。脚本覆盖 5 张图片的方向开关及 2 张表格的
两种模式，记录文本、坐标、置信度和 HTML，排除计时字段；不同 CPU 或模型的结果
不应直接作为逐位一致的基线。
