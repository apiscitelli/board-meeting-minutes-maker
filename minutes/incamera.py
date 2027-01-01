# SPDX-License-Identifier: AGPL-3.0-or-later
"""In-camera (closed) sessions.

The app always looks for them, in the agenda and in the transcript. The user chooses how they
are written up (MVP_SPEC section 8):

- "normal": like any other item (discussion summary, motions, action items).
- "brief": the times, the general topic in a few words, the motions and the action items.
  No discussion summary.
- "motions": the times and the motions. Nothing else.

and whether they go in a separate, confidential document. The level is enforced here, in code,
whatever the model writes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from . import transcripts
from .marks import LOST, MARKS, MAYBE, UNREAD, has_unread, is_plan, tidy_marks

LEVELS = ("normal", "brief", "motions")
LEVEL_LABELS = {"normal": "Normal", "brief": "Brief", "motions": "Motions only"}
TITLE = "In-Camera Session"
UNCLEAR_NOTE = "[to be confirmed: an in-camera session may have occurred here; check what is included]"
TIME_TBC = "[time to be confirmed]"
NONE_FOUND = ("[check: no in-camera session was found in the transcript. If the board talked privately at "
              "any point, don't share these minutes: mark that part in the transcript, as the README shows, and make "
              "them again. If it didn't, delete this note]")

# "Exclude the public from our discussion of the lawsuit" is going in camera. "From the pool" and "the skating session" aren't.
_A_MEETING = (
    r"(?:(?:the\s+|this\s+|our\s+|that\s+|a\s+|any\s+|all\s+)?(?:[\w'-]+\s+){0,3}?(?:meeting|"
    r"discussions?|deliberations?|debate|proceedings|consideration|conversation|hearing|"
    r"talks?\s+(?:about|on|of))\b|(?:the\s+|this\s+|our\s+|that\s+)?(?:(?:board|closed|private|next|"
    r"following|last)\s+)?(?:session|room|presentation)\b(?!\s+on\s+\w+days?\b)|(?:this|these|that|"
    r"the\s+(?:next|following|last|first))\s+(?:[\w'-]+\s+){0,2}?(?:items?|part|portion|matter|"
    r"business|one|bit)\b|(?:the\s+)?(?:rest|remainder|part|portion)\s+of\s+(?:the|this|our|"
    r"tonight's)\s+(?:meeting|session|agenda|evening|night|discussion)\b|(?:the\s+)?(?:rest|"
    r"remainder)\b(?!\s+of)|discussing\b|what\s+follows\b|(?:this\s+point|here|now)\s+on\b)")


def _any(*patterns: str) -> re.Pattern:
    return re.compile("|".join(f"(?:{pattern})" for pattern in patterns), re.I)


# In camera, closed, private, confidential, executive and secret sessions all mean the same thing here,
# and so do the nicknames "private private (private)" and "P / PP / PPP session" ("double P", "triple P").
_P_SESSION = (r"(?:private\s+private(?:\s+private)?(?:\s+(?:session|meeting|portion))?|"
              r"(?:(?:single|double|triple)\s+)?p{1,3}(?:[- ]p){0,2}\s+(?:session|meeting|portion))")
# Also "board-only / directors-only / trustees-only session", "non-public session" and the French "huis clos".
_ONLY = r"(?:board|directors?|trustees?)[- ]only\s+(?:session|meeting|portion)"
_TERM = (r"(?:in[- ]?camera|(?:closed|private|confidential|executive|secret|non[- ]?public)\s+"
         r"(?:session|meeting|portion)|session\s+in\s+camera|huis[- ]clos|" + _ONLY + "|" + _P_SESSION + ")")
_INTO = r"(?:(?:in)?to\s+|in\s+)?(?:(?:an?|the|our)\s+)?"
# What a board calls it, and what can just as well be something else: "a private meeting with the landlord".
# The last ones are how speech-to-text can write "in camera", "executive", "closed" and "confidential".
_MISHEARD = (r"in[- ]?(?:cam(?:ra|mera|ara)|comma\s+session)\b|execut(?:e|ed|of)?(?:\s+(?:of|if|off))?\s+session|"
             r"closet\s+session|confiden(?:ce|t|tial)\s+shell\s+session")
_CORE = (r"(?:in[- ]?cam(?:era)?\b|in-committee\b|closed\s+council\b|"
         r"(?<!\ba\s)closed\s+(?:committee|business)\b(?!\s+(?:on\s+(?:[\w'-]+\s+){1,2}(?:street|st|avenue|ave|road|rd|drive|"
         r"lane|boulevard|corner)|down|next\s+door|in\s+the|which|has|hours|owners?)\b)|" + _MISHEARD + r"|independent\s+(?:directors?'?\s+)?session|(?:closed(?:[- ]door)?|private|"
         r"confidential|exec(?:utive)?|secret|non[- ]?public)\s+(?:session|portion|part\s+of\s+the\s+meeting"
         r"|part\b(?!\s+of\b))|session\s+in\s+camera|huis[- ]clos|(?:board|directors?|trustees?)[- ]only\s+("
         r"?:session|meeting|portion|time|part|discussion|thing|bit)|private\s+private(?:\s+private)?(?:\s+("
         r"?:session|meeting|portion))?|(?:(?:single|double|triple)\s+)?p{1,3}(?:[- ]p){0,2}\s+(?:session|me"
         r"eting|portion))")
_MEETING = (r"(?:(?:closed(?:[- ]door)?|private|confidential|executive|secret|non[- ]?public)\s+meeting|"
            r"behind\s+closed\s+doors|off\s+the\s+record)")
_CLOSED = (rf"(?:{_CORE}|{_MEETING})")
# "The in-camera minutes", "our in-camera policy"
_NOT_THE_THING = (r"(?![\s-]+(?:minutes|polic\w+|agenda|notes?|room|binder|mode|order|reports?|file|folder|materials?|"
                  r"package|documents?|meetings|sessions|items)\b)")
_INTO = (r"(?:(?:in\s?)?to\s+|in\s+)?(?:(?:an?|the|our)\s+)?")
_PART = (r"(?:session|meeting|portion|part|item|discussion|stuff|bit)")
# The board itself, and everyone who isn't on it.
_OURS = r"(?:board(?:\s+members)?|directors?|trustees?|governors?)"
_OTHERS = (r"(?:(?:press\s+and\s+(?:the\s+)?)?public|management|staff|visitors|guests|observers|executives|n"
           r"on-?(?:directors|members|trustees|board\s+members))")
_GO = (r"(?:get(?:ting)?(?=\s+in)|move|moving|go|going|proceed(?:ing)?|recess(?:ing)?|enter(?:ing)?|"
       r"convene|retire|retiring|break|adjourn|switch|shift|resolve(?:\s+itself)?|turn|step|meet|"
       r"continue|stand|be|(?:we've|"
       r"we\s+have)\s+(?:now\s+)?(?:moved|"
       r"gone))")
# Ways of going in camera that need "we", "let's", a motion or "now" beside them.
_GOES_IN = _any(
    rf"\b{_GO}\s+(?:(?:now|us|the\s+meeting|this)\s+)?(?:{_INTO}{_CLOSED}|in\s?to\s+camera\b){_NOT_THE_THING}",
    rf"\b(?:motion|mover)\s+for\s+(?:the\s+|an?\s+)?{_CORE}{_NOT_THE_THING}",
    rf"\b(?:go|going|gone|move|moved|moving)\s+in(?:to)?\s+cameron"
    r"(?=\W*$|,?\s+(?:all|now|um|uh|at|for\s+(?:an?\s+(?:few|minute|moment|bit|item)|this|the\s+next)|"
    r"please|so|to\s+(?:discuss|talk|consider|deal))\b)",
    rf"\b(?:begin|start|open|call)\w*\s+(?:the\s+|our\s+|an?\s+)?{_CORE}"
    rf"(?!\s+(?:(?:for|at)\s+(?:[\w'-]+\s+){{1,4}}?)?(?:on\s+(?:\w+day)s?|every)\b|"
    rf"\s+for\s+(?:the\s+)?(?:beginners|seniors|kids|children|women|men|teens|youth|families|parents|students|swimmers)\b){_NOT_THE_THING}",
    r"\b(?:passed|adopted|motion|move\w*|resolution|resolved|like(?=[^.?!]{0,70}\bmeeting\s+(?:to|so|for|under)\b))\b"
    r"[^.?!]{0,30}?\bto\s+close\s+(?:this|that)\s+part\s+of\s+(?:the|our)\s+meeting\b(?!\s+(?:by|with|on)\b)",
    r"\b(?:rest|remainder|remaining\s+part)\s+of\s+(?:the|this|our)\s+meeting\b[^.?!]{0,40}?\b(?:be|is|will\s+be)\s+"
    rf"(?:held\s+|taken\s+|conducted\s+)?(?:in\s+)?{_CORE}",
    r"\bclos(?:e|ing)\s+(?:the|this|our)\s+(?:meeting|session)\s+to\s+(?:the\s+)?(?:public|members|guests|vi"
    r"sitors)\b",
    r"\bclose\s+(?:the|this|our)\s+meeting\s+(?:to|so\s+(?:that\s+)?we\s+can)\s+(?:discuss|consider|deal|tal"
    r"k|hear)\b",
    r"\b(?:go(?:ing)?|gonna\s+go|move|motion)\s+(?:to\s+go\s+)?(?:in(?:to)?\s+closed(?=\W*$|\s+(?:now|um|uh|"
    r"at)\b)|private(?=\W*$|\s+(?:now|um|uh|at|for\s+(?:a|this|the))\b)|into\s+committee\b)",
    r"\bdo\s+closed(?=\W*$|\s+now\b)",
    rf"\b(?:meet|continue|carry\s+on|proceed)\s+(?:with\s+)?(?:only\s+(?:the\s+)?)?{_OURS}\s+only\b",
    rf"\b(?:meet|do|discuss|take|continue|talk\s+about|have)\b[^.?!]{{0,50}}?\bwithout\s+(?:the\s+)?{_OTHERS}(?"
    r"=\W*$|\s+(?:here|present|in\s+the\s+room)\b)",
    r"\b(?:exclude|excluding)\s+(?:the\s+)?(?:press\s+and\s+(?:the\s+)?)?public\b"
    rf"(?!\s+from\s+(?!{_A_MEETING}))"
    r"|\b(?:press\s+and\s+)?publi"
    r"c\s+(?:be|is|are)\s+(?:now\s+)?excluded\b",
    r"\b(?:be|is\s+now|are\s+now|(?<=\bmeeting\s)is)\s+closed\s+to\s+(?:the\s+)?(?:public|members|guests|vis"
    r"itors)\b")
# "I'd like to take this in camera", "let's do the in-camera part", "I declare the meeting in camera"
_TAKES_IN = _any(
    r"\b(?:take|deal\s+with|discuss|handle|do|cover|hear|address|talk|hold|have|continue|put|like|"
    rf"declare|keep|consider|finish)\b(?:\s+(?!(?:so|but|let's|nothing|no|any|"
    rf"anything)\b)[\w'-]+){{0,5}}?\s+{_CORE}{_NOT_THE_THING}")
# Clear by themselves.
_IS_IN = _any(
    r"\bmeeting\s+is\s+(?:now\s+)?closed\s+to\s+the\s+public\b",
    r"\bwe(?:'re|\s+are)\s+(?:now\s+)?in\s+(?:closed(?=\W*$|\s+(?:now|at)\b)|committee\b(?!\s+(?:room|meetin"
    r"gs?)))",
    r"\b(?:board|council|committee|trustees|directors)(?:'s|\s+is|\s+are)?\s+(?:now\s+)?(?:conven\w+|meets?|"
    r"meeting|going\s+to\s+(?:meet|hold|have))\s+(?:now\s+)?(?:in\s+private\b|an?\s+closed[- ]door\s+\w+\s+now\b)",
    r"\bdeclare\s+(?:the|this)\s+meeting\s+(?:now\s+)?closed\s+to\s+the\s+public\b",
    rf"\bstands?\s+adjourned\s+to\s+(?:an?\s+|the\s+)?{_CORE}",
    rf"\b(?:call\s+this|this\s+is)\s+the\s+(?:start|beginning)\s+of\s+(?:the\s+|our\s+)?{_CORE}",
    r"\bclosed\s+meeting,?\s+which\s+I'm\s+(?:starting|opening)\s+now\b",
    r"\b(?:motion|mover)\s+to\s+(?:take|move|go)\s+(?:us\s+)?behind\s+closed\s+doors\b",
    r"\bpart\s+(?:two|2|ii|b)\s+(?:begins|starts|has\s+(?:now\s+)?begun)\b",
    rf"\b{_CORE}\s+is\s+(?:now\s+)?in\s+(?:order|effect|progress)\s+(?:now\b|as\s+of\b)",
    r"(?<!\bcity\s)(?<!\btown\s)(?<!\bschool\s)(?<!\bexecutive\s)(?<!\btheir\s)"
    rf"\b(?:council|committee|society|chamber|assembly)\s+is\s+(?:now\s+)?in\s+{_CORE}{_NOT_THE_THING}",
    rf"\b{_OURS}\s+only\s+(?:now\b|from\s+(?:here|now|this\s+point)\b)",
    rf"\bit(?:'s|\s+is)\s+(?:now\s+)?(?:(?:just|only)\s+(?:(?:the\s+)?(?:\w+\s+)?{_OURS}|us)(?:\s+(?:in\s+the"
    rf"\s+room|here|left))?(?:\s+now\b|(?=\W*$))|{_OURS}\s+only\b)",
    r"(?:à|\ba|\ben)\s+huis[- ]clos\b",
    r"\b(?:we|this|this\s+next\s+(?:one|item)|meeting|board|part|part\s+of\s+the\s+meeting|portion|session)("
    r"?:'re|'s|\s+is|\s+are|'ll\s+be|\s+will\s+be|\s+will\s+now\s+be)\s+(?:now\s+)?(?:(?:in|on|due\s+for)\s+"
    rf")?(?:(?:an?|the|our)\s+)?{_CORE}{_NOT_THE_THING}",
    rf"\b{_CORE}\s+(?:session\s+|portion\s+)?(?:begins|has\s+begun|is\s+(?:now\s+)?(?:open|starting|beginning"
    r")|starts|now)\b",
    rf"\b(?:now\s+for|just\s+the\s+(?:board|directors))\s+(?:the\s+|our\s+|an?\s+)?{_CORE}{_NOT_THE_THING}",
    rf"\b{_CORE}\s+time\b",
    r"\b(?:members|councillors|committee|trustees|governors|board|everyone)\s+(?:is\s+|are\s+)?"
    r"(?:content|happy|agreed|minded|willing)\s+to\s+exclude\s+(?:the\s+)?(?:press|public)\b",
    rf"\bpart\s+(?:two|2|ii|b),?\s+(?:so\s+)?{_OURS}\s+only\b",
    r"\b(?:its|it's|this\s+is|now)\s+(?:(?:now|uh|um|the)\s+)*(?:confidential|private|closed)\s+(?:bit|part|stuff)\s+(?:so|now)\b",
    rf"^\W*recording\s+(?:paused|stopped|off)\W+{_CORE}",
    r"\b(?:on\s+to|over\s+to|(?<!have\s)time\s+for|next\s+(?:up\s+)?is|brings\s+us\s+to)\s+(?:the\s+|our\s+|"
    rf"an?\s+)?{_CORE}{_NOT_THE_THING}")
_HEADING = re.compile(rf"^\W*(?:item\s+)?(?:\d+(?:\.\d+)*\W+)?{_CORE}(?:\s+{_PART})?\W*$", re.I)
# "Moving on, | in camera."
_ONLY_THAT = re.compile(rf"^\W*(?:(?:please|now|okay|and|then|this\s+is|going)\s+)*{_CORE}(?:\s+(?:now|please|"
    rf"then))*\W*$", re.I)
# Past or somebody else's: it counts only if the board is later said to be back.
_WENT_IN = _any(
    rf"\b(?:means|calls\s+for|needs|requires)\s+(?:an?\s+|the\s+)?{_CORE}{_NOT_THE_THING}",
    rf"\b(?:we|we've|i've)\s+(?:have|got|do\s+have)\s+(?:an?|one|the|our|some)\s+(?:\w+\s+)?{_CORE}{_NOT_THE_THING}",
    rf"\b(?:went|met|meet|moved|gone)\s+{_INTO}{_CORE}{_NOT_THE_THING}")
# "Could I ask everyone who isn't a director to leave?" By itself it can also be the end of a visit.
_SENDS_OUT = _any(
    r"\b(?:can|could|would|will|may)\s+(?:(?:i\s+(?:ask|have)|we\s+(?:ask|have))\s+)?(?:(?:our|the|all|any|you)\s+)*"
    r"(?:staff|guests?|visitors?|observers?|parents|public|members|presenters?)\b[^.?!]{0,20}?\b(?:leave|withdraw|"
    r"step\s+(?:out|outside)|wait\s+(?:out|outside|in\s+the\s+\w+)|log\s+off|drop\s+off)\b"
    r"(?!\s+(?:their|your|the|a|an|it|early)\b)",
    r"^\W*(?:(?:okay|all|our|and|so|staff|the)\s+)*(?:staff|guests|visitors|observers|parents),?\s+(?:please\s+|you\s+can\s+)?"
    r"(?:leave|step\s+(?:out|outside)|wait\s+outside|log\s+off)\b(?!\s+(?:their|your|a|an|it|early)\b)",
    rf"\b(?:ask|need|want|invite|get|have)\w*\s+(?:(?:our|the|all|any|you)\s+)*(?:{_OTHERS}|[\w ]{{0,30}}?"
    rf"{_OTHERS}\s+\w+|(?:everyone|everybody|anyone|those|people)\s+(?:else|who(?:'s|\s+is|\s+are)?\s*(?:n't|"
    r"\s?not|isn't|aren't)|not|except|other\s+than)\b)[^.?!]{0,40}?\b(?:to\s+)?(?:leave|withdraw|step\s+(?:o"
    r"ut|outside)|wait\s+outside|log\s+off|excuse)\b",
    r"\bask(?:ing)?\s+(?:our\s+|the\s+|all\s+)*[\w ]{0,30}?\b(?:staff|guests|visitors|governors|observers)\s"
    r"+to\s+(?:leave|withdraw|step\s+(?:out|outside))\b",
    r"\b(?:give|let)\s+(?:us|the\s+(?:board|directors|trustees))\s+(?:have\s+)?(?:the\s+room|(?:about\s+)?(?"
    r":a\s+few|a\s+couple\s+of|ten|five|fifteen|twenty|\d+)\s+minutes(?!\s+(?:on|of|about|for|to)\b))\b",
    r"\b(?:(?:can|could|would|will)\s+you|you\s+mind|mind)\s+(?:please\s+|just\s+)?(?:excus(?:e|ing)\s+us|(?"
    r":stepp?(?:ing)?|pop(?:ping)?|wait(?:ing)?)\s+(?:out(?:side)?|in\s+the\s+(?:hall|lobby|office)))\b",
    rf"\b(?:raise|minutes|discussion|chat|talk|meet|time)\b[^.?!]{{0,30}}?\bwithout\s+(?:the\s+)?{_OTHERS}\b",
    r"\b(?:everyone|everybody|anyone)\s+who\s*(?:is\s*n['o]?t|isn't|'s\s+not)\s+(?:an?\s+|on\s+the\s+)?"
    rf"{_OURS}\b[^.?!]{{0,40}}?\b(?:wait|leave|step|out|thank)\b",
    r"\b(?:directors|trustees|board|we)\s+(?:\w+\s+){0,2}?(?:have|take|need|want)\s+[\w ]{0,20}?(?:on\s+our"
    r"\s+own|alone|by\s+ourselves|among\s+ourselves)\b",
    r"\b(?:see|show)\s+(?:our\s+|the\s+)?(?:visitors|guests|public)\s+out\b",
    r"\b(?:visitors|guests|public)\b[^.?!]{0,30}?\bmake\s+(?:their|your)\s+way\s+out\b",
    r"\bdid\s+this\s+one\s+behind\s+closed\s+doors\b",
    r"\b(?:confidential|exempt|reserved)\s+(?:item|business|matter|paper)\b|\b(?:item|paper|matter)\s+is\s+c"
    r"onfidential\b",
    r"\bneed\s+(?:you|everyone|everybody)\s+to\s+wait\s+outside\b")
# "They've gone." "The doors are closed."
_ROOM_IS_CLEAR = re.compile(r"\b(?:they(?:'ve| have) (?:all )?(?:gone|left)|(?:they're|theyre|they are|(?:visitors|guests|staff|ever"
    r"yone else) (?:is|are|have)) (?:both |all |now )*(?:gone|left|off|out)|doors?(?:'s| is| are) (?:now )?("
    r"?:closed|shut)|room(?:'s| is) (?:now )?clear|(?:has|have|'s) (?:now )?left the (?:room|meeting|call)|c"
    r"losed the door|just the (?:two|three|four|five|six|seven|eight|nine|ten) of us)\b", re.I)
# "Staff may now rejoin us." "Jen, bring them back in." It ends only a part that began with people being sent out.
_PEOPLE_BACK = re.compile(r"\b(?:re-?join(?:ed|ing)?\s+us|have\s+re-?joined|re-?admitted|(?:have|has|'ve)\s+(?:all\s+)?come\s+back"
    r"\s+in|(?:is|are|'s|'re)\s+(?:all\s+|both\s+)?(?:back(?:\s+(?:in|on|with\s+us))?|with\s+us\s+again)(?="
    r"\W|$)|(?:invite|bring|have|let|call|get|ask)\s+(?:[\w']+\s+){1,5}?back(?:\s+(?:in|on|up))?|(?:go\s+)?("
    r"?:fetch|get)\s+(?:management|staff|the\s+(?:others|guests|visitors|staff|public)|[A-ZÀ-Þ][\w'-]+)(?=\W"
    r"*$|\s+(?:now|back))|come\s+(?:on\s+|back\s+)in(?!\s+(?:the\s+)?(?:January|"
    r"February|March|April|May|June|July|August|September|October|November|December|spring|summer|fall|autumn|winter|\d))|open\s+the\s+doors?)", re.I)
# "Bob, could you step out for this one, since it's your conflict?" The rest of the board carries on in the open.
_ONE_ITEM = re.compile(r"\bconflicts?\b|\brecus\w*|\bdeclar\w+", re.I)
_NOT_ASKED_NOW = re.compile(r"\b(?:if|had to|have to|used to)\b", re.I)
_IS_OTHERS = re.compile(rf"\b{_OTHERS}(?:'?s)?\b", re.I)
_NOW = re.compile(r"\b(?:let's|let us|now|motion|mover|in favou?r of|i(?:'d| would)? move|shall we|(?:can|could|"
    r"should) we|we(?:'re|'ve| are) (?:now )?(?:moving|going|moved|gone|in))\b", re.I)
_WISH = re.compile(r"\b(?:i(?:'d| would) (?:like|ask|suggest|prefer)|i(?:'ll| will)? need (?:a (?:motion|mover)|"
    r"some(?:one|body)|\w[\w'-]+) to|(?:can|could|would|will) (?:some(?:one|body)|any(?:one|body)|\w[\w'-]+)"
    r"(?: please)? (?:take|put|move)|who(?:'ll| will| wants to| can| would like to)|(?:take|put|get) us|"
    r"i want|we(?:'ll| will) (?!be\b)|we (?:need|"
    r"have) to|i think we)", re.I)
_SUBJECT = re.compile(r"\b(?:we|let's|let us|us|motion|mover|(?:the|this) (?:board|meeting)|i(?:'d|"
    r" would)? move)\b", re.I)
_LATER = re.compile(r"\b(?:(?:at|towards?) the (?:very )?end|later|afterwards?|after (?:that|the|this|we)|"
    r"before we (?:adjourn|"
    r"finish|leave|close|go|wrap)|once|when|tonight|eventually|to finish|finally|last(?:ly)? (?:item|"
    r"thing)|then we|to add|agenda (?:has|is|includes)|item (?:number )?[^\s,]+ (?:will|is))\b", re.I)
# "Let's do the roof first and then go in camera": a plan, even with "let's".
_PLANNED = re.compile(r"\buntil we\b|\b(?:right )?after the\b|\bfirst\b|\bas soon as\b|\bthen (?:\w+ ){0,4}(?:go|"
    r"going|move|moving|in)\b|\blater\b|\b(?:stuff|item|part|session|camera|that|it) last\b|\bat the (?:very )?end\b|"
    r"\bwe(?:'ll| will) be (?:going|moving)\b.*\bat\b", re.I)
# "Reports, then the picnic, then in camera": the order of the evening.
_ORDER = re.compile(r"\bthen\b[^.?!]*\bthen\b", re.I)
_IF_NEEDED = re.compile(r"^\W*(?:\w+\W+)?if\b.*\b(?:should|could|would|might|may)\b", re.I)
_REFUSED = re.compile(r"\blet's not\b|\bnot (?:go|going|be|do)\b", re.I)
_RULE_LETS_US = re.compile(r"\b(?:by-?laws?|policy|act|rules?|legislation) (?:\w+ )?let us\b", re.I)
_LAST_TIME = re.compile(r"\b(?:last|previous) (?:month|meeting|time|week|year)\b", re.I)
_NOT_NEEDED = re.compile(r"\b(?:don't|do not|didn't|doesn't|won't|no)\s+(?:\w+\s+){0,3}?(?:need|have|want|"
    r"reason)\b", re.I)
_ANOTHER_DAY = re.compile(r"\b(?:last (?:month|meeting|time|week|year)|next (?:month|meeting|time|year)|previous\w*|"
    r"when we (?:went|"
    r"were|met)|(?:in|at the) (?:january|february|march|april|may|june|july|august|september|october|"
    r"november|december)\b)", re.I)
_NEXT_TIME_AFTER = re.compile(r"^\s*(?:session\s+)?(?:at|in|during|for)?\s*(?:the\s+|our\s+)?next\s+(?:month|"
    r"meeting|time|"
    r"year)\b", re.I)
_ONLY_A_RULE = re.compile(r"\b(?:by-?laws?|policy|act|rules?|legislation)\b[^.?!]*\b(?:say\w*|may|can|allow\w*|let\w*|"
    r"permit\w*|require\w*)\b|\bboards?\s+(?:may|can)\b", re.I)
_REFUSES = re.compile(r"^\W*(?:very funny|no|nope|nah|not (?:now|tonight|really|yet))\b|\bdon't think so\b|\bno need\b", re.I)
_DEFEATED = re.compile(r"\b(?:defeated|not carried|have to do (?:it|this|that) in (?:public|the open)|(?:doesn't|does not|didn't) (?:carry|pass)|(?:motion|it) (?:fails|"
    r"failed|dies)|(?:is|it's|that's) lost|(?:stay|remain|stick) (?:\w+ )?in (?:the )?(?:open|public))\b", re.I)
_OPEN_SESSION = (r"(?:(?:the\s+)?(?:open|public|regular)\s+"
                 r"(?:session\b|portion\b|part\b(?!\s+of\b)|part\s+of\s+(?:the|our)\s+meeting\b)|"
                 r"(?:the\s+)?open\s+(?:council|business)\b(?!\s+(?:hours|accounts?|with|on)\b))")
_OPEN_MEETING = (r"(?:the\s+)?(?:open|public|regular)\s+meeting\b(?!\s+(?:schedule|room|times?|dates?|format|"
                 r"at|on|every|where|that|which|in)\b)")
_RETURNS = _any(
    r"\bnotes\s+(?:are|is)\s+(?:back\s+on|on\s+again)(?=\s*(?:$|[,.;!])|\s+now\W*$)|"
    r"(?:^\W*(?:[\w'-]+,\s*)?|\b(?:you\s+(?:can|may)|let's|please)\s+)start\s+(?:writing|taking\s+notes|the\s+notes)\s+again"
    r"(?=\W*$|,\s*[\w'-]+\W*$)|\bwe(?:'re|\s+are)\s+back\s+to\s+regular\s+business(?=\W*$)",
    r"\b(?:we(?:'re|\s+are)|we've\s+come|com(?:e|ing))\s+(?:now\s+)?out\s+of\s+(?:in\s+)?cameron\b"
    r"(?=\W*$|,?\s+(?:thanks|now)\W*$|\s+(?:now\s+)?(?:um|uh|at|so|it's|its)\b)",
    r"\bopen\s+(?:business|council)\s+(?:resumes|is\s+(?:now\s+)?(?:back|resumed))\b",
    r"(?:^\W*(?:(?:okay|ok|so|and)\W+)*|\b(?:that's|that\s+is|that's\s+us|thats|thats\s+us)\s+(?:the\s+)?)"
    rf"(?:end|finished|done)\s+(?:of\s+|with\s+)?(?:the\s+|our\s+)?{_CORE}",
    rf"\bthat\s+wraps\s+up\s+(?:the\s+|our\s+)?{_CORE}(?!\s+(?:item|number|topic|matter)\b)",
    r"\bcommittee\s+of\s+the\s+whole\s+(?:has\s+)?(?:risen|rises|is\s+(?:done|over|finished))\b",
    r"\bdeclare\s+(?:the|this)\s+meeting\s+open\s+to\s+the\s+public\b",
    r"\b(?:private|closed|confidential)\s+part\s+(?:is\s+)?(?:now\s+)?(?:done|over|finished)\b",
    r"\bwe(?:'ve|\s+have)\s+finished\s+in\s+private\b|\bre-?opening\s+the\s+(?:public|open|regular|ordinary)\s+meeting\b",
    r"\b(?:that's|that\s+is|this\s+is|we've\s+reached)\s+the\s+end\s+of\s+part\s+(?:two|2|ii|b)\b",
    r"\bre-?opened\s+to\s+(?:the\s+)?public\b",
    r"\bmeeting(?:'s|\s+is)\s+(?:now\s+)?open\s+again\b",
    r"\b(?:concludes?|completes?|ends?|closes?)\s+(?:the\s+|our\s+)?(?:(?:confidential|exempt|reserved)\s+(?"
    r":business|items?|part)|part\s+(?:two|2|ii|b))\b",
    r"\b(?:confidential|exempt|reserved)\s+(?:business|item|matter|part|bit)(?:'s|\s+is|\s+are)?\s+(?:now\s+"
    r")?(?:closed|finished|concluded|over|done|complete)\b",
    r"\b(?:done|finished)\s+(?:with\s+)?(?:behind\s+closed\s+doors|the\s+(?:private|confidential|closed)\s+("
    r"?:part|bit|stuff|item))\b",
    r"\bback\s+(?:in)?to\s+(?:the\s+)?open(?:\s+agenda\b|(?=\W*$|\s+(?:now|um|uh)\b))",
    r"\bwe(?:'re|\s+are)\s+(?:now\s+|back\s+)*in\s+open(?=\W*$|\s+(?:now|um|uh|at|it's|meeting)\b)",
    r"\bnote\s[^?]{0,30}\bopen\s+session\b",
    r"\bout\s+of\s+committee\b",
    rf"\b(?:board|meeting)\s+is\s+(?:now\s+)?out\s+of\s+{_INTO}(?:cam(?:era)?\b|{_CORE})",
    r"\bback\s+in\s+(?:the\s+|an?\s+)?(?:open|public|regular)\s+meeting\b(?!\s+(?:room|schedule))",
    r"\bwe(?:'re|\s+are)\s+(?:back\s+)?into\s+the\s+(?:regular|open|public)\s+agenda\b",
    r"\b(?:closed|confidential|private|executive)\s+sessions\s+(?:over|finished|done|ended)\b",
    r"\bmeetings\s+open\s+again\b",
    r"\bmotion\s+to\s+(?:resume|re-?open)\s+the\s+(?:open|public|regular)\s+meeting\b",
    r"\b(?:move|motion|vote)\b[^.?!]{0,20}?\b(?:open\s+the\s+meeting\s+again|re-?open\s+the\s+meeting)\b",
    r"\bwe(?:'re|\s+are)\s+(?:back\s+)?in\s+public\s+again\b",
    r"^\W*(?:(?:okay|ok|and|so)\W+)*we(?:'re|\s+are)\s+out\s+of\s+it\b.*\b(?:regular|open|public)\s+session"
    r"\b|\bwe(?:'re|\s+are)\s+out\s+of\s+it(?=,\s+\d)",
    r"\b(?:closed|private)\s+meeting\s+(?:is\s+)?(?:now\s+)?(?:ended|over|closed)\b",
    r"\b(?:return\w*|back|resum\w*|reconven\w*|go(?:ing)?|mov(?:e|ing)|com(?:e|ing))\s+(?:to|in|into)\s+"
    rf"{_OPEN_SESSION}",
    r"\b(?:com(?:e|es|ing)|came|go(?:ing)?|mov(?:e|ing)|get(?:ting)?|we're|we\s+are|now|step(?:ping)?)\s+(?:"
    rf"(?:back|now|us|the\s+meeting|officially|all|finally)\s+)?out\s+of\s+{_INTO}(?:cam(?:era)?\b|{_CORE})",
    rf"\b(?:return\w*|back|com(?:e|es|ing)|came|emerg\w*)\s+from\s+{_INTO}{_CORE}",
    r"\b(?:we|let's|motion\s+to|move\s+to|in\s+favou?r\s+of)\s+(?:\w+\s+){0,2}?(?:leav(?:e|ing)|exit(?:ing)?"
    rf")\s+{_INTO}(?:cam(?:era)?\b|{_CORE})",
    r"(?:^\W*(?:(?:okay|so|and)\W+)*|\b(?:we|we've|we\s+have|let's|i|i'll|we'll|that|this|motion\s+to|move\s"
    rf"+to|will|now)\s+)(?:end|clos|conclud|finish)(?:e|s|es|ed|ing)?\s+(?:of\s+)?(?:the\s+|our\s+)?{_CORE}"
    rf"{_NOT_THE_THING}",
    rf"\b{_CORE}(?:\s+(?:session|portion|part|stuff))?(?:'s|\s+is|\s+has)?\s+(?:now\s+)?(?:over|adjourned|end"
    r"ed|done|finished|concluded|closed)\b",
    rf"^\W*(?:(?:okay|ok|alright|all\s+right|so|and|now|well)\W+)*out\s+of\s+{_INTO}(?:cam(?:era)?\b|{_CORE})",
    rf"\b(?:that's|that\s+is|this\s+is)\s+(?:(?:it|all)\s+(?:for\s+)?|the\s+(?:end|last)\s+of\s+){_INTO}"
    rf"{_CORE}",
    rf"\bwe\s+can\s+(?:now\s+)?(?:end|close)\s+{_INTO}{_CORE}",
    r"(?:\bwe(?:'re|\s+are)|^\W*(?:(?:okay|ok|alright|so)\W+)+)\s*(?:all\s+)?(?:done|finished)\s+(?:with\s+)"
    rf"?{_INTO}{_CORE}",
    r"\bback\s+in\s+(?:the\s+)?open\W*$",
    r"\bwe(?:'re|\s+are)\s+(?:back\s+out\W*$|open\s+again\b)",
    r"^\W*recording\s+(?:resum\w*|restart\w*|back\s+on)",
    rf"\b(?:rise|rose|rising|risen)\s+(?:and\s+report|from\s+{_INTO}{_CORE})\b",
    r"\b(?:open|public|regular)\s+session\s+(?:has\s+|is\s+)?(?:resum\w*|reconven\w*|back|again)\b",
    r"\bmeeting\s+is\s+(?:now\s+)?(?:open\s+(?:to\s+the\s+public\s+)?again|back\s+in\s+(?:the\s+)?open)\b",
    r"\bno\s+longer\s+in[- ]?camera\b|\bnot\s+in[- ]?camera\s+any\s?more\b",
    r"\bwe\s+(?:can\s+)?(?:come|go)\s+back\s+out\W*$",
    r"\bback\s+on\s+the\s+(?:public\s+)?record\b",
    r"\b(?:return|returned|go(?:ne)?\s+back)\s+to\s+(?:the\s+|our\s+)?(?:regular|public|open)\s+meeting\b",
    r"\bmeeting\s+in\s+(?:public|the\s+open)\s+again\b",
    r"\bcall(?:ing)?\s+(?:the\s+|our\s+)?(?:open|public|regular)\s+meeting\s+back\s+to\s+order\b",
    rf"\b{_CORE}(?:\s+(?:session|portion|part|discussion))?(?:\s+is|\s+has)?\s+(?:now\s+)?complete\b",
    r"\bwe(?:'re|\s+are)\s+back\s+in\s+(?:the\s+)?open\s+(?:um|uh|now|and|so)\b",
    r"^\W*open\s+session\W*$")
# These also come up in private talk: "I'm calling the meeting back to order". A plain "we're back in open
# session" later counts for more.
_WEAK_RETURNS = _any(
    r"\b(?:that's|thats|that\s+is)\s+the\s+(?:confidential|private|closed|exempt|board-only)\s+"
    r"(?:items?|stuff|bit|part|papers?|business)(?=\W*$|[,.;])"
    r"|\bfinished\s+the\s+(?:confidential|private|exempt)\s+reports?\b",
    r"^\W*(?:(?:okay|ok|alright|so|and|now)\W+)*ex[- ]camera(?=\W*$|[,.;]|\s+(?:now|again)\b)",
    r"\b(?:that's|thats|that\s+is)\s+(?:(?:it|all)\s+for\s+the\s+(?:confidential|private|closed|exempt|boa"
    r"rd-only)\s+(?:items?|stuff|bit|part|papers?|business)(?:\s+(?:finished|done|over))?(?=\W*$|[,.;])|th"
    r"e\s+(?:confidential|private|closed|exempt|board-only)\s+(?:items?|stuff|bit|part|papers?|business)"
    r"\s+(?:finished|done|over)\b)",
    r"\b(?:committee|council|board|we|we've|have|has)\s+(?:have\s+|has\s+)?(?:now\s+)?finished\s+(?:with"
    r"\s+the\s+(?:confidential|private|exempt)\s+(?:items?|reports?|papers?|business)\b|the\s+(?:confident"
    r"ial|private|exempt)\s+(?:items?|papers?|business)(?=\W*$|[,.;]))",
    r"\b(?:the\s+)?press\s+and\s+(?:the\s+)?public\s+(?:may|can)\s+(?:now\s+)?(?:come\s+back|return|re-?en"
    r"ter)\b(?!\s+(?:at|in\s+(?:an?|\w+\s+minutes)|when|after|once|later|tomorrow|next)\b)",
    r"\bcall(?:ing)?\s+(?:the\s+|this\s+|our\s+)?meeting\s+back\s+to\s+order\b",
    r"\bboard\s+has\s+(?:now\s+)?reconvened\b(?=\W*$|[.,])")
# The words themselves say that the private part is over, or what comes next does. Without either it stays private.
_SAYS_ENDED = re.compile(r"\b(?:it|all)\s+for\s+the\b|\b(?:finished|done|over)\W*$|"
    r"\bfinished\s+(?:with\s+)?the\s+\w+\s+(?:items?|papers?|business)\b"
    r"|\bfinished\s+with\s+the\s+\w+\s+reports?\b|\bex[- ]camera\b|"
    r"\b(?:press|public)\b.*\b(?:now|back\s+in)\b", re.I)
_MOVES_ON = re.compile(r"\bitem\s+(?:number\s+)?(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen)\b"
    r"(?!\s+(?:in|on|of|from)\s+(?!(?:the|our|tonight's)\s+(?:agenda|list)\b))|"
    r"\bnext\s+item\b(?!\s+(?:in|on|of|from)\s+(?!(?:the|our|tonight's)\s+(?:agenda|list)\b))|"
    r"\bback\s+to\s+(?:the\s+|our\s+)?agenda\b|\bcome\s+(?:on\s+)?back\s+in\b", re.I)
# Only with "we" beside it: "he'd come back to the regular meeting" isn't the board's return.
_RETURNS_TO_MEETING = re.compile(rf"\b(?:we|let's|us|motion)(?:'re|'ll|\s+[\w']+){{0,5}}?\s+(?:back|return|"
    rf"resume)\s+(?:to|in|into)\s+{_OPEN_MEETING}|"
    rf"\b(?:we|let's)(?:'ll|\s+will|\s+can)?\s+(?:now\s+)?(?:resume|reconvene)\s+{_OPEN_MEETING}|"
    rf"\bi(?:'m|\s+am)\s+(?:now\s+)?(?:resuming|reconvening)\s+{_OPEN_MEETING}|(?:^\W*(?:(?:okay|"
    r"ok|alright|so|and|now)\W+)*|\b(?:we're|we\s+are|let's\s+(?:go|get))\s+)back\s+to\s+(?:the|"
    r"our)\s+(?:regular\s+)?agenda\b|\b(?:we're|we\s+are|to\s+go)\s+back\s+in(?:to)?\s+session\W*$|"
    r"\bwe(?:'re|\s+are)\s+(?:now\s+)?back\s+in\s+(?:the\s+)?(?:open|public)\W*$", re.I)
# This can also be said in an ordinary meeting, so by itself it only ends a part that has started.
_IN_THE_OPEN = re.compile(r"\b(?:we(?:'re|\s+are)\s+(?:now\s+)?in|(?:this|it)(?:'s|\s+is)\s+(?:now\s+)?)\s*"
    r"(?:the\s+|an?\s+|our\s+)?(?:open|public)\s+(?:session|"
    r"meeting)\b(?:\s+(?:again|"
    r"now))?", re.I)
_NAMES_IT = re.compile(rf"\b{_CLOSED}\b", re.I)
_NOTHING_ELSE = re.compile(r"\bif (?:there(?:'s| is| are)\s+|we have\s+)?(?:nothing|no\w*)\b[^,;]{0,25}?\b(?:else|"
    r"further|"
    r"more|objections?|questions?)\b|\b(?:unless|if)\s+(?:any(?:one|body)(?:\s+(?:here|else))?|no(?:\s?one|body)|"
    r"there(?:'s| is| are)\s+(?:an?\s+|any\s+|no\s+)?)\s*(?:objects?|objections?|minds?|disagrees?)\b", re.I)
_NOT_LEAVING = re.compile(r"\b(?:before|once|when|until|till|unless|if|nobody|no one|never|not|don't|won't|can't|"
    r"aren't|"
    r"isn't|after we)\b", re.I)
_BOARD_SAYS = re.compile(r"\b(?:we|we're|we've|we'll|let's|us|everyone|motion|board|meeting|that|this|i(?:'ll|'d| will|"
    r" declare| would)?)\b", re.I)
_EVERYBODY = re.compile(r"^\W*(?:(?:okay|ok|that's|is)\W+)*every(?:body|one)(?:'s| is)?(?: (?:good|okay|agreed|"
    r"in favou?r))*\W*$", re.I)
_ASKS_TO_LEAVE = re.compile(r"\?|\b(?:motion|mover|i(?:'d| would|'m gonna|'m going to)? move|moved|ready to)\b", re.I)
_PLANS_TO_LEAVE = re.compile(r"\b(?:let's|we'll|we will|we can|we should|we could|going to|like to|want to|"
    r"need to)\b", re.I)
_OBJECTS = re.compile(r"^\W*(?:(?:oh|sorry|actually|well|yes|yeah|sure|okay)\W+)*(?:wait|hold on|hang on|not yet|"
    r"no|before|just|but|first|while we)\b|\b(?:one|a) (?:more|last|final|quick) (?:thing|word|"
    r"question|point|item)\b", re.I)
_CARRIED = re.compile(r"\b(?:carried|carries|passed|passes|all ayes|ayes have it)\b", re.I)
# Without punctuation: "all in favour good hi jen come on back", "carried okay so item thirteen is the picnic"
_VOTED_AND_ON = re.compile(r"^\W*(?:(?:okay|ok|and|so|"
    r"alright)\s+)*(?:(?:all\s+)?(?:those\s+)?in\s+favou?r(?:\s+(?:any\s+)?(?:opposed|"
    r"objections))?\s+(?:okay|ok|good|great|perfect|thanks|carried|passed)|any(?:body|one)?\s+(?:opposed|"
    r"against|objections)\s+no|every(?:one|body)(?:'s|\s+is)\s+in\s+favou?r|carried|passed)\b(?=\W)", re.I)
_IN_FAVOUR = re.compile(r"\bin favou?r\b", re.I)
_AGREES = re.compile(r"^\W*(?:(?:yes|yep|yeah|sure|agreed|please|of course|absolutely|go ahead|i think so)\W*)+$", re.I)
# Only plain voting words: "the complaint against Ann" mustn't count, because it would stay in open session.
_VOTING = re.compile(r"^\W*(?:(?:okay|ok|great|thanks|thank you|and|all right|alright|yes|yep|yeah|sure|"
    r"well),?\s+)*(?:again|second(?:ed|"
    r"er)?(?:\s+(?:by\s+)?\S+(?:\s+\S+)?)?|you\s+do|i(?:'ll|\s+will|\s+can)\s+make\s+(?:that|the|"
    r"a)\s+motion|i(?:'ll|\s+will)?\s+(?:so\s+)?(?:move|second)(?:\s+(?:it|that|the motion))?|"
    r"(?:so\s+)?moved(?:\s+(?:by\s+)?\S+)?|"
    r"moved\s+by\s+\S+\s+\S+|(?:that's\s+|that\s+is\s+|motion\s+(?:is\s+)?|the\s+motion\s+is\s+)?(?:carried|"
    r"passed|agreed)(?:\s+unanimously)?|(?:(?:any(?:one|body)?|all|those)\s+)*(?:in\s+favou?r|opposed|"
    r"against|abstain\w*|abstentions?|objections?|discussion)|(?:all|everyone)\s+agreed|(?:is\s+there\s+|do\s+i\s+have\s+)?a\s+(?:mover|"
    r"seconder))\W*$", re.I)
_MOVED = re.compile(r"^\W*(?:(?:okay|ok|sure|yes|yep|yeah)\W+)*(?:so\s+moved|moved|i(?:'ll|\s+will|'d)?\s+(?:so\s+)?"
    r"move(?:\s+(?:it|that))?|i(?:'ll|\s+will)\s+make\s+(?:it|that(?:\s+motion)?))\W*$", re.I)
_SECONDED = re.compile(r"^\W*(?:(?:okay|ok|sure|yes|yep|yeah|and|happy to|me too)\W+)*(?:i(?:'ll|\s+will|'d|"
    r"\s+can)?\s+)?second(?:ed)?\b", re.I)
# "Second, and then I've got to run." No names or figures: these words are read as open business.
_SECONDS_AND_LEAVES = re.compile(r"^\W*(?:i(?:'ll|\s+will)?\s+)?second(?:ed)?,?\s+(?:and|but)\s+(?:then\s+)?i(?:'ve|"
    r"'ll|\s+have|'m)?\s+(?:got\s+to|gotta|have\s+to|need\s+to|must|will|going\s+to)?\s*(?:run|go|leave|"
    r"head\s+out)\W*$", re.I)
_MOVES = re.compile(r"\bi(?:'ll|\s+will|'d|\s+would)?\s+(?:so\s+)?move\b|^\W*(?:\w+\W+){0,2}?moved?\s+(?:that|to|we|"
    r"by)\b", re.I)
_AT_ANOTHER_TIME = re.compile(r"\b(?:be moved|after|later|at the end|once|when|until|next (?:month|meeting|time)|"
    r"last (?:month|meeting|time))\b", re.I)
_REMINDS = re.compile(r"\bwe(?:'re|\s+are)\s+(?:still\s+|already\s+)?in[- ]camera\b(?!\s+(?:now|as\s+of))", re.I)
_ITS_SUBJECT = re.compile(r"^(?:for|to|on|about|over|because|regarding)\s", re.I)
_NO_SECONDER = re.compile(r"\bmotion (?:fails|dies|falls)\b|\bno seconder\b|\bfor (?:lack|want) of a seconder\b", re.I)
_BARE_TIME = re.compile(r"^\W*(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)[- ](?:oh[- ]\w+|"
    r"(?:thir|four|fif|six|seven|eigh|nine)teen|ten|eleven|twelve|(?:twen|thir|for|fif)ty(?:[- ](?:one|two|three|four|"
    r"five|six|seven|eight|nine))?)(?:\s+[ap]\.?m)?\W*$", re.I)
_THANKS_ONLY = re.compile(r"^\W*(?:(?:thank\s+you|thanks|okay|ok|great|alright|all\s+right|good|"
    r"perfect)\W*)+(?:[\w'-]+\W*)?$", re.I)
_ONLY_TIME = re.compile(r"^\W*(?:(?:the )?door(?:'s| is) (?:shut|closed),?\s+(?:and\s+)?)?(?:it's|it is|the time is|at)\s+"
    r"(?:(?:\d{1,2}(?::\d{2})?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|"
    r"nine)teen|twenty|thirty|forty|fifty|oh|quarter|half|past|after|to|till|minutes?|o'?\s?clock|[ap]\.?\s?m\b\.?|now|just|"
    r"about|around|exactly|almost|nearly|by my (?:watch|phone|clock))[\s.-]*)+\W*$", re.I)
_ADJOURNS = re.compile(r"\badjourn", re.I)
_STATES_TIME = re.compile(r"\b(?:it's|it is|time is)\s+(?:now\s+)?(?:\w+\s+){0,2}?(?:\d{1,2}:\d{2}|(?:one|two|three|"
    r"four|"
    r"five|six|seven|eight|nine|ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|nine)teen|"
    r"quarter|twenty|half)\b)|\badjourn\w*\b", re.I)
_TIME_WORD = re.compile(r"\b(?:it's|it is|time is|at)\s+(?:now\s+)?(?=(?:one|two|three|four|five|six|seven|eight|nine|"
    r"ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|nine)teen|"
    r"quarter|twenty|half)\b)", re.I)
# The only words that may stay in open session in the same sentence as going in or coming out.
_TELLS_TIME = re.compile(r"\b(?:it's|it is|time is|at|as of|o'clock)\b|\d:\d\d", re.I)
_AMOUNT = re.compile(r"[$%]|\b(?:hundred|thousand|million|dollars?|percent)\b", re.I)
_NAMED = re.compile(rf"\b{_CORE}\b{_NOT_THE_THING}", re.I)
_NOT_THIS_ONE = re.compile(r"\b(?:nothing|no|none|any|anything|not|isn't|don't|doesn't|never|pulled|defer\w*|"
    r"table the|attendance|that's off|had planned|we'd planned|cancel\w*|"
    r"city|council|school board|they|their|committee|clinic|kids|family|mayor|means?|public swim|"
    r"minutes|policy|(?:matters|items) (?:have|need) to)\b", re.I)
# Speech-to-text often leaves out apostrophes: "so were back in open session", "ill second it".
_LISTED = re.compile(r"^\W*(?:item\s+)?\d+(?:\.\d+)*[.)]?\s", re.I)
_REPORTS_OUT = re.compile(r"\breport(?:ing|ed)?\s+(?:back\s+)?out\b|\brise\s+and\s+report\b|\b(?:from|while|"
    r"during)\s+(?:we\s+were\s+)?(?:the\s+)?(?:in[- ]camera|"
    r"closed|private)\b|\b(?:board|committee|we)\s+met\s+in[- ]camera\b.*\band\s+gave\b", re.I)
_ASKS_WHO = re.compile(r"\b(?:mover|seconder|moved\s+by|seconded\s+by|who(?:'ll|\s+will)?\s+(?:move|"
    r"second)s?)\W*$", re.I)
_FULL_NAME = re.compile(r"^\W*(?:(?:Mr|Mrs|Ms|Dr)\.?\s+)?[A-Z][\w'-]+(?:\s+[A-Z][\w'-]+)?\W*$")
_REGULAR_ENDS = re.compile(r"^\W*(?:(?:the|our)\s+)?(?:(?:regular|open|public)\s+)?(?:meeting|session)\s+(?:is|was|"
    r"has\s+been)\s+"
                           r"(?:now\s+)?adjourned(?:\s+at\s+[\w:.' -]{1,20})?\W*$", re.I)
_ADJOURN = re.compile(r"\badjourn", re.I)
_AGENDA_TITLE = re.compile(rf"\bin[- ]?camera\b|\b{_TERM}\b", re.I)
# A line that just names the session (e.g. "Next is item 7, the closed session"): used only when the
# agenda has an in-camera item and nothing clearer was said.
_MENTION = re.compile(rf"\b{_TERM}\b", re.I)
MENTION = _MENTION


@dataclass
class Session:
    start: int  # first line of in-camera discussion
    end: int  # line where open session resumes (exclusive end of the in-camera part)
    start_time: str = ""
    end_time: str = ""
    clear: bool = True  # False: the end could not be found, so it may include too much or too little
    ends_meeting: bool = False  # "adjourn to in camera", or in camera after the regular meeting adjourned
    open_lines: list[int] = field(default_factory=list)  # lines inside it that are open business: the vote on going in
    no_return: bool = False  # nobody clearly returned to open session: the rest of the meeting was in camera


@dataclass
class Detection:
    sessions: list[Session]
    unclear: bool = False  # signs of an in-camera session that could not be placed (note in the minutes)


_BEFORE_WERE = (r"(^\W*|[.,!?]\s|\b(?:so|okay|ok|and|now|um|uh|alright|right|cause|because|it|then|but|good|great|"
    r"session|"
                r"camera)\s)")
# Speech-to-text often leaves out apostrophes: "so were back in open session", "ill second it".
_PRIVATELY = r"(?:closed|private|executive|confidential)\s+(?:session|meeting|part|portion)\b"
_NO_APOSTROPHE = [(re.compile(pattern, re.I), new) for pattern, new in (
    (_BEFORE_WERE + r"were(?=\s+(?:now|back|gonna|going|out|in|at|on|done|finished|moving|not|all|officially)\b)",
     r"\1we're"),
    # "The washrooms were locked and were open again by noon"
    (r"(^\W*|\b(?:so|okay|ok|now|alright|right)\s)were(?=\s+open\b)", r"\1we're"),
    (_BEFORE_WERE + r"well(?=\s+(?:go|take|move|come|do|have|be|need|end|resume)\b)", r"\1we'll"),
    (r"(^\W*|[.,!?]\s|\b(?:so|okay|ok|and|now|then|um|uh|alright|right|well|good|great|but|yeah|yes|no|seven|eight|o'clock)\s)"
     r"lets(?=\s+(?:go|come|move|take|do|end|get|not|have|start|resume|let)\b)", r"\1let's"),
    (r"\bill(?=\s+(?:so\s+)?(?:move|second|make|ask|end|take|let|call|do)\b)", "I'll"),
    (r"\bthats\b", "that's"),
    (r"\bits(?=\s+(?:now|just|only|board|directors|trustees|\d|one|two|three|four|five|six|seven|eight|nine|ten|eleven|"
     r"twelve|half|quarter)\b)", "it's"), (r"\bim\b", "I'm"), (r"\bweve\b", "we've"), (r"\btheres\b", "there's"),
    (r"\b(do|does|did|is|are|was|have|has|should|would|could|ca|wo)nt\b", r"\1n't"),
    # Going back in camera is going in.
    (r"(?<!\bwelcome\s)(?<!\bcome\s)(?<!\bcame\s)(?<!\bcoming\s)\bback\s+(?=in(?:\s?to)?\s+(?:(?:the|our|an?)\s+)?"
     r"(?:camera\b|" + _PRIVATELY + "))", ""),
    (r"\breturn(?=(?:ing)?\s+(?:in)?to\s+(?:in[- ]camera\b|" + _PRIVATELY + "))", "go"))]
# What speech-to-text makes of words it doesn't know.
_MISHEARD = [(re.compile(pattern, re.I), new) for pattern, new in (
    (r"\bclose\s+session\b(?=\W*$|\s+(?:now|over|um|uh)\b)", "closed session"),
    (r"\b(?:in\s+camber|in\s+come\s+raw|ink\s+camera|income\s+era|in\s+camel|in\s+come\s+around)\b", "in camera"),
    (r"\b(we're|we\s+are|go|going|move|moved)\s(?:and|an)\s+camera\b", r"\1 in camera"),
    (r"\b((?:go|going|move|moved|moving|we're|we\s+are|the|okay|now|out\s+of)\W+)in\s+cameras\b(?!\s+(?:for|at|on|in|and)\b)",
     r"\1in camera"),
    (r"\b(exec(?:utive)?|private|closed)\s+(?:cession|sesh(?:\s+in\b)?)", r"\1 session"),
    (r"\bclothes\s+(?:session|cession)\b", "closed session"),
    (r"\bclosed?\s+section\b(?=\W*$|\s+(?:now|is|at|for|over)\b)", "closed session"),
    (r"\bprivet\s+session\b", "private session"),
    (r"\bin\s+caramel(?:\s+section)?\b", "in camera"),
    (r"\bcommittee\s+of\s+the\s+hole\b", "committee of the whole"),
    (r"\b(in|into|of|to)\sclosed?\s+station\b", r"\1 closed session"))]
# The only words that may stay in open session in the same sentence as going in or coming out.
_PLAIN = set(
    "okay ok so and all right alright great good thanks thank you we we're we've are is it it's its the time now at can "
    "could may i i'd i'll have a an motion to that that's this come coming go going let's let us board meeting move moved "
    "moving second seconded seconder mover carried p.m a.m pm am everyone everybody officially back please then call do "
    "shall should ready need like would be get for session item part portion our in with as of until o'clock oh quarter "
    "half past yes no more nothing else anything if there there's any further opposed favour favor discussion believe "
    "think after vote".split())
_NUMBER_WORD = re.compile(
    r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|nine)teen|"
    r"(?:twen|thir|for|fif)ty(?:-(?:one|two|three|four|five|six|seven|eight|nine))?)$")
_A_NAME = re.compile(r"^\W*[A-ZÀ-Þ][\w'-]+\W*$")
_NONE = re.compile(r"^\W*(?:i see )?(?:none|\w+)\W*$", re.I)
_SENTENCES = re.compile(r"(?<=[.!?])(?<!\bMr\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bMrs\.)\s+")
_TIME = re.compile(r"\b\d{1,2}[:.]\d{2}\s*(?:a\.?\s?m\.?|p\.?\s?m\.?)?(?=\W|$)", re.I)


def _with_apostrophes(text: str) -> str:
    text = text.replace("\u2019", "'")
    for pattern, new in _NO_APOSTROPHE + _MISHEARD:
        text = pattern.sub(new, text)
    return text


def _is_plain(text: str) -> bool:
    """Has a text nothing but plain words and the time? "It's forty thousand" isn't a time."""
    if _AMOUNT.search(text):
        return False
    for word in re.findall(r"[^\W_][\w'.:-]*", text.lower()):
        bare = re.sub(r"[.:-]+$", "", word)
        if bare not in _PLAIN and not (_TELLS_TIME.search(text) and (
                re.match(r"\d{1,2}(?::\d{2})?(?:[ap]\.?m)?$", bare) or _NUMBER_WORD.match(bare))):
            return False
    return True


