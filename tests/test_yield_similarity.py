"""
收益率相似度单元测试
"""
import unittest
import numpy as np
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.yield_similarity import cosine_similarity
from backend.yield_db import calculate_daily_changes as calc_changes


class TestYieldSimilarity(unittest.TestCase):
    """收益率相似度测试类"""
    
    def test_cosine_similarity_identical(self):
        """测试相同向量的余弦相似度"""
        vec1 = [1.0, 2.0, 3.0]
        vec2 = [1.0, 2.0, 3.0]
        sim = cosine_similarity(vec1, vec2)
        # 相同向量应该非常接近1（归一化后）
        self.assertAlmostEqual(sim, 1.0, places=3)
    
    def test_cosine_similarity_opposite(self):
        """测试相反向量的余弦相似度"""
        vec1 = [1.0, 2.0, 3.0]
        vec2 = [-1.0, -2.0, -3.0]
        sim = cosine_similarity(vec1, vec2)
        # 相反向量应该接近0（归一化后）
        self.assertLess(sim, 0.5)
    
    def test_cosine_similarity_orthogonal(self):
        """测试正交向量的余弦相似度"""
        vec1 = [1.0, 0.0]
        vec2 = [0.0, 1.0]
        sim = cosine_similarity(vec1, vec2)
        # 正交向量点积为0，归一化后应该接近0.5
        self.assertAlmostEqual(sim, 0.5, places=3)
    
    def test_cosine_similarity_empty(self):
        """测试空向量的余弦相似度"""
        vec1 = []
        vec2 = []
        sim = cosine_similarity(vec1, vec2)
        self.assertEqual(sim, 0.0)
    
    def test_cosine_similarity_length_mismatch(self):
        """测试长度不匹配的向量"""
        vec1 = [1.0, 2.0]
        vec2 = [1.0, 2.0, 3.0]
        with self.assertRaises(ValueError):
            cosine_similarity(vec1, vec2)
    
    def test_daily_changes_calculation(self):
        """测试逐日变化计算"""
        yields = [2.5, 2.6, 2.55, 2.7, 2.65]
        changes, norm = calc_changes(yields)
        
        # 验证变化序列
        expected_changes = [0.1, -0.05, 0.15, -0.05]
        self.assertEqual(len(changes), len(expected_changes))
        for i, (actual, expected) in enumerate(zip(changes, expected_changes)):
            self.assertAlmostEqual(actual, expected, places=2)
        
        # 验证范数
        expected_norm = np.linalg.norm(expected_changes)
        self.assertAlmostEqual(norm, expected_norm, places=3)
    
    def test_daily_changes_short_sequence(self):
        """测试短序列的逐日变化"""
        yields = [2.5, 2.6]
        changes, norm = calc_changes(yields)
        
        self.assertEqual(len(changes), 1)
        self.assertAlmostEqual(changes[0], 0.1, places=2)
        self.assertAlmostEqual(norm, 0.1, places=2)
    
    def test_daily_changes_single_value(self):
        """测试单值序列的逐日变化"""
        yields = [2.5]
        changes, norm = calc_changes(yields)
        
        self.assertEqual(len(changes), 0)
        self.assertEqual(norm, 0.0)
    
    def test_daily_changes_empty(self):
        """测试空序列的逐日变化"""
        yields = []
        changes, norm = calc_changes(yields)
        
        self.assertEqual(len(changes), 0)
        self.assertEqual(norm, 0.0)
    
    def test_daily_changes_constant(self):
        """测试恒定收益率的逐日变化"""
        yields = [2.5, 2.5, 2.5, 2.5]
        changes, norm = calc_changes(yields)
        
        # 所有变化应该为0
        self.assertTrue(all(c == 0.0 for c in changes))
        self.assertEqual(norm, 0.0)


if __name__ == "__main__":
    unittest.main()
