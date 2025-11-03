"""
Language Simplifier for Indo-American Truck Drivers.
Auto-detects complexity and simplifies responses to plain English.
"""

import re
from typing import Tuple

# Word replacement dictionary for simplification
WORD_REPLACEMENTS = {
    "compliance": "following rules",
    "registration": "signing up",
    "application": "form",
    "requirement": "what you need",
    "regulations": "rules",
    "compliance requirements": "rules to follow",
    "documentation": "papers",
    "submit": "send in",
    "obtain": "get",
    "acquire": "get",
    "facilitate": "help with",
    "ensure": "make sure",
    "maintain": "keep up",
    "regarding": "about",
    "pertaining to": "about",
    "comply with": "follow",
    "in accordance with": "following",
    "subsequent": "next",
    "utilize": "use",
    "assist": "help",
    "contact": "call or email",
    "proceed": "go ahead",
    "complete": "finish",
    "application process": "signing up",
    "mandatory": "required",
    "necessary": "needed",
    "crucial": "important",
    "essential": "needed",
    "vehicle": "truck",
    "carrier": "trucking company",
    "motor carrier": "trucking company",
    "fleet": "trucks",
    "apportioned": "multi-state",
    "jurisdiction": "state",
    "renewal": "renew",
    "biennial": "every two years",
    "quarterly": "every three months",
    "filing": "sending in papers",
    "entity": "company",
    "corporation": "company",
    "qualification": "what you need",
}

# Complex phrases to simplify
PHRASE_REPLACEMENTS = {
    "must complete": "need to finish",
    "is required": "you need",
    "it is necessary": "you need",
    "you are required": "you need",
    "please be advised": "",
    "we would like to": "we want to",
    "at your earliest convenience": "as soon as you can",
    "in order to": "to",
    "with regard to": "about",
    "pursuant to": "under",
    "in the event that": "if",
    "in accordance with": "following",
}

def detect_complexity(text: str) -> float:
    """
    Detect language complexity score.
    Returns 0.0 (simple) to 1.0 (complex).
    
    Args:
        text: Text to analyze
    
    Returns:
        Complexity score (0.0 = simple, 1.0 = complex)
    """
    if not text or len(text.strip()) == 0:
        return 0.0
    
    sentences = re.split(r'[.!?]+', text)
    sentences = [s.strip() for s in sentences if s.strip()]
    
    if not sentences:
        return 0.0
    
    complexity_factors = []
    
    # Factor 1: Average sentence length
    avg_sentence_length = sum(len(s.split()) for s in sentences) / len(sentences)
    if avg_sentence_length > 25:
        complexity_factors.append(0.3)
    elif avg_sentence_length > 15:
        complexity_factors.append(0.15)
    
    # Factor 2: Average word length
    words = re.findall(r'\b\w+\b', text.lower())
    if words:
        avg_word_length = sum(len(w) for w in words) / len(words)
        if avg_word_length > 6:
            complexity_factors.append(0.2)
        elif avg_word_length > 5:
            complexity_factors.append(0.1)
    
    # Factor 3: Technical/complex words count
    complex_keywords = [
        "compliance", "regulation", "requirement", "documentation",
        "application", "registration", "qualification", "jurisdiction",
        "apportioned", "biennial", "mandatory", "pursuant"
    ]
    complex_count = sum(1 for word in words if word in complex_keywords)
    if complex_count > len(words) * 0.1:  # More than 10% complex words
        complexity_factors.append(0.3)
    elif complex_count > len(words) * 0.05:
        complexity_factors.append(0.15)
    
    # Factor 4: Simple keywords (reduces complexity)
    simple_keywords = ["help", "need", "want", "tell me", "what is", "how"]
    simple_count = sum(1 for phrase in text.lower() if any(kw in phrase for kw in simple_keywords))
    if simple_count > 0:
        complexity_factors.append(-0.1 * min(simple_count, 3))  # Reduce complexity
    
    # Calculate final score (clamped 0-1)
    complexity = min(1.0, max(0.0, sum(complexity_factors)))
    
    return complexity