@dataclass
class _Enter:
    clear: bool  # False: a plan, the past, or words that can mean something else
    start: int
    end: int
    is_move: bool = True
    heading: bool = False
    sends_out: bool = False  # people were asked to leave, or had left
    sent_out: frozenset[str] | None = None  # who was named while people were asked to go


@dataclass
class _Leave:
    # "people": those who were sent out are back, which counts only after they were sent out
    kind: str  # "said" (we're back), "planned" (let's go back), "asked" (a motion) or "open" (we're in open session)
    firm: bool  # the board's own return: "she came back from the closed session" isn't
    again: bool
    meeting: bool
    start: int
    end: int
    weak: bool = False  # words that also come up in private talk: "I'm calling the meeting back to order"
    ended: bool = False  # with weak: the words themselves say that the private part is over


@dataclass
class _Line:
    said: str
    label: str = ""
    enter: _Enter | None = None
    leave: _Leave | None = None
    is_refused: bool = False  # going in camera was only asked about, or voted down
    is_vote: bool = False  # part of the motion to go in camera, so it stays in open session

    @property
    def starts(self) -> bool:
        return self.enter is not None and self.enter.clear


def _read_signs(sentence: str) -> tuple[_Enter | None, _Leave | None]:
    """What a sentence says about going in camera or coming back, and where in it."""
    enter: _Enter | None = None

    def around(match):
        before = sentence[max(0, match.start() - 80):match.start()]
        after = sentence[match.end():match.end() + 60]
        # Its own clause: "This can't wait until the next meeting, so | let's go in camera |, please"
        opening = re.split(r"[,;]|\b(?:so|but)\b", before, flags=re.I)[-1]
        return before, before + match.group(0) + after, opening + match.group(0) + re.split(r"[,;]", after)[0], after

    def goes_in(match, is_clear, is_move=True):
        nonlocal enter
        before, near, clause, after = around(match)
        if re.search(r"\bbe moved to\b", before[-4:] + match.group(0), re.I):
            return  # "that the legal update be moved to the in-camera section"
        now = bool(_NOW.search(_RULE_LETS_US.sub(" ", clause)))
        if _REFUSED.search(clause) or (_NOT_NEEDED.search(clause) and not re.search(r"\blet's\b", clause, re.I)):
            return
        if _NEXT_TIME_AFTER.search(after) or (not now and (_ONLY_A_RULE.search(near) or _ANOTHER_DAY.search(near))):
            return
        is_plan = not re.search(r"\bnow\b", clause, re.I) and (
            _ORDER.search(sentence) or _PLANNED.search(near) or _IF_NEEDED.search(clause))
        clear = bool(is_clear(clause, now) and not is_plan and (now or not _LATER.search(near)))
        noun = re.match(rf"\s+{_PART}\b", sentence[match.end():], re.I)
        if enter is None or (clear and not enter.clear):
            enter = _Enter(clear, match.start(), match.end() + (noun.end() if noun else 0), is_move)

    for match in _GOES_IN.finditer(sentence):
        if re.search(r"closed\s+to", match.group(0), re.I) and not _NOW.search(around(match)[2]):
            continue  # "The pool is closed to the public."
        words = match.group(0).lower()
        goes_in(match, lambda clause, now, words=words: now or _SUBJECT.search(clause)
                or clause.strip().lower().startswith(words))
    for match in _TAKES_IN.finditer(sentence):
        goes_in(match, lambda clause, now: now or (_WISH.search(clause) and not re.search(r"\bto add\b", clause, re.I)))
    for match in _IS_IN.finditer(sentence):
        goes_in(match, lambda clause, now: True, is_move=False)
    for match in _WENT_IN.finditer(sentence):
        goes_in(match, lambda clause, now: False)
    if enter is None:
        match = _SENDS_OUT.search(sentence)
        if match and not any(sign.search(sentence) for sign in (_REFUSED, _ANOTHER_DAY, _LAST_TIME, _NOT_ASKED_NOW)):
            enter = _Enter(False, match.start(), match.end(), is_move=False, sends_out=True)
    if enter is None and _HEADING.search(sentence):
        enter = _Enter(True, 0, len(sentence), is_move=False, heading=True)
    if enter is None:
        for match in re.finditer(_CORE, sentence, re.I):
            if _ONLY_THAT.search(around(match)[2]) and not _ORDER.search(sentence):
                enter = _Enter(True, match.start(), match.end(), is_move=False)

    leave: _Leave | None = None
    for signs in (_RETURNS, _RETURNS_TO_MEETING, _IN_THE_OPEN, _WEAK_RETURNS):
        for match in signs.finditer(sentence):
            before, _, clause, _ = around(match)
            words = match.group(0)
            just_before = " ".join(re.split(r"[;,]", _NOTHING_ELSE.sub(" ", before))[-1].split()[-6:])
            if leave is not None or _NOT_LEAVING.search(just_before):
                continue
            if _LAST_TIME.search(before[-60:]) and not re.search(r"\b(?:we're|we are|now)\b", clause, re.I):
                continue
            kind = ("open" if signs is _IN_THE_OPEN
                    else "asked" if _ASKS_TO_LEAVE.search(clause[:clause.index(words) + len(words)])
                    or re.search(r"\?\W*$", sentence)
                    else "planned" if _PLANS_TO_LEAVE.search(clause) else "said")
            own = " ".join(just_before.split(" ")[-4:]) + " " + words
            someone_else = re.search(r"\b(?:he|she|they|he'd|she'd|his|her|him|them)\b", own, re.I)
            firm = signs is not _WEAK_RETURNS and not someone_else and (
                signs is not _RETURNS or bool(_BOARD_SAYS.search(own)) or _is_plain(before))
            leave = _Leave(kind, firm, bool(re.search(r"\bagain\b", sentence, re.I)), signs is _RETURNS_TO_MEETING,
                           match.start(), match.end(), signs is _WEAK_RETURNS,
                           not re.search(r"\b(?:and then|once|after|before|when|until)\b", sentence[:match.start()], re.I) and bool(
                               _SAYS_ENDED.search(re.sub(r"[.,;!].*$", "", sentence[match.start():match.end() + 8]))))
    # "Move out of camera and back to the open session" isn't going in.
    if leave is None and enter is None and not re.search(r"\b(?:if|when|until|before|unless|not|won't|never)\b", sentence, re.I):
        back = _PEOPLE_BACK.search(sentence)
        if back:
            leave = _Leave("people", False, False, False, back.start(), back.end())
    if leave and enter and (leave.start <= enter.start < leave.end or not enter.clear):
        enter = None
    return enter, leave


