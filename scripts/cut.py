#!/usr/bin/env python3
"""
纯裁切模式：处理13题图片
将13题图片纵向三等分，生成13、14、15题图片并保存到相同目录
原图重命名为密号_b.jpg作为备份
不录入数据库，只做裁切和保存
"""

import logging
from PIL import Image
import os
import glob

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def cut_and_save_images(root_dir):
    """
    在指定目录中查找所有 '*_13.jpg' 图像，备份原图，
    然后将其从上到下垂直裁切成三等分，分别对应第13、14、15题。

    Args:
        root_dir (str): 包含图像的根目录。
    """
    # 使用 recursive=True 来搜索所有子目录
    search_pattern = os.path.join(root_dir, '**', '*_13.jpg')
    image_paths = glob.glob(search_pattern, recursive=True)

    print(f"在 {root_dir} 及其子目录中找到了 {len(image_paths)} 个待处理的 *_13.jpg 文件。")

    for img_path in image_paths:
        try:
            # 从 "*_13.jpg" 文件路径中提取基本名称，用于生成备份和新文件的路径
            # 例如: /path/to/student123_13.jpg -> /path/to/student123
            base_name = img_path.rsplit('_13.jpg', 1)[0]
            backup_path = f"{base_name}_b.jpg"

            # 检查备份文件是否已存在，如果存在则跳过，避免重复处理
            if os.path.exists(backup_path):
                print(f"备份文件 {backup_path} 已存在，跳过 {img_path}。")
                continue

            print(f"正在处理: {img_path}")
            
            # 关键步骤：将原图重命名为备份文件，防止数据丢失
            print(f"  -> 备份 {os.path.basename(img_path)} 到 {os.path.basename(backup_path)}")
            os.rename(img_path, backup_path)

            # 打开备份好的图像进行裁切
            with Image.open(backup_path) as img:
                width, height = img.size
                
                # 如果图片高度不能被3整除，会丢失一些像素，但通常影响不大
                crop_height = height // 3

                # 从上到下裁切成三个部分
                # crop((left, upper, right, lower))
                img_13 = img.crop((0, 0, width, crop_height))
                img_14 = img.crop((0, crop_height, width, 2 * crop_height))
                img_15 = img.crop((0, 2 * crop_height, width, height))

                # 定义新裁切图像的输出路径
                path_13 = f"{base_name}_13.jpg"
                path_14 = f"{base_name}_14.jpg"
                path_15 = f"{base_name}_15.jpg"

                # 保存三个新裁切的图像
                img_13.save(path_13)
                print(f"  -> 已保存裁切后的图像: {os.path.basename(path_13)}")
                img_14.save(path_14)
                print(f"  -> 已保存裁切后的图像: {os.path.basename(path_14)}")
                img_15.save(path_15)
                print(f"  -> 已保存裁切后的图像: {os.path.basename(path_15)}")

        except Exception as e:
            print(f"处理文件 {img_path} 时发生严重错误: {e}")
            # 如果发生错误，尝试将备份文件恢复原名
            if os.path.exists(backup_path) and not os.path.exists(img_path):
                os.rename(backup_path, img_path)
                print(f"  -> 已从备份恢复 {img_path}")


if __name__ == '__main__':
    # 请确认这是您存放原始图像的根目录（默认读取 LOCAL_IMAGE_ROOT 或手动指定）
    from dotenv import load_dotenv
    load_dotenv()
    IMAGE_ROOT_DIRECTORY = os.getenv('LOCAL_IMAGE_ROOT', '/data/lzx/images')
    
    # 检查目录是否存在
    if not os.path.isdir(IMAGE_ROOT_DIRECTORY):
        print(f"错误：目录 '{IMAGE_ROOT_DIRECTORY}' 不存在。请检查脚本中的路径或设置环境变量 LOCAL_IMAGE_ROOT。")
    else:
        cut_and_save_images(IMAGE_ROOT_DIRECTORY)
        print("\n所有图片处理完成。")