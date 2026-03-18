from __future__ import annotations

from dataclasses import dataclass
import math

from PIL import Image, ImageDraw, ImageFilter, ImageTk

TOOLBAR_BG = "#101522"
TOOLBAR_BORDER = "#25314d"
BUTTON_TEXT = "#f8fafc"
BUTTON_BG = "#334155"
BUTTON_HOVER = "#475569"
BUTTON_ACTIVE = "#f97316"
BUTTON_ACTIVE_HOVER = "#ea580c"
CONFIRM_BG = "#16a34a"
CONFIRM_HOVER = "#15803d"
CANCEL_BG = "#4b5563"
CANCEL_HOVER = "#374151"


@dataclass(slots=True)
class ScreenRegion:
    left: int
    top: int
    width: int
    height: int


@dataclass(slots=True)
class AnnotationStroke:
    points: list[tuple[int, int]]
    color: tuple[int, int, int, int] = (255, 59, 48, 255)
    width: int = 5


@dataclass(slots=True)
class ArrowAnnotation:
    start: tuple[int, int]
    end: tuple[int, int]
    color: tuple[int, int, int, int] = (255, 59, 48, 255)
    width: int = 5


@dataclass(slots=True)
class ShapeAnnotation:
    kind: str
    start: tuple[int, int]
    end: tuple[int, int]
    color: tuple[int, int, int, int] = (255, 59, 48, 255)
    width: int = 5


@dataclass(slots=True)
class TextAnnotation:
    position: tuple[int, int]
    text: str
    color: tuple[int, int, int, int] = (255, 59, 48, 255)


@dataclass(slots=True)
class BlurAnnotation:
    region: ScreenRegion
    radius: int = 12


def normalize_region(start_x: int, start_y: int, end_x: int, end_y: int) -> ScreenRegion:
    left = min(start_x, end_x)
    top = min(start_y, end_y)
    width = abs(end_x - start_x)
    height = abs(end_y - start_y)
    return ScreenRegion(left=left, top=top, width=width, height=height)


def render_annotated_crop(
    frozen_image: Image.Image,
    region: ScreenRegion,
    annotations: list[object],
) -> Image.Image:
    cropped = frozen_image.crop(
        (
            region.left,
            region.top,
            region.left + region.width,
            region.top + region.height,
        )
    ).copy()
    draw = ImageDraw.Draw(cropped, "RGBA")
    for annotation in annotations:
        if isinstance(annotation, AnnotationStroke):
            translated_points = [
                (x - region.left, y - region.top)
                for x, y in annotation.points
                if region.left <= x <= region.left + region.width and region.top <= y <= region.top + region.height
            ]
            if len(translated_points) >= 2:
                draw.line(translated_points, fill=annotation.color, width=annotation.width, joint="curve")
            continue

        if isinstance(annotation, ArrowAnnotation):
            start = (annotation.start[0] - region.left, annotation.start[1] - region.top)
            end = (annotation.end[0] - region.left, annotation.end[1] - region.top)
            _draw_arrow(draw, start, end, annotation.color, annotation.width)
            continue

        if isinstance(annotation, ShapeAnnotation):
            bounds = (
                annotation.start[0] - region.left,
                annotation.start[1] - region.top,
                annotation.end[0] - region.left,
                annotation.end[1] - region.top,
            )
            normalized_bounds = (
                min(bounds[0], bounds[2]),
                min(bounds[1], bounds[3]),
                max(bounds[0], bounds[2]),
                max(bounds[1], bounds[3]),
            )
            if annotation.kind == "rectangle":
                draw.rectangle(normalized_bounds, outline=annotation.color, width=annotation.width)
            elif annotation.kind == "ellipse":
                draw.ellipse(normalized_bounds, outline=annotation.color, width=annotation.width)
            continue

        if isinstance(annotation, TextAnnotation):
            draw.text(
                (annotation.position[0] - region.left, annotation.position[1] - region.top),
                annotation.text,
                fill=annotation.color,
            )
            continue

        if isinstance(annotation, BlurAnnotation):
            blur_region = annotation.region
            translated_region = (
                max(0, blur_region.left - region.left),
                max(0, blur_region.top - region.top),
                min(cropped.width, blur_region.left - region.left + blur_region.width),
                min(cropped.height, blur_region.top - region.top + blur_region.height),
            )
            if translated_region[2] > translated_region[0] and translated_region[3] > translated_region[1]:
                blurred_part = cropped.crop(translated_region).filter(ImageFilter.GaussianBlur(annotation.radius))
                cropped.paste(blurred_part, translated_region)
    return cropped


