from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import Qt, QPoint, QPointF, QRectF, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QFontMetrics, QPainter, QPen, QPolygonF,
)
from PySide6.QtWidgets import (
    QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QLineEdit, QMenu, QMessageBox, QPushButton, QWidget,
)

from classes import Edge, Node
from hamiltonian import HamiltonianResult, find_hamiltonian_cycle


# ---------------------------------------------------------------------------
# Shared dialog helpers
# ---------------------------------------------------------------------------

def _style_color_button(btn: QPushButton, color: QColor) -> None:
    """Show *color* as the button's background, with readable text."""
    text_hex = "#000000" if color.lightnessF() > 0.5 else "#ffffff"
    btn.setText(color.name())
    btn.setStyleSheet(
        f"background-color: {color.name()}; color: {text_hex}; min-width: 90px;"
    )


def _ok_cancel(dialog: QDialog) -> QDialogButtonBox:
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    return buttons


# ---------------------------------------------------------------------------
# Node edit dialog
# ---------------------------------------------------------------------------

class NodeDialog(QDialog):
    """Modal dialog for editing a node's name and colours."""

    def __init__(
        self, node: Node, all_nodes: list[Node], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.node = node
        self.all_nodes = all_nodes
        self.setWindowTitle("Edit Node")
        self._outline_color = QColor(node.outline_color)
        self._fill_color = QColor(node.fill_color)

        form = QFormLayout(self)

        self.name_edit = QLineEdit(node.name)
        self.name_edit.selectAll()
        form.addRow("Name:", self.name_edit)

        self.outline_btn = QPushButton()
        _style_color_button(self.outline_btn, self._outline_color)
        self.outline_btn.clicked.connect(self._pick_outline)
        form.addRow("Outline colour:", self.outline_btn)

        self.fill_btn = QPushButton()
        _style_color_button(self.fill_btn, self._fill_color)
        self.fill_btn.clicked.connect(self._pick_fill)
        form.addRow("Fill colour:", self.fill_btn)

        form.addRow(_ok_cancel(self))

    def _pick_outline(self) -> None:
        c = QColorDialog.getColor(self._outline_color, self)
        if c.isValid():
            self._outline_color = c
            _style_color_button(self.outline_btn, c)

    def _pick_fill(self) -> None:
        c = QColorDialog.getColor(self._fill_color, self)
        if c.isValid():
            self._fill_color = c
            _style_color_button(self.fill_btn, c)

    def accept(self) -> None:
        """Reject duplicate names: nodes are identified by name elsewhere."""
        text = self.name_edit.text().strip()
        if text and any(
            n is not self.node and n.name == text for n in self.all_nodes
        ):
            QMessageBox.warning(
                self, "Duplicate name", f"Another node is already named {text!r}."
            )
            self.name_edit.setFocus()
            return
        super().accept()

    def apply(self) -> None:
        """Write validated dialog values back to the node."""
        text = self.name_edit.text().strip()
        if text:
            self.node.name = text
        self.node.outline_color = self._outline_color
        self.node.fill_color = self._fill_color


# ---------------------------------------------------------------------------
# Edge edit dialog
# ---------------------------------------------------------------------------

class EdgeDialog(QDialog):
    """Modal dialog for editing an edge's name, colour, endpoints and direction."""

    def __init__(
        self,
        edge: Edge,
        all_nodes: list[Node],
        all_edges: list[Edge],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.edge = edge
        self.all_nodes = all_nodes
        self.all_edges = all_edges
        self.setWindowTitle("Edit Edge")
        self._color = QColor(edge.color)

        form = QFormLayout(self)

        self.name_edit = QLineEdit(edge.name)
        form.addRow("Name:", self.name_edit)

        self.color_btn = QPushButton()
        _style_color_button(self.color_btn, self._color)
        self.color_btn.clicked.connect(self._pick_color)
        form.addRow("Colour:", self.color_btn)

        self.src_combo = self._node_combo(edge.source)
        form.addRow("From:", self.src_combo)

        self.tgt_combo = self._node_combo(edge.target)
        form.addRow("To:", self.tgt_combo)

        self.dir_combo = QComboBox()
        self.dir_combo.addItem("Follow global", None)
        self.dir_combo.addItem("Force directed", True)
        self.dir_combo.addItem("Force undirected", False)
        self.dir_combo.setCurrentIndex(self.dir_combo.findData(edge.directed_override))
        form.addRow("Direction:", self.dir_combo)

        form.addRow(_ok_cancel(self))

    def _node_combo(self, current: Node) -> QComboBox:
        combo = QComboBox()
        for n in self.all_nodes:
            combo.addItem(n.name, n)
        combo.setCurrentIndex(self.all_nodes.index(current))
        return combo

    def _pick_color(self) -> None:
        c = QColorDialog.getColor(self._color, self)
        if c.isValid():
            self._color = c
            _style_color_button(self.color_btn, c)

    def accept(self) -> None:
        """Refuse self-loops and duplicate edges."""
        src = self.src_combo.currentData()
        tgt = self.tgt_combo.currentData()
        problem = None
        if src is tgt:
            problem = "An edge must connect two different nodes."
        elif any(
            e is not self.edge and e.source is src and e.target is tgt
            for e in self.all_edges
        ):
            problem = f"There is already an edge from {src.name} to {tgt.name}."
        if problem:
            QMessageBox.warning(self, "Invalid edge", problem)
            return
        super().accept()

    def apply(self) -> None:
        """Write validated dialog values back to the edge."""
        self.edge.name = self.name_edit.text().strip()
        self.edge.color = self._color
        self.edge.source = self.src_combo.currentData()
        self.edge.target = self.tgt_combo.currentData()
        self.edge.directed_override = self.dir_combo.currentData()


# ---------------------------------------------------------------------------
# Graph canvas
# ---------------------------------------------------------------------------

class GraphCanvas(QWidget):
    """
    Interactive canvas for building and editing a graph.

    Modes
    -----
    node  — left-click empty canvas space to place a node
    edge  — left-click-drag from one node to another to create an edge;
            releasing on empty space (or pressing Esc) cancels the drag
    move  — left-click-drag a node to reposition it; edges follow

    Right-clicking a node or edge opens a context menu to edit or delete it.
    """

    # Emitted whenever nodes, edges or edge directions change, so MainWindow
    # can refresh the direction controls and drop a stale search result.
    graph_changed = Signal()

    # Arrowhead geometry constants
    _ARROW_LEN: int = 14
    _ARROW_HALF_ANGLE: float = math.radians(25)
    # How far an edge and its reverse twin are pushed apart, in pixels.
    _TWIN_OFFSET: float = 7.0

    _HIGHLIGHT_LIGHT = QColor("#16a34a")
    _HIGHLIGHT_DARK = QColor("#a6e3a1")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.nodes: list[Node] = []
        self.edges: list[Edge] = []

        self.mode: str = "node"
        self.dark_mode: bool = False
        self.global_directed: bool = False

        # Edge-creation drag state
        self._drag_source: Optional[Node] = None
        self._drag_pos: Optional[QPointF] = None

        # Node-move drag state
        self._moving_node: Optional[Node] = None
        self._move_offset: QPointF = QPointF(0.0, 0.0)

        # Last Hamiltonian cycle found (cleared whenever the graph changes)
        self._cycle_edge_ids: set[int] = set()
        self._cycle_node_ids: set[int] = set()

        self._font = QFont("Arial", 10)

        self.setMinimumSize(640, 480)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

    # ------------------------------------------------------------------
    # Public API (called by MainWindow)
    # ------------------------------------------------------------------

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self._cancel_interaction()

    def set_dark_mode(self, enabled: bool) -> None:
        """
        Switch theme.  Nodes and edges still wearing the previous theme's
        default colours are recoloured; customised colours are kept.
        """
        if enabled != self.dark_mode:
            for item in (*self.nodes, *self.edges):
                if item.has_theme_defaults(self.dark_mode):
                    item.apply_theme_defaults(enabled)
        self.dark_mode = enabled
        self.update()

    def set_global_directed(self, directed: bool) -> None:
        if directed != self.global_directed:
            self.global_directed = directed
            self._graph_changed()

    def force_all_directed(self, directed: bool) -> None:
        """Clear all per-edge overrides and set the global flag uniformly."""
        for edge in self.edges:
            edge.directed_override = None
        self.global_directed = directed
        self._graph_changed()

    def has_mixed_directionality(self) -> bool:
        """
        Return True when at least two edges have different effective
        directionality (i.e. the graph is a mix of directed and undirected
        edges after applying per-edge overrides).
        """
        return len({self.edge_is_directed(e) for e in self.edges}) > 1

    def edge_is_directed(self, edge: Edge) -> bool:
        if edge.directed_override is not None:
            return edge.directed_override
        return self.global_directed

    def clear(self) -> None:
        """Remove every node and edge."""
        self._cancel_interaction()
        self.nodes.clear()
        self.edges.clear()
        self._graph_changed()

    def find_hamiltonian_cycle(self, max_states: int) -> HamiltonianResult:
        """Run the solver on the current graph and highlight any cycle found."""
        index = {node.id: i for i, node in enumerate(self.nodes)}
        triples = [
            (index[e.source.id], index[e.target.id], self.edge_is_directed(e))
            for e in self.edges
        ]
        result = find_hamiltonian_cycle(len(self.nodes), triples, max_states)

        self._clear_highlight()
        if result.found:
            self._cycle_node_ids = {self.nodes[i].id for i in result.cycle}
            self._cycle_edge_ids = {self.edges[i].id for i in result.edges}
        self.update()
        return result

    def node_name(self, index: int) -> str:
        return self.nodes[index].name

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _graph_changed(self) -> None:
        self._clear_highlight()
        self.graph_changed.emit()
        self.update()

    def _clear_highlight(self) -> None:
        self._cycle_edge_ids.clear()
        self._cycle_node_ids.clear()

    def _cancel_interaction(self) -> None:
        self._drag_source = None
        self._drag_pos = None
        self._moving_node = None
        self.update()

    def _fm(self) -> QFontMetrics:
        return QFontMetrics(self._font)

    def _highlight_color(self) -> QColor:
        return self._HIGHLIGHT_DARK if self.dark_mode else self._HIGHLIGHT_LIGHT

    def _find_edge(self, source: Node, target: Node) -> Optional[Edge]:
        for e in self.edges:
            if e.source is source and e.target is target:
                return e
        return None

    def _edge_offset(self, edge: Edge) -> float:
        """Separate an edge from its reverse twin so both stay visible."""
        if self._find_edge(edge.target, edge.source):
            return self._TWIN_OFFSET
        return 0.0

    def _node_at(self, x: float, y: float) -> Optional[Node]:
        """Return the topmost node whose circle contains (x, y), or None."""
        fm = self._fm()
        for node in reversed(self.nodes):
            if node.contains(x, y, fm):
                return node
        return None

    def _edge_at(self, x: float, y: float) -> Optional[Edge]:
        """
        Return the topmost edge whose line segment is within click threshold
        of (x, y).  Returns None if a node is under the cursor.
        """
        if self._node_at(x, y):
            return None
        for edge in reversed(self.edges):
            if edge.contains_point(x, y, offset=self._edge_offset(edge)):
                return edge
        return None

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # Background
        bg = QColor("#1e1e2e") if self.dark_mode else QColor("#ffffff")
        painter.fillRect(self.rect(), bg)

        painter.setFont(self._font)
        fm = self._fm()

        if not self.nodes:
            self._draw_empty_hint(painter)

        # Draw edges beneath nodes
        for edge in self.edges:
            self._draw_edge(painter, edge, fm)

        # Drag-preview line while creating an edge
        if self._drag_source and self._drag_pos:
            drag_color = QColor("#aaaaaa") if self.dark_mode else QColor("#000000")
            pen = QPen(drag_color, 1.5, Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawLine(
                QPointF(self._drag_source.x, self._drag_source.y),
                self._drag_pos,
            )

        # Draw nodes on top
        for node in self.nodes:
            self._draw_node(painter, node, fm)

    def _draw_empty_hint(self, painter: QPainter) -> None:
        painter.setPen(QColor("#6c7086") if self.dark_mode else QColor("#9ca3af"))
        hint = (
            "Click anywhere to add a node"
            if self.mode == "node"
            else "Switch to Node mode (N) and click to add nodes"
        )
        painter.drawText(QRectF(self.rect()), Qt.AlignCenter, hint)

    def _draw_node(self, painter: QPainter, node: Node, fm: QFontMetrics) -> None:
        r = node.radius(fm)

        if node.id in self._cycle_node_ids:
            outline = QPen(self._highlight_color(), 4)
        else:
            outline = QPen(node.outline_color, 2)
        painter.setBrush(QBrush(node.fill_color))
        painter.setPen(outline)
        painter.drawEllipse(QPointF(node.x, node.y), r, r)

        painter.setPen(QPen(node.text_color()))
        tw = fm.horizontalAdvance(node.name)
        # Centre text vertically: shift down by half of (ascent - descent)
        ty = node.y + (fm.ascent() - fm.descent()) / 2
        painter.drawText(QPointF(node.x - tw / 2, ty), node.name)

    def _draw_edge(self, painter: QPainter, edge: Edge, fm: QFontMetrics) -> None:
        offset = self._edge_offset(edge)
        x1, y1, x2, y2 = edge.endpoints(offset)

        # Skip degenerate edges (nodes at identical position)
        dist = math.hypot(x2 - x1, y2 - y1)
        if dist < 1:
            return

        angle = math.atan2(y2 - y1, x2 - x1)
        cos_a, sin_a = math.cos(angle), math.sin(angle)

        # Where the (possibly offset) line crosses each node's circle.
        r1 = edge.source.radius(fm)
        r2 = edge.target.radius(fm)
        d1 = math.sqrt(max(r1 * r1 - offset * offset, 0.0))
        d2 = math.sqrt(max(r2 * r2 - offset * offset, 0.0))
        if d1 + d2 >= dist:
            return  # circles overlap: nothing visible to draw

        sx, sy = x1 + d1 * cos_a, y1 + d1 * sin_a
        ex, ey = x2 - d2 * cos_a, y2 - d2 * sin_a

        highlighted = edge.id in self._cycle_edge_ids
        color = self._highlight_color() if highlighted else edge.color
        painter.setPen(QPen(color, 4 if highlighted else 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawLine(QPointF(sx, sy), QPointF(ex, ey))

        if self.edge_is_directed(edge):
            self._draw_arrowhead(painter, ex, ey, angle, color)

        # Label slightly above the midpoint
        if edge.name:
            mx, my = edge.midpoint(offset)
            label_color = QColor("#ffffff") if self.dark_mode else QColor("#000000")
            painter.setPen(QPen(label_color))
            tw = fm.horizontalAdvance(edge.name)
            painter.drawText(QPointF(mx - tw / 2, my - 6), edge.name)

    def _draw_arrowhead(
        self,
        painter: QPainter,
        tip_x: float,
        tip_y: float,
        angle: float,
        color: QColor,
    ) -> None:
        """Draw a filled triangular arrowhead at (tip_x, tip_y)."""
        base_angle_l = angle + math.pi - self._ARROW_HALF_ANGLE
        base_angle_r = angle + math.pi + self._ARROW_HALF_ANGLE

        tip = QPointF(tip_x, tip_y)
        left = QPointF(
            tip_x + self._ARROW_LEN * math.cos(base_angle_l),
            tip_y + self._ARROW_LEN * math.sin(base_angle_l),
        )
        right = QPointF(
            tip_x + self._ARROW_LEN * math.cos(base_angle_r),
            tip_y + self._ARROW_LEN * math.sin(base_angle_r),
        )

        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(color))
        painter.drawPolygon(QPolygonF([tip, left, right]))

    # ------------------------------------------------------------------
    # Mouse / keyboard events
    # ------------------------------------------------------------------

    def mousePressEvent(self, event) -> None:
        pos = event.position()
        x, y = pos.x(), pos.y()

        if event.button() == Qt.LeftButton:
            if self.mode == "node":
                if not self._node_at(x, y):
                    self.nodes.append(Node(x, y, dark=self.dark_mode))
                    self._graph_changed()

            elif self.mode == "edge":
                hit = self._node_at(x, y)
                if hit:
                    self._drag_source = hit
                    self._drag_pos = pos

            elif self.mode == "move":
                hit = self._node_at(x, y)
                if hit:
                    self._moving_node = hit
                    self._move_offset = QPointF(x - hit.x, y - hit.y)

        elif event.button() == Qt.RightButton:
            self._cancel_interaction()
            self._show_context_menu(x, y, event.globalPosition().toPoint())

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        x, y = pos.x(), pos.y()

        if self.mode == "edge" and self._drag_source:
            self._drag_pos = pos
            self.update()

        elif self.mode == "move" and self._moving_node:
            # Keep the node's centre inside the canvas.
            nx = x - self._move_offset.x()
            ny = y - self._move_offset.y()
            self._moving_node.x = min(max(nx, 0.0), float(self.width()))
            self._moving_node.y = min(max(ny, 0.0), float(self.height()))
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        x, y = event.position().x(), event.position().y()

        if event.button() == Qt.LeftButton:
            if self.mode == "edge" and self._drag_source:
                source = self._drag_source
                target = self._node_at(x, y)
                # Cancel the drag regardless of whether an edge is created
                self._cancel_interaction()
                if (
                    target
                    and target is not source
                    and not self._find_edge(source, target)
                ):
                    self.edges.append(Edge(source, target, dark=self.dark_mode))
                    self._graph_changed()

            elif self.mode == "move":
                self._moving_node = None

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self._cancel_interaction()
        else:
            super().keyPressEvent(event)

    # ------------------------------------------------------------------
    # Context menu
    # ------------------------------------------------------------------

    def _show_context_menu(self, x: float, y: float, global_pos: QPoint) -> None:
        node = self._node_at(x, y)
        edge = None if node else self._edge_at(x, y)

        menu = QMenu(self)

        if node:
            edit_action = menu.addAction("Edit node…")
            menu.addSeparator()
            delete_action = menu.addAction("Delete node")
            chosen = menu.exec(global_pos)

            if chosen == edit_action:
                dlg = NodeDialog(node, self.nodes, self)
                if dlg.exec():
                    dlg.apply()
                    self._graph_changed()

            elif chosen == delete_action:
                # Remove all edges connected to this node
                self.edges = [
                    e for e in self.edges
                    if e.source is not node and e.target is not node
                ]
                self.nodes.remove(node)
                self._graph_changed()

        elif edge:
            edit_action = menu.addAction("Edit edge…")
            menu.addSeparator()
            delete_action = menu.addAction("Delete edge")
            chosen = menu.exec(global_pos)

            if chosen == edit_action:
                dlg = EdgeDialog(edge, self.nodes, self.edges, self)
                if dlg.exec():
                    dlg.apply()
                    self._graph_changed()

            elif chosen == delete_action:
                self.edges.remove(edge)
                self._graph_changed()
