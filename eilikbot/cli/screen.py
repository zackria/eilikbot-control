"""Commands for the screen: read, orientation, faces, text and face playback."""
import json
import math
import sys
import threading
import time

from eilikbot.appchannel import APP_BASE, app_handshake, app_main_frame
from eilikbot.catalog import CATALOG, path_to_number
from eilikbot.display import hold_frame, show
from eilikbot.font import fit_size, orient_test_canvas, render_text, text_width
from eilikbot.protocol import read_frame, transact
from eilikbot.screen import (EMOTE_NOTES, EMOTIONS, H, ORIENT_FILE, ORIENTS, W, eyes,
                             fb_to_canvas, render)
from eilikbot.transport import open_port


def cmd_display_read(args):
    with open_port(args.port) as port:
        inst, data = transact(port, 0xA3)
    fb = data[1:1 + 1024]
    if len(fb) != 1024:
        sys.exit("unexpected display reply (%d bytes)" % len(data))
    print(render(fb_to_canvas(fb)))


def cmd_orient(args):
    """Find the right screen orientation. Interactive in a terminal; timed otherwise. --set saves one."""
    if args.set:
        with open(ORIENT_FILE, "w") as f:
            f.write(args.set + "\n")
        print("saved orientation %r in %s" % (args.set, ORIENT_FILE))
        return
    interactive = sys.stdin.isatty() and not args.timed
    if interactive:
        print("Each picture has a big F, squares in the top-left corner and a line along the bottom.")
        print("Answer y when the F reads normally (not upside down, not mirrored) with the squares at the TOP-LEFT.\n")
    else:
        print("Showing 4 test pictures, %.0f s each. Tell me which N shows an upright F, squares at the top-left, line at the bottom.\n"
              % args.seconds)
    with open_port(args.port) as port:
        for n, name in enumerate(ORIENTS, 1):
            canvas = orient_test_canvas(n)
            print("  picture %d (%s): %d square%s" % (n, name, n, "" if n == 1 else "s"), flush=True)
            if not interactive:
                hold_frame(port, canvas, args.seconds, name)
                continue
            stop = threading.Event()

            def refresh():
                while not stop.is_set():
                    show(port, canvas, name)
                    time.sleep(0.04)
            t = threading.Thread(target=refresh, daemon=True)
            t.start()
            try:
                answer = input("  upright? [y/N/q] ").strip().lower()
            finally:
                stop.set()
                t.join()
            if answer == "q":
                return
            if answer == "y":
                with open(ORIENT_FILE, "w") as f:
                    f.write(name + "\n")
                print("\nsaved orientation %r. Try: ./eilik text ZACK" % name)
                return
    if interactive:
        print("\nNo picture was upright. Tell me what you saw.")
    else:
        print("\nThen run: ./eilik orient --set NAME   (the name next to that picture)")


def cmd_play(args):
    """Play a face animation from the catalog by its path, using the 0x50 app channel."""
    kind, number = path_to_number(args.path)
    if kind != "e":
        sys.exit("only face paths (e/...) are supported; motion (a/) and sound (w/) are not worked out")
    if not args.force:
        try:
            with open(args.file) as f:
                known = json.load(f)["resource"]
        except OSError as err:
            sys.exit("cannot read catalog (%s); use --force to skip the check" % err)
        if args.path not in known:
            sys.exit("%s is not in the catalog (try ./eilik catalog --prefix %s). Use --force to send anyway."
                     % (args.path, "/".join(args.path.split("/")[:3]) + "/"))
    a = args.value
    with open_port(args.port) as port:
        b = app_handshake(port, a)
        x = int(time.time()) & 0xFFFFFF
        # two frames to link and activate (this can move the body servo toward neutral), then play
        for i in range(2):
            port.reset_input_buffer()
            port.write(app_main_frame(x + i, a, b, level=args.level))
            read_frame(port)
            time.sleep(0.4)
        port.reset_input_buffer()
        port.write(app_main_frame(x + 2, a, b, level=args.level, slot=number))
        read_frame(port)
        print("playing %s (id %d)" % (args.path, APP_BASE + number))
        time.sleep(args.hold)
        if args.show:
            _, data = transact(port, 0xA3)
            print(render(fb_to_canvas(data[1:1025])))


