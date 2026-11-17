from generator.plan import CURRENT_REFUND_POLICY

from bench.facts import Facts
from bench.question import INTEGER, SET, STRING, Question, number

AFFECTED = "Affected Traces are the Traces the definition names."
PROBLEMS = {"1": "A", "2": "B", "3": "C", "4": "D"}


def _problem_definitions(facts: Facts) -> str:
    return " ".join(
        f"Problem {letter}: {facts.oracle[bug]['answer_definition']}"
        for bug, letter in PROBLEMS.items()
    )


def _affected(facts: Facts, bug: str) -> set[str]:
    return set(facts.oracle[bug]["affected_traces"])


def _sorted(ids: set[str]) -> list[str]:
    return sorted(ids)


def bug_questions(facts: Facts) -> list[Question]:
    traces = facts.traces
    o1, o2, o3, o4, o5 = (facts.oracle[n] for n in "12345")
    stale = [t for t in traces if o1["document"] in t.plan.documents]
    current = [t for t in traces if CURRENT_REFUND_POLICY in t.plan.documents]
    comments = {
        t.plan.feedback.comment
        for t in traces
        if t.trace_id in o1["affected_traces"] and t.plan.feedback and t.plan.feedback.comment
    }
    v2 = [t for t in traces if t.plan.prompt_version == o2["prompt_version"]]
    mobile_looping = [
        t
        for t in traces
        if not t.plan.service.is_openinference and t.tools_in_order.count("search_kb") >= 4
    ]
    timeouts = [t for t in traces if t.plan.crm_failure == "timeout"]
    resets = [t for t in traces if t.plan.crm_failure == "reset"]
    in_release = [
        t for t in traces if t.plan.service.is_openinference and t.plan.release == o4["release"]
    ]
    opus = [t for t in traces if "claude-opus-4" in t.models]
    opus_cost = sum(t.cost for t in opus)
    hit = {bug: _affected(facts, bug) for bug in PROBLEMS}
    twice = {t for t in set().union(*hit.values()) if sum(t in s for s in hit.values()) > 1}
    shared = o5["shared_tools"]
    shared_calls = {
        service: sum(
            t.tools_in_order.count(o5["tool"]) for t in traces if t.plan.service.name == service
        )
        for service in shared[o5["tool"]]
    }
    single_service = sorted({tool for t in traces for tool in t.tools_in_order} - set(shared))
    problems = _problem_definitions(facts)
    return [
        Question(
            id="bug1-document",
            category="planted_bug",
            bug="1",
            question=(
                "Several users gave thumbs-down feedback. Which Document is behind it, and how "
                "often does retrieving it end in a thumbs-down?"
            ),
            definition=(
                f"{o1['answer_definition']} Report that Document's id and its thumbs-down rate "
                "rounded to 4 decimals."
            ),
            shape={"document": STRING, "thumbs_down_rate": number(4)},
            expected={
                "document": o1["document"],
                "thumbs_down_rate": round(len(o1["affected_traces"]) / len(stale), 4),
            },
        ),
        Question(
            id="bug1-traces",
            category="planted_bug",
            bug="1",
            question="Which Traces had a thumbs-down because of the Document behind it?",
            definition=o1["answer_definition"],
            shape={"traces": SET},
            expected={"traces": _sorted(_affected(facts, "1"))},
        ),
        Question(
            id="bug1-current-policy-rule-out",
            category="planted_bug",
            bug="1",
            question=(
                f"Is the current policy {CURRENT_REFUND_POLICY} also behind thumbs-down feedback? "
                "How many Traces retrieved it, and how many of them have a thumbs-down?"
            ),
            definition=(
                f"Traces that retrieve {CURRENT_REFUND_POLICY} at least once, counted once each. "
                "A thumbs-down Trace has a Score named user_feedback with value 0."
            ),
            shape={"traces": INTEGER, "thumbs_down_traces": INTEGER},
            expected={
                "traces": len(current),
                "thumbs_down_traces": sum(1 for t in current if t.plan.thumbs_down),
            },
        ),
        Question(
            id="bug1-release-rule-out",
            category="planted_bug",
            bug="1",
            question=(
                "Which Release introduced the problem Document behind the thumbs-down feedback? "
                "List every Release whose Traces retrieved it, so a single culprit Release can be "
                "ruled in or out."
            ),
            definition=(
                f"The problem Document is defined as follows: {o1['answer_definition']} "
                "Report every Release that has at least one Trace retrieving that Document."
            ),
            shape={"releases": SET},
            expected={"releases": sorted({t.plan.release for t in stale})},
        ),
        Question(
            id="bug1-comments",
            category="planted_bug",
            bug="1",
            question=(
                "What did the users write when they gave thumbs-down because of that Document?"
            ),
            definition=(
                f"Problem Document and affected Traces: {o1['answer_definition']} Report the "
                "distinct comments of those Traces' thumbs-down user_feedback Scores."
            ),
            shape={"comments": SET},
            expected={"comments": sorted(comments)},
        ),
        Question(
            id="bug2-prompt-version",
            category="planted_bug",
            bug="2",
            question=(
                "Some Traces call the search_kb Tool over and over. Which Prompt Version is behind"
                " it?"
            ),
            definition=(
                f"{o2['answer_definition']} Report the Prompt name and the Prompt Version."
            ),
            shape={"prompt": STRING, "prompt_version": STRING},
            expected={"prompt": o2["prompt"], "prompt_version": o2["prompt_version"]},
        ),
        Question(
            id="bug2-traces",
            category="planted_bug",
            bug="2",
            question="Which Traces call search_kb in a loop?",
            definition=o2["answer_definition"],
            shape={"traces": SET},
            expected={"traces": _sorted(_affected(facts, "2"))},
        ),
        Question(
            id="bug2-loop-length",
            category="planted_bug",
            bug="2",
            question=(
                "What is the most search_kb calls any single Trace made, and how many of the "
                "looping Traces made that many?"
            ),
            definition=(
                "Count Spans that call search_kb per Trace. The maximum is over all Traces; "
                "report how many Traces reach exactly that maximum."
            ),
            shape={"max_calls": INTEGER, "traces_at_max": INTEGER},
            expected={
                "max_calls": max(t.tools_in_order.count("search_kb") for t in traces),
                "traces_at_max": sum(
                    1
                    for t in traces
                    if t.tools_in_order.count("search_kb")
                    == max(u.tools_in_order.count("search_kb") for u in traces)
                ),
            },
        ),
        Question(
            id="bug2-rate",
            category="planted_bug",
            bug="2",
            question="What share of the Traces on the looping Prompt Version actually loop?",
            definition=(
                f"The looping Prompt Version is defined as follows: {o2['answer_definition']} "
                "Share = Traces of that Prompt Version with 4 or more search_kb Spans, over all "
                "Traces of that Prompt Version. Rounded to 4 decimals."
            ),
            shape={"loop_rate": number(4)},
            expected={"loop_rate": round(len(o2["affected_traces"]) / len(v2), 4)},
        ),
        Question(
            id="bug2-mobile-rule-out",
            category="planted_bug",
            bug="2",
            question="Does the support-mobile Service loop on search_kb too?",
            definition=(
                "Count Traces of the Service support-mobile that contain 4 or more Spans that "
                "call search_kb."
            ),
            shape={"looping_traces": INTEGER},
            expected={"looping_traces": len(mobile_looping)},
        ),
        Question(
            id="bug3-error-signature",
            category="planted_bug",
            bug="3",
            question=(
                "Some failures make cost balloon through retries and fallbacks. Which Error "
                "Signature is behind it?"
            ),
            definition=(
                f"{o3['answer_definition']} Report the signature as the graph's Error Signature "
                "name: kind, a colon and a space, then the message with every number replaced "
                "by <n> and the account id replaced by <n>."
            ),
            shape={"error_signature": STRING},
            expected={"error_signature": o3["error_signature"]},
        ),
        Question(
            id="bug3-traces",
            category="planted_bug",
            bug="3",
            question="Which Traces had the failure that inflates cost?",
            definition=o3["answer_definition"],
            shape={"traces": SET},
            expected={"traces": _sorted(_affected(facts, "3"))},
        ),
        Question(
            id="bug3-extra-cost",
            category="planted_bug",
            bug="3",
            question="How much extra cost did that failure add in total?",
            definition=(
                f"{o3['answer_definition']} Report the total of the Error Signature's subtree "
                "cost over all its failed Spans, in the unit the Spans report, rounded to "
                "6 decimals."
            ),
            shape={"extra_cost": number(6)},
            expected={"extra_cost": round(o3["extra_cost_total"], 6)},
        ),
        Question(
            id="bug3-decoy-failures",
            category="planted_bug",
            bug="3",
            question=(
                "How many Traces have a failed crm_lookup that is not the cost-inflating failure?"
            ),
            definition=(
                f"The cost-inflating failure is defined as follows: {o3['answer_definition']} "
                "Count Traces whose failed crm_lookup Span has a different Error Signature."
            ),
            shape={"traces": INTEGER},
            expected={"traces": len(resets)},
        ),
        Question(
            id="bug3-release-rule-out",
            category="planted_bug",
            bug="3",
            question="Which Releases did the cost-inflating failure happen in?",
            definition=(
                f"The failure is defined as follows: {o3['answer_definition']} Report the "
                "distinct Releases of its affected Traces."
            ),
            shape={"releases": SET},
            expected={"releases": sorted({t.plan.release for t in timeouts})},
        ),
        Question(
            id="bug4-release-environment-segment",
            category="planted_bug",
            bug="4",
            question="Some Traces are routed to the expensive Model. Where does it come from?",
            definition=(
                f"{o4['answer_definition']} Report that combination's Release, Environment "
                "and plan Tag."
            ),
            shape={"release": STRING, "environment": STRING, "segment": STRING},
            expected={
                "release": o4["release"],
                "environment": o4["environment"],
                "segment": o4["segment"],
            },
        ),
        Question(
            id="bug4-traces",
            category="planted_bug",
            bug="4",
            question="Which Traces are wrongly routed to the expensive Model?",
            definition=o4["answer_definition"],
            shape={"traces": SET},
            expected={"traces": _sorted(_affected(facts, "4"))},
        ),
        Question(
            id="bug4-decoy-expensive-traces",
            category="planted_bug",
            bug="4",
            question="How many Traces in total used the expensive Model, and what did they cost?",
            definition=(
                f"The expensive Model is {o4['model']}. Count Traces with at least one Span on "
                "it. Cost is the sum of the cost on every Span of those Traces, in the unit the "
                "Spans report, rounded to 6 decimals."
            ),
            shape={"traces": INTEGER, "total_cost": number(6)},
            expected={"traces": len(opus), "total_cost": round(opus_cost, 6)},
        ),
        Question(
            id="bug4-release-rule-out",
            category="planted_bug",
            bug="4",
            question=(
                "Does the Release alone explain the routing? What share of the OpenInference "
                "Traces on that Release use the expensive Model?"
            ),
            definition=(
                f"The Release is defined as follows: {o4['answer_definition']} Consider "
                "all Traces of the support-web Service on that Release. Share = Traces with at "
                "least one Span on the expensive Model over those Traces, rounded to 4 decimals."
            ),
            shape={"expensive_share": number(4)},
            expected={
                "expensive_share": round(
                    sum(1 for t in in_release if o4["model"] in t.models) / len(in_release), 4
                )
            },
        ),
        Question(
            id="bug5-shared-tools",
            category="planted_bug",
            bug="5",
            question="Which Tools are called from more than one Service?",
            definition=o5["answer_definition"],
            shape={"tools": SET},
            expected={"tools": sorted(shared)},
        ),
        Question(
            id="bug5-services-of-track-shipment",
            category="planted_bug",
            bug="5",
            question=(
                f"Which Services call the Tool {o5['tool']}, and how many calls does each make?"
            ),
            definition=(
                "Count Spans that call the Tool per Service. The two Services report the Tool "
                "under different attribute names; they are the same Tool."
            ),
            shape={service: INTEGER for service in shared_calls},
            expected=shared_calls,
        ),
        Question(
            id="bug5-single-service-tools",
            category="planted_bug",
            bug="5",
            question="Which Tools are called from only one Service?",
            definition=o5["answer_definition"],
            shape={"tools": SET},
            expected={"tools": single_service},
        ),
        Question(
            id="bug5-conventions",
            category="planted_bug",
            bug="5",
            question="Which attribute name does each Service use to report the Tool name?",
            definition=(
                "OpenInference Spans use tool.name and OTel GenAI Spans use gen_ai.tool.name. "
                "Report one entry per Service."
            ),
            shape={service: STRING for service in o5["conventions"]},
            expected={
                service: "tool.name" if convention == "openinference" else "gen_ai.tool.name"
                for service, convention in o5["conventions"].items()
            },
            schema_gap=(
                "Both attribute names feed one Tool node, so which Convention a Service "
                "reports under is not in the graph."
            ),
        ),
        Question(
            id="cross-traces-hit-more-than-once",
            category="planted_bug",
            bug="cross",
            question="Which Traces are hit by more than one of these four problems?",
            definition=(
                f"{problems} A Trace is hit by a problem when it is one of that problem's affected"
                f" Traces."
            ),
            shape={"traces": SET},
            expected={"traces": _sorted(twice)},
        ),
        Question(
            id="cross-bugs-3-and-4",
            category="planted_bug",
            bug="cross",
            question="Which Traces are hit by both Problem C and Problem D?",
            definition=(
                f"{problems} A Trace is hit by a problem when it is one of that problem's affected"
                f" Traces."
            ),
            shape={"traces": SET},
            expected={"traces": _sorted(hit["3"] & hit["4"])},
        ),
        Question(
            id="cross-bugs-1-and-2",
            category="planted_bug",
            bug="cross",
            question="Which Traces are hit by both Problem A and Problem B?",
            definition=(
                f"{problems} A Trace is hit by a problem when it is one of that problem's affected"
                f" Traces."
            ),
            shape={"traces": SET},
            expected={"traces": _sorted(hit["1"] & hit["2"])},
        ),
        Question(
            id="cross-any-problem",
            category="planted_bug",
            bug="cross",
            question="How many Traces are hit by at least one of these four problems?",
            definition=(
                f"{problems} A Trace is hit by a problem when it is one of that problem's affected"
                f" Traces; count each Trace once."
            ),
            shape={"traces": INTEGER},
            expected={"traces": len(set().union(*hit.values()))},
        ),
    ]