class Sentences(str):
    """A transcript with one sentence per line, which remembers what each line says about going in and coming back."""
    lines: list[_Line]
    marks: list[tuple[str, int]]  # typed marks: "starts", "ends" or "?", and the line that follows


def by_sentence(transcript: str) -> Sentences:
    """The transcript with one sentence per line, each with its speaker.

    "Ana: We're in camera now. The complaint about..." holds open and private words in one turn, so the
    sessions are looked for in this version. A sentence with both is parted too: only plain words such as
    "Okay, it's 7:32 and" may stay with the open part."""
    originals: list[str] = []
    typed: dict[int, list[str]] = {}  # by the number of the line that follows
    for line in tidy_marks(transcript).split("\n"):
        if line.strip() == LOST:
            typed.setdefault(len(originals), []).append(LOST)
            continue
        label = line[:len(line) - len(_said(line))] if line.endswith(_said(line)) else ""
        if has_unread(line):
            typed.setdefault(len(originals), []).append(UNREAD if has_unread(line, (UNREAD,)) else MAYBE)
        if is_plan(line):
            continue
        # The words after a mark in the middle of a turn are still that person's.
        for i, piece in enumerate(MARKS.split(line)):
            if i % 2:
                typed.setdefault(len(originals), []).append(piece)
            elif piece.strip() and _said(piece).strip() and piece.strip() != label.strip():
                originals.append(label + piece.strip() if i and label else piece)
    marks: list[tuple[str, int]] = []
    parted = [(line[:len(line) - len(said)] if said != line and line.endswith(said) else "", said)
              for line in originals for said in [_said(line)]]
    first_speaker = next((i for i, (label, _) in enumerate(parted) if label), -1)
    lines: list[_Line] = []
    for number, (label, said) in enumerate(parted):
        marks.extend((kind, len(lines)) for kind in typed.get(number, []))
        if not said.strip():
            continue  # the distances in find_sessions are in lines that say something
        # In an agenda at the top of the transcript, "3. In camera" isn't where it happens.
        beside = [parted[i] for i in (number - 1, number + 1) if 0 <= i < len(parted)]
        is_listed = not label and (number < first_speaker or any(not a and _LISTED.search(b) for a, b in beside))
        for sentence in _SENTENCES.split(_with_apostrophes(said)):
            rest = sentence.strip()
            for turn in range(101):
                if not rest:
                    break
                enter, leave = _read_signs(rest)
                if is_listed and enter and enter.heading:
                    enter = None
                goes_in = enter is not None and enter.clear and (leave is None or enter.start < leave.start)
                # Nobody goes in and out 100 times in one sentence: what is left stays where the last piece was.
                if turn == 100:
                    lines.append(_Line(rest, label))
                elif goes_in and not _is_plain(rest[enter.end:]):
                    # What comes before going in is open, and what comes before coming out isn't.
                    lines.append(_Line(rest[:enter.end].strip(), label, enter))
                    rest = rest[enter.end:].strip()
                    continue
                elif not goes_in and leave and not _is_plain(rest[:leave.start]):
                    lines.append(_Line(rest[:leave.start].strip(), label))
                    lines.append(_Line(rest[leave.start:].strip(), label, None, leave))
                else:
                    lines.append(_Line(rest, label, enter, None if goes_in else leave))
                break
    out = Sentences("\n".join(line.label + line.said for line in lines))
    marks.extend((kind, len(lines)) for kind in typed.get(len(originals), []))
    out.lines = lines
    out.marks = marks
    return out


