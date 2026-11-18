# notifications.py — shared Maya viewport notification utility

def show_notification(message, success=True, color=None):
    """Show a floating inViewMessage in the Maya viewport.

    Args:
        message (str): Text to display (supports emoji).
        success (bool): True = blue/success tint, False = red/error tint.
        color (list): Optional [R, G, B] override for text color (0.0-1.0).
    """
    try:
        import maya.cmds as cmds
        if color is None:
            color = [0.33, 0.85, 1.0] if success else [1.0, 0.33, 0.33]
        cmds.inViewMessage(
            amg=message,
            pos="midCenter",
            fade=True,
            fadeInTime=0.3,
            fadeOutTime=1.0,
            holdTime=3.0,
            backColor=[0.1, 0.1, 0.1],
            textColor=color,
            fontSize="large",
        )
    except Exception:
        print(message)