def cmd_emote(args):
    with open_port(args.port) as port:
        hold_frame(port, eyes(args.name), args.hold)
    print("showed %s" % args.name)


def cmd_anim(args):
    with open_port(args.port) as port:
        for _ in range(args.loops):
            for shape, wait in (("neutral", 1.2), ("blink", 0.1), ("neutral", 0.6),
                                ("happy", 1.2), ("neutral", 0.5)):
                hold_frame(port, eyes(shape), wait)
    print("done")


def cmd_emotes(_):
    for name in EMOTIONS:
        print("%-10s %s" % (name, EMOTE_NOTES[name]))


TEXT_ANIMS = ["none", "type", "blink", "bounce", "scroll"]


def cmd_text(args):
    """Show text on the screen, optionally animated. """
    text = args.text
    blank = [[0] * W for _ in range(H)]
    with open_port(args.port) as port:
        if args.anim == "scroll":
            size = args.size or 32
            width = text_width(text, size)
            for _ in range(args.loops):
                for x in range(W, -width - 1, -4):
                    show(port, render_text(text, size, (x, H // 2), "lm"))
                    time.sleep(0.02)
            return
        size = args.size or fit_size(text)
        width = text_width(text, size)
        x0 = (W - width) // 2
        full = render_text(text, size, (W // 2, H // 2))
        if args.anim == "type":
            for i in range(1, len(text) + 1):
                hold_frame(port, render_text(text[:i], size, (x0, H // 2), "lm"), 0.25)
            hold_frame(port, full, args.hold)
        elif args.anim == "blink":
            for _ in range(3):
                hold_frame(port, full, 0.6)
                hold_frame(port, blank, 0.35)
            hold_frame(port, full, args.hold)
        elif args.anim == "bounce":
            for step in range(60):
                dy = int(-8 * abs(math.sin(step / 60 * math.pi * 4)))
                show(port, render_text(text, size, (W // 2, H // 2 + dy)))
                time.sleep(0.03)
            hold_frame(port, full, args.hold)
        else:
            hold_frame(port, full, args.hold)
    print("showed %r (size %d, %s)" % (text, size, args.anim))


def register(sub):
    sub.add_parser("display-read").set_defaults(fn=cmd_display_read)
    o = sub.add_parser("orient")
    o.add_argument("--set", choices=ORIENTS, help="save the chosen orientation")
    o.add_argument("--seconds", type=float, default=5.0, help="seconds per picture in timed mode")
    o.add_argument("--timed", action="store_true", help="do not ask; just show each picture for --seconds")
    o.set_defaults(fn=cmd_orient)
    pl = sub.add_parser("play")
    pl.add_argument("path", help="catalog path of a face, e.g. e/1/10/00/23")
    pl.add_argument("--hold", type=float, default=6.0, help="seconds to wait after starting")
    pl.add_argument("--level", type=int, default=0, help="small level byte sent with the command (volume?)")
    pl.add_argument("--value", type=lambda x: int(x, 0), default=0x12345678, help="handshake value")
    pl.add_argument("--show", action="store_true", help="print the screen afterwards")
    pl.add_argument("--force", action="store_true", help="skip the catalog check")
    pl.add_argument("--file", default=CATALOG)
    pl.set_defaults(fn=cmd_play)
    sub.add_parser("emotes").set_defaults(fn=cmd_emotes)
    t = sub.add_parser("text")
    t.add_argument("text")
    t.add_argument("--anim", choices=TEXT_ANIMS, default="none")
    t.add_argument("--size", type=int, help="letter height in pixels (default: largest that fits)")
    t.add_argument("--hold", type=float, default=3.0, help="seconds to keep the final text")
    t.add_argument("--loops", type=int, default=2, help="repeats for scroll")
    t.set_defaults(fn=cmd_text)
    e = sub.add_parser("emote")
    e.add_argument("name", choices=EMOTIONS)
    e.add_argument("--hold", type=float, default=3.0, help="seconds to keep the face on screen")
    e.set_defaults(fn=cmd_emote)
    a = sub.add_parser("anim")
    a.add_argument("--loops", type=int, default=3)
    a.set_defaults(fn=cmd_anim)
