"""Rules that read a customer message in English, Hinglish, Hindi or Tamil.

They only report what the message says. `flow.py` decides what to do about it.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

DIGITS = {ord(c): str(i) for base in ("०", "௦") for i, c in
          enumerate(chr(ord(base) + n) for n in range(10))}


def norm(text: str) -> str:
    """Lower-case and remove spelling differences that do not change the meaning."""
    text = unicodedata.normalize("NFC", text).translate(DIGITS).lower()
    text = text.replace("’", "'").replace("‘", "'").replace("\u200d", "").replace("\u200c", "")
    text = unicodedata.normalize("NFD", text).replace("\u093c", "")
    return unicodedata.normalize("NFC", text).replace("\u0901", "\u0902")


# Longer words that people often mistype, mapped back to the usual spelling.
OFTEN_MISTYPED = ("tomorrow", "evening", "morning", "afternoon", "dopahar", "online", "cancel", "discount", "refund",
                  "return", "payment", "address", "pincode", "landmark", "saturday", "thursday", "wednesday", "friday")

REAL_WORDS = ("cancer", "mourning", "returns")  # one letter away, but correct


def _one_slip(a: str, b: str) -> bool:
    """One letter added, missing, changed, or two swapped."""
    if a[0] != b[0] or abs(len(a) - len(b)) > 1:
        return False
    i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return (a[i + 1:] == b[i + 1:] or a[i + 1:] == b[i:] or a[i:] == b[i + 1:]
            or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:]))


def fix_typing(n: str) -> str:
    """"haaaaan" to "haan", and "tomorow evning" to "tomorrow evening"."""
    n = re.sub(r"([a-z])\1{2,}", r"\1\1", n)

    def fix(m: re.Match) -> str:
        word = m[0]
        return word if word in OFTEN_MISTYPED + REAL_WORDS else next((w for w in OFTEN_MISTYPED if _one_slip(word, w)), word)
    return re.sub(r"\b[a-z]{5,}\b", fix, n)


def _norm_pattern(pattern: str) -> str:
    """`norm` for a regular expression. Lower-casing would turn \\S into \\s, its opposite."""
    return r"\S".join(norm(part) for part in pattern.split(r"\S"))


def words(latin: str = "", hindi: str = "", tamil: str = "") -> re.Pattern:
    """Whole words for Latin and Hindi. Tamil words take endings, so only the start is fixed."""
    parts = []
    if latin:
        parts.append(rf"\b(?:{latin})\b")
    if hindi:
        parts.append(rf"(?<![\u0900-\u097f])(?:{_norm_pattern(hindi)})(?![\u0900-\u097f])")
    if tamil:
        parts.append(rf"(?<![\u0b80-\u0bff])(?:{_norm_pattern(tamil)})")
    return re.compile("|".join(parts))


NOT = r"(?:nahi|nahin|nahii|nai|nhi|nhin|nhii|nehi|mat|mt)"

STOP = words(
    r"unsubscribe|opt[ -]?out|stop (?:the |these |those |all |your |any )*(?:messages?|msgs?|sms|texts?|whatsapp|chat)"
    r"|(?:remove|delete) (?:my|this) (?:number|no|contact)|number (?:hata|delete|remove)\w*|"
    r"stop (?:it|this|messag\w*|text\w*|send\w*|contact\w*|bhejna|karo)"
    r"|(?:do not|don't|dont|never) (?:message|text|contact|msg|whatsapp)(?: me)?"
    r"|(?:message|msg|messages|sms)\w* (?:karna |bhejna )?(?:mat (?:karo|bhejo|karna|bhejna)|band kar\w*)"
    r"|(?:mat bhejo|band karo) (?:message|msg|messages)",
    "स्टॉप|(?:मैसेज|संदेश|मेसेज) (?:भेजना |करना )?(?:मत (?:भेजो|भेजिए|भेजें|करो|कीजिए|करें)|बंद (?:करो|कीजिए|करें|कर दो))",
    "ஸ்டாப்|(?:மெசேஜ்|செய்தி|மெசேஜ|செய்திகள்)\\S* (?:அனுப்ப வேண்டாம்|அனுப்பாதீர்கள்|அனுப்பாதீங்க|அனுப்புவதை நிறுத்து)")
STOP_WORD = re.compile(r"\bstop\b(?! (?:wasting|the|by|at|near|my|delivery|order)\b)")
STOP_CALLS = re.compile(r"\bstop (?:calling|ringing|phoning)\b")
# In any order: a word for messages, and a word for ending them.
MESSAGES = words(r"messages?|msgs?|messeges?|massages?|sms|texts?|texting|messaging|whatsapp|notifications?|spam\w*|spam", "मैसेज|मेसेज|मेसेज|संदेश|एसएमएस|व्हाट्सएप", "செய்தி|மெசேஜ்|மெசேஜ|மெசெஜ்|வாட்ஸ்அப்")
END = words(r"stop\w*|no more|not|don't|dont|do not|never|no|enough|" + NOT + r"|band|bandh|bnd|quit|end|block\w*|vendam|venda|niruth\w*", "बंद|मत|नहीं|नही|रोक\\S*", "வேண்டாம்|நிறுத்த|அனுப்பாத|வேணாம்")
# "I did not get any message" is a complaint, and "no, message me later" is a request.
NOT_ENDING = words(r"get|got|received?|came|aaya|aayi|mila|mili|saw|seen|dekha|padha|read|message me|text me|msg me|before|later", "आया|मिला|देखा", "வரவில்லை|கிடைக்க|பார்க்க")
# "I don't trust this message" is a doubt. Only a plain "no" word is excused by it, not "stop" or "block".
DOUBT = words(r"trust\w*|believ\w*|understand\w*|understood|samajh\w*|know\w*|sure|frauds?|scam\w*|fake|asli|genuine|open\w*|repl(?:y|ied)|who|why|kyun?|kaun|kisne|pata|yakeen|bharosa",
              "भरोसा|यकीन|समझ\\S*|फर्जी|असली|कौन|क्यों|पता", "நம்ப|புரிய|யார்|ஏன்|போலி")
END_FIRMLY = words(r"stop\w*|no more|enough|band|bandh|bnd|quit|end|block\w*|mat|mt|niruth\w*", "बंद|मत|रोक\\S*", "நிறுத்த|அனுப்பாத")
DONT_STOP = re.compile(r"\b(?:don't|dont|do not|never) stop\b(?! (?:messag|text|send|spam|call|bother|disturb)\w*)")
BUS_STOP = re.compile(r"\b(?:bus|metro|tram|auto)[ -]?stop\b|\bnon[ -]?stop\b")

ABUSE = words(
    r"idiots?|useless|stupid|fools?|morons?|f+u+c+k\w*|shit\w*|bastards?|bloody|assholes?|go to hell"
    r"|worst (?:company|service)|shut up|scam\w*|frauds?|pagal|bek[a]+r|bakwas\w*|faltu|ghatiya"
    r"|bewakoof (?:ho|log|hai|kahi)|chuti?ya\w*|madar\w*|behen\w*|bhench\w*|haram\w*|kamin\w*|saal[ae]"
    r"|gadh[ae]|(?:dimaa?g|sar|sir) (?:mat|kyun?) kha\w*|pareshan (?:mat|kar)\w*|muttal|loosu",
    "बेकार|बेवकूफ|पागल|गधे?|घटिया|बकवास|हराम\\S*|कमीने?|साले|चूतिय\\S*|मादर\\S*|परेशान मत|दिमाग मत|भाड़ में",
    "பயனற்ற|முட்டாள்|கழுதை|தொல்லை|லூசு|மோசமான|கேவல|பைத்தியம்")

MONEY = words(
    r"discounts?|refund\w*|cash ?back|\d+ ?% ?(?:off|kam)?|% off|coupon\w*|free (?:mein|me|delivery|do|de)|for free"
    r"|compensat\w*|(?:price|paise|rate|amount|daam) (?:thod[ae] |kuch )?kam|sasta|mehe?nga\w*|expensive|costly|paisa wapas|paise wapas|money back|cheaper"
    r"|thallupadi",
    "छूट|डिस्काउंट|रिफंड|पैसे वापस|पैसा वापस|कैशबैक|मुफ्त|फ्री|(?:दाम|पैसे|कीमत) (?:थोड़ा |कुछ )?कम|सस्ता|महंगा|महंगी|मुआवजा",
    "தள்ளுபடி|டிஸ்கவுண்ட்|ரீஃபண்ட்|ரீபண்ட்|பணத்தை திரும்ப|பணம் திரும்ப|இலவச|குறைத்து|விலை குறை")

# "return it" counts even next to a date; "don't want it" may be about that date only.
REFUSE_STRONG = words(
    r"cancel\w*|return (?:it|this|the|kar\w*|my)|(?:never|not|didn't|didnt|did not|haven't) (?:order\w*|place\w*)"
    r"|order " + NOT + r" (?:kiya|kiye|kia|ki|dia|diya)|order (?:hi|to|toh) " + NOT + r"|(?:mera|meri|my) order " + NOT
    + r"|not my order|[vw]a+pa?s (?:le|bhej|kar)\w*|(?:send|take) (?:it|this) back|le jao wapas|rto|kisne order|refuse\w*"
    r"|(?:bought|purchased|ordered)(?: \w+){0,3} (?:elsewhere|somewhere else|(?:another|other|different) (?:shop|store|site|app|place|website))"
    r"|(?:kahin? aur|aur kahin?|dusri jagah|doosri jagah)(?: \w+){0,2} (?:le|kharid|mang[wv]a)\w*"
    r"|order (?:seiya|panna)(?:villai|la)\w*",
    "रद्द|कैंसल|कैंसिल|वापस (?:ले|भेज|कर)\\S*|(?:ऑर्डर|आर्डर) (?:ही |तो )?(?:नहीं|नही)|लौटा\\S*|(?:कहीं और|दूसरी जगह)(?: \\S+){0,2} (?:ले|खरीद|मंगवा)\\S*",
    "ரத்து|கேன்சல்|திருப்பி|திரும்ப (?:அனுப்ப|எடு)|(?:ஆர்டர்|ஆர்டரே) (?:செய்ய|பண்ண|போட)(?:வில்லை|வே இல்லை|ல)|வேறு (?:இடத்தில்|கடையில்) வாங்கி")
SHORT_REFUSE = words(r"return|[vw]a+pa?s|cancel|return (?:please|pls|plz|only|order)|(?:please|pls|plz) return", "वापस|वापसी|रिटर्न", "ரிட்டர்ன்|திருப்பி")
REFUSE_WEAK = words(
    r"(?:don't|dont|do not|no longer|didn't) (?:want|need)(?! to\b)|(?:don't|dont|do not|no longer) want to (?:receive|take|accept|keep|buy|get|have)|not interested|" + NOT + r" (?:chahiye|chaiye|chahie|lena|lunga|lungi)"
    r"|(?:chahiye|chaiye) (?:hi )?" + NOT + r"|venda+m?",
    "(?:नहीं|नही) (?:चाहिए|चाहिये|लेना|लूंगा|लूंगी)|(?:चाहिए|चाहिये) (?:ही )?(?:नहीं|नही)", "வேண்டாம்|தேவையில்லை|தேவை இல்லை")
NOT_REFUSING = words(
    # "cancel tomorrow, come thursday" cancels a day, not the order
    r"cancel(?: it)?(?: for| the)?(?: delivery| slot)?(?: for| on)? (?:today|tomorrow|kal|aaj|parso|monday|tuesday|wednesday|thursday|friday|saturday|morning|evening|afternoon)(?!\W*$)|"
    r"(?:don't|dont|do not|not|never) (?:cancel|return|refuse)\w*(?: it)?|(?:cancel|return|wapas) (?:mat|nahi)(?: \w+)?"
    r"|(?:didn't|did not|not) refuse\w*(?: it)?", "(?:रद्द|कैंसल|कैंसिल|वापस) (?:मत|नहीं)(?: \\S+)?",
    "ரத்து செய்ய(?:ாதீர்கள்| வேண்டாம்)|கேன்சல் (?:பண்ண வேண்டாம்|செய்யாதீர்கள்)")
# They do want it: someone else refused it, or it was a mistake.
RELATIVES = r"(?:brother|sister|wife|husband|son|daughter|mother|mom|mum|father|dad|family|guard|watchman|security|neighbou?r|roommate|someone|somebody|bhai|behen|papa|mummy|biwi|pati|maid)"
STILL_WANTS = words(
    r"(?:i|we) (?:do |still |really |actually |definitely )*(?:want|need) (?:it|(?:this|the|my|that)(?: (?:order|parcel|package|product|item))?)(?! (?:to be|cancel\w*|return\w*|refund\w*|gone|back|removed|order|parcel|money|amount|\w+ed)\b)"
    r"|(?:refuse\w*|reject\w*|cancel\w*|return\w*|mana)(?: \w+){0,4} (?:mistake\w*|galti se|accident\w*)|(?:mistake\w*|galti se|accidentally)(?: \w+){0,3} (?:refuse\w*|reject\w*|cancel\w*|return\w*|mana|wapas)"
    rf"|{RELATIVES}\w*(?: \w+){{0,3}} (?:refuse\w*|reject\w*|mana|return(?:ed)?|sent it back|wapas)",
    "गलती से (?:\\S+ ){0,2}(?:मना|रद्द|कैंसल|कैंसिल|वापस)|मुझे (?:यह |ये |वो )?चाहिए", "தவறுதலாக|எனக்கு (?:இது |அது )?(?:வேண்டும்|வேணும்)")
NOT_ORDERED = words(r"(?:never|not|didn't|didnt|did not) (?:order|place)\w*|order (?:hi |to |toh )?" + NOT + r"\b.*|kisne order",
                    "(?:ऑर्डर|आर्डर) (?:ही |तो )?(?:नहीं|नही)", "ஆர்டர் (?:செய்ய|பண்ண)(?:வில்லை|ல)")

PREPAID = words(
    r"online|upi|g ?pay|google pay|phone ?pe|paytm|bhim|net ?banking|(?:credit|debit) card|by card|card|swipe"
    r"|(?:payment|pay) (?:ka )?link|link (?:bhej|send|do|de)\w*|send (?:me )?(?:the |a )?link|prepaid|qr",
    "ऑनलाइन|यूपीआई|गूगल पे|फोन ?पे|पेटीएम|(?:पेमेंट|भुगतान) (?:का )?लिंक|लिंक भेज\\S*|कार्ड से|प्रीपेड",
    "ஆன்லைன|யுபிஐ|யூபிஐ|கூகுள் பே|ஜிபே|போன்பே|பேடிஎம்|லிங்க்|இணையவழி|கார்டு மூலம்")
CASH = words(r"cash(?! ?back)|cod|nakad|naqad|rokda", "नकद|कैश|सीओडी", "ரொக்க|கேஷ்|பணம் (?:தயார்|தரு|கொடு|தர)")
NO_CASH = words(
    r"(?:no|not|without|don't have|didn't have|did not have|do not have|dont have|out of)(?: \w+){0,2} (?:cash|change|money)|cash(?: \w+){0,2} " + NOT
    + r"|(?:cash|paise|paisa) (?:khatam|kam)|cash (?:is |was )?(?:not|over|finished)", "(?:नकद|कैश|पैसे)(?: \\S+){0,2} (?:नहीं|नही|खत्म)", "(?:பணம்|கேஷ்|ரொக்கம்) (?:இல்லை|இல்ல)")
NOT_PREPAID = words(
    r"(?:not|don't|dont|can't|cannot|won't|no)(?: \w+){0,3} (?:online|upi|link|prepaid)"
    r"|(?:online|upi|link|prepaid)(?: \w+){0,2} " + NOT, "(?:ऑनलाइन|यूपीआई)(?: \\S+){0,2} (?:नहीं|नही)",
    "(?:ஆன்லைனில்|ஆன்லைன்)(?: \\S+){0,2} (?:முடியாது|வேண்டாம்)")

WANTS = words(
    r"(?:i|we) (?:do |still |really )?(?:want|need)|want it|yes i want|chahiye|chaiye|(?:my|mere) (?:brother|wife|husband|son|daughter|mother"
    r"|father|sister|bhai|papa|mummy|bete|beti|pati)\w*(?: \w+){0,2} (?:order\w*)|bhai ne (?:order|mangaya|manga)\w*|venum|vendum"
    r"|(?:cash|paisa|paise) (?:ready|hai|ho jayega|de dunga|rahega|rakhunga)|pay (?:by |in )?cash|deliver (?:it|kar\w*)|bhej do|try again|re-?deliver\w*"
    r"|(?:another|some other|other|different) (?:day|time)|(?:kisi )?(?:aur|dusre|doosre) din|baad mein (?:bhej|aa)\w*",
    "(?:किसी )?(?:और|दूसरे) दिन|चाहिए|चाहिये|भेज (?:दो|दीजिए)|(?:नकद|कैश) (?:दे|तैयार|है)\\S*|भाई ने", "வேறு நாள|வேண்டும்|வேணும்|தேவை|அனுப்புங்கள்|பணம் தயார்|அண்ணன்|தம்பி")
NO_BOT = words(
    r"(?:not|don't|dont|do not|no|stop)(?: \w+){0,5} (?:bots?|robots?|machine|ai|chatbots?|automated)|(?:bot|robot|machine|ai|chatbot)(?: \w+){0,4} " + NOT
    + r"|(?:real|actual|live) (?:person|human|agent|insaan|aadmi|admi)|insaan (?:se|chahiye)|agent (?:chahiye|se|please|do)|(?:need|want) (?:an? )?(?:agent|human|person)",
    "(?:बॉट|रोबोट|मशीन)(?: \\S+){0,3} (?:नहीं|नही)|(?:असली|किसी) (?:इंसान|आदमी)", "பாட்(?: \\S+){0,3} வேண்டாம்|மனிதர")
ASKS_WHAT = words(
    r"who (?:is|are|r) (?:this|you|u|these)|what(?:'s| is)? (?:this|it)(?: (?:about|for|regarding))?|regarding what|why (?:are you|r u|do you|this) (?:\w+ )?(?:messag\w*|text\w*|contact\w*|msg)"
    r"|(?:aap|tum|ye|yeh|yh) (?:log )?(?:kaun|kon)(?: \w+)?|(?:ye|yeh|yh) (?:message |msg )?(?:kya|kis\w*)(?: \w+){0,3}|kis ?(?:chiz|cheez|baare|bare|liye|bare)(?: \w+){0,4}|kya hai (?:ye|yeh|yh)"
    r"|(?:kaun|kon) (?:ho|hai|bol)\w*(?: \w+)?|which (?:order|parcel|product)|(?:kaun|kon)s[ai] (?:order|parcel|saman)|(?:are|r) (?:you|u) (?:an? )?(?:real |actual )?(?:bot|robot|real|human|person|machine|ai)|(?:aap|tum) (?:bot|robot|insaan|human|machine) (?:ho|hai|hain)|genuine|is (?:this|it|that) (?:a )?(?:scam|fraud|real|genuine|fake)|(?:fraud|scam|fake) (?:hai kya|to nahi\w*|toh nahi\w*)",
    "(?:आप|तुम|यह|ये) (?:लोग )?(?:कौन|क्या|किस)(?: \\S+){0,3}|किस (?:बारे|चीज|लिए)(?: \\S+){0,3}|कौन सा (?:ऑर्डर|पार्सल)", "நீங்கள் யார்|யார் நீங்கள்|இது என்ன|எதைப் பற்றி|என்ன ஆர்டர்|எந்த ஆர்டர்")
ASKS_WHERE = words(
    r"where(?:'s| is)? (?:my|the) (?:order|parcel|package|delivery|product|item)|(?:order|parcel|saman|delivery)(?: \w+){0,2} (?:kahan|kaha|kidhar)(?: \w+)?|(?:kahan|kaha|kidhar) (?:hai|h) (?:mera|order|parcel)"
    r"|when (?:will|is)(?: \w+){0,4} (?:come|arrive|coming|deliver\w*|reach)|(?:kab|kb) (?:tak )?(?:aa\w*|mile\w*|deliver\w*|ayega|pahuch\w*)|(?:order|parcel|delivery) status|track(?:ing)?",
    "(?:ऑर्डर|पार्सल|सामान)(?: \\S+){0,2} (?:कहां|किधर)|कब (?:तक )?(?:आ|मिल)\\S*", "(?:பார்சல்|ஆர்டர்) எங்கே|எப்போது (?:வரு|கிடைக்)")
HUMAN = words(
    r"(?:talk|speak|connect)(?: me)? (?:to|with) \w+(?: \w+)?|(?:human|real person|customer care|call me(?! (?:when|before|once|on|after|if))|executive|supervisor|manager)"
    r"|(?:kisi se|insaan se) baat|call (?:karo|kijiye|kar do)|baat (?:karni|karao|karwao)",
    "(?:किसी|इंसान|मैनेजर) से बात|कॉल (?:करो|कीजिए|करें)|बात (?:करनी|कराओ|कराइए)|कस्टमर केयर", "மேனேஜர்|கால் பண்ண|அழைக்க|பேச வேண்டும்|பேசணும்")
ADDRESS_WRONG = words(
    r"(?:address|location|pata|pin ?code)(?: \w+){0,2} (?:wrong|incorrect|incomplete|old|galat|purana|badal\w*|change\w*)|(?:wrong|old|new|different|change|galat|naya) (?:address|location|pata|pin ?code)"
    r"|(?:shifted|moved)(?: (?:to|out|house|home|from))+|(?:ghar|house|home) (?:shift|badal|change)\w*|address thappu"
    r"|(?:deliver|send|bring)(?: \w+){0,2} (?:to|at) (?:my |the |our )?(?:office|work ?place|shop|(?:another|other|different) \w+)|(?:office|dukaan|shop|dusr[ei] (?:ghar|jagah|pate)) (?:pe|par|me|mein) (?:bhej|deliver|de d|la d)\w*",
    "(?:पता|एड्रेस|पिनकोड)(?: \\S+){0,2} (?:गलत|पुराना|बदल\\S*)|(?:गलत|नया) (?:पता|एड्रेस|पिनकोड)|घर (?:बदल|शिफ्ट)\\S*",
    "(?:முகவரி|அட்ரஸ்|பின்கோடு)\\S* (?:தவறு|தப்பு|மாறி|மாற்ற)|(?:தவறான|புதிய) (?:முகவரி|அட்ரஸ்)|வீடு மாறி")
ASKS_NEXT = words(
    r"(?:is there |do you need )?any ?thing (?:more|else)(?! (?:is|was|works))|what(?:'s| is)? next|what (?:else|now)|what (?:should|do|must) i (?:have to |need to )?do|(?:is )?that(?:'?s| is)? (?:all|it)(?=\s*\?)"
    r"|(?:aur|or) kuch(?: (?:bhi|karna|chahiye|batana|baki))*(?! (?:nahi|nahin|nhi|na|mat|din|time|der|ghante))\b|ab (?:mujhe )?(?:kya|kia)(?: \w+){0,3}|kya kar(?:u|oon|un|na hai|na padega)\b(?: \w+)?|bas itna(?: \w+)?(?=\s*\?)",
    "(?:और|अब) (?:कुछ|क्या)(?! नहीं)(?: \\S+){0,3}|क्या करना है", "வேறு (?:ஏதாவது|என்ன|ஏதும்)(?: \\S+)?|(?:அடுத்து|இப்போது) என்ன(?: \\S+){0,2}")
LINK_TROUBLE = words(
    r"link(?: \w+){0,4} (?:again|dobara|dubara|phir|fir|resend)|(?:resend|send again)(?: \w+){0,3} link|(?:send|bhej\w*|share)(?: \w+){0,2} link(?: \w+){0,2} (?:again|dobara|phir)"
    r"|(?:again|dobara|phir se|fir se)(?: \w+){0,3} link|link(?: \w+){0,3} (?:not|isn't|nahi|nahin|nhi|doesn't|don't|expired?|band)(?: \w+){0,3}|(?:no|lost|deleted)(?: \w+){0,2} link",
    "लिंक(?: \\S+){0,4} (?:नहीं|दोबारा|फिर)(?: \\S+){0,3}|(?:दोबारा|फिर से)(?: \\S+){0,3} लिंक", "(?:லிங்க்|இணைப்பு)(?: \\S+){0,3} (?:மீண்டும்|வரவில்லை|திறக்கவில்லை|வேலை செய்யவில்லை)(?: \\S+){0,2}|மீண்டும்(?: \\S+){0,2} (?:லிங்க்|இணைப்பு)")
UNDECIDED = words(
    r"let me (?:check|think|ask|see|confirm)|(?:will|i'll) (?:let you know|tell you|think|check|confirm)(?: \w+)?|not sure(?: yet)?|haven't decided"
    r"|soch ?(?:ke|kar)(?: \w+){0,2}|(?:pooch|puch|dekh) ?(?:ke|kar)(?: \w+)? bata\w*|baad mein bata\w*|bata(?:ta|ti|unga|ungi|enge)(?: hoon| hu)?|yosichu\w*",
    "सोच ?कर(?: \\S+)?|(?:पूछ|देख) ?कर बता\\S*|बाद में बता\\S*|बता(?:ता|ती|ऊंगा|ऊंगी)(?: हूं)?", "யோசித்து|கேட்டு சொல்|பிறகு சொல்|அப்புறம் சொல்")
DID_NOT_CALL = re.compile(r"\b(?:didn't|did not|never|not|no ?one|nobody)(?: \w+){0,2} call(?:ed)?(?: me)?\b")
RECEIVED = words(
    r"(?:already|have|had) (?:received|got)|got (?:it|the (?:parcel|order)) already|(?:(?:parcel|order|saman) (?:to |toh )?mil|delivery (?:to |toh )?(?:mil|ho)) (?:gaya|gayi|chuka)",
    "(?:पार्सल|ऑर्डर|सामान|डिलीवरी) (?:तो )?(?:मिल|हो) (?:गया|गई|चुका)", "ஏற்கனவே (?:கிடைத்த|வந்த|வாங்கி)|கிடைத்துவிட்டது")
YES = words(
    r"yes+|yeah+|yea|yep+|yup+|ya+|sure|ok+|okay+|oka+y|okau|oaky|oky|okey|okie|k|kk|correct|crct|right|ryt|confirm\w*|perfect|fine|done|great|works"
    r"|ha+n*|hn+|h[ao]+n* ?ji|hn+ ?ji|ji|ji ?ha+n*|sahi+|sahee|sahih|shi (?:hai|h|he)|the+kh?|thi+k|thk|thik|ti+k|teek|bilk[ua]l|pakka"
    r"|kar ?do|kar ?dijiye|kardo|krdo|kr do|chale?ga|zaroor|jaroor|aa+ma+m?|ama+m?|sari|seri|seringa",
    "हां|हा|हान|हाजी|जी|सही|सहि|ठीक|ठिक|बिल्कुल|बिलकुल|पक्का|ओके|ओक|यस|कर (?:दो|दीजिए)|चलेगा|जरूर", "ஆம்|ஆமா|சரி|ஓகே|உறுதி|எஸ்")
YES_EMOJI = re.compile("[👍👌✅🙏]")
NO = words(
    r"no+|nope+|nop|nah+|not (?:correct|right|ok|okay|this|that)|wrong|incorrect|ga?la?t|change|na+hi+n?|nahee|" + NOT + r"|illai|illa|ila|thappu",
    "नहीं|नही|नहि|नही|ना|नो|गलत|बदल\\S*", "இல்லை|இல்ல|தவறு|தப்பு|மாற்ற|நோ")
SHORT_YES = re.compile(r"\W*(?:yh|y|haa+)\W*")  # only alone: "yh" can also be "yeh" (this)
SHORT_NO = re.compile(r"\W*(?:n+|na+)\W*")  # only alone: "bhej do na" is a request
NOT_NO = re.compile(r"\bno (?:problem|issue|issues|worries|prob)\b|\b(?:house|flat|plot|door|h|room|ghar|makaan) no\b|\bkoi (?:baat|dikkat|problem) (?:nahi|nahin|nhi)\b")
THANKS = words(r"thanks?|thank ?(?:you|u)|thanku|thnx|thx|ty|tysm|shukriya|dhanyav?wad|nandri", "धन्यवाद|शुक्रिया|थैंक\\S*", "நன்றி")

# --- days and slots ---

NUM = {"one": 1, "two": 2, "three": 3, "ek": 1, "do": 2, "teen": 3, "एक": 1, "दो": 2, "तीन": 3,
       "ஒரு": 1, "இரண்டு": 2, "ரெண்டு": 2, "மூன்று": 3, "மூணு": 3}
RELATIVE = [
    (7, words(r"next week|agle hafte|agle week|adutha vaaram", "अगले (?:हफ्ते|सप्ताह)", "அடுத்த வாரம்")),
    (3, words(r"narson?|tarson?", "नरसों|तरसों")),
    (2, words(r"(?:the )?day after(?! (?:\d|the\b))(?: (?:tomorrow|tomorow|tommorow|tmrw|tmr|tom))?|overmorrow|parso+n?|parson|prso|parsu|naalai maru ?naal|nalai maru ?nal|naalanaiku",
              "परसों|परसो", "நாளை மறுநாள்|நாளைமறுநாள்|நாளை மறு நாள்|நாளான்னைக்கு|நாளன்னைக்கு|மறுநாள்")),
    (1, words(r"tomorrow|tomorow|tommorow|tommorrow|tomm?or?rw|tmrw|tmr|tmw|2moro|2mrw|kal|kl|naalaiku|nalaiku|naalai|nalai|nalaikku|naalaikku", "कल", "நாளை")),
    (0, words(r"today|tonight|aaj|indru|innaiku|innaikku|inniku", "आज", "இன்று|இன்னைக்கு|இன்றே")),
]
IN_DAYS = re.compile(
    r"(?:\bin|\bafter)\s+(\d|one|two|three) days?\b|\b(\d|ek|do|teen) din (?:baad|bad|mein|me)\b|(\d|एक|दो|तीन) दिन (?:बाद|में)"
    r"|(\d|ஒரு|இரண்டு|ரெண்டு|மூன்று|மூணு) நாள்\S* (?:கழித்து|பிறகு|அப்புறம்)|\b(\d) days? (?:later|from now)\b")
WEEKDAYS = [
    words(r"monday|som(?:v|w)aa?r", "सोमवार", "திங்கள்"), words(r"tuesday|tues|mangal(?:v|w)aa?r", "मंगलवार", "செவ்வாய்"),
    words(r"wednesday|budh(?:v|w)aa?r", "बुधवार", "புதன்"), words(r"thursday|thurs|guru(?:v|w)aa?r|brihaspati(?:v|w)aa?r|veer(?:v|w)aa?r", "गुरुवार|बृहस्पतिवार|वीरवार", "வியாழ"),
    words(r"friday|shukra?(?:v|w)aa?r|jumm?a", "शुक्रवार", "வெள்ளி"), words(r"saturday|shani(?:v|w)aa?r", "शनिवार", "சனி"),
    words(r"sunday|ravi(?:v|w)aa?r|it(?:v|w)aa?r", "रविवार|इतवार", "ஞாயிறு|ஞாயிற்று")]
MONTHS = ["jan|जनवरी|ஜனவரி", "feb|फरवरी|பிப்ரவரி", "mar(?!u)|मार्च|மார்ச்", "apr|अप्रैल|ஏப்ரல்", "may|मई|மே", "jun|जून|ஜூன்",
          "jul|जुलाई|ஜூலை", "aug|अगस्त|ஆகஸ்ட்", "sep|सितंबर|செப்டம்பர்", "oct|अक्टूबर|அக்டோபர்", "nov|नवंबर|நவம்பர்", "dec|दिसंबर|டிசம்பர்"]
MONTH = "|".join(f"(?P<m{i}>(?:{norm(m)}))" for i, m in enumerate(MONTHS, 1))
DAY_MONTH = re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?:{MONTH})")
MONTH_DAY = re.compile(rf"(?<!\w)(?:{MONTH})\w* (?P<d>\d{{1,2}})(?:st|nd|rd|th)?\b")
SLASH = re.compile(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-]\d{2,4})?\b")
DAY_ONLY = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)\b(?! (?:cross|main|floor|street|block|phase|stage|road|lane|sector|avenue))|\b(\d{1,2}) (?:tarikh|tareekh|ko\b|तारीख|को(?![\u0900-\u097f])|தேதி|அன்று)")
HOLIDAYS = [((12, 25), words(r"(?<!merry )(?<!happy )(?<!after )(?<!before )(?:christmas|x ?mas)(?: day)?(?! (?:ke baad|se pehle|eve)\b)", "क्रिसमस(?! (?:के|से))", "கிறிஸ்துமஸ்")),
            ((1, 1), words(r"(?<!merry )(?<!happy )(?<!after )(?<!before )new year'?s?(?: day)?(?! (?:ke baad|se pehle|eve)\b)", "", "புத்தாண்டு அன்று")),
            ((1, 26), words(r"republic day", "गणतंत्र दिवस", "குடியரசு தின"))]

SLOTS = [
    ("morning", words(r"mornings?|mrng|mrning|subah?|subh|subha+|subeh|sbh|savere|kaalai\w*|kalaila", "सुबह|सवेरे|सुबह-सुबह|मॉर्निंग", "காலை")),
    ("afternoon", words(r"after ?noons?|aftr?noon|noon|lunch|dopah?a?r|dopehar|dophar|dophr|dupahar|dupehar|madh?iyam|mathiyam", "दोपहर|आफ्टरनून", "மதிய|பிற்பகல்|நண்பகல்")),
    ("evening", words(r"evenings?|evng|evnng|eve|sha+m|shm|saam|sam ko|night|tonight|raat|maalai|malai|saayangaalam|saayantharam", "शाम|रात|इवनिंग", "மாலை|சாயங்கால|சாயந்தர|இரவு")),
]
CLOCK = re.compile(
    r"\b(\d{1,2})(?:[:.]\d\d)?\s*(am|pm)?\s*(?:(?:-|–|to|and|se|से)\s*(\d{1,2})(?:[:.]\d\d)?\s*)?(am\b|pm\b|a\.m|p\.m|baje|बजे|மணி|o'?clock)")
ANY_TIME = words(r"any ?time|any slot|kabhi bhi|kisi bhi (?:time|samay|waqt)|koi bhi (?:time|slot)|whole day|all day|poora din|eppo venalum|whenever|jab (?:bhi )?(?:aana|mann|marzi|chaho|aao|ho sake|time mile)(?: ho)?",
                 "कभी भी|किसी भी (?:समय|वक्त|टाइम)|पूरा दिन", "எப்போது வேண்டுமானாலும்|எப்ப வேணும்னாலும்|எந்த நேரமும்")
ANY_DAY = words(r"any ?day|(?:kisi|koi) bhi din|whenever|jab (?:bhi )?(?:chaho|marzi|aao)|everyday|any of (?:these|them)|kabhi bhi",
                "(?:किसी|कोई) भी दिन|कभी भी|जब चाहो", "எந்த நாள\\S* (?:ஓகே|சரி|வேண்டுமானாலும்|வேணும்னாலும்)|எப்போது வேண்டுமானாலும்|எப்ப வேணும்னாலும்")
GREETING = re.compile(r"\b(?:christmas|new year'?s?) eve\b|\bgood (?:morning|afternoon|evening|night)\b|गुड (?:मॉर्निंग|इवनिंग)|(?:காலை|மாலை|மதிய) வணக்கம்")
AWAY = words(
    r"office|busy|bahar|out of (?:town|station)|travell?ing|travel|(?:not|won't|wont|can't|cannot|nahi) (?:be )?(?:at |in )?(?:home|available|there|rahunga|rahungi|hounga)"
    r"|(?:ghar pe|available) (?:nahi|nhi|nahin)|at work|gaon|holiday|chutti", "ऑफिस|बाहर|व्यस्त|गांव|घर पर नहीं", "ஆபீஸ்|அலுவலக|வெளியூர்|பிஸி|வேலையில்|வீட்டில் இருக்க மாட்ட")
RANGE = re.compile(r"\b(?:between|from)\s+(\d{1,2})\s*(?:-|–|to|and)\s*(\d{1,2})\b")
CLAUSE = re.compile(norm(r"[,.;!?।\n]+|\b(?:but|lekin|magar|because|kyunki|kyuki|so|isliye)\b|लेकिन|क्योंकि|इसलिए"))
PAST = words(r"tha|thi|was|were|wasn't|weren't|didn't|came|aaya|aaye|aya|gaya|gaye|had", "था|थी|थे|आया|आए|गया", "வந்த(?!ால்)|இருந்த|போயிருந்த")
REQUEST = words(
    r"bhej\w*|aa ?ja\w*|aana|aao|aaiye|aa sakt\w*|de do|de dena|dedo|deliver\w*|come|send|please|pls|la do|karo|kar do|kijiye|try|possible|(?:get|have|receive) (?:it|my \w+)|mil (?:sak|ja|pa)\w*|works?|okay?|theek|chalega|vaanga|vaa|anupp\w*",
    "भेज\\S*|आ जा\\S*|आना|आओ|आइए|आइएगा|दे (?:दो|दीजिए|देना)|लाइए|कर (?:दो|दीजिए)|ठीक|चलेगा|मिल (?:सक|जा|पा)\\S*", "வாருங்கள்|கிடைக்குமா|வருமா|முடியுமா|வாங்க|அனுப்ப|கொண்டு|கொடு|தாருங்கள்")
QUESTION = re.compile(r"\?|\b(?:what|who|which|when|kaun|kya|kab)\b|कौन|क्या|कब|யார்|என்ன|எப்போது")
CORRECTION = words(r"actually|sorry|instead|rather|no|balki|change|" + NOT, "बल्कि|नहीं|माफ|बदल\\S*", "மன்னிக்க|இல்லை|மாற்ற")
NEG_AFTER = re.compile(r"^[\u0b80-\u0bff]*\W*(?:ko |को |mein |is |ku |क[ेो] )?(?:nahi|nahin|nhi|mat|not|no|won't|can't|isn't|doesn't|नहीं|नही|मत|வேண்டாம்|முடியாது|இல்லை)(?![\w\u0900-\u097f])")
NEG_BEFORE = re.compile(r"\b(?:not|except|cancel|cancel for|can't do|cannot do|don't come|not available|busy)(?: on| in the| for)?\s*$")


@dataclass
class AddressParts:
    line1: Optional[str] = None
    landmark: Optional[str] = None  # "" when the customer says there is none
    pincode: Optional[str] = None   # as written, so it may be invalid

    def __bool__(self) -> bool:
        return self.line1 is not None or self.landmark is not None or self.pincode is not None


@dataclass
class Understanding:
    language: Optional[str] = None  # None when the message does not show one
    day: Optional[date] = None
    slot: Optional[str] = None      # morning, afternoon, evening or any
    address: AddressParts = field(default_factory=AddressParts)
    stop: bool = False
    abuse: bool = False
    money: bool = False
    refuse: bool = False
    not_ordered: bool = False
    prepaid: bool = False
    wants: bool = False
    address_wrong: bool = False
    undecided: bool = False
    asks_what: bool = False   # who is writing, or about which order
    asks_where: bool = False  # where the parcel is, or when it comes
    asks_next: bool = False   # whether they still have to do something
    link_trouble: bool = False  # the payment link is lost or does not open
    cash: bool = False
    any_day: bool = False
    human: bool = False
    received: bool = False
    yes: bool = False
    no: bool = False
    thanks: bool = False
    guessed: bool = False           # by the AI model, so it needs a yes from the customer

    @property
    def has_choice(self) -> bool:
        return bool(self.refuse or self.prepaid or self.day or self.slot or self.any_day or self.address)

    @property
    def clear(self) -> bool:
        return bool(self.has_choice or self.stop or self.abuse or self.money or self.wants or self.address_wrong
                    or self.undecided or self.cash or self.asks_what or self.asks_where or self.asks_next or self.link_trouble or self.human or self.received or self.thanks)


def understand(text: str, today: date, city: str = "", expect: str = "") -> Understanding:
    """`expect` is "address" or "pincode" when the bot has just asked for one."""
    n = norm(text)
    plain = GREETING.sub(" ", n)
    u = Understanding(language=detect_language(n))
    n = DONT_STOP.sub(" ", n)
    u.stop = bool(STOP.search(n)) or bool(STOP_WORD.search(BUS_STOP.sub(" ", n)))
    u.address = parse_address(text, city, expect)
    if u.address:
        # "Morning Glory Apartments" is not a delivery slot.
        for part in (u.address.line1, u.address.landmark, u.address.pincode):
            for piece in (part or "").split(","):
                if piece.strip():
                    plain = plain.replace(norm(piece.strip()), " , ")
    plain = fix_typing(plain)
    u.day, u.slot = find_day(plain, today), find_slot(plain)
    u.any_day = not u.day and bool(ANY_DAY.search(plain))
    u.abuse, u.money = bool(ABUSE.search(fix_typing(n))), bool(MONEY.search(plain))
    kept = NOT_REFUSING.sub(" ", plain)
    strong = bool(REFUSE_STRONG.search(kept) or SHORT_REFUSE.fullmatch(YES.sub(" ", kept).strip(" .,!?।")))
    weak = bool(REFUSE_WEAK.search(kept))
    u.refuse = strong or (weak and not u.day and not u.slot and not u.address)
    if u.refuse and STILL_WANTS.search(REFUSE_WEAK.sub(" ", kept)):
        u.refuse, still_wants = False, True
    else:
        still_wants = False
    u.not_ordered = u.refuse and bool(NOT_ORDERED.search(kept))
    online, no_cash = bool(PREPAID.search(plain)) and not NOT_PREPAID.search(plain), bool(NO_CASH.search(plain))
    # "No cash" alone means they need another way to pay; "no cash today, come tomorrow" does not.
    u.prepaid = not u.refuse and (online or (no_cash and not u.day))
    u.cash = not u.refuse and not online and not no_cash and bool(CASH.search(plain))
    # "Not tomorrow" names a day only to rule it out, so they want another one.
    other_day = not u.day and mentions_day(plain) and not QUESTION.search(plain)
    u.wants = not u.refuse and (still_wants or bool(WANTS.search(kept)) or kept != plain or other_day)
    if MESSAGES.search(n) and END.search(n) and not NOT_ENDING.search(n) and (END_FIRMLY.search(n) or not DOUBT.search(n)) and not (u.day or u.slot or u.address):
        u.stop = True
    if STOP_CALLS.search(n) and u.has_choice:
        u.stop = False  # "stop calling and just deliver tomorrow"
    u.address_wrong = not u.address and bool(ADDRESS_WRONG.search(plain))
    u.undecided = bool(UNDECIDED.search(plain))
    u.asks_what, u.asks_where = bool(ASKS_WHAT.search(plain)), bool(ASKS_WHERE.search(plain))
    u.asks_next, u.link_trouble = bool(ASKS_NEXT.search(plain)), bool(LINK_TROUBLE.search(plain))
    if u.asks_what:
        u.abuse = False  # "is this a scam?" is a fair question
    asked_us = ASKS_WHAT.sub(" ", DID_NOT_CALL.sub(" ", plain))  # "are you a human?" does not ask for one
    u.human, u.received = bool(HUMAN.search(asked_us) or NO_BOT.search(asked_us)), bool(RECEIVED.search(plain))
    said = NOT_NO.sub(" ", plain)
    u.no = bool(NO.search(said) or SHORT_NO.fullmatch(said))
    u.yes = not u.no and (bool(YES.search(said)) or bool(SHORT_YES.fullmatch(said)) or bool(YES_EMOJI.search(text)) or said != plain)
    u.thanks = bool(THANKS.search(plain))
    return u


HINGLISH = words(
    r"hai|hain|ho|hoon|hu|tha|thi|nahi|nahin|nhi|mat|kal|parso|parson|aaj|subah|shaa?m|dopah?a?r|karo|kar|kya|kyun?|mera|mujhe|main|maine|ghar|"
    r"bhej|bhejo|bhejna|bhejdo|aa|jao|aao|haa?n|ji|sahi|theek|thik|chahiye|chaiye|wapas|galat|ka|ki|ke|ko|se|pe|mein|bhai|bhaiya|baad|paas|toh|"
    r"lunga|lungi|abhi|bekaa?r|pagal|kaun|batao|accha|tum|log|aap|baje|do|din|le|kuch|band")
TANGLISH = words(r"naalai\w*|nalai\w*|naalaiku|maalai|malai|kaalai\w*|vaanga|venum|vendum|venda+m?|illai|aama+m?|seri|sari|anuppunga\w*|enna|"
                 r"mathiyam|madhiyam|innaiku|innaikku|panunga|pannunga|la irunga|nandri")
ENGLISH = words(r"the|is|it|i|my|you|your|please|want|deliver|tomorrow|today|evening|morning|afternoon|yes|no|correct|wrong|not|never|can|what|when|"
                r"send|come|address|near|pay|this|are|and|will|don't|sorry|return|after|day|to|at|a|for|works?|cancel|order|ordered")


def detect_language(n: str) -> Optional[str]:
    if re.search(r"[\u0b80-\u0bff]", n):
        return "ta"
    if re.search(r"[\u0900-\u097f]", n):
        return "hi"
    tamil, hindi, english = (len(p.findall(n)) for p in (TANGLISH, HINGLISH, ENGLISH))
    if tamil > max(hindi, english) or (tamil >= 1 and hindi == 0 and english == 0):
        return "ta"
    if hindi and hindi >= english:
        return "hinglish"
    return "en" if english >= 2 else None


def _pick(mentions: list[tuple[int, int, object]], text: str):
    """The mention that counts: not negated, and the last one if the customer corrects themselves."""
    mentions = sorted(mentions, key=lambda m: m[0])
    kept = [m for m in mentions if not NEG_AFTER.match(text[m[1]:]) and not NEG_BEFORE.search(text[:m[0]])]
    if not kept:
        return None
    if len(kept) > 1 and CORRECTION.search(text[kept[0][1]:kept[-1][0]]):
        return kept[-1][2]
    return kept[0][2]


def _future_date(day: int, month: int, today: date) -> Optional[date]:
    for year in (today.year, today.year + 1):
        try:
            found = date(year, month, day)
        except ValueError:
            return None
        if found >= today:
            return found
    return None


def _about_delivery(n: str) -> str:
    """Blanks out clauses about the past or being away: "kal ghar pe nahi tha", "kal office me rahunga"."""
    start, text = 0, ""
    for m in [*CLAUSE.finditer(n), None]:
        clause = n[start: m.start() if m else len(n)]
        skip = (PAST.search(clause) or AWAY.search(clause)) and not REQUEST.search(clause)
        text += " " * len(clause) if skip else clause
        if m:
            text += m.group()
            start = m.end()
    return text


def mentions_day(n: str) -> bool:
    return any(p.search(n) for _, p in RELATIVE) or any(p.search(n) for p in WEEKDAYS)


def find_day(n: str, today: date) -> Optional[date]:
    text = _about_delivery(n)
    found: list[tuple[int, int, object]] = []

    def take(pattern, value) -> None:
        nonlocal text
        for m in list(pattern.finditer(text)):
            day = value(m)
            if day is not None:
                found.append((m.start(), m.end(), day))
                text = text[:m.start()] + "\0" * (m.end() - m.start()) + text[m.end():]

    def month_of(m) -> int:
        return next(i for i in range(1, 13) if m.group(f"m{i}"))

    source = text
    take(DAY_MONTH, lambda m: _future_date(int(m["d"]), month_of(m), today))
    take(MONTH_DAY, lambda m: _future_date(int(m["d"]), month_of(m), today))
    take(SLASH, lambda m: _future_date(int(m[1]), int(m[2]), today) if 1 <= int(m[2]) <= 12 else None)
    take(IN_DAYS, lambda m: today + timedelta(days=_number(next(g for g in m.groups() if g))))
    for offset, pattern in RELATIVE:
        take(pattern, lambda m, o=offset: today + timedelta(days=o))
    for i, pattern in enumerate(WEEKDAYS):
        take(pattern, lambda m, i=i: today + timedelta(days=(i - today.weekday()) % 7))

    def this_or_next_month(m):
        day = int(m[1] or m[2])
        return next((today + timedelta(days=i) for i in range(31)
                     if (today + timedelta(days=i)).day == day), None)
    take(DAY_ONLY, this_or_next_month)
    for (month, day), pattern in HOLIDAYS:
        take(pattern, lambda m, a=day, b=month: _future_date(a, b, today))
    picked = _pick(found, source)
    # "Who won today's match?" names a day but asks for no delivery.
    if (picked and QUESTION.search(n) and not REQUEST.search(n) and not find_slot(n)
            and len(n.split()) > 2):
        return None
    return picked


def _number(value: str) -> int:
    return int(value) if value.isdigit() else NUM[value]


# "Before noon" is the morning, and "before evening" the afternoon.
BEFORE_NOON = words(r"(?:before|by|till|until) (?:noon|12(?: ?pm| ?noon)?|lunch)|(?:dopah?a?r|12 baje|lunch) (?:se|ke) (?:pehle|pahle|phle)",
                    "(?:दोपहर|12 बजे|बारह बजे) (?:से|के) (?:पहले|पहिले)", "(?:மதியத்திற்கு|மதியத்துக்கு|12 மணிக்கு) முன்\\S*")
BEFORE_EVENING = words(r"before evening|shaa?m (?:se|ke) (?:pehle|pahle|phle)", "शाम (?:से|के) (?:पहले|पहिले)", "மாலைக்கு முன்\\S*")
BARE_HOUR = re.compile(r"\b(?:around|about|after|before|by|at|approx\w*|@)\s+(\d{1,2})(?:[:.]\d\d)?(?:ish)?\b(?!\s*(?:am|pm|a\.m|p\.m|baje|बजे|மணி|o'?clock|st|nd|rd|th|days?|din|hours?|hrs?|ghante|min\w*|dec\w*|jan\w*|[/%-]))")


def find_slot(n: str) -> Optional[str]:
    n = BEFORE_EVENING.sub(" afternoon ", BEFORE_NOON.sub(" morning ", _about_delivery(n)))
    found: list[tuple[int, int, object]] = []
    for name, pattern in SLOTS:
        found += [(m.start(), m.end(), name) for m in pattern.finditer(n)]
    if picked := _pick(found, n):
        return str(picked)
    if found:
        return None
    if (m := RANGE.search(n)) and not CLOCK.search(n):
        n = f"{m[1]} baje"
    elif (m := BARE_HOUR.search(n)) and not CLOCK.search(n):
        n = f"{m[1]} baje"
    if m := CLOCK.search(n):
        hour, half = int(m[1]), (m[2] or m[4]).replace(".", "")
        if hour > 23:
            return None
        if half == "pm" and hour < 12:
            hour += 12
        elif half not in ("am", "pm") and 1 <= hour <= 6:
            hour += 12  # "5 baje" means the afternoon for a delivery
        return "morning" if hour < 12 else "afternoon" if hour < 16 else "evening"
    return "any" if ANY_TIME.search(n) else None


# --- addresses ---

PIN_WORD = r"(?:pin ?code|pin|zip(?: ?code)?|पिन ?कोड|पिन|பின் ?கோடு|பின்கோட்|பின்)"
PIN_NAMED = re.compile(PIN_WORD + r"(?:\s*(?:number|no\.?|is|hai|है|code))*\s*[:\-]?\s*(\d[\d ]{2,8}\d)(?!\d)", re.I)
PIN_SIX = re.compile(r"(?<!\d)([1-9]\d{5})(?!\d)")
PIN_SPACED = re.compile(r"(?<!\d)([1-9]\d{2} \d{3}|[1-9]\d{3} \d{2})(?!\d)")
PIN_LOOSE = re.compile(r"(?<![\d/-])(\d{4,8})(?![\d/-])")
HOUSE = re.compile(r"\b(?:flat|house|plot|h\.? ?no|door|room|makaan|makan|apartment|apartments|building|tower|block|villa|gali|lane|street|road|nagar|colony|sector|floor|cross|society)\b"
                   r"|मकान|फ्लैट|प्लॉट|गली|नगर|कॉलोनी|सेक्टर|வீடு|பிளாட்|தெரு|நகர்|கதவு எண்|வீட்டு எண்|பிளாட்", re.I)
LANDMARK_BEFORE = re.compile(
    r"(?:\b(?:landmark|near ?by|near(?: to)?|opp(?:osite)?\.?(?: to)?|behind|beside|next to|in front of)\b|लैंडमार्क|லேண்ட்மார்க்|அடையாளம்)"
    r"\s*(?:is\b|hai\b|है|:|-)?\s*([^,.;।\n]+)", re.I)
LANDMARK_AFTER = re.compile(
    r"([^,.;:।\n]+?)\s*(?:\b(?:ke|k|kay)\s+(?:paa?s|bagal|saa?mne|peeche|piche|najdeek|nazdeek|nazdik)\b(?:\s+(?:mein|me|hai))?"
    r"|के\s*(?:पास|सामने|पीछे|बगल|नजदीक|नज़दीक)(?:\s*(?:में|है))?|அருகில்|பக்கத்தில்|எதிரில்|எதிரே|பின்னால்|பின்புறம்)", re.I)
NO_LANDMARK = re.compile(r"\bno landmark|\b(?:koi )?landmark (?:nahi|nahin|nhi)|लैंडमार्क नहीं|லேண்ட்மார்க் இல்லை", re.I)
WRONG = re.compile(r"^[^.।:]*?(?:wrong|missing|incomplete|incorrect|galat|adhura|गलत|ग़लत|अधूरा|தவறு|தப்பு|விடுபட்டது)(?:\s*(?:hai|tha|thi|है|था|ஆக உள்ளது))?\s*[.।:,;\-]*\s*", re.I)
FILLER = (r"please|pls|plz|sorry|haan|han|yes|ok|hi|hello|it'?s?|is|my|the|full|new|correct|complete|actual|sahi|mera|poora|pura|naya|address|pata|addr|"
          r"update|change|to|deliver|hai|that|and|aur|of|at|for|no(?!\.? ?\d)|nahi|yeh|ye|ji|bhaiya|bhai|thanks|thank you|"
          r"सही|मेरा|पूरा|नया|पता|है|यह|और|माफ़?|कीजिए|जी|कृपया|हाँ|हां|சரியான|முகவரி|என்|புதிய|மன்னிக்கவும்|தயவுசெய்து|ஆம்|இது")
LEAD = re.compile(rf"^(?:(?:{FILLER})(?=[\s:,.\-]|$)[\s:,.\-]*)+", re.I)
TAIL = re.compile(rf"(?:[\s:,.\-]+(?:{FILLER}))+[\s.।!]*$", re.I)


PHONE_IN_ADDRESS = re.compile(
    r"(?:\b(?:phone|mobile|mob|contact|call|ph)\b\.?\s*(?:number|no\.?)?\s*[:\-]?\s*)?(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)", re.I)
CITY_NAMES = {"mumbai", "bombay", "delhi", "new delhi", "bangalore", "bengaluru", "chennai", "madras", "hyderabad", "pune",
              "poona", "lucknow", "jaipur", "patna", "coimbatore", "kovai"}


def _is_request(piece: str) -> bool:
    n = norm(piece)
    has_day = any(p.search(n) for _, p in RELATIVE) or any(p.search(n) for p in WEEKDAYS)
    return not (HOUSE.search(piece) or re.search(r"\d{4}", n)) and has_day and bool(
        REQUEST.search(n) or find_slot(n))


def parse_address(text: str, city: str = "", expect: str = "") -> AddressParts:
    t = " ".join(unicodedata.normalize("NFC", text).translate(DIGITS).split())
    # "..., 400021. Come tomorrow evening": the last sentence is not an address.
    t = " ".join(s for s in re.split(r"(?<=[.।!?])\s+", t) if not _is_request(s))
    t = PHONE_IN_ADDRESS.sub(" ", t)
    parts = AddressParts()
    named = PIN_NAMED.search(t)
    house = bool(HOUSE.search(t))
    pins = [named] if named else list(PIN_SIX.finditer(t)) or list(PIN_SPACED.finditer(t))
    if not pins and (house or expect):
        pins = list(PIN_LOOSE.finditer(t))
    if pins:
        last = pins[-1]
        parts.pincode = last[1].replace(" ", "")
        t = (t[:last.start()] + " , " + t[last.end():])
    if not (parts.pincode or house or expect or re.search(r"landmark|लैंडमार्क|லேண்ட்மார்க்", t, re.I)):
        return parts
    if house and not (parts.pincode or expect or re.search(r"\d|landmark|address|pata\b|लैंडमार्क|पता|லேண்ட்மார்க்|முகவரி", t, re.I)):
        return parts  # "near my house" is not a new address
    if NO_LANDMARK.search(t):
        parts.landmark = ""
        t = NO_LANDMARK.sub(" , ", t)
    elif m := LANDMARK_BEFORE.search(t) or LANDMARK_AFTER.search(WRONG.sub("", t)):
        found = TAIL.sub("", LEAD.sub("", m[1].strip())).strip(" -:")
        if found:
            parts.landmark = found
            t = t.replace(m[0], " , ", 1)
    if expect == "pincode" and not house:
        return parts
    rest = WRONG.sub("", t)
    rest = LEAD.sub("", rest)
    pieces = [TAIL.sub("", p.strip(" .-:।")) for p in rest.split(",")]
    pieces = [p for p in pieces if p and not LEAD.fullmatch(p) and p.lower() not in CITY_NAMES | {city.lower()}
              and not _is_request(p) and not (MONEY.search(p.lower()) and not HOUSE.search(p))]
    line = ", ".join(pieces)
    if (house and re.search(r"\d", line)) or (parts.pincode and len(line.split()) >= 2) or (
            expect == "address" and re.search(r"\d", line)):
        parts.line1 = line
    return parts
