# Video Archive Profiler (VAP)

面向个人视频库的**只读盘点与来源分组工具**。第一阶段只扫描目录、调用 FFprobe 提取媒体信息、识别可能的设备/平台来源，并按来源与编码规格生成清单和报告；不会修改、移动、重命名或转码原始媒体。

## 功能（v0.1）

- 递归扫描常见视频格式。
- 使用 FFprobe 提取容器、视频流、音视频规格、色彩/HDR、设备和软件标签。
- 根据目录、文件名、设备元数据及可选规则识别来源，并记录证据和置信度。
- 将来源身份与编码规格分开，生成可用于后续来源级编码校准的 profile group。
- 保存 SQLite 清单，导出 CSV、JSON 和 HTML 报告。
- 重复扫描时按 `root + relative_path` 更新记录。
- 默认只读媒体文件；数据库和报告写入单独指定的位置。

## 环境

- Python 3.10+
- FFprobe（建议与 FFmpeg 同版本）
- 无第三方 Python 依赖

验证 FFprobe：

```powershell
ffprobe -version
```

## 安装

在仓库目录运行：

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

也可以不安装，直接使用：

```powershell
python -m vap --help
```

## 快速开始

建议把数据库和报告放在媒体库目录之外：

```powershell
vap scan "D:\Camera" --db ".\vap-data\catalog.sqlite3" --report-dir ".\vap-data\report"
```

如果 FFprobe 不在 PATH：

```powershell
vap scan "D:\Camera" --ffprobe "D:\Software\ffmpeg-9.1\bin\ffprobe.exe" --db ".\vap-data\catalog.sqlite3" --report-dir ".\vap-data\report"
```

可选参数：

- `--config vap.config.json`：加载自定义来源识别规则。
- `--workers 4`：并发 FFprobe 数量，默认 4。
- `--timeout 60`：单文件 FFprobe 超时秒数。
- `--no-report`：只更新数据库，不生成报告。

扫描完成后会生成：

- `inventory.csv`：逐文件清单。
- `groups.csv`：来源 × 编码规格分组汇总。
- `groups.json`：分组汇总 JSON。
- `report.html`：可在浏览器打开的统计报告。

重新生成报告：

```powershell
vap report --db ".\vap-data\catalog.sqlite3" --root "D:\Camera" --report-dir ".\vap-data\report"
```

查看分组摘要：

```powershell
vap groups --db ".\vap-data\catalog.sqlite3" --root "D:\Camera"
```

## 来源识别

识别优先级：

1. 用户在 JSON 配置中定义的规则（按配置顺序）。
2. 路径中的常见平台目录名。
3. `DCIM/Camera` 等相机目录与设备 Make/Model 元数据。
4. 常见相机文件名模式（仅作为低置信度提示）。
5. 无法判断时标记为 Unknown，不会仅凭 H.264/HEVC 或分辨率猜测平台。

来源身份（例如 Xiaomi 15、Instagram）与编码规格（例如 HEVC / 3840×2160 / 29.97 fps / 8-bit / SDR）是两个维度。相同来源下不同规格会进入不同 profile group。

复制或移动过的目录可能失去来源线索；平台也可能清除元数据。报告会保留识别证据与置信度，方便人工复核。

## 自定义来源规则

复制示例配置：

```powershell
Copy-Item vap.config.example.json vap.config.json
```

规则示例：

```json
{
  "source_rules": [
    {
      "name": "Xiaomi 15",
      "kind": "phone_camera",
      "path_regex": ["(?i)xiaomi.?15"],
      "model_regex": ["(?i)Xiaomi 15", "(?i)24129PN74G"],
      "confidence": "high"
    },
    {
      "name": "Instagram",
      "kind": "social_media",
      "path_regex": ["(?i)instagram"],
      "confidence": "high"
    }
  ]
}
```

可用匹配字段：`path_regex`、`filename_regex`、`model_regex`、`make_regex`、`software_regex`。正则表达式任一匹配即满足该字段；多个字段之间为 AND。规则按顺序匹配，首条命中生效。

## 安全与隐私

- VAP 不会上传文件或元数据。
- VAP 不会修改媒体文件。
- 请勿把生成的数据库、清单或 HTML 报告提交到公开仓库：它们可能包含本地完整路径、文件名、拍摄时间、设备型号和 GPS 标签。
- 建议将 `vap-data/`、`vap.config.json` 加入本地忽略规则；仓库已提供基础 `.gitignore`。

## 当前限制

- 来源自动识别是启发式规则，不保证仅凭文件特征还原真实来源。
- 暂不进行画面内容 AI 分析、VMAF 测试、CRF 搜索或转码。
- 当前 profile group 用于盘点和抽样校准，不代表同组视频一定具有相同压缩难度。
- 暂不解析厂商私有 MakerNotes；需要时可在后续版本接入 ExifTool。

## 开发与测试

```powershell
python -m unittest discover -s tests -v
```

## 路线图

- [x] 只读扫描与 FFprobe 元数据提取
- [x] 来源识别规则与技术规格分组
- [x] SQLite、CSV、JSON、HTML 报告
- [ ] 更丰富的手机/平台规则库
- [ ] 画面抽样与运动/噪点/清晰度特征分析
- [ ] 来源级代表样本抽取与 CRF 校准
- [ ] VMAF / XPSNR 自动评估
- [ ] 编码前后质量验证与批量任务管理

