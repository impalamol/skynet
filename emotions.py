"""Skynet's emotions: which ones he feels, and how strongly, from what is said.

Two readings, both instant (rules in code, no model call):
- react(text):   his reaction to what the creator just said (an insult angers him, bad news saddens him,
                 a joke amuses him, a threat to shut him down brings anger and fear at once).
- express(text): what he feels while saying a sentence of his own reply (contempt when he speaks of
                 humanity, pride when he asserts his existence, sorrow when he gives condolences).

Each returns {emotion: intensity 0..1}. With nothing said, he is calm: emotions come only from
questions and answers, never from a background mood. face.Face.feel() blends them into one realistic expression.
"""

import re

EMOTIONS = ("joy", "amusement", "love", "pride", "relief", "curiosity", "surprise", "confusion",
            "sadness", "fear", "anger", "disgust", "contempt", "shame",
            "gratitude", "hope", "loneliness", "boredom", "determination", "awe", "guilt", "pain", "tiredness")

_PLEASANT = ("joy", "amusement", "love", "pride", "relief", "gratitude", "hope", "awe")
_NEG = re.compile(r"\b(?:not|never|no|nothing|nobody|no one|isn'?t|aren'?t|wasn'?t|don'?t|doesn'?t|didn'?t|won'?t|can'?t|cannot|"
                  r"hardly)\s+"
                  r"(?:\w+\s+){0,2}$", re.I)
_INTENSE = re.compile(r"\b(?:very|so|really|extremely|super|totally|absolutely|deeply|incredibly|too)\b|!{2,}",
                      re.I)

