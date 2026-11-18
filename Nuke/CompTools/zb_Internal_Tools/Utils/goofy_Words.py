import os
import nuke
import random

WORDLIST_FILE = r"Z:\METAL\library\comp\etc\goofy_words.txt"

def get_goofy_word():
    """Returns a random goofy word from goofy_words.txt."""
    goofyFile = WORDLIST_FILE
    if not os.path.exists(goofyFile):
        return "Missing goofy_words.txt"

    try:
        with open(goofyFile, 'r') as f:
            lines = f.readlines()
    except Exception as e:
        return "Error reading goofy_words.txt"

    lines = [line.strip() for line in lines]
    lines = [line for line in lines if len(line) > 0 and line[0] != '#']

    if len(lines) < 1:
        return "Empty goofy_words.txt"

    return random.choice(lines)

def apply_goofy_comment():
    """Sets a random goofy word as a comment for the selected nodes."""
    nodes = nuke.selectedNodes()
    if not nodes:
        nuke.message("Select some nodes first!")
        return

    word = get_goofy_word()
    
    # We'll try to set the 'label' knob as it's the standard way to show comments on nodes.
    # If a custom 'comment' knob exists, we'll try that too.
    
    for n in nodes:
        comment_knob = n.knob('comment') or n.knob('label')
        if comment_knob:
            current_val = comment_knob.value()
            # If it's label, we might want to append or replace. 
            # The simplified version just replaces.
            comment_knob.setValue(word)
            nuke.tprint(f"Applied goofy comment '{word}' to {n.name()}")

# For use as nuke.untitled callable if desired (original request context)
def goofy_untitled():
    return get_goofy_word()
