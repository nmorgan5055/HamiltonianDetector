from __future__ import annotations

import math
from typing import Optional

from PySide6.QtGui import QColor, QFontMetrics


# ---------------------------------------------------------------------------
# Theme default colours
# ---------------------------------------------------------------------------

LIGHT_NODE_FILL = "#ffffff"
LIGHT_NODE_OUTLINE = "#000000"
LIGHT_EDGE = "#000000"

DARK_NODE_FILL = "#2b2b3b"
DARK_NODE_OUTLINE = "#aaaaaa"
DARK_EDGE = "#aaaaaa"


# ---------------------------------------------------------------------------
# Node
# ---------------------------------------------------------------------------

class Node:
    """Represents a graph vertex drawn as a labelled circle on the canvas."""

    _id_counter: int = 0

    def __init__(
        self, x: float, y: float, name: str = "", dark: bool = False
    ) -> None:
        Node._id_counter += 1
        self.id: int = Node._id_counter
        self.name: str = name if name else f"n{self.id}"
        self.x: float = x
        self.y: float = y
        self.outline_color: QColor = QColor()
        self.fill_color: QColor = QColor()
        self.apply_theme_defaults(dark)

    # ------------------------------------------------------------------
    # Geometry
    # ------------------------------------------------------------------

    MIN_RADIUS: int = 30
    PADDING: int = 12  # extra space around text inside circle

    def radius(self, fm: QFontMetrics) -> int:
        """
        Compute the smallest circle radius that fully contains the node label.
        The circle must enclose a rectangle of (text_width x text_height), so
        the minimum enclosing radius is half the diagonal, plus padding.
        """
        tw = fm.horizontalAdvance(self.name)
        th = fm.height()
        half_diag = math.ceil(math.hypot(tw / 2, th / 2))
        return max(self.MIN_RADIUS, half_diag + self.PADDING)

    def contains(self, x: float, y: float, fm: QFontMetrics) -> bool:
        """Return True if the point (x, y) falls inside this node's circle."""
        return math.hypot(x - self.x, y - self.y) <= self.radius(fm)

    # ------------------------------------------------------------------
    # Colour helpers
    # ------------------------------------------------------------------

    def text_color(self) -> QColor:
        """
        Return black or white for the label, chosen by the perceived
        brightness of the fill (ITU-R BT.601 luma) so text stays legible.
        """
        r = self.fill_color.red()
        g = self.fill_color.green()
        b = self.fill_color.blue()
        luma = 0.299 * r + 0.587 * g + 0.114 * b
        return QColor("#000000") if luma > 128 else QColor("#ffffff")

    def apply_theme_defaults(self, dark: bool) -> None:
        if dark:
            self.fill_color = QColor(DARK_NODE_FILL)
            self.outline_color = QColor(DARK_NODE_OUTLINE)
        else:
            self.fill_color = QColor(LIGHT_NODE_FILL)
            self.outline_color = QColor(LIGHT_NODE_OUTLINE)

    def has_theme_defaults(self, dark: bool) -> bool:
        """True if the node still uses the default colours of that theme."""
        fill, outline = (
            (DARK_NODE_FILL, DARK_NODE_OUTLINE) if dark
            else (LIGHT_NODE_FILL, LIGHT_NODE_OUTLINE)
        )
        return (
            self.fill_color == QColor(fill)
            and self.outline_color == QColor(outline)
        )

    # ------------------------------------------------------------------
    # Dunder
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        return f"Node(id={self.id}, name={self.name!r}, x={self.x:.1f}, y={self.y:.1f})"


# ---------------------------------------------------------------------------
# Edge
# ---------------------------------------------------------------------------

class Edge:
    """Represents a graph edge (optionally directed) between two Node objects."""

    _id_counter: int = 0

    def __init__(self, source: Node, target: Node, dark: bool = False) -> None:
        Edge._id_counter += 1
        self.id: int = Edge._id_counter
        self.source: Node = source
        self.target: Node = target
        self.name: str = ""
        self.color: QColor = QColor()
        self.apply_theme_defaults(dark)
        # None  → follow the canvas-level global setting
        # True  → always directed, regardless of global setting
        # False → always undirected, regardless of global setting
        self.directed_override: Optional[bool] = None

    # ------------------------------------------------------------------
    # Colour helpers
    # ------------------------------------------------------------------

    def apply_theme_defaults(self, dark: bool) -> None:
        self.color = QColor(DARK_EDGE if dark else LIGHT_EDGE)

    def has_theme_defaults(self, dark: bool) -> bool:
        return self.color == QColor(DARK_EDGE if dark else LIGHT_EDGE)

    # ------------------------------------------------------------------
    # Geometry
    # ------------------------------------------------------------------

    def endpoints(self, offset: float = 0.0) -> tuple[float, float, float, float]:
        """
        Centre-to-centre line, shifted *offset* pixels to the right of the
        direction of travel.  A non-zero offset is used to separate an edge
        from its reverse twin (A→B drawn alongside B→A).
        """
        x1, y1 = self.source.x, self.source.y
        x2, y2 = self.target.x, self.target.y
        if offset:
            length = math.hypot(x2 - x1, y2 - y1)
            if length:
                # Right-hand normal in screen coordinates (y grows downward).
                nx = -(y2 - y1) / length * offset
                ny = (x2 - x1) / length * offset
                x1, y1, x2, y2 = x1 + nx, y1 + ny, x2 + nx, y2 + ny
        return x1, y1, x2, y2

    def midpoint(self, offset: float = 0.0) -> tuple[float, float]:
        """Return the midpoint of the (possibly offset) edge line."""
        x1, y1, x2, y2 = self.endpoints(offset)
        return (x1 + x2) / 2, (y1 + y2) / 2

    def contains_point(
        self, x: float, y: float, threshold: float = 8.0, offset: float = 0.0
    ) -> bool:
        """
        Return True if (x, y) is within *threshold* pixels of the edge line
        segment.  Uses the standard point-to-segment distance formula.
        """
        x1, y1, x2, y2 = self.endpoints(offset)

        dx, dy = x2 - x1, y2 - y1
        length_sq = dx * dx + dy * dy

        if length_sq == 0:
            # Degenerate edge (source == target position)
            return math.hypot(x - x1, y - y1) <= threshold

        # Project (x, y) onto the segment, clamped to [0, 1]
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / length_sq))
        nearest_x = x1 + t * dx
        nearest_y = y1 + t * dy
        return math.hypot(x - nearest_x, y - nearest_y) <= threshold

    # ------------------------------------------------------------------
    # Dunder
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        direction = {None: "global", True: "directed", False: "undirected"}[
            self.directed_override
        ]
        return (
            f"Edge(id={self.id}, {self.source.name!r} -> {self.target.name!r},"
            f" name={self.name!r}, direction={direction})"
        )