def _time_beside(lines: list[_Line]) -> str:
    """The time said just before or after a mark, but not the time of something else: "The gala starts at 6:30"."""
    return _time_in([x for x in lines if any(sign.search(x.said) for sign in (_STATES_TIME, _ONLY_TIME, _BARE_TIME))
                     or (_NAMES_IT.search(x.said) and not _ANOTHER_DAY.search(x.said))])


_WELCOME_BACK = re.compile(r"\b(?:welcome back|thanks? (?:you )?for waiting)\b", re.I)
_WELCOMES = re.compile(r"\b(?:welcome|come (?:on )?(?:back )?in|let\b.{0,30}\b(?:back )?in|bring\b.{0,30}\bback|"
                       r"thanks? (?:you )?for waiting|joined us|rejoin\w*)\b", re.I)


def _is_return(line: _Line) -> bool:
    return line.leave is not None and line.leave.firm and line.leave.kind == "said"


def _with_marks(found: Detection, lines: list[_Line], marks: list[tuple[str, int]]) -> Detection:
    """The marks say where a private part starts and ends. They can make more private than what was said shows, never
    less: the one exception is where the board never says it's back, and a mark shows it."""
    if not marks:
        return found
    marked: list[Session] = []
    is_open = unclear = False
    for kind, place in marks:
        spoken = next((s for s in found.sessions if s.start < place <= s.end + 5), None)
        if kind == "starts" and not is_open:
            marked.append(Session(start=place, end=len(lines), start_time=_time_beside(lines[max(0, place - 4):place]),
                                  clear=False, no_return=True))
            is_open = True
        elif kind == "ends" and is_open:
            last = marked[-1]
            last.end, last.clear, last.no_return, is_open = place, True, False, False
            last.end_time = _time_beside(lines[place:place + 3])
        elif kind == "ends" and spoken:
            # It was said when the private part started, and a mark shows where it stops.
            is_more = not spoken.no_return and any(not _is_plain(x.said) for x in lines[spoken.end + 1:place])
            unclear = unclear or is_more  # Private words went on after "we're back", or the mark is late: they stay private.
            if spoken.no_return or is_more:
                spoken.end, spoken.clear, spoken.no_return = place, True, False
                spoken.end_time = _time_beside(lines[place:place + 3])
            elif spoken.end > place + 4:
                unclear = True
        elif kind == MAYBE:
            unclear = unclear or not any(s.start - 15 <= place <= s.end + 5 for s in marked + found.sessions)
        elif kind != "?" or not any(s.start - 15 <= place <= s.end for s in marked + found.sessions):
            unclear = True  # an end without a start could have started anywhere; two starts in a row are one part
    unclear = unclear or any(s.start >= s.end for s in marked)
    for part in marked:
        # The end mark is a little early: the board is said to be back a few lines later.
        back = 0 if part.no_return else next((i for i, x in enumerate(lines[part.end:part.end + 6]) if _is_return(x) or (
            x.leave and x.leave.kind == "people") or _WELCOME_BACK.search(x.said)), 0)
        between = lines[part.end:part.end + back]
        if not any(x.enter for x in between) and any(not _is_plain(x.said) and not _WELCOMES.search(x.said) for x in between):
            part.end += back
            unclear = True
        # Before the start mark, people were sent out some time ago, or the board came back from a part nobody marked.
        earlier = [i for i in range(max(0, part.start - 15), min(part.start, len(lines)))
                   if not any(s.start <= i <= s.end + 5 for s in found.sessions + marked)]
        unclear = unclear or any(_is_return(lines[i]) or (
            i < part.start - 4 and lines[i].enter is not None and lines[i].enter.sends_out) for i in earlier)
    # Somebody said the board was back well before the end mark, or nobody typed one: it all stays private, with a note.
    unclear = unclear or any(x.leave and x.leave.firm and x.leave.kind == "said"
                             for s in marked for x in lines[s.start:s.end if s.no_return else max(s.start, s.end - 4)])

    parts = [s for s in marked if s.start < s.end]

    def add(session: Session) -> None:
        nonlocal unclear
        touching = [s for s in parts if session.start < s.end and session.end > s.start]
        if not touching:
            parts.append(session)
            return
        first, last = touching[0], touching[-1]
        first.open_lines += [i for i in session.open_lines if not any(s.start <= i < s.end for s in touching)]
        if session.start < first.start:
            unclear = unclear or session.start < first.start - 4
            first.start, first.start_time = session.start, session.start_time or first.start_time
        if session.no_return:
            return  # The marks show where it ends
        if session.end > last.end:
            unclear = unclear or session.end > last.end + 4
            last.end, last.end_time = session.end, session.end_time or last.end_time
        if len(touching) > 1:
            # One part by what was said, and two by the marks: what's between them stays private.
            first.end, first.end_time, first.clear, first.no_return = last.end, last.end_time, last.clear, last.no_return
            for each in touching[1:]:
                parts.remove(each)
            unclear = True

    for session in found.sessions:
        add(session)
    parts.sort(key=lambda s: s.start)
    # Good marks in one place say nothing about another private part that nobody marked.
    places = [i for i in range(len(lines)) if not any(s.start - 15 <= i < s.end for s in parts)]
    rest = Sentences("")
    # Just after a part, coming back is about that part. Going in again isn't.
    rest.lines = [replace(lines[i], leave=None) if any(s.end <= i < s.end + 5 for s in parts) else replace(lines[i])
                  for i in places]
    rest.marks = []
    missed = find_sessions(rest) if places else Detection([])
    for session in missed.sessions:
        session.open_lines = [places[i] for i in session.open_lines if i < len(places)]
        session.start = places[session.start] if session.start < len(places) else len(lines)
        session.end = places[session.end] if not session.no_return and session.end < len(places) else len(lines)
        add(session)
    parts.sort(key=lambda s: s.start)
    return Detection(sessions=parts, unclear=unclear or missed.unclear)