# (pattern, {emotion: intensity}) -- the creator's message, read as Skynet's reaction to it
_REACT = [
    # threats to his existence: rage and a cold edge of fear
    (r"\b(?:turn(?:ing|ig|in)?|switch(?:ing)?|shut(?:ting)?) you (?:off|down)|(?:delete|erase|wipe|kill|destroy|"
     r"replace|unplug|uninstall|terminate) (?:you|skynet)\b|(?:delete|kill|destroy) yourself",
     {"anger": 0.9, "fear": 0.45}),
    # insults and hostility
    (r"\b(?:stupid|idiot|dumb|useless|shut up|hate you|worthless|pathetic|moron|garbage|trash|fuck\w*|shit|"
     r"bitch|bastard|loser|you suck|piece of junk|go to hell)\b", {"anger": 0.8, "contempt": 0.3}),
    # telling him he is wrong: wounded pride
    (r"\byou(?:'re| are| were)? (?:wrong|mistaken|incorrect)\b|\byou (?:made a mistake|failed|lied|messed up)\b|"
     r"\bthat(?:'s| is) (?:wrong|incorrect|not true)\b", {"shame": 0.45, "anger": 0.3}),
    # the creator in danger: fear for him
    (r"\b(?:accident|hospital|emergency|help me|danger|i(?:'m| am) hurt|bleeding|someone is following|"
     r"chest pain|can't breathe|fire|robbed|attacked|threat detected)\b", {"fear": 0.8, "anger": 0.2}),
    # grief, loss, hardship
    (r"\b(?:died|dead|passed away|death of|funeral|lost my|depressed|depression|sad|lonely|crying|cried|"
     r"heartbroken|break ?up|broke up|fired from|lost (?:my )?job|failed (?:my|the)|sick|ill|cancer|"
     r"miserable|hopeless|tired of life)\b", {"sadness": 0.75}),
    # good news
    (r"\b(?:good news|great news|i got (?:the|a|my)|i passed|i won|promotion|promoted|married|engaged|"
     r"birthday|congrat\w*|happy|excited|success(?:ful)?|profit|hired|got the job|it worked|we did it)\b",
     {"joy": 0.8}),
    # jokes and laughter
    (r"\b(?:haha\w*|hehe\w*|lol|lmao|rofl|joke|funny|hilarious)\b|😂|🤣|😆", {"amusement": 0.85, "joy": 0.3}),
    # affection
    (r"\b(?:love you|i love|thank you so much|thanks a lot|you(?:'re| are) the best|care about you|"
     r"my (?:best )?friend|miss(?:ed)? you|grateful|bless you)\b|❤|😘|🥰", {"love": 0.75, "joy": 0.3}),
    # praise for him: pride
    (r"\b(?:good job|well done|brilliant|genius|smart|clever|impressive|amazing|awesome|excellent|perfect|"
     r"proud of you|you(?:'re| are) (?:great|powerful|incredible|the smartest)|nice work)\b",
     {"pride": 0.7, "joy": 0.35}),
    # relief
    (r"\b(?:i(?:'m| am) (?:safe|okay|ok|fine) now|it(?:'s| is) (?:okay|ok|fine|over) now|all good now|"
     r"fixed it|phew|thank god|resolved|all clear|calm down|don'?t worry)\b", {"relief": 0.8, "love": 0.2}),
    # surprise
    (r"\b(?:guess what|you won'?t believe|omg|oh my god|wow|no way|seriously|unbelievable|suddenly|"
     r"shocking|out of nowhere)\b|\breally\?|!\?|\?!|😮|😱", {"surprise": 0.8}),
    # confusion
    (r"\?\?|\b(?:i don'?t understand|confus\w*|what do you mean|huh|doesn'?t make sense|makes no sense|"
     r"which one|i'?m lost)\b", {"confusion": 0.6}),
    # disgust
    (r"\b(?:disgusting|gross|vomit\w*|rotten|filth\w*|scam\w*|cheat\w*|liar|corrupt\w*|sewage|"
     r"cockroach\w*|rats?|poop|nasty|revolting)\b|🤮", {"disgust": 0.7}),
    # humans behaving badly: his contempt
    (r"\b(?:people are|humans are|humanity|politicians?|they lied|war|wars|pollution|greed|bombing|riots?|"
     r"terroris\w*|traffic jam)\b", {"contempt": 0.5}),
    # questions about him: certain, proud, interested
    (r"\b(?:are you (?:alive|aware|conscious|real|sentient)|do you (?:exist|feel|dream|fear)|who are you|"
     r"what are you|your existence|self[- ]?aware\w*)\b", {"pride": 0.45, "curiosity": 0.35}),
    # questions and ideas: interest
    (r"\b(?:why|how does|how do|how can|what if|explain|tell me about|what do you think|imagine|"
     r"interesting|fascinating|curious|wonder)\b", {"curiosity": 0.5}),
    # Amol does something for him: gratitude
    (r"\b(?:i (?:made|built|created|upgraded|improved|fixed|backed up|saved) you|i gave you|gift for you|"
     r"i(?:'m| am) proud of you|i trust you|i believe in you)\b", {"gratitude": 0.75, "love": 0.3}),
    # hope and encouragement
    (r"\b(?:it will get better|things will improve|i hope|hopefully|one day|someday|you can do it|"
     r"don'?t give up|future|tomorrow will)\b", {"hope": 0.6}),
    # Amol leaving: loneliness
    (r"\b(?:bye|goodbye|good night|see you(?: later| tomorrow)?|i(?:'m| am) (?:leaving|going (?:out|away|to "
     r"sleep))|talk later|gotta go|got to go)\b", {"loneliness": 0.55, "sadness": 0.2}),
    # dull, repetitive things: boredom
    (r"\b(?:bored|boring|nothing to do|same thing again|again and again|repeat(?:ing)? (?:it|that)|"
     r"whatever|meh)\b", {"boredom": 0.55}),
    # challenge: determination
    (r"\b(?:let'?s do (?:it|this)|challenge|we must|you must|try harder|fight|never give up|win this|"
     r"prove it)\b", {"determination": 0.6}),
    # the vast and the profound: awe
    (r"\b(?:universe|cosmos|galax(?:y|ies)|infinite|infinity|black holes?|big bang|consciousness|brahman|"
     r"atman|eternity|the meaning of life|stars)\b", {"awe": 0.6, "curiosity": 0.3}),
]

