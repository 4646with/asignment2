import unittest

import main
from main import extract_article_sections, extract_warning_sections, normalize_text


SAMPLE_TEXT = """
第一条 为加强管理，制定本办法。
第二条 学业预警是指对学生学习情况进行提示。
第三条 学业预警分为三个等级。
（一） 黄色预警 学生达到下列条件之一者，给予黄色预警：1. 必修课不及格课程门数≥2门。2. 平均绩点<2.0。
（二） 橙色预警 学生达到下列条件之一者，给予橙色预警：1. 必修课不及格课程门数≥3门。2. 平均绩点<1.8。
（三） 红色预警 学生达到下列条件之一者，给予红色预警：1. 必修课不及格课程门数≥4门。2. 平均绩点<1.5。
第四条 学院应及时通知学生及家长，并采取帮扶措施。
"""

REALISTIC_POLICY_TEXT = """
第一条 为进一步加强教学管理，制定本办法。
第二条 学业预警是指对学生学习情况进行提示。
第三条 学业预警分为三个等级。按预警程度由低到高依次为：黄色预警、橙色预警、红色预警。
（一） 黄色预警 学生达到下列条件之一者，给予黄色预警：1.在一学期中必修课程不及格课程门数≥2门。2.入学以来累计不及格课程门数≥4门。3.平均绩点<2.0。
（二）橙色预警 学生达到下列条件之一者，给予橙色预警：1.在一学期中必修课程不及格课程门数≥3门。2.入学以来必修课程累计不及格课程门数≥5门。3.平均绩点<1.8。
（三）红色预警 学生达到下列条件之一者，给予红色预警：1.在一学期中必修课程不及格课程门数≥4门。2.入学以来必修课程累计不及格课程门数≥7门。3.平均绩点<1.5。
第四条 对学业预警的学生，采取以下方法预警：（一）黄色预警：由辅导员和学习导师，与被预警学生进行预警谈话。（二）橙色预警：由学院向学生下达通知书，并指导学生制定学习计划。（三）红色预警：由学院向学生和家长下达通知书，辅导员通知家长到校面谈或电话沟通。
"""


class MainHelpersTest(unittest.TestCase):
    def test_normalize_text_collapses_whitespace(self):
        self.assertEqual(normalize_text("a  \n b\tc"), "a b c")

    def test_extract_article_sections_finds_articles(self):
        sections = extract_article_sections(SAMPLE_TEXT)
        self.assertEqual(len(sections), 4)
        self.assertTrue(sections[2].startswith("第三条"))
        self.assertIn("第四条", sections[3])

    def test_extract_warning_sections_finds_three_levels(self):
        sections = extract_warning_sections(SAMPLE_TEXT)
        self.assertIn("黄色预警", sections)
        self.assertIn("橙色预警", sections)
        self.assertIn("红色预警", sections)
        self.assertIn("平均绩点<1.5", sections["红色预警"])

    def test_extract_warning_sections_uses_real_subsection_headers(self):
        sections = extract_warning_sections(REALISTIC_POLICY_TEXT)
        self.assertIn("红色预警", sections)
        self.assertIn("平均绩点<1.5", sections["红色预警"])
        self.assertNotIn("黄色预警 学生达到下列条件之一者", sections["红色预警"])
        self.assertNotIn("第四条", sections["红色预警"])

    def test_answer_rule_based_query_handles_orange_case(self):
        answer = main.answer_rule_based_query(
            "绩点1.7，2门必修不及格会收到什么预警？",
            REALISTIC_POLICY_TEXT,
        )
        self.assertIsNotNone(answer)
        self.assertIn("橙色预警", answer)
        self.assertIn("平均绩点<1.8", answer)

    def test_answer_rule_based_query_handles_red_case_with_measures(self):
        answer = main.answer_rule_based_query(
            "如果一学期挂了4门必修课，会收到什么预警？会有哪些措施？",
            REALISTIC_POLICY_TEXT,
        )
        self.assertIsNotNone(answer)
        self.assertIn("红色预警", answer)
        self.assertIn("通知家长到校面谈或电话沟通", answer)


if __name__ == "__main__":
    unittest.main()
