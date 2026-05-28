# 命名约定

## 规则

输出文件名格式：
```
{NN} {Title}.mp4
```

其中 `NN` 是**0 填充的阿拉伯数字**（01, 02, 03, ... 23），`Title` 是 EPUB 章节标题（不含罗马数字）。

## 示例

| 原先（罗马数字） | 现在（阿拉伯数字） |
|-----------------|-------------------|
| I There Is No Good Way to Say This.mp4 | 01 There Is No Good Way to Say This.mp4 |
| II A Matter of Facts.mp4 | 02 A Matter of Facts.mp4 |
| III Found in an Abyss.mp4 | 03 Found in an Abyss.mp4 |
| X Another Kind of Newborn.mp4 | 10 Another Kind of Newborn.mp4 |
| XXIII Children Die, and Parents Go on Living.mp4 | 23 Children Die, and Parents Go on Living.mp4 |

## 实现

- `mp4_batch.py` 中的 `safe_filename()` 自动转换
- `ROMAN_MAP` 字典定义映射关系（I→1, II→2, ..., XXX→30）
- `arabic_prefix()` 返回 0 填充的两位数字符串
