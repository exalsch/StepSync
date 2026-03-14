from PIL import Image

from stepsync.ui.region_selector import (
    AnnotationStroke,
    ArrowAnnotation,
    BlurAnnotation,
    ScreenRegion,
    ShapeAnnotation,
    TextAnnotation,
    normalize_region,
    render_annotated_crop,
)


def test_normalize_region_handles_reverse_drag() -> None:
    region = normalize_region(200, 150, 80, 40)

    assert region.left == 80
    assert region.top == 40
    assert region.width == 120
    assert region.height == 110


def test_render_annotated_crop_preserves_drawn_markup_inside_region() -> None:
    frozen = Image.new("RGB", (120, 120), "white")
    region = ScreenRegion(left=20, top=20, width=60, height=60)
    strokes = [AnnotationStroke(points=[(30, 30), (70, 70)])]

    cropped = render_annotated_crop(frozen, region, strokes)

    assert cropped.size == (60, 60)
    assert cropped.getpixel((20, 20)) != (255, 255, 255)


def test_render_annotated_crop_supports_shapes_text_and_blur() -> None:
    frozen = Image.new("RGB", (120, 120), "white")
    for x in range(30, 70):
        for y in range(30, 70):
            frozen.putpixel((x, y), (0, 0, 0))
    region = ScreenRegion(left=20, top=20, width=80, height=80)
    annotations = [
        ArrowAnnotation(start=(25, 25), end=(90, 25), color=(0, 102, 204, 255), width=8),
        ShapeAnnotation(kind="rectangle", start=(30, 30), end=(70, 70), color=(0, 102, 204, 255), width=6),
        TextAnnotation(position=(35, 75), text="Note", color=(0, 102, 204, 255)),
        BlurAnnotation(region=ScreenRegion(left=30, top=30, width=40, height=40), radius=4),
    ]

    cropped = render_annotated_crop(frozen, region, annotations)

    assert cropped.getpixel((5, 5))[2] > cropped.getpixel((5, 5))[0]
    assert cropped.getpixel((10, 10)) != (255, 255, 255)
    assert cropped.getpixel((20, 20)) != (0, 0, 0)
