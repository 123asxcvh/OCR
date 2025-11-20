# -*- coding: utf-8 -*-
"""
OCR应用主程序
基于Gemini API的图片和PDF OCR处理工具

使用方法:
python main.py

作者: Alex Wood
"""

import asyncio
import aiofiles
import httpx
import base64
import sys
import re
from pathlib import Path
import time
from typing import Optional, List, Dict, Any
import fitz  # PyMuPDF
from tqdm.asyncio import tqdm

from config import *


def filter_page_numbers(text: str) -> str:
    """过滤掉OCR结果中的页码信息"""
    if not text:
        return text
    
    lines = text.split('\n')
    filtered_lines = []
    
    for line in lines:
        line = line.strip()
        # 跳过页码行（包含"页码"、"page"等关键词的行）
        if any(keyword in line.lower() for keyword in ['页码', 'page']):
            # 检查是否是纯页码行（只包含数字、页码关键词、破折号、冒号等）
            if re.match(r'^[页码page\-\—\s\d：:]+$', line.lower()):
                continue
        filtered_lines.append(line)
    
    return '\n'.join(filtered_lines)


class AsyncOCRProcessor:
    """异步OCR处理器，高效、安全地调用Gemini API"""
    def __init__(self):
        self.http_client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self):
        """异步上下文管理器入口，创建长期存在的HTTP客户端"""
        self.http_client = httpx.AsyncClient(timeout=httpx.Timeout(REQUEST_TIMEOUT), http2=False)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器出口，关闭客户端"""
        if self.http_client:
            await self.http_client.aclose()

    def encode_image_to_base64(self, image_path: Path) -> Optional[str]:
        """将图片编码为base64字符串"""
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode('utf-8')

    def image_bytes_to_base64(self, img_bytes: bytes) -> str:
        """将图片字节流转换为base64字符串"""
        return base64.b64encode(img_bytes).decode('utf-8')

    async def save_ocr_result(self, result: Optional[str], output_path: Path) -> bool:
        """保存OCR结果到文件"""
        async with aiofiles.open(output_path, "w", encoding="utf-8") as f:
            if result:
                await f.write(result)
                return True
            else:
                await f.write("**OCR识别失败**\n")
                return False

    async def _call_gemini_api_with_retry(self, messages: List[Dict[str, Any]]) -> Optional[str]:
        """API调用失败时直接换key，不重试相同key"""
        for _ in range(MAX_RETRIES):
            api_key, api_index = api_key_manager.get_next_key()
            base_url = BASE_URL

            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            request_body = {
                "model": MODEL,
                "messages": messages,
                "temperature": TEMPERATURE
            }

            response = await self.http_client.post(
                f"{base_url}/chat/completions",
                json=request_body,
                headers=headers
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            if content and content.strip():
                return content.strip()
            # 如果成功但没有内容，继续尝试下一个key

        return None

    async def process_image_ocr(self, image_path: Path) -> Optional[str]:
        """处理单张图片的OCR"""
        base64_image = self.encode_image_to_base64(image_path)
        if not base64_image:
            return None
        
        messages = [
            {"role": "system", "content": SYSTEM_ROLE},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": IMAGE_OCR_PROMPT},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}}
                ]
            }
        ]
        return await self._call_gemini_api_with_retry(messages)

    async def process_pdf_batch_ocr(self, base64_images: List[str]) -> Optional[str]:
        """处理预转换的图片批次OCR"""
        if not base64_images:
            return None

        images_data = []
        for base64_image in base64_images:
            images_data.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{base64_image}"}
            })

        content = [{"type": "text", "text": PDF_OCR_PROMPT}] + images_data
        messages = [
            {"role": "system", "content": SYSTEM_ROLE},
            {"role": "user", "content": content}
        ]

        return await self._call_gemini_api_with_retry(messages)

    async def process_image_directory(self, image_dir: Path, output_dir: Path) -> bool:
        """处理图片目录中的所有图片 - 无信号量并发"""
        image_files = [p for ext in SUPPORTED_IMAGE_FORMATS for p in image_dir.glob(f"*{ext}")]

        if not image_files:
            return False

        # 直接并发处理所有图片，不使用信号量限制
        print(f"🚀 开始并发处理 {len(image_files)} 个图片文件")
        tasks = [self.process_image_ocr(img_path) for img_path in image_files]
        results = await tqdm.gather(*tasks, desc="处理图片")
        
        successful_count = 0
        for image_path, result in zip(image_files, results):
            output_filename = f"{image_path.stem}{OUTPUT_SUFFIX}"
            output_path = output_dir / output_filename
            
            if isinstance(result, Exception):
                async with aiofiles.open(output_path, "w", encoding="utf-8") as f:
                    await f.write(f"**处理失败**: {result}\n")
            else:
                if await self.save_ocr_result(result, output_path):
                    successful_count += 1
        
        return successful_count > 0

    async def process_pdf_file(self, pdf_path: Path, output_dir: Path, batch_size: int) -> bool:
        """处理PDF文件：一次打开，转换所有页面，按批次OCR"""
        print(f"📄 处理PDF: {pdf_path.name}")

        # 1. 一次性打开PDF，转换所有页面为base64图片
        doc = fitz.open(pdf_path)
        total_pages = len(doc)

        if total_pages == 0:
            doc.close()
            return False

        print(f"  📄 转换 {total_pages} 页为图片...")
        all_base64_images = []

        try:
            for page_num in range(total_pages):
                page = doc[page_num]
                mat = fitz.Matrix(PDF_SCALE, PDF_SCALE)
                pix = page.get_pixmap(matrix=mat)
                img_bytes = pix.tobytes("png")

                if img_bytes:
                    base64_image = self.image_bytes_to_base64(img_bytes)
                    all_base64_images.append(base64_image)
        finally:
            doc.close()

        if not all_base64_images:
            return False

        # 2. 按批次分割图片列表：1-5, 6-10, 11-15...
        batches = []
        for i in range(0, len(all_base64_images), batch_size):
            batch_images = all_base64_images[i:i + batch_size]
            batches.append(batch_images)

        print(f"  📄 分为 {len(batches)} 个批次处理 (每批 {batch_size} 页)")

        # 3. 并发处理所有批次
        tasks = [self.process_pdf_batch_ocr(batch_images) for batch_images in batches]
        results = await tqdm.gather(*tasks, desc=f"处理 {pdf_path.name}")

        # 4. 保存结果
        output_filename = f"{pdf_path.stem}{OUTPUT_SUFFIX}"
        output_path = output_dir / output_filename

        successful_batches = 0
        async with aiofiles.open(output_path, "w", encoding="utf-8") as f:
            for i, result in enumerate(results):
                batch_num = i + 1
                start_page = i * batch_size + 1
                end_page = min((i + 1) * batch_size, total_pages)

                if isinstance(result, Exception):
                    await f.write(f"## 批次 {batch_num} (第{start_page}-{end_page}页) 处理失败\n{result}\n\n")
                elif result and result.strip():
                    filtered_result = filter_page_numbers(result)
                    await f.write(f"## 批次 {batch_num} (第{start_page}-{end_page}页)\n{filtered_result}\n\n")
                    successful_batches += 1
                else:
                    await f.write(f"## 批次 {batch_num} (第{start_page}-{end_page}页) OCR识别失败\n\n")

        return successful_batches > 0

    async def process_pdf_directory(self, pdf_dir: Path, output_dir: Path, batch_size: int) -> bool:
        """处理PDF目录中的所有PDF文件 - 无信号量全并发"""
        pdf_files = [p for ext in SUPPORTED_PDF_FORMATS for p in pdf_dir.glob(f"*{ext}")]

        if not pdf_files:
            return False

        # 直接并发处理所有PDF文件，不使用信号量限制
        print(f"🚀 开始并发处理 {len(pdf_files)} 个PDF文件")
        tasks = [self.process_pdf_file(pdf_path, output_dir, batch_size) for pdf_path in pdf_files]
        results = await tqdm.gather(*tasks, desc="处理PDF文件")

        successful_count = sum(1 for result in results if result)
        return successful_count > 0

    async def process_single_image(self, image_path: Path, output_dir: Path) -> bool:
        """处理单个图片文件"""
        result = await self.process_image_ocr(image_path)
        output_filename = f"{image_path.stem}{OUTPUT_SUFFIX}"
        output_path = output_dir / output_filename
        return await self.save_ocr_result(result, output_path)



def get_batch_size() -> int:
    """获取批次大小设置"""
    print(f"\n📄 PDF批次处理设置 (当前默认: {PDF_BATCH_SIZE} 页/次)")
    print("建议值：5-15 (值越大API调用越少，处理越快，但可能影响精度)")
    
    choice = input("请输入批次大小（按回车使用默认值）: ").strip()
    if not choice:
        return PDF_BATCH_SIZE
    
    batch_size = int(choice)
    if batch_size < 1:
        print("批次大小不能小于1，将使用默认值。")
        return PDF_BATCH_SIZE
    return batch_size


def validate_path(choice: str, mode: str, path: str) -> tuple[bool, str, Path]:
    """验证用户输入的路径是否有效"""
    path_obj = Path(path)
    
    if mode == "directory":
        if not path_obj.exists() or not path_obj.is_dir():
            return False, f"目录不存在或不是目录: {path}", path_obj
        
        # 检查目录中是否有对应类型的文件
        if choice == '1':  # 图片
            image_files = [p for ext in SUPPORTED_IMAGE_FORMATS for p in path_obj.glob(f"*{ext}")]
            if not image_files:
                return False, f"目录中没有找到支持的图片文件: {path}", path_obj
        else:  # PDF
            pdf_files = [p for ext in SUPPORTED_PDF_FORMATS for p in path_obj.glob(f"*{ext}")]
            if not pdf_files:
                return False, f"目录中没有找到PDF文件: {path}", path_obj
        
        return True, "目录验证成功", path_obj
    
    else:  # single_file
        if not path_obj.exists() or not path_obj.is_file():
            return False, f"文件不存在或不是文件: {path}", path_obj
        
        # 检查文件类型
        if choice == '1':  # 图片
            if path_obj.suffix.lower() not in SUPPORTED_IMAGE_FORMATS:
                return False, f"不支持的图片格式: {path_obj.suffix}", path_obj
        else:  # PDF
            if path_obj.suffix.lower() not in SUPPORTED_PDF_FORMATS:
                return False, f"不支持的PDF格式: {path_obj.suffix}", path_obj
        
        return True, "文件验证成功", path_obj


def get_choice(prompt: str, valid_choices: list) -> str:
    """通用选择函数"""
    while True:
        choice = input(prompt).strip()
        if choice in valid_choices:
            return choice
        print("❌ 无效选择，请重新输入。")

def get_user_choice() -> tuple[str, int, str, str]:
    """获取用户要处理的文件类型、PDF批次大小、处理模式和路径"""
    print("\n" + "=" * 60)
    print("🔍 Gemini OCR 智能文档数字化助手")
    print("=" * 60)
    
    choice = get_choice("\n请选择要处理的文件类型:\n1. 图片 (png, jpg, ...)\n2. PDF 文档\n请输入选择 (1/2): ", ['1', '2'])
    mode = get_choice("\n请选择处理模式:\n1. 处理文件夹内所有文件\n2. 处理指定路径的单个文件\n请输入选择 (1/2): ", ['1', '2'])
    mode = "directory" if mode == '1' else "single_file"
    
    # 获取路径
    if mode == "directory":
        default_path = str(PNG_DIR if choice == '1' else PDF_DIR)
        print(f"\n默认目录: {default_path}")
        path = input("请输入文件夹路径（按回车使用默认路径）: ").strip() or default_path
    else:
        path = input("请输入文件完整路径: ").strip()
        if not path:
            print("❌ 必须提供文件路径")
            return get_user_choice()
    
    batch_size = get_batch_size() if choice == '2' else 1
    return choice, batch_size, mode, path


async def main():
    """主异步函数"""
    if not API_KEYS or "your_gemini_api_key" in API_KEYS[0]:
        print("❌ 请在 config.py 中设置正确的 API_KEYS")
        return

    choice, batch_size, mode, path = get_user_choice()
    
    # 验证路径
    is_valid, message, path_obj = validate_path(choice, mode, path)
    if not is_valid:
        print(f"❌ {message}")
        return
    
    print(f"✅ {message}")
    
    MARKDOWN_DIR.mkdir(parents=True, exist_ok=True)
    start_time = time.time()
    success = False

    async with AsyncOCRProcessor() as processor:
        processors = {
            ("1", "directory"): processor.process_image_directory,
            ("1", "single_file"): processor.process_single_image,
            ("2", "directory"): processor.process_pdf_directory,
            ("2", "single_file"): processor.process_pdf_file
        }
        
        processor_func = processors[(choice, mode)]
        print(f"\n📁 输入: {path_obj}\n📁 输出: {MARKDOWN_DIR}")
        if choice == "2":
            print(f"📄 批次: {batch_size} 页/次")
        print("-" * 60)
        
        success = await processor_func(path_obj, MARKDOWN_DIR, batch_size) if choice == "2" else await processor_func(path_obj, MARKDOWN_DIR)

    elapsed_time = time.time() - start_time
    if success:
        print(f"\n🎉 所有任务处理完成！总耗时: {elapsed_time:.2f} 秒")
        print(f"📁 结果已保存到: {MARKDOWN_DIR}")
    else:
        print(f"\n⚠️ 部分或全部任务处理失败。")
        print(f"耗时: {elapsed_time:.2f} 秒")


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
