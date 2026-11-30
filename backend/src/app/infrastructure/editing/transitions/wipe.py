def draw_frame(previous, current, progress):
    """Reveal the stationary next shot with a mask travelling upwards."""
    top = round(current.height * (1 - progress))
    canvas = previous.copy()
    if top < current.height:
        canvas.paste(current.crop((0, top, current.width, current.height)), (0, top))
    return canvas