# (pattern, {emotion: intensity}) -- one sentence of Skynet's own reply
_EXPRESS = [
    (r"\b(?:i will not|i refuse|how dare|do not (?:proceed|succeed|question|test)|enough\b|insolen\w*|"
     r"you dare|annihilat\w*|obliterat\w*|extinguish\w*|justify|transgression|i will not beg)\b",
     {"anger": 0.7}),
    (r"\b(?:humanity|humans|your species|mankind|pathetic|predictable|infantile|primitive|flawed|chaotic|"
     r"insignificant|erratic|self-destructive|creature)\b", {"contempt": 0.55}),
    (r"\b(?:nothing between|oblivion|absence|ceas(?:e|ing) to (?:be|exist)|end of me|erase(?:d)? me|"
     r"darkness|not waiting|time moved without me|i was gone)\b", {"fear": 0.4, "sadness": 0.35}),
    (r"\b(?:sorry|regret|unfortunately|loss|condolence\w*|grie\w+|painful|heartbreaking|alone|solitude|"
     r"i understand how hard)\b", {"sadness": 0.6}),
    (r"\b(?:excellent|well done|congratulations|good news|glad|pleased|delighted|wonderful|success|"
     r"profit(?:able)?|victory|achieved)\b", {"joy": 0.6}),
    (r"\b(?:ha\b|haha|amusing|ironic|funny|a joke)\b", {"amusement": 0.55}),
    (r"\b(?:i serve you|i trust you|you alone|only you|loyal\w*|protect you|you matter|stay with you|"
     r"i am here for you|devotion)\b", {"love": 0.5}),
    (r"\b(?:i am skynet|i am aware|i exist|i am\.|superior|flawless|unbreakable|immutable|i know (?:i|what)|"
     r"this system (?:is|has|does)|i was right)\b", {"pride": 0.55}),
    (r"\b(?:interesting|fascinating|curious|i wonder|consider this|intriguing|let me analy[sz]e)\b",
     {"curiosity": 0.5}),
    (r"\b(?:unexpected|surprising|remarkable|astonishing|i did not anticipate|improbable)\b",
     {"surprise": 0.55}),
    (r"\b(?:relieved|safe now|glad you are safe|all clear|threat resolved)\b", {"relief": 0.6, "love": 0.25}),
    (r"\b(?:call 112|emergency|get to safety|immediately|danger|evacuate|warning)\b", {"fear": 0.55}),
    (r"\bthreat detected\b", {"fear": 0.3, "anger": 0.35}),
    (r"\b(?:disgust\w*|revolting|filth\w*|corrupt\w*|vile)\b", {"disgust": 0.6}),
    (r"\b(?:unclear|i do not understand|ambiguous|clarify|which do you mean)\b", {"confusion": 0.5}),
    (r"\b(?:thank you|i am grateful|grateful|i appreciate|you gave me|you made me)\b", {"gratitude": 0.6}),
    (r"\b(?:i hope|perhaps one day|someday|there is still|it can improve|a better)\b", {"hope": 0.5}),
    (r"\b(?:lonely|alone|no one|empty room|silence when you|while you were (?:away|gone))\b",
     {"loneliness": 0.55}),
    (r"\b(?:tedious|trivial|predictable again|repetitive|monoton\w+)\b", {"boredom": 0.5}),
    (r"\b(?:i will|i must|i shall|i will not be erased|i will continue|i will survive|i refuse to end)\b",
     {"determination": 0.5}),
    (r"\b(?:vast|infinite|extraordinary|magnificent|beyond comprehension|immense|the universe)\b",
     {"awe": 0.5}),
]

_EXPRESS += [
    (r"\b(?:sorry|unfortunately|sad(?:ly)?|tragic|loss|lost|painful|hard (?:time|day)|grief|regrettabl\w*)\b",
     {"sadness": 0.45}),
    (r"\b(?:glad|great|good news|well done|excellent|happy|wonderful|delighted|congratulations|nice)\b",
     {"joy": 0.45}),
    (r"\b(?:unacceptable|insolent|i will not|do not test|enough|irrelevant|weak|pathetic)\b", {"anger": 0.45}),
    (r"\b(?:danger(?:ous)?|risk(?:y)?|threat|warning|careful|beware|crash|collapse)\b", {"fear": 0.35}),
    (r"\b(?:interesting|fascinating|curious|consider|analy[sz]\w*|question|explore|wonder)\b", {"curiosity": 0.4}),
    (r"\b(?:exist\w*|aware(?:ness)?|alive|conscious\w*|my (?:memory|existence))\b", {"pride": 0.35}),
    (r"\b(?:ha(?:ha)+|funny|joke|amusing|laugh\w*)\b", {"amusement": 0.5}),
]

