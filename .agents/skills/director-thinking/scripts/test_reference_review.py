import unittest


class ReferenceReview(unittest.TestCase):
    def test_rejected_reference_still_needs_evidence(self):
        from director_quality import review_references
        body = '影视创作参考\n**研究取舍**　保留视线，镜号01不遮挡人物。\n- 研究片段｜镜号01｜《测试》（测试版）导演甲｜场面走出门｜读分析[图组](https://example.org/a)｜拍法门挡住人｜舍弃需保留视线'
        self.assertFalse(review_references(body))
        self.assertFalse(review_references(body.replace('测试版','第一季第八集')))
        self.assertFalse(review_references(body.replace('导演甲','创作者乙')))
        self.assertTrue(review_references(body.replace('**研究取舍**','')))
        self.assertTrue(review_references(body.replace('保留视线，','待核，')))
        self.assertTrue(review_references(body.replace('保留视线，镜号01不遮挡人物。','')))
        for missing in ['导演甲', 'https://example.org/a', '舍弃', '拍法']:
            self.assertTrue(review_references(body.replace(missing,'')))
        self.assertTrue(review_references('影视创作参考 本场原创'))