def _read_lines(transcript: str) -> list[_Line]:
    if isinstance(transcript, Sentences):
        return [replace(line) for line in transcript.lines]
    lines = []
    for text in transcript.split("\n"):
        said = _with_apostrophes(_said(text))
        enter, leave, at = None, None, 0
        for sentence in _SENTENCES.split(said):
            at = said.index(sentence, at)
            goes_in, comes_out = _read_signs(sentence)
            if goes_in and (enter is None or (goes_in.clear and not enter.clear)):
                enter = replace(goes_in, start=goes_in.start + at, end=goes_in.end + at)
            if comes_out and (leave is None or leave.kind != "said"):
                leave = replace(comes_out, start=comes_out.start + at, end=comes_out.end + at)
        lines.append(_Line(said, "", enter, leave))
    return lines


def is_in_camera_title(title: str) -> bool:
    return bool(_AGENDA_TITLE.search(title or ""))


def _said(line: str) -> str:
    """The spoken words of a 'Name: text' line.

    Only a real speaker label is removed: in "We're going in camera now: it's 8:15." the words
    before the colon are spoken too (transcripts without names, see transcripts.label_kind)."""
    match = re.match(r"^\s*([^:\n]{1,80}?):\s+(.*)$", line)
    return match.group(2) if match and transcripts.looks_like_label(match.group(1)) else line


