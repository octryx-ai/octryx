from __future__ import annotations

_RULES = {
    "quantity_basis": (
        "Recheck each number against the exact cited passage. State which values were measured and "
        "which were estimated. A rounded measurement is still a measurement. Preserve the unit, subject "
        "and test conditions. Omit unsupported extrapolations."
    ),
    "unbounded_absence": (
        "Remove unsupported “only” or “nur” from measurement claims. Name the tested subject directly. "
        "A reported measurement does not rule out other measurements. "
        "Cite a passage explicitly supporting that limit for the same subject, or say what "
        "the reviewed passage reports and leave other cases open."
    ),
    "missing_part": (
        "Revisit each part of the original question. Name each overlooked subject using "
        "the question’s wording, even when translating. Give its answer, "
        "a clearly labelled inference with its basis, or the specific gap in the evidence. "
        "Keep valid citations and combine related points where concise."
    ),
    "exclusive_scope": (
        "Check what is exclusive. Restricting where an action happens does not imply that the object "
        "exists only there. Preserve the operation stated in the passage."
    ),
    "consequence_omitted": (
        "Check the conditional consequence in the cited passage. Answer the requested scenario directly "
        "if applicable, cite the premise and keep the result conditional. State any remaining gap."
    ),
    "unread_citation": (
        "Some cited passages were only listed, not opened. Open each one with knowledge_read, or remove the "
        "reference together with any claim that depends on it."
    ),
    "graph_lead": (
        "A graph result is a lead, not evidence. Open the passage with knowledge_read before citing it, or "
        "remove the reference."
    ),
    "unattributed_status": (
        "Attribute the status directly in that sentence, even for a negative claim. A key alone does not do this. "
        "If the source only describes a plan, report the plan and leave actual implementation unverified."
    ),
    "uncited_claim": (
        "Place the exact evidence key next to each consequential claim, such as a status, date, figure or cause. "
        "A source list at the end does not show which claim it supports. If no opened passage supports a claim, "
        "remove it or say that the evidence is missing."
    ),
    "short_key": "Replace abbreviated evidence references with the full exact keys returned by Knowledge.",
    "missing_key": "Include exact evidence keys supplied by Knowledge for the factual claims.",
    "unknown_key": "Verify keys missing from this turn with knowledge_read. Remove any unverified references.",
    "missing_read": "Open the decisive passage with knowledge_read before drawing a conclusion.",
    "author": "Remove personal names, including citation labels. Retain impersonal evidence keys.",
    "chronology": (
        "Reconcile the first paragraph with decision_context.chronology. Start with the date and state of the "
        "latest applicable implementation report. Label the earlier state historical. Separate proposals, "
        "limitations and reversals. A report is not independent proof of a rollout."
    ),
    "follow_up": "Open the later related evidence with knowledge_read. Cite its key and clarify whether it applies.",
    "decisive_key": "Cite the passage opened with knowledge_read that supports the conclusion, not only search hits.",
    "unread_reason": (
        "Before concluding that an explanation is missing, use knowledge_read on the candidate passages below "
        "with adjacent context. Check applicability. Separate a documented technical constraint from a specific "
        "decision or measurement. If the reason is still unclear, explain what remains unknown."
    ),
    "setting_scope": (
        "A value appears in a configuration assignment in the opened source. Check its exact field and cite "
        "the setting if applicable. Distinguish the documented value from missing sizing evidence or live status."
    ),
    "rollout_scope": (
        "The source records a manual action already taken and a rollout that is only planned. State them "
        "separately and do not report the rollout as completed."
    ),
    "interval_scope": (
        "Check the number and unit for each operation against its cited passage. Keep earlier and current intervals "
        "separate. A check and the resulting action may have different schedules. If undocumented, say so."
    ),
    "measure_scope": (
        "Report each measured value only for the field the source measured. Do not transfer it to other fields "
        "or to all fields."
    ),
    "causal_scope": (
        "The source leaves the cause unproven. Describe the link as attributed by the source and state that "
        "the causal chain is not proven."
    ),
    "cause_attribution": (
        "The source names a cause but does not record that it was verified. Separate observed symptoms from the "
        "attributed cause, name the source that attributes it and do not call the cause confirmed or proven."
    ),
    "absence_inference": (
        "Missing evidence does not show that something was not implemented, even when labelled an inference. "
        "Say that implementation is not verified in the sources reviewed, or cite a passage that states it "
        "was not implemented."
    ),
    "nonimplementation_claim": (
        "No opened passage of the cited documents was recognised as stating that this was not implemented. "
        "Attribution does not supply the missing statement. If a report says that something is not possible or "
        "not supported, report exactly that limitation and leave implementation unverified. If proof is merely "
        "missing, say that implementation is not verified. A closed item shows neither. "
        "Avoid ambiguous inverted negatives. "
        "Keep the negative claim "
        "only with the key of a passage that states it."
    ),
}

