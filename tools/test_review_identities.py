"""Model identity preservation must never remove the independent cross-review gate."""
import unittest
from review_layers import require_cross_review

class CrossReviewIdentityTests(unittest.TestCase):
    def trace(self,model):
        return {'model_proposals':[{'model':model,'execution':{'provider':'recorded execution','identity_basis':'original session record'}},{'model':'gemini-4-hydrogen-high'}],
                'model_final_opinions':{model:{'final_opinion_ko':'실제 최종 의견'},'gemini-4-hydrogen-high':{'final_opinion_ko':'실제 최종 의견'}}}
    def test_preserves_supported_original_labels(self):
        for model in ('gpt-6.1-sol','GPT, current Codex editorial session','GPT, Garam PC Codex'):
            with self.subTest(model=model):self.assertEqual(require_cross_review(self.trace(model)),{'gemini-4-hydrogen-high'})
    def test_missing_family_or_final_still_fails(self):
        for model in ('gpt-6.1-sol','GPT, current Codex editorial session'):
            trace=self.trace(model);trace['model_proposals'].pop()
            with self.assertRaises(AssertionError):require_cross_review(trace)
            trace=self.trace(model);trace['model_final_opinions'].pop(model)
            with self.assertRaises(AssertionError):require_cross_review(trace)
    def test_unknown_identity_and_missing_provenance_fail(self):
        with self.assertRaises(AssertionError):require_cross_review(self.trace('unverified GPT'))
        trace=self.trace('GPT, current Codex editorial session');trace['model_proposals'][0]['execution']={}
        with self.assertRaises(AssertionError):require_cross_review(trace)

if __name__=='__main__':unittest.main()
