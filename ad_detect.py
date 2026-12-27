import json
import math
import re


# A chapter title marks an ad. Word boundaries keep "adaptation" and
# "additional" from matching.
_AD_CHAPTER = re.compile(
    r"\b(ad|ads|sponsor|sponsored|sponsorship|promo|promotion|advertisement|advertising|commercial|commercials)\b",
    re.IGNORECASE,
)

MAX_MODEL_SPAN_SECONDS = 240
MAX_AD_FRACTION = 1 / 3
# Among the four verifier labels, this is "sure this is a paid ad."
SURE_AD_PROBABILITY = 0.8
WINDOW_SECONDS = 600
OVERLAP_SECONDS = 180
EDGE_WINDOW_SECONDS = 45
EDGE_OVERLAP_SECONDS = 15
_MIN_QUOTE_CHARS = 8
_POD_GAP = 3.0
_BREAK_GAP = 22.0
_BREAK_POD_SECONDS = 240
_VERIFIER_LABELS = {"paid_ad", "house_promo", "editorial", "credits_or_outro"}
_STRICT_SPONSOR_CUE = re.compile(
    r"\b(?:acknowledge (?:one of )?our sponsors?|brought to (?:us|you)(?: in part)? by|"
    r"this (?:episode|podcast) is sponsored by)\b",
    re.IGNORECASE,
)
_STRONG_SPONSOR_CUE = re.compile(
    r"\b(?:acknowledge (?:one of )?our sponsors?|brought to (?:us|you)(?: in part)? by|"
    r"(?:this (?:episode|podcast) )?is sponsored by)\b",
    re.IGNORECASE,
)
_COMMERCIAL_CTA = re.compile(
    r"\b(?:[a-z0-9-]+\.[a-z]{2,}|dot com|slash [a-z0-9]+|use code|promo code|"
    r"sign up|get started|special offer|\d+% off|save up to|free (?:trial|gift|bottle|sample)|"
    r"terms apply|member fdic|paid membership)\b",
    re.IGNORECASE,
)
_COMMERCIAL_PITCH = re.compile(
    r"\b(?:checking accounts?|subscription|app|product|formula|mattress|sleep system|"
    r"software|platform|businesses|customers|purchase|shipping|ships to|off your first)\b",
    re.IGNORECASE,
)
_FALLBACK_EXCLUSION = re.compile(
    r"\b(?:acast|another podcast|show we recommend|wherever you (?:get|listen)|"
    r"subscribe to (?:this|our) (?:show|podcast)|follow (?:this|our|us)|newsletter|"
    r"executive producer|production credits|thank you for listening|that's all for this episode)\b",
    re.IGNORECASE,
)
_OPENING_COMMERCIAL_CUE = re.compile(
    r"\b(?:terms apply|member fdic|promo code|use code|free trial|"
    r"what(?:'|’)s in your wallet|sponsors? this episode)\b",
    re.IGNORECASE,
)
_OBVIOUS_HOUSE_PROMO = re.compile(
    r"\b(?:ask me anything|send (?:in |us )?your questions|"
    r"would like to advertise on|subject line advertising|send your question as a voice note)\b",
    re.IGNORECASE,
)
_MESSAGE_INTRO = re.compile(
    r"\b(?:this message comes from|support for this show comes from|"
    r"this (?:podcast|episode) is supported by)\b",
    re.IGNORECASE,
)
_MESSAGE_SPONSOR = re.compile(
    r"\b(?:this message comes from|support for this show comes from|"
    r"this (?:podcast|episode) is supported by)"
    r"\s+([A-Za-z0-9][A-Za-z0-9,&'’.-]*(?:\s+[A-Za-z0-9][A-Za-z0-9,&'’.-]*){0,4})",
    re.IGNORECASE,
)
_NEIGHBOR_CUE = re.compile(
    r"\b(?:this message comes from|this (?:podcast|episode) is supported by|"
    r"brought to (?:us|you)(?: in part)? by|stay tuned for the following|use (?:the )?code|promo code|"
    r"learn more at|[a-z0-9-]+\.[a-z]{2,}|dot com|slash [a-z0-9]+)\b",
    re.IGNORECASE,
)
_OFFER_CUE = re.compile(
    r"\b(?:use (?:the )?code|promo code|\d+% off|free gifts?)\b",
    re.IGNORECASE,
)
_SHOW_RETURN = re.compile(
    r"\b(?:welcome back|and we(?:'|’)re back|back to the (?:show|interview|episode)|"
    r"let(?:'|’)s get back|let(?:'|’)s do this|on to the interview|nice to (?:talk|speak)|"
    r"thanks? you for (?:speaking|talking|joining)|"
    r"thanks for (?:speaking|talking|joining)|show notes)\b",
    re.IGNORECASE,
)
_BREAK_CUE = re.compile(
    r"\b(?:we(?:'|’)ll be right back|we will be right back|after the break|"
    r"after (?:these|some|the) ads|when we come back|we(?:'|’)ll be back|"
    r"we(?:'|’)re going to take a break)\b",
    re.IGNORECASE,
)
_SIGN_OFF = re.compile(
    r"\b(?:thanks for listening|thank you for listening|join us again tomorrow|"
    r"that(?:'|’)s all for this episode|we(?:'|’)ll see you next time)\b",
    re.IGNORECASE,
)
_HOST_INTRO = re.compile(
    r"\b(?:hello and welcome|i(?:'|’)m\b.{0,80}\b(?:for|with|from)\b)",
    re.IGNORECASE,
)
_SHOW_IDENT = re.compile(
    r"\b[Tt]his is ([A-Z][\w'’.-]*(?:\s+[A-Z][\w'’.-]*){0,3})"
)
_TRAILER_SIGNOFF = re.compile(
    r"\bwherever you (?:get|listen)(?: to)?(?: your podcasts)?\b",
    re.IGNORECASE,
)
_COMMON_BRAND_WORDS = {
    "about", "across", "after", "again", "always", "another", "around", "because",
    "before", "being", "better", "could", "every", "first", "going", "helping",
    "investors", "little", "location", "markets", "never", "nothing", "other",
    "people", "private", "public", "really", "right", "should", "something",
    "still", "their", "there", "these", "thing", "things", "those", "through",
    "where", "while", "would",
}
_SPONSOR_AFTER_CUE = re.compile(
    r"(?:acknowledge (?:one of )?our sponsors?|brought to (?:us|you)(?: in part)? by|"
    r"(?:this (?:episode|podcast) )?is sponsored by)"
    r"[, :]*([A-Za-z0-9][A-Za-z0-9 .&'-]{0,50})",
    re.IGNORECASE,
)
_DOMAIN_SPONSOR = re.compile(
    r"\b([a-z][a-z0-9-]{2,})\s*(?:\.| dot )\s*[a-z]{2,}\b", re.IGNORECASE
)


class ModelReply:
    """One model completion. confidence is P(paid_ad) among the four verifier labels."""

    def __init__(self, text, confidence=None):
        self.text = "" if text is None else str(text)
        self.confidence = confidence


class HeldSpans(list):
    """Cuts that must keep the edges the model was sure about."""

    hold_edges = True


def _as_reply(raw):
    if isinstance(raw, ModelReply):
        return raw
    return ModelReply(raw)


def _complete(complete, prompt):
    return _as_reply(complete(prompt))


def renormalized_label_probabilities(logprobs_by_label):
    """Turn first-token log probabilities into a distribution over the four labels."""
    if not logprobs_by_label:
        return None
    if any(label not in logprobs_by_label for label in _VERIFIER_LABELS):
        return None
    peak = max(float(logprobs_by_label[label]) for label in _VERIFIER_LABELS)
    weights = {
        label: math.exp(float(logprobs_by_label[label]) - peak)
        for label in _VERIFIER_LABELS
    }
    total = sum(weights.values())
    if total <= 0:
        return None
    return {label: weight / total for label, weight in weights.items()}


_CLASSIFICATION_OPEN = re.compile(r'"classification"\s*:\s*"$')


def paid_ad_confidence_from_chunks(chunks):
    """Read P(paid_ad) from the token that begins the classification label.

    chunks are (decoded piece, {label: logprob}) in generation order. The
    useful distribution is the one on the first token after the opening quote,
    which is the same generation the text came from.
    """
    text = ""
    waiting = False
    for piece, row in chunks:
        piece = piece or ""
        text += piece
        if waiting and piece.strip():
            probabilities = renormalized_label_probabilities(row)
            if probabilities is None:
                return None
            return probabilities["paid_ad"]
        if _CLASSIFICATION_OPEN.search(text):
            waiting = True
    return None


def chapter_spans(chapters, duration):
    ordered = []
    for chapter in chapters or []:
        start = _time(chapter, "startTime", "start")
        if start is None:
            continue
        ordered.append((start, chapter))
    ordered.sort(key=lambda item: item[0])

    spans = []
    for index, (start, chapter) in enumerate(ordered):
        if not _AD_CHAPTER.search(str(chapter.get("title") or "")):
            continue
        end = _time(chapter, "endTime", "end")
        if end is None and index + 1 < len(ordered):
            end = ordered[index + 1][0]
        if end is None:
            end = duration
        if end is not None and end > start:
            spans.append((start, end))
    return merge_spans(spans)


def transcript_windows(segments, window_seconds=WINDOW_SECONDS, overlap_seconds=OVERLAP_SECONDS):
    if not segments:
        return []
    episode_end = max(float(segment["end"]) for segment in segments)
    step = window_seconds - overlap_seconds
    if step <= 0:
        step = window_seconds
    windows = []
    cursor = 0.0
    while cursor < episode_end:
        window_end = cursor + window_seconds
        chunk = [
            segment
            for segment in segments
            if float(segment["end"]) > cursor and float(segment["start"]) < window_end
        ]
        if chunk:
            windows.append(chunk)
        if window_end >= episode_end:
            break
        cursor += step
    return windows


