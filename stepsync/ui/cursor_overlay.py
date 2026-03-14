from __future__ import annotations

try:
    import AppKit
    import Foundation
    import Quartz
    import objc
except ModuleNotFoundError:
    AppKit = None
    Foundation = None
    Quartz = None
    objc = None


if AppKit is not None and Foundation is not None and objc is not None:
    class CursorHighlightView(AppKit.NSView):
        def isOpaque(self):  # noqa: N802
            return False

        def drawRect_(self, _rect):  # noqa: N802
            bounds = self.bounds()
            AppKit.NSColor.clearColor().setFill()
            AppKit.NSRectFill(bounds)

            inset = 3.0
            outer_bounds = Foundation.NSInsetRect(bounds, inset, inset)
            inner_bounds = Foundation.NSInsetRect(bounds, 18.0, 18.0)

            ring = AppKit.NSBezierPath.bezierPathWithOvalInRect_(outer_bounds)
            ring.setLineWidth_(4.0)
            AppKit.NSColor.colorWithCalibratedRed_green_blue_alpha_(1.0, 0.23, 0.19, 0.88).setStroke()
            ring.stroke()

            center_dot = AppKit.NSBezierPath.bezierPathWithOvalInRect_(inner_bounds)
            AppKit.NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.92).setFill()
            center_dot.fill()
            AppKit.NSColor.colorWithCalibratedRed_green_blue_alpha_(1.0, 0.23, 0.19, 1.0).setStroke()
            center_dot.setLineWidth_(2.5)
            center_dot.stroke()


class CursorHighlightOverlay:
    def __init__(self, logger=None, diameter: float = 54.0) -> None:
        self._logger = logger or (lambda _message: None)
        self._diameter = diameter
        self._window = None
        self._visible = False

    @staticmethod
    def is_supported() -> bool:
        return AppKit is not None and Foundation is not None and objc is not None and Quartz is not None

    @staticmethod
    def frame_for_cursor(cursor_x: float, cursor_y: float, diameter: float) -> tuple[float, float, float, float]:
        radius = diameter / 2.0
        return (cursor_x - radius, cursor_y - radius, diameter, diameter)

    def show(self) -> None:
        if not self.is_supported():
            return

        if self._window is None:
            self._window = self._build_window()

        self._window.orderFrontRegardless()
        self._window.contentView().setNeedsDisplay_(True)
        self._visible = True
        self.update_position()

    def hide(self) -> None:
        if self._window is not None:
            self._window.orderOut_(None)
        self._visible = False

    def update_position(self) -> None:
        if not self.is_supported() or self._window is None or not self._visible:
            return

        location = AppKit.NSEvent.mouseLocation()
        frame = self.frame_for_cursor(location.x, location.y, self._diameter)
        self._window.setFrame_display_(frame, True)
        self._window.orderFrontRegardless()
        self._window.contentView().setNeedsDisplay_(True)

    def _build_window(self):
        style_mask = AppKit.NSWindowStyleMaskBorderless | AppKit.NSWindowStyleMaskNonactivatingPanel
        frame = Foundation.NSMakeRect(0.0, 0.0, self._diameter, self._diameter)
        window = AppKit.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            frame,
            style_mask,
            AppKit.NSBackingStoreBuffered,
            False,
        )
        window.setOpaque_(False)
        window.setBackgroundColor_(AppKit.NSColor.clearColor())
        window.setAlphaValue_(1.0)
        window.setHasShadow_(False)
        window.setIgnoresMouseEvents_(True)
        window.setReleasedWhenClosed_(False)
        window.setHidesOnDeactivate_(False)
        window.setFloatingPanel_(True)
        window.setBecomesKeyOnlyIfNeeded_(False)
        window.setWorksWhenModal_(True)
        window.setLevel_(Quartz.CGWindowLevelForKey(Quartz.kCGScreenSaverWindowLevelKey))
        behavior = (
            AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
            | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
            | AppKit.NSWindowCollectionBehaviorIgnoresCycle
            | AppKit.NSWindowCollectionBehaviorMoveToActiveSpace
            | AppKit.NSWindowCollectionBehaviorStationary
        )
        window.setCollectionBehavior_(behavior)
        view = CursorHighlightView.alloc().initWithFrame_(frame)
        view.setWantsLayer_(True)
        window.setContentView_(view)
        return window
