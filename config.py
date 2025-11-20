# -*- coding: utf-8 -*-
"""
OCR配置文件 - gemini_ocr专用
"""

from pathlib import Path

# ================================
# 基础路径配置
# ================================
BASE_DIR = Path(__file__).parent
PNG_DIR = BASE_DIR / "png"
PDF_DIR = BASE_DIR / "pdf"
MARKDOWN_DIR = BASE_DIR / "markdown"

# ================================
# API配置
# ================================
API_KEYS = [
    "AIzaSyCE_ElNSSTIQBpJzF6jlCQwjYcTryW6spI",
    "AIzaSyAShBvPYhIkp8-BUGEWeCoYUyRY2HkMMhA",
    "AIzaSyDN30ActMa4_4qR26zHaJbuH0stcvxSR8E",
    "AIzaSyDjenCVJ-dG44KnLNFp9RxB6NNDAdLvJw0",
    "AIzaSyAy2X5QX67wCkp0bIEI3i0hAvssskczVBA"
]

BASE_URL = "https://123asxcvh-gemini-94.deno.dev/v1"
MODEL = "gemini-2.5-flash"

# ================================
# 处理参数配置
# ================================
PDF_BATCH_SIZE = 10
PDF_SCALE = 2.0
REQUEST_TIMEOUT = 120.0
TEMPERATURE = 0.1

# 重试和性能配置
MAX_RETRIES = 3
RETRY_BASE_DELAY = 1
MAX_RETRY_DELAY = 8
MAX_CONCURRENCY = 3
# ================================
# 提示词配置
# ================================
SYSTEM_ROLE = "你是一个专业的OCR助手，擅长识别图片和PDF文档中的文字内容。"
IMAGE_OCR_PROMPT = "请识别图片中的所有文字内容，保持原有格式，以Markdown格式输出。包含表格或代码请保持原格式。"
PDF_OCR_PROMPT = "请按顺序识别这批PDF页面的内容，保持每页的结构和格式。"

# ================================
# 输出配置
# ================================
OUTPUT_SUFFIX = "_OCR结果.md"

# ================================
# 支持的文件格式
# ================================
SUPPORTED_IMAGE_FORMATS = {'.png', '.jpg', '.jpeg', '.gif', '.bmp', '.tiff', '.webp'}
SUPPORTED_PDF_FORMATS = {'.pdf'}

# ================================
# API Key管理器
# ================================
class APIKeyManager:
    def __init__(self, api_keys):
        self.api_keys = api_keys
        self.failed_keys = set()
        self.current_index = 0

    def get_next_key(self):
        for _ in range(len(self.api_keys)):
            if self.current_index not in self.failed_keys:
                key = self.api_keys[self.current_index]
                index = self.current_index
                self.current_index = (self.current_index + 1) % len(self.api_keys)
                return key, index
            self.current_index = (self.current_index + 1) % len(self.api_keys)

        self.failed_keys.clear()
        self.current_index = 0
        return self.api_keys[0], 0

    def mark_as_failed(self, index):
        self.failed_keys.add(index)

# 全局实例
api_key_manager = APIKeyManager(API_KEYS)