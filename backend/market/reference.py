"""Static reference data: Hindi names, crop categories, default vehicle rates."""

# AGMARKNET commodity name -> (Hindi name, category, featured)
CROPS = {
    "Wheat": ("गेहूँ", "cereal", True),
    "Paddy(Dhan)(Common)": ("धान (सामान्य)", "cereal", True),
    "Rice": ("चावल", "cereal", True),
    "Maize": ("मक्का", "cereal", True),
    "Bajra(Pearl Millet/Cumbu)": ("बाजरा", "cereal", False),
    "Jowar(Sorghum)": ("ज्वार", "cereal", False),
    "Barley (Jau)": ("जौ", "cereal", False),
    "Potato": ("आलू", "vegetable", True),
    "Onion": ("प्याज", "vegetable", True),
    "Tomato": ("टमाटर", "vegetable", True),
    "Cauliflower": ("फूलगोभी", "vegetable", False),
    "Cabbage": ("पत्तागोभी", "vegetable", False),
    "Brinjal": ("बैंगन", "vegetable", False),
    "Green Chilli": ("हरी मिर्च", "vegetable", False),
    "Bhindi(Ladies Finger)": ("भिंडी", "vegetable", False),
    "Garlic": ("लहसुन", "spice", True),
    "Ginger(Green)": ("अदरक", "spice", False),
    "Mustard": ("सरसों", "oilseed", True),
    "Soyabean": ("सोयाबीन", "oilseed", True),
    "Groundnut": ("मूंगफली", "oilseed", False),
    "Bengal Gram(Gram)(Whole)": ("चना", "pulse", True),
    "Arhar (Tur/Red Gram)(Whole)": ("अरहर (तूर)", "pulse", False),
    "Green Gram (Moong)(Whole)": ("मूंग", "pulse", False),
    "Black Gram (Urd Beans)(Whole)": ("उड़द", "pulse", False),
    "Lentil (Masur)(Whole)": ("मसूर", "pulse", False),
    "Cotton": ("कपास", "fibre", True),
    "Banana": ("केला", "fruit", False),
    "Apple": ("सेब", "fruit", False),
    "Mango": ("आम", "fruit", False),
    "Turmeric": ("हल्दी", "spice", False),
    "Coriander(Leaves)": ("हरा धनिया", "spice", False),
    "Sugarcane": ("गन्ना", "other", False),
}

STATES_HI = {
    "Uttar Pradesh": "उत्तर प्रदेश", "Madhya Pradesh": "मध्य प्रदेश", "Rajasthan": "राजस्थान",
    "Maharashtra": "महाराष्ट्र", "Punjab": "पंजाब", "Haryana": "हरियाणा", "Bihar": "बिहार",
    "Gujarat": "गुजरात", "West Bengal": "पश्चिम बंगाल", "Karnataka": "कर्नाटक", "Telangana": "तेलंगाना",
    "Andhra Pradesh": "आंध्र प्रदेश", "Tamil Nadu": "तमिलनाडु", "Kerala": "केरल", "Odisha": "ओडिशा",
    "Chattisgarh": "छत्तीसगढ़", "Chhattisgarh": "छत्तीसगढ़", "Jharkhand": "झारखंड", "Uttrakhand": "उत्तराखंड",
    "Uttarakhand": "उत्तराखंड", "Himachal Pradesh": "हिमाचल प्रदेश", "Jammu and Kashmir": "जम्मू और कश्मीर",
    "Assam": "असम", "NCT of Delhi": "दिल्ली", "Goa": "गोवा", "Tripura": "त्रिपुरा", "Meghalaya": "मेघालय",
    "Nagaland": "नागालैंड", "Manipur": "मणिपुर", "Mizoram": "मिज़ोरम", "Sikkim": "सिक्किम",
    "Arunachal Pradesh": "अरुणाचल प्रदेश", "Chandigarh": "चंडीगढ़", "Puducherry": "पुडुचेरी",
}

# Indicative hire rates (2024-25, North India). Editable in Django admin;
# farmers can always override the transport cost in the calculator.
VEHICLES = [
    # name, hindi, capacity qtl, ₹/km, minimum charge, return factor
    ("Tractor-trolley", "ट्रैक्टर-ट्रॉली", 40, 28, 800, 1.6),
    ("Mini truck (Tata Ace / Chhota Hathi)", "छोटा हाथी / मिनी ट्रक", 12, 18, 500, 1.6),
    ("Pickup (Bolero / Dost)", "पिकअप (बोलेरो)", 20, 22, 700, 1.6),
    ("Truck (9-10 tonne)", "ट्रक (9-10 टन)", 95, 45, 2500, 1.5),
]

_CATEGORY_KEYWORDS = [
    ("pulse", ["gram", "dal", "moong", "urd", "masur", "arhar", "tur", "lentil", "peas", "rajma", "lobia"]),
    ("oilseed", ["mustard", "soya", "groundnut", "sesam", "til", "sunflower", "castor", "linseed", "rapeseed", "copra"]),
    ("cereal", ["wheat", "paddy", "rice", "maize", "bajra", "jowar", "barley", "ragi", "millet"]),
    ("spice", ["chilli dry", "turmeric", "coriander", "cumin", "jeera", "garlic", "ginger", "pepper", "cardamom", "methi"]),
    ("fibre", ["cotton", "jute", "kapas"]),
    ("fruit", ["apple", "banana", "mango", "orange", "grapes", "papaya", "guava", "pomegranate", "lemon", "water melon", "pineapple", "mousambi"]),
    ("vegetable", ["potato", "onion", "tomato", "cabbage", "cauliflower", "brinjal", "bhindi", "gourd", "carrot", "radish", "beans", "capsicum", "spinach", "pumpkin", "cucumber", "green chilli", "peas wet", "colacasia", "methi(leaves)"]),
]


def guess_category(name: str) -> str:
    if name in CROPS:
        return CROPS[name][1]
    low = name.lower()
    for cat, words in _CATEGORY_KEYWORDS:
        if any(w in low for w in words):
            return cat
    return "other"