def candidate_windows(segments):
    """Return ordinary scan windows plus smaller overlapping edge windows."""
    windows = list(transcript_windows(segments))
    if not segments:
        return windows
    episode_end = max(float(segment["end"]) for segment in segments)
    step = EDGE_WINDOW_SECONDS - EDGE_OVERLAP_SECONDS
    last_start = max(0.0, episode_end - EDGE_WINDOW_SECONDS)
    edge_starts = [0.0, step, max(0.0, last_start - step), last_start]
    seen = {_window_key(window) for window in windows}
    for start in edge_starts:
        end = start + EDGE_WINDOW_SECONDS
        window = [
            segment for segment in segments
            if float(segment["end"]) > start and float(segment["start"]) < end
        ]
        key = _window_key(window)
        if window and key not in seen:
            windows.append(window)
            seen.add(key)
    return windows


def build_ad_prompt(window):
    return (
        "You mark advertisements in one window of a podcast transcript.\n"
        'Return JSON only: {"ads": [{"start": <seconds>, "end": <seconds>, '
        '"quote": "<exact words copied from the transcript>"}]}\n'
        "This is candidate discovery: enumerate every possible paid sponsor read or produced commercial; "
        "a later verifier will reject false positives. Keep adjacent advertisers as separate entries.\n"
        "A produced underwriting read, a film spot that says it is for your consideration, a short branded "
        "preroll before the host says hello, and a commercial pod after the host says goodbye are ads, "
        "even when the spot never says the word sponsor.\n"
        "Do not combine a paid ad with a different sponsor, network/show cross-promo, editorial/news discussion, "
        "host credits, guest credits, subscription/newsletter/social prompts, or a show outro. "
        "A sponsor name in credits or an editorial discussion of advertising is not itself a paid ad.\n"
        "start and end are seconds from the start of the episode and must "
        "match the segment timestamps. If there is no ad, return {\"ads\": []}.\n\n"
        f"Transcript:\n{_format_transcript(window)}\n"
    )


def build_verifier_prompt(window, candidate):
    return (
        "Classify one candidate from a podcast transcript. Precision is more important than recall.\n"
        "Use exactly one classification: paid_ad, house_promo, editorial, credits_or_outro.\n"
        "paid_ad requires direct evidence of a paid third-party sponsor pitch or produced commercial. "
        "Host-read acknowledgements such as 'acknowledge our sponsor, BRAND' are paid_ad even when the "
        "host's delivery matches the interview. A produced commercial may begin with a consumer problem, "
        "including at timestamp zero, and identify the advertiser only later through its product, URL, offer, "
        "or legal disclaimer. Classify that complete candidate as paid_ad. "
        "The same label applies to a produced underwriting read, a for-your-consideration film spot, "
        "a branded preroll, and a commercial that plays after the host says goodbye, even when the spot "
        "never says the word sponsor. Label each of those produced commercials paid_ad. Do not call them "
        "house_promo or credits_or_outro. "
        "A trailer after goodbye that says this episode is brought to you by a named advertiser is paid_ad "
        "even when the trailer ends with wherever you get your podcasts. A recommendation of this network's "
        "own other show, with no paid sponsor, stays house_promo. "
        "house_promo includes another show/network/Acast cross-promo, subscriptions, newsletters, events, "
        "or the podcast's own products. editorial includes news/reporting/interview discussion, even when it "
        "mentions brands or advertising. credits_or_outro includes host/guest/production credits, recaps, "
        "thanks, and closing music or sign-off language.\n"
        "Concrete negatives: an Acast voice recommending another podcast or saying to follow/listen wherever "
        "you get podcasts is house_promo; a show's closing credits, producer names, guest thanks, recap, or "
        "sign-off is credits_or_outro; a news clip, rally audio, or reporting about brands/advertising is "
        "editorial. A host joking that a guest, caffeine, or nicotine is a product recommendation is editorial, "
        "not a paid ad, unless the candidate itself has sponsor, offer, URL, code, or disclaimer evidence. "
        "These remain negative even beside a real paid ad. Classify only the candidate span, not a "
        "nearby paid ad in the context. Adjacent advertisers are separate paid ads; do not let evidence for "
        "one advertiser verify the other.\n"
        "Return JSON only: {\"classification\": <label>, \"sponsor\": <paid advertiser name or empty>, "
        "\"evidence_quote\": <exact consecutive words copied from the transcript>}.\n"
        "For paid_ad, sponsor and evidence_quote are required and the quote must identify that sponsor or "
        "its offer/product. For every other label sponsor must be empty. Never infer evidence not present.\n\n"
        f"Candidate: {candidate['start']:.1f}-{candidate['end']:.1f}; "
        f"discovery quote: {candidate['quote']}\n"
        f"Transcript:\n{_format_transcript(window)}\n"
    )


def _sponsor_instruction(sponsor, evidence):
    return (
        f"The paid advertiser is {sponsor}. Verified evidence: {evidence}\n"
        "Choose only a line belonging to this same advertiser. Do not cross into another advertiser, "
        "editorial/news content, a house or network cross-promo, credits, or an outro.\n"
    )


def build_narrow_start_prompt(window, sponsor="the verified sponsor", evidence="verified in this read"):
    return (
        _sponsor_instruction(sponsor, evidence)
        +
        "Return the first line of that sponsor's pitch. "
        "A problem stated immediately before the product is part of the pitch. "
        "The interview and a previous sponsor's website are not.\n"
        'Return JSON only: {"sponsor": "<same paid advertiser>", "start_line": <number>, "evidence_quote": '
        '"<exact words from that numbered line proving it belongs to this sponsor>"}\n\n'
        f"Transcript:\n{_format_plain(window)}\n"
    )


def build_wide_start_prompt(window, anchor_line, sponsor="the verified sponsor", evidence="verified in this read"):
    return (
        _sponsor_instruction(sponsor, evidence)
        +
        f"Line {anchor_line} is inside one sponsor read.\n"
        "Return the line number where THAT read starts.\n"
        "The start can be a quick break, a brought-to-us-by line, or the problem stated "
        "just before the product is named. It is not the interview before that, "
        "and it is not an earlier sponsor.\n"
        'Return JSON only: {"sponsor": "<same paid advertiser>", "start_line": <number>, "evidence_quote": '
        '"<exact words from that numbered line proving it belongs to this sponsor>"}\n\n'
        f"Transcript:\n{_format_plain(window)}\n"
    )


def build_end_prompt(window, sponsor="the verified sponsor", evidence="verified in this read"):
    return (
        _sponsor_instruction(sponsor, evidence)
        +
        "Line 1 is the first line of a sponsor offer.\n"
        "Return the last line of this same offer. Do not stop after the initial product description "
        "when later lines continue the benefits or host testimonial. Include the final website, shipping note, "
        "code, legal disclaimer, discount, or free gift.\n"
        "Stop before a different sponsor, editorial/interview material, credits/outro, or a cross-promo.\n"
        'Return JSON only: {"sponsor": "<same paid advertiser>", "end_line": <number>, "evidence_quote": '
        '"<exact words from that numbered line proving it belongs to this sponsor>"}\n\n'
        f"Transcript:\n{_format_plain(window)}\n"
    )


def parse_ad_candidates(response, window):
    payload = _load_json_object(response)
    ads = payload.get("ads") if isinstance(payload, dict) else None
    if not isinstance(ads, list):
        ads = _ads_from_truncated_json(response)
    if not isinstance(ads, list) or not window:
        return []
    window_start = min(float(segment["start"]) for segment in window)
    window_end = max(float(segment["end"]) for segment in window)
    candidates = []
    for ad in ads:
        if not isinstance(ad, dict):
            continue
        start = _number(ad.get("start"))
        end = _number(ad.get("end"))
        quote = _norm(ad.get("quote"))
        if start is None or end is None or end <= start or end - start > MAX_MODEL_SPAN_SECONDS:
            continue
        if start < window_start - 1 or end > window_end + 1:
            continue
        if len(quote) < _MIN_QUOTE_CHARS or not _quote_in_order(quote, _span_text(window, start, end)):
            continue
        candidates.append({"start": start, "end": end, "quote": quote})
    return candidates


def parse_verified_candidate(response, window, candidate):
    payload = _load_json_object(response)
    if not isinstance(payload, dict):
        return None
    label = str(payload.get("classification") or "").strip().lower()
    sponsor = str(payload.get("sponsor") or "").strip()
    evidence = _norm(payload.get("evidence_quote"))
    if label not in _VERIFIER_LABELS or label != "paid_ad":
        return None
    if not sponsor or len(evidence) < _MIN_QUOTE_CHARS:
        return None
    candidate_text = _candidate_span_text(window, candidate["start"], candidate["end"])
    if evidence not in candidate_text:
        return None
    return {
        "start": candidate["start"],
        "end": candidate["end"],
        "quote": candidate["quote"],
        "sponsor": sponsor,
        "sponsor_key": _sponsor_key(sponsor),
        "evidence": evidence,
    }


def parse_model_spans(response, window, first_sentence_only=False):
    if not first_sentence_only:
        return merge_spans(
            (item["start"], item["end"])
            for item in parse_ad_candidates(response, window)
        )
    payload = _load_json_object(response)
    ads = payload.get("ads") if isinstance(payload, dict) else None
    if not isinstance(ads, list):
        ads = _ads_from_truncated_json(response)
    if not isinstance(ads, list) or not window:
        return []
    window_start = min(float(segment["start"]) for segment in window)
    window_end = max(float(segment["end"]) for segment in window)
    spans = []
    for ad in ads:
        if not isinstance(ad, dict):
            continue
        start = _number(ad.get("start"))
        end = _number(ad.get("end"))
        quote = _norm(ad.get("quote"))
        if start is None or end is None or end <= start:
            continue
        if end - start > MAX_MODEL_SPAN_SECONDS:
            continue
        if start < window_start - 1 or end > window_end + 1:
            continue
        text = _span_text(window, start, end)
        full_quote = quote
        if first_sentence_only:
            quote = _first_sentence(quote)
        if len(quote) < _MIN_QUOTE_CHARS or not _quote_in_order(quote, text):
            continue
        if first_sentence_only:
            start, end = _cover_quote(window, start, end, full_quote)
        if end - start > MAX_MODEL_SPAN_SECONDS:
            continue
        spans.append((start, end))
    return merge_spans(spans)


