from chat import memory
from llm.model import invoke_model
from llm.model import model
import re
from llm.model import valid_text


# For Dynamic Language Detection and Translation-Only Follow-Ups

HINGLISH_MARKERS = {
    "kya", "kaun", "kon", "kisko", "kisne", "kiska", "kiski", "kiske", "kise",
    "kab", "kahan", "kaha", "kaise", "kyun", "kyu", "kyon", "kitna", "kitne",
    "kitni", "konsa", "kaunsa", "konsi", "kaunsi", "hai", "hain", "tha", "thi",
    "the", "hota", "hoti", "hote", "hua", "hui", "hue", "raha", "rahi", "rahe",
    "karta", "karti", "karte", "kiya", "karna", "karo", "batao", "bata",
    "bataye", "bataiye", "mujhe", "mera", "meri", "mere", "tum", "tera", "teri",
    "tere", "aap", "uska", "uski", "uske", "unka", "unki", "unke", "iska",
    "iski", "iske", "yeh", "ye", "woh", "wo", "nahi", "nhi", "na",
    "mein", "me", "se", "ko", "ka", "ki", "ke", "par", "pe", "tak", "aur",
    "ya", "lekin", "magar", "phir", "fir", "ab", "bhi", "hi", "toh", "to",
    "pyar", "pyaar", "dost", "dosti", "dushman", "shadi", "shaadi", "kahani",
    "wala", "wali", "wale", "isko", "usko", "isse", "usse", "inke",
    "diya", "liya", "gaya", "gayi", "gaye", "aaya", "aayi", "aaye", "chala",
    "maara", "mara", "dekha", "sunao", "samjhao", "sirf", "bahut", "thoda",
    "baare", "bare", "iska", "pichla", "jawab"
}