def _draw_arrow(draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int], color, width: int) -> None:
    draw.line((start, end), fill=color, width=width)
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    head_length = 18 + width
    left = (
        end[0] - head_length * math.cos(angle - math.pi / 6),
        end[1] - head_length * math.sin(angle - math.pi / 6),
    )
    right = (
        end[0] - head_length * math.cos(angle + math.pi / 6),
        end[1] - head_length * math.sin(angle + math.pi / 6),
    )
    draw.polygon([end, left, right], fill=color)


class FrozenRegionSelector:
    def __init__(self, owner, frozen_image: Image.Image, logger=None, screen_offset: tuple[int, int] = (0, 0)) -> None:
        self._owner = owner
        self._frozen_image = frozen_image
        self._logger = logger or (lambda _message: None)
        self._screen_offset = screen_offset
        self._overlay = None
        self._canvas = None
        self._photo_image = None
        self._selection_rect = None
        self._start_x = 0
        self._start_y = 0
        self._current_region: ScreenRegion | None = None
        self._mode = "select"
        self._annotations: list[object] = []
        self._active_stroke: AnnotationStroke | None = None
        self._active_shape = None
        self._active_preview_id = None
        self._annotation_preview_ids: list[int] = []
        self._on_complete = None
        self._on_cancel = None
        self._tool_buttons: dict[str, object] = {}
        self._confirm_button = None
        self._cancel_button = None
        self._button_window = None
        self._button_frame = None
        self._line_width_var = None
        self._line_width_spinbox = None
        self._color_button = None
        self._color_preview = None
        self._selected_color_rgba = (255, 59, 48, 255)
        self._selected_color_hex = "#ff3b30"

    def open(self, on_complete: callable, on_cancel: callable | None = None) -> None:
        self._on_complete = on_complete
        self._on_cancel = on_cancel or (lambda: None)
        import tkinter as tk

        overlay = tk.Toplevel()
        self._overlay = overlay
        overlay.withdraw()
        overlay.overrideredirect(True)
        overlay.attributes("-topmost", True)
        # Use explicit geometry to span the full virtual screen (all monitors).
        # -fullscreen only covers the primary monitor on Windows.
        offset_x, offset_y = self._screen_offset
        overlay.geometry(
            f"{self._frozen_image.width}x{self._frozen_image.height}+{offset_x}+{offset_y}"
        )
        overlay.configure(cursor="crosshair")
        overlay.lift()

        canvas = tk.Canvas(
            overlay,
            width=self._frozen_image.width,
            height=self._frozen_image.height,
            highlightthickness=0,
            cursor="crosshair",
        )
        canvas.pack(fill="both", expand=True)
        self._canvas = canvas
        self._photo_image = ImageTk.PhotoImage(self._frozen_image)
        canvas.create_image(0, 0, anchor="nw", image=self._photo_image)
        canvas.bind("<ButtonPress-1>", self._handle_press)
        canvas.bind("<B1-Motion>", self._handle_drag)
        canvas.bind("<ButtonRelease-1>", self._handle_release)
        overlay.bind("<Escape>", self._handle_cancel)
        overlay.bind("<Return>", self._handle_confirm)
        overlay.deiconify()
        overlay.lift()
        overlay.grab_set()
        overlay.focus_force()
        self._build_action_buttons()
        self._keep_on_top()
        self._logger("Frozen region selector opened. Drag to choose the screenshot area, then confirm.")

    def _build_action_buttons(self) -> None:
        if self._overlay is None or self._canvas is None:
            return
        import tkinter as tk

        button_frame = tk.Frame(
            self._overlay,
            bg=TOOLBAR_BG,
            bd=1,
            highlightthickness=1,
            highlightbackground=TOOLBAR_BORDER,
            highlightcolor=TOOLBAR_BORDER,
            padx=8,
            pady=8,
        )
        self._button_frame = button_frame
        for tool_name, label in (
            ("select", "Select Area"),
            ("freehand", "Freehand"),
            ("arrow", "Arrow"),
            ("rectangle", "Rectangle"),
            ("ellipse", "Circle"),
            ("text", "Text"),
            ("blur", "Blur"),
        ):
            button = tk.Button(
                button_frame,
                text=label,
                command=lambda value=tool_name: self._set_mode(value),
                bg=BUTTON_BG,
                fg=BUTTON_TEXT,
                activebackground=BUTTON_HOVER,
                activeforeground=BUTTON_TEXT,
                disabledforeground="#cbd5e1",
                relief="flat",
                bd=0,
                highlightthickness=0,
                padx=8,
                pady=5,
                font=("Helvetica", 11, "bold"),
                cursor="hand2",
            )
            button.pack(side="left", padx=(0, 4))
            self._tool_buttons[tool_name] = button
        width_label = tk.Label(
            button_frame,
            text="Line",
            bg=TOOLBAR_BG,
            fg="#cbd5e1",
            font=("Helvetica", 10, "bold"),
        )
        width_label.pack(side="left", padx=(4, 4))
        self._line_width_var = tk.StringVar(value="5")
        self._line_width_spinbox = tk.Spinbox(
            button_frame,
            from_=1,
            to=24,
            width=2,
            textvariable=self._line_width_var,
            justify="center",
            relief="flat",
            bd=0,
            buttonbackground="#cbd5e1",
            highlightthickness=1,
            highlightbackground=TOOLBAR_BORDER,
            highlightcolor=TOOLBAR_BORDER,
            font=("Helvetica", 10, "bold"),
        )
        self._line_width_spinbox.pack(side="left", padx=(0, 6))
        self._color_preview = tk.Label(
            button_frame,
            width=2,
            bg=self._selected_color_hex,
            relief="ridge",
            bd=1,
            highlightthickness=1,
            highlightbackground=TOOLBAR_BORDER,
        )
        self._color_preview.pack(side="left", padx=(0, 4), ipadx=4)
        self._color_button = tk.Button(
            button_frame,
            text="Color",
            command=self._choose_color,
            bg=BUTTON_BG,
            fg=BUTTON_TEXT,
            activebackground=BUTTON_HOVER,
            activeforeground=BUTTON_TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=8,
            pady=5,
            font=("Helvetica", 11, "bold"),
            cursor="hand2",
        )
        self._color_button.pack(side="left", padx=(0, 6))
        confirm_button = tk.Button(
            button_frame,
            text="Confirm Capture",
            command=self._handle_confirm,
            state="disabled",
            bg=CONFIRM_BG,
            fg=BUTTON_TEXT,
            activebackground=CONFIRM_HOVER,
            activeforeground=BUTTON_TEXT,
            disabledforeground="#dcfce7",
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=10,
            pady=5,
            font=("Helvetica", 11, "bold"),
            cursor="hand2",
        )
        confirm_button.pack(side="left", padx=(0, 6))
        cancel_button = tk.Button(
            button_frame,
            text="Cancel",
            command=self._handle_cancel,
            bg=CANCEL_BG,
            fg=BUTTON_TEXT,
            activebackground=CANCEL_HOVER,
            activeforeground=BUTTON_TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=10,
            pady=5,
            font=("Helvetica", 11, "bold"),
            cursor="hand2",
        )
        cancel_button.pack(side="left")
        self._confirm_button = confirm_button
        self._cancel_button = cancel_button
        self._button_window = self._canvas.create_window(
            24,
            24,
            anchor="nw",
            window=button_frame,
            state="hidden",
        )
        self._apply_mode_styles()

    def _keep_on_top(self) -> None:
        if self._overlay is None:
            return
        try:
            self._overlay.lift()
            self._overlay.attributes("-topmost", True)
        except Exception:  # noqa: BLE001
            return
        self._overlay.after(150, self._keep_on_top)

    def _handle_press(self, event) -> None:
        if self._mode == "freehand":
            self._start_stroke(int(event.x), int(event.y))
            return
        if self._mode in {"arrow", "rectangle", "ellipse", "blur"}:
            self._start_shape(int(event.x), int(event.y))
            return
        if self._mode == "text":
            self._add_text_annotation(int(event.x), int(event.y))
            return
        self._start_x = int(event.x)
        self._start_y = int(event.y)
        self._current_region = None
        if self._selection_rect is not None and self._canvas is not None:
            self._canvas.delete(self._selection_rect)
        if self._canvas is not None:
            self._selection_rect = self._canvas.create_rectangle(
                self._start_x,
                self._start_y,
                self._start_x,
                self._start_y,
                outline="#ff3b30",
                width=3,
            )
            if self._button_window is not None:
                self._canvas.itemconfigure(self._button_window, state="hidden")
        if self._confirm_button is not None:
            self._confirm_button.configure(state="disabled")

    def _handle_drag(self, event) -> None:
        if self._mode == "freehand":
            self._extend_stroke(int(event.x), int(event.y))
            return
        if self._mode in {"arrow", "rectangle", "ellipse", "blur"}:
            self._extend_shape(int(event.x), int(event.y))
            return
        if self._canvas is None or self._selection_rect is None:
            return
        self._canvas.coords(self._selection_rect, self._start_x, self._start_y, int(event.x), int(event.y))

    def _handle_release(self, event) -> None:
        if self._mode == "freehand":
            self._finish_stroke()
            return
        if self._mode in {"arrow", "rectangle", "ellipse", "blur"}:
            self._finish_shape(int(event.x), int(event.y))
            return
        region = normalize_region(self._start_x, self._start_y, int(event.x), int(event.y))
        if region.width < 5 or region.height < 5:
            self._logger("Frozen region selection was too small. Drag a larger area or cancel.")
            return
        self._current_region = region
        self._position_action_buttons(region)
        if self._confirm_button is not None:
            self._confirm_button.configure(state="normal")
        self._logger("Area selected. Choose a tool, annotate if needed, then confirm.")

    def _position_action_buttons(self, region: ScreenRegion) -> None:
        if self._canvas is None or self._button_window is None:
            return
        self._canvas.update_idletasks()
        toolbar_width = self._button_frame.winfo_reqwidth() if self._button_frame is not None else 0
        toolbar_height = self._button_frame.winfo_reqheight() if self._button_frame is not None else 48
        if toolbar_width <= 0:
            toolbar_width = 520
        button_x = max(16, min(region.left, self._frozen_image.width - toolbar_width - 16))
        preferred_above = region.top - toolbar_height - 10
        if preferred_above >= 16:
            button_y = preferred_above
        else:
            button_y = min(max(16, region.top + region.height + 10), self._frozen_image.height - toolbar_height - 16)
        self._canvas.coords(self._button_window, button_x, button_y)
        self._canvas.itemconfigure(self._button_window, state="normal")

    def _handle_confirm(self, _event=None) -> None:
        if self._current_region is None:
            return
        final_image = render_annotated_crop(
            self._frozen_image,
            self._current_region,
            self._annotations,
        )
        self._close()
        self._on_complete(final_image)

    def _handle_cancel(self, _event=None) -> None:
        self._close()
        self._on_cancel()

    def _set_mode(self, mode: str) -> None:
        if mode != "select" and self._current_region is None:
            self._logger("Select an area before using annotation tools.")
            return
        self._mode = mode
        self._apply_mode_styles()

    def _apply_mode_styles(self) -> None:
        if self._overlay is None:
            return
        cursor = "crosshair" if self._mode == "select" else "pencil"
        self._overlay.configure(cursor=cursor)
        if self._canvas is not None:
            self._canvas.configure(cursor=cursor)
        for tool_name, button in self._tool_buttons.items():
            if self._mode == tool_name:
                button.configure(bg=BUTTON_ACTIVE, activebackground=BUTTON_ACTIVE_HOVER)
            else:
                button.configure(bg=BUTTON_BG, activebackground=BUTTON_HOVER)

    def _start_stroke(self, x: int, y: int) -> None:
        if self._current_region is None or not self._point_inside_region(x, y, self._current_region):
            return
        self._active_stroke = AnnotationStroke(
            points=[(x, y)],
            color=self._selected_color_rgba,
            width=self._current_line_width(),
        )

    def _extend_stroke(self, x: int, y: int) -> None:
        if self._active_stroke is None or self._canvas is None or self._current_region is None:
            return
        if not self._point_inside_region(x, y, self._current_region):
            return
        last_x, last_y = self._active_stroke.points[-1]
        self._active_stroke.points.append((x, y))
        line_id = self._canvas.create_line(
            last_x,
            last_y,
            x,
            y,
            fill=self._selected_color_hex,
            width=self._active_stroke.width,
            capstyle="round",
            smooth=True,
        )
        self._annotation_preview_ids.append(line_id)

    def _finish_stroke(self) -> None:
        if self._active_stroke is None:
            return
        if len(self._active_stroke.points) >= 2:
            self._annotations.append(self._active_stroke)
        self._active_stroke = None

    def _start_shape(self, x: int, y: int) -> None:
        if self._current_region is None or not self._point_inside_region(x, y, self._current_region):
            return
        self._start_x = x
        self._start_y = y
        if self._active_preview_id is not None and self._canvas is not None:
            self._canvas.delete(self._active_preview_id)
        if self._canvas is None:
            return
        line_width = self._current_line_width()
        if self._mode == "arrow":
            self._active_preview_id = self._canvas.create_line(
                x,
                y,
                x,
                y,
                fill=self._selected_color_hex,
                width=line_width,
                arrow="last",
            )
        elif self._mode == "blur":
            self._active_preview_id = self._canvas.create_rectangle(
                x,
                y,
                x,
                y,
                outline=self._selected_color_hex,
                width=max(2, line_width),
                stipple="gray50",
                fill=self._selected_color_hex,
            )
        else:
            create_fn = self._canvas.create_rectangle if self._mode == "rectangle" else self._canvas.create_oval
            self._active_preview_id = create_fn(
                x,
                y,
                x,
                y,
                outline=self._selected_color_hex,
                width=line_width,
            )

    def _extend_shape(self, x: int, y: int) -> None:
        if self._canvas is None or self._active_preview_id is None:
            return
        self._canvas.coords(self._active_preview_id, self._start_x, self._start_y, x, y)

    def _finish_shape(self, x: int, y: int) -> None:
        if self._current_region is None or self._active_preview_id is None:
            return
        normalized = normalize_region(self._start_x, self._start_y, x, y)
        if normalized.width < 5 or normalized.height < 5:
            if self._canvas is not None:
                self._canvas.delete(self._active_preview_id)
            self._active_preview_id = None
            return
        if self._mode == "arrow":
            self._annotations.append(
                ArrowAnnotation(
                    start=(self._start_x, self._start_y),
                    end=(x, y),
                    color=self._selected_color_rgba,
                    width=self._current_line_width(),
                )
            )
        elif self._mode == "blur":
            self._annotations.append(BlurAnnotation(region=normalized))
        elif self._mode in {"rectangle", "ellipse"}:
            self._annotations.append(
                ShapeAnnotation(
                    kind=self._mode,
                    start=(self._start_x, self._start_y),
                    end=(x, y),
                    color=self._selected_color_rgba,
                    width=self._current_line_width(),
                )
            )
        self._annotation_preview_ids.append(self._active_preview_id)
        self._active_preview_id = None

    def _add_text_annotation(self, x: int, y: int) -> None:
        if self._current_region is None or not self._point_inside_region(x, y, self._current_region):
            return
        import tkinter.simpledialog as simpledialog

        text = simpledialog.askstring(
            "Insert Text",
            "Text to place on the screenshot:",
            parent=self._overlay,
        )
        if not text:
            return
        if self._canvas is not None:
            preview_id = self._canvas.create_text(
                x,
                y,
                text=text,
                fill=self._selected_color_hex,
                anchor="nw",
                font=("Helvetica", 18, "bold"),
            )
            self._annotation_preview_ids.append(preview_id)
        self._annotations.append(TextAnnotation(position=(x, y), text=text, color=self._selected_color_rgba))

    def _choose_color(self) -> None:
        if self._overlay is None:
            return
        import tkinter.colorchooser as colorchooser

        chosen, color_hex = colorchooser.askcolor(
            color=self._selected_color_hex,
            parent=self._overlay,
            title="Choose annotation color",
        )
        if chosen is None or color_hex is None:
            return
        red, green, blue = (int(channel) for channel in chosen)
        self._selected_color_rgba = (red, green, blue, 255)
        self._selected_color_hex = color_hex
        if self._color_preview is not None:
            self._color_preview.configure(bg=color_hex)

    def _current_line_width(self) -> int:
        if self._line_width_var is None:
            return 5
        try:
            value = int(self._line_width_var.get())
        except (TypeError, ValueError):
            value = 5
        value = min(24, max(1, value))
        self._line_width_var.set(str(value))
        return value

    @staticmethod
    def _point_inside_region(x: int, y: int, region: ScreenRegion) -> bool:
        return region.left <= x <= region.left + region.width and region.top <= y <= region.top + region.height

    def _close(self) -> None:
        if self._overlay is not None:
            try:
                self._overlay.grab_release()
            except Exception:  # noqa: BLE001
                pass
            self._overlay.destroy()
            self._overlay = None
        self._canvas = None
        self._selection_rect = None
        self._photo_image = None
        self._tool_buttons = {}
        self._confirm_button = None
        self._cancel_button = None
        self._button_window = None
        self._button_frame = None
        self._line_width_var = None
        self._line_width_spinbox = None
        self._color_button = None
        self._color_preview = None
        self._current_region = None
        self._annotations = []
        self._active_stroke = None
        self._active_shape = None
        self._active_preview_id = None
        self._annotation_preview_ids = []
