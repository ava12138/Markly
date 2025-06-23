# Use a pipeline as a high-level helper
from transformers import pipeline
import os
import glob
import re

def extract_ocr_from_images():
    # 初始化OCR管道
    pipe = pipeline("image-text-to-text", model="prithivMLmods/Qwen2-VL-OCR-2B-Instruct")
    
    # 获取所有jpg图片文件，按数字顺序排序
    pic_dir = "./input_images/answer"
    jpg_files = glob.glob(os.path.join(pic_dir, "*.jpg"))
    
    # # 按文件名中的数字排序
    # jpg_files.sort(key=lambda x: int(os.path.basename(x).split('.')[0]))
    
    results = []
    
    for jpg_file in jpg_files:
        print(f"正在处理: {jpg_file}")
        
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image", "url": jpg_file},
                    {"type": "text", "text": "This is a subjective answer. Accurately extract all handwritten text from the image."}
                ]
            },
        ]
        
        try:
            result = pipe(text=messages)
            print(f"原始结果: {result}")  # 调试用
            
            # 根据实际返回格式提取识别结果
            ocr_text = "null"  # 默认值
            
            if isinstance(result, list) and len(result) > 0:
                first_result = result[0]
                if 'generated_text' in first_result:
                    generated_text = first_result['generated_text']
                    # 寻找assistant的回复
                    for message in generated_text:
                        if isinstance(message, dict) and message.get('role') == 'assistant':
                            content = message.get('content', '')
                            if content:
                                # 清理结果，去除特殊标记
                                ocr_text = content.replace('<|im_end|>', '').strip()
                                # 去除全角字符转半角
                                ocr_text = ocr_text.replace('．', '.')
                                break
            
            # 如果没有提取到有效内容，使用null
            if not ocr_text or ocr_text == "":
                ocr_text = "null"
                
            results.append(ocr_text)
            print(f"识别结果: {ocr_text}")
            
        except Exception as e:
            print(f"处理 {jpg_file} 时出错: {e}")
            results.append("null")
    
    # 将结果写入文件
    output_file = "qwen2b_results.txt"
    with open(output_file, 'w', encoding='utf-8') as f:
        for result in results:
            f.write(result + '\n')
    
    print(f"识别完成，结果已保存到 {output_file}")
    return results

if __name__ == "__main__":
    extract_ocr_from_images()