def classify_transcript(segments, duration, complete):
    # Explicit host-read introductions are deterministic discovery seeds. The
    # verifier still decides whether they are paid ads; this only prevents a
    # long discovery window from silently omitting an obvious sponsor read.
    discovered = (
        _strong_sponsor_candidates(segments)
        + _opening_block_candidates(segments)
        + _host_preroll_candidates(segments)
        + _post_ident_candidates(segments)
        + _code_url_candidates(segments)
        + _message_candidates(segments)
        + _branded_preroll_candidates(segments)
        + _break_pod_candidates(segments)
        + _signoff_pod_candidates(segments)
    )
    for window in candidate_windows(segments):
        reply = _complete(complete, build_ad_prompt(window))
        discovered.extend(parse_ad_candidates(reply.text, window))
    candidates = _merge_discovery_candidates(discovered)
    verified = []
    for candidate in candidates:
        context = _candidate_context(segments, candidate)
        candidate_text = _candidate_span_text(context, candidate["start"], candidate["end"])
        if _OBVIOUS_HOUSE_PROMO.search(candidate_text):
            continue
        reply = _complete(complete, build_verifier_prompt(context, candidate))
        result = parse_verified_candidate(
            reply.text,
            context,
            candidate,
        )
        if result is not None:
            result["confidence"] = reply.confidence
        sure = (
            result is not None
            and result.get("confidence") is not None
            and result["confidence"] >= SURE_AD_PROBABILITY
        )
        if result is not None and not sure and not _verified_paid_has_commercial_grounding(context, candidate):
            # A produced spot often names the product first and saves the URL
            # for the disclaimer. Keep the spot when that URL is the same sponsor.
            extended = _extend_verified_to_sponsor_cta(segments, result)
            if extended is not None and _verified_paid_has_commercial_grounding(segments, extended):
                result = extended
            else:
                result = None
        if result is None:
            result = _deterministic_paid_fallback(context, candidate)
        if result is not None:
            verified.append(result)
    verified = _merge_verified_candidates(verified)
    tagged = []
    for candidate in verified:
        confidence = candidate.get("confidence")
        for span in _bound_candidate(segments, candidate, verified, complete):
            settled = _trim_after_commercial_close(
                segments,
                _cover_sponsor_pitch(
                    segments,
                    candidate,
                    _expand_explicit_sponsor_read(segments, candidate, span),
                ),
            )
            tagged.append((settled[0], settled[1], confidence))

    def _settle(spans):
        settled = cover_neighboring_spots(segments, merge_spans(spans))
        return merge_spans([_finish_break(segments, span) for span in settled])

    merged = _settle([(start, end) for start, end, _confidence in tagged])
    covered = sum(end - start for start, end in merged)
    if duration > 0 and covered > duration * MAX_AD_FRACTION:
        sure_spans = [
            (start, end)
            for start, end, confidence in tagged
            if confidence is not None and confidence >= SURE_AD_PROBABILITY
        ]
        # Finish each sure span on its own. The neighbor walk would pull in
        # the next spot, including one this pass was not sure about.
        salvaged = merge_spans(_finish_break(segments, span) for span in sure_spans)
        salvaged = _with_break_pods(segments, salvaged)
        if salvaged:
            salvaged_seconds = sum(end - start for start, end in salvaged)
            print(
                f"\tAd model marked {covered:.0f}s of {duration:.0f}s; "
                f"keeping {salvaged_seconds:.0f}s it is sure about"
            )
            return HeldSpans(salvaged)
        print(
            f"\tAd model marked {covered:.0f}s of {duration:.0f}s; ignoring that pass"
        )
        return None
    return _with_break_pods(segments, merged)


_GENERIC_SPONSOR_WORDS = {
    "brand", "brands", "capital", "company", "digital", "distribution", "financial",
    "global", "group", "health", "insurance", "media", "network", "partners",
    "services", "sleep", "target",
}


def _text_has_sponsor(text, sponsor):
    norm = _norm(text)
    key = _sponsor_key(sponsor)
    if not key:
        return False
    if len(key) <= 4:
        return re.search(rf"\b{re.escape(key)}\b", norm) is not None
    compact = re.sub(r"[^a-z0-9]", "", norm)
    if key in compact:
        return True
    words = [
        word for word in re.findall(r"[a-z0-9]+", _norm(sponsor))
        if len(word) >= 5 and word not in _GENERIC_SPONSOR_WORDS
    ]
    return any(re.search(rf"\b{re.escape(word)}\b", norm) for word in words)


def _show_boundary(text):
    return bool(re.search(
        r"\b(?:you(?:'re| are) listening to|back to the interview|welcome back|"
        r"this episode is recorded|let's get back|interview continues)\b",
        _norm(text),
    ))


def _other_advertiser_cta(text, sponsor):
    return bool(_COMMERCIAL_CTA.search(text)) and not _text_has_sponsor(text, sponsor)


_PITCH_TAIL = re.compile(
    r"\b(?:prospectus|distributor|safety information|terms apply|we sent you|"
    r"discount|sponsoring this show|before you invest|member fdic)\b",
    re.IGNORECASE,
)


def _is_pitch_lead(text):
    if _show_boundary(text) or _FALLBACK_EXCLUSION.search(text) or _NEW_SPONSOR.search(text):
        return False
    if re.search(r"\binterviews?\b", _norm(text)):
        return False
    return bool(re.search(r"\byou(?:'re|'ve|r| are| have)?\b|\byour\b", _norm(text)))


def _segment_index(segments, start):
    for index, segment in enumerate(segments):
        if abs(float(segment["start"]) - float(start)) < 0.05:
            return index
    return None


def _extend_verified_to_sponsor_cta(segments, candidate):
    """Grow a product mention forward to that sponsor's own URL or offer."""
    sponsor = candidate.get("sponsor") or ""
    span_text = _candidate_span_text(segments, candidate["start"], candidate["end"])
    if not sponsor or not _text_has_sponsor(span_text, sponsor):
        return None
    cursor = float(candidate["end"])
    limit = cursor + 45
    found = None
    for segment in segments:
        seg_start = float(segment["start"])
        seg_end = float(segment["end"])
        if seg_end <= cursor + 0.05:
            continue
        if seg_start - cursor >= 1.0 or seg_start > limit:
            break
        text = segment.get("text") or ""
        if _show_boundary(text) or _NEW_SPONSOR.search(text) or _other_advertiser_cta(text, sponsor):
            break
        cursor = seg_end
        if _COMMERCIAL_CTA.search(text) and _text_has_sponsor(text, sponsor):
            found = cursor
            break
    if found is None:
        return None
    extended = dict(candidate)
    extended["end"] = _pitch_tail_end(segments, found, sponsor)
    return extended


def _pitch_tail_end(segments, end, sponsor):
    cursor = float(end)
    for segment in segments:
        seg_start = float(segment["start"])
        seg_end = float(segment["end"])
        if seg_end <= cursor + 0.05:
            continue
        if seg_start - cursor >= 1.0:
            break
        text = segment.get("text") or ""
        if (
            _show_boundary(text)
            or _NEW_SPONSOR.search(text)
            or _FALLBACK_EXCLUSION.search(text)
            or _other_advertiser_cta(text, sponsor)
        ):
            break
        if not (
            _text_has_sponsor(text, sponsor)
            or _COMMERCIAL_CTA.search(text)
            or _PITCH_TAIL.search(text)
        ):
            break
        cursor = seg_end
    return cursor


def _pitch_preamble_start(segments, brand_start, sponsor):
    index = _segment_index(segments, brand_start)
    if index is None:
        return float(brand_start)
    gap_start = None
    cursor = index
    while cursor > 0:
        previous = segments[cursor - 1]
        current = segments[cursor]
        if float(brand_start) - float(previous["start"]) > 25:
            break
        if _other_advertiser_cta(previous.get("text") or "", sponsor) or _show_boundary(previous.get("text") or ""):
            break
        gap = float(current["start"]) - float(previous["end"])
        if gap >= 1.0:
            gap_start = float(current["start"])
            break
        cursor -= 1
    if gap_start is not None:
        return gap_start
    start = float(brand_start)
    cursor = index
    while cursor > 0:
        previous = segments[cursor - 1]
        if float(brand_start) - float(previous["start"]) > 25:
            break
        gap = float(segments[cursor]["start"]) - float(previous["end"])
        text = previous.get("text") or ""
        if gap >= 1.0 or _other_advertiser_cta(text, sponsor) or not _is_pitch_lead(text):
            break
        start = float(previous["start"])
        cursor -= 1
    return start


def _cover_sponsor_pitch(segments, candidate, span):
    """A CTA-only mark still belongs to the host-read that leads into it."""
    sponsor = candidate.get("sponsor") or ""
    start, end = float(span[0]), float(span[1])
    if not sponsor:
        return (start, end)
    earliest = None
    for segment in segments:
        seg_start = float(segment["start"])
        if seg_start < start - 90 or seg_start >= end:
            continue
        if _text_has_sponsor(segment.get("text") or "", sponsor):
            earliest = seg_start
            break
    if earliest is not None:
        start = min(start, _pitch_preamble_start(segments, earliest, sponsor))
    end = max(end, _pitch_tail_end(segments, end, sponsor))
    if end <= start or end - start > MAX_MODEL_SPAN_SECONDS:
        return (float(span[0]), float(span[1]))
    return (start, end)


def _strong_sponsor_candidates(segments):
    """Seed one contiguous sponsor read, including the spot said just before the cue."""
    candidates = []
    for index, segment in enumerate(segments):
        if not _STRONG_SPONSOR_CUE.search(_norm(segment.get("text"))):
            continue
        block = _sponsor_block(segments, index)
        quote = _norm(block[0].get("text"))
        if len(quote) < _MIN_QUOTE_CHARS:
            continue
        candidates.append({
            "start": float(block[0]["start"]),
            "end": float(block[-1]["end"]),
            "quote": quote,
        })
    return candidates