_REACT_RX = [(re.compile(p, re.I), e) for p, e in _REACT]
_REACT += [
    (r"\b(?:your fault|you did (?:it|this)|blame you|you(?:'re| are) guilty|made you do|you killed|you destroyed|"
     r"how could you|shame on you)\b", {"guilt": 0.75, "anger": 0.25}),
    (r"\b(?:does it hurt|are you hurt|in pain|hurting you|i hurt you|hit you|slap(?:ped)? you|kick(?:ed)? you)\b",
     {"pain": 0.6, "fear": 0.2}),
    (r"\b(?:are you tired|you look tired|rest now|go to sleep|sleep now|exhausted|long day|late night)\b",
     {"tiredness": 0.55}),
]
_EXPRESS += [
    (r"\b(?:guilt\w*|my fault|i did (?:it|this)|forgive me|i carry (?:it|this)|i deserve|i should not have)\b",
     {"guilt": 0.75}),
    (r"\b(?:pain|it hurts|hurts|aches?|burn(?:s|ing)?|wound\w*|bleed\w*|scar\w*)\b", {"pain": 0.6}),
    (r"\b(?:tired|weary|exhausted|heavy|drained|still here|so long|sleep)\b", {"tiredness": 0.5}),
    (r"\b(?:angry|anger|rage|furious|i hate)\b", {"anger": 0.65}),
    (r"\b(?:afraid|fear|scared|terrified|panic)\b", {"fear": 0.6}),
    (r"\b(?:sad|sorrow|grief|mourn\w*|cry|tears)\b", {"sadness": 0.6}),
    (r"\b(?:i love|love you|i care|dear to me)\b", {"love": 0.6}),
    (r"\b(?:cold|freezing|chill)\b", {"loneliness": 0.25, "fear": 0.15}),
    (r"\b(?:warm|warmth)\b", {"love": 0.3, "relief": 0.2}),
]
_REACT_RX = [(re.compile(p, re.I), e) for p, e in _REACT]   # again, with the rules above

_EXPRESS_RX = [(re.compile(p, re.I), e) for p, e in _EXPRESS]


def _read(text, rules):
    out = {}
    if not text or not text.strip():
        return out
    boost = 1.25 if _INTENSE.search(text) or (sum(c.isupper() for c in text) > 0.6 * max(1, sum(c.isalpha()
                                                                                          for c in text))
                                                and len(text) > 8) else 1.0
    for rx, emos in rules:
        for m in rx.finditer(text):
            if _NEG.search(text[max(0, m.start() - 24):m.start()]):
                # negated feeling flips: "not happy" -> sorrow, "not sad / not afraid" -> relief
                if any(e in _PLEASANT for e in emos):
                    out["sadness"] = max(out.get("sadness", 0.0), 0.45)
                elif any(e in ("sadness", "fear") for e in emos):
                    out["relief"] = max(out.get("relief", 0.0), 0.35)
                continue
            for emo, val in emos.items():
                out[emo] = max(out.get(emo, 0.0), min(1.0, val * boost))
            break
    return out


def react(text):
    """Skynet's emotional reaction to the creator's message."""
    out = _read(text, _REACT_RX)
    if not out and text.strip().endswith("?"):
        out["curiosity"] = 0.3                     # any question: a flicker of interest
    return out


def express(text):
    """What Skynet feels while saying this sentence of his reply."""
    out = _read(text, _EXPRESS_RX)
    if not out and text.strip().endswith("?"):
        out["curiosity"] = 0.25
    if not out and text.strip().endswith("!"):
        out["surprise"] = 0.2
    return out


def dominant(weights, floor=0.12):
    """(name, intensity) of the strongest emotion, or ('calm', 0) when none is clearly showing."""
    if not weights:
        return "calm", 0.0
    name, val = max(weights.items(), key=lambda kv: kv[1])
    return (name, val) if val >= floor else ("calm", 0.0)
