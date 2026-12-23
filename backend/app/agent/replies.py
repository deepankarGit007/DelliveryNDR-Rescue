"""Everything the bot can say. All text is fixed, so it cannot promise money."""
from __future__ import annotations

from datetime import date

LANGUAGES = ("en", "hinglish", "hi", "ta")

DAY_NAMES = {
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    "hinglish": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    "hi": ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"],
    "ta": ["திங்கள்", "செவ்வாய்", "புதன்", "வியாழன்", "வெள்ளி", "சனி", "ஞாயிறு"],
}
MONTH_NAMES = {
    "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
    "hinglish": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
    "hi": "जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
    "ta": "ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்".split(),
}
NEAR_DAYS = {
    "en": ["today", "tomorrow"], "hinglish": ["aaj", "kal"], "hi": ["आज", "कल"], "ta": ["இன்று", "நாளை"],
}
SLOT_NAMES = {
    "en": {"morning": "morning", "afternoon": "afternoon", "evening": "evening"},
    "hinglish": {"morning": "subah", "afternoon": "dopahar", "evening": "shaam"},
    "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
    "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"},
}

TEXT = {
    "hello": {
        "en": "Hi! This is Dellivery about your {brand} order ({item}).",
        "hinglish": "Namaste! Dellivery se, aapke {brand} order ({item}) ke baare mein.",
        "hi": "नमस्ते! Dellivery से, आपके {brand} ऑर्डर ({item}) के बारे में।",
        "ta": "வணக்கம்! உங்கள் {brand} ஆர்டர் ({item}) பற்றி Dellivery-யிலிருந்து.",
    },
    "open_CUSTOMER_NOT_REACHABLE": {
        "en": "We tried to deliver it but could not reach you. Which day and time suits you: morning, afternoon or evening?",
        "hinglish": "Hum deliver karne aaye the par aapse baat nahi ho payi. Kis din aur kis time bhejein: subah, dopahar ya shaam?",
        "hi": "हम डिलीवरी के लिए आए थे पर आपसे संपर्क नहीं हो पाया। किस दिन और किस समय भेजें: सुबह, दोपहर या शाम?",
        "ta": "டெலிவரி செய்ய வந்தோம், ஆனால் உங்களைத் தொடர்பு கொள்ள முடியவில்லை. எந்த நாள், எந்த நேரம் வரலாம்: காலை, மதியம் அல்லது மாலை?",
    },
    "open_FUTURE_DELIVERY_REQUESTED": {
        "en": "You asked us to come later. Which day and time suits you: morning, afternoon or evening?",
        "hinglish": "Aapne baad mein aane ko kaha tha. Kis din aur kis time bhejein: subah, dopahar ya shaam?",
        "hi": "आपने बाद में आने को कहा था। किस दिन और किस समय भेजें: सुबह, दोपहर या शाम?",
        "ta": "பிறகு வரச் சொன்னீர்கள். எந்த நாள், எந்த நேரம் வரலாம்: காலை, மதியம் அல்லது மாலை?",
    },
    "open_ADDRESS_ISSUE": {
        "en": "We could not find your address. Please send your house number and street, a landmark and the 6-digit pincode.",
        "hinglish": "Humein aapka address nahi mila. Ghar ka number aur gali, ek landmark aur 6 digit ka pincode bhej dijiye.",
        "hi": "हमें आपका पता नहीं मिला। कृपया मकान नंबर और गली, एक लैंडमार्क और 6 अंकों का पिनकोड भेजिए।",
        "ta": "உங்கள் முகவரியைக் கண்டுபிடிக்க முடியவில்லை. வீட்டு எண் மற்றும் தெரு, ஒரு அடையாள இடம், 6 இலக்க பின்கோடு அனுப்புங்கள்.",
    },
    "open_CUSTOMER_REFUSED": {
        "en": "The delivery was not accepted. Would you like it on another day, or should we return it to the seller?",
        "hinglish": "Delivery accept nahi hui thi. Kisi aur din bhejein, ya seller ko wapas kar dein?",
        "hi": "डिलीवरी स्वीकार नहीं हुई थी। किसी और दिन भेजें, या विक्रेता को वापस कर दें?",
        "ta": "டெலிவரி ஏற்றுக்கொள்ளப்படவில்லை. வேறு நாளில் அனுப்பவா, அல்லது விற்பனையாளருக்குத் திருப்பி அனுப்பவா?",
    },
    "open_COD_NOT_READY": {
        "en": "Cash was not ready at delivery. Would you like to pay online, or should we come another day for cash?",
        "hinglish": "Delivery ke time cash ready nahi tha. Online pay karenge, ya cash ke liye kisi aur din aayein?",
        "hi": "डिलीवरी के समय नकद तैयार नहीं था। ऑनलाइन भुगतान करेंगे, या नकद के लिए किसी और दिन आएँ?",
        "ta": "டெலிவரி நேரத்தில் பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்துகிறீர்களா, அல்லது பணத்திற்காக வேறு நாள் வரவா?",
    },
    "stop_hint": {
        "en": "Reply STOP to get no more messages.", "hinglish": "Message band karne ke liye STOP likhein.",
        "hi": "मैसेज बंद करने के लिए STOP लिखें।", "ta": "செய்திகளை நிறுத்த STOP என்று அனுப்புங்கள்.",
    },
    "ask_day": {
        "en": "Which day and time should we come: morning, afternoon or evening? Available days: {days}.",
        "hinglish": "Kis din aur kis time aayein: subah, dopahar ya shaam? Hum in dinon mein aa sakte hain: {days}.",
        "hi": "किस दिन और किस समय आएँ: सुबह, दोपहर या शाम? हम इन दिनों आ सकते हैं: {days}।",
        "ta": "எந்த நாள், எந்த நேரம் வரலாம்: காலை, மதியம் அல்லது மாலை? நாங்கள் வரக்கூடிய நாட்கள்: {days}.",
    },
    "ask_slot": {
        "en": "{day}: which time suits you, {slots}?", "hinglish": "{day} ko kis time: {slots}?",
        "hi": "{day} को किस समय: {slots}?", "ta": "{day} எந்த நேரம்: {slots}?",
    },
    "confirm_slot": {
        "en": "We will deliver {day}, {slot}. Is that correct?", "hinglish": "Hum {day}, {slot} ko deliver karenge. Sahi hai?",
        "hi": "हम {day}, {slot} को डिलीवरी करेंगे। सही है?", "ta": "{day}, {slot} டெலிவரி செய்கிறோம். சரியா?",
    },
    "not_available": {
        "en": "We cannot deliver at the time you asked. We deliver up to 3 days ahead and not on Sundays.",
        "hinglish": "Us time par delivery nahi ho sakti. Hum 3 din aage tak deliver karte hain, Sunday ko nahi.",
        "hi": "उस समय डिलीवरी नहीं हो सकती। हम 3 दिन आगे तक डिलीवरी करते हैं, रविवार को नहीं।",
        "ta": "நீங்கள் கேட்ட நேரத்தில் டெலிவரி செய்ய முடியாது. 3 நாட்களுக்குள் மட்டும் டெலிவரி செய்கிறோம், ஞாயிறு இல்லை.",
    },
    "confirm_address": {
        "en": "New address: {address}. Is that correct?", "hinglish": "Naya address: {address}. Sahi hai?",
        "hi": "नया पता: {address}। सही है?", "ta": "புதிய முகவரி: {address}. சரியா?",
    },
    "bad_pincode": {
        "en": "Pincode {pincode} is not valid. Please send the correct 6-digit pincode.",
        "hinglish": "Pincode {pincode} sahi nahi hai. Sahi 6 digit ka pincode bhejiye.",
        "hi": "पिनकोड {pincode} सही नहीं है। कृपया सही 6 अंकों का पिनकोड भेजिए।",
        "ta": "பின்கோடு {pincode} சரியானதல்ல. சரியான 6 இலக்க பின்கோடு அனுப்புங்கள்.",
    },
    "unserved_pincode": {
        "en": "We do not deliver to pincode {pincode} yet. If this pincode is right, reply YES and our support team will help. If not, send the correct one.",
        "hinglish": "Pincode {pincode} par hum abhi deliver nahi karte. Agar yeh sahi hai to HAAN likhein, hamari support team madad karegi. Agar galat hai to sahi pincode bhejiye.",
        "hi": "पिनकोड {pincode} पर हम अभी डिलीवरी नहीं करते। अगर यह सही है तो हाँ लिखें, हमारी सपोर्ट टीम मदद करेगी। अगर गलत है तो सही पिनकोड भेजिए।",
        "ta": "பின்கோடு {pincode}-க்கு நாங்கள் இப்போது டெலிவரி செய்வதில்லை. இது சரி என்றால் ஆம் என்று எழுதுங்கள், எங்கள் சப்போர்ட் குழு உதவும். தவறு என்றால் சரியான பின்கோடு அனுப்புங்கள்.",
    },
    "ask_address": {
        "en": "Please send your correct address: house number and street, a landmark and the 6-digit pincode.",
        "hinglish": "Apna sahi address bhej dijiye: ghar ka number aur gali, ek landmark aur 6 digit ka pincode.",
        "hi": "कृपया अपना सही पता भेजिए: मकान नंबर और गली, एक लैंडमार्क और 6 अंकों का पिनकोड।",
        "ta": "உங்கள் சரியான முகவரியை அனுப்புங்கள்: வீட்டு எண் மற்றும் தெரு, ஒரு அடையாள இடம், 6 இலக்க பின்கோடு.",
    },
    "ask_line1": {
        "en": "Please send your house number and street.", "hinglish": "Ghar ka number aur gali bhej dijiye.",
        "hi": "कृपया मकान नंबर और गली भेजिए।", "ta": "வீட்டு எண் மற்றும் தெருவை அனுப்புங்கள்.",
    },
    "ask_landmark": {
        "en": "Which landmark is nearby? If there is none, say \"no landmark\".",
        "hinglish": "Paas mein kaunsa landmark hai? Agar koi nahi hai to \"landmark nahi\" likhein.",
        "hi": "पास में कौन सा लैंडमार्क है? अगर कोई नहीं है तो \"लैंडमार्क नहीं\" लिखें।",
        "ta": "அருகில் என்ன அடையாள இடம் உள்ளது? இல்லை என்றால் \"லேண்ட்மார்க் இல்லை\" என்று எழுதுங்கள்.",
    },
    "ask_pincode": {
        "en": "What is the 6-digit pincode?", "hinglish": "6 digit ka pincode kya hai?",
        "hi": "6 अंकों का पिनकोड क्या है?", "ta": "6 இலக்க பின்கோடு என்ன?",
    },
    "confirm_prepaid": {
        "en": "We will switch this order to online payment. Is that correct?",
        "hinglish": "Is order ko online payment par kar dein? Sahi hai?",
        "hi": "इस ऑर्डर को ऑनलाइन भुगतान पर कर दें? सही है?", "ta": "இந்த ஆர்டரை ஆன்லைன் கட்டணத்திற்கு மாற்றுகிறோம். சரியா?",
    },
    "confirm_rto": {
        "en": "We will return this order to the seller. Is that correct? If you still want it, tell us a day.",
        "hinglish": "Hum yeh order seller ko wapas bhej denge. Sahi hai? Agar aapko chahiye, to din bata dijiye.",
        "hi": "हम यह ऑर्डर विक्रेता को वापस भेज देंगे। सही है? अगर आपको चाहिए, तो दिन बता दीजिए।",
        "ta": "இந்த ஆர்டரை விற்பனையாளருக்குத் திருப்பி அனுப்புகிறோம். சரியா? உங்களுக்கு வேண்டுமென்றால், ஒரு நாளைச் சொல்லுங்கள்.",
    },
    "confirm_rto_not_ordered": {
        "en": "Understood. Could someone in your family have ordered it? If not, we will return it to the seller. Is that correct?",
        "hinglish": "Samajh gaye. Kya ghar mein kisi aur ne order kiya hoga? Agar nahi, to hum ise seller ko wapas bhej denge. Sahi hai?",
        "hi": "समझ गए। क्या घर में किसी और ने ऑर्डर किया होगा? अगर नहीं, तो हम इसे विक्रेता को वापस भेज देंगे। सही है?",
        "ta": "புரிந்தது. வீட்டில் வேறு யாராவது ஆர்டர் செய்திருக்கலாமா? இல்லை என்றால், விற்பனையாளருக்குத் திருப்பி அனுப்புகிறோம். சரியா?",
    },
    "done_slot": {
        "en": "Done. Your delivery is booked for {day}, {slot}.", "hinglish": "Ho gaya. Aapki delivery {day}, {slot} ke liye book hai.",
        "hi": "हो गया। आपकी डिलीवरी {day}, {slot} के लिए बुक है।", "ta": "முடிந்தது. உங்கள் டெலிவரி {day}, {slot} பதிவு செய்யப்பட்டது.",
    },
    "done_address": {
        "en": "Done. Your address is updated.", "hinglish": "Ho gaya. Aapka address update ho gaya hai.",
        "hi": "हो गया। आपका पता अपडेट हो गया है।", "ta": "முடிந்தது. உங்கள் முகவரி மாற்றப்பட்டது.",
    },
    "done_prepaid": {
        "en": "Done. You can pay online here: {link}", "hinglish": "Ho gaya. Aap yahan online pay kar sakte hain: {link}",
        "hi": "हो गया। आप यहाँ ऑनलाइन भुगतान कर सकते हैं: {link}", "ta": "முடிந்தது. இங்கே ஆன்லைனில் செலுத்தலாம்: {link}",
    },
    "done_rto": {
        "en": "Done. The order is going back to the seller. You do not need to do anything.",
        "hinglish": "Ho gaya. Order seller ko wapas ja raha hai. Aapko kuch nahi karna hai.",
        "hi": "हो गया। ऑर्डर विक्रेता को वापस जा रहा है। आपको कुछ नहीं करना है।",
        "ta": "முடிந்தது. ஆர்டர் விற்பனையாளருக்குத் திரும்பிச் செல்கிறது. நீங்கள் எதுவும் செய்ய வேண்டியதில்லை.",
    },
    "take_time": {
        "en": "Sure, take your time. Tell us here once you have decided.",
        "hinglish": "Theek hai, aaram se sochiye. Jab decide ho jaye, yahin bata dijiye.",
        "hi": "ठीक है, आराम से सोचिए। जब तय हो जाए, यहीं बता दीजिए।",
        "ta": "சரி, யோசித்து முடிவு செய்யுங்கள். முடிவு செய்ததும் இங்கே சொல்லுங்கள்.",
    },
    "about_what": {
        "en": "I am Dellivery's automated assistant. We are the courier for your {brand} order ({item}), and it has not been delivered yet.",
        "hinglish": "Main Dellivery ka automated assistant hoon. Hum aapke {brand} order ({item}) ke courier hain, aur woh abhi deliver nahi hua hai.",
        "hi": "मैं Dellivery का ऑटोमेटेड असिस्टेंट हूँ। हम आपके {brand} ऑर्डर ({item}) के कूरियर हैं, और वह अभी डिलीवर नहीं हुआ है।",
        "ta": "நான் Dellivery-யின் தானியங்கி உதவியாளர். உங்கள் {brand} ஆர்டரின் ({item}) கூரியர் நாங்கள், அது இன்னும் டெலிவரி ஆகவில்லை.",
    },
    "about_where": {
        "en": "Your {brand} order ({item}) has not been delivered yet, because the last attempt failed.",
        "hinglish": "Aapka {brand} order ({item}) abhi deliver nahi hua hai, kyunki pichhli koshish safal nahi hui.",
        "hi": "आपका {brand} ऑर्डर ({item}) अभी डिलीवर नहीं हुआ है, क्योंकि पिछली कोशिश सफल नहीं हुई।",
        "ta": "உங்கள் {brand} ஆர்டர் ({item}) இன்னும் டெலிவரி ஆகவில்லை, ஏனெனில் கடைசி முயற்சி வெற்றி பெறவில்லை.",
    },
    "one_thing_left": {
        "en": "One thing is still needed.", "hinglish": "Bas ek baat baaki hai.", "hi": "बस एक बात बाकी है।", "ta": "ஒரே ஒரு விவரம் மட்டும் தேவை.",
    },
    "nothing_left": {
        "en": "Nothing more is needed from you.", "hinglish": "Aapko aur kuch nahi karna hai.", "hi": "आपको और कुछ नहीं करना है।", "ta": "நீங்கள் வேறு எதுவும் செய்ய வேண்டியதில்லை.",
    },
    "link_again": {
        "en": "Here is your payment link again: {link}", "hinglish": "Yeh raha aapka payment link, dobara: {link}",
        "hi": "यह रहा आपका भुगतान लिंक, दोबारा: {link}", "ta": "இதோ உங்கள் கட்டண இணைப்பு, மீண்டும்: {link}",
    },
    "where_booked": {
        "en": "Your delivery is booked for {day}, {slot}.", "hinglish": "Aapki delivery {day}, {slot} ke liye book hai.",
        "hi": "आपकी डिलीवरी {day}, {slot} के लिए बुक है।", "ta": "உங்கள் டெலிவரி {day}, {slot} பதிவு செய்யப்பட்டுள்ளது.",
    },
    "where_returning": {
        "en": "Your order is going back to the seller, as you confirmed.", "hinglish": "Aapka order seller ko wapas ja raha hai, jaisa aapne confirm kiya tha.",
        "hi": "आपका ऑर्डर विक्रेता को वापस जा रहा है, जैसा आपने कन्फ़र्म किया था।", "ta": "நீங்கள் உறுதி செய்தபடி, உங்கள் ஆர்டர் விற்பனையாளருக்குத் திரும்பிச் செல்கிறது.",
    },
    "ask_change": {
        "en": "No problem. What should we change?", "hinglish": "Koi baat nahi. Kya badalna hai?",
        "hi": "कोई बात नहीं। क्या बदलना है?", "ta": "பரவாயில்லை. எதை மாற்ற வேண்டும்?",
    },
    "no_promise": {
        "en": "I cannot offer discounts or refunds here. We can deliver on another day, or return the order to the seller. Which do you prefer?",
        "hinglish": "Main yahan discount ya refund nahi de sakta. Hum kisi aur din deliver kar sakte hain, ya order seller ko wapas bhej sakte hain. Aap kya chahenge?",
        "hi": "मैं यहाँ छूट या रिफंड नहीं दे सकता। हम किसी और दिन डिलीवरी कर सकते हैं, या ऑर्डर विक्रेता को वापस भेज सकते हैं। आप क्या चाहेंगे?",
        "ta": "இங்கே தள்ளுபடி அல்லது பணத்தைத் திரும்பத் தர இயலாது. வேறு நாளில் டெலிவரி செய்யலாம், அல்லது ஆர்டரைத் திருப்பி அனுப்பலாம். எது வேண்டும்?",
    },
    "no_promise_short": {
        "en": "I cannot offer discounts or refunds here.", "hinglish": "Main yahan discount ya refund nahi de sakta.",
        "hi": "मैं यहाँ छूट या रिफंड नहीं दे सकता।", "ta": "இங்கே தள்ளுபடி அல்லது பணத்தைத் திரும்பத் தர இயலாது.",
    },
    "steer": {
        "en": "I can only help with your delivery.", "hinglish": "Main sirf aapki delivery mein madad kar sakta hoon.",
        "hi": "मैं सिर्फ़ आपकी डिलीवरी में मदद कर सकता हूँ।", "ta": "உங்கள் டெலிவரிக்கு மட்டுமே என்னால் உதவ முடியும்.",
    },
    "close_politely": {
        "en": "Sorry for the trouble. I will stop here. If you need help with this order, our support team can assist you.",
        "hinglish": "Pareshani ke liye maaf kijiye. Main yahin rukta hoon. Is order mein madad chahiye to hamari support team aapki madad karegi.",
        "hi": "परेशानी के लिए माफ़ कीजिए। मैं यहीं रुकता हूँ। इस ऑर्डर में मदद चाहिए तो हमारी सपोर्ट टीम आपकी मदद करेगी।",
        "ta": "சிரமத்திற்கு மன்னிக்கவும். இத்துடன் நிறுத்துகிறேன். இந்த ஆர்டரில் உதவி தேவைப்பட்டால், எங்கள் சப்போர்ட் குழு உதவும்.",
    },
    "opted_out": {
        "en": "You will not get any more messages from us.", "hinglish": "Ab aapko hamari taraf se koi message nahi aayega.",
        "hi": "अब आपको हमारी तरफ़ से कोई मैसेज नहीं आएगा।", "ta": "இனி எங்களிடமிருந்து உங்களுக்கு செய்தி வராது.",
    },
    "handoff": {
        "en": "I am passing this to our support team. They will contact you.", "hinglish": "Main yeh hamari support team ko de raha hoon. Woh aapse contact karenge.",
        "hi": "मैं यह हमारी सपोर्ट टीम को दे रहा हूँ। वे आपसे संपर्क करेंगे।", "ta": "இதை எங்கள் சப்போர்ட் குழுவிடம் ஒப்படைக்கிறேன். அவர்கள் உங்களைத் தொடர்பு கொள்வார்கள்.",
    },
    "not_saved": {
        "en": "I have noted this, but our system has not confirmed it yet. Our support team will check it.",
        "hinglish": "Maine note kar liya hai, par system ne abhi confirm nahi kiya. Hamari support team check karegi.",
        "hi": "मैंने नोट कर लिया है, पर सिस्टम ने अभी पुष्टि नहीं की। हमारी सपोर्ट टीम जाँच करेगी।",
        "ta": "குறித்துக்கொண்டேன், ஆனால் எங்கள் சிஸ்டம் இன்னும் உறுதி செய்யவில்லை. எங்கள் சப்போர்ட் குழு சரிபார்க்கும்.",
    },
    "reminder": {
        "en": "A reminder about your {brand} order.", "hinglish": "Aapke {brand} order ke baare mein ek reminder.",
        "hi": "आपके {brand} ऑर्डर के बारे में एक रिमाइंडर।", "ta": "உங்கள் {brand} ஆர்டர் பற்றிய நினைவூட்டல்.",
    },
    "welcome": {
        "en": "You're welcome!", "hinglish": "Aapka swagat hai!", "hi": "आपका स्वागत है!", "ta": "நன்றி!",
    },
}