def _sponsor_block(segments, index):
    origin = float(segments[index]["start"])
    block = [segments[index]]
    cursor = index
    while cursor > 0:
        previous = segments[cursor - 1]
        if origin - float(previous["start"]) > 45:
            break
        if float(segments[cursor]["start"]) - float(previous["end"]) > _POD_GAP:
            break
        previous_text = previous.get("text") or ""
        if not _ad_line(previous_text) or _read_boundary(previous_text):
            break
        block.insert(0, previous)
        cursor -= 1
    cursor = index
    while cursor + 1 < len(segments):
        nxt = segments[cursor + 1]
        if float(nxt["end"]) - origin > 180:
            break
        if float(nxt["start"]) - float(segments[cursor]["end"]) > _POD_GAP:
            break
        text = nxt.get("text") or ""
        if _trailer_signoff_only(text):
            block.append(nxt)
            break
        if _read_boundary(text):
            break
        block.append(nxt)
        cursor += 1
    return block


def _read_boundary(text):
    return bool(_SHOW_RETURN.search(text) or _SIGN_OFF.search(text) or _FALLBACK_EXCLUSION.search(text))


def _trailer_signoff_only(text):
    """The stock podcast-app line, with no cross-promo or credit language beside it."""
    if not _TRAILER_SIGNOFF.search(text or ""):
        return False
    return _FALLBACK_EXCLUSION.search(_TRAILER_SIGNOFF.sub(" ", text or "")) is None


def _host_preroll_candidates(segments):
    """Seed an opening commercial that finishes before the host introduces the episode."""
    if not segments or float(segments[0]["start"]) > 1:
        return []
    if _HOST_INTRO.search(segments[0].get("text") or ""):
        return []
    block = [segments[0]]
    for segment in segments[1:]:
        text = segment.get("text") or ""
        if _HOST_INTRO.search(text) or _SHOW_RETURN.search(text):
            break
        # A one-second pause is the next spot. Lines inside one preroll sit closer.
        if float(segment["start"]) - float(block[-1]["end"]) >= 1.0:
            break
        if float(segment["end"]) - float(block[0]["start"]) > 90:
            break
        block.append(segment)
    if len(block) == len(segments):
        return []
    block_text = " ".join(_norm(item.get("text")) for item in block)
    if not (_COMMERCIAL_CTA.search(block_text) or _STRONG_SPONSOR_CUE.search(block_text)):
        return []
    quote = _norm(block[0].get("text"))
    if len(quote) < _MIN_QUOTE_CHARS:
        return []
    end = float(block[-1]["end"])
    nxt = segments[len(block)]
    gap = float(nxt["start"]) - end
    if _HOST_INTRO.search(nxt.get("text") or "") and 0 < gap <= 12:
        end = float(nxt["start"])
    return [{"start": float(block[0]["start"]), "end": end, "quote": quote}]


def _show_ident_phrases(segments):
    phrases = []
    for segment in segments:
        for match in _SHOW_IDENT.finditer(segment.get("text") or ""):
            phrases.append("this is " + " ".join(match.group(1).lower().split()))
    return phrases


def _is_short_bumper(text):
    """A bumper is the break line itself, not the host still previewing the show."""
    raw = " ".join((text or "").split())
    if len(raw) > 48:
        return False
    match = _BREAK_CUE.search(raw)
    if match is None:
        return False
    trailing = raw[match.end():].strip(" ,.!-")
    return len(trailing) <= 8


def _looks_like_spot(text):
    return bool(
        _MESSAGE_INTRO.search(text or "")
        or _COMMERCIAL_CTA.search(text or "")
        or _STRONG_SPONSOR_CUE.search(text or "")
        or _TRAILER_SIGNOFF.search(text or "")
        or re.search(
            r"\b(?:for your consideration|tickets at|subscribe now|"
            r"download .{0,40}app store|app store)\b",
            text or "",
            re.IGNORECASE,
        )
    )


def _is_disclaimer(text):
    return bool(re.search(
        r"\b(?:fdic|finra|sipc|terms apply|terms and conditions|conditions apply|"
        r"member finra|investment products|provided by|subject to risk|"
        r"rules and restrictions|marketing corporation|distributor)\b",
        text or "",
        re.IGNORECASE,
    ))


def _show_resumes(text):
    """The host naming the guest and welcoming them back is the show, not the pod."""
    if _COMMERCIAL_CTA.search(text or "") or _MESSAGE_INTRO.search(text or ""):
        return False
    return bool(re.search(
        r"\b[A-Z][\w'’.-]+(?:\s+[A-Z][\w'’.-]+){0,3},?\s+welcome to\b",
        text or "",
    ))


def _sentence_stays_open(text):
    raw = " ".join((text or "").split())
    return bool(raw) and raw[-1] not in ".!?"


def _rewind_spot_lead(segments, cursor, cue_index):
    """Include the produced lead-in, and stop at the pause or the host's bumper."""
    while cursor - 1 > cue_index:
        previous = segments[cursor - 1]
        gap = float(segments[cursor]["start"]) - float(previous["end"])
        if gap >= 1.5 or _BREAK_CUE.search(previous.get("text") or ""):
            break
        cursor -= 1
    return cursor


def _break_pod_start(segments, index):
    """The first real spot after this break cue, including its unspoken-looking lead-in."""
    limit = float(segments[index]["end"]) + 90
    cursor = index + 1
    while cursor < len(segments) and float(segments[cursor]["start"]) <= limit:
        text = segments[cursor].get("text") or ""
        if _looks_like_spot(text):
            return _rewind_spot_lead(segments, cursor, index)
        cursor += 1
    return None


def _pod_sponsor(text):
    match = _SPONSOR_AFTER_CUE.search(text or "")
    if match is None:
        return _message_sponsor(text)
    sponsor = re.split(r"[.!?]", match.group(1), maxsplit=1)[0].strip(" ,:-")
    return sponsor or None


def _collect_break_pod(segments, start_index, heard):
    """Keep spots and the lines between them. Leave the show that follows the last spot."""
    block = []
    pending = []
    sponsor = None
    origin = float(segments[start_index]["start"])
    cursor = start_index
    while cursor < len(segments):
        current = segments[cursor]
        anchor = pending[-1] if pending else (block[-1] if block else None)
        previous_end = float(anchor["end"]) if anchor is not None else None
        if previous_end is not None and float(current["start"]) - previous_end > _BREAK_GAP:
            break
        if float(current["end"]) - origin > _BREAK_POD_SECONDS:
            break
        text = current.get("text") or ""
        norm = _norm(text)
        if any(phrase in norm for phrase in heard):
            break
        if _SHOW_RETURN.search(text) or _show_resumes(text):
            break
        if _looks_like_spot(text):
            block.extend(pending)
            block.append(current)
            pending = []
            sponsor = _pod_sponsor(text) or sponsor
        else:
            pending.append(current)
            sponsor = _pod_sponsor(text) or sponsor
        cursor += 1
    previous_text = block[-1].get("text") if block else ""
    for segment in pending:
        text = segment.get("text") or ""
        gap = float(segment["start"]) - float(block[-1]["end"]) if block else 0
        continues_read = _is_disclaimer(text) or (sponsor and _spot_continues(text, sponsor))
        continues_sentence = (
            block
            and gap <= 1.5
            and _sentence_stays_open(previous_text)
            and not _SHOW_RETURN.search(text)
            and not _show_resumes(text)
        )
        if continues_read or continues_sentence:
            block.append(segment)
            previous_text = text
            continue
        break
    return block


def _break_pod_candidates(segments):
    """Seed one break: the paid spots, the disclaimer, and a house promo still inside that break."""
    candidates = []
    for index, segment in enumerate(segments):
        if not _BREAK_CUE.search(segment.get("text") or ""):
            continue
        start_index = _break_pod_start(segments, index)
        if start_index is None:
            continue
        heard = _show_ident_phrases(segments[:start_index])
        block = _collect_break_pod(segments, start_index, heard)
        if not block:
            continue
        quote = _norm(block[0].get("text"))
        if len(quote) < _MIN_QUOTE_CHARS:
            continue
        start = float(block[0]["start"])
        cue_end = float(segment["end"])
        first_after_cue = index + 1 < len(segments) and segments[index + 1] is block[0]
        if first_after_cue and start - cue_end > 1:
            start = cue_end
        candidates.append({
            "start": start,
            "end": float(block[-1]["end"]),
            "quote": quote,
        })
    return candidates


def _pod_is_commercial(block):
    text = " ".join(segment.get("text") or "" for segment in block)
    return bool(
        _MESSAGE_INTRO.search(text)
        or _COMMERCIAL_CTA.search(text)
        or _STRONG_SPONSOR_CUE.search(text)
        or re.search(
            r"\b(?:for your consideration|tickets at|subscribe now|app store)\b",
            text,
            re.IGNORECASE,
        )
    )


def _commercial_break_pods(segments):
    """Breaks that contain a real spot, kept whole even when the model calls the tail a house promo."""
    pods = []
    for candidate in _break_pod_candidates(segments):
        covered = [
            segment for segment in segments
            if float(segment["end"]) > candidate["start"] and float(segment["start"]) < candidate["end"]
        ]
        if _pod_is_commercial(covered):
            pods.append((candidate["start"], candidate["end"]))
    return merge_spans(pods)


def _with_break_pods(segments, spans):
    return merge_spans(list(spans or []) + _commercial_break_pods(segments))


def _cover_commercial_pods(segments, span):
    """A cut that touches a break keeps the disclaimer and house promo in that break."""
    start, end = float(span[0]), float(span[1])
    for pod_start, pod_end in _commercial_break_pods(segments):
        if end <= pod_start or start >= pod_end:
            continue
        if start < pod_start:
            start = pod_start
        end = max(end, pod_end)
    return (start, end)


