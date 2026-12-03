"""比較提示必須遵從既有指標字典，不推測指標好壞或改變量測條件。"""
import unittest
from unittest.mock import Mock,patch
from src.report_numeric import query


class ComparisonDirectionTests(unittest.TestCase):
    def value(self,direction,units=('Mbps','Mbps')):
        rows=[{'product_id':p,'unit':u,'average':v} for p,u,v in zip(['a','b'],units,[100,120])]
        with patch.object(query,'_product_ids',return_value=['a','b']),patch.object(query,'_rows',return_value=rows),patch('src.report_numeric.compare.load_directions',return_value={'throughput':direction}):
            return query.compare_metric(Mock(),['a','b'],'throughput','6GHz',320,direction='dl',report_type='wifi_throughput')

    def test_higher_is_better_comes_from_dictionary_without_changing_dl_dimension(self):
        value=self.value(True)
        self.assertIs(value['higher_is_better'],True)
        self.assertIn('越高越佳',value['note'])
        self.assertEqual(value['condition']['direction'],'dl')
        self.assertEqual(value['rows'][1]['average'],120)

    def test_lower_is_better_is_not_reported_as_undefined(self):
        value=self.value(False)
        self.assertIs(value['higher_is_better'],False)
        self.assertIn('越低越佳',value['note'])

    def test_unknown_direction_never_infers_a_quality_ranking(self):
        value=self.value(None)
        self.assertIsNone(value['higher_is_better'])
        self.assertIn('不得',value['note'])

    def test_unit_mismatch_is_still_not_comparable(self):
        value=self.value(True,('Mbps','Gbps'))
        self.assertFalse(value['comparable'])
        self.assertIn('不可比較',value['note'])
