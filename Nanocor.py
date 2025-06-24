from PIL import Image
from transformers import AutoTokenizer, AutoProcessor, AutoModelForImageTextToText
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

def ocr_page_with_nanonets_s(image_path, model, processor, max_new_tokens=4096):
    """
    使用Nanonets-OCR-s模型进行OCR识别
    """
    prompt = """Accurately extract all handwritten text from the image. All mathematical formulas, numbers, and symbols must be returned in LaTeX format."""
    
    image = Image.open(image_path)
    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": [
            {"type": "image", "image": f"file://{image_path}"},
            {"type": "text", "text": prompt},
        ]},
    ]
    
    text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = processor(text=[text], images=[image], padding=True, return_tensors="pt")
    inputs = inputs.to(model.device)
    
    output_ids = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
    generated_ids = [output_ids[len(input_ids):] for input_ids, output_ids in zip(inputs.input_ids, output_ids)]
    
    output_text = processor.batch_decode(generated_ids, skip_special_tokens=True, clean_up_tokenization_spaces=True)
    return output_text[0]

def extract_ocr_from_images():
    """
    从图片中提取OCR文本，使用Nanonets-OCR-s模型，优化显存使用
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
    print("正在加载Nanonets-OCR-s模型...")
    model_path = "nanonets/Nanonets-OCR-s"
    
    try:
        model = AutoModelForImageTextToText.from_pretrained(
            model_path, 
            torch_dtype="auto", 
            device_map=device_map,
            attn_implementation="flash_attention_2"
        )
        model.eval()
        
        tokenizer = AutoTokenizer.from_pretrained(model_path)
        processor = AutoProcessor.from_pretrained(model_path)
        print("Nanonets-OCR-s模型加载完成")
        
    except Exception as e:
        print(f"模型加载失败: {e}")
        # 尝试不使用flash_attention_2
        print("尝试不使用flash_attention_2重新加载...")
        model = AutoModelForImageTextToText.from_pretrained(
            model_path, 
            torch_dtype="auto", 
            device_map=device_map
        )
        model.eval()
        
        tokenizer = AutoTokenizer.from_pretrained(model_path)
        processor = AutoProcessor.from_pretrained(model_path)
        print("Nanonets-OCR-s模型加载完成（未使用flash_attention_2）")
    
    # 获取所有jpg图片文件
    pic_dir = "/home/lzx/lib/ocr/data/pic"
    jpg_files = glob.glob(os.path.join(pic_dir, "*.jpg"))
    jpg_files.sort()  # 按文件名从小到大排序
    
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
            temp_path = f"temp_nanocor_resized_{i}.jpg"
            processed_img.save(temp_path, "JPEG", quality=85)
            
            try:
                # 使用Nanonets-OCR-s进行识别
                ocr_text = ocr_page_with_nanonets_s(temp_path, model, processor, max_new_tokens=4096)
                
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
        del model, tokenizer, processor
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        gc.collect()
        print("模型已释放，显存已清理")
    
    # 将结果写入文件
    output_file = "nanocor_results.txt"
    with open(output_file, 'w', encoding='utf-8') as f:
        for result in results:
            f.write(result + '\n')
    
    print(f"Nanonets-OCR-s识别完成，结果已保存到 {output_file}")
    return results

if __name__ == "__main__":
    extract_ocr_from_images()