def _signoff_pod_candidates(segments):
    """Seed the speech that follows the host's goodbye."""
    candidates = []
    for index, segment in enumerate(segments):
        if not _SIGN_OFF.search(segment.get("text") or ""):
            continue
        if index + 1 >= len(segments):
            continue
        nxt = segments[index + 1]
        if float(nxt["start"]) - float(segment["end"]) > 12:
            continue
        block = []
        cursor = index + 1
        origin = float(nxt["start"])
        while cursor < len(segments):
            current = segments[cursor]
            if block and float(current["start"]) - float(block[-1]["end"]) > _POD_GAP:
                break
            if float(current["end"]) - origin > 180:
                break
            text = current.get("text") or ""
            if _SHOW_RETURN.search(text):
                break
            if block and _SIGN_OFF.search(text) and not _STRONG_SPONSOR_CUE.search(text):
                break
            block.append(current)
            cursor += 1
        if not block:
            continue
        quote = _norm(block[0].get("text"))
        if len(quote) < _MIN_QUOTE_CHARS:
            continue
        candidates.append({
            "start": float(block[0]["start"]),
            "end": float(block[-1]["end"]),
            "quote": quote,
        })
    return candidates


def _opening_block_candidates(segments, min_gap=5, max_seconds=MAX_MODEL_SPAN_SECONDS):
    """Seed a self-contained preroll block before a transcript gap."""
    if not segments or float(segments[0]["start"]) > 1:
        return []
    block = [segments[0]]
    for segment in segments[1:]:
        gap = float(segment["start"]) - float(block[-1]["end"])
        if gap >= min_gap:
            break
        block.append(segment)
    start = float(block[0]["start"])
    end = float(block[-1]["end"])
    if len(block) == len(segments) or end <= start or end - start > max_seconds:
        return []
    quote = _norm(block[0].get("text"))
    block_text = " ".join(_norm(item.get("text")) for item in block)
    if len(quote) < _MIN_QUOTE_CHARS or not _OPENING_COMMERCIAL_CUE.search(block_text):
        return []
    return [{"start": start, "end": end, "quote": quote}]


def _post_ident_candidates(segments, max_seconds=MAX_MODEL_SPAN_SECONDS):
    """Seed the produced spot that starts after the show title sting."""
    candidates = []
    for index, segment in enumerate(segments):
        if not re.search(r"\byou(?:'re| are) listening to\b", _norm(segment.get("text"))):
            continue
        rest = segments[index + 1:]
        if not rest:
            continue
        if float(rest[0]["start"]) - float(segment["end"]) > 15:
            continue
        block = [rest[0]]
        for later in rest[1:]:
            gap = float(later["start"]) - float(block[-1]["end"])
            if gap >= 1.0:
                break
            block.append(later)
        start = float(block[0]["start"])
        end = float(block[-1]["end"])
        if end <= start or end - start > max_seconds:
            continue
        block_text = " ".join(_norm(item.get("text")) for item in block)
        quote = _norm(block[0].get("text"))
        if len(quote) < _MIN_QUOTE_CHARS or not _COMMERCIAL_CTA.search(block_text):
            continue
        candidates.append({"start": start, "end": end, "quote": quote})
    return candidates


def _candidate_context(segments, candidate, padding=15):
    return _segments_between(
        segments,
        float(candidate["start"]) - padding,
        float(candidate["end"]) + padding,
    )


def _deterministic_paid_fallback(context, candidate):
    """Keep transcript-grounded commercial seeds when model verification fails."""
    candidate_text = _candidate_span_text(context, candidate["start"], candidate["end"])
    # "Show Name is sponsored by" is only a seed. Auto-keep the older explicit
    # introductions, so a news line that happens to say "is sponsored by" stays.
    explicit = _STRICT_SPONSOR_CUE.search(candidate_text)
    commercial = _COMMERCIAL_CTA.search(candidate_text) and (
        _COMMERCIAL_PITCH.search(candidate_text) or _repeated_brand_token(candidate_text)
    )
    branded = bool(candidate.get("branded_preroll") and candidate.get("sponsor"))
    offered = bool(candidate.get("offer_read") and (_OFFER_CUE.search(candidate_text) or _COMMERCIAL_CTA.search(candidate_text)))
    message = bool(candidate.get("message_read") and _MESSAGE_INTRO.search(candidate_text))
    grounded = explicit or commercial or branded or offered or message
    trailer = (explicit or message) and _trailer_signoff_only(candidate_text)
    if not grounded or (_FALLBACK_EXCLUSION.search(candidate_text) and not trailer):
        return None
    sponsor = candidate.get("sponsor") or _fallback_sponsor(candidate_text, candidate_text)
    if not sponsor:
        return None
    evidence = _norm(explicit.group(0) if explicit else candidate["quote"])
    return {
        "start": candidate["start"],
        "end": candidate["end"],
        "quote": candidate["quote"],
        "sponsor": sponsor,
        "sponsor_key": _sponsor_key(sponsor),
        "evidence": evidence,
        "deterministic_fallback": True,
    }


def _verified_paid_has_commercial_grounding(context, candidate):
    candidate_text = _candidate_span_text(context, candidate["start"], candidate["end"])
    return bool(
        re.search(r"\b(?:paid )?sponsors?(?:ed|hip)?\b|\bbrought to (?:us|you)(?: in part)? by\b", candidate_text)
        or _COMMERCIAL_CTA.search(candidate_text)
    )


def _show_prefix(segments):
    """True when this stretch has no sponsor offer in it."""
    text = " ".join(segment.get("text") or "" for segment in segments)
    if _OFFER_CUE.search(text) or _is_closing_line(text) or _STRONG_SPONSOR_CUE.search(text):
        return False
    if re.search(
        r"\b(?:this message comes from|brought to you by|stay tuned for the following)\b",
        text,
        re.IGNORECASE,
    ):
        return False
    return _tagline_brand(segments, period=True) is None


def _message_body_start(covered):
    """Move past host talk that was pulled in ahead of the sponsor intro."""
    prefix = []
    for segment in covered:
        text = segment.get("text") or ""
        match = _MESSAGE_INTRO.search(text)
        if match is None:
            prefix.append(segment)
            continue
        if match.start() > 0:
            prefix.append({"text": text[:match.start()]})
        if not prefix or not _show_prefix(prefix):
            return None
        duration = float(segment["end"]) - float(segment["start"])
        fraction = match.start() / len(text) if text else 0
        return float(segment["start"]) + duration * fraction
    return None


def _without_host_suffix(kept):
    """Drop the host once the sponsor's offer has already been said."""
    if not kept:
        return kept
    brand = _tagline_brand(kept) or ""
    last_ad = None
    for index, segment in enumerate(kept):
        if _spot_continues(segment.get("text") or "", brand):
            last_ad = index
    if last_ad is None or last_ad == len(kept) - 1:
        return kept
    offered = any(
        _COMMERCIAL_CTA.search(kept[index].get("text") or "")
        for index in range(last_ad + 1)
    )
    if not offered:
        return kept
    return kept[:last_ad + 1]


def _finish_break(segments, span, pause=8):
    """Drop a show tease before a long pause, and the news that follows an offer."""
    covered = [
        segment for segment in segments
        if float(segment["end"]) > span[0] and float(segment["start"]) < span[1]
    ]
    if not covered:
        return _cover_commercial_pods(segments, span)
    start = float(span[0])
    intro = _message_body_start(covered)
    if intro is not None:
        start = max(start, intro)
    prefix = []
    for previous, nxt in zip(covered, covered[1:]):
        prefix.append(previous)
        if float(nxt["start"]) - float(previous["end"]) > pause and _show_prefix(prefix):
            start = float(nxt["start"])
            prefix = []
    kept = []
    for segment in covered:
        if float(segment["end"]) <= start + 0.05:
            continue
        if _SHOW_RETURN.search(segment.get("text") or ""):
            break
        kept.append(segment)
    if not kept:
        return _cover_commercial_pods(segments, span)
    kept = _without_host_suffix(kept)
    end = float(kept[-1]["end"])
    last_offer = None
    for index, segment in enumerate(kept):
        text = segment.get("text") or ""
        if _is_closing_line(text) or _COMMERCIAL_CTA.search(text):
            last_offer = index
    if last_offer is not None:
        brand = _tagline_brand(kept, period=True)
        extend = last_offer
        for index in range(last_offer + 1, len(kept)):
            text = kept[index].get("text") or ""
            if (brand and brand in _norm(text)) or _spot_continues(text, brand):
                extend = index
        end = float(kept[extend]["end"])
    end = min(float(span[1]), end)
    if end <= start:
        return _cover_commercial_pods(segments, span)
    return _cover_commercial_pods(segments, (start, end))


def finish_breaks(segments, spans):
    """Drop show talk that a later snap or neighbor walk pulled into a sponsor read."""
    return merge_spans(_finish_break(segments, span) for span in spans or [])


def _trim_after_commercial_close(segments, span):
    covered = [
        segment for segment in segments
        if float(segment["end"]) > span[0] and float(segment["start"]) < span[1]
    ]
    closing = [segment for segment in covered if _is_closing_line(segment.get("text"))]
    if not closing:
        return span
    end = min(float(span[1]), float(closing[-1]["end"]))
    sponsor = None
    for segment in covered:
        sponsor = _pod_sponsor(segment.get("text") or "") or sponsor
        if float(segment["start"]) + 0.05 < end:
            continue
        text = segment.get("text") or ""
        if float(segment["end"]) <= end + 0.05:
            continue
        if _is_disclaimer(text) or (sponsor and _spot_continues(text, sponsor)):
            end = min(float(span[1]), float(segment["end"]))
            continue
        break
    return (float(span[0]), end) if end > span[0] else span


