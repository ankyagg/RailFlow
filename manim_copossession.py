"""
RailFlow — Co-Possession Animation
===================================
Shows the core problem statement visually:

BEFORE (Manual/Decentralised):
  Engineering, S&T, Traction each request SEPARATE blocks
  → 3 blocks × 150 min = 450 min of track downtime

AFTER (RailFlow CP-SAT):
  All 3 departments combined into ONE block
  → 1 block × 150 min = 150 min of track downtime
  → 67% reduction in track downtime

Run:
  manim -pql manim_copossession.py CoPossessionAnimation
  (use -pqh for high quality)
"""

from manim import *

# ── Colour palette matching RailFlow dark theme ───────────────────────────
BG_COLOR    = "#05080f"
CYAN        = "#22d3ee"
PURPLE      = "#c084fc"
AMBER       = "#fbbf24"
EMERALD     = "#34d399"
RED         = "#ef4444"
SLATE_DARK  = "#0d1424"
SLATE_MID   = "#1e293b"
SLATE_LIGHT = "#94a3b8"
WHITE       = "#f1f5f9"

DEPT_COLORS = {
    "Engineering\n(P.Way / Track)":   CYAN,
    "Signal & Telecom\n(S&T)":        PURPLE,
    "Traction\n(OHE / 25kV)":         AMBER,
}