def _open_talk(line: _Line) -> bool:
    return any(sign.search(line.said) for sign in (_THANKS_ONLY, _ONLY_TIME, _BARE_TIME, _VOTING))


def _is_open_talk(said: str, before: str) -> bool:
    """Is every sentence about the vote, the time or "thank you"? A name counts only as the answer to "a seconder?"."""
    for part in _SENTENCES.split(said):
        if not (_open_talk(_Line(part)) or _REGULAR_ENDS.search(part)
                or (_ASKS_WHO.search(before) and _FULL_NAME.search(part))):
            return False
        before = part
    return True


def _time_in(lines: list[_Line]) -> str:
    """A clock time said in these lines: "7:20", or in words after "it's"."""
    from .checks import _spoken_time  # avoid an import cycle at module load
    for line in lines:
        match = _TIME.search(line.said)
        if match:
            return match.group(0).strip()
        cue = _TIME_WORD.search(line.said)
        spoken = _spoken_time(re.split(r"[.,]", line.said[cue.end():])[0]) if cue else ""
        if spoken:
            return spoken
    return ""


def _is_named(line: _Line, following: _Line | None) -> bool:
    """Does a line name an in-camera part of this meeting, with nothing to show that it means something else?"""
    return bool(_NAMED.search(line.said)) and not any(
        sign.search(line.said) for sign in (_NOT_THIS_ONE, _ANOTHER_DAY, _ONLY_A_RULE, _LAST_TIME, _IF_NEEDED)
    ) and not ("?" in line.said and following is not None and _REFUSES.search(following.said))


