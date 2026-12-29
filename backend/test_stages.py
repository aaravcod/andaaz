import unittest

from .practice import DEMOS
from .stages import STAGES, spoken


class StagesTest(unittest.TestCase):
    def test_every_starter_lesson_has_matching_stages(self):
        self.assertEqual(set(STAGES), set(DEMOS))
        for title, guides in STAGES.items():
            shape = [list(s["signs"]) for s in guides["en"]["steps"]]
            for code, guide in guides.items():
                with self.subTest(title=title, language=code):
                    self.assertEqual(len(guide["steps"]), 3)
                    self.assertEqual([list(s["signs"]) for s in guide["steps"]], shape)
                    self.assertTrue(guide["question"] and all(spoken(guide)))


if __name__ == "__main__":
    unittest.main()