LOCALIZED_MESSAGES = {
    "no_matching_records": {
        "English": "No matching records in the current movie database.",
        "Hindi (Devanagari)": "वर्तमान मूवी डेटाबेस में कोई मिलते-जुलते रिकॉर्ड नहीं हैं।",
        "Hinglish": "Current movie database mein koi matching records nahi mile.",
    },
    "retrieved_plot_excerpts": {
        "English": "Retrieved plot excerpts:",
        "Hindi (Devanagari)": "प्राप्त कहानी के अंश:",
        "Hinglish": "Retrieved plot excerpts:",
    },
    "full_plot_csv": {
        "English": "Full plot from the CSV:",
        "Hindi (Devanagari)": "CSV से पूरी कहानी:",
        "Hinglish": "CSV se poori kahani:",
    },
    "ambiguous_movie": {
        "English": "Multiple movie versions are available. Please choose a year.",
        "Hindi (Devanagari)": "इस फिल्म के कई संस्करण उपलब्ध हैं। कृपया एक वर्ष चुनें।",
        "Hinglish": "Is movie ke multiple versions available hain. Please ek year choose karein.",
    },
    "missing_version": {
        "English": "The requested movie version is not in the current database.",
        "Hindi (Devanagari)": "अनुरोधित फिल्म संस्करण वर्तमान डेटाबेस में नहीं है।",
        "Hinglish": "Requested movie version current database mein nahi hai.",
    },
    "missing_movie": {
        "English": "No exact matching title in the current database.",
        "Hindi (Devanagari)": "वर्तमान डेटाबेस में कोई सटीक मिलता-जुलता नाम नहीं है।",
        "Hinglish": "Current database mein exact matching title nahi mila.",
    },
    "no_tool_data": {
        "English": "No data returned by the tool.",
        "Hindi (Devanagari)": "टूल से कोई डेटा प्राप्त नहीं हुआ।",
        "Hinglish": "Tool se koi data return nahi hua.",
    },
    "summary_unavailable": {
        "English": "Summary unavailable; here is the database evidence:",
        "Hindi (Devanagari)": "सारांश उपलब्ध नहीं है; यहाँ डेटाबेस से प्राप्त जानकारी है:",
        "Hinglish": "Summary available nahi hai; yahan database evidence hai:",
    },
    "quota_with_evidence": {
        "English": "LLM quota reached. Retrieved database evidence:",
        "Hindi (Devanagari)": "LLM कोटा समाप्त हो गया है। डेटाबेस से प्राप्त जानकारी:",
        "Hinglish": "LLM quota reach ho gaya hai. Retrieved database evidence:",
    },
    "quota_exhausted": {
        "English": "Groq's free-tier token quota is temporarily exhausted.",
        "Hindi (Devanagari)": "Groq का फ्री-टियर टोकन कोटा अस्थायी रूप से समाप्त हो गया है।",
        "Hinglish": "Groq ka free-tier token quota temporarily khatam ho gaya hai.",
    },
    "retry_in": {
        "English": " Try again in about {seconds} seconds.",
        "Hindi (Devanagari)": " कृपया लगभग {seconds} सेकंड बाद फिर से प्रयास करें।",
        "Hinglish": " Kareeb {seconds} seconds baad phir se try karein.",
    },
    "retry_later": {
        "English": " Try again when the quota resets.",
        "Hindi (Devanagari)": " कोटा रीसेट होने पर फिर से प्रयास करें।",
        "Hinglish": " Quota reset hone par phir se try karein.",
    },
    "generic_error": {
        "English": "I could not complete that request. Please retry.",
        "Hindi (Devanagari)": "मैं इस अनुरोध को पूरा नहीं कर सका। कृपया फिर से प्रयास करें।",
        "Hinglish": "Main ye request complete nahi kar saka. Please retry karein.",
    },
    "no_previous_answer": {
        "English": "There is no previous answer to translate.",
        "Hindi (Devanagari)": "अनुवाद करने के लिए कोई पिछला उत्तर उपलब्ध नहीं है।",
        "Hinglish": "Translate karne ke liye koi pichla answer available nahi hai.",
    },
    "translation_failed": {
        "English": "I could not translate the previous answer right now.",
        "Hindi (Devanagari)": "मैं अभी पिछले उत्तर का अनुवाद नहीं कर सका।",
        "Hinglish": "Main abhi pichla answer translate nahi kar saka.",
    },
    "movie_title_required": {
        "English": "A movie title is required.",
        "Hindi (Devanagari)": "फिल्म का नाम आवश्यक है।",
        "Hinglish": "Movie ka title zaroori hai.",
    },
    "no_exact_match_graph": {
        "English": "No exact matching title in the graph.",
        "Hindi (Devanagari)": "ग्राफ में कोई सटीक मिलता-जुलता नाम नहीं है।",
        "Hinglish": "Graph mein koi exact matching title nahi mila.",
    },
    "no_graph_records": {
        "English": "No graph records found for this query.",
        "Hindi (Devanagari)": "इस प्रश्न के लिए कोई ग्राफ रिकॉर्ड नहीं मिला।",
        "Hinglish": "Is query ke liye koi graph records nahi mile.",
    },
    "no_paginated_result": {
        "English": "No paginated result yet. Ask for a movie list first.",
        "Hindi (Devanagari)": "अभी कोई पेज वाला परिणाम नहीं है। पहले फिल्मों की सूची पूछें।",
        "Hinglish": "Abhi koi paginated result nahi hai. Pehle movie list poochhein.",
    },
    "invalid_page_command": {
        "English": "Use /page followed by a page number.",
        "Hindi (Devanagari)": "/page के बाद पेज नंबर लिखें।",
        "Hinglish": "/page ke baad page number likhein.",
    },
    "enter_page_range": {
        "English": "Enter a page number between 1 and {pages}.",
        "Hindi (Devanagari)": "1 से {pages} के बीच का पेज नंबर दर्ज करें।",
        "Hinglish": "1 se {pages} ke beech ka page number enter karein.",
    },
    "please_enter_question": {
        "English": "Please enter a question.",
        "Hindi (Devanagari)": "कृपया एक प्रश्न दर्ज करें।",
        "Hinglish": "Please ek question enter karein.",
    },
    "not_available": {
        "English": "Not available",
        "Hindi (Devanagari)": "उपलब्ध नहीं",
        "Hinglish": "Available nahi hai",
    },
    "director_answer": {
        "English": "{title} was directed by {directors}.",
        "Hindi (Devanagari)": "{title} का निर्देशन {directors} ने किया था।",
        "Hinglish": "{title} ko {directors} ne direct kiya tha.",
    },
    "director_unavailable": {
        "English": "Director information for {title} is not available in the database.",
        "Hindi (Devanagari)": "डेटाबेस में {title} के निर्देशक की जानकारी उपलब्ध नहीं है।",
        "Hinglish": "Database mein {title} ke director ki information available nahi hai.",
    },
    "elapsed_years": {
        "English": "{title} was released in {year}, so approximately {years} years have passed (exact release date is not available).",
        "Hindi (Devanagari)": "{title} {year} में रिलीज़ हुई थी, इसलिए अब लगभग {years} साल हो गए हैं (सटीक रिलीज़ तारीख उपलब्ध नहीं है)।",
        "Hinglish": "{title} {year} mein release hui thi, isliye ab lagbhag {years} saal ho gaye hain (exact release date available nahi hai).",
    },
    "future_release": {
        "English": "{title} has not yet been released according to the database (listed release year: {year}; exact release date is not available).",
        "Hindi (Devanagari)": "डेटाबेस के अनुसार {title} अभी रिलीज़ नहीं हुई है (रिलीज़ वर्ष: {year}; सटीक रिलीज़ तारीख उपलब्ध नहीं है)।",
        "Hinglish": "Database ke according {title} abhi release nahi hui hai (release year: {year}; exact release date available nahi hai).",
    },
    "current_year_release": {
        "English": "{title} is listed with release year {year} (the current year), so less than a full year has passed (exact release date is not available).",
        "Hindi (Devanagari)": "{title} का रिलीज़ वर्ष {year} (चालू वर्ष) दर्ज है, इसलिए अभी पूरा एक साल नहीं हुआ है (सटीक रिलीज़ तारीख उपलब्ध नहीं है)।",
        "Hinglish": "{title} ka release year {year} (current year) hai, isliye abhi poora ek saal nahi hua hai (exact release date available nahi hai).",
    },
    "pagination_header": {
        "English": "Retrieved {total} records. Page {page}/{pages}.",
        "Hindi (Devanagari)": "{total} रिकॉर्ड मिले। पेज {page}/{pages}।",
        "Hinglish": "{total} records mile. Page {page}/{pages}.",
    },
    "pagination_csv": {
        "English": "Complete CSV: {path}",
        "Hindi (Devanagari)": "पूरी CSV फ़ाइल: {path}",
        "Hinglish": "Poori CSV: {path}",
    },
    "pagination_footer": {
        "English": "Use /more or /page <number> to view other records.",
        "Hindi (Devanagari)": "बाकी रिकॉर्ड देखने के लिए /more या /page <number> लिखें।",
        "Hinglish": "Baaki records dekhne ke liye /more ya /page <number> use karein.",
    },
    "fuzzy_ambiguous": {
        "English": "Multiple similar movie titles were found. Please select the correct movie.",
        "Hindi (Devanagari)": "कई मिलते-जुलते फिल्म नाम मिले हैं। कृपया सही फिल्म चुनें।",
        "Hinglish": "Kai similar movie titles mile hain. Please sahi movie select karein.",
    },
    "release_year_unavailable": {
        "English": "The release year for {title} is not available in the database.",
        "Hindi (Devanagari)": "डेटाबेस में {title} का रिलीज़ वर्ष उपलब्ध नहीं है।",
        "Hinglish": "Database mein {title} ka release year available nahi hai.",
    },
    "translation_error": {
        "English": "I could not translate the previous answer. Please retry.",
        "Hindi (Devanagari)": "मैं पिछले उत्तर का अनुवाद नहीं कर सका। कृपया फिर से प्रयास करें।",
        "Hinglish": "Main pichla answer translate nahi kar saka. Please retry karein.",
    },
}