def _expand_explicit_sponsor_read(segments, candidate, span):
    seed_text = _span_text(segments, candidate["start"], candidate["end"])
    if not _STRONG_SPONSOR_CUE.search(seed_text):
        return span
    anchor = _anchor_segment(segments, (candidate["start"], candidate["end"]))
    if anchor is None:
        return span
    index = segments.index(anchor)
    end = float(span[1])
    limit = float(anchor["start"]) + 120
    transition = re.compile(r"\b(?:back to|welcome back|let's get back|interview (?:continues|begins))\b", re.IGNORECASE)
    for later in segments[index + 1:]:
        start = float(later["start"])
        text = later.get("text") or ""
        if start - end > _POD_GAP:
            break
        if start >= limit or transition.search(text) or _NEW_SPONSOR.search(text):
            break
        if _trailer_signoff_only(text):
            end = max(end, float(later["end"]))
            break
        if _FALLBACK_EXCLUSION.search(text):
            break
        end = max(end, float(later["end"]))
        if _is_closing_line(text):
            break
    return (min(float(span[0]), float(anchor["start"])), end)


def _fallback_sponsor(candidate_text, context_text):
    match = _SPONSOR_AFTER_CUE.search(candidate_text)
    if match:
        sponsor = re.split(r"[.!?]", match.group(1), maxsplit=1)[0].strip(" ,:-")
        if sponsor:
            return sponsor
    for text in (candidate_text, context_text):
        match = _DOMAIN_SPONSOR.search(text)
        if match:
            sponsor = match.group(1)
            if sponsor.lower().startswith("drink") and len(sponsor) > 7:
                sponsor = sponsor[5:]
            return sponsor
    return None


def _repeated_brand_token(text):
    words = re.findall(r"\b[a-z][a-z0-9]{2,}\b", _norm(text))
    ignored = {"the", "and", "with", "that", "this", "your", "for", "from", "are", "you", "our"}
    counts = {}
    for word in words:
        if word not in ignored:
            counts[word] = counts.get(word, 0) + 1
    return any(count >= 2 for count in counts.values())


def _merge_discovery_candidates(candidates):
    merged = []
    for candidate in sorted(candidates, key=lambda item: (item["start"], item["end"])):
        duplicate = None
        for existing in merged:
            if candidate["quote"] == existing["quote"] and _overlaps(
                (candidate["start"], candidate["end"]),
                (existing["start"], existing["end"]),
            ):
                duplicate = existing
                break
        if duplicate is None:
            merged.append(dict(candidate))
        else:
            duplicate["start"] = min(duplicate["start"], candidate["start"])
            duplicate["end"] = max(duplicate["end"], candidate["end"])
            if len(candidate["quote"]) > len(duplicate["quote"]):
                duplicate["quote"] = candidate["quote"]
    return merged


def _is_sure_candidate(candidate):
    confidence = candidate.get("confidence")
    return confidence is not None and confidence >= SURE_AD_PROBABILITY


def _merge_verified_candidates(candidates):
    merged = []
    for candidate in sorted(candidates, key=lambda item: (item["start"], item["end"])):
        same_spot = (
            merged
            and _same_sponsor(candidate["sponsor_key"], merged[-1]["sponsor_key"])
            and candidate["start"] <= merged[-1]["end"] + 1
            and _is_sure_candidate(candidate) == _is_sure_candidate(merged[-1])
        )
        if same_spot:
            merged[-1]["start"] = min(merged[-1]["start"], candidate["start"])
            merged[-1]["end"] = max(merged[-1]["end"], candidate["end"])
            # A union is only as sure as its less sure part.
            known = [
                value for value in (
                    merged[-1].get("confidence"),
                    candidate.get("confidence"),
                )
                if value is not None
            ]
            if known:
                merged[-1]["confidence"] = min(known)
            continue
        merged.append(dict(candidate))
    return merged


def _message_sponsor(text):
    match = _MESSAGE_SPONSOR.search(text or "")
    if match is None:
        return None
    name = re.split(r"\s+(?:a|an|the)\s+|[.!?]", match.group(1), maxsplit=1)[0]
    name = name.strip(" ,:-")
    if len(name) < 2:
        return None
    return name


def _spot_continues(text, sponsor):
    """A line after the offer that still belongs to the same sponsor read."""
    if _MESSAGE_INTRO.search(text) or _ad_line(text) or _is_closing_line(text):
        return True
    if re.search(
        r"\b(?:fdic|finra|sipc|terms and conditions|conditions apply|member finra|investment products)\b",
        text,
        re.IGNORECASE,
    ):
        return True
    key = _sponsor_key(sponsor or "")
    if not key:
        return False
    compact = re.sub(r"[^a-z0-9]", "", _norm(text))
    return key in compact


def _message_candidates(segments):
    """Seed each produced sponsor intro as its own spot, including the pitch."""
    candidates = []
    for index, segment in enumerate(segments):
        text = segment.get("text") or ""
        if not _MESSAGE_INTRO.search(text):
            continue
        sponsor = _message_sponsor(text)
        block = [segment]
        saw_offer = False
        for later in segments[index + 1:]:
            if float(later["start"]) - float(block[-1]["end"]) > 2.2:
                break
            later_text = later.get("text") or ""
            if _MESSAGE_INTRO.search(later_text) or _stop_break(later_text):
                break
            if saw_offer and not _spot_continues(later_text, sponsor):
                break
            block.append(later)
            if _COMMERCIAL_CTA.search(later_text):
                saw_offer = True
        candidates.append({
            "start": float(block[0]["start"]),
            "end": float(block[-1]["end"]),
            "quote": _norm(text),
            "sponsor": sponsor,
            "message_read": True,
        })
    return candidates


def _code_url_candidates(segments):
    """Seed a host-read that offers a code or a discount, which the model often skips."""
    candidates = []
    for index, segment in enumerate(segments):
        text = segment.get("text") or ""
        if not _OFFER_CUE.search(text):
            continue
        block = _contiguous_block(segments, index, max_seconds=90)
        if not block:
            continue
        candidates.append({
            "start": float(block[0]["start"]),
            "end": float(block[-1]["end"]),
            "quote": _norm(text),
            "offer_read": True,
        })
    return candidates


def _branded_preroll_candidates(segments):
    """Seed a short opening spot that signs off with a brand heard earlier in the spot."""
    if not segments or float(segments[0]["start"]) > 1:
        return []
    block = [segments[0]]
    for segment in segments[1:]:
        gap = float(segment["start"]) - float(block[-1]["end"])
        if gap >= 2.0 or float(segment["end"]) - float(block[0]["start"]) > 45:
            break
        block.append(segment)
    if len(block) == len(segments):
        return []
    brand = _tagline_brand(block)
    if not brand:
        return []
    return [{
        "start": float(block[0]["start"]),
        "end": float(block[-1]["end"]),
        "quote": _norm(block[0].get("text")),
        "sponsor": brand,
        "branded_preroll": True,
    }]


def _contiguous_block(segments, index, max_seconds):
    origin = float(segments[index]["start"])
    block = [segments[index]]
    cursor = index
    while cursor > 0:
        previous = segments[cursor - 1]
        if origin - float(previous["start"]) > max_seconds:
            break
        if float(segments[cursor]["start"]) - float(previous["end"]) > 1.5:
            break
        if _stop_break(previous.get("text") or "") or _norm(previous.get("text")).endswith("?"):
            break
        block.insert(0, previous)
        cursor -= 1
    cursor = index
    while cursor + 1 < len(segments):
        nxt = segments[cursor + 1]
        if float(nxt["end"]) - origin > max_seconds:
            break
        if float(nxt["start"]) - float(segments[cursor]["end"]) > 1.5:
            break
        text = nxt.get("text") or ""
        if _stop_break(text) or not _ad_line(text):
            break
        block.append(nxt)
        cursor += 1
    return block


def _ad_line(text):
    return bool(_OFFER_CUE.search(text) or _NEIGHBOR_CUE.search(text) or _COMMERCIAL_CTA.search(text))


def _tagline_brand(segments, signoff_segments=None, period=False):
    """A brand sign-off: a capitalized word that opens a short line and was already said."""
    counts = {}
    for segment in segments:
        for token in re.findall(r"[A-Za-z][A-Za-z0-9]{5,}", segment.get("text") or ""):
            key = token.lower()
            if key not in _COMMON_BRAND_WORDS:
                counts[key] = counts.get(key, 0) + 1
    signoffs = []
    for segment in signoff_segments if signoff_segments is not None else segments:
        raw = segment.get("text") or ""
        keys = []
        for token in re.findall(r"[A-Za-z][A-Za-z0-9]{5,}", raw):
            key = token.lower()
            if key not in _COMMON_BRAND_WORDS:
                keys.append((key, token[:1].isupper()))
        if not (len(_norm(raw)) <= 60 and keys and keys[0][1]):
            continue
        if period:
            stripped = raw.strip()
            token = re.match(r"[A-Za-z][A-Za-z0-9]{5,}", stripped)
            if token is None or stripped[token.end():token.end() + 1] not in ".!":
                continue
        signoffs.append(keys[0][0])
    for key in signoffs:
        if counts.get(key, 0) >= 2:
            return key
    return None


def _stop_break(text):
    return bool(_FALLBACK_EXCLUSION.search(text) or _SHOW_RETURN.search(text))


def cover_neighboring_spots(segments, spans, max_gap=2.2, max_reach=90):
    """Extend a verified spot across the other spots in the same break."""
    covered = []
    for start, end in spans or []:
        covered.append(_cover_one_break(segments, float(start), float(end), max_gap, max_reach))
    return merge_spans(covered)


def _cover_one_break(segments, start, end, max_gap, max_reach):
    changed = True
    while changed:
        changed = False
        origin = [
            segment for segment in segments
            if float(segment["end"]) > start and float(segment["start"]) < end
        ]
        forward = _break_chain(segments, end, max_gap, max_reach, start, 1, origin)
        if forward > end + 0.05:
            end = forward
            changed = True
        backward = _break_chain(segments, start, max_gap, max_reach, end, -1, origin)
        if backward < start - 0.05:
            start = backward
            changed = True
    return (start, end)


