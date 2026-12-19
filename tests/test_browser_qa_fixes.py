"""Isolated tests for the four Browser QA fixes (CSV validation, Plotly spacing, tablet responsiveness, Memory provenance)."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import components.dashboard as dashboard
import components.market_chart as market_chart
import components.memory_centre as memory_centre
import components.theme as theme
import services.data_service as data_service


class TestTask1StrictCSVValidation(unittest.TestCase):
    def _with_temp_csv(self, filename: str, content: str | None = None):
        tmp_dir = tempfile.TemporaryDirectory()
        csv_path = Path(tmp_dir.name) / filename
        if content is not None:
            csv_path.write_text(content, encoding="utf-8")
        return tmp_dir, csv_path

    def test_valid_and_optional_text_csv_and_empty_csv_states(self):
        # 1. Valid CSV with fractional & integer quantities and missing optional text cells
        valid_csv = (
            "date,symbol,trade_type,entry_price,exit_price,quantity,profit_loss,strategy,risk_rule,notes\n"
            "2026-12-19 10:00:00,EURUSD,buy,1.10,1.12,0.25,0.01,Breakout,,\n"
            "2026-12-19 11:00:00,DEMO,sell,100.0,95.0,2,10.0,Mean Reversion,Predefined stop,Clean\n"
        )
        tmp_dir, csv_path = self._with_temp_csv("valid.csv", valid_csv)
        try:
            with patch.object(data_service, "DATA_DIR", Path(tmp_dir.name)), \
                 patch.object(data_service, "DATA_FILE", csv_path):
                df = data_service.load_trades()
                self.assertIsNone(data_service.get_last_data_error())
                self.assertEqual(len(df), 2)
                self.assertAlmostEqual(float(df.iloc[0]["quantity"]), 0.25)
        finally:
            tmp_dir.cleanup()

        # 2. Valid CSV containing only required headers (omitting optional text columns)
        required_only_csv = (
            "date,symbol,trade_type,entry_price,exit_price,quantity,profit_loss\n"
            "2026-12-19 10:00:00,AAPL,buy,180.0,185.0,1,-5.0\n"
        )
        tmp_dir, csv_path = self._with_temp_csv("req_only.csv", required_only_csv)
        try:
            with patch.object(data_service, "DATA_DIR", Path(tmp_dir.name)), \
                 patch.object(data_service, "DATA_FILE", csv_path):
                df = data_service.load_trades()
                self.assertIsNone(data_service.get_last_data_error())
                self.assertEqual(len(df), 1)
                self.assertIn("strategy", df.columns)
        finally:
            tmp_dir.cleanup()

        # 3. Empty file (0 bytes) and valid-headers empty CSV
        for content in ("", "date,symbol,trade_type,entry_price,exit_price,quantity,profit_loss,strategy,risk_rule,notes\n"):
            tmp_dir, csv_path = self._with_temp_csv("empty.csv", content)
            try:
                with patch.object(data_service, "DATA_DIR", Path(tmp_dir.name)), \
                     patch.object(data_service, "DATA_FILE", csv_path):
                    df = data_service.load_trades()
                    self.assertTrue(df.empty)
                    self.assertIsNone(data_service.get_last_data_error())
            finally:
                tmp_dir.cleanup()

    def test_missing_headers_malformed_headers_and_invalid_numeric_values(self):
        cases = [
            (
                "missing_required_headers",
                "bad_col_1,bad_col_2\nbroken_row_no_required_cols\n",
                "missing required column",
            ),
            (
                "missing_profit_loss_column",
                "date,symbol,trade_type,entry_price,exit_price,quantity\n2026-12-19,AAPL,buy,100,105,1\n",
                "profit_loss",
            ),
            (
                "duplicate_headers",
                "date,symbol,symbol,trade_type,entry_price,exit_price,quantity,profit_loss\n",
                "duplicate column",
            ),
            (
                "unnamed_header",
                "date,,trade_type,entry_price,exit_price,quantity,profit_loss\n",
                "unnamed column",
            ),
            (
                "non_numeric_entry_price",
                "date,symbol,trade_type,entry_price,exit_price,quantity,profit_loss\n2026-12-19,EURUSD,buy,not_a_number,1.12,0.25,0.01\n",
                "entry_price",
            ),
            (
                "negative_quantity_in_csv",
                "date,symbol,trade_type,entry_price,exit_price,quantity,profit_loss\n2026-12-19,EURUSD,buy,1.10,1.12,-1,0.01\n",
                "quantity",
            ),
            (
                "bool_numeric_in_csv",
                "date,symbol,trade_type,entry_price,exit_price,quantity,profit_loss\n2026-12-19,EURUSD,buy,True,1.12,1,0.01\n",
                "entry_price",
            ),
            (
                "invalid_trade_type",
                "date,symbol,trade_type,entry_price,exit_price,quantity,profit_loss\n2026-12-19,EURUSD,hold,1.10,1.12,1,0.01\n",
                "trade_type",
            ),
        ]

        for label, csv_content, expected_substr in cases:
            with self.subTest(case=label):
                tmp_dir, csv_path = self._with_temp_csv(f"{label}.csv", csv_content)
                try:
                    with patch.object(data_service, "DATA_DIR", Path(tmp_dir.name)), \
                         patch.object(data_service, "DATA_FILE", csv_path):
                        df = data_service.load_trades()
                        err = data_service.get_last_data_error()
                        self.assertTrue(df.empty, f"Expected 0 phantom rows for {label}, got {len(df)}")
                        self.assertIsNotNone(err, f"Expected error message for {label}")
                        self.assertIn(expected_substr.lower(), err.lower())

                        # strict=True via save_trade must abort without overwriting malformed CSV
                        before_text = csv_path.read_text(encoding="utf-8")
                        with self.assertRaises(data_service.DataPersistenceError):
                            data_service.save_trade(
                                {
                                    "symbol": "TEST",
                                    "trade_type": "buy",
                                    "entry_price": 100.0,
                                    "exit_price": 105.0,
                                    "quantity": 1,
                                }
                            )
                        self.assertEqual(csv_path.read_text(encoding="utf-8"), before_text)
                finally:
                    tmp_dir.cleanup()

    def test_dashboard_apptest_surfaces_warning_and_zero_phantom_trades_on_schema_corrupt_csv(self):
        from streamlit.testing.v1 import AppTest

        tmp_dir, csv_path = self._with_temp_csv(
            "corrupt_schema.csv",
            "bad_col_1,bad_col_2\nbroken_row_no_required_cols\n",
        )
        try:
            with patch.object(data_service, "DATA_DIR", Path(tmp_dir.name)), \
                 patch.object(data_service, "DATA_FILE", csv_path):
                at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
                at.run()
                self.assertFalse(at.exception)
                warnings = [w.value for w in at.warning]
                self.assertTrue(
                    any(
                        "CSV Read Warning:" in w and "missing required column" in w and ".." not in w
                        for w in warnings
                    ),
                    f"Got warnings: {warnings}",
                )
                total_trades_metric = [m for m in at.metric if m.label == "Total Trades"]
                self.assertTrue(total_trades_metric)
                self.assertEqual(str(total_trades_metric[0].value), "0")
        finally:
            tmp_dir.cleanup()


class TestTask2DashboardPlotlySpacing(unittest.TestCase):
    def test_equity_and_strategy_figures_enforce_margins_automargin_and_title_standoff(self):
        eq_df = pd.DataFrame(
            {
                "date": ["2026-12-17 20:57:32", "2026-12-17 21:01:25"],
                "profit_loss": [20.0, 30.0],
                "cumulative_pnl": [20.0, 50.0],
            }
        )
        eq_fig = dashboard._build_equity_figure(eq_df)
        self.assertGreaterEqual(eq_fig.layout.margin.l, 60)
        self.assertGreaterEqual(eq_fig.layout.margin.b, 60)
        self.assertGreaterEqual(eq_fig.layout.margin.t, 55)
        self.assertTrue(eq_fig.layout.xaxis.automargin)
        self.assertTrue(eq_fig.layout.yaxis.automargin)
        self.assertGreaterEqual(eq_fig.layout.xaxis.title.standoff, 10)
        self.assertGreaterEqual(eq_fig.layout.yaxis.title.standoff, 10)
        self.assertGreaterEqual(eq_fig.layout.height, 360)

        strat_fig = dashboard._build_strategy_figure({"Test strategy": 130.0, "breakout strategy": 60.0})
        self.assertGreaterEqual(strat_fig.layout.margin.l, 60)
        self.assertGreaterEqual(strat_fig.layout.margin.b, 60)
        self.assertGreaterEqual(strat_fig.layout.margin.t, 55)
        self.assertTrue(strat_fig.layout.xaxis.automargin)
        self.assertTrue(strat_fig.layout.yaxis.automargin)
        self.assertGreaterEqual(strat_fig.layout.xaxis.title.standoff, 10)
        self.assertGreaterEqual(strat_fig.layout.yaxis.title.standoff, 10)
        self.assertGreaterEqual(strat_fig.layout.height, 360)


class TestTask3TabletResponsiveness(unittest.TestCase):
    def test_theme_contains_tablet_and_mobile_media_queries_without_ellipsis_truncation(self):
        css = theme._THEME_CSS
        self.assertIn("@media (max-width: 1120px)", css)
        self.assertIn("@media (max-width: 960px)", css)
        self.assertIn("@media (max-width: 640px)", css)
        self.assertIn("text-overflow: unset !important;", css)
        self.assertIn("flex-wrap: wrap !important;", css)
        self.assertIn("clamp(", css)

    def test_market_chart_title_concise_and_responsive(self):
        df = market_chart.generate_synthetic_ohlcv("AAPL", "1D")
        fig = market_chart.build_market_candlestick_figure(df, "AAPL", "1D")
        self.assertEqual(fig.layout.title.text, "AAPL (1D) • Simulated Market Chart")
        self.assertEqual(fig.layout.title.xref, "container")
        self.assertLessEqual(fig.layout.xaxis2.nticks, 5)
        self.assertTrue(fig.layout.title.automargin)
        self.assertLessEqual(len(fig.layout.title.text), 36)


class TestTask4MemoryProvenanceConsistency(unittest.TestCase):
    def test_single_and_multi_source_provenance_and_unverified_one_percent_risk_guard(self):
        memories_six_from_one = [
            {
                "id": f"fact-{i}",
                "text": "The simulated trade followed a predefined risk rule of 1% maximum simulated risk with a pre-placed stop-loss.",
                "type": "observation" if i % 2 == 0 else "experience",
                "document_id": "trademind-qa-test-001",
                "source_document_ids": ["trademind-qa-test-001"],
                "tags": ["qa", "simulated", "breakout"],
                "source_experience_text": "Synthetic QA record trademind-qa-test-001 (+2.0R win).",
                "linked_facts": [],
            }
            for i in range(1, 7)
        ]

        card_single_source = {
            "title": "Key Simulated Trading Lessons",
            "question": "What lessons have I learned?",
            "reflection": (
                "You successfully followed a predefined rule of limiting simulated risk to 1% "
                "with a pre-placed stop-loss, resulting in a +2.0R win."
            ),
            "memories": memories_six_from_one,
            "mental_models": [],
            "directives": [],
            "evidence_source": "reflect_based_on",
            "from_cache": False,
        }

        md_calls = []
        with patch.object(memory_centre.st, "markdown", side_effect=lambda body, **kw: md_calls.append(str(body))):
            memory_centre._render_single_insight_card(1, card_single_source, memories_six_from_one)

        joined = "\n".join(md_calls)
        self.assertIn("6 retrieved facts • 1 source experience", joined)
        self.assertIn("6 retrieved facts originating from 1 independent source experience (trademind-qa-test-001).", joined)
        self.assertNotIn("successfully followed a predefined rule", joined)
        self.assertIn("percentage compliance against account equity unverified", joined)
        self.assertIn("Risk Verification Caveat:", joined)

        # Multiple independent documents must render plural source experience wording cleanly
        memories_two_docs = [
            {"id": "f1", "text": "AAPL disciplined trade.", "type": "experience", "document_id": "doc-1", "source_document_ids": ["doc-1"]},
            {"id": "f2", "text": "TSLA patient wait.", "type": "experience", "document_id": "doc-2", "source_document_ids": ["doc-2"]},
        ]
        card_multi = {
            "title": "Behavioural Insights",
            "question": "Which strategies have been successful?",
            "reflection": "Two distinct setups demonstrated patience.",
            "memories": memories_two_docs,
            "mental_models": [],
            "directives": [],
            "evidence_source": "reflect_based_on",
            "from_cache": True,
        }
        md_multi = []
        with patch.object(memory_centre.st, "markdown", side_effect=lambda body, **kw: md_multi.append(str(body))):
            memory_centre._render_single_insight_card(2, card_multi, memories_two_docs)

        joined_multi = "\n".join(md_multi)
        self.assertIn("2 retrieved facts • 2 independent source experiences", joined_multi)
        self.assertIn("2 retrieved facts across 2 independent source experiences (doc-1, doc-2).", joined_multi)
        self.assertNotIn("Risk Verification Caveat:", joined_multi)


class TestIvoryRoyalRedesign(unittest.TestCase):
    def test_theme_sidebar_icons_and_royal_green_tokens(self):
        css = theme._THEME_CSS
        self.assertIn("stRadioOption", css)
        for idx in range(5):
            self.assertIn(f':has(input[value="{idx}"])', css)
        self.assertIn("#145A42", css)
        self.assertIn("#C6A04A", css)
        self.assertIn(".tm-step-heading svg", css)

    def test_page_header_and_ui_helpers_escape_html_without_code_block_traps(self):
        rendered_headers = []
        with patch.object(theme.st, "markdown", side_effect=lambda body, **kw: rendered_headers.append(str(body))):
            theme.render_page_header(
                title="Trading <Journal>",
                subtitle="Educational & simulated ledger",
                badge_label="Educational Ledger",
                session_info=None,
            )
            theme.render_kpi_card("Simulated P/L", "+$1,250.00", subtitle="Non-<script>", tone="pos", gold_accent=True)
            theme.render_status_badge("Synced <ok>", variant="synced")
            theme.render_notification_banner("Saved <alert>", variant="success")

        self.assertEqual(len(rendered_headers), 4)
        header_html = rendered_headers[0]
        self.assertNotIn("\n    <div", header_html)
        self.assertIn("Trading &lt;Journal&gt;", header_html)
        self.assertIn("tm-kpi-card-gold", rendered_headers[1])
        self.assertIn("Non-&lt;script&gt;", rendered_headers[1])
        self.assertIn("tm-badge-synced", rendered_headers[2])
        self.assertIn("Synced &lt;ok&gt;", rendered_headers[2])
        self.assertIn("tm-notice-success", rendered_headers[3])
        self.assertIn("Saved &lt;alert&gt;", rendered_headers[3])

        ev_html = theme.build_evidence_card_html(
            title="Evidence <1>",
            summary_text="Breakout\nLine <2>",
            document_id="doc-001",
            timestamp="2026-12-19T12:00:00Z",
            symbol="EURUSD",
            tags=["qa", "breakout"],
        )
        self.assertIn("Doc ID: doc-001", ev_html)
        self.assertIn("Line &lt;2&gt;", ev_html)
        self.assertIn("#qa", ev_html)

    def test_memory_centre_risk_guard_catches_adverbs_before_to(self):
        text = "The trader adhered strictly to a 1% simulated account risk limit on EURUSD."
        guarded, caveat = memory_centre._guard_reflection_risk_wording(text, [])
        self.assertIsNotNone(caveat)
        self.assertNotIn("adhered strictly to", guarded.lower())
        self.assertIn("unverified", guarded.lower())


class TestScrollAndDecisionReviewPolish(unittest.TestCase):
    def test_theme_enforces_natural_document_scrolling_and_unclipped_ancestors(self):
        css = theme._THEME_CSS
        self.assertIn("overflow-y: auto !important;", css)
        self.assertIn("overflow-x: clip !important;", css)
        self.assertIn("overflow: visible !important;", css)
        self.assertIn("height: auto !important;", css)
        self.assertIn("max-height: none !important;", css)
        self.assertIn("position: sticky !important;", css)
        self.assertNotIn("100dvh", css)
        self.assertIn(".tm-calc-grid-2x2", css)
        self.assertIn(".tm-decision-summary-grid", css)

    def test_no_widget_inside_st_form_defines_callbacks_across_app_and_components(self):
        import ast

        target_files = [PROJECT_ROOT / "app.py"] + sorted((PROJECT_ROOT / "components").glob("*.py"))
        for py_path in target_files:
            tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.With):
                    is_st_form = any(
                        isinstance(item.context_expr, ast.Call)
                        and isinstance(item.context_expr.func, ast.Attribute)
                        and item.context_expr.func.attr == "form"
                        for item in node.items
                    )
                    if not is_st_form:
                        continue
                    for inner in ast.walk(node):
                        if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute):
                            for kw in inner.keywords:
                                self.assertNotIn(
                                    kw.arg,
                                    {"on_change", "on_click"},
                                    msg=f"Disallowed callback inside st.form in {py_path.name}:{inner.lineno}",
                                )

    def test_decision_review_standby_panel_and_2x2_calc_grid_without_fabricated_risk_claims(self):
        import datetime
        import components.decision_review as dr

        calcs = dr.compute_trade_calculations(
            direction="BUY",
            entry_price=100.0,
            exit_price=None,
            stop_loss=98.0,
            take_profit=104.0,
            quantity=0.25,
        )
        calc_html = []
        with patch.object(dr.st, "markdown", side_effect=lambda body, **kw: calc_html.append(str(body))):
            dr._render_live_calculations(calcs)
        joined_calc = "\n".join(calc_html)
        self.assertIn("tm-calc-grid-2x2", joined_calc)
        self.assertIn("Stop-Loss Distance", joined_calc)
        self.assertIn("Take-Profit Distance", joined_calc)
        self.assertIn("Potential Risk/Reward Ratio", joined_calc)
        self.assertIn("1 : 2.00", joined_calc)

        panel_html = []
        with (
            patch.object(dr.st, "markdown", side_effect=lambda body, **kw: panel_html.append(str(body))),
            patch.object(theme.st, "markdown", side_effect=lambda body, **kw: panel_html.append(str(body))),
        ):
            dr._render_analysis_standby_panel(
                symbol="EURUSD",
                direction="BUY",
                trade_date=datetime.date(2026, 12, 19),
                trading_session="London",
                entry_price=100.0,
                exit_price=None,
                stop_loss=98.0,
                take_profit=104.0,
                quantity=0.25,
                strategy="Breakout",
                reason="Pullback hold",
                notes="Respect stop",
                review_mode="Pre-Trade Review",
                live_calcs=calcs,
                selected_mindsets=["Calm"],
                risk_rule="Max 1% simulated risk",
                before_image=None,
                after_image=None,
                selected_provider=dr.PROVIDER_GEMINI,
            )
        joined_panel = "\n".join(panel_html)
        self.assertIn("Setup Strengths (Deterministic)", joined_panel)
        self.assertIn("Watchouts &amp; Completeness", joined_panel)
        self.assertIn("Risk Adherence Assessment (Pre-Check)", joined_panel)
        self.assertIn("CANNOT be verified", joined_panel)
        self.assertIn("Chart Evidence &amp; Hindsight Recall Readiness", joined_panel)


if __name__ == "__main__":
    unittest.main(verbosity=2)