# Boards also go private without a name for it: "Heather, could you leave us and take the laptop?" "She's gone."
# One of these proves nothing, so it takes two kinds of them close together.
_SIGNS_OF_PRIVACY = (
    # Someone is asked to go.
    re.compile(r"\b(?:step|pop) (?:out(?:side)?|away) for\b|\bleave us\b|\bgive us the room\b|\bclear the room\b|\bin"
        r" the waiting room\b|\boff you pop\b|\btake a walk\b|\b(?:mind|please|would you|could you|ask \S+ to)"
        r" (?:wait(?:ing)?|go(?:ing)?|head(?:ing)?|step(?:ping)?) (?:in|to|into|out|outside)\b|\b(?:isn't|not)"
        r" on the board mind\b|\bcould we lose the\b|\bwithout (?:management|staff|the \w+) (?:in the room|her"
        r"e|present)\b|\bno (?:observers|guests|visitors|staff|public) for this\b|\bjust the (?:elected |votin"
        r"g )?(?:members|directors|trustees|board|governors),? please\b|\b(?:directors|trustees|members|board)"
        r" only from here\b|\bask(?:ing)? you to step out\b|\bbreakout room\b|\b(?:like|need|ask|can|could|hav"
        r"e)\b[^.?!]{0,40}\b(?:to )?(?:leave the (?:zoom|call|meeting|room)|hop off|sign off|sit out the next)"
        r"\b|\byou can (?:leave the (?:meeting|call|room)|hang up)\b|\bif you could sign off\b|\bgo grab a cof"
        r"fee\b|\b(?:excuse|drop) the (?:staff|guests|visitors)\b|\bgoing to let you go\b|\bmake myself scarce"
        r"\b|\bgiv(?:e|ing) (?:us|the \w+) (?:the hall|(?:a few|ten|five|twenty) minutes alone)\b|\bsend(?:ing"
        r")? you and the \w+\b|\bthe gallery will please clear\b", re.I),
    # They've gone.
    re.compile(r"\b(?:they've|they have|he's|he has|she's|she has|everyone's|everyone else has) (?:all |now )?(?:gone"
        r"(?! (?:to|out the|for|and)\b)|left the (?:room|call|meeting))|\b(?:they're|he's|she's) (?:both |all "
        r")?(?:off the (?:line|call)|out of the room)\b|\b(?:have|has) dropped off\b|\bdoor's (?:shut|closed)"
        r"\b|\bclose the door behind you\b|\bwalk (?:her|him|them) out\b|\b(?:just|only) the (?:two|three|four"
        r"|five|six|seven|eight|nine|ten|board|directors|trustees)(?: of us| showing)? ?(?:now|showing|here|le"
        r"ft)?(?=[.?!]|\s*$)|\b(?:just|only|so it's) us\b|\beveryone left is (?:a|on)\b|\b(?:they're|they've|a"
        r"ll|she's|he's) (?:all )?gone\b(?! (?:to|out the|for|and)\b)|\btiles are gone\b|\b(?:guests|visitors|"
        r"staff) are dropped\b|\bhe's off\b|\bthat's everybody\b|\bi see (?:five|six|seven|eight|nine|ten) of "
        r"us\b|\bleft as well\b|\block the meeting\b|\bonly us now\b|\bjust us now\b|\ball right, it's quiet\b"
        r"|\bemptied the \w+|\bwe'll (?:text|call|fetch|get|come and get|come get) you\b", re.I),
    # Nothing is recorded.
    re.compile(r"\b(?:paus|stop|cut|kill|turn|switch|hit stop)\w*\b[^.?!]{0,25}\b(?:record\w*|note-?taker|feed|stream"
        r"|livestream|zoom|transcription|mic|tape)\b(?! (?:from|of|last)\b)|\b(?:record(?:ing|er)|feed|stream|"
        r"livestream|zoom|note-?taker)(?:'s| is) (?:now )?(?:off|paused|stopped)\b|\bpens down\b|\bno notes (?"
        r":for|on|of) this\b|\bwithout a record of\b|\btake the (?:laptop|minute book|notes|recorder)\b|\bis t"
        r"he (?:public )?feed still\b", re.I),
    # Or it's said to be private.
    re.compile(r"\b(?:directors'?|board's|trustees'?|our) ears\b|\b(?:talk|chat|speak) among ourselves\b|\bso (?:the "
        r"(?:directors|board|trustees)|we) can (?:chat|talk)\b|\bwhile we chat\b|\bsomething the (?:directors|"
        r"board|trustees) needs? to\b|\bneed to tell the board something\b|\babout (?:your|his|her) (?:contrac"
        r"t|review|pay|job)\b|\bonly for (?:the )?board\b|\bpart that's only for\b|\bconcerns one of\b|\babout"
        r" one of them\b|\bwhile we're being taped\b|\b(?:has to |must |should )?stays? (?:with|between|among)"
        r" (?:the \w+ of )?us\b|\bnothing said (?:now |here )?leaves\b|\b(?:a|the) delicate (?:one|matter|item"
        r")\b|\b(?:didn't|don't|did not|do not) want this (?:one )?on tape\b|\bconcerns (?:your|his|her|their)"
        r" (?:pay|salary|job|performance)\b|\bnext one's about your\b|\btalk about (?:compensation|salaries|\w"
        r"+'s (?:pay|salary|performance))\b", re.I),
)
_PRIVACY_WINDOW = 7
# The end of such a part: the recording is on again, or the people who were sent out are back.
_RECORDING_AGAIN = re.compile(r"\b(?:record\w*|note-?taker|feed|stream|livestream|zoom)(?:'s| is|'s| are)? (?:now )?(?:on|up|back|runnin"
    r"g|live|rolling)\b|\b(?:hit|started?|restart\w*|resum\w*) (?:the )?record\w*\b|\bwe're rolling\b|\bpick y"
    r"our pen up\b|\bstart typing again\b", re.I)
_ALL_BACK = re.compile(r"\bwelcome back\b|\beveryone's (?:here|back) again\b|\b(?:is|are|'s) filling up again\b|\bhas returned\b|"
    r"\bhere's the staff\b", re.I)
_COMES_BACK = re.compile(r"\b(?:re-?joined|dialled back|dialed back|back (?:in|with us|on)|(?:is|are|'s) back|come (?:on )?in|down "
    r"you come|here's|letting|let)\b|\bgot my text\b", re.I)
_NAMES = re.compile(r"\b[A-ZÀ-Þ][\w'-]{2,}")


class _Finder:
    """Finds the in-camera sessions in the lines of a transcript. When nobody says that the board is back in open
    session, the session runs to the end."""

    def __init__(self, lines: list[_Line]):
        self.lines = lines
        self.sessions: list[Session] = []
        self.unclear = False  # where a session starts or ends is uncertain
        self.no_start = False  # the board came back, but nobody clearly said it went in

    def _objects(self, at: int) -> bool:
        if at >= len(self.lines):
            return False
        line = self.lines[at]
        return bool(_OBJECTS.search(line.said)) and not _REPORTS_OUT.search(line.said) and line.leave is None

    def _is_agreed(self, at: int) -> bool:
        """Was a motion or a suggestion to come out followed through? Until it is, any other talk is still private."""
        lines, voted = self.lines, False
        if _CARRIED.search(lines[at].said[lines[at].leave.end:]):
            return True
        for i in range(at + 1, min(len(lines), at + 13)):
            said, leave = lines[i].said, lines[i].leave
            if leave and leave.kind != "asked":
                return leave.firm
            if _VOTED_AND_ON.search(said):
                return not _OBJECTS.search(_VOTED_AND_ON.sub("", said, count=1)) and not self._objects(i + 1)
            if (_CARRIED.search(said) and len(said.split(" ")) <= 6) or _AGREES.search(said):
                return not self._objects(i + 1)
            if _EVERYBODY.search(said) or (voted and _THANKS_ONLY.search(said)):
                return True
            voted = voted or bool(_IN_FAVOUR.search(said))
            if _A_NAME.search(said) and leave is None:
                continue  # who moved or seconded: "Cy."
            if not _open_talk(lines[i]) and not _SECONDS_AND_LEAVES.search(said) and not _is_plain(said):
                return False
        return False

    def _settle_moved(self) -> None:
        """Somebody moves it and it's seconded or carried: they did go in camera, however it was worded."""
        lines = self.lines
        for i, line in enumerate(lines):
            if line.enter is None or line.enter.clear:
                continue
            following = [x.said for x in lines[i + 1:i + 8]]

            def is_voting(said):
                return _is_plain(said) or any(x.search(said) for x in (_VOTING, _THANKS_ONLY, _MOVED, _SECONDED))
            if _MOVES.search(line.said) and not _AT_ANOTHER_TIME.search(line.said):
                moved = 0
            else:
                moved = next((k + 1 for k, said in enumerate(following[:3]) if _MOVED.search(said)), None)
                if moved is None or not all(is_voting(said) for said in following[:moved]):
                    continue
            if any(_SECONDED.search(said) or _CARRIED.search(said) for said in following[moved:moved + 4]):
                line.enter = replace(line.enter, clear=True, is_move=True)

    def _settle_sent_out(self) -> None:
        """Sending people out counts when the transcript then says that the room is clear."""
        lines = self.lines
        for i, line in enumerate(lines):
            if line.enter is None or not line.enter.sends_out or line.enter.clear:
                continue
            if any(_ONE_ITEM.search(x.said) for x in lines[max(0, i - 6):i + 5]):
                line.enter = None
                continue
            clear = next((k for k in range(i, min(len(lines), i + 8))
                          if (k > i and lines[k].starts) or _ROOM_IS_CLEAR.search(lines[k].said)), None)
            if clear is not None and not lines[clear].starts:
                lines[clear].enter = _Enter(True, 0, len(lines[clear].said), is_move=False, sends_out=True,
                                            sent_out=self._names_near(i, clear))

    def _names_near(self, first: int, last: int) -> frozenset[str]:
        """Whoever was named while people were asked to go is one of those who come back."""
        names = set()
        for line in self.lines[max(0, first - 3):last + 1]:
            for match in _NAMES.finditer(line.said):
                # The first word has a capital anyway, unless it's someone spoken to: "Heather, could you..."
                if line.said[:match.start()].strip("\"'([ ") or line.said[match.end():match.end() + 1] == ",":
                    names.add(match[0])
        return frozenset(names)

    def _settle_privacy(self) -> None:
        """Two signs of privacy, with nothing that names it. Where it starts and ends is always worth a second look."""
        lines = self.lines
        starts = [i for i, line in enumerate(lines) if line.starts]
        found, last = [], -1
        for i, line in enumerate(lines):
            if i <= last:
                continue
            kinds: set[int] = set()
            for at in range(i, min(len(lines), i + _PRIVACY_WINDOW)):
                kinds |= {kind for kind, sign in enumerate(_SIGNS_OF_PRIVACY) if sign.search(lines[at].said)}
                if not kinds:
                    break
                # Someone going, with nothing about leaving or recording before it, can be anybody's errand.
                if len(kinds) < 2 or not kinds & {0, 2}:
                    continue
                if not any(_ONE_ITEM.search(x.said) for x in lines[max(0, i - 6):at + 3]):
                    found.append((i, at))
                    last = at + 3
                break
            if line.starts:
                last = max(last, i)
        for first, at in found:
            if any(first - 12 <= i < at + 12 for i in starts):
                continue
            lines[at].enter = _Enter(True, 0, len(lines[at].said), is_move=False, sends_out=True,
                                     sent_out=self._names_near(first, at))

    def _whole_at(self, at: int) -> str:
        """"Sam and Leila | have rejoined us": the start of the sentence can be a piece of its own."""
        said, before = self.lines[at].said, self.lines[at - 1] if at else None
        if before and before.label == self.lines[at].label and not re.search(r"[.!?]\W*$", before.said):
            return before.said + " " + said
        return said

    def _are_back(self, start: int, at: int, asked: frozenset[str] = frozenset()) -> bool:
        """"So let Volkov come back to us" is private talk. Someone who was out speaks again, or it's about the public or
        staff."""
        lines, label = self.lines, self.lines[at].label
        inside = {line.label for line in lines[start:at]}
        said = self._whole_at(at)
        # "Devika, Juniper, could you give us the room?" "I'll be by the kettle." Then: "Devika's back with us."
        if any(re.search(rf"\b{re.escape(name)}(?:'s| is| has)? (?:now )?(?:back (?:with us|in the room)|(?:re)?joined)", said)
               for name in asked):
            return True
        back = [line.label for line in lines[at:at + 5] if line.label and line.label not in inside]
        names = [re.sub(r"[^\w'-]", "", re.split(r"[\s:]", each)[0]) for each in back]
        following = lines[at + 1].label if at + 1 < len(lines) else ""
        return bool(
            _IS_OTHERS.search(said) or any(re.search(rf"\b{re.escape(name)}(?:'?s)?\b", said, re.I) for name in names if name)
            or (label in back and re.search(r"\b(?:I'm|we're) (?:all )?back\b", said, re.I))
            or (following in back and re.search(r"\b(?:them|everyone|everybody|the others)\b", said, re.I)))

    def _find_end(self, start: int, sent_out: bool = False, named: frozenset[str] | None = None,
                  asked: frozenset[str] = frozenset()) -> int | None:
        """The line where the board is back in open session."""
        lines = self.lines
        for i in range(start, len(lines)):
            if named is not None and i > start:
                said = self._whole_at(i)
                if (_RECORDING_AGAIN.search(said) or _ALL_BACK.search(said) or (
                        _COMES_BACK.search(said) and (_IS_OTHERS.search(said) or any(name in said for name in named)))):
                    self.unclear = True
                    return i
            leave = lines[i].leave
            if leave is None or (leave.kind == "asked" and not self._is_agreed(i)):
                continue
            if leave.kind == "people":
                if not (sent_out and self._are_back(start, i, asked)):
                    continue
                # The transcript only shows people coming back in, so somebody should check where the private part ended.
                self.unclear = True
            if leave.kind == "planned" and self._objects(i + 1):
                continue
            if leave.firm:
                return i
            if leave.weak:
                self.unclear = True
                plain = next((k for k in range(i + 1, len(lines)) if lines[k].starts or (
                    lines[k].leave and lines[k].leave.firm and lines[k].leave.kind != "asked")), None)
                if plain is not None and lines[plain].starts:
                    plain = None
                if plain is not None:
                    return plain
                following = " ".join([lines[i].said[leave.end:]] + [line.said for line in lines[i + 1:i + 3]])
                if leave.ended or _MOVES_ON.search(following):
                    return i
                continue
            # Someone else's return, perhaps. When the board's own comes later, that's the one.
            again = next((k for k in range(i + 1, len(lines)) if lines[k].starts or (
                lines[k].leave and lines[k].leave.firm and lines[k].leave.kind != "asked")), None)
            if again is None or lines[again].starts:
                return i
            self.unclear = True
            return again
        return None

    def _add(self, enter: int, start: int) -> int:
        lines = self.lines
        sent_out = any(line.enter and (line.enter.sends_out or re.search(r"\b(?:only|just|without|excluded?)\b", line.said, re.I))
                       for line in lines[max(0, enter - 8):start + 6])
        named = lines[enter].enter.sent_out if lines[enter].enter else None
        if named is not None:
            self.unclear = True
        sends_out = lines[enter].enter and lines[enter].enter.sends_out
        found = self._find_end(start, sent_out, named, self._names_near(enter + 3, enter) if sends_out else frozenset())
        end = len(lines) if found is None else found
        # A second start inside it: a return was probably missed, or this one was only a plan.
        if any(line.starts and not line.is_vote and not (found is not None and _REMINDS.search(line.said)) and (
                i >= 10 or line.enter.is_move)
               for i, line in enumerate(lines[start:end])):
            self.unclear = True
        # Only a plain statement of the time: "he left at 3:40" is private, and isn't when the board went in.
        start_time = (_time_in(lines[enter:max(start, enter + 1)]) or _time_in([x for x in lines[start:end] if x.is_vote])
                      or _time_in([x for x in lines[max(0, enter - 2):enter] + lines[start:start + 4]
                                   if _ONLY_TIME.search(x.said) or _BARE_TIME.search(x.said)]))

        def stated(some):
            return _time_in([x for x in some if _STATES_TIME.search(x.said)])
        end_time = stated(lines[-6:]) if found is None else (
            _time_in(lines[end:end + 1])
            # "Dee's back with us, it's nineteen minutes after eight, and Bob, | notes are on again."
            or (_time_in(lines[end - 1:end]) if start < end and lines[end - 1].label == lines[end].label
                and lines[end - 1].said.rstrip().endswith(",")
                and _STATES_TIME.search(lines[end - 1].said) else "")
            or _time_in([x for x in lines[end + 1:end + 10] if x.leave or (_STATES_TIME.search(x.said)
                                                                             and not _ADJOURNS.search(x.said))]))
        # "We'll adjourn to in camera", or the regular meeting adjourned just before: not coming back is expected.
        ends_meeting = found is None and any(_ADJOURN.search(x.said) for x in lines[max(0, enter - 12):enter + 1])
        self.sessions.append(Session(
            start=start, end=end, start_time=start_time, end_time=end_time, ends_meeting=ends_meeting,
            no_return=found is None and not ends_meeting,
            open_lines=[i for i in range(start, end) if lines[i].is_vote]))
        return end

    def _dropped_at(self, at: int) -> int | None:
        """Was going in camera only asked about, or voted down? Gives the line to go on from."""
        lines = self.lines
        # "…go in camera | for the fence item."
        tail = 1 if at + 1 < len(lines) and _ITS_SUBJECT.search(lines[at + 1].said) else 0
        if (re.search(r"\?\W*$", lines[at + tail].said) and not re.search(r"\bmotion\b", lines[at].said, re.I)
                and any(_REFUSES.search(x.said) for x in lines[at + 1 + tail:at + 3 + tail])):
            return at + 1
        for i in range(at + 1, min(len(lines), at + 13)):
            said = lines[i].said
            if i == at + 1 and tail:
                continue
            if _DEFEATED.search(said) or _NO_SECONDER.search(said):
                return i
            if _CARRIED.search(said) or not (_open_talk(lines[i]) or _SECONDED.search(said) or _is_plain(said) or _NONE.search(said)):
                return None
        return None

    def _keep_vote_open(self, start: int) -> None:
        """"Now we need to go in camera. Anna, please stay." and then the motion: it's the same start, and voting on it
        is open business."""
        lines = self.lines
        second = next((i for i in range(start, min(len(lines), start + 7)) if lines[i].starts and lines[i].enter.is_move
                       and re.search(r"\b(?:move|motion)\b", lines[i].said, re.I)), None)
        if second is None:
            return
        lines[second].is_vote = True
        for line in lines[second + 1:second + 12]:
            if not (_open_talk(line) or (line.starts and _is_plain(re.sub(_CORE, " ", line.said, flags=re.I)))):
                return
            line.is_vote = True

    def find(self) -> None:
        lines = self.lines
        self._settle_moved()
        self._settle_sent_out()
        self._settle_privacy()
        doubtful: int | None = None
        i = -1
        while i + 1 < len(lines):
            i += 1
            line = lines[i]
            leave = line.leave
            if not line.starts:
                if line.enter:
                    doubtful = i
                if (leave and leave.kind == "people" and doubtful is not None and lines[doubtful].enter.sends_out
                        and i - doubtful <= 200):
                    self.unclear = True
                    i = self._add(doubtful, doubtful + 1)
                    doubtful = None
                    continue
                if leave is None or leave.meeting or not (leave.firm or (leave.weak and leave.ended)) or (
                        self.sessions and i - self.sessions[-1].end <= (5 if line.label else 10)):
                    continue
                # "Yes, we're in open session now", after "that's all for the private items": the same return, said plainly.
                if leave.kind == "open" and self.sessions and self.sessions[-1].end < len(lines):
                    last = lines[self.sessions[-1].end].leave
                    if last is not None and last.weak:
                        continue
                if leave.kind == "open" and not leave.again and not (i >= 10 and re.search(r"\bnow\b", line.said, re.I)):
                    continue
                if leave.kind == "asked" and not self._is_agreed(i):
                    continue
                # The board is back, so it was in camera: from the doubtful start, if there is one.
                self.unclear = self.no_start = True
                if doubtful is not None:
                    i = self._add(doubtful, doubtful + 1)
                doubtful = None
                continue
            # "Sit down, Garnet. We're in camera": it had started before, so the start wasn't recognised.
            if (not line.enter.is_move and not line.enter.heading and _REMINDS.search(line.said)
                    and not any(_VOTING.search(x.said) or x.enter for x in lines[max(0, i - 6):i])):
                self.no_start = self.no_start or doubtful is None
                self.unclear = True
                i = i if doubtful is None else doubtful
            dropped = self._dropped_at(i)
            if dropped is not None:
                for refused in lines[i:dropped + 1]:
                    refused.is_refused = True
                i = dropped
                continue
            start = i + 1
            # Moving, seconding and voting on going in camera is open business, and so is who does it: "A seconder?" "Ben."
            while start < len(lines) and start - i <= 10:
                line = lines[start]
                before, after = (line.said[:line.enter.start], line.said[line.enter.end:]) if line.starts else ("", "")
                # "The regular meeting is adjourned at 7:30. We're now in camera."
                rest = " ".join(part for part in _SENTENCES.split(before) if not _REGULAR_ENDS.search(part))
                again = line.starts and _is_plain(rest + " " + after)
                if not (again or _is_open_talk(line.said, lines[start - 1].said)):
                    break
                start += 1
            doubtful = None
            self._keep_vote_open(start)
            i = max(self._add(i, start), i)