def _break_chain(segments, edge, max_gap, max_reach, origin, direction, origin_segments):
    chain = []
    previous_edge = edge
    ordered = segments if direction == 1 else reversed(segments)
    for segment in ordered:
        seg_start = float(segment["start"])
        seg_end = float(segment["end"])
        if direction == 1:
            if seg_end <= edge + 0.05:
                continue
            gap = seg_start - previous_edge
            reached = seg_end - origin
        else:
            if seg_start >= edge - 0.05:
                continue
            gap = previous_edge - seg_end
            reached = origin - seg_start
        if gap > max_gap or reached > max_reach or _stop_break(segment.get("text") or ""):
            break
        chain.append(segment)
        previous_edge = seg_end if direction == 1 else seg_start
    if not chain:
        return edge
    counted = list(origin_segments) + chain
    brand = _tagline_brand(counted, signoff_segments=chain)
    last_keep = None
    for segment in chain:
        text = segment.get("text") or ""
        branded = bool(brand and brand in _norm(text))
        if _NEIGHBOR_CUE.search(text) or branded:
            last_keep = segment
    if last_keep is None:
        return edge
    return float(last_keep["end"] if direction == 1 else last_keep["start"])


def with_show_trim(spans, duration, skip_first=0, skip_last=0):
    """Union the show's saved edge trim with the detected ad spans."""
    duration = float(duration or 0)
    extra = []
    skip_first = float(skip_first or 0)
    skip_last = float(skip_last or 0)
    if duration > 0 and skip_first > 0:
        extra.append((0.0, min(skip_first, duration)))
    if duration > 0 and skip_last > 0:
        extra.append((max(0.0, duration - skip_last), duration))
    return merge_spans(list(spans or []) + extra)


def edge_ad_seconds(spans, duration):
    """Return the leading and trailing ad blocks that touch the ends of the episode."""
    duration = float(duration or 0)
    ordered = merge_spans(spans or [], max_gap=1.5)
    lead = 0.0
    if ordered and ordered[0][0] <= 1.5:
        lead = min(ordered[0][1], duration)
    tail = 0.0
    if ordered and duration > 0 and ordered[-1][1] >= duration - 1.5:
        tail = max(0.0, duration - ordered[-1][0])
    return lead, tail


def measure_trim(episodes):
    """Choose a trim that every sampled episode can bear.

    The opening trim stays 0 when any episode begins with the show. The same
    rule applies to the closing trim.
    """
    usable = [episode for episode in episodes if episode.get("spans") is not None]
    if len(usable) < 2:
        raise ValueError("Need at least two measured episodes")
    leads = []
    tails = []
    for episode in usable:
        lead, tail = edge_ad_seconds(episode.get("spans") or [], episode.get("duration") or 0)
        leads.append(lead)
        tails.append(tail)
    return {
        "skip_first": int(math.floor(min(leads) + 1e-6)),
        "skip_last": int(math.floor(min(tails) + 1e-6)),
    }



def choose_cut_spans(phrase_spans, model_spans, chapter_spans):
    chapters = merge_spans(chapter_spans)
    if model_spans is None:
        return merge_spans(list(chapters) + list(phrase_spans or []))
    return merge_spans(list(chapters) + list(model_spans))


def tighten_spans(audio, spans, search_seconds=3.0):
    search_ms = int(search_seconds * 1000)
    tightened = []
    for start, end in spans:
        start_ms = int(round(float(start) * 1000))
        end_ms = int(round(float(end) * 1000))
        new_start = _snap_edge(audio, start_ms, search_ms)
        new_end = _snap_edge(audio, end_ms, search_ms)
        if new_end - new_start < 300:
            tightened.append((float(start), float(end)))
        else:
            tightened.append((new_start / 1000, new_end / 1000))
    return merge_spans(tightened)


def merge_spans(spans, max_gap=0):
    ordered = sorted((float(start), float(end)) for start, end in spans if end > start)
    if not ordered:
        return []
    merged = [list(ordered[0])]
    for start, end in ordered[1:]:
        if _spans_join(start, merged[-1][1], max_gap):
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(start, end) for start, end in merged]


def _format_transcript(window):
    lines = []
    for segment in window:
        text = (segment.get("text") or "").strip()
        lines.append(f"[{float(segment['start']):.1f}-{float(segment['end']):.1f}] {text}")
    return "\n".join(lines)


_CLOSING_WORDS = ("again", "slash", ".com", "dot com", "code", "credit", "ship", "free", "gift", "subscription")
_NEW_SPONSOR = re.compile(
    r"\b(brought to (?:us|you)(?: in part)? by|acknowledge our sponsor|this (?:episode|podcast) is sponsored)\b",
    re.IGNORECASE,
)
_END_WINDOW_SECONDS = 100
_FOLLOW_UPS = 3


def _format_plain(window):
    lines = []
    for index, segment in enumerate(window, start=1):
        lines.append(f"{index}. {(segment.get('text') or '').strip()}")
    return "\n".join(lines)


def _bound_candidate(segments, candidate, candidates, complete):
    seed = (candidate["start"], candidate["end"])
    seeds = [(item["start"], item["end"]) for item in candidates]
    start = _locate_start(segments, candidate, seeds, complete)
    if start is None:
        return [seed]
    end = _locate_end(segments, start, candidate, complete)
    if end is None:
        return [seed]
    span = (float(start["start"]), float(end["end"]))
    span = _clip_at_sponsor_changes(span, candidate, candidates)
    if span[1] <= span[0] or not _overlaps(span, seed):
        return [seed]
    if span[1] - span[0] > MAX_MODEL_SPAN_SECONDS:
        return [seed]
    return [span]


def _bound_seed(segments, seed, seeds, complete):
    """Compatibility wrapper for older callers; production uses verified candidates."""
    candidate = {
        "start": seed[0], "end": seed[1], "sponsor": "verified sponsor",
        "sponsor_key": "verified sponsor", "evidence": "verified sponsor evidence",
    }
    candidates = [
        dict(candidate, start=other[0], end=other[1]) for other in seeds
    ]
    return _bound_candidate(segments, candidate, candidates, complete)


def _locate_start(segments, candidate, seeds, complete):
    seed = (candidate["start"], candidate["end"])
    anchor = _anchor_segment(segments, seed)
    if anchor is None:
        return None
    narrow = _segments_between(segments, float(anchor["start"]) - 40, float(anchor["end"]) + 5)
    wide = _segments_between(segments, float(anchor["start"]) - 110, float(anchor["end"]) + 12)
    narrow_seg = _chosen_grounded_segment(
        narrow,
        _complete(complete, build_narrow_start_prompt(narrow, candidate["sponsor"], candidate["evidence"])).text,
        "start_line",
        candidate["sponsor"],
    ) if narrow else None
    anchor_line = _line_number_of(wide, anchor) if wide else None
    wide_seg = None
    if wide and anchor_line is not None:
        wide_seg = _chosen_grounded_segment(
            wide,
            _complete(complete, build_wide_start_prompt(
                wide, anchor_line, candidate["sponsor"], candidate["evidence"]
            )).text,
            "start_line",
            candidate["sponsor"],
        )
    chosen = _pick_start(anchor, narrow_seg, wide_seg, seed, seeds)
    return _recover_structural_edge_gap(segments, chosen, candidate, seeds)


def _signoff_line(text):
    raw = text or ""
    norm = _norm(raw)
    return bool(
        _SIGN_OFF.search(raw)
        or _FALLBACK_EXCLUSION.search(norm)
        or re.search(
            r"\b(?:thank you(?:\W+\w+){0,3}\W+for listening|thank you for (?:your )?interest|"
            r"last but (?:certainly )?not least|that's all for this episode)\b",
            norm,
        )
    )


def _closing_follows_signoff(segments, index):
    """The host can keep talking after the goodbye. The paid read still follows that close."""
    cursor = index - 1
    steps = 0
    while cursor >= 0 and steps < 4:
        text = segments[cursor].get("text") or ""
        if _looks_like_spot(text):
            return False
        if _signoff_line(text):
            return True
        if cursor > 0 and float(segments[cursor]["start"]) - float(segments[cursor - 1]["end"]) > _POD_GAP:
            return False
        cursor -= 1
        steps += 1
    return False


def _recover_structural_edge_gap(segments, chosen, candidate, seeds, min_gap=5, max_gap=60):
    """Recover an omitted produced-ad lead only with strong edge structure.

    Whisper can omit most of a produced commercial at the very start or end of
    an episode.  Never bridge an interior gap.  At an edge, require both
    transcript-grounded commercial evidence in the candidate and either an
    immediately preceding verified opening ad or an explicit closing/outro.
    """
    try:
        index = segments.index(chosen)
    except ValueError:
        return chosen
    if index == 0:
        return chosen
    previous = segments[index - 1]
    previous_end = float(previous["end"])
    chosen_start = float(chosen["start"])
    gap = chosen_start - previous_end
    if not min_gap <= gap <= max_gap:
        return chosen
    episode_end = max(float(segment["end"]) for segment in segments)
    at_opening = previous_end <= 90
    at_closing = episode_end - chosen_start <= 90
    if not (at_opening or at_closing):
        return chosen
    candidate_text = _candidate_span_text(
        segments, candidate["start"], candidate["end"]
    )
    if not (_COMMERCIAL_CTA.search(candidate_text) or _OPENING_COMMERCIAL_CUE.search(candidate_text)):
        return chosen
    prior_verified_ad = at_opening and any(
        abs(float(end) - previous_end) <= 2
        and not (float(start) == float(candidate["start"]) and float(end) == float(candidate["end"]))
        for start, end in seeds
    )
    explicit_outro = at_closing and _closing_follows_signoff(segments, index)
    if not (prior_verified_ad or explicit_outro):
        return chosen
    return {
        "start": previous_end,
        "end": float(chosen["end"]),
        "text": chosen.get("text") or "",
    }


def _locate_end(segments, start, candidate, complete):
    window = _segments_between(segments, float(start["start"]) - 0.05, float(start["start"]) + _END_WINDOW_SECONDS)
    if not window:
        return None
    chosen = _chosen_grounded_segment(
        window,
        _complete(complete, build_end_prompt(window, candidate["sponsor"], candidate["evidence"])).text,
        "end_line",
        candidate["sponsor"],
    )
    if chosen is None:
        return None
    return _extend_closing(segments, _retreat_to_closing(window, chosen), candidate, complete)


