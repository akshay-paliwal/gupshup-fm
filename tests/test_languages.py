from gupshup.audio import Voice, voice_in_language
from gupshup.languages import script_language


def test_script_detection():
    assert script_language("இன்று நான் சப்பாத்தி செய்தேன்") == "ta-IN"
    assert script_language("আজ আমি রুটি বানিয়েছি") == "bn-IN"
    assert script_language("आज मैंने रोटी बनाई, बहुत tasty") == "hi-IN"
    assert script_language("Today I made roti") == "en-IN"


def test_hindi_voices_swap_for_other_languages():
    hindi = Voice("expressive-model", "ashok_hi_character")
    assert voice_in_language(hindi, "hi-IN", "male") is hindi
    assert voice_in_language(hindi, "ta-IN", "male").model == "bulbul:v3"