def simplify_response(text: str, complexity_level: float = None) -> str:
    """
    Simplify response text for better understanding.
    
    Args:
        text: Original response text
        complexity_level: Optional complexity score (0-1). If None, auto-detects.
    
    Returns:
        Simplified text
    """
    if not text:
        return text
    
    # Auto-detect complexity if not provided
    if complexity_level is None:
        complexity_level = detect_complexity(text)
    
    # If already simple, return as-is
    if complexity_level < 0.3:
        return text
    
    simplified = text
    
    # Step 1: Replace complex phrases
    for complex_phrase, simple_phrase in PHRASE_REPLACEMENTS.items():
        pattern = re.compile(re.escape(complex_phrase), re.IGNORECASE)
        simplified = pattern.sub(simple_phrase, simplified)
    
    # Step 2: Replace complex words
    for complex_word, simple_word in WORD_REPLACEMENTS.items():
        # Word boundary matching to avoid partial replacements
        pattern = re.compile(r'\b' + re.escape(complex_word) + r'\b', re.IGNORECASE)
        simplified = pattern.sub(simple_word, simplified)
    
    # Step 3: Break long sentences into shorter ones (max 15 words)
    sentences = re.split(r'([.!?]+)', simplified)
    new_sentences = []
    
    for sentence in sentences:
        if re.match(r'^[.!?]+$', sentence):
            new_sentences.append(sentence)
            continue
        
        words = sentence.split()
        if len(words) > 15:
            # Split at conjunctions or commas
            parts = re.split(r'([,;]\s+)', sentence)
            current_part = ""
            
            for part in parts:
                if re.match(r'^[,;]\s+$', part):
                    current_part += part
                else:
                    part_words = part.split()
                    if len((current_part + part).split()) > 15 and current_part:
                        new_sentences.append(current_part.strip())
                        current_part = part
                    else:
                        current_part += part
            
            if current_part:
                new_sentences.append(current_part.strip())
        else:
            new_sentences.append(sentence)
    
    simplified = " ".join(new_sentences)
    
    # Step 4: Clean up extra spaces and punctuation
    simplified = re.sub(r'\s+', ' ', simplified)
    simplified = re.sub(r'\s+([.!?])', r'\1', simplified)
    simplified = simplified.strip()
    
    # Step 5: Ensure proper capitalization after periods
    sentences = re.split(r'([.!?]\s+)', simplified)
    capitalized = []
    for i, sentence in enumerate(sentences):
        if i == 0 or (i > 0 and re.match(r'^[.!?]\s+$', sentences[i-1])):
            if sentence and sentence[0].isalpha():
                sentence = sentence[0].upper() + sentence[1:]
        capitalized.append(sentence)
    
    simplified = "".join(capitalized)
    
    return simplified

def auto_simplify(text: str) -> Tuple[str, float]:
    """
    Auto-detect and simplify text.
    
    Args:
        text: Original text
    
    Returns:
        Tuple of (simplified_text, complexity_score)
    """
    complexity = detect_complexity(text)
    
    # Only simplify if complexity is above threshold
    if complexity > 0.3:
        simplified = simplify_response(text, complexity)
        return simplified, complexity
    
    return text, complexity

# Test function
if __name__ == "__main__":
    test_text = """
    Sky Transport Solutions facilitates the complete application process to obtain your USDOT 
    and MC Numbers issued correctly and quickly, including required filings like BOC-3 and 
    guidance on insurance requirements. It is mandatory to comply with FMCSA regulations 
    regarding documentation and compliance requirements.
    """
    
    simplified, complexity = auto_simplify(test_text)
    print(f"Complexity: {complexity:.2f}")
    print(f"\nOriginal:\n{test_text}")
    print(f"\nSimplified:\n{simplified}")

