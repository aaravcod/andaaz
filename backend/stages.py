"""Three-stage "What to notice" cards for the starter lessons.

Each stage says what the learner sees, hears, smells or feels, what that
means, and what to do next. Only languages listed here get the staged card.
Other languages fall back to the plain translated signs.
"""


def stage(label, means, act, color=None, **signs):
    return {"label": label, "signs": signs, "means": means, "act": act, "color": color}


STAGES = {
    "The art of bhunao": {
        "en": {"question": "Is the masala roasted yet?", "steps": [
            stage("Not yet", "There is still water in the masala.", "Keep stirring.", "#d9532c",
                  sight="The masala looks wet and bright red.",
                  sound="The bubbling is loud, like boiling.",
                  smell="It smells of raw spices."),
            stage("Changing", "The water is drying up, so it can stick now.", "Scrape the bottom often.", "#ad4420",
                  sight="The masala turns darker and thicker.",
                  sound="The bubbling gets quieter.",
                  smell="The raw smell starts to fade."),
            stage("Ready", "The water is gone and the spices are roasted.", "Add the next ingredient.", "#7a3414",
                  sight="It is brown, with shiny oil at the edges.",
                  sound="You hear a soft, quiet sizzle.",
                  smell="It smells toasted."),
        ]},
        "hi": {"question": "क्या मसाला भुन गया?", "steps": [
            stage("अभी नहीं", "मसाले में अभी पानी है।", "चलाते रहें।", "#d9532c",
                  sight="मसाला गीला और चटक लाल दिखता है।",
                  sound="उबलने जैसी तेज़ आवाज़ आती है।",
                  smell="कच्चे मसालों की महक आती है।"),
            stage("बदल रहा है", "पानी सूख रहा है, इसलिए मसाला अब चिपक सकता है।", "तले को बार-बार खुरचें।", "#ad4420",
                  sight="मसाला गहरा और गाढ़ा होने लगता है।",
                  sound="आवाज़ धीमी होने लगती है।",
                  smell="कच्ची महक कम होने लगती है।"),
            stage("तैयार", "पानी सूख गया और मसाला भुन गया।", "अगली सामग्री डालें।", "#7a3414",
                  sight="मसाला भूरा है और किनारों पर तेल चमक रहा है।",
                  sound="हल्की, धीमी छनछनाहट सुनाई देती है।",
                  smell="भुनी हुई खुशबू आती है।"),
        ]},
        "hinglish": {"question": "Kya masala bhun gaya?", "steps": [
            stage("Abhi nahi", "Masale mein abhi paani hai.", "Chalaate rahein.", "#d9532c",
                  sight="Masala geela aur bright red dikhta hai.",
                  sound="Ubalne jaisi tez awaaz aati hai.",
                  smell="Kacche masalon ki mehak aati hai."),
            stage("Badal raha hai", "Paani sookh raha hai, isliye masala ab chipak sakta hai.", "Tale ko baar-baar khurchein.", "#ad4420",
                  sight="Masala gehra aur gaadha hone lagta hai.",
                  sound="Awaaz dheemi hone lagti hai.",
                  smell="Kacchi mehak kam hone lagti hai."),
            stage("Taiyaar", "Paani sookh gaya aur masala bhun gaya.", "Agla ingredient daalein.", "#7a3414",
                  sight="Masala brown hai aur kinaaron par tel chamak raha hai.",
                  sound="Halki, dheemi sizzle sunaai deti hai.",
                  smell="Bhuni hui khushboo aati hai."),
        ]},
    },
    "Centering clay on the wheel": {
        "en": {"question": "Is the clay centered yet?", "steps": [
            stage("Not yet", "The clay is not in the middle.", "Brace your elbows and keep pressing.",
                  touch="Your palms rock with every turn.",
                  sight="The clay wobbles as it spins."),
            stage("Changing", "The clay is moving to the middle.", "Keep your hands steady.",
                  touch="The rocking gets smaller.",
                  sight="The wobble is hard to see."),
            stage("Ready", "The clay is centered.", "Relax the pressure slowly.",
                  touch="Your palms stay still.",
                  sight="The clay spins but looks still."),
        ]},
        "hi": {"question": "क्या मिट्टी बीच में आ गई?", "steps": [
            stage("अभी नहीं", "मिट्टी अभी बीच में नहीं है।", "कोहनियाँ टिकाएँ और दबाते रहें।",
                  touch="हर चक्कर में हथेलियाँ हिलती हैं।",
                  sight="घूमते समय मिट्टी डगमगाती है।"),
            stage("बदल रहा है", "मिट्टी बीच की ओर आ रही है।", "हाथ स्थिर रखें।",
                  touch="हथेलियों का हिलना कम होने लगता है।",
                  sight="डगमगाहट मुश्किल से दिखती है।"),
            stage("तैयार", "मिट्टी बीच में आ गई है।", "दबाव धीरे-धीरे कम करें।",
                  touch="हथेलियाँ बिल्कुल नहीं हिलतीं।",
                  sight="मिट्टी घूमती है, पर रुकी हुई लगती है।"),
        ]},
        "hinglish": {"question": "Kya mitti beech mein aa gayi?", "steps": [
            stage("Abhi nahi", "Mitti abhi beech mein nahi hai.", "Kohniyaan tikayein aur dabaate rahein.",
                  touch="Har chakkar mein hatheliyaan hilti hain.",
                  sight="Ghoomte samay mitti dagmagaati hai."),
            stage("Badal raha hai", "Mitti beech ki taraf aa rahi hai.", "Haath steady rakhein.",
                  touch="Hatheliyon ka hilna kam hone lagta hai.",
                  sight="Dagmagaahat mushkil se dikhti hai."),
            stage("Taiyaar", "Mitti beech mein aa gayi hai.", "Pressure dheere-dheere kam karein.",
                  touch="Hatheliyaan bilkul nahi hiltin.",
                  sight="Mitti ghoomti hai, par ruki hui lagti hai."),
        ]},
    },
    "Growing tulsi at home": {
        "en": {"question": "Does the tulsi need water?", "steps": [
            stage("Not yet", "There is still water in the soil.", "Wait and check again later.", "#4a3222",
                  touch="The soil feels damp an inch down.",
                  sight="The soil looks dark."),
            stage("Drying", "The soil is drying from the top.", "Do not water yet. Check again soon.", "#7c5a3d",
                  touch="The surface is dry, but it is damp below.",
                  sight="The top of the soil looks lighter."),
            stage("Water now", "The plant needs water.", "Water until drops come out underneath.", "#b08d68",
                  touch="The top inch of soil feels dry.",
                  sight="The soil looks pale and dry."),
        ]},
        "hi": {"question": "क्या तुलसी को पानी चाहिए?", "steps": [
            stage("अभी नहीं", "मिट्टी में अभी पानी है।", "रुकें और बाद में फिर देखें।", "#4a3222",
                  touch="एक इंच नीचे मिट्टी नम लगती है।",
                  sight="मिट्टी गहरे रंग की दिखती है।"),
            stage("सूख रही है", "मिट्टी ऊपर से सूख रही है।", "अभी पानी न दें। थोड़ी देर बाद फिर देखें।", "#7c5a3d",
                  touch="ऊपर की मिट्टी सूखी है, पर नीचे नम है।",
                  sight="ऊपर की मिट्टी का रंग हल्का होने लगता है।"),
            stage("पानी दें", "पौधे को पानी चाहिए।", "तब तक पानी दें जब तक नीचे से बूँदें न निकलें।", "#b08d68",
                  touch="ऊपर की एक इंच मिट्टी सूखी लगती है।",
                  sight="मिट्टी हल्के रंग की और सूखी दिखती है।"),
        ]},
        "hinglish": {"question": "Kya tulsi ko paani chahiye?", "steps": [
            stage("Abhi nahi", "Mitti mein abhi paani hai.", "Rukein aur baad mein phir dekhein.", "#4a3222",
                  touch="Ek inch neeche mitti nam lagti hai.",
                  sight="Mitti gehre rang ki dikhti hai."),
            stage("Sookh rahi hai", "Mitti upar se sookh rahi hai.", "Abhi paani na dein. Thodi der baad phir dekhein.", "#7c5a3d",
                  touch="Upar ki mitti sookhi hai, par neeche nam hai.",
                  sight="Upar ki mitti ka rang halka hone lagta hai."),
            stage("Paani dein", "Paudhe ko paani chahiye.", "Tab tak paani dein jab tak neeche se boondein na niklein.", "#b08d68",
                  touch="Upar ki ek inch mitti sookhi lagti hai.",
                  sight="Mitti halke rang ki aur sookhi dikhti hai."),
        ]},
    },
    "Your first chain stitch": {
        "en": {"question": "Is the loop right?", "steps": [
            stage("Too tight", "The thread is pulling on the cloth.", "Ease the thread a little.",
                  sight="The cloth bunches up around the loop.",
                  touch="The thread feels tight."),
            stage("Changing", "The pinch is going away.", "Let the loop settle.",
                  sight="The loop opens, but it is not flat yet.",
                  touch="The thread moves easily."),
            stage("Ready", "The loop has the right shape.", "Make a tiny stitch over the tip.",
                  sight="The loop lies flat without pinching.",
                  touch="The cloth feels smooth under your finger."),
        ]},
        "hi": {"question": "क्या फंदा सही है?", "steps": [
            stage("बहुत कसा", "धागा कपड़े को खींच रहा है।", "धागा थोड़ा ढीला करें।",
                  sight="फंदे के आसपास कपड़ा सिकुड़ जाता है।",
                  touch="धागा कसा हुआ लगता है।"),
            stage("बदल रहा है", "खिंचाव कम हो रहा है।", "फंदे को अपनी जगह बैठने दें।",
                  sight="फंदा खुल रहा है, पर अभी सपाट नहीं है।",
                  touch="धागा आसानी से सरकता है।"),
            stage("तैयार", "फंदे का आकार सही है।", "नोक पर एक छोटा टाँका लगाएँ।",
                  sight="फंदा सपाट है और कपड़ा नहीं सिकुड़ता।",
                  touch="उँगली के नीचे कपड़ा चिकना लगता है।"),
        ]},
        "hinglish": {"question": "Kya loop sahi hai?", "steps": [
            stage("Bahut tight", "Dhaaga kapde ko kheench raha hai.", "Dhaaga thoda dheela karein.",
                  sight="Loop ke aas-paas kapda sikud jaata hai.",
                  touch="Dhaaga tight lagta hai."),
            stage("Badal raha hai", "Khinchaav kam ho raha hai.", "Loop ko apni jagah baithne dein.",
                  sight="Loop khul raha hai, par abhi flat nahi hai.",
                  touch="Dhaaga aasaani se sarakta hai."),
            stage("Taiyaar", "Loop ka shape sahi hai.", "Tip par ek chhota stitch lagayein.",
                  sight="Loop flat hai aur kapda nahi sikudta.",
                  touch="Ungli ke neeche kapda smooth lagta hai."),
        ]},
    },
}


def spoken(guide):
    """Every line the card reads aloud, so its audio is saved after one play."""
    for item in (guide or {}).get("steps", []):
        yield from item["signs"].values()
        yield item["means"]
        yield item["act"]
