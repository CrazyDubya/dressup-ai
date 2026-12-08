import unittest
from dress_maker import DressMaker, OutfitData, OutfitComponent
import json
from datetime import datetime

class TestDressMaker(unittest.TestCase):
    def setUp(self):
        self.dress_maker = DressMaker()
        self.test_user_profile = {
            'height': 165,
            'weight': 60,
            'bust': 85,
            'cup_size': 'B',
            'waist': 70,
            'hips': 90,
            'shoulder_width': 38,
            'arm_length': 58,
            'username': 'test_user',
            'shoe_size': 38,
            'heel_height_preference': 7,
            'heel_width_preference': 'narrow',
            'open_toe_preference': True,
            'comfort_priority': 1
        }
        self.test_event_context = {
            'type': 'casual',
            'formality': 3,
            'season': 'summer',
            'location': 'outdoor',
            'user_profile': self.test_user_profile
        }

    def _check_outfit(self, outfit):
        """Every outfit has a top, bottom and shoes, and the shoes carry their catalogue details."""
        self.assertIsInstance(outfit, OutfitData)
        for component in ('top', 'bottom', 'shoes'):
            self.assertIsInstance(getattr(outfit, component), OutfitComponent)
        shoes = outfit.shoes.model_dump()
        for field in ('heel_height', 'heel_width', 'open_toe', 'comfort_level'):
            self.assertIsNotNone(shoes[field], f"shoes are missing {field}")
        return shoes

    def test_generate_casual_outfit(self):
        """Test generating a casual outfit."""
        outfits = self.dress_maker.generate_outfit(
            event='casual',
            num_outfits=1,
            variations_per_outfit=1,
            real_world_context=self.test_event_context
        )
        self.assertTrue(len(outfits) > 0)
        self._check_outfit(outfits[0])

    def test_generate_formal_outfit(self):
        """Test generating a formal outfit."""
        formal_context = self.test_event_context.copy()
        formal_context['type'] = 'formal'
        formal_context['formality'] = 8
        outfits = self.dress_maker.generate_outfit(
            event='formal',
            num_outfits=1,
            variations_per_outfit=1,
            real_world_context=formal_context
        )
        self.assertTrue(len(outfits) > 0)
        self._check_outfit(outfits[0])

    @unittest.expectedFailure
    def test_shoes_follow_user_preferences(self):
        """Shoes should follow the user's heel, toe and comfort preferences.

        Not built yet: DressMaker never reads heel_height_preference,
        heel_width_preference, open_toe_preference or comfort_priority, and no
        shoe in its catalogue has a 7 cm narrow open-toe heel. Remove the
        expectedFailure marker once that feature exists.
        """
        outfits = self.dress_maker.generate_outfit(
            event='formal',
            num_outfits=1,
            variations_per_outfit=1,
            real_world_context=self.test_event_context
        )
        shoes = self._check_outfit(outfits[0])
        self.assertTrue(abs(shoes['heel_height'] - self.test_user_profile['heel_height_preference']) <= 2)
        self.assertEqual(shoes['heel_width'], self.test_user_profile['heel_width_preference'])
        self.assertEqual(shoes['open_toe'], self.test_user_profile['open_toe_preference'])
        self.assertTrue(shoes['comfort_level'] <= 5)  # comfort_priority=1 should allow a less comfortable shoe

    def test_outfit_validation(self):
        """Test outfit validation."""
        valid_outfit = self.dress_maker.generate_outfit(
            event='casual', num_outfits=1, variations_per_outfit=1,
            real_world_context=self.test_event_context
        )[0]
        self.assertTrue(self.dress_maker._validate_outfit_data(valid_outfit))

        # A plain dict, or an outfit missing its shoes, is not valid outfit data
        invalid_outfit = {
            'top': {'description': 'Test top'},
            'bottom': {'description': 'Test bottom'}
        }
        self.assertFalse(self.dress_maker._validate_outfit_data(invalid_outfit))
        no_shoes = valid_outfit.model_copy()
        object.__setattr__(no_shoes, 'shoes', None)
        self.assertFalse(self.dress_maker._validate_outfit_data(no_shoes))

def test_outfit_generation():
    # Initialize DressMaker
    maker = DressMaker()
    
    # Test cases with different scenarios
    test_cases = [
        {
            "name": "Formal Evening Gala",
            "event": "gala",
            "num_outfits": 1,
            "variations": 1,
            "real_world_context": {
                "user_profile": {
                    "preferred_materials": ["silk", "lace"],
                    "favorite_colors": ["black", "emerald"],
                    "style_preferences": ["elegant", "dramatic"]
                },
                "season": "winter",
                "formality": 9
            }
        },
        {
            "name": "Casual Garden Party",
            "event": "garden party",
            "num_outfits": 1,
            "variations": 1,
            "real_world_context": {
                "user_profile": {
                    "preferred_materials": ["cotton", "linen"],
                    "favorite_colors": ["pastel pink", "mint green"],
                    "style_preferences": ["feminine", "delicate"]
                },
                "season": "spring",
                "formality": 4
            }
        }
    ]
    
    results = {}
    
    for test_case in test_cases:
        print(f"\nGenerating outfit for: {test_case['name']}")
        try:
            outfits = maker.generate_outfit(
                event=test_case['event'],
                num_outfits=test_case['num_outfits'],
                variations_per_outfit=test_case['variations'],
                real_world_context=test_case['real_world_context']
            )
            
            # Convert outfits to dict for JSON serialization
            outfit_dicts = []
            for outfit in outfits:
                outfit_dict = outfit.model_dump()
                outfit_dicts.append(outfit_dict)
            
            results[test_case['name']] = outfit_dicts
            print(f"Successfully generated outfit for {test_case['name']}")
            
        except Exception as e:
            print(f"Error generating outfit for {test_case['name']}: {str(e)}")
            results[test_case['name']] = {"error": str(e)}
    
    # Save results to file
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"dress_maker_test_results_{timestamp}.json"
    with open(filename, 'w') as f:
        json.dump(results, f, indent=2)
    
    print(f"\nTest results saved to {filename}")
    return results

if __name__ == "__main__":
    test_outfit_generation() 