class CoPossessionAnimation(Scene):

    def construct(self):
        self.camera.background_color = BG_COLOR

        # ── 1. TITLE CARD ──────────────────────────────────────────────
        self._title_card()
        self.wait(0.5)

        # ── 2. BEFORE scene ────────────────────────────────────────────
        self._before_scene()
        self.wait(0.5)

        # ── 3. TRANSITION ──────────────────────────────────────────────
        self._transition()
        self.wait(0.3)

        # ── 4. AFTER scene ─────────────────────────────────────────────
        self._after_scene()
        self.wait(0.5)

        # ── 5. SAVINGS CALLOUT ─────────────────────────────────────────
        self._savings_card()
        self.wait(2)

    # ─────────────────────────────────────────────────────────────────────

    def _title_card(self):
        logo = Text("RailFlow", font_size=52, color=CYAN, weight=BOLD)
        sub  = Text("AI-Powered Automatic Block Planning  ·  SIH 2026",
                    font_size=18, color=SLATE_LIGHT)
        tag  = Text("Problem Statement 26027", font_size=14, color=SLATE_LIGHT)

        VGroup(logo, sub, tag).arrange(DOWN, buff=0.2).move_to(ORIGIN)

        self.play(Write(logo), run_time=1.0)
        self.play(FadeIn(sub, shift=UP * 0.3), FadeIn(tag, shift=UP * 0.3), run_time=0.8)
        self.wait(1.2)
        self.play(FadeOut(VGroup(logo, sub, tag)), run_time=0.5)

    # ─────────────────────────────────────────────────────────────────────

    def _make_timeline(self, label_text, color, y_pos, x_start, width,
                       time_label, animate=True, delay=0):
        """Draw one maintenance block bar on the timeline."""

        # Department label on the left
        dept_label = Text(label_text, font_size=14, color=color, weight=BOLD)
        dept_label.move_to(LEFT * 5.2 + UP * y_pos)

        # Block bar
        bar = Rectangle(
            width=width, height=0.55,
            fill_color=color, fill_opacity=0.25,
            stroke_color=color, stroke_width=2,
        )
        bar.move_to(RIGHT * (x_start + width / 2 - 3.0) + UP * y_pos)

        # Time label inside bar
        t_label = Text(time_label, font_size=13, color=color)
        t_label.move_to(bar.get_center())

        return dept_label, bar, t_label

    # ─────────────────────────────────────────────────────────────────────

    def _before_scene(self):
        # Section header
        header = Text("BEFORE  —  Manual / Decentralised Planning",
                       font_size=22, color=RED, weight=BOLD)
        header.to_edge(UP, buff=0.4)

        sub = Text("Each department requests its own block independently",
                   font_size=14, color=SLATE_LIGHT)
        sub.next_to(header, DOWN, buff=0.15)

        self.play(Write(header), FadeIn(sub), run_time=0.8)

        # Corridor label
        corridor_label = Text("Corridor: Kalyan – Kasara (COR-KYN-KSRA)",
                               font_size=14, color=SLATE_LIGHT)
        corridor_label.move_to(UP * 1.8)
        self.play(FadeIn(corridor_label), run_time=0.4)

        # 24-hour timeline axis
        axis = self._draw_time_axis(y=-2.8)
        self.play(*[Create(m) for m in axis], run_time=0.6)

        # Three separate blocks, staggered in time
        blocks_data = [
            # (label, color, y_pos, x_start_on_axis, width_units, time_str)
            ("Engineering\n(P.Way / Track)",   CYAN,   1.0, 0.0, 3.0, "01:00 – 03:30\n(150 min)"),
            ("Signal & Telecom\n(S&T)",        PURPLE, 0.0, 2.5, 3.0, "03:00 – 05:30\n(150 min, overlaps!)"),
            ("Traction\n(OHE / 25kV)",         AMBER, -1.0, 1.5, 3.0, "02:00 – 04:30\n(150 min)"),
        ]

        all_objects = []
        for label, color, y, xs, w, tstr in blocks_data:
            dl, bar, tl = self._make_timeline(label, color, y, xs, w, tstr)
            all_objects.extend([dl, bar, tl])
            self.play(
                Write(dl),
                GrowFromEdge(bar, LEFT),
                FadeIn(tl),
                run_time=0.7,
            )
            self.wait(0.2)

        # Total downtime callout
        downtime_box = RoundedRectangle(
            width=4.5, height=0.9, corner_radius=0.12,
            fill_color=RED, fill_opacity=0.12,
            stroke_color=RED, stroke_width=2,
        ).move_to(RIGHT * 3.8 + DOWN * 2.0)

        downtime_text = VGroup(
            Text("Total Track Downtime", font_size=13, color=SLATE_LIGHT),
            Text("450 minutes  (3 blocks)", font_size=20, color=RED, weight=BOLD),
        ).arrange(DOWN, buff=0.05).move_to(downtime_box.get_center())

        self.play(
            Create(downtime_box),
            Write(downtime_text),
            run_time=0.8,
        )
        self.wait(1.5)

        # Arrow pointing to the problem
        arrow = Arrow(
            start=LEFT * 1.5 + DOWN * 2.0,
            end=LEFT * 0.2 + DOWN * 0.6,
            color=RED, buff=0.1,
        )
        problem_text = Text("Uncoordinated!\nSame corridor blocked\n3 times separately",
                            font_size=13, color=RED)
        problem_text.next_to(arrow.get_start(), LEFT, buff=0.1)

        self.play(GrowArrow(arrow), Write(problem_text), run_time=0.7)
        self.wait(1.2)

        # Clear scene
        everything = VGroup(
            header, sub, corridor_label, *all_objects,
            downtime_box, downtime_text, arrow, problem_text,
            *axis,
        )
        self.play(FadeOut(everything), run_time=0.7)

    # ─────────────────────────────────────────────────────────────────────

    def _transition(self):
        arrow = Arrow(LEFT * 2, RIGHT * 2, color=EMERALD, stroke_width=6)
        label = Text("RailFlow CP-SAT Optimizer", font_size=20,
                     color=EMERALD, weight=BOLD)
        label.next_to(arrow, UP, buff=0.2)

        self.play(GrowArrow(arrow), Write(label), run_time=0.8)
        self.wait(0.6)
        self.play(FadeOut(VGroup(arrow, label)), run_time=0.4)

    # ─────────────────────────────────────────────────────────────────────

    def _after_scene(self):
        header = Text("AFTER  —  RailFlow Optimised Co-Possession",
                       font_size=22, color=EMERALD, weight=BOLD)
        header.to_edge(UP, buff=0.4)

        sub = Text("All 3 departments share ONE block on the same corridor",
                   font_size=14, color=SLATE_LIGHT)
        sub.next_to(header, DOWN, buff=0.15)

        self.play(Write(header), FadeIn(sub), run_time=0.8)

        corridor_label = Text("Corridor: Kalyan – Kasara (COR-KYN-KSRA)",
                               font_size=14, color=SLATE_LIGHT)
        corridor_label.move_to(UP * 1.8)
        self.play(FadeIn(corridor_label), run_time=0.4)

        axis = self._draw_time_axis(y=-2.8)
        self.play(*[Create(m) for m in axis], run_time=0.6)

        # One combined block
        combined_bar = Rectangle(
            width=3.0, height=1.9,
            fill_color=EMERALD, fill_opacity=0.15,
            stroke_color=EMERALD, stroke_width=3,
        ).move_to(RIGHT * (-1.5) + UP * 0.0)

        combined_title = Text("COMBINED CO-POSSESSION BLOCK",
                              font_size=13, color=EMERALD, weight=BOLD)
        combined_title.move_to(combined_bar.get_top() + DOWN * 0.25)

        time_label = Text("01:00 – 03:30", font_size=16, color=EMERALD)
        time_label.move_to(combined_bar.get_center() + UP * 0.3)

        # Three department tags inside the block
        dept_tags = VGroup(
            self._dept_tag("Engineering (P.Way)", CYAN),
            self._dept_tag("Signal & Telecom (S&T)", PURPLE),
            self._dept_tag("Traction (OHE / 25kV)", AMBER),
        ).arrange(DOWN, buff=0.12).move_to(combined_bar.get_center() + DOWN * 0.2)

        self.play(GrowFromEdge(combined_bar, LEFT), run_time=0.7)
        self.play(Write(combined_title), FadeIn(time_label), run_time=0.5)
        self.play(LaggedStart(*[FadeIn(t, shift=RIGHT * 0.2) for t in dept_tags],
                              lag_ratio=0.25), run_time=0.8)
        self.wait(0.5)

        # Trains running callout on the right
        trains_box = RoundedRectangle(
            width=4.0, height=1.3, corner_radius=0.12,
            fill_color=SLATE_MID, fill_opacity=0.8,
            stroke_color=EMERALD, stroke_width=1.5,
        ).move_to(RIGHT * 3.8 + UP * 0.3)

        trains_text = VGroup(
            Text("Trains resume at 03:30", font_size=13, color=SLATE_LIGHT),
            Text("Zero extra disruption", font_size=14, color=EMERALD, weight=BOLD),
        ).arrange(DOWN, buff=0.1).move_to(trains_box.get_center())

        self.play(Create(trains_box), Write(trains_text), run_time=0.6)

        # Downtime callout
        downtime_box = RoundedRectangle(
            width=4.0, height=0.9, corner_radius=0.12,
            fill_color=EMERALD, fill_opacity=0.12,
            stroke_color=EMERALD, stroke_width=2,
        ).move_to(RIGHT * 3.8 + DOWN * 1.8)

        downtime_text = VGroup(
            Text("Total Track Downtime", font_size=13, color=SLATE_LIGHT),
            Text("150 minutes  (1 block)", font_size=20, color=EMERALD, weight=BOLD),
        ).arrange(DOWN, buff=0.05).move_to(downtime_box.get_center())

        self.play(Create(downtime_box), Write(downtime_text), run_time=0.7)
        self.wait(1.5)

        everything = VGroup(
            header, sub, corridor_label, combined_bar, combined_title,
            time_label, dept_tags, trains_box, trains_text,
            downtime_box, downtime_text, *axis,
        )
        self.play(FadeOut(everything), run_time=0.7)

    # ─────────────────────────────────────────────────────────────────────

    def _savings_card(self):
        # Final summary card
        title = Text("RailFlow Result", font_size=32,
                     color=CYAN, weight=BOLD)
        title.to_edge(UP, buff=0.6)
        self.play(Write(title), run_time=0.6)

        # Stats row
        stats = VGroup(
            self._stat_card("Track Downtime\nReduced By", "67%", EMERALD),
            self._stat_card("Blocks\nBefore", "3", RED),
            self._stat_card("Blocks\nAfter", "1", EMERALD),
            self._stat_card("Minutes\nSaved", "300", CYAN),
        ).arrange(RIGHT, buff=0.5).move_to(UP * 0.5)

        self.play(LaggedStart(*[FadeIn(s, shift=UP * 0.3) for s in stats],
                              lag_ratio=0.2), run_time=1.2)

        # Bottom tagline
        tagline = Text(
            "Coordinated maintenance = maximum asset availability = uninterrupted train operations",
            font_size=14, color=SLATE_LIGHT,
        ).move_to(DOWN * 2.0)

        rail_label = Text("RailFlow  ·  SIH 2026  ·  Problem Statement 26027",
                          font_size=13, color=SLATE_LIGHT)
        rail_label.to_edge(DOWN, buff=0.3)

        self.play(FadeIn(tagline), FadeIn(rail_label), run_time=0.8)
        self.wait(2.5)

    # ─────────────────────────────────────────────────────────────────────
    # Helper builders
    # ─────────────────────────────────────────────────────────────────────

    def _draw_time_axis(self, y):
        """Draw a 24h timeline axis."""
        line = Line(LEFT * 5.5 + UP * y, RIGHT * 5.5 + UP * y,
                    color=SLATE_MID, stroke_width=2)
        ticks = []
        labels = []
        for hour in range(0, 7):
            x = -5.0 + hour * (10.0 / 6)
            tick = Line(
                UP * (y + 0.12), UP * (y - 0.12),
                color=SLATE_LIGHT, stroke_width=1.5,
            ).move_to(RIGHT * x + UP * y)
            label = Text(f"{hour:02d}:00", font_size=10, color=SLATE_LIGHT)
            label.move_to(RIGHT * x + UP * (y - 0.35))
            ticks.append(tick)
            labels.append(label)

        axis_label = Text("Time →", font_size=12, color=SLATE_LIGHT)
        axis_label.move_to(RIGHT * 5.2 + UP * y)

        return [line, *ticks, *labels, axis_label]

    def _dept_tag(self, text, color):
        box = RoundedRectangle(
            width=3.2, height=0.35, corner_radius=0.08,
            fill_color=color, fill_opacity=0.18,
            stroke_color=color, stroke_width=1.5,
        )
        label = Text(text, font_size=11, color=color, weight=BOLD)
        label.move_to(box.get_center())
        return VGroup(box, label)

    def _stat_card(self, label_text, value_text, color):
        box = RoundedRectangle(
            width=2.4, height=2.0, corner_radius=0.18,
            fill_color=SLATE_DARK, fill_opacity=1.0,
            stroke_color=color, stroke_width=2.5,
        )
        value = Text(value_text, font_size=44, color=color, weight=BOLD)
        label = Text(label_text, font_size=13, color=SLATE_LIGHT)
        VGroup(value, label).arrange(DOWN, buff=0.15).move_to(box.get_center())
        return VGroup(box, value, label)