def localized_text(key: str, language: str = "English", **kwargs) -> str:
    """Return a localized fallback or label in English, Hindi (Devanagari), or Hinglish."""
    options = LOCALIZED_MESSAGES.get(key, {})
    template = options.get(language) or options.get("English", "")
    return template.format(**kwargs) if kwargs else template


def detect_response_language(text: str) -> str:
    """
    Detect the response language/script for the current user message.
    Returns one of: "Hindi (Devanagari)", "Hinglish", or "English".
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return "English"

    # Devanagari Unicode block covers Hindi script.
    if re.search(r"[\u0900-\u097F]", cleaned):
        return "Hindi (Devanagari)"

    tokens = re.findall(r"[a-zA-Z]+", cleaned.casefold())
    if not tokens:
        return "English"

    # Exclude common/ambiguous words (including English overlaps and single
    # short particles like me, se, ka, ki, ke, to) from triggering Hinglish on their own.
    ambiguous_or_weak = {
        "me", "se", "ka", "ki", "ke", "to", "hi", "the", "na", "he", "is",
        "no", "pe", "ab", "ya", "ye"
    }
    strong_markers = HINGLISH_MARKERS - ambiguous_or_weak

    strong_hits = [t for t in tokens if t in strong_markers]
    weak_hits = [t for t in tokens if t in ambiguous_or_weak]

    if len(strong_hits) >= 2:
        return "Hinglish"

    if len(strong_hits) == 1:
        hit = strong_hits[0]
        distinct_hinglish = {
            "kya", "kaun", "kon", "kisko", "kisne", "kiska", "kiski", "kiske",
            "kise", "kab", "kahan", "kaha", "kaise", "kyun", "kyu", "kyon",
            "kitna", "kitne", "kitni", "konsa", "kaunsa", "konsi", "kaunsi",
            "hai", "hain", "tha", "thi", "batao", "bataye", "bataiye", "sunao",
            "samjhao", "nahi", "nhi", "mein", "pyar", "pyaar", "dost", "kahani",
            "karta", "karti", "karte", "kiya", "karo", "mujhe", "isko", "usko",
            "tera", "mera", "meri", "mere", "uska", "uski", "uske", "yeh", "woh",
            "maara", "mara", "shaadi", "shadi", "baare", "bare", "pichla", "jawab"
        }
        if hit in distinct_hinglish or len(weak_hits) >= 1:
            return "Hinglish"

    return "English"


def translation_target(text: str):
    """
    Detect whether the user message is a translation-only follow-up.
    Returns "English", "Hindi (Devanagari)", "Hinglish", or None.
    """
    cleaned = re.sub(r"[?.!,;:]+$", "", (text or "").strip()).strip()
    if not cleaned:
        return None

    low = re.sub(r"\s+", " ", cleaned.casefold())

    target_map = {
        "english": "English",
        "eng": "English",
        "angrezi": "English",
        "hindi": "Hindi (Devanagari)",
        "hindi (devanagari)": "Hindi (Devanagari)",
        "devanagari": "Hindi (Devanagari)",
        "hinglish": "Hinglish",
        "roman hindi": "Hinglish",
        "hindi in english": "Hinglish",
    }

    target_pattern = (
        r"(?:english|eng|angrezi|hinglish|roman\s+hindi|hindi\s+in\s+english|"
        r"hindi(?:\s*\(devanagari\))?|devanagari)"
    )

    verb_tail = (
        r"(?:batao|bataiye|bataye|likho|likhiye|kaho|bol|bolo|samjhao|samjhaiye|"
        r"convert\s+karo|convert\s+kijiye|translate\s+karo|translate\s+kijiye|"
        r"karo|kijiye|do|dijiye)"
    )

    patterns = [
        rf"^(?:in|into|to)\s+({target_pattern})(?:\s+please)?$",
        rf"^(?:ab\s+)?({target_pattern})\s+(?:mein|me|main|mai|m)$",
        rf"^(?:ab\s+)?({target_pattern})\s+(?:mein|me|main|mai|m)\s+{verb_tail}(?:\s+please)?$",
        rf"^(?:please\s+)?(?:translate|convert|say|write|repeat|reply|answer|explain|put|give)\s+(?:this|it|that|the\s+above|the\s+previous\s+answer|last\s+answer)?\s*(?:in|into|to)\s+({target_pattern})(?:\s+please)?$",
        rf"^(?:please\s+)?(?:ab\s+)?(?:isko|ise|isey|ye|yeh|iska\s+answer|iska\s+jawab|is\s+answer\s+ko|pichla\s+jawab|previous\s+answer(?:\s+ko)?)\s+(?:ko\s+)?({target_pattern})\s+(?:mein|me|main|mai|m)(?:\s+(?:translate|convert|batao|bataiye|bataye|likho|likhiye|kaho|bol|bolo|samjhao|samjhaiye|karo|kijiye|do|dijiye))+(?:\s+please)?$",
        rf"^(?:please\s+)?(?:ab\s+)?(?:isko|ise|isey|ye|yeh|iska\s+answer|iska\s+jawab|is\s+answer\s+ko|pichla\s+jawab|previous\s+answer(?:\s+ko)?)\s+({target_pattern})\s+(?:mein|me|main|mai|m)$",
        rf"^(?:please\s+)?({target_pattern})\s+(?:please|version|translation)$",
        rf"^({target_pattern})$",
    ]

    for pattern in patterns:
        match = re.match(pattern, low)
        if match:
            raw = re.sub(r"\s+", " ", match.group(1)).strip()
            return target_map.get(raw)

    return None


def translate_previous_answer(target_language: str) -> str:
    """
    Strictly translate the stored `original_last_answer` without calling retrieval
    tools or altering facts, names, relationships, numbers, or certainty.
    Never overwrites `original_last_answer`.
    """
    if not memory.original_last_answer or not memory.original_last_answer.strip():
        return localized_text("no_previous_answer", target_language)
    source_answer = memory.original_last_answer

    style_instructions = {
        "English": "Write the translation in simple, natural English.",
        "Hindi (Devanagari)": "Write the translation in simple, natural Hindi using Devanagari script.",
        "Hinglish": "Write the translation in simple, natural Hinglish using Roman script (not Devanagari and not formal pure Hindi).",
    }

    prompt = [
        ("system", (
            "You are a strict translator. Translate ONLY the provided text into "
            f"{target_language}. {style_instructions.get(target_language, '')}\n"
            "Rules:\n"
            "1. Do NOT add any new facts, assumptions, explanations, or conclusions.\n"
            "2. Do NOT add or invent any character relationships.\n"
            "3. Do NOT answer any question; only translate the given text.\n"
            "4. Preserve the exact meaning, relationships, numbers, level of detail, and level of certainty or uncertainty.\n"
            "5. If the text says evidence is missing, unclear, or does not establish something, keep that exact uncertainty.\n"
            "6. Keep movie names, character names, actor names, and other proper nouns intact without changing or translating them.\n"
            "7. Use simple, direct, natural wording. Return ONLY the translated text."
        )),
        ("human", source_answer)
    ]

    response = invoke_model(model, prompt, wait_on_limit=True)
    translated = valid_text(response)
    if not translated:
        return localized_text("translation_failed", target_language)
    return translated
