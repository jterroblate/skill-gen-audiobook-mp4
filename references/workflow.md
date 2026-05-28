# Audiobook → MP4 快速参考

## 一句话

```
python3 scripts/mp4_batch.py /path/to/project
```

## 项目目录结构要求

```
{project}/
├── 001 - Chapter Title.mp3   # 音频分轨文件
├── 002 - Chapter Title.mp3
├── ...
├── book.epub                 # 电子书（必需）
├── cover.jpg                 # 封面图（可选，用于视频背景）
└── book.cue                  # CUE 分轨文件（可选）
```

处理后：
```
{project}/
├── mp4/                      # 输出目录
│   ├── bg.png                # 视频背景图
│   ├── ch01_Title.mp4
│   ├── ch02_Title.mp4
│   └── ...
├── tmp/                      # 工作目录
│   ├── _chapters_index.json
│   ├── ch01_sentences.json
│   ├── ch01_asr.json
│   └── ...
```

## 可选参数

```bash
# 指定 Whisper 模型（默认 tiny，可选 base.en / small.en）
WHISPER_MODEL=base.en python3 mp4_batch.py /path/to/project

# 指定字号
python3 mp4_batch.py /path/to/project --font-size 52
```

## 处理模式

| 模式 | 说明 | 精度 |
|------|------|------|
| **ASR (默认)** | ASR 转录文字 + ASR 时间戳 | ★★★★ |
| Hybrid | EPUB 原文 + ASR 对齐时间 | ★★★★★ (匹配度高时) |
| EPUB | EPUB 原文 + 等分时间 | ★★ (无 ASR 时备用) |

## 质量门控（自动检测，无需手动检查）

每章处理时自动通过 6 道质量门：
| 门控 | 检查项 | 触发时间 |
|------|--------|----------|
| G1 | 每条字幕 ≤ 300 字符 | 渲染前 |
| G2 | 视频时长 ≈ 音频时长 (±0.1s) | 渲染后 |
| G3 | ≥ 1 条字幕/10 秒 | 渲染前 |
| G4 | 无空字幕 | 渲染前 |
| G5 | ffprobe 可解析输出 MP4 | 渲染后 |
| G6 | 字幕 ≤ 4 行（52px/1600px） | 渲染前 |

任何一项失败 → 该章节自动跳过，不会输出有问题的视频。

## 常见问题

### 字幕不同步
检查视频总时长是否 ≈ 音频总时长。脚本会自动填充无声间隙（gap-filling）。
如仍有偏移，尝试 `WHISPER_MODEL=base.en` 获得更精确的 ASR 时间戳。

### 某些章节没有字幕
可能的原因：ASR 转录质量低（短句/噪声）。检查 `tmp/ch{nn}_asr.json`。

### Bilibili 兼容
输出视频为 16:9 1920×1080，可直接上传 B 站。

## 流程概览

```
EPUB  → 提取章节文本 + 标题
MP3   → 转 WAV → Whisper ASR（含 word timestamps）
对齐  → EPUB 句子 ↔ ASR 时间段（SequenceMatcher 匹配）
渲染  → PIL 逐帧生成字幕 → ffmpeg concat 合成 MP4
         (关键：gap-filling 确保视频时间线 = 音频时间线)
输出  → mp4/ch{nn}_{Title}.mp4
```
