def draw_frame(previous, current, progress):
    """Push the first image to the right as the next enters from the left."""
    width = current.width
    offset = round(progress * width)
    canvas = previous.copy()
    canvas.paste(previous, (offset, 0))
    canvas.paste(current, (offset - width, 0))
    return canvas