# Wording and scope checks are advisory. They can request a revision, never discard a grounded answer.
# Unread evidence is not a wording concern: an answer that depends on it is never approved.
_STYLE = {"quantity_basis", "exclusive_scope", "consequence_omitted",
          "setting_scope", "too_long", "unattributed_status", "uncited_claim", "decisive_key",
          "rollout_scope",
          "interval_scope", "measure_scope", "causal_scope", "cause_attribution", "absence_inference",
          "nonimplementation_claim", "unbounded_absence", "missing_part"}
# Problems that correcting the content of an answer can introduce.
_WRITING = {"too_long", "uncited_claim", "unattributed_status"}
_ATTRIBUTION = (
    "Attribute positive AND negative implementation claims in the same sentence, e.g. 'Laut Bericht vom ...' "
    "or 'According to the report ...'. Say what the source reports and what remains unverified. "
    "A closed ticket, a plan or a repository setting alone cannot prove live state. "
    "Missing evidence does not prove non-implementation. 'Not possible' or 'not supported' states a limitation, "
    "not an implementation status. Where documented, separately attribute the live workaround, its scope, "
    "future rollout and planned remedy. These facts do not prove the issue is not fixed. Leave the current remedy "
    "status unverified unless a cited passage explicitly establishes it. Never invent a check."
)
# Guidance only. No check looks for this wording, so it never requests a revision by itself.
_CONDITIONAL = (
    "State each condition together with its consequence. For the opposite case, name its condition "
    "explicitly instead of a bare 'then' or its equivalent in the answer language. Keep each negation and its "
    "scope as in the source. Evidence for one case does not establish the opposite. State the opposite only if a "
    "cited passage states it, or label it an inference if a cited mechanism supports it. If it was requested but is "
    "unsupported, say the sources do not establish it. Otherwise omit it. "
    "Losing a guarantee does not prove failure. Even in an inference, say 'may' or 'can' unless the "
    "evidence establishes certainty. "
)
_SCOPE = (
    _CONDITIONAL +
    "Distinguish changes already made manually from future rollout to other targets. Report each schedule "
    "with its own operation, including the difference between checking for work and performing it. "
    "Name the actual field when quoting a benchmark. Attribute suspected causes to the reporting source. "
    "If one source reports symptoms and another suggests a cause, cite them separately. "
    "Do not assert a causal link and then disclaim it. Separate a recorded setting from evidence for why "
    "that specific value was chosen and whether it is in effect. Before reporting a missing rationale, "
    "check the original description and earlier reasoning as well as the implementation report."
)
_READING = (
    "Address each requested point. Name each distinct subject in the terms of the question. "
    "If evidence is missing, specify what the reviewed passages leave open. "
    "Say that an item does not exist only if the evidence establishes that. "
    "Cite only passages returned by knowledge_read in this turn. Search and graph results are leads to open, "
    "not evidence. Put the key next to each claim, including the opening conclusion. "
    "Stating uncertainty or missing evidence is acceptable."
)
_INTERPRET = (
    "Answer each question. For a requested alternative, give the outcome the sources support or say that they "
    "do not establish it. Explain the constraint, how the change addresses it and, where supported, what would "
    "happen under the stated condition. Keep the effect specific to that target. "
    "Distinguish approximate measurements from estimates. Preserve the tested subject and conditions. "
    "Cite the premise and label an inference. A mechanism can explain an effect even when the original "
    "decision motive is undocumented. Do not invent intent. Start with the latest applicable dated report "
    "and its key when available. Keep 'only' attached to the exact action it qualifies. State what a "
    "limitation rules out without predicting the only possible outcome. Do not turn missing proof into "
    "a negative fact. Omit unrelated leads and commentary on your own work."
)


def _target(limit: int) -> str:
    # Models miscount, so the target stays below the limit that is enforced.
    low, high = limit * 7 // 10, max(1, limit * 4 // 5)
    return f"Aim for {low}–{high} words." if 0 < low < high else f"Aim for {high} words."


def _final_length(limit: int) -> str:
    return (f"The complete corrected answer, including attribution and qualifications, must stay within {limit} words "
            f"of prose. {_target(limit)} Replace or cut wording to make room for corrections. Keep the exact key, "
            "figures and conditions of every claim you retain.")


def _brevity(limit: int) -> str:
    return (f"Use at most {limit} words of prose. {_target(limit)} Lead with the answer. Omit repetition and tangents. "
            "For why questions retain the specific causal mechanism, including intermediate steps, "
            "rather than just the symptom. Preserve qualifications. Use only decisive evidence. "
            "Repeat each cited key in full, never just its numeric suffix. Keys are outside the word limit. "
            "Use plain keys without URLs unless links are required.")