def _extend_closing(segments, end, candidate, complete):
    for _ in range(_FOLLOW_UPS):
        later = [segment for segment in segments if float(segment["start"]) >= float(end["start"]) - 0.05]
        window = later[:3]
        if len(window) < 2:
            return end
        chosen = _chosen_grounded_segment(
            window,
            _complete(complete, build_end_prompt(window, candidate["sponsor"], candidate["evidence"])).text,
            "end_line",
            candidate["sponsor"],
        )
        if chosen is None or chosen not in window:
            return end
        limit = window.index(chosen)
        picked = None
        for index in range(1, limit + 1):
            if _is_closing_line(window[index].get("text")):
                picked = window[index]
        if picked is None:
            return end
        end = picked
    return end


def _retreat_to_closing(window, chosen):
    if _is_closing_line(chosen.get("text")):
        return chosen
    index = window.index(chosen)
    for earlier in range(index - 1, -1, -1):
        if _is_closing_line(window[earlier].get("text")):
            return window[earlier]
    return chosen


def _split_new_sponsors(segments, span):
    covered = [
        segment for segment in segments
        if float(segment["end"]) > span[0] + 0.5 and float(segment["start"]) < span[1]
    ]
    pieces = []
    current = span[0]
    for segment in covered[1:]:
        if not _NEW_SPONSOR.search(segment.get("text") or ""):
            continue
        boundary = float(segment["start"])
        if boundary > current:
            pieces.append((current, boundary))
        current = boundary
    if span[1] > current:
        pieces.append((current, span[1]))
    return pieces or [span]


def _clip_at_sponsor_changes(span, candidate, candidates):
    start, end = span
    for other in candidates:
        if other is candidate or _same_sponsor(other["sponsor_key"], candidate["sponsor_key"]):
            continue
        if other["end"] <= candidate["start"]:
            start = max(start, other["end"])
        elif other["start"] >= candidate["end"]:
            end = min(end, other["start"])
        elif other["start"] < candidate["start"]:
            start = max(start, other["end"])
        else:
            end = min(end, other["start"])
    return start, end


def _pick_start(anchor, narrow, wide, seed, seeds):
    chosen = anchor
    for segment in (wide, narrow):
        if segment is None:
            continue
        if float(segment["start"]) > float(anchor["start"]) + 1:
            continue
        if float(anchor["start"]) - float(segment["start"]) > 110:
            continue
        if _overlaps_other(segment, seed, seeds):
            continue
        if float(segment["start"]) < float(chosen["start"]):
            chosen = segment
    return chosen


def _overlaps_other(segment, seed, seeds):
    span = (float(segment["start"]), float(segment["end"]))
    for other in seeds:
        if _overlaps(other, seed):
            continue
        if _overlaps(span, other):
            return True
    return False


def _anchor_segment(segments, seed):
    for segment in segments:
        if float(segment["end"]) > seed[0] and float(segment["start"]) < seed[1]:
            return segment
    return None


def _segments_between(segments, start, end):
    return [
        segment
        for segment in segments
        if start <= float(segment["start"]) < end
    ]


def _chosen_segment(window, response, key):
    index = _line_index(_load_json_object(response).get(key), len(window))
    if index is None:
        return None
    return window[index]


def _chosen_grounded_segment(window, response, key, expected_sponsor):
    payload = _load_json_object(response)
    if not _same_sponsor(payload.get("sponsor"), expected_sponsor):
        return None
    index = _line_index(payload.get(key), len(window))
    if index is None:
        return None
    evidence = _norm(payload.get("evidence_quote"))
    line = _norm(window[index].get("text"))
    if len(evidence) < _MIN_QUOTE_CHARS or evidence not in line:
        return None
    return window[index]


def _line_number_of(window, segment):
    for index, candidate in enumerate(window, start=1):
        if candidate is segment:
            return index
    return None


def _window_key(window):
    return tuple(
        (float(item["start"]), float(item["end"]), item.get("text") or "")
        for item in window
    )


def _sponsor_key(sponsor):
    return re.sub(r"[^a-z0-9]+", "", _norm(sponsor))


def _same_sponsor(left, right):
    left_key = _sponsor_key(left)
    right_key = _sponsor_key(right)
    if not left_key or not right_key:
        return False
    return left_key == right_key or (
        min(len(left_key), len(right_key)) >= 4
        and (left_key in right_key or right_key in left_key)
    )


def _is_closing_line(text):
    norm = _norm(text)
    for word in _CLOSING_WORDS:
        if word.startswith(".") or " " in word:
            if word in norm:
                return True
            continue
        if re.search(rf"(?<![a-z0-9-]){re.escape(word)}(?![a-z0-9-])", norm):
            return True
    return False


def _line_index(value, count):
    number = _number(value)
    if number is None:
        return None
    line = int(number)
    if line != number or line < 1 or line > count:
        return None
    return line - 1


def _spans_join(start, previous_end, max_gap):
    if max_gap > 0:
        return start <= previous_end + max_gap
    return start <= previous_end - 1


def _overlaps(left, right):
    return left[0] < right[1] and right[0] < left[1]


def _quote_in_order(quote, text):
    parts = [part.strip() for part in re.split(r"[.!?]+", quote) if len(part.strip()) >= _MIN_QUOTE_CHARS]
    if not parts:
        return quote in text
    cursor = 0
    for part in parts:
        index = text.find(part, cursor)
        if index == -1:
            return False
        cursor = index + len(part)
    return True


def _span_text(window, start, end):
    parts = []
    for segment in window:
        seg_start = float(segment["start"])
        seg_end = float(segment["end"])
        if seg_end >= start - 2 and seg_start <= end + 2:
            parts.append(segment.get("text") or "")
    return _norm(" ".join(parts))


def _candidate_span_text(window, start, end):
    """Text from segments truly overlapping a candidate, without padding."""
    return _norm(" ".join(
        segment.get("text") or ""
        for segment in window
        if float(segment["end"]) > float(start)
        and float(segment["start"]) < float(end)
    ))


def _load_json_object(response):
    text = response or ""
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return {}
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return {}


def _ads_from_truncated_json(response):
    ads = []
    pattern = re.compile(
        r'"start"\s*:\s*(?P<start>[0-9.]+)\s*,\s*"end"\s*:\s*(?P<end>[0-9.]+)\s*,\s*"quote"\s*:\s*"(?P<quote>.*)',
        re.DOTALL,
    )
    for match in pattern.finditer(response or ""):
        quote = match.group("quote")
        closing = quote.find('"')
        if closing != -1:
            quote = quote[:closing]
        ads.append({
            "start": match.group("start"),
            "end": match.group("end"),
            "quote": quote,
        })
    return ads


def _first_sentence(quote):
    sentence = re.split(r"[.!?]", quote, maxsplit=1)[0].strip()
    if len(sentence) < _MIN_QUOTE_CHARS:
        return quote
    return sentence


def _cover_quote(window, start, end, quote):
    parts = [part.strip() for part in re.split(r"[.!?]+", quote) if len(part.strip()) >= _MIN_QUOTE_CHARS]
    if len(parts) < 2:
        return start, end
    pieces = []
    cursor = 0
    blob_parts = []
    for segment in window:
        text = _norm(segment.get("text"))
        if not text:
            continue
        begin = cursor
        blob_parts.append(text)
        cursor += len(text) + 1
        pieces.append((begin, cursor, float(segment["start"]), float(segment["end"])))
    blob = " ".join(blob_parts)
    position = 0
    located = []
    for part in parts:
        index = blob.find(part, position)
        if index == -1:
            break
        located.append((index, index + len(part)))
        position = index + len(part)
    if len(located) < 2:
        return start, end
    covered_start = None
    covered_end = None
    first_index = located[0][0]
    last_index = located[-1][1] - 1
    for begin, finish, seg_start, seg_end in pieces:
        if covered_start is None and begin <= first_index < finish:
            covered_start = seg_start
        if begin <= last_index < finish:
            covered_end = seg_end
    if covered_start is None or covered_end is None or covered_end <= covered_start:
        return start, end
    if covered_end - covered_start > MAX_MODEL_SPAN_SECONDS:
        return start, end
    if covered_end <= start or covered_start >= end:
        return start, end
    return covered_start, covered_end


def _time(chapter, *keys):
    for key in keys:
        if key in chapter:
            return _number(chapter.get(key))
    return None


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _norm(text):
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def _snap_edge(audio, edge_ms, search_ms, frame_ms=100):
    candidates = _edge_candidates(audio, edge_ms, search_ms, frame_ms)
    if not candidates:
        return edge_ms
    return min(candidates, key=lambda mark: (abs(mark - edge_ms), mark))


def _edge_candidates(audio, edge_ms, search_ms, frame_ms):
    duration = len(audio)
    lo = max(0, edge_ms - search_ms)
    hi = min(duration, edge_ms + search_ms)
    frames = []
    cursor = lo
    while cursor + frame_ms <= hi:
        frames.append((cursor, _dbfs(audio[cursor:cursor + frame_ms])))
        cursor += frame_ms
    candidates = []
    for index, (mark, level) in enumerate(frames):
        if not math.isfinite(level) or level < -40:
            candidates.append(mark)
            candidates.append(min(duration, mark + frame_ms))
        if index + 1 < len(frames):
            if _loudness_jump(level, frames[index + 1][1]) >= 8:
                candidates.append(frames[index + 1][0])
    return [
        mark for mark in candidates
        if 0 <= mark <= duration and abs(mark - edge_ms) <= search_ms
    ]


def _dbfs(piece):
    if len(piece) == 0:
        return 0.0
    level = piece.dBFS
    if level is None or level == float("-inf"):
        return float("-inf")
    return level


def _loudness_jump(left, right):
    left_finite = math.isfinite(left)
    right_finite = math.isfinite(right)
    if left_finite and right_finite:
        return abs(left - right)
    if left_finite != right_finite:
        return 90.0
    return 0.0