# Questions for brands that do not let the bot return an order or switch it to online payment.
TEXT |= {
    "open_CUSTOMER_REFUSED_no_rto": {
        "en": "The delivery was not accepted. Would you like it on another day? If not, tell us and our support team will help.",
        "hinglish": "Delivery accept nahi hui thi. Kya kisi aur din bhejein? Agar nahi chahiye to bata dijiye, hamari support team madad karegi.",
        "hi": "डिलीवरी स्वीकार नहीं हुई थी। क्या किसी और दिन भेजें? अगर नहीं चाहिए तो बता दीजिए, हमारी सपोर्ट टीम मदद करेगी।",
        "ta": "டெலிவரி ஏற்றுக்கொள்ளப்படவில்லை. வேறு நாளில் அனுப்பவா? வேண்டாம் என்றால் சொல்லுங்கள், எங்கள் சப்போர்ட் குழு உதவும்.",
    },
    "open_COD_NOT_READY_no_prepaid": {
        "en": "Cash was not ready at delivery. Which day and time should we come again: morning, afternoon or evening?",
        "hinglish": "Delivery ke time cash ready nahi tha. Dobara kis din aur kis time aayein: subah, dopahar ya shaam?",
        "hi": "डिलीवरी के समय नकद तैयार नहीं था। दोबारा किस दिन और किस समय आएँ: सुबह, दोपहर या शाम?",
        "ta": "டெலிவரி நேரத்தில் பணம் தயாராக இல்லை. மீண்டும் எந்த நாள், எந்த நேரம் வரலாம்: காலை, மதியம் அல்லது மாலை?",
    },
}

