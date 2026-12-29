import importlib.util
import os
import subprocess
import sys

import pytest

SCRIPT = """
from humanhands import Desktop
from humanhands.keys import NAMED

desktop = Desktop()
assert set(NAMED) <= {*desktop._keys, "Insert"}
"""


@pytest.mark.skipif(not importlib.util.find_spec("pynput"), reason="needs pynput")
def test_knows_every_key_of_the_system():
    subprocess.run(
        [sys.executable, "-c", SCRIPT],
        env={**os.environ, "PYNPUT_BACKEND": "dummy"},
        check=True,
    )


@pytest.mark.skipif(
    "HUMANHANDS_TEST_DESKTOP" not in os.environ, reason="moves the real mouse"
)
def test_controls_a_window():
    import tkinter
    from random import Random
    from threading import Thread

    from humanhands import Desktop, Human, Person

    window = tkinter.Tk()
    window.geometry("800x600+0+0")
    entry = tkinter.Entry(window)
    entry.place(x=100, y=100, width=400, height=40)
    clicks = []
    window.bind("<Double-Button-1>", clicks.append)
    typed = []

    def act():
        try:
            rng = Random(1)
            me = Human(Desktop(), Person.sample(wpm=100, rng=rng), rng=rng)
            me.click((300, 120), (300, 30))
            me.type("Hi, Bob! #1 {x}_~|", typos=2)
            typed.append(entry.get())
            me.press("Home")
            me.press("shift+End")
            me.press("Delete")
            typed.append(entry.get())
            me.click((400, 400), 40, count=2)
        finally:
            window.after(300, window.destroy)

    window.after(1000, Thread(target=act).start)
    window.mainloop()
    assert typed == ["Hi, Bob! #1 {x}_~|", ""]
    assert len(clicks) == 1
