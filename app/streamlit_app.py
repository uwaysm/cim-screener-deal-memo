"""Local analyst workspace for reviewing one opportunity at a time."""

from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

import pandas as pd
import streamlit as st

from cim_screener.criteria import load_criteria
from cim_screener.export import pdf, workbook
from cim_screener.extract import display, label
from cim_screener.memo import render, screen

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = {
    "Fire protection": "cim_fire_protection.pdf",
    "Dental group": "cim_dental_group.pdf",
    "Logistics": "teaser_logistics.md",
}
st.set_page_config(page_title="CIM Screener", layout="wide")
with st.sidebar:
    st.title("CIM Screener")
    st.caption("Offline deal review  /  AUD")
    source = st.radio("Document", ["Fictional sample", "Upload"], horizontal=True)
    if source == "Upload":
        upload = st.file_uploader("CIM or teaser", type=["pdf", "md", "txt"])
        if upload is None:
            st.info("Choose a text-based PDF or a Markdown or text file.")
            st.stop()
        name, data = upload.name, upload.getvalue()
    else:
        name = SAMPLES[st.selectbox("Select a deal", list(SAMPLES))]
        data = (ROOT / "samples" / name).read_bytes()
    st.divider()
    st.subheader("Search mandate")
    st.caption("Search fund criteria · Australia")
    rules = load_criteria(ROOT / "criteria/search_fund_criteria.yaml")
    with st.expander("View criteria"):
        for key, rule in rules.items():
            limits = (
                ", ".join(rule["allowed"])
                if "allowed" in rule
                else " · ".join(
                    f"{bound} {display(key, value)}" for bound, value in rule.items()
                )
            )
            st.text(f"{label(key)}\n{limits}")
    st.caption("Rule-based extraction. Verify each figure against the cited page.")

try:
    result = screen(name, data, rules)
except ValueError as exc:
    st.error(str(exc))
    st.stop()

deal = result.deal
st.caption(
    "DEAL REVIEW   /   "
    + ("SAMPLE – FICTIONAL" if source != "Upload" else "UPLOADED DOCUMENT")
)
st.title(deal.name)
st.text(
    "   ·   ".join(
        str(deal.facts[k].value) for k in ("industry", "location") if k in deal.facts
    )
)
for column, key in zip(
    st.columns(4), ("revenue", "ebitda", "ebitda_margin", "asking_multiple")
):
    with column:
        st.metric(label(key), display(key, deal.number(key)), border=True)

score, evidence, draft = st.tabs(["Screening", "Source evidence", "Draft memo"])
with score:
    passed = sum(check.status == "Pass" for check in result.checks)
    st.subheader(result.recommendation)
    st.caption(
        f"{passed} of {len(result.checks)} criteria met  ·  {len(result.flags)} red flags  ·  Draft for human review"
    )
    st.dataframe(
        pd.DataFrame([asdict(c) for c in result.checks]).rename(columns=str.title),
        hide_index=True,
        width="stretch",
    )
    st.subheader("Red flags")
    for flag in result.flags:
        with st.expander(flag.risk + (f"  ·  p.{flag.page}" if flag.page else "")):
            st.text(flag.evidence)
    if not result.flags:
        st.success(
            "No risk rule triggered. Confirm the disclosed risks with management."
        )
    if "risks" in deal.facts:
        st.text(f"Disclosed risks — {deal.facts['risks'].value}")
    st.caption(
        "Pass on a deal after two failed checks. Review any other failure, unknown or flag. Otherwise proceed to NDA."
    )
with evidence:
    st.subheader("Extracted metrics")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Metric": label(k),
                    "Value": display(k, fact.value),
                    "Page": fact.page,
                    "Confidence": fact.confidence,
                    "Source snippet": fact.snippet,
                }
                for k, fact in deal.facts.items()
            ]
        ),
        width="stretch",
        hide_index=True,
    )
    for page in deal.pages:
        with st.expander(f"Source text  /  p.{page.number}"):
            st.text(page.text)
with draft:
    notes = st.text_area(
        "Analyst notes",
        key=sha256(data).hexdigest(),
        max_chars=600,
        placeholder="Record follow-up questions or conditions for proceeding.",
    )
    memo = render(result, notes)
    md, report, excel = st.columns(3)
    md.download_button("Download Markdown", memo, "memo.md", "text/markdown")
    report.download_button(
        "Download PDF", pdf(result, notes), "memo.pdf", "application/pdf"
    )
    excel.download_button(
        "Download Excel",
        workbook([result]),
        "screen.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    st.divider()
    # Avoid fetching remote images embedded in untrusted source text.
    st.markdown(memo.replace("!", r"\!").replace("<", "&lt;"))