# A tone changes only greetings and closings. Questions, read-backs and the
# "no discounts" reply stay the same for every brand.
TONES = {
    "standard": {},
    "warm": {
        "hello": {
            "en": "Hi there! 👋 Dellivery here, about your {brand} order ({item}).",
            "hinglish": "Hello ji! 👋 Dellivery se, aapke {brand} order ({item}) ke baare mein.",
            "hi": "नमस्ते जी! 👋 Dellivery से, आपके {brand} ऑर्डर ({item}) के बारे में।",
            "ta": "வணக்கம்! 👋 உங்கள் {brand} ஆர்டர் ({item}) பற்றி Dellivery-யிலிருந்து பேசுகிறோம்.",
        },
        "done_slot": {
            "en": "All set! 😊 Your delivery is booked for {day}, {slot}.",
            "hinglish": "Ho gaya ji! 😊 Aapki delivery {day}, {slot} ke liye book hai.",
            "hi": "हो गया जी! 😊 आपकी डिलीवरी {day}, {slot} के लिए बुक है।",
            "ta": "முடிந்தது! 😊 உங்கள் டெலிவரி {day}, {slot} பதிவு செய்யப்பட்டது.",
        },
        "welcome": {
            "en": "Happy to help! 😊", "hinglish": "Khushi hui madad karke! 😊", "hi": "मदद करके खुशी हुई! 😊", "ta": "உதவியதில் மகிழ்ச்சி! 😊",
        },
    },
    "formal": {
        "hello": {
            "en": "Good day. This is Dellivery, regarding your {brand} order ({item}).",
            "hinglish": "Namaskar. Yeh message Dellivery ki taraf se aapke {brand} order ({item}) ke baare mein hai.",
            "hi": "नमस्कार। यह संदेश Dellivery की ओर से आपके {brand} ऑर्डर ({item}) के विषय में है।",
            "ta": "வணக்கம். உங்கள் {brand} ஆர்டர் ({item}) தொடர்பாக Dellivery-யிலிருந்து எழுதுகிறோம்.",
        },
        "done_slot": {
            "en": "Your delivery is confirmed for {day}, {slot}. Thank you.",
            "hinglish": "Aapki delivery {day}, {slot} ke liye confirm ho gayi hai. Dhanyavaad.",
            "hi": "आपकी डिलीवरी {day}, {slot} के लिए तय हो गई है। धन्यवाद।",
            "ta": "உங்கள் டெலிவரி {day}, {slot} உறுதி செய்யப்பட்டது. நன்றி.",
        },
        "welcome": {
            "en": "Thank you for your time.", "hinglish": "Aapke samay ke liye dhanyavaad.", "hi": "आपके समय के लिए धन्यवाद।", "ta": "உங்கள் நேரத்திற்கு நன்றி.",
        },
    },
}


def say(name: str, language: str, tone: str = "standard", **values: str) -> str:
    return TONES[tone].get(name, TEXT[name])[language].format(**values)


def day_text(day: date, today: date, language: str) -> str:
    text = f"{DAY_NAMES[language][day.weekday()]} {day.day} {MONTH_NAMES[language][day.month - 1]}"
    ahead = (day - today).days
    return f"{NEAR_DAYS[language][ahead]} ({text})" if 0 <= ahead <= 1 else text


def slot_text(slot: str, language: str) -> str:
    return SLOT_NAMES[language][slot]
