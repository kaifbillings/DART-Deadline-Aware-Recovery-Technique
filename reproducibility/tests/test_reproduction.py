import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reproduce import service_pass, boundary_summary, checked_rows, require


class ReproductionTests(unittest.TestCase):
    def test_tcp_phase_loss_cannot_hide_in_overall_score(self):
        ref={'condition':'disconnect-long','summary':{'J':.8,'deadline_completion_rate':1},'phases':{'0-8':{'J':.8,'deadline_completion_rate':1}}}
        row=copy.deepcopy(ref);row['phases']['0-8']['J']=.79
        self.assertFalse(service_pass(row,ref))

    def test_negative_source_difference_does_not_erase_service_loss(self):
        rows=checked_rows('boundary');passes,_=boundary_summary(rows)
        self.assertEqual([[r[v] for v in ['dart-reserved','adaptive-reserved','fixed-reserved']] for r in passes],[[3,3,5],[0,0,0],[3,2,0]])
        row=next(r for r in rows if not r['service_pass'] and r['source_delta_vs_local']<0)
        self.assertFalse(row['efficiency_pass'])

    def test_missing_seed_is_rejected(self):
        rows=checked_rows('boundary')
        with self.assertRaises(ValueError):boundary_summary(rows[1:])

    def test_validation_cannot_be_disabled_by_python_optimization(self):
        with self.assertRaises(ValueError):require(False,'intentional failure')


if __name__=='__main__':unittest.main()
