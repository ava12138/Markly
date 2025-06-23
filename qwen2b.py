from PIL import Image
from transformers import Qwen2VLForConditionalGeneration, AutoTokenizer, AutoProcessor
import os
import glob
import torch
import gc

def preprocess_image(image_path, max_size=1024):
    """
    预处理图片：调整尺寸以避免显存爆炸
    
    Args:
        image_path: 图片路径
        max_size: 最大边长（像素）
    
    Returns:
        处理后的PIL Image对象
    """
    try:
        img = Image.open(image_path)
        original_size = img.size
        
        # 计算缩放比例，保持宽高比
        if max(img.width, img.height) > max_size:
            ratio = max_size / max(img.width, img.height)
            new_width = int(img.width * ratio)
            new_height = int(img.height * ratio)
            img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
            print(f"  图片已从 {original_size} 缩放至 {img.size}")
        else:
            print(f"  图片尺寸 {original_size} 无需缩放")
        
        # 确保是RGB模式
        if img.mode != 'RGB':
            img = img.convert('RGB')
            
        return img
        
    except Exception as e:
        print(f"  图片预处理失败: {e}")
        return None

def ocr_page_with_qwen2vl(image_path, model, processor, max_new_tokens=4096):
    """
    使用Qwen2-VL-OCR模型进行OCR识别
    """
    prompt = """ Accurately extract all handwritten text. All mathematical formulas, numbers, and symbols must be returned in LaTeX format. """
    
    messages = [
        {
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "image": image_path,
                },
                {"type": "text", "text": prompt},
            ],
        }
    ]
    image = Image.open(image_path)
    # 准备推理输入
    text = processor.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True
    )
    inputs = processor(
        text=[text],
        images=[image],
        padding=True,
        dtype=torch.bfloat16,
        return_tensors="pt",
    )
    inputs = inputs.to(model.device)
    
    with torch.no_grad():
        generated_ids = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
        generated_ids_trimmed = [
            out_ids[len(in_ids) :] for in_ids, out_ids in zip(inputs.input_ids, generated_ids)
        ]
        output_text = processor.batch_decode(
            generated_ids_trimmed, skip_special_tokens=True, clean_up_tokenization_spaces=True
        )
    
    return output_text[0]

def extract_ocr_from_images():
    """
    从图片中提取OCR文本，使用Qwen2-VL-OCR模型，优化显存使用
    """
    # 检查GPU可用性
    if torch.cuda.is_available():
        print(f"使用GPU: {torch.cuda.get_device_name(0)}")
        print(f"GPU显存总量: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f}GB")
        device_map = "auto"
    else:
        print("使用CPU进行推理")
        device_map = "cpu"
    
    # 初始化模型和处理器
    print("正在加载Qwen2-VL-OCR模型...")
    model_path = "prithivMLmods/Qwen2-VL-OCR-2B-Instruct"
    
    try:
        model = Qwen2VLForConditionalGeneration.from_pretrained(
            model_path, 
            torch_dtype="auto", 
            device_map=device_map,
            attn_implementation="flash_attention_2"
        )
        model.eval()
        
        processor = AutoProcessor.from_pretrained(model_path)
        print("Qwen2-VL-OCR模型加载完成")
        
    except Exception as e:
        print(f"模型加载失败: {e}")
        # 尝试不使用flash_attention_2
        print("尝试不使用flash_attention_2重新加载...")
        model = Qwen2VLForConditionalGeneration.from_pretrained(
            model_path, 
            torch_dtype="auto", 
            device_map=device_map
        )
        model.eval()
        
        processor = AutoProcessor.from_pretrained(model_path)
        print("Qwen2-VL-OCR模型加载完成（未使用flash_attention_2）")
    
    # 获取所有jpg图片文件
    pic_dir = "./input_images/answer/"
    jpg_files = glob.glob(os.path.join(pic_dir, "*.jpg"))
    
    results = []
    
    try:
        for i, jpg_file in enumerate(jpg_files):
            print(f"正在处理 ({i+1}/{len(jpg_files)}): {jpg_file}")
            
            # 显示当前显存使用情况
            if torch.cuda.is_available():
                current_memory = torch.cuda.memory_allocated() / 1024**3
                print(f"  当前显存使用: {current_memory:.2f}GB")
            
            # 预处理图片 - 关键优化！
            processed_img = preprocess_image(jpg_file, max_size=1024)
            if processed_img is None:
                print(f"  跳过损坏的图片: {jpg_file}")
                results.append("null")
                continue
            
            # 将处理后的图片保存为临时文件
            temp_path = f"temp_qwen_resized_{i}.jpg"
            processed_img.save(temp_path, "JPEG", quality=85)
            
            try:
                # 使用Qwen2-VL-OCR进行识别
                ocr_text = ocr_page_with_qwen2vl(temp_path, model, processor, max_new_tokens=4096)
                
                print(f"原始结果: {ocr_text}")  # 调试用
                
                # 如果没有提取到有效内容，使用null
                if not ocr_text or ocr_text.strip() == "":
                    ocr_text = "null"
                else:
                    # 清理结果，去除多余的空白字符
                    ocr_text = ocr_text.strip()
                    
                results.append(ocr_text)
                print(f"识别结果: {ocr_text}")
                
            except Exception as e:
                print(f"处理 {jpg_file} 时出错: {e}")
                results.append("null")
            
            finally:
                # 清理临时文件
                if os.path.exists(temp_path):
                    os.remove(temp_path)
                
                # 手动清理显存缓存
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                    gc.collect()  # 强制垃圾回收
    
    finally:
        # 最终清理
        del model, processor
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        gc.collect()
        print("模型已释放，显存已清理")
    
    # 将结果写入文件
    output_file = "qwen2b_results.txt"
    with open(output_file, 'w', encoding='utf-8') as f:
        for result in results:
            f.write(result + '\n')
    
    print(f"Qwen2-VL-OCR识别完成，结果已保存到 {output_file}")
    return results

if __name__ == "__main__":
    extract_ocr_from_images()