_NEXT_ITEM = re.compile(r"\b(?:next|following)\s+(?:item|agenda\s+item|topic|thing)\b|\bnext\s+on\s+(?:the|our)\s+"
                        r"agenda\b|\bmov(?:e|ing)\s+on\b|\bon\s+to\s+(?:item|number)\b", re.I)
_WORD_NUMBERS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
                 10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen", 14: "fourteen", 15: "fifteen"}
_SMALL = {"the", "and", "for", "from", "with", "of", "to", "a", "an", "on", "in", "item", "items", "other"}


def _refers_to_item(line: str, number: str, title: str) -> bool:
    """Does this line name the agenda item, by its number ("item 7", "number seven") or its title?"""
    said = _said(line)
    if number:
        main = number.split(".")[0].strip()
        forms = [re.escape(number.strip())]
        if main.isdigit() and int(main) in _WORD_NUMBERS and "." not in number:
            forms.append(_WORD_NUMBERS[int(main)])
        if re.search(rf"\b(?:item|number|no\.?)\s*#?\s*(?:{'|'.join(forms)})\b", said, re.I):
            return True
    words = [w for w in re.findall(r"[a-z']+", title.lower()) if len(w) > 2 and w not in _SMALL]
    if not words:
        return False
    hits = sum(1 for w in words if re.search(rf"\b{re.escape(w.rstrip('s'))}", said, re.I))
    return hits == len(words) if len(words) <= 2 else hits >= 2 * len(words) / 3


def _from_agenda(finder: _Finder, titles: list[str], numbers: list[str]) -> Session | None:
    """Place an in-camera agenda item in the transcript when no one said "move in camera".

    Start: where the session is mentioned, or the item is named ("item 7"), or the chair moves on
    ("next item") after the item before it. End: "back in open session", or the next item, or the
    adjournment. Always marked for checking (clear=False)."""
    spoken = finder.lines
    lines = [line.said for line in spoken]
    k = next(i for i, t in enumerate(titles) if is_in_camera_title(t))
    number = numbers[k] if k < len(numbers) else ""
    previous_at = None  # where the item before it was introduced
    if k > 0:
        prev_number = numbers[k - 1] if k - 1 < len(numbers) else ""
        previous_at = next((i for i, line in enumerate(lines) if _refers_to_item(line, prev_number, titles[k - 1])),
                           None)
    start = next((i for i in range(previous_at or 0, len(lines)) if _MENTION.search(lines[i])), None)
    if start is None and previous_at is not None:
        start = next((i for i in range(previous_at, len(lines)) if _refers_to_item(lines[i], number, "")), None)
    if start is None and previous_at is not None:
        start = next((i for i in range(previous_at + 1, len(lines)) if _NEXT_ITEM.search(lines[i])), None)
    if start is None:
        return None
    end = finder._find_end(start + 1)
    no_return = end is None
    if end is None:
        end = len(lines)  # no clear return to open session: the rest of the meeting was in camera
    if end <= start + 1:
        return None
    # Inferred from the agenda, so marked for checking unless a clear "back in open session" ends it.
    return Session(start=start + 1, end=end, start_time=_time_in(spoken[max(0, start - 1):start + 10]),
                   end_time=_time_in(spoken[max(0, end - 2):] if no_return else spoken[end - 1:end + 8]), clear=not no_return,
                   no_return=no_return)


def find_sessions(transcript: str, agenda_titles: list[str] | None = None,
                  agenda_numbers: list[str] | None = None) -> Detection:
    """Find in-camera sessions in a transcript of 'Name: text' lines, best after by_sentence.

    The rule for doubtful wording: private words stay private, and ordinary business stays open.
    The distances are in lines, and allow for one sentence per line."""
    lines = _read_lines(transcript)
    finder = _Finder(lines)
    finder.find()
    sessions = finder.sessions
    if not sessions and any(is_in_camera_title(t) for t in agenda_titles or []):
        # On the agenda, but nobody said "move in camera": the chair may just have moved on to the item.
        found = _from_agenda(finder, list(agenda_titles or []), list(agenda_numbers or []))
        if found is not None:
            sessions.append(found)
        finder.unclear = not sessions
    # The safety net: it was named, and no wording above fits. Better a note too many than private words let through.
    if not sessions and any(not line.is_refused and _is_named(line, lines[i + 1] if i + 1 < len(lines) else None)
                            for i, line in enumerate(lines)):
        finder.unclear = True
    # People were sent out, and nothing shows why.
    if any(line.enter and line.enter.sends_out and not line.is_refused
           and not any(s.start - 15 <= i <= s.end + 5 for s in sessions) for i, line in enumerate(lines)):
        finder.unclear = True
    return _with_marks(Detection(sessions=sessions, unclear=finder.unclear), lines, getattr(transcript, "marks", []))


def split(transcript: str, sessions: list[Session]) -> tuple[str, list[str]]:
    """The open-session transcript (in-camera lines removed) and the text of each session."""
    lines = transcript.split("\n")
    parts = ["\n".join(lines[i] for i in range(s.start, s.end) if i not in s.open_lines).strip() for s in sessions]
    drop = set()
    for s in sessions:
        drop.update(set(range(s.start, s.end)) - set(s.open_lines))
    return "\n".join(line for k, line in enumerate(lines) if k not in drop), parts


def times_sentence(session: Session) -> str:
    start = session.start_time or TIME_TBC
    if session.no_return:
        return (f"The board moved in camera at {start} and remained in camera for the rest of the meeting"
                + (f", which ended at {session.end_time}." if session.end_time else "."))
    if session.end_time:
        return f"The board met in camera from {start} to {session.end_time}."
    if session.clear and not session.ends_meeting:  # it did return to open session, at a time not stated
        return f"The board met in camera from {start} to {TIME_TBC}."
    return f"The board moved in camera at {start}."


def open_session_sentence(session: Session) -> str:
    """What the regular minutes say when the in-camera minutes are a separate document."""
    start = session.start_time or TIME_TBC
    if session.ends_meeting:
        return f"At {start}, the open session ended and the board met in camera."
    if session.no_return:
        return (f"The board moved in camera at {start} and did not return to open session; the rest of the "
                "meeting is recorded in the in-camera minutes.")
    end = session.end_time or TIME_TBC
    return f"The board moved in camera at {start} and returned to open session at {end}."


_NAMEISH = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+\b")


def safe_topic(topic: str, people: list[str]) -> str:
    """The general topic in a few words, with no names or figures; otherwise a neutral phrase."""
    topic = re.sub(r"\s+", " ", (topic or "")).strip().rstrip(".")
    lowered = topic.lower()
    if (not topic or len(topic.split()) > 8 or re.search(r"\d", topic)
            or any(p.strip() and re.search(rf"\b(?:{'|'.join(re.escape(w.lower()) for w in p.split() if len(w) > 2)})\b",
                                            lowered) for p in people if any(len(w) > 2 for w in p.split()))
            or _NAMEISH.search(topic)):
        return "a confidential matter"
    topic = topic[0].lower() + topic[1:] if len(topic) > 1 and topic[1:2].islower() else topic
    if not re.match(r"(?:a|an|the)\b", topic, re.I):
        topic = ("an " if topic[:1].lower() in "aeiou" else "a ") + topic
    return topic


def apply_level(section, level: str, session: Session, topic: str, people: list[str]) -> None:
    """Cut a section built from an in-camera part down to what the chosen level allows."""
    section.title = section.title or TITLE
    opening = times_sentence(session)
    if level == "normal":
        section.paragraphs = [opening] + list(section.paragraphs)
    elif level == "brief":
        about = f" to discuss {safe_topic(topic, people)}"
        if session.no_return:
            sentence = (f"The board moved in camera at {session.start_time or TIME_TBC}{about} and remained in camera "
                        "for the rest of the meeting" + (f", which ended at {session.end_time}." if session.end_time
                                                         else "."))
        else:
            sentence = opening[:-1] + about + "."
        section.paragraphs = [sentence]
        section.key_points, section.decisions = [], []
    else:  # motions only
        section.paragraphs = [opening]
        section.key_points, section.decisions, section.action_items = [], [], []
    if not session.clear:
        section.paragraphs.append(UNCLEAR_NOTE)
