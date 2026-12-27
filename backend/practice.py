"""Curated examples for starter lessons that predate sensory extraction."""


def example(cues, situation, correct, alternative, explanation):
    return {"cues": cues, "practice": {
        "situation": situation, "correct": correct,
        "alternative": alternative, "explanation": explanation,
    }}


DEMOS = {
    "The art of bhunao": example(
        {"smell": "The raw smell gives way to a toasted aroma.",
         "sight": "A glossy rim of oil appears at the edges.",
         "sound": "Bubbling settles into a quieter sizzle."},
        "Oil is showing at the edges, but the masala still smells raw. What do you do?",
        "Keep stirring and wait for a toasted aroma.",
        "Add the next ingredient now.",
        "I wait for both signs. Even when I see oil at the edges, I keep stirring until the raw smell turns to a toasted aroma.",
    ),
    "Centering clay on the wheel": example(
        {"touch": "The palms stay still instead of rocking."},
        "Your hands still rock on each turn. Is the clay ready?",
        "Keep centering with braced elbows.", "Start shaping the pot.",
        "I ease off slowly. If my palms rock, the clay still needs centering.",
    ),
    "Growing tulsi at home": example(
        {"touch": "The top inch of soil feels dry.", "sight": "Water drips from the drainage holes."},
        "The soil still feels damp an inch down. Should you water now?",
        "Wait and check the soil again later.", "Water it now.",
        "I check the first inch of soil with my finger. If it still feels damp, I wait.",
    ),
    "Your first chain stitch": example(
        {"sight": "The loop lies flat without pinching.", "touch": "The fabric feels taut in the hoop."},
        "The thread is pinching the fabric. What should you do?",
        "Ease the thread until the loop lies flat.", "Pull the thread tighter.",
        "I let the loop lie flat before I anchor the tip. Tightening it further will pinch the fabric.",
    ),
}
