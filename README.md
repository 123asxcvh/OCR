# OCR

基于 Gemini API 的图片和 PDF OCR 处理工具

## 功能特性

- ✅ 支持图片 OCR（png, jpg, jpeg, gif, bmp, tiff, webp）
- ✅ 支持 PDF 文档 OCR（批量处理）
- ✅ 异步并发处理，高效快速
- ✅ 自动 API Key 轮换和重试机制
- ✅ 智能页码过滤
- ✅ 进度条显示处理进度

## 安装依赖

```bash
pip install -r requirements.txt
```

## 使用方法

```bash
python gemini_ocr.py
```

运行后会提示你选择：
1. 处理图片或 PDF
2. 处理文件夹或单个文件
3. 设置 PDF 批次大小（如适用）

## 配置

在 `config.py` 中配置你的 Gemini API Keys 和其他参数：

- `API_KEYS`: 你的 Gemini API 密钥列表
- `BASE_URL`: API 基础 URL
- `MODEL`: 使用的模型名称
- `PDF_BATCH_SIZE`: PDF 批次处理大小（默认 10 页/次）

## 项目结构

```
OCR/
├── gemini_ocr.py    # 主程序
├── config.py        # 配置文件
├── requirements.txt # 依赖包
├── .gitignore      # Git 忽略文件
├── png/            # 图片输入目录
├── pdf/            # PDF 输入目录
└── markdown/       # OCR 结果输出目录
```

## 注意事项

- 确保在 `config.py` 中配置了有效的 API Keys
- PDF 批次大小建议设置为 5-15 页，平衡速度和精度
- 处理结果会保存在 `markdown/` 目录中

## 作者

Alex Wood
