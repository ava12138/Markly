#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OCR测试数据集构建脚本
根据要求从/data/lzx/Z13GS2/目录中随机选择图片构建测试数据集
"""

import os
import random
import shutil
import json
from pathlib import Path
from typing import List, Dict, Tuple
import argparse


class OCRDatasetBuilder:
    """OCR数据集构建器"""
    
    def __init__(self, source_dir: str, output_dir: str):
        """
        初始化数据集构建器
        
        Args:
            source_dir: 源数据目录
            output_dir: 输出目录
        """
        self.source_dir = Path(source_dir)
        self.output_dir = Path(output_dir)
        self.filled_questions = []  # 填空题文件列表
        self.subjective_questions = []  # 主观题文件列表
        
    def scan_all_files(self) -> Tuple[List[str], List[str]]:
        """
        扫描所有符合条件的文件
        
        Returns:
            Tuple[List[str], List[str]]: (填空题文件列表, 主观题文件列表)
        """
        print("正在扫描源数据目录...")
        
        filled_files = []
        subjective_files = []
        
        # 遍历所有学生目录
        for student_dir in self.source_dir.iterdir():
            if not student_dir.is_dir():
                continue
                
            student_id = student_dir.name
            print(f"扫描学生 {student_id} 的数据...")
            
            # 遍历所有题目目录
            for question_dir in student_dir.iterdir():
                if not question_dir.is_dir():
                    continue
                    
                question_id = question_dir.name
                
                # 扫描该题目下的所有图片文件
                for img_file in question_dir.glob("*.jpg"):
                    filename = img_file.name
                    
                    # 检查文件尾缀
                    if filename.endswith(('_13.jpg', '_14.jpg', '_15.jpg')):
                        filled_files.append(str(img_file))
                    elif filename.endswith(('_16.jpg', '_17.jpg', '_18.jpg')):
                        subjective_files.append(str(img_file))
        
        print(f"扫描完成！")
        print(f"填空题文件数量: {len(filled_files)}")
        print(f"主观题文件数量: {len(subjective_files)}")
        
        return filled_files, subjective_files
    
    def select_random_files(self, filled_files: List[str], subjective_files: List[str], 
                          filled_count: int = 900, subjective_count: int = 100) -> Tuple[List[str], List[str]]:
        """
        随机选择指定数量的文件
        
        Args:
            filled_files: 填空题文件列表
            subjective_files: 主观题文件列表
            filled_count: 需要选择的填空题数量
            subjective_count: 需要选择的主观题数量
            
        Returns:
            Tuple[List[str], List[str]]: (选中的填空题列表, 选中的主观题列表)
        """
        print(f"随机选择 {filled_count} 个填空题文件...")
        selected_filled = random.sample(filled_files, min(filled_count, len(filled_files)))
        
        print(f"随机选择 {subjective_count} 个主观题文件...")
        selected_subjective = random.sample(subjective_files, min(subjective_count, len(subjective_files)))
        
        return selected_filled, selected_subjective
    
    def create_output_structure(self):
        """创建输出目录结构"""
        # 创建主输出目录
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # 创建子目录
        (self.output_dir / "filled_questions").mkdir(exist_ok=True)
        (self.output_dir / "subjective_questions").mkdir(exist_ok=True)
        (self.output_dir / "metadata").mkdir(exist_ok=True)
    
    def copy_files(self, selected_filled: List[str], selected_subjective: List[str]) -> Dict:
        """
        复制选中的文件到输出目录
        
        Args:
            selected_filled: 选中的填空题文件列表
            selected_subjective: 选中的主观题文件列表
            
        Returns:
            Dict: 包含文件映射信息的字典
        """
        print("开始复制文件...")
        
        metadata = {
            "filled_questions": [],
            "subjective_questions": [],
            "statistics": {
                "total_filled": len(selected_filled),
                "total_subjective": len(selected_subjective),
                "total_files": len(selected_filled) + len(selected_subjective)
            }
        }
        
        # 复制填空题文件
        for i, src_path in enumerate(selected_filled):
            src_file = Path(src_path)
            # 解析文件名获取学生ID和题目信息
            filename = src_file.name
            student_id = src_file.parent.parent.name
            question_id = src_file.parent.name
            
            # 创建新的文件名格式：{学生ID}_{题目ID}_{原文件名}
            new_filename = f"{student_id}_{question_id}_{filename}"
            dst_path = self.output_dir / "filled_questions" / new_filename
            
            # 复制文件
            shutil.copy2(src_path, dst_path)
            
            # 记录元数据
            metadata["filled_questions"].append({
                "original_path": src_path,
                "new_filename": new_filename,
                "student_id": student_id,
                "question_id": question_id,
                "question_type": filename.split('_')[-1].replace('.jpg', '')
            })
            
            if (i + 1) % 100 == 0:
                print(f"已复制 {i + 1} 个填空题文件...")
        
        # 复制主观题文件
        for i, src_path in enumerate(selected_subjective):
            src_file = Path(src_path)
            filename = src_file.name
            student_id = src_file.parent.parent.name
            question_id = src_file.parent.name
            
            new_filename = f"{student_id}_{question_id}_{filename}"
            dst_path = self.output_dir / "subjective_questions" / new_filename
            
            shutil.copy2(src_path, dst_path)
            
            metadata["subjective_questions"].append({
                "original_path": src_path,
                "new_filename": new_filename,
                "student_id": student_id,
                "question_id": question_id,
                "question_type": filename.split('_')[-1].replace('.jpg', '')
            })
            
            if (i + 1) % 20 == 0:
                print(f"已复制 {i + 1} 个主观题文件...")
        
        print("文件复制完成！")
        return metadata
    
    def save_metadata(self, metadata: Dict):
        """保存元数据到JSON文件"""
        metadata_file = self.output_dir / "metadata" / "dataset_info.json"
        with open(metadata_file, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)
        
        print(f"元数据已保存到: {metadata_file}")
    
    def generate_summary_report(self, metadata: Dict):
        """生成数据集摘要报告"""
        report_file = self.output_dir / "metadata" / "summary_report.txt"
        
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write("OCR测试数据集构建报告\n")
            f.write("=" * 50 + "\n\n")
            
            f.write(f"数据集总大小: {metadata['statistics']['total_files']} 张图片\n")
            f.write(f"填空题数量: {metadata['statistics']['total_filled']} 张\n")
            f.write(f"主观题数量: {metadata['statistics']['total_subjective']} 张\n\n")
            
            # 统计各题型的分布
            filled_types = {}
            subjective_types = {}
            
            for item in metadata['filled_questions']:
                q_type = item['question_type']
                filled_types[q_type] = filled_types.get(q_type, 0) + 1
            
            for item in metadata['subjective_questions']:
                q_type = item['question_type']
                subjective_types[q_type] = subjective_types.get(q_type, 0) + 1
            
            f.write("填空题分布:\n")
            for q_type, count in sorted(filled_types.items()):
                f.write(f"  题号 {q_type}: {count} 张\n")
            
            f.write("\n主观题分布:\n")
            for q_type, count in sorted(subjective_types.items()):
                f.write(f"  题号 {q_type}: {count} 张\n")
            
            f.write(f"\n数据集位置: {self.output_dir}\n")
            f.write(f"构建时间: {metadata.get('build_time', 'N/A')}\n")
        
        print(f"摘要报告已保存到: {report_file}")
    
    def build_dataset(self, filled_count: int = 900, subjective_count: int = 100, seed: int = None):
        """
        构建完整的数据集
        
        Args:
            filled_count: 填空题数量
            subjective_count: 主观题数量
            seed: 随机种子
        """
        if seed is not None:
            random.seed(seed)
            print(f"使用随机种子: {seed}")
        
        print("开始构建OCR测试数据集...")
        print(f"目标: {filled_count} 个填空题 + {subjective_count} 个主观题")
        
        # 1. 扫描所有文件
        filled_files, subjective_files = self.scan_all_files()
        
        if len(filled_files) < filled_count:
            print(f"警告: 可用的填空题文件数量({len(filled_files)})少于请求数量({filled_count})")
            filled_count = len(filled_files)
        
        if len(subjective_files) < subjective_count:
            print(f"警告: 可用的主观题文件数量({len(subjective_files)})少于请求数量({subjective_count})")
            subjective_count = len(subjective_files)
        
        # 2. 随机选择文件
        selected_filled, selected_subjective = self.select_random_files(
            filled_files, subjective_files, filled_count, subjective_count
        )
        
        # 3. 创建输出目录结构
        self.create_output_structure()
        
        # 4. 复制文件
        metadata = self.copy_files(selected_filled, selected_subjective)
        
        # 5. 保存元数据
        self.save_metadata(metadata)
        
        # 6. 生成摘要报告
        self.generate_summary_report(metadata)
        
        print("\n数据集构建完成！")
        print(f"输出目录: {self.output_dir}")
        print(f"填空题目录: {self.output_dir / 'filled_questions'}")
        print(f"主观题目录: {self.output_dir / 'subjective_questions'}")
        print(f"元数据目录: {self.output_dir / 'metadata'}")


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description="构建OCR测试数据集")
    parser.add_argument("--source_dir", default="/data/lzx/Z13GS2", 
                       help="源数据目录路径")
    parser.add_argument("--output_dir", default="./ocr_test_dataset", 
                       help="输出目录路径")
    parser.add_argument("--filled_count", type=int, default=900, 
                       help="填空题数量")
    parser.add_argument("--subjective_count", type=int, default=100, 
                       help="主观题数量")
    parser.add_argument("--seed", type=int, default=None, 
                       help="随机种子")
    
    args = parser.parse_args()
    
    # 检查源目录是否存在
    if not os.path.exists(args.source_dir):
        print(f"错误: 源目录不存在: {args.source_dir}")
        return
    
    # 创建数据集构建器
    builder = OCRDatasetBuilder(args.source_dir, args.output_dir)
    
    # 构建数据集
    builder.build_dataset(
        filled_count=args.filled_count,
        subjective_count=args.subjective_count,
        seed=args.seed
    )


if __name__ == "__main__":
    main() 